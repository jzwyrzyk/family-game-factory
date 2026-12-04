"""Verify the stacked #294 application and #295 caller through their protected main syncs."""
import unittest
from copy import deepcopy
from unittest.mock import patch

import test_dev_design_qualification as design

f, g, file, ident = design.f, design.g, design.file, design.ident
PR, CONTROL_PR = 997, 998
APP_PARENT, HEAD, CALLER_PARENT, CALLER, QUALIFIER, RUNTIME_FIX, CONTROL_SYNC, INSTALLED, SYNC, MERGED, LATER = [
    ident('approved-' + name) for name in ('app-parent', 'app', 'caller-parent', 'caller', 'qualifier', 'runtime-fix',
                                           'control-sync', 'installed', 'sync', 'merged', 'later')]
APP = 'server/beta/worker.ts'
CALLER_PATH = '.github/workflows/jems-dev-runtime-update.yml'


class ApprovedQualification(unittest.TestCase):
    def setUp(self):
        prior = design.DesignQualification()
        prior.setUp()
        self.addCleanup(prior.doCleanups)
        self.api = api = prior.api
        # These existing operational files predate every release in this fixture.
        for tree in api.trees.values():
            for path in f.APPROVED_RUNTIME_PATHS - f.APPROVED_QUALIFIER_PATHS:
                tree.setdefault(path, file(ident('original ' + path)))
        api.parents.update({APP_PARENT: [design.HEAD], HEAD: [APP_PARENT], CALLER_PARENT: [design.CONTROL],
                            CALLER: [CALLER_PARENT], QUALIFIER: [CALLER], RUNTIME_FIX: [QUALIFIER],
                            CONTROL_SYNC: [RUNTIME_FIX, design.MERGED],
                            INSTALLED: [design.MERGED, CONTROL_SYNC], SYNC: [HEAD, INSTALLED],
                            MERGED: [INSTALLED, SYNC], LATER: [MERGED]})
        for sha in (APP_PARENT, HEAD, CALLER_PARENT, CALLER, QUALIFIER, RUNTIME_FIX, CONTROL_SYNC, INSTALLED, SYNC, MERGED, LATER):
            api.tree_ids[sha] = ident('tree-' + sha)
        api.tree_ids[INSTALLED] = api.tree_ids[CONTROL_SYNC]
        api.tree_ids[MERGED] = api.tree_ids[SYNC]
        app = {**api.tree(design.HEAD), APP: file(ident('new app'))}
        del app['scripts/child-tool']
        original = api.tree(design.CONTROL)
        caller = {**original, CALLER_PATH: file(ident('published caller'))}
        caller_registry = deepcopy(api.successor_registry)
        caller_registry['areas'][-1]['reviewReason'] = 'Reviewed exact caller'
        caller[f.REGISTRY] = file(api.blob(caller_registry))
        qualifier = {**caller, **{path: file(ident('reviewed ' + path)) for path in f.APPROVED_QUALIFIER_PATHS}}
        caller_registry['areas'][-1]['reviewReason'] = 'Reviewed exact qualification'
        qualifier[f.REGISTRY] = file(api.blob(caller_registry))
        reviewed = {**qualifier, **{path: file(ident('runtime fix ' + path)) for path in f.APPROVED_RUNTIME_FIX_PATHS}}
        caller_registry['areas'][-1]['reviewReason'] = 'Reviewed exact runtime predecessor'
        reviewed[f.REGISTRY] = file(api.blob(caller_registry))
        runtime_delta = g._file_delta(qualifier, reviewed)
        runtime_digest = f.blob_digest({p: runtime_delta[p] for p in f.APPROVED_RUNTIME_BLOB_PATHS})
        protected = api.tree(design.MERGED)
        installed = {**protected, **{p: reviewed[p] for p in g._file_delta(original, reviewed) if p != f.REGISTRY}}
        integrated = {**installed, APP: app[APP], f.REGISTRY: app[f.REGISTRY]}
        del integrated['scripts/child-tool']
        for sha, tree in ((HEAD, app), (CALLER, caller), (QUALIFIER, qualifier), (RUNTIME_FIX, reviewed), (INSTALLED, installed),
                          (MERGED, integrated), (LATER, {**integrated, 'docs/operations/current.md': file(ident('later'))})):
            api.trees[api.tree_ids[sha]] = tree
        api.prs[CONTROL_PR] = api.pr(CONTROL_PR, f.APPROVED_CONTROL_BRANCH, design.MERGED, CONTROL_SYNC, INSTALLED)
        api.prs[PR] = api.pr(PR, f.APPROVED_BRANCH, INSTALLED, SYNC, MERGED)
        api.main = MERGED
        self.enterContext(patch.multiple(f, APPROVED_PR=PR, APPROVED_CONTROL_PR=CONTROL_PR, APPROVED_HEAD=HEAD,
                                         APPROVED_TREE=api.tree_ids[HEAD], APPROVED_HEAD_PARENT=APP_PARENT,
                                         APPROVED_PREDECESSOR=design.MERGED, APPROVED_PREDECESSOR_TREE=api.tree_ids[design.MERGED],
                                         APPROVED_CONTROL_BASE=design.CONTROL, APPROVED_CONTROL_BASE_TREE=api.tree_ids[design.CONTROL],
                                         APPROVED_CALLER=CALLER, APPROVED_CALLER_TREE=api.tree_ids[CALLER],
                                         APPROVED_CALLER_PARENT=CALLER_PARENT, APPROVED_QUALIFIER=QUALIFIER,
                                         APPROVED_QUALIFIER_TREE=api.tree_ids[QUALIFIER],
                                         APPROVED_RUNTIME_DELTA=runtime_digest,
                                         APPROVED_CALLER_DELTA=f.blob_digest(g._file_delta(original, caller)),
                                         APPROVED_DELTA=f.blob_digest(g._file_delta(api.tree(design.HEAD), app))))

    def verify(self):
        return f.release_verify_merge(g, self.api, f.approved_release(), MERGED)

    def test_exact_release_can_qualify_only_the_reviewed_main_merge(self):
        self.assertTrue(g.reviewed_dev_repair(self.api, MERGED))
        with patch.object(design.images, 'github', return_value={}), patch.object(design.images, 'candidate_record', return_value={
                'state': 'closed', 'merged': True, 'draft': False, 'merge': g.DEV_ONLY_MERGED_SOURCE}), \
                patch.object(design.images.protected, 'current_main'):
            self.assertEqual(design.images.verify_update_candidate({'source': LATER, 'candidate': MERGED}, self.api), 'release')
        for sha in (HEAD, CALLER, QUALIFIER, RUNTIME_FIX, CONTROL_SYNC, INSTALLED, SYNC, LATER):
            with self.subTest(sha=sha), self.assertRaises(g.GitHubError):
                f.release_verify_merge(g, self.api, f.approved_release(), sha)

    def test_test_held_for_installed_controls_before_app_merge_and_for_release_and_operators(self):
        for source in (INSTALLED, MERGED, LATER):
            self.api.main = source
            with self.subTest(source=source), self.assertRaises(g.StaticTestHeld):
                g._current_target(self.api, source)
        with patch.dict(self.api.prs[PR], state='open', merged=False):
            self.api.main = INSTALLED
            with self.assertRaises(g.StaticTestHeld):
                g._current_target(self.api, INSTALLED)
            self.api.main = MERGED
            with self.assertRaises(g.GitHubError) as caught:
                g._current_target(self.api, MERGED)
            self.assertNotIsInstance(caught.exception, g.StaticTestHeld)

    def test_malformed_graph_or_substituted_checkpoint_rejected(self):
        for sha in (HEAD, CALLER_PARENT, CALLER, QUALIFIER, RUNTIME_FIX, CONTROL_SYNC, INSTALLED, SYNC, MERGED, design.SYNC, design.MERGED):
            with self.subTest(sha=sha), patch.dict(self.api.parents, {sha: [ident('incorrect')]}), self.assertRaises(g.GitHubError):
                self.verify()
        for field in ('APPROVED_PREDECESSOR', 'APPROVED_PREDECESSOR_TREE', 'APPROVED_TREE', 'APPROVED_DELTA', 'APPROVED_CONTROL_BASE_TREE', 'APPROVED_CALLER_TREE',
                      'APPROVED_CALLER_DELTA', 'APPROVED_QUALIFIER_TREE', 'APPROVED_RUNTIME_DELTA'):
            with self.subTest(field=field), patch.object(f, field, ident('wrong')), self.assertRaises(g.GitHubError):
                self.verify()

    def test_control_sync_requires_one_direct_fix_on_the_published_qualifier(self):
        for sha, parents in ((CONTROL_SYNC, [QUALIFIER, design.MERGED]), (CONTROL_SYNC, [design.MERGED, RUNTIME_FIX]),
                             (RUNTIME_FIX, [CALLER]), (RUNTIME_FIX, [QUALIFIER, design.MERGED])):
            with self.subTest(sha=sha, parents=parents), patch.dict(self.api.parents, {sha: parents}), self.assertRaises(g.GitHubError):
                self.verify()
        with patch.dict(self.api.prs[design.PR], state='open', merged=False), self.assertRaises(g.GitHubError):
            self.verify()

    def test_runtime_fix_requires_the_exact_reviewed_files_and_runtime_blobs(self):
        tree = self.api.tree(RUNTIME_FIX)
        for path in f.APPROVED_RUNTIME_FIX_PATHS:
            with self.subTest(unchanged=path), patch.dict(tree, {path: self.api.tree(QUALIFIER)[path]}), \
                    self.assertRaisesRegex(g.GitHubError, 'RUNTIME_FIX_FILES_CHANGED'):
                self.verify()
        for path in f.APPROVED_RUNTIME_BLOB_PATHS:
            with self.subTest(substitution=path), patch.dict(tree, {path: file(ident('other runtime bytes'))}), \
                    self.assertRaisesRegex(g.GitHubError, 'RUNTIME_FIX_BLOBS_CHANGED'):
                self.verify()
        for path, row in ((f.MODULE, ('100755', 'blob', ident('wrong mode'))),
                          ('scripts/ops/dev_provider_controller.py', file(ident('unreviewed control')))):
            with self.subTest(path=path), patch.dict(tree, {path: row}), \
                    self.assertRaisesRegex(g.GitHubError, 'RUNTIME_FIX_FILES_CHANGED'):
                self.verify()

    def test_sync_and_protected_merge_must_have_the_same_tree_id(self):
        for sync in (CONTROL_SYNC, SYNC):
            alternate = ident('different-tree-' + sync)
            with self.subTest(sync=sync), patch.dict(self.api.trees, {alternate: self.api.tree(sync)}), \
                    patch.dict(self.api.tree_ids, {sync: alternate}), self.assertRaisesRegex(g.GitHubError, 'SYNC_CHANGED'):
                self.verify()

    def test_actual_protected_pr_identity_and_final_rereads_are_required(self):
        for number in (design.PR, design.CONTROL_PR, PR, CONTROL_PR):
            record = self.api.prs[number]
            for row, change in ((record, {'state': 'open'}), (record, {'merge_commit_sha': LATER}),
                                (record['head'], {'ref': 'foreign'}), (record['base'], {'ref': 'develop'}),
                                (record['head']['repo'], {'id': 42})):
                with self.subTest(number=number, change=change), patch.dict(row, change), self.assertRaises(g.GitHubError):
                    self.verify()
        def change_after_read(number, count, record):
            if number == CONTROL_PR and count == 2:
                record['merge_commit_sha'] = LATER
        self.api.reads.clear()
        self.api.on_read = change_after_read
        with self.assertRaises(g.GitHubError):
            self.verify()

    def test_qualifier_or_either_sync_cannot_import_other_bytes_permissions_or_registry(self):
        for sha, path, row in ((QUALIFIER, 'src/unreviewed.ts', file(ident('extra'))),
                               (QUALIFIER, f.MODULE, ('100755', 'blob', ident('executable'))),
                               (INSTALLED, APP, file(ident('injected app'))), (INSTALLED, CALLER_PATH, file(ident('other workflow'))),
                               (MERGED, APP, ('120000', 'blob', ident('symlink'))),
                               (MERGED, 'scripts/child-tool', file(ident('restored deletion')))):
            with self.subTest(sha=sha, path=path), patch.dict(self.api.tree(sha), {path: row}), self.assertRaises(g.GitHubError):
                self.verify()
        for sha in (QUALIFIER, RUNTIME_FIX, INSTALLED, MERGED):
            with self.subTest(sha=sha), patch.dict(self.api.tree(sha), {f.REGISTRY: file(self.api.blob({'version': 0}))}), \
                    self.assertRaises(g.GitHubError):
                self.verify()

    def test_application_cannot_supply_authority_and_operator_cannot_replace_inherited_owned_diagnostic(self):
        for path in (f.MODULE, 'scripts/ops/dev_provider_controller.py', CALLER_PATH, 'scripts/deployment/reviewed-dev-runtime-policy.json'):
            with patch.dict(self.api.tree(HEAD), {path: file(ident('injected authority'))}):
                changed = f.blob_digest(g._file_delta(self.api.tree(design.HEAD), self.api.tree(HEAD)))
                with self.subTest(path=path), patch.object(f, 'APPROVED_DELTA', changed), self.assertRaisesRegex(g.GitHubError, 'AUTHORITY_OVERLAP'):
                    self.verify()
        for path in {APP, design.OWNED_EVIDENCE, CALLER_PATH, f.MODULE} | f.APPROVED_RUNTIME_PATHS:
            with self.subTest(path=path), patch.dict(self.api.tree(LATER), {path: file(ident('other app'))}):
                self.assertFalse(f.operator_matches(g, self.api, MERGED, LATER))
                self.api.main = LATER
                with self.assertRaises(g.GitHubError) as caught:
                    g._current_target(self.api, LATER)
                self.assertNotIsInstance(caught.exception, g.StaticTestHeld)


