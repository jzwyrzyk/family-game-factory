"""Offline contract tests for the dormant #321 recovery implementation."""
from copy import deepcopy
import unittest
from urllib.parse import urlsplit
from unittest.mock import Mock, patch

import dev_synthetic_stage_recovery as lane
import dev_runtime_update as update
from dev_contract import fingerprint, service
from test_dev_stack import service_fixture
from test_dev_stage_recovery import RetiredRevisionCloud, TARGET, historical_latest_ready_read, synthetic_manifests


class SyntheticRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.cloud = Mock()
        self.cloud.append.side_effect = ['100', '101']
        self.request = {'operation': 'stage', 'run': '999'}
        self.manifest = {'projectId': 'jems-jzw-dev', 'projectNumber': '300049441641',
                         'region': 'us-east5', 'images': {c: 'fixture:' + c for c in lane.release.ORDER}}
        self.before = {c: {'generation': '13'} for c in lane.release.ORDER}
        self.intent = {'before': self.before, 'revisionSuffix': 'def53c4740d50c021'}
        self.evidence = {'ciEvidence': {}, 'recoveryPolicy': 'fixture'}
        self.pin = {'generation': '123', 'sha256': 'a' * 64}
        self.read = Mock()

    def complete(self):
        return lane.complete(self.cloud, self.request, self.manifest, {}, [], self.evidence,
                             pin=self.pin, read_json=self.read)

    def state(self, component, generation):
        return {'resourceVersion': {'uid': component, 'generation': generation},
                'generation': generation}

    def test_reuses_coach_and_updates_only_remaining_three(self):
        with patch.object(lane, 'original', return_value=self.intent), \
             patch.object(lane, 'latches') as latches, \
             patch.object(lane.release, 'preflight', return_value={service(c): {} for c in lane.release.ORDER}), \
             patch.object(lane, 'untouched', side_effect=lambda cloud, prev, c, before: self.state(c, '13')), \
             patch.object(lane, 'candidate', side_effect=lambda cloud, m, prev, c, before: self.state(c, '14')), \
             patch.object(lane, 'assert_absent'), patch.object(lane.images, 'verify_update_candidate'), \
             patch.object(lane.release, 'validate_receipt', side_effect=lambda m, receipt: receipt):
            result = self.complete()
        self.assertEqual(result['status'], 'DEV_UPDATE_STAGED')
        self.assertEqual(result['stageGeneration'], '101')
        self.assertEqual([call.args[3] for call in self.cloud.run.call_args_list],
                         [service(c) for c in ('preview', 'gateway', 'app')])
        for call in self.cloud.run.call_args_list:
            self.assertEqual(call.args[:3], ('run', 'services', 'update'))
            self.assertIn('--no-traffic', call.args)
        self.assertEqual(self.cloud.append.call_args_list[0].args[0], lane.key(lane.INTENT))
        self.assertEqual(self.cloud.append.call_args_list[1].args[0], lane.key('stage-verified'))
        self.assertGreaterEqual(latches.call_count, 5)

    def test_mismatched_coach_stops_before_write_or_reservation(self):
        with patch.object(lane, 'original', return_value=self.intent), \
             patch.object(lane, 'latches'), \
             patch.object(lane.release, 'preflight', return_value={service(c): {} for c in lane.release.ORDER}), \
             patch.object(lane, 'candidate', side_effect=lane.planner.DevError('unverified candidate')):
            with self.assertRaises(lane.planner.DevError):
                self.complete()
        self.cloud.append.assert_not_called()
        self.cloud.run.assert_not_called()

    def test_existing_recovery_latch_stops(self):
        self.cloud.receipt_generation.side_effect = lambda path: {
            lane.key('stage-intent'): '123', lane.key(lane.INTENT): '100'}.get(path)
        with self.assertRaisesRegex(lane.planner.DevError, 'LATCH_CHANGED'):
            lane.latches(self.cloud, self.pin, None)
        self.cloud.run.assert_not_called()

    def test_promotion_is_not_a_recovery_stage(self):
        self.request['operation'] = 'promote'
        with self.assertRaisesRegex(lane.planner.DevError, 'STAGE_ONLY'):
            self.complete()
        self.cloud.run.assert_not_called()


