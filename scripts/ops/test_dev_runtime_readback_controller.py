"""Check #300's exact controller lineage and original PR CI through the #311 gates."""
import copy
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import test_dev_runtime_history_controller as history

f, g, blob, ident = history.f, history.g, history.blob, history.ident


class ReadbackController(TestCase):
    def setUp(self):
        earlier = history.RuntimeHistoryController()
        earlier.setUp()
        self.addCleanup(earlier.doCleanups)
        self.api = api = earlier.api
        self.base, self.app = earlier.source, earlier.app
        self.original, self.integrated, self.core, self.head, self.source, self.tested = (
            ident("readback " + name) for name in ("original", "integration", "implementation", "head", "merge", "tested"))
        self.enterContext(patch.multiple(f, READBACK_BASE=self.base, READBACK_ORIGINAL=self.original,
                                        READBACK_INTEGRATION=self.integrated))
        api.parents[self.original] = []
        baseline = api.tree(self.base)
        integrated = {**baseline, "scripts/environments/github.py": blob(ident("existing #300"))}
        implementation = {**integrated, **{p: blob(ident("implementation " + p)) for p in f.READBACK_IMPLEMENTATION},
                          **{path: blob(digest) for path, digest in f.READBACK_BLOBS.items()}}
        sealed = {**implementation, f.READBACK_SEAL: blob(api.blob({"checkpoint": self.core}))}
        for sha, parents, tree, tree_id in (
                (self.integrated, [self.base, self.original], integrated, ident("integration tree")),
                (self.core, [self.integrated], implementation, ident("implementation tree")),
                (self.head, [self.core], sealed, ident("sealed readback tree")),
                (self.tested, [self.base, self.head], sealed, ident("sealed readback tree")),
                (self.source, [self.base, self.head], sealed, ident("sealed readback tree"))):
            api.parents[sha] = parents
            api.tree_ids[sha] = tree_id
            api.trees[tree_id] = tree
        self.pr = api.prs[300] = api.pr(300, f.READBACK_BRANCH, self.base, self.head, self.source)
        self.pr['merged_at'] = '2026-12-04T22:00:00Z'
        self.links = [self.pr]
        repo = {'id': g.ci_evidence.REPOSITORY_ID, 'full_name': g.ci_evidence.REPOSITORY}
        self.runs = [dict(id=100, event='pull_request', run_attempt=1, updated_at='2026-12-04T21:00:00Z',
                          repository=repo, head_repository=repo)]
        self.artifacts = [{'name':'arcade-validation-' + self.tested + '-1'}]
        pages = api.pages
        def read(endpoint, key=None):
            if endpoint in (f'{g.PREFIX}/commits/{self.source}/pulls', f'{g.PREFIX}/commits/{self.head}/pulls'):
                return copy.deepcopy(self.links)
            if endpoint == f'{g.PREFIX}/actions/workflows/test.yml/runs?event=pull_request&head_sha={self.head}':
                return copy.deepcopy(self.runs)
            if endpoint == f'{g.PREFIX}/actions/runs/100/artifacts':
                return copy.deepcopy(self.artifacts)
            return pages(endpoint, key)
        self.enterContext(patch.object(api, 'pages', side_effect=read))
        self.enterContext(patch.object(g.ci_evidence, 'required_suites', return_value=({'alpha': ['first']}, 'manifest')))
        self.ci = self.enterContext(patch.object(g.ci_evidence, 'verify_run'))
        self.request = dict(earlier.request, source=self.source)
        api.main = self.source

    def admit(self, phase='stage', **changes):
        return history.images.verify_update_candidate({**self.request, 'operation':phase, **changes}, self.api)

    def test_only_stage_and_promote_may_consume_authenticated_original_ci(self):
        for phase in ('stage','promote'):
            self.assertEqual(self.admit(phase), 'release')
            args, kwargs = self.ci.call_args
            self.assertEqual((args[2], args[3]['sha'], args[3]['tree']['sha'], args[4]['number']),
                             (self.head, self.tested, self.api.tree_ids[self.source], 300))
            self.assertEqual(kwargs, {'closed_merge': True})
        for phase in ('prepare','build','provider-fund'):
            with self.subTest(phase=phase), self.assertRaises(history.images.planner.DevError):
                self.admit(phase)
        with self.assertRaises(g.StaticTestHeld):
            g._current_target(self.api, self.source)
        self.assertEqual(self.ci.call_count, 2)

    def test_rejects_unknown_graph_substitutions_and_receipt_or_workflow_changes(self):
        for revision, parents in ((self.source, [self.head, self.base]), (self.head, [self.core,self.app]),
                                  (self.core,[self.app]), (self.tested, [self.head,self.base])):
            with self.subTest(revision=revision), patch.dict(self.api.parents,{revision:parents}), self.assertRaises(
                    (g.GitHubError, history.images.planner.DevError)):
                self.admit()
        with patch.dict(self.api.tree_ids, {self.tested: self.api.tree_ids[self.core]}), self.assertRaisesRegex(
                g.GitHubError, 'TESTED_MERGE_CHANGED'):
            self.admit()
        with patch.dict(self.api.tree(self.core), {'.github/workflows/test.yml': blob(ident('different workflow'))}), \
                self.assertRaisesRegex(g.GitHubError,'PATHS_CHANGED'):
            self.admit()
        with patch.dict(self.api.tree(self.core), {'scripts/environments/ci_evidence.py': blob(ident('weaker reader'))}), \
                self.assertRaisesRegex(g.GitHubError, 'PATHS_CHANGED'):
            self.admit()
        with patch.dict(self.api.tree(self.head), {f.READBACK_SEAL:blob(self.api.blob({'checkpoint':self.head}))}), \
                self.assertRaisesRegex(g.GitHubError,'SEAL_CHANGED'):
            self.admit()
        for rows in ([], self.links*2):
            with patch.object(self, 'links',rows), self.assertRaisesRegex(g.GitHubError,'UNIQUE_PR_REQUIRED'):
                self.admit()
        with patch.dict(self.pr['base'],sha=self.app), self.assertRaisesRegex(g.GitHubError, 'PR_CHANGED'):
            self.admit()

    def test_rerun_duplicate_changed_or_postmerge_evidence_stops(self):
        for rows in ([], self.runs*2, [{**self.runs[0],'run_attempt':2}], [{**self.runs[0],'event':'push'}],
                     [{**self.runs[0],'updated_at':'2026-12-04T23:00:00Z'}]):
            with self.subTest(rows=rows), patch.object(self,'runs',rows), self.assertRaises(g.GitHubError):
                self.admit()
        for rows in ([], self.artifacts*2, [{'name':'arcade-validation-unknown-1'}]):
            with self.subTest(rows=rows), patch.object(self,'artifacts',rows), self.assertRaises(g.GitHubError):
                self.admit()
        self.ci.side_effect = g.ci_evidence.EvidenceError('CI_RECEIPT_ARCHIVE_MISMATCH')
        with self.assertRaisesRegex(g.ci_evidence.EvidenceError,'ARCHIVE_MISMATCH'):
            self.admit()


