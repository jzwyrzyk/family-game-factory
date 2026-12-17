"""Only #331 can qualify the provider history repair on the original #322 release."""
import base64
from copy import deepcopy
import unittest
from unittest.mock import patch

from test_dev_feedback_qualification import Repository, file, ident
from test_dev_repair_hold import git_blob, github as g

f = g.dev_feedback
BASE = f.PROVIDER_HISTORY_BASE
APPLICATION = f.SYNTHETIC_STAGE_RECOVERY_BASE
RENDERER = "1475fc5d54cabc75b217d7f89e3da3b99d8afcdb"
CHECKPOINT, HEAD, MERGE = map(ident, ("history checkpoint", "history registration", "protected merge"))
PIN = (331, "fix/dev-322-provider-history", CHECKPOINT, ident("checkpoint tree"))


class ProviderHistory(unittest.TestCase):
    def setUp(self):
        api = self.api = Repository()
        original = f.SYNTHETIC_PROVIDER_ENROLLMENT
        recovery, checkpoint, tree = original[:3]
        parents = {
            f.REVIEW_REPAIR_BASE: [g.DEV_ONLY_MERGED_SOURCE],
            f.SYNTHETIC_PROVIDER_FORWARD_HEAD: [f.REVIEW_REPAIR_BASE],
            recovery: [f.REVIEW_REPAIR_BASE, f.SYNTHETIC_PROVIDER_FORWARD_HEAD],
            checkpoint: [recovery], RENDERER: [checkpoint], BASE: [recovery, RENDERER],
            CHECKPOINT: [BASE], HEAD: [CHECKPOINT], MERGE: [BASE, HEAD],
        }
        api.parents.update(parents)
        api.tree_ids.update({sha: ident("tree-" + sha) for sha in parents})
        api.tree_ids.update({checkpoint: tree, BASE: api.tree_ids[RENDERER],
                             CHECKPOINT: PIN[3], MERGE: api.tree_ids[HEAD]})
        api.main = MERGE

        def module(name, value):
            raw = f"\n{name} = {value!r}\n".encode()
            oid = git_blob(raw)
            api.blobs[oid] = {"sha": oid, "encoding": "base64", "content": base64.b64encode(raw).decode()}
            return file(oid)

        def reviewed(char):
            registry = deepcopy(api.registry)
            for area in registry["areas"][1:]:
                area["sourceDigest"] = char * 64
            return file(api.blob(registry))

        before = {f.MODULE: file(ident("old")), f.REGISTRY: file(api.blob(api.registry))}
        renderer = {**{p: file(ident(p)) for p in f.SYNTHETIC_PROVIDER_PATHS}, f.REGISTRY: before[f.REGISTRY],
                    f.MODULE: module("SYNTHETIC_PROVIDER_ENROLLMENT", None)}
        installed = {**renderer, f.MODULE: module("SYNTHETIC_PROVIDER_ENROLLMENT", original)}
        self.prepared = {**installed, **{p: file(ident("new " + p)) for p in f.PROVIDER_HISTORY_PATHS},
                         f.REGISTRY: reviewed("b"), f.MODULE: module("PROVIDER_HISTORY_ENROLLMENT", None)}
        self.sealed = {**self.prepared, f.REGISTRY: reviewed("c"), f.MODULE: module("PROVIDER_HISTORY_ENROLLMENT", PIN)}
        for sha, files in ((recovery, before), (checkpoint, renderer), (BASE, installed),
                           (CHECKPOINT, self.prepared), (HEAD, self.sealed)):
            api.trees[api.tree_ids[sha]] = files
        for pr in (api.pr(322, f.SYNTHETIC_PROVIDER_BRANCH, recovery, RENDERER, BASE),
                   api.pr(331, PIN[1], BASE, HEAD, MERGE)):
            api.prs[pr["number"]] = {**pr, "user": {"id": 356692244}, "merged_by": {"id": 356692244}}
        self.pr = api.prs[331]
        links = {BASE: [api.prs[322]], HEAD: [self.pr], MERGE: [self.pr]}
        self.links = links
        self.enterContext(patch.object(api, "pages", side_effect=lambda url: deepcopy(links[url.split("/")[-2]])))
        self.enterContext(patch.object(f, "PROVIDER_HISTORY_ENROLLMENT", PIN))
        self.history = self.enterContext(patch.object(f, "interrupted_promotion_controller", return_value=True))
        self.ci = self.enterContext(patch.object(f, "original_readback_ci"))
        self.docs = self.enterContext(patch.object(f, "protected_documentation_passed", return_value=True))

    def verify(self, **kwargs):
        return f.synthetic_provider_controller(g, self.api, APPLICATION, MERGE, verify_ci=True, **kwargs)

    def test_test_hold_and_both_original_reviews(self):
        with self.assertRaises(g.StaticTestHeld):
            g._current_target(self.api, MERGE)
        self.ci.assert_not_called()
        self.docs.assert_not_called()
        self.assertTrue(self.verify(current=self.sealed))
        self.history.assert_called_with(g, self.api, APPLICATION, f.SYNTHETIC_PROVIDER_FORWARD_CONTROLLER, verify_ci=True)
        self.assertEqual([(c.args[2]["number"], c.args[3], c.args[-1]) for c in self.ci.call_args_list],
                         [(322, RENDERER, (f.SYNTHETIC_PROVIDER_FORWARD_CONTROLLER,)), (331, HEAD, (BASE,))])
        self.assertEqual([c.args[-1] for c in self.docs.call_args_list], [BASE, MERGE])

    def test_no_unregistered_alternate_or_malformed_source(self):
        for pin in (None, PIN[:-1], (332, *PIN[1:]), (331, "other", *PIN[2:]), (*PIN[:3], ident("other"))):
            with self.subTest(pin=pin), patch.object(f, "PROVIDER_HISTORY_ENROLLMENT", pin), self.assertRaises(g.GitHubError):
                self.verify()
        for parents in ([HEAD], [BASE, HEAD, MERGE], [HEAD, BASE]):
            with patch.dict(self.api.parents, {MERGE: parents}):
                self.assertFalse(self.verify())
        for commit, parents in ((HEAD, [BASE]), (HEAD, [CHECKPOINT, BASE]),
                                (CHECKPOINT, [g.DEV_ONLY_MERGED_SOURCE]), (BASE, [HEAD, RENDERER])):
            with patch.dict(self.api.parents, {commit: parents}), self.assertRaises(g.GitHubError):
                self.verify()
        with patch.object(f, "PROVIDER_HISTORY_ENROLLMENT", None), self.assertRaises(g.GitHubError):
            g._current_target(self.api, MERGE)
        self.assertFalse(f.synthetic_provider_controller(g, self.api, ident("other app"), MERGE))

    def test_exact_owner_branch_and_stable_review(self):
        for key in ("merged_by", "user"):
            with patch.dict(self.pr, {key: {"id": 2}}), self.assertRaisesRegex(g.GitHubError, "OWNER_MERGE"):
                self.verify()
        with patch.dict(self.pr["head"], ref="other"), self.assertRaises(g.GitHubError):
            self.verify()
        for sha in (HEAD, MERGE):
            with patch.dict(self.links, {sha: [self.pr, self.pr]}), self.assertRaises(g.GitHubError):
                self.verify()
        self.docs.side_effect = lambda *args: self.pr.update(title="changed") or True
        with self.assertRaisesRegex(g.GitHubError, "MERGE_CHANGED"):
            self.verify()

    def test_no_other_changes_at_either_boundary(self):
        path = "scripts/ops/dev_runtime_images.py"
        for files in (self.prepared, self.sealed):
            with patch.dict(files, {"server/app.ts": file(ident("not allowed"))}), self.assertRaises(g.GitHubError):
                self.verify()
            with patch.dict(files, {path: ("100755", "blob", ident("executable"))}), self.assertRaises(g.GitHubError):
                self.verify()
            with patch.dict(files, {f.REGISTRY: file(self.api.blob(self.api.app_registry))}), \
                    self.assertRaisesRegex(g.GitHubError, "REGISTRY_UNVERIFIED"):
                self.verify()
        with patch.dict(self.prepared, {path: self.api.tree(BASE)[path]}), self.assertRaises(g.GitHubError):
            self.verify()
        with patch.dict(self.sealed, {f.MODULE: file(ident("changed pin and code"))}), \
                self.assertRaisesRegex(g.GitHubError, "FIXED_PIN_CHANGE_UNVERIFIED"):
            self.verify()
        with self.assertRaises(g.GitHubError):
            self.verify(current=self.prepared)

    def test_expired_proof_or_failed_protected_push_cannot_be_skipped(self):
        self.history.return_value = False
        with self.assertRaises(g.GitHubError):
            self.verify()
        self.history.return_value = True
        for failures in ([False], [True, False]):
            self.docs.side_effect = failures
            with self.assertRaisesRegex(g.GitHubError, "PUSH_REQUIRED"):
                self.verify()
        self.docs.side_effect = None
        for prior in ([], [None]):
            self.ci.side_effect = [*prior, g.ci_evidence.EvidenceError("CI_RUN_EXPIRED")]
            with self.assertRaisesRegex(g.ci_evidence.EvidenceError, "CI_RUN_EXPIRED"):
                self.verify()
