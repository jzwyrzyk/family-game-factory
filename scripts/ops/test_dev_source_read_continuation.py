"""Source and native evidence requirements for the DEV transport repair over #318."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

import test_dev_documentation_continuation as docs


class SourceReadContinuation(TestCase):
    def setUp(self):
        history = docs.DocumentationContinuation()
        history.setUp()
        self.addCleanup(history.doCleanups)
        self.history, self.api = history, history.api
        g, f, api = docs.g, docs.f, history.api
        checkpoint, draft = docs.ident('app-only stage checkpoint'), docs.ident('original 308')
        integrated, reviewed = docs.ident('integrated original 308'), docs.ident('previously reviewed transport')
        app, app_review = docs.ident('original app-only implementation'), docs.ident('reviewed app-only controller')
        self.enterContext(patch.multiple(f, SOURCE_READ_BASE=history.anchor, SOURCE_READ_CHECKPOINT=checkpoint,
                                         SOURCE_READ_DRAFT=draft, SOURCE_READ_INTEGRATION=integrated, SOURCE_READ_REVIEWED=reviewed,
                                         SOURCE_READ_APP_IMPLEMENTATION=app, SOURCE_READ_APP_REVIEWED=app_review))
        tree = {**api.tree(history.anchor), 'scripts/ops/dev_runtime_images.py': docs.blob(docs.ident('reviewed transport'))}
        self.before = tree
        api.parents.update({checkpoint: [app_review], app_review: [app], app: [reviewed], reviewed: [integrated]})
        api.parents[integrated] = [draft, history.anchor]
        for sha in (integrated, reviewed, app, app_review):
            api.tree_ids[sha] = api.tree_ids[history.anchor]
        api.tree_ids[checkpoint] = docs.ident('transport tree')
        api.trees[api.tree_ids[checkpoint]] = tree
        self.current = {**tree, **{path: docs.blob(docs.ident(path + ' reviewed change')) for path in
                                    (f.MODULE, f.SOURCE_READ_TEST, 'docs/operations/DEV-RUNTIME-UPDATES.md')}}
        registry = deepcopy(g.ci_evidence.policy_json(api, tree, f.REGISTRY)[0])
        registry['areas'][-1]['reviewReason'] = 'Reviewed exact merged source transport and all original authorities.'
        self.current[f.REGISTRY] = docs.blob(api.blob(registry))
        self.source, self.head, tested = history.merge(308, f.SOURCE_READ_BRANCH, history.anchor, self.current)
        api.parents[self.head] = [checkpoint]
        workflow = f'{g.PREFIX}/actions/workflows/test.yml/runs?event=pull_request&head_sha='
        history.pages[workflow + self.head] = [{**history.pages[workflow + history.head][0], 'id': 202}]
        history.pages[f'{g.PREFIX}/actions/runs/202/artifacts'] = [{'name': 'arcade-validation-' + tested + '-1'}]
        protected = f'{g.PREFIX}/actions/workflows/documentation.yml/runs?event=push&head_sha='
        run = history.pages[protected + history.anchor][0]
        history.pages[protected + self.source] = [{**run, 'head_sha': self.source, 'id': 902}]
        jobs = f'{g.PREFIX}/actions/runs/901/attempts/1/jobs'
        history.pages[jobs.replace('/901/', '/902/')] = [{**history.pages[jobs][0], 'head_sha': self.source, 'run_id': 902}]

    def test_native_phase_admission_preserves_original_release_and_static_test_hold(self):
        for phase in ('stage', 'promote'):
            with self.subTest(phase=phase):
                self.assertEqual(self.history.admit(self.source, phase), 'release')
                self.assertEqual(self.history.origin.ci.call_args.args[2], self.head)
        with self.assertRaises(docs.g.StaticTestHeld):
            docs.g._current_target(self.api, self.source)
        with self.assertRaises(docs.original.history.images.planner.DevError):
            self.history.admit(self.source, 'provider-fund')

    def test_superseded_app_checkpoint_and_missing_final_ci_are_held(self):
        g, f = docs.g, docs.f
        for commit in (self.head, f.SOURCE_READ_CHECKPOINT, f.SOURCE_READ_APP_REVIEWED):
            with self.subTest(commit=commit), patch.dict(self.api.parents, {commit: [f.SOURCE_READ_REVIEWED]}), \
                    self.assertRaisesRegex(g.GitHubError, 'MERGE_PARENTS_CHANGED'):
                f.source_read_continuation(g, self.api, self.source, self.current, 'stage')
        path = f'{g.PREFIX}/actions/workflows/test.yml/runs?event=pull_request&head_sha={self.head}'
        for runs in ([], [dict(self.history.pages[path][0], run_attempt=2)]):
            with self.subTest(runs=runs), patch.dict(self.history.pages, {path: runs}), \
                    self.assertRaisesRegex(g.GitHubError, 'ORIGINAL_CI_REQUIRED'):
                self.history.admit(self.source)

    def test_new_runtime_code_wrong_parent_or_missing_protected_evidence_is_held(self):
        with patch.dict(self.current, {'scripts/ops/dev_runtime_images.py': docs.blob(docs.ident('changed after review'))}), \
                self.assertRaisesRegex(docs.g.GitHubError, 'CHECKPOINT_CHANGED'):
            self.history.admit(self.source)
        with patch.dict(self.api.parents, {self.head: [self.history.anchor]}), \
                self.assertRaisesRegex(docs.g.GitHubError, 'PARENTS_CHANGED'):
            self.history.admit(self.source)
        self.history.pages[f'{docs.g.PREFIX}/actions/runs/902/attempts/1/jobs'] = []
        with self.assertRaisesRegex(docs.g.GitHubError, 'PROTECTED_CHECK_REQUIRED'):
            self.history.admit(self.source)