class ClosedOriginalCI(TestCase):
    def test_original_archive_and_every_job_are_required_after_native_pr_associations_clear(self):
        with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[2] / 'tests'), *sys.path]):
            import test_environment_ci_evidence as native
        api = native.API()
        pr = {**api.pr, 'state':'closed', 'merged':True}
        run = {**api.run, 'pull_requests':[]}
        tree = native.ci.tree(api,api.commits[native.MERGE])
        suites, manifest = native.ci.required_suites(api,tree,tree)
        args = (api,run,native.HEAD,api.commits[native.MERGE],pr,suites,manifest,native.NOW)
        with self.assertRaisesRegex(native.ci.EvidenceError,'PR_MISMATCH'):
            native.ci.verify_run(*args)
        proof = native.ci.verify_run(*args, closed_merge=True)
        self.assertEqual((proof['sourceHeadSha'],proof['testedSha'],proof['sourceTree']),
                         (native.HEAD,native.MERGE,native.TREE))
        for changed in ({'state':'open'}, {'merged':False}):
            with patch.dict(pr,changed), self.assertRaisesRegex(native.ci.EvidenceError, 'PR_MISMATCH'):
                native.ci.verify_run(*args,closed_merge=True)
        with patch.dict(run,{'pull_requests':[{'number':999}]}), self.assertRaisesRegex(
                native.ci.EvidenceError,'PR_MISMATCH'):
            native.ci.verify_run(*args,closed_merge=True)
        with patch.dict(api.jobs[-1],{'conclusion':'failure'}), self.assertRaisesRegex(
                native.ci.EvidenceError,'CI_JOB_NOT_SUCCESSFUL'):
            native.ci.verify_run(*args,closed_merge=True)
