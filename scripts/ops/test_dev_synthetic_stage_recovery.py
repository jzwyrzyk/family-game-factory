"""Offline contract tests for the dormant #321 recovery implementation."""
import unittest
from unittest.mock import Mock, patch

import dev_synthetic_stage_recovery as lane
from dev_contract import service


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


class RecoverySourceTests(unittest.TestCase):
    def test_recovery_source_cannot_prepare_build_activate_or_use_fixed_route(self):
        request = {'candidate': lane.CANDIDATE, 'source': 'b' * 40, 'operation': 'stage'}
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
        request = {'candidate': lane.CANDIDATE, 'source': 'b' * 40, 'operation': 'stage'}
        g = lane.images.environment_github
        with patch.object(g.dev_feedback, 'SYNTHETIC_STAGE_RECOVERY_CHECKPOINT', None):
            with self.assertRaisesRegex(lane.planner.DevError, 'RECOVERY_CONTROLLER_REQUIRED'):
                lane.images.verify_update_candidate(request, Mock())


if __name__ == '__main__':
    unittest.main()
