"""Exact test-only successor admission; no evidence borrowing or TEST fall-through."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import dev_runtime_images as images
import test_dev_feedback_qualification as previous
import test_dev_repair_qualification as original

f, g = previous.f, previous.g
file, ident = previous.file, previous.ident
HEAD, CONTROL, INSTALLED, SYNC, MERGED, LATER, FOREIGN = [ident('storage-successor-' + name) for name in
                                                       ('head', 'control', 'installed', 'sync', 'merged', 'later', 'foreign')]
INITIAL = ident("storage-successor-initial")
CONTROL_LATER = ident('storage-successor-control-later')


class Repository(previous.Repository):
    def __init__(self):
        super().__init__()
        # These baseline files existed unchanged throughout the legacy fixture.
        existing = f.SUCCESSOR_APPLICATION_PATHS - {f.REGISTRY, f.LEDGER,
                    'docs/evidence/README.md', 'docs/operations/DEV-RELEASE-RECOVERY-2026-12-02.md'}
        for tree in self.trees.values():
            for path in existing:
                tree.setdefault(path, file(ident('before-' + path)))
        self.parents.update({INITIAL: [previous.MERGED], HEAD: [INITIAL], CONTROL: [previous.MERGED],
                             INSTALLED: [previous.MERGED, CONTROL], SYNC: [HEAD, INSTALLED],
                             MERGED: [INSTALLED, SYNC], LATER: [MERGED],
                             CONTROL_LATER: [INSTALLED], FOREIGN: [previous.MERGED]})
        for source in (INITIAL, HEAD, CONTROL, INSTALLED, SYNC, MERGED, LATER, CONTROL_LATER, FOREIGN):
            self.tree_ids[source] = ident('tree-' + source)
        self.tree_ids[CONTROL] = self.tree_ids[INSTALLED]
        self.tree_ids[SYNC] = self.tree_ids[MERGED]
        baseline = self.tree(previous.MERGED)
        application = {**baseline, **{path: file(ident('diagnosed-' + path))
                                     for path in f.SUCCESSOR_APPLICATION_PATHS}}
        self.successor_registry = deepcopy(self.app_registry)
        self.successor_registry['requiredDocuments'] = ['docs/operations/DEV-RELEASE-RECOVERY-2026-12-02.md']
        application[f.REGISTRY] = file(self.blob(self.successor_registry))
        controls_registry = deepcopy(self.app_registry)
        for row in controls_registry['areas'][1:]:
            row.update(sourceDigest='e' * 64, reviewReason='Reviewed exact successor controls')
        protected = {**baseline, **{path: file(ident('new-controls-' + path))
                                   for path in f.SUCCESSOR_CONTROL_PATHS},
                     **{path: application[path] for path in f.SUCCESSOR_CARRIED},
                     f.REGISTRY: file(self.blob(controls_registry))}
        registry = deepcopy(self.successor_registry)
        for row in registry['areas'][1:]:
            row.update(sourceDigest='f' * 64, reviewReason='Reviewed complete successor composition')
        merged = {**protected, **{path: application[path] for path in f.SUCCESSOR_APPLICATION_PATHS},
                  f.REGISTRY: file(self.blob(registry))}
        for source, tree in ((INITIAL, {**application, "docs/evidence/README.md": file(ident("first-failed-evidence"))}),
                             (HEAD, application), (INSTALLED, protected), (MERGED, merged),
                             (LATER, {**merged, 'docs/operations/later-evidence.md': file(ident('later'))}),
                             (CONTROL_LATER, {**protected, 'docs/operations/control-evidence.md': file(ident('control-later'))}),
                             (FOREIGN, baseline)):
            self.trees[self.tree_ids[source]] = deepcopy(tree)
        self.prs[f.SUCCESSOR_PR] = self.pr(f.SUCCESSOR_PR, f.SUCCESSOR_BRANCH, INSTALLED, SYNC, MERGED)
        self.prs[991] = self.pr(991, f.SUCCESSOR_CONTROL_BRANCH, previous.MERGED, CONTROL, INSTALLED)
        self.main = MERGED

    def pages(self, endpoint, key=None):
        if endpoint == f'{g.PREFIX}/commits/{INSTALLED}/pulls':
            return [deepcopy(self.prs[991])]
        return super().pages(endpoint, key)


class SuccessorQualification(unittest.TestCase):
    def setUp(self):
        self.api = Repository()
        self.enterContext(patch.multiple(f, HEAD=previous.HEAD, HEAD_TREE=self.api.tree_ids[previous.HEAD],
                                        BASE_TREE=self.api.tree_ids[f.BASE], SUCCESSOR_BASE=previous.MERGED,
                                        SUCCESSOR_BASE_TREE=self.api.tree_ids[previous.MERGED],
                                        SUCCESSOR_HEAD=HEAD, SUCCESSOR_TREE=self.api.tree_ids[HEAD],
                                        SUCCESSOR_INITIAL_HEAD=INITIAL, SUCCESSOR_INITIAL_TREE=self.api.tree_ids[INITIAL]))
        reviewed = g.reviewed_dev_repair
        self.enterContext(patch.object(g, 'reviewed_dev_repair', side_effect=lambda api, candidate:
                                      True if candidate == f.PREVIOUS else reviewed(api, candidate)))

    def test_exact_successor_and_legacy_release_are_independently_admitted(self):
        self.assertTrue(g.reviewed_dev_repair(self.api, MERGED))
        self.assertTrue(g.reviewed_dev_repair(self.api, previous.MERGED))
        self.assertTrue(g.is_mobile_feedback_merge(self.api, MERGED))
        self.assertTrue(g.is_mobile_feedback_merge(self.api, previous.MERGED))
        for source in (HEAD, CONTROL, INSTALLED, SYNC, LATER):
            self.assertFalse(g.is_mobile_feedback_merge(self.api, source))

    def test_controls_application_and_each_operator_are_held_before_test(self):
        for source in (previous.MERGED, INSTALLED, CONTROL_LATER, MERGED, LATER):
            self.api.main = source
            with self.subTest(source=source), self.assertRaises(g.StaticTestHeld):
                g._current_target(self.api, source)
        with patch.dict(self.api.prs[f.SUCCESSOR_PR], state='open', merged=False):
            for source in (INSTALLED, CONTROL_LATER):
                self.api.main = source
                with self.assertRaises(g.StaticTestHeld):
                    g._current_target(self.api, source)

    def test_checkpoint_requires_exact_parent_tree_paths_modes_and_baseline(self):
        for mapping, key, value in (
                (self.api.parents, HEAD, [previous.HEAD]),
                (self.api.parents, INITIAL, [previous.HEAD]),
                (self.api.tree_ids, INITIAL, self.api.tree_ids[HEAD]),
                (self.api.tree_ids, HEAD, self.api.tree_ids[previous.MERGED]),
                (self.api.tree_ids, previous.MERGED, self.api.tree_ids[previous.HEAD])):
            with self.subTest(key=key), patch.dict(mapping, {key: value}), self.assertRaises(g.GitHubError):
                f.successor_checkpoint(g, self.api)
        for path, value in (('src/drawing/paint.ts', file(ident('runtime change'))),
                            ('package.json', file(ident('dependency change'))),
                            ('tests/storage-native-ui.cjs', ('100755', 'blob', ident('executable mode')))):
            with self.subTest(path=path), patch.dict(self.api.tree(HEAD), {path: value}), self.assertRaises(g.GitHubError):
                f.successor_checkpoint(g, self.api)
        with patch.object(f, 'SUCCESSOR_HEAD', 'unfrozen'), self.assertRaisesRegex(g.GitHubError, 'NOT_FROZEN'):
            f.successor_checkpoint(g, self.api)

    def test_control_tree_cannot_import_runtime_or_unreviewed_docs(self):
        for path, value in (('src/drawing/paint.ts', file(ident('wrong pixels'))),
                            ('tests/storage-native-ui.cjs', self.api.tree(HEAD)['tests/storage-native-ui.cjs']),
                            (f.MODULE, ('120000', 'blob', ident('symlink'))),
                            (f.LEDGER, file(ident('rewritten failure')))):
            with self.subTest(path=path), patch.dict(self.api.tree(INSTALLED), {path: value}), self.assertRaises(g.GitHubError):
                f.successor_verify_merge(g, self.api, MERGED)
        for path in f.SUCCESSOR_CARRIED:
            with self.subTest(path=path), patch.dict(self.api.tree(INSTALLED), {path: file(ident('substituted'))}), self.assertRaises(g.GitHubError):
                f.successor_verify_merge(g, self.api, MERGED)

    def test_exact_merge_union_rejects_extra_deleted_or_substituted_files(self):
        for path, value in (('src/drawing/paint.ts', file(ident('new art'))),
                            ('tests/skip-recovery.cjs', file(ident('extra'))),
                            ('tests/storage-native-ui.cjs', self.api.tree(previous.MERGED)['tests/storage-native-ui.cjs']),
                            ('.github/workflows/trusted-device-security.yml', file(ident('skip security')))):
            with self.subTest(path=path), patch.dict(self.api.tree(MERGED), {path: value}), self.assertRaises(g.GitHubError):
                f.successor_verify_merge(g, self.api, MERGED)
        removed = self.api.tree(MERGED).pop('tests/storage-native-ui.cjs')
        with self.assertRaises(g.GitHubError):
            f.successor_verify_merge(g, self.api, MERGED)
        self.api.tree(MERGED)['tests/storage-native-ui.cjs'] = removed

    def test_all_parent_orders_and_control_metadata_are_bound(self):
        for mapping, key, value in ((self.api.parents, CONTROL, [HEAD]),
                                    (self.api.parents, INSTALLED, [CONTROL, previous.MERGED]),
                                    (self.api.parents, SYNC, [INSTALLED, HEAD]),
                                    (self.api.parents, MERGED, [SYNC, INSTALLED])):
            with self.subTest(key=key), patch.dict(mapping, {key: value}), self.assertRaises(g.GitHubError):
                f.successor_verify_merge(g, self.api, MERGED)
        for number in (f.SUCCESSOR_PR, 991):
            for target, value in ((self.api.prs[number], {'state': 'open'}),
                                  (self.api.prs[number]['head'], {'ref': 'unreviewed'}),
                                  (self.api.prs[number]['head'], {'repo': {'id': 1, 'full_name': 'other/repo'}})):
                with self.subTest(number=number), patch.dict(target, value), self.assertRaises(g.GitHubError):
                    f.successor_verify_merge(g, self.api, MERGED)

    def test_metadata_lag_and_partial_successor_never_fall_through_to_test(self):
        self.api.main = MERGED
        with patch.dict(self.api.prs[f.SUCCESSOR_PR], state='open', merged=False), self.assertRaises(g.GitHubError):
            g._current_target(self.api, MERGED)
        for source in (INSTALLED, MERGED, LATER):
            for path in (f.MODULE, 'tests/storage-native-ui.cjs', 'scripts/ops/test_dev_feedback_successor.py'):
                tree = self.api.tree(source)
                old = tree.pop(path, None)
                self.api.main = source
                with self.subTest(source=source, path=path), self.assertRaises(g.GitHubError):
                    g._current_target(self.api, source)
                if old is not None:
                    tree[path] = old

    def test_later_application_mutation_is_blocked_before_test_and_images(self):
        for source in (CONTROL_LATER, LATER):
            for path in ('src/drawing/paint.ts', 'tests/storage-native-ui.cjs',
                         '.github/workflows/trusted-device-security.yml', 'docs/evidence/README.md'):
                with self.subTest(source=source, path=path), patch.dict(self.api.tree(source), {path: file(ident('changed'))}):
                    self.api.main = source
                    with self.assertRaises(g.GitHubError):
                        g._current_target(self.api, source)
                    if source == LATER:
                        self.assertFalse(f.operator_matches(g, self.api, MERGED, source))

    def test_registry_preserves_frozen_policy_history_and_unrelated_areas(self):
        for mutate in (lambda r: r.update(requiredDocuments=[]),
                       lambda r: r['areas'][1].update(sources=['fake/**']),
                       lambda r: r['areas'][1].update(reviewHistory=[]),
                       lambda r: r['areas'][0].update(reviewReason='forged product review'),
                       lambda r: r['areas'][2].update(reviewedAt='tomorrow')):
            registry = deepcopy(self.api.successor_registry)
            mutate(registry)
            with self.subTest(mutate=mutate), patch.dict(self.api.tree(MERGED), {f.REGISTRY: file(self.api.blob(registry))}), self.assertRaises(g.GitHubError):
                f.successor_verify_merge(g, self.api, MERGED)

    def test_bounded_control_lineage_and_pr_reread_fail_closed(self):
        self.api.main = CONTROL_LATER
        with patch.object(f, 'CONTROL_HISTORY_LIMIT', 1), self.assertRaisesRegex(g.GitHubError, 'LINEAGE'):
            g._current_target(self.api, CONTROL_LATER)
        def change(number, count, record):
            if number == f.SUCCESSOR_PR and count == 2:
                record['head']['sha'] = FOREIGN
        self.api.on_read = change
        with self.assertRaisesRegex(g.GitHubError, 'PR_CHANGED'):
            f.successor_verify_merge(g, self.api, MERGED)

    def test_image_candidate_can_be_successor_with_current_operations_only(self):
        with patch.object(images, 'github', return_value=original.original_pr()), patch.object(images.protected, 'current_main'):
            self.assertEqual(images.verify_update_candidate({'candidate': MERGED, 'source': LATER}, self.api), 'release')
            with patch.dict(self.api.tree(LATER), {'tests/storage-native-ui.cjs': file(ident('changed'))}), self.assertRaisesRegex(
                    images.planner.DevError, 'OPERATOR_CHANGED_APPLICATION'):
                images.verify_update_candidate({'candidate': MERGED, 'source': LATER}, self.api)


if __name__ == '__main__':
    unittest.main()
