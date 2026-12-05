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
        self.enterContext(patch.multiple(forward, CANDIDATE=fixtures.NEW, ORIGINAL_CONTROLLER=historical_source, RUNS=runs,
            OBJECTS={k: (v['generation'], v['sha256']) for k, v in result['objects'].items()},
            STAGED_GENERATIONS={c: result['services'][c]['resourceVersion']['generation'] for c in ('coach', 'preview')}))
        fetch = update.image_ops.github.side_effect
        bot = {'login': self.fixture.inputs['actor'], 'id': int(self.fixture.inputs['actorId'])}
        repo = {'id': 1458033181, 'full_name': 'jzwyrzyk/family-game-factory'}
        self.history = {}
        for phase, (rid, conclusion) in runs.items():
            self.history['actions/runs/' + rid] = {
                'id': int(rid), 'workflow_id': forward.recovery.WORKFLOW_ID, 'path': update.WORKFLOW_PATH,
                'display_title': f'DEV update {phase} {fixtures.NEW} on {historical_source}',
                'head_sha': historical_source, 'head_branch': 'main', 'event': 'workflow_dispatch',
                'run_attempt': 1, 'status': 'completed', 'conclusion': conclusion,
                'repository': repo, 'head_repository': repo, 'actor': bot, 'triggering_actor': bot}
            self.history['actions/jobs/' + str(forward.JOBS[phase])] = {
                'id': forward.JOBS[phase], 'run_id': int(rid), 'run_attempt': 1, 'head_sha': historical_source,
                'name': 'update', 'status': 'completed', 'conclusion': conclusion, 'steps': [
                    {'name': forward.recovery.PREFLIGHT_STEP, 'status': 'completed', 'conclusion': 'success'},
                    {'name': forward.recovery.EXECUTE_STEP, 'status': 'completed', 'conclusion': conclusion}]}
        self.enterContext(patch.object(update.image_ops.github, 'side_effect',
                                        lambda path: self.history[path] if path in self.history else fetch(path)))
        self.writes = list(self.cloud.writes())

    def complete(self):
        result = self.fixture.execute('stage')
        return {k: result[k] for k in update.STAGE_FIELDS}

    def test_complete_two_only_then_promote(self):
        fields = self.complete()
        writes = self.cloud.writes()[len(self.writes):]
        self.assertEqual([w[3] for w in writes], [update.service('gateway'), update.service('app')])
        self.assertTrue(all('--no-traffic' in w for w in writes))
        observed = self.fixture.execute('inspect')
        self.assertIn(forward.INTENT, observed['objects'])
        self.assertTrue(all(list(s['traffic'].values())[0]['identity'] == 'baseline' for s in observed['services'].values()))
        with self.assertRaises(update.planner.DevError):
            self.complete()
        self.assertEqual(self.fixture.execute('promote', **fields)['status'], 'DEV_UPDATE_PROMOTED')

    def test_reject_changed_original_inspection_and_frozen_generation(self):
        job = self.history['actions/jobs/' + str(forward.JOBS['inspect'])]
        with patch.dict(job, head_sha='d' * 40), self.assertRaisesRegex(update.planner.DevError, 'HISTORICAL_JOB'):
            self.complete()
        with patch.dict(forward.STAGED_GENERATIONS, coach='98765'), self.assertRaisesRegex(update.planner.DevError, 'STAGED_GENERATION'):
            self.complete()
        with patch.dict(forward.OBJECTS, prepared=('12', 'a' * 64)), self.assertRaisesRegex(update.planner.DevError, 'ORIGINAL_GENERATION'):
            self.complete()
        self.assertIsNone(self.cloud.receipt_generation(forward.key(forward.INTENT)))
        self.assertEqual(self.cloud.writes(), self.writes)

    def test_changed_traffic_or_preexisting_promotion_leaves_everything_untouched(self):
        raw = self.cloud.services[update.service('preview')]
        with patch.dict(raw['status'], traffic=[{'revisionName': raw['status']['latestCreatedRevisionName'], 'percent': 100}]), \
                self.assertRaises((ValueError, update.planner.DevError)):
            self.complete()
        self.cloud.put(update.RECEIPTS + forward.key('promote-intent'), '800', {})
        with self.assertRaisesRegex(update.planner.DevError, 'STAGE_LATCH'):
            self.complete()
        self.assertIsNone(self.cloud.receipt_generation(forward.key(forward.INTENT)))
        self.assertEqual(self.cloud.writes(), self.writes)

    def test_uncertain_gateway_write_remains_inspect_only(self):
        self.cloud.fail_after = len(self.writes) + 1
        with self.assertRaisesRegex(update.planner.PlanCommandFailure, 'FIXTURE_RESPONSE_LOST'):
            self.complete()
        self.cloud.fail_after = None
        self.assertIsNotNone(self.cloud.receipt_generation(forward.key(forward.INTENT)))
        self.assertIsNone(self.cloud.receipt_generation(forward.key('stage-verified')))
        with self.assertRaisesRegex(update.planner.DevError, 'RECOVERY_ALREADY_STARTED'):
            self.complete()
        self.assertEqual(len(self.cloud.writes()), len(self.writes) + 1)
        self.assertIn(forward.INTENT, self.fixture.execute('inspect')['objects'])

    def test_concurrent_reservation_wins_without_a_second_write(self):
        append = self.cloud.append
        def race(path, value):
            if path == forward.key(forward.INTENT):
                append(path, {**value, 'run': '97999999999'})
            return append(path, value)
        with patch.object(self.cloud, 'append', side_effect=race), self.assertRaisesRegex(
                update.planner.PlanCommandFailure, 'STORAGE_HTTP_412'):
            self.complete()
        self.assertEqual(self.cloud.writes(), self.writes)
        self.assertIsNone(self.cloud.receipt_generation(forward.key('stage-verified')))

    def test_drift_on_an_already_staged_service_blocks_the_remaining_app_write(self):
        run = self.cloud.run
        def drift_after_gateway(*args):
            result = run(*args)
            if args[:4] == ('run', 'services', 'update', update.service('gateway')):
                old = self.cloud.services[update.service('coach')]['metadata']
                old['generation'] = str(int(old['generation']) + 1)
            return result
        with patch.object(self.cloud, 'run', side_effect=drift_after_gateway), self.assertRaises(
                (ValueError, update.planner.DevError)):
            self.complete()
        self.assertEqual([w[3] for w in self.cloud.writes()[len(self.writes):]], [update.service('gateway')])
        self.assertIsNone(self.cloud.receipt_generation(forward.key('stage-verified')))

    def test_successful_stage_must_link_to_exact_recovery_intent(self):
        fields = self.complete()
        p = update.RECEIPTS + forward.key(forward.INTENT)
        gen = self.cloud.current[p]
        substituted = json.loads(self.cloud.objects[p, gen])
        substituted['incident']['inspectRun'] = '999'
        self.cloud.put(p, gen, substituted)
        with self.assertRaisesRegex(update.planner.DevError, 'RECEIPT_LINK'):
            self.fixture.execute('promote', **fields)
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
