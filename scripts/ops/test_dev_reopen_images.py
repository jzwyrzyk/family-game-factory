"""Exact #279 source, associated artwork receipts and first-attempt push provenance."""
import copy
import unittest
from unittest.mock import patch

import dev_runtime_images as images
import test_dev_repair_qualification as previous


class DrawingReopenImageTests(unittest.TestCase):
    def setUp(self):
        previous.RepairQualificationTests.setUp(self)
        github = images.environment_github
        patch.object(github, 'DEV_ARTWORK_BASE', previous.LEGACY).start()
        self.predecessor = patch.object(github, 'is_drawing_save_merge', return_value=False).start()
        self.reopen = patch.object(github, 'is_drawing_reopen_merge', return_value=True).start()
        native = self.job('auth-contract')
        storage = native['steps'][0]
        for index, name in enumerate((images.PRIVATE_ENTRY_STEP, images.ARTWORK_STEP, images.PARENT_RECOVERY_STEP), 21):
            native['steps'].append({**storage, 'name': name, 'number': index})
        self.hashes.update(sourceTree='d' * 40, receiptArtifactId=467, receiptArchiveSha256='sha256:' + 'a' * 64,
                           buildSha256='sha256:' + 'b' * 64)
        self.artifact = {'id': 467, 'digest': self.hashes['receiptArchiveSha256']}
        self.suite = {'id': 'creation-art', 'status': 'success', 'sourceSha': previous.REPAIR,
                      'buildSha256': self.hashes['buildSha256'],
                      'commands': [{'command': list(command), 'exitCode': 0} for command in images.REOPEN_COMMANDS]}
        self.receipt = {'sourceSha': previous.REPAIR, 'runId': 200, 'runAttempt': 1,
                        'identity': {'sourceSha': previous.REPAIR, 'sourceTree': self.hashes['sourceTree']},
                        'buildSha256': self.hashes['buildSha256'], 'suites': [self.suite]}
        self.archive = patch.object(images.ci_evidence, 'read_receipt', return_value=(self.receipt, self.artifact)).start()

    def job(self, name):
        row = next(row for row in self.rows if row['name'] == name)
        return self.records[f"{previous.PREFIX}/actions/jobs/{row['id']}"]

    def verify(self):
        return images.repaired_ci(previous.REQUEST, self.api)

    def test_279_earns_its_own_marker_and_exact_aggregate_command_receipts(self):
        proof = self.verify()
        self.assertNotIn('drawingSaveRelease', proof)
        self.assertEqual(proof['drawingReopenRelease'], previous.REPAIR)
        self.assertEqual(proof['drawingReopenRegressions'], {
            'suiteId': 'creation-art',
            'commands': [['node', 'tests/sketch-recovery.cjs'], ['node', 'tests/crayon-revision-browser.cjs']],
            'runId': 200, 'receiptArtifactId': 467, 'receiptArchiveSha256': self.artifact['digest']})
        self.assertEqual(proof['nativeWebKitStorage']['runId'], 203)
        for name in ('privateEntryWebKit', 'artworkContinuityWebKit', 'drawingParentJourneys'):
            self.assertEqual(proof[name]['jobId'], proof['nativeWebKitStorage']['jobId'])
        self.reopen.assert_called_once_with(self.api, previous.REPAIR)
        self.full.assert_called_once()

    def test_rejection_of_stale_tree_source_run_and_substituted_archive(self):
        bad_values = [
            (self.receipt, 'runId', 203), (self.receipt, 'runAttempt', 2),
            (self.receipt, 'sourceSha', previous.SOURCE), (self.receipt['identity'], 'sourceTree', 'f' * 40),
            (self.receipt['identity'], 'sourceSha', previous.LEGACY), (self.artifact, 'id', 468),
            (self.artifact, 'digest', 'sha256:' + 'f' * 64), (self.receipt, 'buildSha256', 'sha256:' + 'c' * 64),
        ]
        for record, field, value in bad_values:
            with self.subTest(field=field, value=value), patch.dict(record, {field: value}), self.assertRaisesRegex(
                    images.planner.DevError, 'DEV_IMAGE_REOPEN_RECEIPT_MISMATCH'):
                self.verify()

    def test_exact_eligible_merge_and_existing_276_marker_are_independent(self):
        self.reopen.return_value = False
        with self.assertRaisesRegex(images.planner.DevError, 'DRAWING_MERGE_UNVERIFIED'):
            self.verify()
        self.archive.assert_not_called()
        self.predecessor.return_value = True
        self.reopen.reset_mock()
        proof = self.verify()
        self.assertEqual(proof['drawingSaveRelease'], previous.REPAIR)
        self.assertNotIn('drawingReopenRelease', proof)
        self.assertNotIn('drawingReopenRegressions', proof)
        self.reopen.assert_not_called()
        self.archive.assert_not_called()

    def test_no_partial_skipped_duplicate_or_foreign_art_receipt(self):
        for record, field, value in [
            (self.receipt, 'suites', []), (self.receipt, 'suites', [self.suite, self.suite]),
            (self.suite, 'id', 'creative'), (self.suite, 'status', 'failure'),
            (self.suite, 'sourceSha', previous.SOURCE), (self.suite, 'buildSha256', 'sha256:' + 'c' * 64),
        ]:
            with self.subTest(field=field), patch.dict(record, {field: value}), self.assertRaisesRegex(
                    images.planner.DevError, 'REOPEN_ART_SUITE_UNVERIFIED'):
                self.verify()
        for command in self.suite['commands']:
            for replacement in ([], [command, command], [{**command, 'exitCode': 1}], [{**command, 'exitCode': False}],
                                [{**command, 'command': ['node', 'tests/unreviewed.cjs']}]):
                changed = [item for item in self.suite['commands'] if item is not command] + replacement
                with self.subTest(command=command['command'], replacement=replacement), patch.dict(
                        self.suite, commands=changed), self.assertRaisesRegex(images.planner.DevError, 'REOPEN_ART_COMMAND_UNVERIFIED'):
                    self.verify()

    def test_new_art_proof_never_replaces_ruleset_or_native_journeys(self):
        self.assertEqual(len(images.environment_github.CHECK_WORKFLOWS), 6)
        for name in [*images.environment_github.CHECK_WORKFLOWS, 'auth-contract']:
            rows = [row for row in self.rows if row['name'] != name]
            with self.subTest(check=name), patch.object(self.api, 'pages', return_value=rows), self.assertRaisesRegex(
                    images.planner.DevError, 'REQUIRED_CHECK_MISSING'):
                self.verify()
        native = self.job('auth-contract')
        for required in (images.NATIVE_STORAGE_STEP, images.PRIVATE_ENTRY_STEP, images.ARTWORK_STEP, images.PARENT_RECOVERY_STEP):
            steps = [step for step in native['steps'] if step['name'] != required]
            with self.subTest(step=required), patch.dict(native, steps=steps), self.assertRaisesRegex(
                    images.planner.DevError, 'NOT_VERIFIED'):
                self.verify()
        with patch.dict(native, run_attempt=2), self.assertRaisesRegex(images.planner.DevError, 'FIRST_PUSH_REQUIRED'):
            self.verify()
        self.archive.assert_not_called()

    def test_current_operator_cannot_revert_repair_or_swap_its_regressions(self):
        github = images.environment_github
        files = {path: ('100644', 'blob', new) for path, (_, new) in github.DEV_REOPEN_BLOBS.items()}
        for path in ('src/drawing/png-replay.ts', 'tests/sketch-gpu-replay.cjs', 'docs/drawings/DRAFT_PROTECTION.md'):
            for changed in [('100755', 'blob', files[path][2]), ('100644', 'blob', 'd' * 40), None]:
                current = dict(files)
                if changed:
                    current[path] = changed
                else:
                    del current[path]
                self.files.side_effect = [files, current]
                with self.subTest(path=path, changed=changed), self.assertRaisesRegex(
                        images.planner.DevError, 'OPERATOR_CHANGED_APPLICATION'):
                    images.verify_update_candidate(previous.REQUEST, self.api)

    def test_source_change_after_ci_or_forged_native_job_fails_closed(self):
        self.identity.return_value = False
        with self.assertRaisesRegex(images.planner.DevError, 'REVIEWED_REPAIR_REQUIRED'):
            self.verify()
        self.identity.return_value = True
        rows = copy.deepcopy(self.rows)
        next(row for row in rows if row['name'] == 'auth-contract')['details_url'] = 'https://example.invalid/other/job'
        with patch.object(self.api, 'pages', return_value=rows), self.assertRaisesRegex(
                images.planner.DevError, 'REQUIRED_CHECK_UNVERIFIED'):
            self.verify()
        self.archive.assert_not_called()


if __name__ == '__main__':
    unittest.main()
