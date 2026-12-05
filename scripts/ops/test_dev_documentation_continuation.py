"""Exercise the protected documentation repair through #311 DEV source selection."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

import test_dev_readback_recovery_source as recovery

original = recovery.original
g, f, ident, blob = original.g, original.f, original.ident, original.blob


class DocumentationContinuation(TestCase):
    def setUp(self):
        fixture = recovery.RecoverySource()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.origin = fixture.earlier
        self.api = api = self.origin.api
        self.base = self.origin.source
        self.enterContext(patch.multiple(f, DOCUMENTATION_BASE=self.base, DOCUMENTATION_BASE_HEAD=self.origin.head,
                                         DOCUMENTATION_REVIEWS=f.COMBINED_REVIEWS))
        self.pages = {}
        previous = api.pages.side_effect
        self.enterContext(patch.object(api.pages, 'side_effect',
            lambda path, key=None: deepcopy(self.pages[path]) if path in self.pages else previous(path, key)))
        old = api.tree(self.base)
        tree = {**old, **{path: blob(ident('reviewed ' + path)) for path in f.DOCUMENTATION_CHANGES},
                **{path: blob(digest) for path, digest in f.DOCUMENTATION_CHECKER.items()}}
        registry = deepcopy(g.ci_evidence.policy_json(api, old, f.REGISTRY)[0])
        registry['areas'][-1]['reviewReason'] = 'Reviewed the actual protected merge base and documentation.'
        tree[f.REGISTRY] = blob(api.blob(registry))
        self.anchor, self.head, self.tested = self.merge(777, f.DOCUMENTATION_BRANCH, self.base, tree)
        repo = {'id': g.REPOSITORY_ID, 'full_name': g.REPOSITORY}
        self.pages[f'{g.PREFIX}/actions/workflows/test.yml/runs?event=pull_request&head_sha={self.head}'] = [
            dict(id=201, event='pull_request', run_attempt=1, updated_at='2026-12-04T21:00:00Z', repository=repo, head_repository=repo)]
        self.pages[f'{g.PREFIX}/actions/runs/201/artifacts'] = [{'name': 'arcade-validation-' + self.tested + '-1'}]
        self.docs(self.anchor)

    def docs(self, source, succeeded=True):
        run_id = 901
        workflow = g.CHECK_WORKFLOWS['Documentation references']
        name = workflow.rsplit('/', 1)[-1]
        repo = {'id': g.REPOSITORY_ID, 'full_name': g.REPOSITORY}
        self.pages[f'{g.PREFIX}/actions/workflows/{name}/runs?event=push&head_sha={source}'] = [{
            'head_sha': source, 'repository': repo, 'head_repository': repo, 'status': 'completed',
            'conclusion': 'success' if succeeded else 'failure', 'path': workflow, 'id': run_id,
            'workflow_id': 423412887, 'event': 'push', 'head_branch': 'main', 'run_attempt': 1}]
        self.pages[f'{g.PREFIX}/actions/runs/{run_id}/attempts/1/jobs'] = [{
            'name': 'Documentation references', 'head_sha': source, 'run_id': run_id, 'run_attempt': 1,
            'status': 'completed', 'conclusion': 'success', 'steps': [
                {'name': 'Check reference integrity and reviewed source', 'status': 'completed', 'conclusion': 'success'}]}]

    def merge(self, number, branch, base, tree):
        shas = [ident(str(number) + role) for role in ('protected', 'reviewed', 'tested')]
        source, head, tested = shas
        tree_id = ident(str(number) + 'tree')
        for sha, parents in ((head, [base]), (source, [base, head]), (tested, [base, head])):
            self.api.parents[sha] = parents
            self.api.tree_ids[sha] = tree_id
        self.api.trees[tree_id] = tree
        self.api.prs[number] = pr = self.api.pr(number, branch, base, head, source)
        pr['merged_at'] = '2026-12-04T22:00:00Z'
        self.pages[f'{g.PREFIX}/commits/{source}/pulls'] = [pr]
        return source, head, tested

    def admit(self, source, operation='stage'):
        self.api.main = source
        return self.origin.admit(operation, source=source)

    def test_current_controller_verifies_both_native_archives_and_protected_docs(self):
        self.assertEqual(self.admit(self.anchor), 'release')
        calls = self.origin.ci.call_args_list
        self.assertEqual([(c.args[2], c.args[4]['number']) for c in calls], [(self.origin.head, 300), (self.head, 777)])
        self.assertEqual([p['sha'] for p in calls[-1].args[3]['parents']], [self.base, self.head])
        self.docs(self.anchor, False)
        with self.assertRaisesRegex(g.GitHubError, 'PROTECTED_CHECK_REQUIRED'):
            self.admit(self.anchor, 'promote')
        with self.assertRaises(g.StaticTestHeld):
            g._current_target(self.api, self.anchor)
        for phase in ('prepare', 'provider-fund'):
            with self.subTest(phase=phase), self.assertRaises(original.history.images.planner.DevError):
                self.admit(self.anchor, phase)

    def test_future_documentation_does_not_enroll_changed_executables_or_policy(self):
        anchor_tree = self.api.tree(self.anchor)
        tree = {**anchor_tree, f.LEDGER: blob(ident('new verified delivery observation'))}
        source, _, _ = self.merge(778, 'docs/current-state', self.anchor, tree)
        self.docs(source)
        self.assertEqual(self.admit(source, 'promote'), 'release')
        with patch.dict(self.api.prs[778]['base'], sha=self.base):
            self.assertEqual(self.admit(source), 'release')
        with patch.dict(self.api.prs[778]['base'], sha=self.origin.tested), self.assertRaises(g.GitHubError):
            self.admit(source)
        path = 'scripts/ops/dev_runtime_update.py'
        with patch.dict(tree, {path: blob(ident('changed executable'))}), self.assertRaisesRegex(g.GitHubError, 'DOCUMENTATION_ONLY'):
            self.admit(source)
        changed = deepcopy(g.ci_evidence.policy_json(self.api, tree, f.REGISTRY)[0])
        changed['areas'][-1]['reviewAfterDays'] = 90
        with patch.dict(tree, {f.REGISTRY: blob(self.api.blob(changed))}), self.assertRaisesRegex(g.GitHubError, 'REGISTRY'):
            self.admit(source)
        self.docs(source, False)
        with self.assertRaisesRegex(g.GitHubError, 'PROTECTED_CHECK_REQUIRED'):
            self.admit(source)

    def test_revert_cannot_hide_an_intervening_runtime_change(self):
        tree = self.api.tree(self.anchor)
        broken, _, _ = self.merge(778, 'feature/app', self.anchor, {**tree, 'src/main.ts': blob(ident('other'))})
        reverted, _, _ = self.merge(779, 'docs/revert', broken, tree)
        with self.assertRaises(g.GitHubError):
            self.admit(reverted)

    def test_checker_identity_merge_tree_and_prospective_parent_are_bound(self):
        tree = self.api.tree(self.anchor)
        for path in f.DOCUMENTATION_CHECKER:
            with self.subTest(path=path), patch.dict(tree, {path: blob(ident('substitution'))}), self.assertRaisesRegex(
                    g.GitHubError, 'REPAIR_CHANGED'):
                self.admit(self.anchor)
        with patch.dict(self.api.parents, {self.tested: [self.origin.base, self.head]}), self.assertRaisesRegex(
                g.GitHubError, 'TESTED_MERGE_CHANGED'):
            self.admit(self.anchor)
        with patch.dict(self.api.tree_ids, {self.head: self.api.tree_ids[self.base]}), self.assertRaisesRegex(
                g.GitHubError, 'MERGE_TREE_CHANGED'):
            self.admit(self.anchor)
