"""Drive the protected update entry from an interrupted approved stage through promotion."""
import json
import unittest
from unittest.mock import patch

import dev_approved_stage_recovery as forward
import test_dev_approved_runtime_baseline as fixtures

update = fixtures.update


class ApprovedStageRecovery(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.ApprovedRuntimeBaseline()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.cloud = self.fixture.cloud
        runs = {'prepare': ('97000000001', 'success'), 'stage': ('97000000002', 'failure'),
                'inspect': ('97000000003', 'success')}
        historical_source = 'c' * 40
        prepared = self.fixture.execute('prepare', run=runs['prepare'][0], source=historical_source)
        self.fixture.inputs.update({k: prepared[k] for k in update.MANIFEST_FIELDS})
        run = self.cloud.run
        def stop_before_gateway(*args):
            if args[:4] == ('run', 'services', 'update', update.service('gateway')):
                raise update.planner.PlanCommandFailure('FIXTURE_STOPPED')
            return run(*args)
        with patch.object(self.cloud, 'run', side_effect=stop_before_gateway), self.assertRaisesRegex(
                update.planner.PlanCommandFailure, 'FIXTURE_STOPPED'):
            self.fixture.execute('stage', run=runs['stage'][0], source=historical_source)
        result = self.fixture.execute('inspect')
        self.assertEqual([c for c in update.release.ORDER if result['services'][c]['latestIdentity'] == 'candidate'],
                         ['coach', 'preview'])
        # Reconstruct the independently recorded sequence before entering the new controller.
        # #317 stopped with two services staged; #318 reserved its own attempt and staged the gateway.
        recovery_source = 'e' * 40
        recovery_runs = {'stage': ('97000000004', 'failure'), 'inspect': ('97000000005', 'success')}
        first_versions = {c: item['resourceVersion'] for c, item in result['services'].items()}
        self.enterContext(patch.multiple(forward, CANDIDATE=fixtures.NEW, ORIGINAL_CONTROLLER=historical_source, RUNS=runs,
            OBJECTS={k: (v['generation'], v['sha256']) for k, v in result['objects'].items()},
            RECOVERY_RUNS=recovery_runs, RECOVERY_CONTROLLER=recovery_source))
        initial = self.read_record('stage-intent')
        common = {k: v for k, v in initial.items() if k not in ('status', 'revisionSuffix', 'before')}
        reservation = {**common, 'source': recovery_source, 'run': recovery_runs['stage'][0],
                       'status': 'DEV_UPDATE_STAGE_RECOVERY_STARTED', 'incident': forward.incident(), 'versions': first_versions}
        generation = self.cloud.append(forward.key(forward.INTENT), reservation)
        self.cloud.run('run', 'services', 'update', update.service('gateway'), '--region', self.fixture.new['region'],
                       '--image', self.fixture.new['images']['gateway'], '--no-traffic', '--revision-suffix', initial['revisionSuffix'])
        inspected = self.fixture.execute('inspect')
        staged = {c: state['resourceVersion']['generation'] for c, state in inspected['services'].items()
                  if state['latestIdentity'] == 'candidate'}
        self.assertEqual(set(staged), {'coach', 'preview', 'gateway'})
        self.enterContext(patch.multiple(forward, RECOVERY_OBJECT=(generation, update.planner.digest(reservation)),
                                         STAGED_GENERATIONS=staged))
        fetch = update.image_ops.github.side_effect
        bot = {'login': self.fixture.inputs['actor'], 'id': int(self.fixture.inputs['actorId'])}
        repo = {'id': 1458033181, 'full_name': 'jzwyrzyk/family-game-factory'}
        self.history = {}
        for source, phases, jobs in ((historical_source, runs, forward.JOBS), (recovery_source, recovery_runs, forward.RECOVERY_JOBS)):
            for phase, (rid, conclusion) in phases.items():
                job_id = jobs[phase]
                self.history['actions/runs/' + rid] = {
                    'id': int(rid), 'workflow_id': forward.recovery.WORKFLOW_ID, 'path': update.WORKFLOW_PATH,
                    'display_title': f'DEV update {phase} {fixtures.NEW} on {source}',
                    'head_sha': source, 'head_branch': 'main', 'event': 'workflow_dispatch',
                    'run_attempt': 1, 'status': 'completed', 'conclusion': conclusion,
                    'repository': repo, 'head_repository': repo, 'actor': bot, 'triggering_actor': bot}
                self.history['actions/jobs/' + str(job_id)] = {
                    'id': job_id, 'run_id': int(rid), 'run_attempt': 1, 'head_sha': source,
                    'name': 'update', 'status': 'completed', 'conclusion': conclusion, 'steps': [
                        {'name': forward.recovery.PREFLIGHT_STEP, 'status': 'completed', 'conclusion': 'success'},
                        {'name': forward.recovery.EXECUTE_STEP, 'status': 'completed', 'conclusion': conclusion}]}
        self.enterContext(patch.object(update.image_ops.github, 'side_effect',
                                        lambda path: self.history[path] if path in self.history else fetch(path)))
        def revision_get(cloud, url, method):
            name = update.drawing.revision_name(self.fixture.new, 'app')
            self.assertEqual((cloud, method), (self.cloud, 'GET'))
            self.assertEqual(url, f"https://run.googleapis.com/v2/projects/{self.fixture.new['projectId']}/locations/"
                             f"{self.fixture.new['region']}/services/{update.service('app')}/revisions/{name}?fields=name")
            if name not in self.cloud.revisions:
                raise update.planner.PlanCommandFailure('DEV_IAM_HTTP_404')
            return {'name': name}
        self.lookup = self.enterContext(patch.object(forward.access.Cloud, 'iam_request', side_effect=revision_get))
        self.writes = list(self.cloud.writes())

    def read_record(self, name):
        path = update.RECEIPTS + forward.key(name)
        return json.loads(self.cloud.objects[path, self.cloud.current[path]])

    def complete(self):
        result = self.fixture.execute('stage')
        return {k: result[k] for k in update.STAGE_FIELDS}

    def test_complete_app_only_then_promote(self):
        fields = self.complete()
        writes = self.cloud.writes()[len(self.writes):]
        self.assertEqual([w[3] for w in writes], [update.service('app')])
        self.assertTrue(all('--no-traffic' in w for w in writes))
        observed = self.fixture.execute('inspect')
        self.assertIn(forward.APP_INTENT, observed['objects'])
        self.assertIn(forward.INTENT, observed['objects'])
        self.assertTrue(all(list(s['traffic'].values())[0]['identity'] == 'baseline' for s in observed['services'].values()))
        with self.assertRaises(update.planner.DevError):
            self.complete()
        self.assertEqual(self.fixture.execute('promote', **fields)['status'], 'DEV_UPDATE_PROMOTED')

    def test_reject_changed_original_inspection_and_frozen_generation(self):
        job = self.history['actions/jobs/' + str(forward.JOBS['inspect'])]
        with patch.dict(job, head_sha='d' * 40), self.assertRaisesRegex(update.planner.DevError, 'HISTORICAL_JOB'):
            self.complete()
        with patch.dict(forward.STAGED_GENERATIONS, gateway='98765'), self.assertRaisesRegex(update.planner.DevError, 'STAGED_GENERATION'):
            self.complete()
        with patch.dict(forward.OBJECTS, prepared=('12', 'a' * 64)), self.assertRaisesRegex(update.planner.DevError, 'ORIGINAL_GENERATION'):
            self.complete()
        self.assertIsNone(self.cloud.receipt_generation(forward.key(forward.APP_INTENT)))
        self.assertEqual(self.cloud.writes(), self.writes)

    def test_changed_traffic_or_preexisting_promotion_leaves_everything_untouched(self):
        raw = self.cloud.services[update.service('preview')]
        with patch.dict(raw['status'], traffic=[{'revisionName': raw['status']['latestCreatedRevisionName'], 'percent': 100}]), \
                self.assertRaises((ValueError, update.planner.DevError)):
            self.complete()
        self.cloud.put(update.RECEIPTS + forward.key('promote-intent'), '800', {})
        with self.assertRaisesRegex(update.planner.DevError, 'STAGE_LATCH'):
            self.complete()
        self.assertIsNone(self.cloud.receipt_generation(forward.key(forward.APP_INTENT)))
        self.assertEqual(self.cloud.writes(), self.writes)

    def test_app_revision_exists_or_absence_cannot_be_confirmed(self):
        name = update.drawing.revision_name(self.fixture.new, 'app')
        with patch.dict(self.cloud.revisions, {name: {}}), self.assertRaisesRegex(update.planner.DevError, 'ALREADY_EXISTS'):
            self.complete()
        self.lookup.side_effect = update.planner.PlanCommandFailure('DEV_IAM_HTTP_403')
        with self.assertRaisesRegex(update.planner.PlanCommandFailure, '403'):
            self.complete()
        self.assertIsNone(self.cloud.receipt_generation(forward.key(forward.APP_INTENT)))
        self.assertEqual(self.cloud.writes(), self.writes)

    def test_revision_appearing_after_reservation_prevents_the_write(self):
        name = update.drawing.revision_name(self.fixture.new, 'app')
        append = self.cloud.append
        def concurrent_revision(path, value):
            generation = append(path, value)
            if path == forward.key(forward.APP_INTENT):
                self.cloud.revisions[name] = {}
            return generation
        with patch.object(self.cloud, 'append', side_effect=concurrent_revision), \
                self.assertRaisesRegex(update.planner.DevError, 'ALREADY_EXISTS'):
            self.complete()
        self.assertIsNotNone(self.cloud.receipt_generation(forward.key(forward.APP_INTENT)))
        self.assertIsNone(self.cloud.receipt_generation(forward.key('stage-verified')))
        self.assertEqual(self.cloud.writes(), self.writes)

    def test_uncertain_app_write_remains_inspect_only(self):
        self.cloud.fail_after = len(self.writes) + 1
        with self.assertRaisesRegex(update.planner.PlanCommandFailure, 'FIXTURE_RESPONSE_LOST'):
            self.complete()
        self.cloud.fail_after = None
        self.assertIsNotNone(self.cloud.receipt_generation(forward.key(forward.APP_INTENT)))
        self.assertIsNone(self.cloud.receipt_generation(forward.key('stage-verified')))
        with self.assertRaisesRegex(update.planner.DevError, 'APP_ALREADY_STARTED'):
            self.complete()
        self.assertEqual(len(self.cloud.writes()), len(self.writes) + 1)
        self.assertIn(forward.APP_INTENT, self.fixture.execute('inspect')['objects'])

    def test_concurrent_reservation_wins_without_a_second_write(self):
        append = self.cloud.append
        def race(path, value):
            if path == forward.key(forward.APP_INTENT):
                append(path, {**value, 'run': '97999999999'})
            return append(path, value)
        with patch.object(self.cloud, 'append', side_effect=race), self.assertRaisesRegex(
                update.planner.PlanCommandFailure, 'STORAGE_HTTP_412'):
            self.complete()
        self.assertEqual(self.cloud.writes(), self.writes)
        self.assertIsNone(self.cloud.receipt_generation(forward.key('stage-verified')))

    def test_drift_on_an_already_staged_service_blocks_the_remaining_app_write(self):
        append = self.cloud.append
        def drift_after_reservation(path, value):
            generation = append(path, value)
            if path == forward.key(forward.APP_INTENT):
                old = self.cloud.services[update.service('gateway')]['metadata']
                old['generation'] = str(int(old['generation']) + 1)
            return generation
        with patch.object(self.cloud, 'append', side_effect=drift_after_reservation), self.assertRaises(update.planner.DevError):
            self.complete()
        self.assertEqual(self.cloud.writes(), self.writes)
        self.assertIsNone(self.cloud.receipt_generation(forward.key('stage-verified')))

    def test_already_staged_app_cannot_be_written_again(self):
        original = self.read_record('stage-intent')
        self.cloud.run('run', 'services', 'update', update.service('app'), '--region', self.fixture.new['region'],
                       '--image', self.fixture.new['images']['app'], '--no-traffic', '--revision-suffix', original['revisionSuffix'])
        before = self.cloud.writes()
        with self.assertRaises((ValueError, update.planner.DevError)):
            self.complete()
        self.assertEqual(self.cloud.writes(), before)
        self.assertIsNone(self.cloud.receipt_generation(forward.key(forward.APP_INTENT)))

    def test_second_inspection_and_consumed_reservation_are_required(self):
        job = self.history['actions/jobs/' + str(forward.RECOVERY_JOBS['inspect'])]
        with patch.dict(job, conclusion='failure'), self.assertRaisesRegex(update.planner.DevError, 'HISTORICAL_JOB'):
            self.complete()
        path = update.RECEIPTS + forward.key(forward.INTENT)
        with patch.dict(self.cloud.current, {path: '999'}), self.assertRaisesRegex(update.planner.DevError, 'CONSUMED_INTENT'):
            self.complete()
        gen, _ = forward.RECOVERY_OBJECT
        consumed = self.read_record(forward.INTENT)
        self.cloud.put(path, gen, {**consumed, 'run': '9999'})
        with self.assertRaisesRegex(update.planner.DevError, 'OBJECT_DIGEST_MISMATCH'):
            self.complete()
        self.assertIsNone(self.cloud.receipt_generation(forward.key(forward.APP_INTENT)))
        self.assertEqual(self.cloud.writes(), self.writes)

    def test_successful_stage_must_link_to_exact_recovery_intent(self):
        fields = self.complete()
        p = update.RECEIPTS + forward.key(forward.APP_INTENT)
        gen = self.cloud.current[p]
        substituted = json.loads(self.cloud.objects[p, gen])
        substituted['incident']['inspectRun'] = '999'
        self.cloud.put(p, gen, substituted)
        with self.assertRaisesRegex(update.planner.DevError, 'OBJECT_DIGEST_MISMATCH'):
            self.fixture.execute('promote', **fields)
        self.assertIsNone(self.cloud.receipt_generation(forward.key('promote-intent')))

    def test_app_reservation_must_have_its_original_bytes_and_valid_digest(self):
        fields = self.complete()
        path = update.RECEIPTS + forward.key(forward.APP_INTENT)
        key = path, self.cloud.current[path]
        with patch.dict(self.cloud.objects, {key: self.cloud.objects[key] + b' '}), \
                self.assertRaisesRegex(update.planner.DevError, 'OBJECT_DIGEST_MISMATCH'):
            self.fixture.execute('promote', **fields)
        stage = self.read_record('stage-verified')
        stage_path = update.RECEIPTS + forward.key('stage-verified')
        for digest in (None, '', '0', True):
            marker = {**stage['recovery'], 'appIntentSha256': digest}
            if digest is None:
                del marker['appIntentSha256']
            altered = {**stage, 'recovery': marker}
            self.cloud.put(stage_path, fields['stageGeneration'], altered)
            altered_fields = {**fields, 'stageSha256': update.planner.digest(altered)}
            with self.subTest(digest=digest), self.assertRaisesRegex(update.planner.DevError, 'RECEIPT_LINK'):
                self.fixture.execute('promote', **altered_fields)
        self.assertIsNone(self.cloud.receipt_generation(forward.key('promote-intent')))

    def test_refuses_changed_predecessor_record_before_writing(self):
        refs = self.fixture.captured['objects']
        p = f'runtime-updates/{forward.approved.APPLICATION}/promote-verified.json'
        self.cloud.put(p, refs['promote-verified']['generation'], {'altered': True})
        with self.assertRaisesRegex(update.planner.DevError, 'OBJECT_DIGEST_MISMATCH'):
            self.complete()
        self.assertEqual(self.cloud.writes(), self.writes)


if __name__ == '__main__':
    unittest.main()