class SyntheticIncident(unittest.TestCase):
    """Exercise the normal runtime update entry with the original failure and an independent inspect."""

    def setUp(self):
        self.previous, self.manifest = synthetic_manifests()
        for manifest, source in ((self.previous, lane.PREVIOUS), (self.manifest, lane.CANDIDATE)):
            manifest['sourceSha'] = source
            manifest['budget'] = dict.fromkeys(manifest['budget'], 1)
        self.base = {**lane.BASE, 'previousManifestSha256': fingerprint(self.previous)}
        for field, value in (('BASE', self.base), ('PREVIOUS_SHA', fingerprint(self.previous)),
                             ('MANIFEST_SHA', fingerprint(self.manifest))):
            self.enterContext(patch.object(lane, field, value))
        self.cloud = RetiredRevisionCloud(self.previous, self.manifest['images'])
        self.cloud.original_generations = {'manifest': lane.MANIFEST_GENERATION}
        self.cloud.put(update.RECEIPTS + lane.PREVIOUS + '/manifest.json', self.base['previousManifestGeneration'],
                       self.previous)
        for group, key in (('app', 'appImageGeneration'), ('services', 'serviceImageGeneration')):
            members = update.image_ops.GROUPS[group]
            self.cloud.put(f'runtime-images/{lane.CANDIDATE}/{group}/verified.json', self.base[key],
                           {'status': 'build-verified', 'verified': True, 'sourceSha': lane.CANDIDATE,
                            'components': members, 'images': {c: self.manifest['images'][c] for c in members}})
        for c in lane.release.ORDER:
            raw = service_fixture(self.previous, c, 'd' + lane.PREVIOUS[:8] + lane.PREVIOUS_SHA[:8])
            raw['status']['latestCreatedRevisionName'] = raw['status']['latestReadyRevisionName']
            raw['metadata'].update(uid=service(c) + '-uid', resourceVersion='1')
            self.cloud.services[service(c)] = raw
            self.cloud.remember_revision(raw)

        self.proof = {'syntheticPrivacyRelease': lane.CANDIDATE}
        self.operator = update.environment_github.dev_feedback.INTERRUPTED_PROMOTION_BASE
        self.actor = {'actor': 'fixture[bot]', 'actorId': '300'}
        self.stage_id = '50000000001'
        self.enterContext(patch.object(lane.release, 'verify_build_receipts'))
        self.enterContext(patch.object(lane.images, 'verify_update_candidate', return_value='release'))
        self.enterContext(patch.object(update.protected, 'verify_owner_review'))
        self.history = self.enterContext(patch.object(lane.recovery, 'historical_runs'))
        self.enterContext(patch.object(lane.access.Cloud, 'iam_request', side_effect=self.lookup_revision))
        request = {**self.base, **self.actor, 'source': lane.CANDIDATE, 'operation': 'prepare',
                   'run': lane.RUNS['prepare'][0]}
        prepared = update.execute(self.cloud, TARGET, request, self.proof)
        self.stage = {**request, **{k: prepared[k] for k in update.MANIFEST_FIELDS}, 'operation': 'stage',
                      'run': lane.RUNS['stage'][0]}
        # Recreate the historical controller's pointer read only while generating
        # the interrupted #321 fixture. Recovery uses the current implementation.
        with patch.object(lane.release, 'read_candidate', historical_latest_ready_read), \
                self.assertRaisesRegex(lane.planner.DevError, 'image differs from reviewed digest'):
            update.execute(self.cloud, TARGET, self.stage, self.proof)
        self.assertEqual([cmd[3] for cmd in self.cloud.writes()], [service('coach')])
        intent_path, original = self.cloud.records[-1]
        self.assertEqual(intent_path, lane.key('stage-intent'))
        self.pin = {'generation': self.cloud.receipt_generation(intent_path), 'sha256': lane.planner.digest(original)}
        self.enterContext(patch.object(update, 'synthetic_recovery_pin', return_value=self.pin))
        self.stage.update(source=self.operator, run=self.stage_id)
        self.inspect_request = {**self.base, **self.actor, 'source': self.operator, 'run': '50000000003',
                                'operation': 'inspect'}
        run = {'id': int(self.stage_id), 'path': update.WORKFLOW_PATH, 'head_sha': self.operator,
               'head_branch': 'main', 'event': 'workflow_dispatch', 'run_attempt': 1,
               'status': 'completed', 'conclusion': 'success', 'repository': {'id': 1458033181},
               'head_repository': {'id': 1458033181}, 'actor': {'id': 300, 'login': self.actor['actor']},
               'display_title': f'DEV update stage {lane.CANDIDATE} on {self.operator}'}
        self.enterContext(patch.object(lane.images, 'github', side_effect={'actions/runs/' + self.stage_id: run}.__getitem__))

    def lookup_revision(self, cloud, url, method):
        self.assertEqual(method, 'GET')
        location = urlsplit(url)
        self.assertEqual(location.netloc, 'run.googleapis.com')
        _, component, _, revision = location.path.rsplit('/', 3)
        self.assertEqual(component, revision.rsplit('-', 1)[0])
        if revision not in cloud.revisions:
            raise lane.planner.PlanCommandFailure('DEV_IAM_HTTP_404')
        return {'name': revision}

    def promote(self, staged):
        req = {**self.stage, **{k: staged[k] for k in update.STAGE_FIELDS},
               'operation': 'promote', 'run': '50000000002'}
        return update.execute(self.cloud, TARGET, req, self.proof)

    def test_stage_promote_and_read_back_all_four_despite_old_ready_pointer(self):
        staged = update.execute(self.cloud, TARGET, self.stage, self.proof)
        self.history.assert_called_once_with(self.stage, candidate=lane.CANDIDATE, source=lane.CANDIDATE,
                                             runs=lane.RUNS, jobs=lane.JOBS)
        observed = update.execute(self.cloud, TARGET, self.inspect_request)
        self.assertIn(lane.INTENT, observed['objects'])
        for c, state in observed['services'].items():
            self.assertTrue(state['configurationAndAccessVerified'])
            self.assertEqual(state['latestRevision'], lane.name(c))
            self.assertEqual(state['latestImage'], self.manifest['images'][c])
            self.assertEqual(next(iter(state['traffic'].values()))['identity'], 'baseline')
        self.assertEqual(self.promote(staged)['status'], 'DEV_UPDATE_PROMOTED')
        observed = update.execute(self.cloud, TARGET, self.inspect_request)
        for c, state in observed['services'].items():
            self.assertTrue(state['configurationAndAccessVerified'])
            self.assertEqual(set(state['traffic']), {lane.name(c)})
            self.assertEqual(state['traffic'][lane.name(c)]['percent'], 100)
        self.assertEqual([(cmd[2], cmd[3]) for cmd in self.cloud.writes()],
                         [(op, service(c)) for op in ('update', 'update-traffic') for c in lane.release.ORDER])

    def test_bad_raw_intent_digest_and_missing_proof_stop_before_reservation(self):
        original_writes = self.cloud.writes()
        with self.assertRaisesRegex(lane.planner.DevError, 'EXACT_RELEASE_REQUIRED'):
            update.execute(self.cloud, TARGET, self.stage, {})
        self.pin['sha256'] = '0' * 64
        with self.assertRaisesRegex(lane.planner.DevError, 'OBJECT_DIGEST_MISMATCH'):
            update.execute(self.cloud, TARGET, self.stage, self.proof)
        self.assertIsNone(self.cloud.receipt_generation(lane.key(lane.INTENT)))
        self.assertEqual(self.cloud.writes(), original_writes)

    def test_stripped_stage_marker_or_changed_reservation_blocks_promotion_before_traffic(self):
        staged = update.execute(self.cloud, TARGET, self.stage, self.proof)
        path = update.RECEIPTS + lane.key('stage-verified')
        record = update.read_json(self.cloud, path, staged['stageGeneration'])
        for field in ('ciEvidence', 'syntheticRecovery', 'reservationGeneration'):
            with self.subTest(field=field):
                changed = deepcopy(record)
                if field == 'reservationGeneration':
                    changed['syntheticRecovery']['generation'] = '999999'
                else:
                    del changed[field]
                self.cloud.put(path, staged['stageGeneration'], changed)
                with self.assertRaisesRegex(lane.planner.DevError, 'RECOVERY_PROMOTION_(EVIDENCE|RESERVATION)_CHANGED'):
                    self.promote({**staged, 'stageSha256': lane.planner.digest(changed)})
                self.assertIsNone(self.cloud.receipt_generation(lane.key('promote-intent')))
                self.assertFalse(any(cmd[2] == 'update-traffic' for cmd in self.cloud.writes()))

    def test_lost_update_acknowledgement_is_inspectable_and_never_replayed(self):
        run = self.cloud.run
        def lose_result(*args):
            result = run(*args)
            if args[:4] == ('run', 'services', 'update', service('preview')):
                raise lane.planner.PlanCommandFailure('FIXTURE_RESPONSE_LOST')
            return result
        with patch.object(self.cloud, 'run', side_effect=lose_result), self.assertRaisesRegex(
                lane.planner.PlanCommandFailure, 'RESPONSE_LOST'):
            update.execute(self.cloud, TARGET, self.stage, self.proof)
        observed = update.execute(self.cloud, TARGET, self.inspect_request)
        self.assertIn(lane.INTENT, observed['objects'])
        self.assertEqual({c: state['latestIdentity'] for c, state in observed['services'].items()},
                         {'coach': 'candidate', 'preview': 'candidate', 'gateway': 'baseline', 'app': 'baseline'})
        with self.assertRaisesRegex(lane.planner.DevError, 'LATCH_CHANGED'):
            update.execute(self.cloud, TARGET, self.stage, self.proof)
        self.assertEqual(len(self.cloud.writes()), 2)
        self.assertIsNone(self.cloud.receipt_generation(lane.key('stage-verified')))


