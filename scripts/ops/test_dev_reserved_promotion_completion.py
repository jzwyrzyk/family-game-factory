"""Use the existing in-memory Cloud Run fixture for both reserved outcomes."""
import unittest
from unittest.mock import patch

import dev_reserved_promotion_completion as recovery
import dev_runtime_update as update
import test_dev_interrupted_promotion_completion as original


class ReservedCompletion(unittest.TestCase):
    def setUp(self):
        case = original.ForwardCompletionTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.case = case
        self.cloud = case.cloud
        case.before_write = lambda: (_ for _ in ()).throw(update.planner.DevError('fixture interruption'))
        with self.assertRaisesRegex(update.planner.DevError, 'fixture interruption'):
            case.complete()
        case.before_write = None
        generation = case.gen(recovery.incident.MARKER)
        record = update.read_json(self.cloud, update.RECEIPTS + recovery.stage.key(recovery.incident.MARKER), generation)
        ref = {'generation': generation, 'sha256': update.planner.digest(record)}
        self.enterContext(patch.object(recovery.reserved, 'RESERVATION', ref))
        self.enterContext(patch.object(recovery.reserved, 'authenticate', return_value=(case.inspection, record)))
        self.proof = {'runId': 77}
        self.current = self.enterContext(patch.object(recovery, 'current_controller_proof', return_value=self.proof))
        self.request = {**case.request, 'source': 'e' * 40, 'run': '50000000006'}
        self.generation = generation

    def complete(self):
        return update.execute(self.cloud, original.synthetic.TARGET, self.request,
                              {**self.case.setup.proof, 'reservedControllerCI': self.proof})

    def test_app_only_reuses_original_and_stops_replay(self):
        result = self.complete()
        self.assertTrue(result['promotionRecovery']['appCommandIssued'])
        self.assertEqual(self.case.gen(recovery.incident.MARKER), self.generation)
        with self.assertRaises(update.planner.DevError):
            self.complete()
        self.assertEqual(len(self.cloud.writes()), len(self.case.initial_writes) + 1)

    def test_lost_ack_seals_without_second_command(self):
        self.case.after_write = lambda: (_ for _ in ()).throw(update.planner.DevError('lost acknowledgement'))
        with self.assertRaisesRegex(update.planner.DevError, 'lost acknowledgement'):
            self.complete()
        self.assertIsNone(self.case.gen('promote-verified'))
        self.case.after_write = None
        self.request['run'] = '50000000007'
        self.assertFalse(self.complete()['promotionRecovery']['appCommandIssued'])
        self.assertEqual(len(self.cloud.writes()), len(self.case.initial_writes) + 1)

    def test_changed_controller_blocks_before_write(self):
        self.current.return_value = {'runId': 78}
        with self.assertRaisesRegex(update.planner.DevError, 'CONTROLLER_CI_CHANGED'):
            self.complete()
        self.assertEqual(self.cloud.writes(), self.case.initial_writes)

    def test_last_moment_uid_change_blocks_write(self):
        self.case.before_write = lambda: self.cloud.services['jems-dev-app']['metadata'].update(uid='other')
        with self.assertRaises(update.planner.DevError):
            self.complete()
        self.assertEqual(self.cloud.writes(), self.case.initial_writes)
        self.assertIsNone(self.case.gen('promote-verified'))

    def test_read_delay_accepts_three_seconds_and_rejects_ambiguous_headers(self):
        github = update.environment_github
        for headers, expected in (('Retry-After: 3', 3), ('Retry-After: 4', None),
                                  ('Retry-After: 3\nRetry-After: 1', None),
                                  ('Retry-After: 3\nX-RateLimit-Remaining: 0', None)):
            with self.assertRaises(github.GitHubHTTPError) as error:
                github.GitHub._response('HTTP/2 503\n' + headers + '\n\n{}', False)
            self.assertEqual(error.exception.retry_delay, expected)
