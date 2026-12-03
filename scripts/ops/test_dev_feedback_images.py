"""The collated #281 release needs complete first-push evidence before any paid work."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import dev_runtime_images as images
import test_dev_feedback_qualification as source
import test_dev_repair_qualification as previous
import test_dev_reopen_images as reopen


class FeedbackImageEvidence(unittest.TestCase):
    job = reopen.DrawingReopenImageTests.job
    verify = reopen.DrawingReopenImageTests.verify

    def setUp(self):
        reopen.DrawingReopenImageTests.setUp(self)
        self.reopen.return_value = False
        # This fixture represents the historical mobile merge, before the design checkpoint.
        self.records[f'{previous.PREFIX}/git/commits/{previous.REPAIR}'] = {'sha': previous.REPAIR, 'parents': []}
        self.feedback = self.enterContext(patch.object(images.environment_github, 'is_mobile_feedback_merge', return_value=True))

    def test_exact_feedback_marker_retains_every_digest_bound_journey(self):
        proof = self.verify()
        self.assertEqual(proof['mobileFeedbackRelease'], previous.REPAIR)
        self.assertNotIn('drawingSaveRelease', proof)
        self.assertNotIn('drawingReopenRelease', proof)
        self.assertEqual(proof['drawingReopenRegressions'], {
            'suiteId': 'creation-art', 'commands': [list(command) for command in images.REOPEN_COMMANDS],
            'runId': 200, 'receiptArtifactId': 467, 'receiptArchiveSha256': self.artifact['digest']})
        self.assertEqual(proof['nativeWebKitStorage']['runId'], 203)
        for name in ('privateEntryWebKit', 'artworkContinuityWebKit', 'drawingParentJourneys'):
            self.assertEqual(proof[name]['jobId'], proof['nativeWebKitStorage']['jobId'])
        self.feedback.assert_called_once_with(self.api, previous.REPAIR)
        self.full.assert_called_once_with(self.api, previous.REPAIR, 'release', None,
                                          review_profile_path=images.ci_evidence.RUNTIME_REVIEW_PROFILE)

    def test_each_required_check_and_every_native_step_remain_mandatory(self):
        reopen.DrawingReopenImageTests.test_new_art_proof_never_replaces_ruleset_or_native_journeys(self)

    def test_receipt_source_tree_run_build_and_archive_must_match(self):
        reopen.DrawingReopenImageTests.test_rejection_of_stale_tree_source_run_and_substituted_archive(self)

    def test_partial_duplicate_foreign_or_failed_artwork_commands_are_rejected(self):
        reopen.DrawingReopenImageTests.test_no_partial_skipped_duplicate_or_foreign_art_receipt(self)

    def test_documentation_review_requires_successful_exact_first_main_push(self):
        row = next(row for row in self.rows if row['name'] == 'Documentation references')
        job = self.records[f"{previous.PREFIX}/actions/jobs/{row['id']}"]
        run = self.records[f"{previous.PREFIX}/actions/runs/{job['run_id']}"]
        for record, key, bad in ((row, 'conclusion', 'failure'), (job, 'head_sha', previous.SOURCE),
                                  (job, 'run_attempt', 2), (run, 'event', 'pull_request'),
                                  (run, 'event', 'workflow_dispatch'), (run, 'head_branch', 'other'),
                                  (run, 'head_sha', previous.SOURCE), (run, 'run_attempt', 2)):
            with self.subTest(key=key, bad=bad), patch.dict(record, {key: bad}), self.assertRaises(images.planner.DevError):
                self.verify()
        self.archive.assert_not_called()

    def test_latest_failed_check_and_skipped_native_step_cannot_reuse_old_success(self):
        native = self.job('auth-contract')
        for step in native['steps']:
            with self.subTest(step=step['name']), patch.dict(step, conclusion='skipped'), self.assertRaises(images.planner.DevError):
                self.verify()
        for name in [*images.environment_github.CHECK_WORKFLOWS, 'auth-contract']:
            row = next(row for row in self.rows if row['name'] == name)
            with self.subTest(check=name), patch.object(self.api, 'pages', return_value=[*self.rows, {**row, 'id': 999, 'conclusion': 'failure'}]), self.assertRaises(images.planner.DevError):
                self.verify()
        self.archive.assert_not_called()

    def test_ineligible_merge_or_source_drift_cannot_receive_release_proof(self):
        self.feedback.return_value = False
        with self.assertRaisesRegex(images.planner.DevError, 'DRAWING_MERGE_UNVERIFIED'):
            self.verify()
        self.feedback.return_value = True
        self.identity.return_value = False
        with self.assertRaisesRegex(images.planner.DevError, 'REVIEWED_REPAIR_REQUIRED'):
            self.verify()
        self.archive.assert_not_called()

    def test_main_drift_after_ci_stops_before_receipt_or_paid_build(self):
        self.current.side_effect = images.planner.DevError('CURRENT_MAIN_CHANGED')
        with self.assertRaisesRegex(images.planner.DevError, 'CURRENT_MAIN_CHANGED'):
            self.verify()
        self.archive.assert_not_called()
        self.current.side_effect = None
        with patch.object(images, 'source_api', return_value=self.api):
            previous.RepairQualificationTests.test_paid_image_group_rechecks_ci_before_its_create_only_intent(self)


class FeedbackOperatorSource(unittest.TestCase):
    def setUp(self):
        source.FeedbackQualification.setUp(self)
        self.enterContext(patch.object(images, 'github', return_value=previous.original_pr()))
        self.current = self.enterContext(patch.object(images.protected, 'current_main'))
        self.request = {'candidate': source.MERGED, 'source': source.LATER}

    def test_exact_application_and_control_composition_qualifies(self):
        self.assertEqual(images.verify_update_candidate(self.request, self.api), 'release')
        self.assertEqual(self.current.call_count, 2)
        self.assertEqual(images.verify_update_candidate({**self.request, 'source': source.MERGED}, self.api), 'release')

    def test_later_operator_cannot_change_reviewed_app_or_its_mode(self):
        for path in ('src/studio/ui.ts', 'public/practice.webp'):
            for after in (source.file(source.ident('other content')), ('100755', 'blob', self.api.tree(source.LATER)[path][2])):
                with self.subTest(path=path, after=after), patch.dict(self.api.tree(source.LATER), {path: after}), self.assertRaisesRegex(
                        images.planner.DevError, 'OPERATOR_CHANGED_APPLICATION'):
                    images.verify_update_candidate(self.request, self.api)
        changed = deepcopy(self.api.app_registry)
        changed['areas'][1]['sources'] = ['other/**']
        with patch.dict(self.api.tree(source.LATER), {source.f.REGISTRY: source.file(self.api.blob(changed))}), self.assertRaisesRegex(
                source.g.GitHubError, 'REGISTRY_UNVERIFIED'):
            images.verify_update_candidate(self.request, self.api)

    def test_final_main_recheck_and_ancestry_are_required(self):
        self.current.side_effect = [None, images.planner.DevError('CURRENT_MAIN_CHANGED')]
        with self.assertRaisesRegex(images.planner.DevError, 'CURRENT_MAIN_CHANGED'):
            images.verify_update_candidate(self.request, self.api)
        self.current.side_effect = None
        with self.assertRaisesRegex(images.planner.DevError, 'NOT_IN_HELD_MAIN'):
            images.verify_update_candidate({**self.request, 'source': source.FOREIGN}, self.api)


if __name__ == '__main__':
    unittest.main()