class RecoverySourceTests(unittest.TestCase):
    def test_recovery_source_cannot_prepare_build_activate_or_use_fixed_route(self):
        request = {'candidate': lane.CANDIDATE, 'source': update.environment_github.dev_feedback.INTERRUPTED_PROMOTION_BASE, 'operation': 'stage'}
        api = Mock()
        g = lane.images.environment_github
        with patch.object(g.dev_feedback, 'synthetic_stage_recovery_controller', return_value=True), \
             patch.object(lane.images.protected, 'current_main'):
            self.assertEqual(lane.images.verify_update_candidate(request, api), 'release')
            self.assertEqual(lane.images.verify_update_candidate({**request, 'operation': 'promote'}, api), 'release')
            for extra, options in (({'operation': 'prepare'}, {}), ({'operation': 'provider-plan'}, {}),
                                   ({'servicesRetry': True}, {}), ({}, {'provider_preflight': True}),
                                   ({}, {'fixed_controller': 'c' * 40})):
                with self.subTest(extra=extra, options=options), self.assertRaises(lane.planner.DevError):
                    lane.images.verify_update_candidate({**request, **extra}, api, **options)

    def test_unregistered_successor_cannot_authorize_stage(self):
        request = {'candidate': lane.CANDIDATE, 'source': update.environment_github.dev_feedback.INTERRUPTED_PROMOTION_BASE, 'operation': 'stage'}
        g = lane.images.environment_github
        with patch.object(g.dev_feedback, 'SYNTHETIC_STAGE_RECOVERY_CHECKPOINT', None):
            with self.assertRaisesRegex(lane.planner.DevError, 'RECOVERY_CONTROLLER_REQUIRED'):
                lane.images.verify_update_candidate(request, Mock())


if __name__ == '__main__':
    unittest.main()
