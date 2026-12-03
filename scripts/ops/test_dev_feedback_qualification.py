"""Exact mobile feedback merge, immutable composed tree and bounded registry reviews."""
import base64
from copy import deepcopy
import hashlib
import json
import unittest
from unittest.mock import patch

from test_dev_repair_hold import REPO, file, github as g

f = g.dev_feedback


def ident(value):
    return hashlib.sha1(value.encode()).hexdigest()


HEAD, CONTROL, INSTALLED, SYNC, MERGED, LATER, FOREIGN = [ident('feedback-' + name) for name in
                                                       ('head', 'control', 'installed', 'sync', 'merged', 'later', 'foreign')]
CONTROL_LATER = ident('feedback-control-later')


class Repository:
    def __init__(self):
        self.blobs = {}
        self.main = MERGED
        self.truncated = False
        self.reads = {}
        self.on_read = None
        self.parents = {g.DEV_ONLY_MERGED_SOURCE: [], f.PREVIOUS: [g.DEV_ONLY_MERGED_SOURCE], f.BASE_PARENT: [f.PREVIOUS],
                        f.BASE_HEAD: [f.BASE_PARENT], f.BASE: [f.BASE_PARENT, f.BASE_HEAD], f.CHECKPOINT_PARENT: [f.BASE],
                        HEAD: [f.CHECKPOINT_PARENT], CONTROL: [f.BASE], INSTALLED: [f.BASE, CONTROL], SYNC: [HEAD, INSTALLED],
                        MERGED: [INSTALLED, SYNC], LATER: [MERGED], FOREIGN: [f.BASE], CONTROL_LATER: [INSTALLED]}
        self.tree_ids = {commit: ident('tree-' + commit) for commit in self.parents}
        self.tree_ids[f.BASE_HEAD] = self.tree_ids[f.BASE]
        self.tree_ids[CONTROL] = self.tree_ids[INSTALLED]
        self.tree_ids[SYNC] = self.tree_ids[MERGED]
        self.registry = {'version': 1, 'areas': [
            {'id': area, 'sources': ['src/**'], 'documents': ['README.md'], 'reviewAfterDays': 7,
             'sourceDigest': 'a' * 64, 'reviewedAt': '2026-12-01T00:00:00Z', 'reviewOutcome': 'updated',
             'reviewReason': 'Reviewed exact sources', 'reviewHistory': [{'sourceCommit': f.PREVIOUS}]}
            for area in ('product', 'validation', 'delivery')]}
        self.app_registry = deepcopy(self.registry)
        self.app_registry['areas'][0]['reviewReason'] = 'Reviewed child interface'
        self.app_registry['areas'][1]['reviewHistory'].append({'sourceCommit': HEAD, 'reviewReason': 'Historical app result'})
        base = {'src/studio/ui.ts': file(ident('old ui')), 'src/drawing/paint.ts': file(ident('preserved drawing')),
                'tests/obsolete-entry.cjs': file(ident('old entry')), f.LEDGER: file(ident('old ledger')),
                f.REGISTRY: file(self.blob(self.registry)), f.MODULE: file(ident('installed qualifier')),
                **{path: file(ident('reviewed-' + path)) for path in f.CARRIED_DOCUMENTS - {f.LEDGER}}}
        app = {**base, 'src/studio/ui.ts': file(ident('reviewed ui')), 'public/practice.webp': file(ident('new thumbnail')),
               f.LEDGER: file(ident('reviewed ledger')), f.REGISTRY: file(self.blob(self.app_registry))}
        app.update({path: file(ident('reviewed-' + path)) for path in f.CARRIED_DOCUMENTS - {f.LEDGER}})
        del app['tests/obsolete-entry.cjs']
        control_registry = deepcopy(self.registry)
        for row in control_registry['areas'][1:]:
            row['sourceDigest'] = 'b' * 64
            row['reviewReason'] = 'Reviewed protected controls'
        protected = {**base, **{path: file(ident('control-' + path)) for path in f.CONTROL_PATHS},
                     **{path: app[path] for path in f.CARRIED_DOCUMENTS}, f.REGISTRY: file(self.blob(control_registry))}
        integrated_registry = deepcopy(self.app_registry)
        for row in integrated_registry['areas'][1:]:
            row.update(sourceDigest='c' * 64, reviewReason='Reviewed integrated source')
        merged = {**protected, 'src/studio/ui.ts': app['src/studio/ui.ts'], 'public/practice.webp': app['public/practice.webp'],
                  f.REGISTRY: file(self.blob(integrated_registry))}
        del merged['tests/obsolete-entry.cjs']
        self.trees = {self.tree_ids[k]: deepcopy(v) for k, v in ((g.DEV_ONLY_MERGED_SOURCE, base), (f.PREVIOUS, base),
                      (f.BASE_PARENT, base), (f.BASE, base), (f.CHECKPOINT_PARENT, base), (HEAD, app), (INSTALLED, protected), (MERGED, merged),
                      (LATER, {**merged, 'docs/operations/receipt.md': file(ident('later receipt'))}), (FOREIGN, base),
                      (CONTROL_LATER, {**protected, 'docs/operations/control-receipt.md': file(ident('control receipt'))}))}
        self.prs = {f.PR: self.pr(f.PR, f.BRANCH, INSTALLED, SYNC, MERGED),
                    990: self.pr(990, f.CONTROL_BRANCH, f.BASE, CONTROL, INSTALLED),
                    f.BASE_PR: self.pr(f.BASE_PR, f.BASE_BRANCH, f.BASE_PARENT, f.BASE_HEAD, f.BASE),
                    g.DEV_REPAIR_PR: self.pr(g.DEV_REPAIR_PR, g.DEV_REPAIR_BRANCH, f.BASE, HEAD, g.DEV_ARTWORK_BASE),
                    g.DEV_ARTWORK_PR: self.pr(g.DEV_ARTWORK_PR, g.DEV_ARTWORK_BRANCH, f.BASE, HEAD, g.DEV_OFFLINE_CANDIDATE)}

    def pr(self, number, branch, base, head, merged):
        return {'number': number, 'state': 'closed', 'merged': True, 'draft': False,
                'merged_at': '2026-12-02T04:00:00Z', 'merge_commit_sha': merged,
                'base': {'repo': dict(REPO), 'ref': 'main', 'sha': base},
                'head': {'repo': dict(REPO), 'ref': branch, 'sha': head}}

    def blob(self, value):
        raw = (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()
        sha = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
        self.blobs[sha] = {'sha': sha, 'encoding': 'base64', 'content': base64.b64encode(raw).decode()}
        return sha

    def tree(self, source):
        return self.trees[self.tree_ids[source]]

    def request(self, endpoint):
        g.GitHub._endpoint(endpoint)
        route = endpoint.removeprefix(g.PREFIX + '/')
        if route == 'git/ref/heads/main':
            return {'object': {'sha': self.main}}
        if route.startswith('pulls/'):
            number = int(route.split('/')[1])
            self.reads[number] = self.reads.get(number, 0) + 1
            if self.on_read:
                self.on_read(number, self.reads[number], self.prs[number])
            return deepcopy(self.prs[number])
        if route.startswith('git/commits/'):
            sha = route.split('/')[-1]
            return {'sha': sha, 'parents': [{'sha': p} for p in self.parents[sha]], 'tree': {'sha': self.tree_ids[sha]}}
        if route.startswith('git/trees/'):
            sha = route.split('/')[-1].split('?')[0]
            return {'truncated': self.truncated, 'tree': [{'path': p, 'mode': v[0], 'type': v[1], 'sha': v[2]}
                                                        for p, v in self.trees[sha].items()]}
        if route.startswith('git/blobs/'):
            return deepcopy(self.blobs[route.split('/')[-1]])
        if route.startswith('compare/'):
            ancestor, source = route.split('/')[-1].split('...')
            pending, seen = [source], set()
            while pending:
                current = pending.pop()
                if current == ancestor:
                    return {'status': 'ahead', 'merge_base_commit': {'sha': ancestor}}
                if current not in seen:
                    seen.add(current)
                    pending.extend(self.parents[current])
            return {'status': 'diverged', 'merge_base_commit': {'sha': g.DEV_ONLY_MERGED_SOURCE}}
        raise AssertionError(endpoint)

    def pages(self, endpoint, key=None):
        g.GitHub._endpoint(endpoint)
        if endpoint == f'{g.PREFIX}/commits/{INSTALLED}/pulls':
            return [deepcopy(self.prs[990])]
        raise AssertionError(endpoint)


class FeedbackQualification(unittest.TestCase):
    def setUp(self):
        self.api = Repository()
        self.enterContext(patch.multiple(f, HEAD=HEAD, HEAD_TREE=self.api.tree_ids[HEAD], BASE_TREE=self.api.tree_ids[f.BASE]))
        original = g.reviewed_dev_repair
        self.previous_valid = True
        self.enterContext(patch.object(g, 'reviewed_dev_repair', side_effect=lambda api, candidate:
                                      self.previous_valid if candidate == f.PREVIOUS else original(api, candidate)))

    def test_closed_release_still_qualifies_while_unrelated_repository_activity_changes(self):
        def repository_activity(_number, count, record):
            for side in ('head', 'base'):
                record[side]['repo'].update(open_issues=count, open_issues_count=count,
                                            pushed_at=f'2026-12-03T14:00:{count:02}Z')

        self.api.on_read = repository_activity
        self.assertTrue(g.reviewed_dev_repair(self.api, MERGED))
        self.assertGreaterEqual(self.api.reads[f.PR], 2)
        self.assertGreaterEqual(self.api.reads[990], 2)
        with self.assertRaises(g.StaticTestHeld):
            g._current_target(self.api, MERGED)

    def test_exact_merge_and_operations_followup_are_held_before_test(self):
        self.assertTrue(g.reviewed_dev_repair(self.api, MERGED))
        for source in (f.BASE, INSTALLED, MERGED, LATER):
            self.api.main = source
            with self.subTest(source=source), self.assertRaises(g.StaticTestHeld):
                g._current_target(self.api, source)
        for source in (f.BASE, HEAD, CONTROL, INSTALLED, SYNC, LATER):
            self.assertFalse(g.is_mobile_feedback_merge(self.api, source))
        with patch.dict(self.api.prs[f.PR], state='open', merged=False):
            f.control(g, self.api, INSTALLED)

    def test_installed_base_hold_does_not_depend_on_unpublished_correction(self):
        self.api.main = f.BASE
        with patch.multiple(f, HEAD='unpublished', HEAD_TREE='unpublished'):
            with self.assertRaises(g.StaticTestHeld):
                g._current_target(self.api, f.BASE)
            with self.assertRaisesRegex(g.GitHubError, 'CHECKPOINT_NOT_FROZEN'):
                f.checkpoint(g, self.api)

    def test_installed_control_identity_tree_parent_and_live_pr_are_binding(self):
        self.api.main = f.BASE
        for target, changes in ((self.api.tree_ids, {f.BASE_HEAD: self.api.tree_ids[HEAD]}),
                                (self.api.parents, {f.BASE: [f.BASE_HEAD, f.BASE_PARENT]}),
                                (self.api.parents, {f.BASE_HEAD: [f.PREVIOUS]}),
                                (self.api.prs[f.BASE_PR], {'merge_commit_sha': FOREIGN}),
                                (self.api.prs[f.BASE_PR], {'state': 'open'}),
                                (self.api.prs[f.BASE_PR]['head'], {'sha': FOREIGN})):
            with self.subTest(changes=changes), patch.dict(target, changes), self.assertRaises(g.GitHubError):
                g._current_target(self.api, f.BASE)
        def mutate(number, count, pr):
            if number == f.BASE_PR and count == 2:
                pr['head']['sha'] = FOREIGN
        self.api.reads.clear()
        self.api.on_read = mutate
        with self.assertRaisesRegex(g.GitHubError, 'INSTALLED_BASE_CHANGED'):
            f.reviewed_base(g, self.api)

    def test_checkpoint_tree_and_all_parent_orders_are_binding(self):
        for mapping, key, replacement in (
                (self.api.tree_ids, HEAD, self.api.tree_ids[f.BASE]),
                (self.api.tree_ids, f.BASE, self.api.tree_ids[HEAD]),
                (self.api.parents, HEAD, []),
                (self.api.parents, HEAD, [f.BASE]),
                (self.api.parents, CONTROL, [HEAD]),
                (self.api.parents, INSTALLED, [CONTROL, f.BASE]),
                (self.api.parents, SYNC, [INSTALLED, HEAD]),
                (self.api.parents, MERGED, [SYNC, INSTALLED])):
            with self.subTest(key=key), patch.dict(mapping, {key: replacement}), self.assertRaises(g.GitHubError):
                f.verify_merge(g, self.api, MERGED)

    def test_missing_extra_or_changed_application_and_control_paths_fail(self):
        for source, path, replacement in (
                (MERGED, 'src/studio/ui.ts', file(ident('unreviewed'))),
                (MERGED, 'public/practice.webp', ('100755', 'blob', ident('new thumbnail'))),
                (MERGED, 'tests/obsolete-entry.cjs', file(ident('resurrected'))),
                (MERGED, 'src/unreviewed.ts', file(ident('extra'))),
                (INSTALLED, 'src/drawing/paint.ts', file(ident('changed private art'))),
                (INSTALLED, f.LEDGER, file(ident('changed ledger'))),
                (INSTALLED, f.MODULE, ('120000', 'blob', ident('symlink')))):
            with self.subTest(source=source, path=path), patch.dict(self.api.tree(source), {path: replacement}), self.assertRaises(g.GitHubError):
                f.verify_merge(g, self.api, MERGED)
        removed = self.api.tree(MERGED).pop('public/practice.webp')
        with self.assertRaises(g.GitHubError):
            f.verify_merge(g, self.api, MERGED)
        self.api.tree(MERGED)['public/practice.webp'] = removed
        self.api.truncated = True
        with self.assertRaises(g.GitHubError):
            f.verify_merge(g, self.api, MERGED)

    def test_registry_policy_history_and_other_rows_are_exact(self):
        for mutate in (
                lambda r: r.update(version=2),
                lambda r: r.update(version=True),
                lambda r: r.update(version=1.0),
                lambda r: r['areas'][1]['sources'].append('unreviewed/**'),
                lambda r: r['areas'][1].update(reviewHistory=[]),
                lambda r: r['areas'][0].update(reviewReason='substituted other review'),
                lambda r: r['areas'].append(deepcopy(r['areas'][1])),
                lambda r: r['areas'][2].update(unreviewed=True)):
            registry = deepcopy(self.api.app_registry)
            mutate(registry)
            changed = file(self.api.blob(registry))
            with self.subTest(mutate=mutate), patch.dict(self.api.tree(MERGED), {f.REGISTRY: changed}), self.assertRaises(g.GitHubError):
                f.verify_merge(g, self.api, MERGED)

    def test_carried_decisions_and_ledger_must_keep_the_exact_checkpoint_blobs(self):
        documents = sorted(f.CARRIED_DOCUMENTS)
        for index, path in enumerate(documents):
            replacements = (file(ident('modified decision')), self.api.tree(HEAD)[documents[(index + 1) % len(documents)]],
                            ('100755', 'blob', self.api.tree(HEAD)[path][2]))
            for source in (INSTALLED, MERGED):
                for replacement in replacements:
                    with self.subTest(source=source, path=path, replacement=replacement), patch.dict(
                            self.api.tree(source), {path: replacement}), self.assertRaises(g.GitHubError):
                        f.verify_merge(g, self.api, MERGED)

    def test_only_well_formed_current_review_fields_can_change(self):
        for field, value in (('sourceDigest', 'old'), ('sourceDigest', False), ('reviewedAt', 'yesterday'),
                             ('reviewedAt', '2026-12-02'), ('reviewOutcome', 'approved'), ('reviewReason', '  '),
                             ('reviewReason', 'x' * 4097)):
            registry = deepcopy(self.api.app_registry)
            registry['areas'][1][field] = value
            with self.subTest(field=field, value=value), patch.dict(self.api.tree(MERGED), {f.REGISTRY: file(self.api.blob(registry))}), self.assertRaises(g.GitHubError):
                f.verify_merge(g, self.api, MERGED)

    def test_later_operator_cannot_change_registry_routing_history_or_other_areas(self):
        valid = deepcopy(self.api.app_registry)
        valid['areas'][1].update(sourceDigest='c' * 64, reviewedAt='2026-12-02T03:00:00Z',
                                 reviewOutcome='unchanged', reviewReason='Reviewed current operational inputs.')
        with patch.dict(self.api.tree(LATER), {f.REGISTRY: file(self.api.blob(valid))}):
            self.assertTrue(f.operator_matches(g, self.api, MERGED, LATER))
        for mutate in (
                lambda r: r['areas'][1]['sources'].append('unreviewed/**'),
                lambda r: r['areas'][2].update(reviewHistory=[]),
                lambda r: r['areas'][0].update(reviewReason='substituted other review'),
                lambda r: r['areas'][1].update(reviewedAt='today')):
            changed = deepcopy(valid)
            mutate(changed)
            with self.subTest(mutate=mutate), patch.dict(self.api.tree(LATER), {f.REGISTRY: file(self.api.blob(changed))}), self.assertRaises(g.GitHubError):
                f.operator_matches(g, self.api, MERGED, LATER)

    def test_metadata_lag_fork_changed_branch_and_predecessor_fail_closed(self):
        for number in (f.PR, 990):
            for record, change in ((self.api.prs[number], {'state': 'open'}),
                                   (self.api.prs[number]['head'], {'ref': 'other'}),
                                   (self.api.prs[number]['head'], {'repo': {'id': 1, 'full_name': 'other/repo'}})):
                with self.subTest(number=number, change=change), patch.dict(record, change), self.assertRaises(g.GitHubError):
                    f.verify_merge(g, self.api, MERGED)
        self.previous_valid = False
        with self.assertRaisesRegex(g.GitHubError, 'PREDECESSOR'):
            f.verify_merge(g, self.api, MERGED)

    def test_partial_attempt_or_lagging_pr_never_falls_through_to_test(self):
        for source in (INSTALLED, MERGED):
            self.api.main = source
            original = self.api.tree(source).pop(f.MODULE)
            with self.subTest(source=source), self.assertRaisesRegex(g.GitHubError, 'CONTROL_FILES_UNVERIFIED|MERGE_TREE_UNVERIFIED'):
                g._current_target(self.api, source)
            self.api.tree(source)[f.MODULE] = original
        self.api.main = MERGED
        with patch.dict(self.api.prs[f.PR], state='open', merged=False), self.assertRaisesRegex(g.GitHubError, 'RELEASE_PR_CHANGED'):
            g._current_target(self.api, MERGED)

    def test_control_descendants_stay_held_before_application_merge(self):
        self.api.main = CONTROL_LATER
        with patch.dict(self.api.prs[f.PR], state='open', merged=False):
            with self.assertRaises(g.StaticTestHeld):
                g._current_target(self.api, CONTROL_LATER)
            with patch.dict(self.api.tree(CONTROL_LATER), {'src/studio/ui.ts': file(ident('different new app'))}):
                self.assertEqual(g._current_target(self.api, CONTROL_LATER), ('test', None))
            with patch.dict(self.api.parents, {CONTROL_LATER: [FOREIGN]}), self.assertRaisesRegex(
                    g.GitHubError, 'CONTROL_LINEAGE_UNVERIFIED'):
                g._current_target(self.api, CONTROL_LATER)
            with patch.object(f, 'CONTROL_HISTORY_LIMIT', 1), self.assertRaisesRegex(
                    g.GitHubError, 'CONTROL_LINEAGE_UNVERIFIED'):
                g._current_target(self.api, CONTROL_LATER)
            with patch.dict(self.api.tree(INSTALLED), {f.LEDGER: file(ident('unreviewed control ledger'))}), self.assertRaisesRegex(
                    g.GitHubError, 'CONTROL_FILES_UNVERIFIED'):
                g._current_target(self.api, CONTROL_LATER)

    def test_pr_reread_and_later_operator_application_changes_are_detected(self):
        def mutate(number, count, pr):
            if number == f.PR and count == 2:
                pr['head']['sha'] = FOREIGN
        self.api.on_read = mutate
        with self.assertRaisesRegex(g.GitHubError, 'PR_CHANGED'):
            f.verify_merge(g, self.api, MERGED)
        self.api.on_read = None
        self.api.prs[f.PR]['head']['sha'] = SYNC
        self.assertTrue(f.operator_matches(g, self.api, MERGED, LATER))
        with patch.dict(self.api.tree(LATER), {'src/studio/ui.ts': file(ident('later app change'))}):
            self.assertFalse(f.operator_matches(g, self.api, MERGED, LATER))
            self.api.main = LATER
            self.assertEqual(g._current_target(self.api, LATER), ('test', None))
        with self.assertRaisesRegex(g.GitHubError, 'ANCESTRY'):
            f.operator_matches(g, self.api, MERGED, FOREIGN)


if __name__ == '__main__':
    unittest.main()
