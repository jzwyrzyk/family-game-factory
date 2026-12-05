"""Verify source admission for the inspected #311 forward completion and its prior seal."""
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import test_dev_runtime_readback_controller as original


class RecoverySource(TestCase):
    def setUp(self):
        earlier = original.ReadbackController()
        earlier.setUp()
        self.addCleanup(earlier.doCleanups)
        self.earlier = earlier
        f, api = original.f, earlier.api
        prior = earlier.head
        self.enterContext(patch.object(f, 'READBACK_BEFORE_RECOVERY', prior))
        core = original.ident('partial stage implementation')
        head = original.ident('partial stage sealed review')
        sealed_tree_id = original.ident('partial stage sealed tree')
        changes = {path: original.blob(original.ident(path)) for path in f.READBACK_RECOVERY_PATHS}
        changes.update({path: original.blob(digest) for path, digest in f.READBACK_RECOVERY_BLOBS.items()})
        implementation = {**api.tree(prior), **changes}
        current = {**implementation, f.READBACK_SEAL: original.blob(api.blob({'checkpoint': core}))}
        for sha, parents, tree, tree_id in (
                (core, [prior], implementation, original.ident('partial stage implementation tree')),
                (head, [core], current, sealed_tree_id),
                (earlier.tested, [earlier.base, head], current, sealed_tree_id),
                (earlier.source, [earlier.base, head], current, sealed_tree_id)):
            api.parents[sha] = parents
            api.tree_ids[sha] = tree_id
            api.trees[tree_id] = tree
        earlier.head = head
        earlier.pr['head']['sha'] = head
        self.core, self.current = core, current

    def test_qualification_reuses_the_application_and_verifies_the_new_review(self):
        for phase in ('stage', 'promote'):
            with self.subTest(phase=phase):
                self.assertEqual(self.earlier.admit(phase), 'release')
                self.assertEqual(self.earlier.ci.call_args.args[2], self.earlier.head)
        with self.assertRaises(original.g.StaticTestHeld):
            original.g._current_target(self.earlier.api, self.earlier.source)
        for phase in ('prepare', 'build', 'provider-fund'):
            with self.subTest(phase=phase), self.assertRaises(original.history.images.planner.DevError):
                self.earlier.admit(phase)

    def test_substituting_a_controller_workflow_or_release_base_is_rejected(self):
        api = self.earlier.api
        for path in ('scripts/ops/dev_runtime_update.py', '.github/workflows/jems-dev-runtime-update.yml'):
            with self.subTest(path=path), patch.dict(api.tree(self.core), {path: original.blob(original.ident('other'))}), \
                    self.assertRaisesRegex(original.g.GitHubError, 'PATHS_CHANGED'):
                self.earlier.admit()
        with patch.dict(api.parents, {self.core: [self.earlier.base]}), \
                self.assertRaisesRegex(original.g.GitHubError, 'PARENTS_CHANGED'):
            self.earlier.admit()
        with patch.dict(self.current, {original.f.READBACK_SEAL: original.blob(api.blob({'checkpoint': self.earlier.head}))}), \
                self.assertRaisesRegex(original.g.GitHubError, 'SEAL_CHANGED'):
            self.earlier.admit()

    def test_historical_pr_base_still_requires_both_actual_merge_parents_and_tree(self):
        earlier = self.earlier
        historical = original.f.READBACK_RECORDED_BASE
        with patch.dict(earlier.pr['base'], sha=historical):
            self.assertEqual(earlier.admit(), 'release')
            self.assertEqual(earlier.ci.call_args.kwargs['reviewed_bases'], (earlier.base, historical))
            for revision in (earlier.tested, earlier.source):
                with self.subTest(revision=revision), patch.dict(earlier.api.parents, {revision: [historical, earlier.head]}), \
                        self.assertRaises((original.g.GitHubError, original.history.images.planner.DevError)):
                    earlier.admit()
                with patch.dict(earlier.api.tree_ids, {revision: earlier.api.tree_ids[self.core]}), \
                        self.assertRaises(original.g.GitHubError):
                    earlier.admit()
        with patch.dict(earlier.pr['base'], sha=original.ident('unrelated recorded base')), \
                self.assertRaisesRegex(original.g.GitHubError, 'PR_CHANGED'):
            earlier.admit()


class NativeClosedRun(TestCase):
    def test_historical_and_current_metadata_do_not_change_the_tested_git_parent(self):
        with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[2] / 'tests'), *sys.path]):
            import test_environment_ci_evidence as native
        api = native.API()
        pr = {**api.pr, 'state': 'closed', 'merged': True}
        tested = api.commits[native.MERGE]
        tree = native.ci.tree(api, tested)
        suites, manifest = native.ci.required_suites(api, tree, tree)
        bases = (native.MAIN, original.f.READBACK_RECORDED_BASE)
        assoc = api.run['pull_requests'][0]
        args = (api, api.run, native.HEAD, tested, pr, suites, manifest, native.NOW)
        for pr_base in bases:
            for run_base in bases:
                with self.subTest(pr_base=pr_base, run_base=run_base), patch.dict(pr['base'], sha=pr_base), \
                        patch.dict(assoc['base'], sha=run_base):
                    proof = native.ci.verify_run(*args, closed_merge=True, reviewed_bases=bases)
                    self.assertEqual(proof['testedSha'], native.MERGE)
        for record in (pr['base'], assoc['base'], assoc['head'], tested['parents'][0]):
            with patch.dict(record, sha=original.ident('unrelated')), self.assertRaisesRegex(
                    native.ci.EvidenceError, 'PR_MISMATCH'):
                native.ci.verify_run(*args, closed_merge=True, reviewed_bases=bases)
        with patch.dict(tested['parents'][0], sha=bases[1]), self.assertRaisesRegex(
                native.ci.EvidenceError, 'PR_MISMATCH'):
            native.ci.verify_run(*args, closed_merge=True, reviewed_bases=bases)
        with self.assertRaisesRegex(native.ci.EvidenceError, 'PR_MISMATCH'):
            native.ci.verify_run(*args, reviewed_bases=bases)