class ApprovedImageEvidence(unittest.TestCase):
    job = design.DesignImageEvidence.job
    verify = design.DesignImageEvidence.verify

    def setUp(self):
        design.DesignImageEvidence.setUp(self)
        self.enterContext(patch.object(f, "FORWARD_BASE", design.repair.REPAIR))
        self.records[f'{g.PREFIX}/git/commits/{design.SYNC}']['parents'][0]['sha'] = f.APPROVED_HEAD

    def test_same_first_main_push_connected_art_webkit_and_device_inputs_required(self):
        proof = self.verify()
        self.assertEqual(proof['approvedApplicationRelease'], proof['sourceHeadSha'])
        self.assertNotIn('designIntentRelease', proof)
        self.assertNotIn('mobileFeedbackRelease', proof)
        self.assertEqual(proof['testedSha'], proof['sourceHeadSha'])
        self.assertEqual(proof['runAttempt'], 1)
        self.assertEqual(proof['designTwoDeviceWebKit']['selectedInputs'], design.images.DESIGN_STORAGE_INPUTS)
        self.assertEqual(proof['designOriginalArtworkWebKit']['stepName'], design.images.DESIGN_ARTWORK_STEP)
        self.assertEqual(proof['designConnectedArt']['receiptArchiveSha256'], proof['receiptArchiveSha256'])
        for changes in ({'conclusion': 'skipped'}, {'name': 'similar step'}):
            with self.subTest(changes=changes), patch.dict(self.step, changes), self.assertRaises(design.images.planner.DevError):
                self.verify()
        with patch.dict(self.art['commands'][0], exitCode=1), self.assertRaises(design.images.planner.DevError):
            self.verify()


    def test_forward_source_requires_its_own_native_blob_and_all_original_successes(self):
        images = design.images
        self.records[f'{g.PREFIX}/git/commits/{design.SYNC}']['parents'][0]['sha'] = f.FORWARD_HEAD
        self.enterContext(patch.object(f, "forward_pr_number", return_value=f.FORWARD_PR))
        self.enterContext(patch.object(f, "FORWARD_BASE", ident("distinct failed source")))
        with self.assertRaisesRegex(images.planner.DevError, "STORAGE_SELECTION_CHANGED"):
            self.verify()
        self.files.return_value[images.NATIVE_WORKFLOW] = file(f.FORWARD_NATIVE_BLOB)
        evidence = self.verify()
        self.assertEqual(evidence[images.APPROVED_PROOF], design.repair.REPAIR)
        expected = {**images.DESIGN_STORAGE_INPUTS, images.NATIVE_WORKFLOW: f.FORWARD_NATIVE_BLOB}
        self.assertEqual(evidence['designTwoDeviceWebKit']['selectedInputs'], expected)
        job = self.job('Documentation references')
        for value in ({'conclusion': 'cancelled'}, {'run_attempt': 2}):
            with self.subTest(value=value), patch.dict(job, value), self.assertRaises(images.planner.DevError):
                self.verify()
        with patch.dict(self.step, conclusion='skipped'), self.assertRaises(images.planner.DevError):
            self.verify()


if __name__ == '__main__':
    unittest.main()
