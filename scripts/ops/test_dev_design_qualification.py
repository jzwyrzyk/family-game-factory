"""Independent Operations source, exact app checkpoint, protected sync and static TEST hold."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import test_dev_feedback_successor as storage
import test_dev_feedback_qualification as previous
import dev_runtime_images as images
import test_dev_feedback_images as feedback_images
import test_dev_repair_qualification as repair

f, g, ident, file = storage.f, storage.g, storage.ident, storage.file
PR, CONTROL_PR = 995, 996
FIRST_CONTROL = ident('design-first-control')
HEAD, CONTROL, INSTALLED, SYNC, MERGED, LATER = [ident('design-' + name) for name in
                                                  ('head', 'control', 'installed', 'sync', 'merged', 'later')]
OWNED = 'src/game.ts'
OWNED_EVIDENCE = '.github/workflows/jems-dev-experience-audit.yml'
JOURNEY_READER = 'scripts/environments/dev_journey_evidence.py'


class Repository(storage.Repository):
    def __init__(self):
        super().__init__()
        self.parents.update({HEAD: [storage.MERGED], FIRST_CONTROL: [storage.MERGED], CONTROL: [FIRST_CONTROL], INSTALLED: [storage.MERGED, CONTROL],
                             SYNC: [HEAD, INSTALLED], MERGED: [INSTALLED, SYNC], LATER: [MERGED]})
        for sha in (HEAD, FIRST_CONTROL, CONTROL, INSTALLED, SYNC, MERGED, LATER):
            self.tree_ids[sha] = ident('tree-' + sha)
        self.tree_ids[CONTROL] = self.tree_ids[INSTALLED]
        self.tree_ids[SYNC] = self.tree_ids[MERGED]
        base = self.tree(storage.MERGED)
        app = {**base, OWNED: file(ident('game')), OWNED_EVIDENCE: file(ident('audit')),
               JOURNEY_READER: file(ident('read-only evidence collector'))}
        # Preserve a reviewed deletion as well as a new executable's exact mode.
        app.pop('src/studio/ui.ts')
        app['scripts/child-tool'] = ('100755', 'blob', ident('executable'))
        app_registry = deepcopy(self.successor_registry)
        app_registry['requiredDocuments'] = ['docs/design-intent.md']
        app[f.REGISTRY] = file(self.blob(app_registry))
        ctrl_registry = deepcopy(self.successor_registry)
        ctrl_registry['areas'][-1].update(reviewReason='Exact protected hold source')
        ctrl = {**base, **{path: file(ident('control-' + path)) for path in f.DESIGN_CONTROL_PATHS},
                f.REGISTRY: file(self.blob(ctrl_registry))}
        first = {**base, **{path: file(ident('first-control-' + path)) for path in f.DESIGN_INITIAL_CONTROL_PATHS},
                 f.REGISTRY: file(self.blob(ctrl_registry))}
        joined = {**app, **ctrl}
        for path, (_, after) in g._file_delta(base, app).items():
            if after is None:
                joined.pop(path)
            else:
                joined[path] = after
        joined_registry = deepcopy(app_registry)
        joined_registry['areas'][-1].update(reviewReason='Combined-source DEV admission')
        joined[f.REGISTRY] = file(self.blob(joined_registry))
        for sha, tree in ((HEAD, app), (FIRST_CONTROL, first), (INSTALLED, ctrl), (MERGED, joined),
                          (LATER, {**joined, 'docs/operations/receipt.md': file(ident('observed'))})):
            self.trees[self.tree_ids[sha]] = tree
        self.prs[PR] = self.pr(PR, f.DESIGN_BRANCH, INSTALLED, SYNC, MERGED)
        self.prs[CONTROL_PR] = self.pr(CONTROL_PR, f.DESIGN_CONTROL_BRANCH, storage.MERGED, CONTROL, INSTALLED)
        self.main = MERGED

    def pages(self, endpoint, key=None):
        if endpoint == f'{g.PREFIX}/commits/{INSTALLED}/pulls':
            return [deepcopy(self.prs[CONTROL_PR])]
        return super().pages(endpoint, key)


class DesignQualification(unittest.TestCase):
    def setUp(self):
        self.api = Repository()
        self.enterContext(patch.multiple(f, HEAD=previous.HEAD, HEAD_TREE=self.api.tree_ids[previous.HEAD],
                                        BASE_TREE=self.api.tree_ids[f.BASE], SUCCESSOR_BASE=previous.MERGED,
                                        SUCCESSOR_BASE_TREE=self.api.tree_ids[previous.MERGED],
                                        SUCCESSOR_HEAD=storage.HEAD, SUCCESSOR_TREE=self.api.tree_ids[storage.HEAD],
                                        SUCCESSOR_INITIAL_HEAD=storage.INITIAL, SUCCESSOR_INITIAL_TREE=self.api.tree_ids[storage.INITIAL],
                                        DESIGN_BASE=storage.MERGED, DESIGN_BASE_TREE=self.api.tree_ids[storage.MERGED],
                                        DESIGN_CONTROL_PR=CONTROL_PR, DESIGN_CONTROL_CHECKPOINT=FIRST_CONTROL,
                                        DESIGN_CONTROL_CHECKPOINT_TREE=self.api.tree_ids[FIRST_CONTROL],
                                        DESIGN_PR=PR, DESIGN_HEAD=HEAD, DESIGN_TREE=self.api.tree_ids[HEAD],
                                        DESIGN_DELTA=self.digest()))

        reviewed = g.reviewed_dev_repair
        self.enterContext(patch.object(g, 'reviewed_dev_repair', side_effect=lambda api, candidate:
                                      True if candidate == f.PREVIOUS else reviewed(api, candidate)))

    def digest(self):
        return f.blob_digest(g._file_delta(self.api.tree(storage.MERGED), self.api.tree(HEAD)))

    def test_exact_merge_and_first_attempt_path(self):
        self.assertTrue(g.reviewed_dev_repair(self.api, MERGED))
        self.assertTrue(g.reviewed_dev_repair(self.api, storage.MERGED))
        with patch.object(images, 'github', return_value={}), patch.object(images, 'candidate_record', return_value={
                'state': 'closed', 'merged': True, 'draft': False, 'merge': g.DEV_ONLY_MERGED_SOURCE}), \
                patch.object(images.protected, 'current_main'):
            self.assertEqual(images.verify_update_candidate({'source': LATER, 'candidate': MERGED}, self.api), 'release')

    def test_control_application_and_successive_ops_remain_held_pending_and_after_merge(self):
        for source in (INSTALLED, MERGED, LATER):
            self.api.main = source
            with self.subTest(source=source), self.assertRaises(g.StaticTestHeld):
                g._current_target(self.api, source)
        with patch.dict(self.api.prs[PR], state='open', merged=False):
            self.api.main = INSTALLED
            with self.assertRaises(g.StaticTestHeld):
                g._current_target(self.api, INSTALLED)
            self.api.main = MERGED
            with self.assertRaises(g.GitHubError):
                g._current_target(self.api, MERGED)

    def test_exact_tree_sources_parents_and_gate_identity(self):
        for sha, parents in ((CONTROL, [HEAD]), (INSTALLED, [CONTROL, storage.MERGED]),
                             (SYNC, [INSTALLED, HEAD]), (MERGED, [SYNC, INSTALLED])):
            with self.subTest(sha=sha), patch.dict(self.api.parents, {sha: parents}), self.assertRaises(g.GitHubError):
                f.release_verify_merge(g, self.api, f.design_release(), MERGED)
        for func, args in ((f.design_checkpoint, (g, self.api)), (f.release_verify_merge, (g, self.api, f.design_release(), MERGED))):
            with patch.object(f, 'DESIGN_TREE', ident('changed tree')), self.assertRaises(g.GitHubError):
                func(*args)
        for number in (PR, CONTROL_PR):
            with patch.dict(self.api.prs[number]['head'], ref='other-branch'), self.assertRaises(g.GitHubError):
                f.release_verify_merge(g, self.api, f.design_release(), MERGED)
        with patch.object(f, 'DESIGN_PR', None), self.assertRaisesRegex(g.GitHubError, 'NOT_FROZEN'):
            f.design_checkpoint(g, self.api)

    def test_controls_require_published_checkpoint_then_one_reviewed_child(self):
        for sha, parents in ((CONTROL, [storage.MERGED]), (CONTROL, [FIRST_CONTROL, HEAD]),
                             (CONTROL, [ident('unreviewed')]), (FIRST_CONTROL, [storage.MERGED, HEAD]),
                             (FIRST_CONTROL, [HEAD])):
            with self.subTest(sha=sha, parents=parents), patch.dict(self.api.parents, {sha: parents}), self.assertRaises(g.GitHubError):
                f.release_verify_merge(g, self.api, f.design_release(), MERGED)
        with patch.object(f, 'DESIGN_CONTROL_CHECKPOINT_TREE', ident('foreign intermediate tree')), self.assertRaises(g.GitHubError):
            f.release_verify_merge(g, self.api, f.design_release(), MERGED)
        with patch.object(f, 'DESIGN_CONTROL_PR', CONTROL_PR + 1), self.assertRaises(g.GitHubError):
            f.release_verify_merge(g, self.api, f.design_release(), MERGED)
        for sha in (FIRST_CONTROL, CONTROL):
            for path, changed in (('src/hidden-control-side-change.ts', file(ident('side change'))),
                                  (f.MODULE, ('100755', 'blob', ident('changed mode')))):
                with self.subTest(sha=sha, path=path), patch.dict(self.api.tree(sha), {path: changed}), self.assertRaises(g.GitHubError):
                    f.release_verify_merge(g, self.api, f.design_release(), MERGED)

    def test_app_cannot_supply_authority_even_if_new_hash_is_frozen(self):
        for path in (f.MODULE, 'scripts/environments/github.py', 'scripts/environments/ci_evidence.py',
                     'scripts/environments/automation.py', 'scripts/environments/dev_journey_evidence_extra.py',
                     'ops/github-main-ruleset.json',
                     'scripts/ops/dev_runtime_images.py', '.github/workflows/jems-dev-runtime-images.yml'):
            with self.subTest(path=path), patch.dict(self.api.tree(HEAD), {path: file(ident('new authority'))}):
                with patch.object(f, 'DESIGN_DELTA', self.digest()), self.assertRaisesRegex(g.GitHubError, 'AUTHORITY_OVERLAP'):
                    f.design_checkpoint(g, self.api)

    def test_candidate_substitution_mode_deletion_and_operator_drift(self):
        for path, value in ((OWNED, file(ident('replacement'))), ('scripts/child-tool', file(ident('executable'))),
                            ('src/studio/ui.ts', file(ident('restored')))):
            for sha in (HEAD, MERGED):
                with self.subTest(path=path, sha=sha), patch.dict(self.api.tree(sha), {path: value}), self.assertRaises(g.GitHubError):
                    f.release_verify_merge(g, self.api, f.design_release(), MERGED)
        for path in (OWNED, OWNED_EVIDENCE, JOURNEY_READER):
            with patch.dict(self.api.tree(LATER), {path: file(ident('operator substitution'))}):
                self.api.main = LATER
                with self.assertRaises(g.GitHubError):
                    g._current_target(self.api, LATER)
                self.assertFalse(f.operator_matches(g, self.api, MERGED, LATER))


class DesignImageEvidence(unittest.TestCase):
    job = feedback_images.FeedbackImageEvidence.job
    verify = feedback_images.FeedbackImageEvidence.verify

    def setUp(self):
        feedback_images.FeedbackImageEvidence.setUp(self)
        # The candidate has the protected design checkpoint as the first parent of its sync.
        commits = f'{repair.PREFIX}/git/commits/'
        self.records[commits + repair.REPAIR] = {'sha': repair.REPAIR, 'parents': [{'sha': INSTALLED}, {'sha': SYNC}]}
        self.records[commits + SYNC] = {'sha': SYNC, 'parents': [{'sha': f.DESIGN_HEAD}, {'sha': INSTALLED}]}
        self.files.return_value = {path: file(sha) for path, sha in images.DESIGN_STORAGE_INPUTS.items()}
        native = self.job('auth-contract')
        self.step = {**native['steps'][0], 'number': 24, 'name': images.DESIGN_ARTWORK_STEP}
        native['steps'].append(self.step)
        self.art = {**self.suite, 'id': images.DESIGN_ART_SUITE,
                    'commands': [{'command': list(cmd), 'exitCode': 0} for cmd in images.DESIGN_ART_COMMANDS]}
        self.receipt['suites'].append(self.art)

    def test_design_proof_identifies_native_step_two_device_source_and_connected_art_commands(self):
        proof = self.verify()
        self.assertEqual(proof['designOriginalArtworkWebKit'], {
            **proof['nativeWebKitStorage'], 'stepNumber': 24, 'stepName': images.DESIGN_ARTWORK_STEP})
        self.assertEqual(proof['designTwoDeviceWebKit'], {**proof['nativeWebKitStorage'],
                                                       'selectedInputs': images.DESIGN_STORAGE_INPUTS})
        self.assertEqual(proof['designConnectedArt'], {**proof['drawingReopenRegressions'],
                         'suiteId': 'browser-generated', 'commands': [list(cmd) for cmd in images.DESIGN_ART_COMMANDS]})
        self.archive.assert_called_once()

    def test_native_replay_skipped_failed_missing_or_duplicate_rejected(self):
        for change in ({'conclusion': 'skipped'}, {'conclusion': 'failure'}, {'name': 'another step'}):
            with self.subTest(change=change), patch.dict(self.step, change), self.assertRaisesRegex(
                    images.planner.DevError, 'WEBKIT_STEP_NOT_VERIFIED'):
                self.verify()
        self.job('auth-contract')['steps'].append(dict(self.step))
        with self.assertRaisesRegex(images.planner.DevError, 'WEBKIT_STEP_NOT_VERIFIED'):
            self.verify()

    def test_wrong_two_device_selection_or_missing_connected_commands_rejected(self):
        for path in images.DESIGN_STORAGE_INPUTS:
            with self.subTest(path=path), patch.dict(self.files.return_value, {path: file(ident('substitution'))}), \
                    self.assertRaisesRegex(images.planner.DevError, 'STORAGE_SELECTION_CHANGED'):
                self.verify()
        for command in self.art['commands']:
            with self.subTest(command=command), patch.dict(command, {'exitCode': 1}), self.assertRaisesRegex(
                    images.planner.DevError, 'DESIGN_ART_COMMAND_UNVERIFIED'):
                self.verify()
        with patch.dict(self.art, {'id': 'another-suite'}), self.assertRaisesRegex(images.planner.DevError, 'DESIGN_ART_SUITE_UNVERIFIED'):
            self.verify()
        with patch.dict(self.art, {'commands': self.art['commands'][:1]}), self.assertRaisesRegex(images.planner.DevError, 'DESIGN_ART_COMMAND_UNVERIFIED'):
            self.verify()

    def test_earlier_release_retains_only_its_original_requirements(self):
        self.records[f'{repair.PREFIX}/git/commits/{repair.REPAIR}']['parents'] = []
        self.receipt['suites'].remove(self.art)
        self.job('auth-contract')['steps'].remove(self.step)
        proof = self.verify()
        self.assertFalse(any(key.startswith('design') for key in proof))
        self.assertIn('drawingReopenRegressions', proof)


if __name__ == '__main__':
    unittest.main()
