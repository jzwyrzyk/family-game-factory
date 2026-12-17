"""The historical clock is limited to three exact reviews of the fixed predecessor."""
import unittest
from unittest.mock import Mock, patch

import dev_runtime_update as update

g = update.environment_github
f = g.dev_feedback
ci = g.ci_evidence


class ReservedReview(unittest.TestCase):
    def setUp(self):
        self.api = Mock()
        self.history = f._ReservedArchive(self.api)
        self.now = ci.timestamp('2026-12-16T22:47:16Z')

    def test_historical_clock_is_scoped_and_current_release_keeps_real_clock(self):
        for number, (head, merge, when, run, artifact, digest) in f.RESERVED_HISTORY.items():
            pr = {'number': number, 'merge_commit_sha': merge, 'merged_at': when}
            row = {'id': artifact, 'digest': digest, 'name': 'arcade-validation-test-1',
                   'expired': False, 'expires_at': '2027-01-04T00:00:00Z'}
            args = (pr, head, {'id': run}, [row], self.now)
            self.assertEqual(f._review_clock(g, self.api, *args), self.now)
            self.assertEqual(f._review_clock(g, self.history, *args), ci.timestamp(when))
            for obj, change in ((row, {'id': 1}), (row, {'digest': 'sha256:' + '0'*64}),
                                (row, {'expired': True}), (row, {'expires_at': '2026-12-10T00:00:00Z'}),
                                (pr, {'merge_commit_sha': '0'*40}), (pr, {'merged_at': '2026-12-16T00:00:00Z'}),
                                (args[2], {'id': 1})):
                with patch.dict(obj, change), self.assertRaisesRegex(g.GitHubError, 'RESERVED_ARCHIVE_CHANGED'):
                    f._review_clock(g, self.history, *args)
        for number in (327, 329, 900):
            self.assertEqual(f._review_clock(g, self.history, {'number': number}, '', {}, [], self.now), self.now)

    def test_predecessor_is_fixed_and_preserves_new_checks(self):
        with patch.object(f, 'interrupted_promotion_controller', return_value=True) as check:
            self.assertFalse(f._review_repair_predecessor(g, self.api, 'x', 'a'*40, {}, verify_ci=True))
            check.assert_not_called()
            self.assertTrue(f._review_repair_predecessor(g, self.api, 'x', f.REVIEW_REPAIR_BASE, {}, verify_ci=True))
            self.assertIsInstance(check.call_args.args[1], f._ReservedArchive)
            self.assertTrue(check.call_args.kwargs['verify_ci'])

    def test_prior_failure_must_be_a_first_attempt_before_authentication(self):
        source = f.REVIEW_REPAIR_BASE
        common = dict(head_sha=source, run_attempt=1, status='completed', conclusion='failure')
        run = dict(common, id=49924227893, event='workflow_dispatch', head_branch='main',
                   workflow_id=update.recovery.WORKFLOW_ID, path=update.WORKFLOW_PATH,
                   display_title=f'DEV update promote {update.synthetic_recovery.CANDIDATE} on {source}',
                   actor={'id': 362406375}, triggering_actor={'id': 362406375},
                   repository={'id': 1458033181}, head_repository={'id': 1458033181})
        auth = 'Run google-github-actions/auth@c200f3691d83b41bf9bbd8638997a462592937ed'
        job = dict(common, id=153870670197, name='update', run_id=run['id'],
                   steps=[dict(name=name, status='completed', conclusion=result) for name, result in (
                       (update.recovery.PREFLIGHT_STEP, 'failure'), (auth, 'skipped'), (update.recovery.EXECUTE_STEP, 'skipped'))])
        self.api.request.side_effect = lambda path: job if '/jobs/' in path else run
        request = {'run': '49924227894'}
        with patch.object(update.protected, 'verify_owner_review') as review:
            update.verify_reserved_stop(self.api, request)
            review.assert_called_once_with('49924227893', environment=update.ENVIRONMENT)
            for item, change in ((request, {'run': '49924227893'}), (job, {'run_attempt': 2}),
                                 (run, {'head_sha': '0'*40}), (job['steps'][1], {'conclusion': 'success'}),
                                 (job['steps'][2], {'conclusion': 'failure'}), (job, {'steps': []})):
                with patch.dict(item, change), self.assertRaisesRegex(update.planner.DevError, 'PREFLIGHT_'):
                    update.verify_reserved_stop(self.api, request)

    def test_error_reporting_redacts_arbitrary_strings(self):
        for value, expected in (('CI_RUN_EXPIRED', 'CI_RUN_EXPIRED'), ('private data', 'EvidenceError')):
            report = update.failure_report(ci.EvidenceError(value))
            self.assertEqual(report['check'], expected)
            self.assertFalse(report['retryAuthorized'])
