"""Exercise the #311 runtime-only repair through application qualification and static TEST selection."""
from unittest import TestCase
from unittest.mock import patch

import dev_runtime_images as images
import test_dev_promoted_operator as forward

f, g, blob, ident = forward.f, forward.g, forward.file, forward.ident


class RuntimeHistoryController(TestCase):
    def setUp(self):
        previous = forward.ForwardQualification()
        previous.setUp()
        self.addCleanup(previous.doCleanups)
        self.api = api = previous.api
        self.app = previous.merge
        self.core, self.head, self.source = (ident(name) for name in ("reviewed core", "sealed repair", "protected repair"))
        self.enterContext(patch.multiple(f, RUNTIME_HISTORY_APPLICATION=self.app, RUNTIME_HISTORY_TREE=api.tree_ids[self.app]))
        original = api.tree(self.app)
        core = {**original, **{p: blob(ident("reviewed " + p)) for p in f.RUNTIME_HISTORY_PATHS},
                **{p: blob(digest) for p, digest in f.RUNTIME_HISTORY_BLOBS.items()}}
        sealed = {**core, f.RUNTIME_HISTORY_SEAL: blob(api.blob({"checkpoint": self.core}))}
        for sha, parents, tree, tree_id in (
                (self.core, [self.app], core, ident("core tree")),
                (self.head, [self.core], sealed, ident("sealed tree")),
                (self.source, [self.app, self.head], sealed, ident("sealed tree"))):
            api.parents[sha] = parents
            api.tree_ids[sha] = tree_id
            api.trees[tree_id] = tree
        number = 491  # Test fixture only. Production queries the actual merged pull request.
        self.pr = api.prs[number] = api.pr(number, f.RUNTIME_HISTORY_BRANCH, self.app, self.head, self.source)
        self.associations = [self.pr]
        pages = api.pages
        self.enterContext(patch.object(api, "pages", side_effect=lambda ep, key=None:
            self.associations if ep == f"{g.PREFIX}/commits/{self.source}/pulls" else pages(ep, key)))
        self.enterContext(patch.object(images, "github", return_value={}))
        self.enterContext(patch.object(images, "candidate_record", return_value={
            "state": "closed", "merged": True, "draft": False, "merge": g.DEV_ONLY_MERGED_SOURCE}))
        self.current_main = self.enterContext(patch.object(images.protected, "current_main"))
        api.main = self.source
        self.request = {"candidate": self.app, "source": self.source, "previousCandidate": f.APPROVED_PREDECESSOR,
                        "previousManifestKind": "update", "operation": "prepare"}

    def admit(self, **changes):
        return images.verify_update_candidate({**self.request, **changes}, self.api)

    def test_original_application_can_use_the_sealed_runtime_repair_and_test_stays_held(self):
        for phase in ("prepare", "stage", "promote"):
            with self.subTest(phase=phase):
                self.assertEqual(self.admit(operation=phase), "release")
        self.current_main.assert_called_with(self.source)
        with self.assertRaises(g.StaticTestHeld):
            g._current_target(self.api, self.source)
        self.assertEqual(images.verify_update_candidate({"candidate": self.app, "source": self.app}, self.api), "release")

    def test_image_requests_provider_phases_and_wrong_predecessors_stay_ineligible(self):
        for changes in ({"operation": None}, {"operation": "provider-fund"}, {"operation": "build"},
                        {"previousCandidate": self.source}, {"previousManifestKind": "release"}):
            with self.subTest(changes=changes), self.assertRaisesRegex(images.planner.DevError, "OPERATOR_CHANGED_APPLICATION"):
                self.admit(**changes)

    def test_only_the_reviewed_runtime_fetch_and_tests_can_change_alongside_the_controller(self):
        for path in (*f.RUNTIME_HISTORY_BLOBS, "src/child.js", ".github/workflows/jems-dev-runtime-update.yml",
                     "scripts/ops/dev_provider_controller.py"):
            with self.subTest(path=path), patch.dict(self.api.tree(self.core), {path: blob(ident("substituted"))}), \
                    self.assertRaisesRegex(g.GitHubError, "CORE_CHANGED"):
                self.admit()
        changed = "scripts/ops/dev_runtime_images.py"
        with patch.dict(self.api.tree(self.core), {changed: ("100755", "blob", ident("mode change"))}), \
                self.assertRaisesRegex(g.GitHubError, "CORE_CHANGED"):
            self.admit()

    def test_registry_policy_and_seal_are_independent_of_candidate_sources(self):
        changed = dict(self.api.app_registry, additionalPolicy=True)
        with patch.dict(self.api.tree(self.core), {f.REGISTRY: blob(self.api.blob(changed))}), \
                self.assertRaisesRegex(g.GitHubError, "REGISTRY_UNVERIFIED"):
            self.admit()
        for mutation in ({"src/child.js": blob(ident("unexpected after seal"))},
                         {f.RUNTIME_HISTORY_SEAL: blob(self.api.blob({"checkpoint": self.app}))}):
            with self.subTest(mutation=mutation), patch.dict(self.api.tree(self.head), mutation), \
                    self.assertRaisesRegex(g.GitHubError, "SEAL_CHANGED"):
                self.admit()

    def test_merge_tree_parents_and_named_closed_review_must_match(self):
        for sha, parents in ((self.head, [self.core, self.app]), (self.source, [self.head, self.app])):
            with self.subTest(sha=sha), patch.dict(self.api.parents, {sha: parents}), \
                    self.assertRaises((images.planner.DevError, g.GitHubError)):
                self.admit()
        for row, fields in ((self.pr, {"draft": True}), (self.pr, {"merged": False}),
                            (self.pr["head"], {"ref": "other"}), (self.pr["head"]["repo"], {"id": 0}),
                            (self.pr["base"], {"sha": self.head})):
            with self.subTest(fields=fields), patch.dict(row, fields), self.assertRaises(g.GitHubError):
                self.admit()
        with patch.dict(self.api.tree_ids, {self.head: self.api.tree_ids[self.core]}), \
                self.assertRaisesRegex(g.GitHubError, "GRAPH_CHANGED"):
            self.admit()
        for rows in ([], [self.pr, self.pr]):
            with self.subTest(associations=len(rows)), patch.object(self, "associations", rows), \
                    self.assertRaisesRegex(g.GitHubError, "UNIQUE_PR_REQUIRED"):
                self.admit()

    def test_evidence_reads_recheck_pr_identity_and_ignore_repository_activity(self):
        def unrelated(number, count, record):
            if number == self.pr["number"]:
                record["head"]["repo"]["open_issues_count"] = count

        self.api.on_read = unrelated
        self.assertEqual(self.admit(), "release")
        self.api.reads.clear()

        def changed_head(number, count, record):
            if number == self.pr["number"] and count == 2:
                record["head"]["sha"] = self.app

        self.api.on_read = changed_head
        with self.assertRaisesRegex(g.GitHubError, "PR_CHANGED"):
            self.admit()
