import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
import dev_runtime_images as images
from dev_runtime_images import environment_github as g
f = g.dev_feedback

def ident(letter):
    return letter * 40

def file(sha):
    return ("100644", "blob", sha)

class SyntheticDevEnrollmentTests(unittest.TestCase):
    def test_exact_source_merge_is_held_and_cannot_admit_altered_tree(self):
        base, checkpoint, registered, head, merge, tree = map(ident, "abcdef")
        api = Mock()
        record = {"base": {"sha": base}, "head": {"sha": head}, "merge_commit_sha": merge,
                  "merged_by": {"id": 356692244}}
        added = {"server/agent/premium-privacy.ts", "scripts/ops/test_dev_synthetic_release.py"}
        before = {p: file(ident("1")) for p in f.SYNTHETIC_DEV_PATHS - added}
        before["src/untouched.ts"] = file(ident("2"))
        prepared = {**before, **{p: file(ident("3")) for p in f.SYNTHETIC_DEV_PATHS}}
        qualified = {**prepared, f.MODULE: file(ident("4"))}
        sealed = {**qualified, f.REGISTRY: file(ident("5"))}
        parents = {merge: [base, head], head: [registered], registered: [checkpoint]}
        files = {base: before, checkpoint: prepared, registered: qualified, head: sealed, merge: dict(sealed)}
        api.pages.return_value = [{"number": f.SYNTHETIC_DEV_PR, "merge_commit_sha": merge}]
        with patch.multiple(f, SYNTHETIC_DEV_BASE=base, SYNTHETIC_DEV_CHECKPOINT=(checkpoint, tree)), \
             patch.object(f, "initial_provider_controller", return_value=True), \
             patch.object(f, "registry_matches"), patch.object(f, "fixed_pin_change"), \
             patch.object(f, "original_readback_ci") as ci, patch.object(f, "protected_documentation_passed", return_value=True), \
             patch.object(g, "_commit_parents", side_effect=lambda api, sha: parents[sha]), \
             patch.object(g, "_files", side_effect=lambda api, sha: files[sha]), \
             patch.object(g, "_descends_from", return_value=True), \
             patch.object(g, "_repair_pr", return_value=record), \
             patch.object(g.ci_evidence, "commit", side_effect=lambda api, sha: {"tree": {"sha": tree if sha == checkpoint else merge}}):
            self.assertTrue(f.synthetic_dev_release(g, api, merge, verify_ci=True))
            ci.assert_called_once()
            self.assertTrue(f.static_hold(g, api, merge, parents[merge], sealed))
            with patch.dict(files[merge], {"src/untouched.ts": file(ident("9"))}), self.assertRaises(g.GitHubError):
                f.synthetic_dev_release(g, api, merge, verify_ci=True)
            with patch.dict(record, {"merged_by": {"id": 42}}), self.assertRaises(g.GitHubError):
                f.synthetic_dev_release(g, api, merge, verify_ci=True)
            with patch.dict(prepared, {"src/untouched.ts": file(ident("9"))}), self.assertRaises(g.GitHubError):
                f.synthetic_dev_release(g, api, merge, verify_ci=True)

    def test_dormant_release_never_qualifies_provider_or_fixed_build(self):
        candidate = ident("a")
        api = Mock()
        with patch.object(f, "SYNTHETIC_DEV_CHECKPOINT", (ident("b"), ident("c"))), \
             patch.object(f, "synthetic_dev_release", return_value=True), \
             patch.object(images.protected, "current_main"):
            self.assertEqual(images.verify_update_candidate({"candidate": candidate, "source": candidate}, api), "release")
            for extra, kwargs in (({"operation": "provider-plan"}, {"provider_preflight": True}),
                                  ({"servicesRetry": True}, {}), ({}, {"fixed_controller": ident("d")})):
                with self.subTest(extra=extra, kwargs=kwargs), self.assertRaisesRegex(images.planner.DevError, "DEV_SYNTHETIC_IMAGE_ONLY_ROUTE_REQUIRED"):
                    images.verify_update_candidate({"candidate": candidate, "source": candidate, **extra}, api, **kwargs)

if __name__ == "__main__":
    unittest.main()
