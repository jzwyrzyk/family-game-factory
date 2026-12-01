"""Protected GitHub merge and static TEST routing for the exact artwork reopen repair."""
import copy
import unittest
from unittest.mock import patch

import test_dev_artwork_repair as artwork
from test_dev_repair_hold import REPO, file, github


CONTROL_HEAD, INSTALLED, SYNC, MERGED, LATER = [
    artwork.ident("reopen-" + name) for name in ("control", "installed", "sync", "merged", "later")]
ADDED = "tests/sketch-gpu-replay.cjs"
PRODUCT = "src/drawing/png-replay.ts"
LEDGER = "DELIVERY-STATE.md"


class ReopenQualificationTests(unittest.TestCase):
    def setUp(self):
        # Exercise the actual #267, #271 and #276 qualification paths in the same repository.
        history = artwork.ArtworkRepairTests()
        history.setUp()
        self.addCleanup(history.doCleanups)
        history.drawing_repository()
        self.api = api = history.api
        self.enterContext(patch.object(github, "DEV_REOPEN_PREDECESSOR", artwork.DRAWING_MERGE))
        base = dict(api.tree(artwork.DRAWING_MERGE))
        base[PRODUCT] = file(artwork.ident("previous renderer"))
        base[LEDGER] = file(artwork.ident("documented #276 rollout"))
        registry = github.ci_evidence.policy_json(api, base, github.DOC_REGISTRY)[0]
        example = registry["areas"][0]
        for area_id in github.DEV_REOPEN_AREAS:
            if not any(row["id"] == area_id for row in registry["areas"]):
                registry["areas"].append({**example, "id": area_id})
        base[github.DOC_REGISTRY] = file(api.put_registry(registry))
        app_registry = copy.deepcopy(registry)
        protected_registry = copy.deepcopy(registry)
        for row in app_registry["areas"]:
            if row["id"] in (*github.DEV_REOPEN_AREAS, "delivery"):
                row.update(sourceDigest="app " + row["id"], reviewReason="reviewed app inputs")
        for row in protected_registry["areas"]:
            if row["id"] == "delivery":
                row.update(sourceDigest="control with exact ledger", reviewReason="reviewed protected controls")
        merged_registry = copy.deepcopy(protected_registry)
        for row in merged_registry["areas"]:
            if row["id"] in github.DEV_REOPEN_AREAS:
                row.update(next(area for area in app_registry["areas"] if area["id"] == row["id"]))
            if row["id"] == "validation":
                row.update(github.DEV_REOPEN_INTEGRATED_VALIDATION)
        blobs = {path: (base[path][2] if path in base else None, artwork.ident("corrected " + path))
                 for path in (PRODUCT, ADDED, LEDGER)}
        self.enterContext(patch.multiple(github, DEV_REOPEN_BLOBS=blobs, DEV_REOPEN_REGISTRY=api.put_registry(app_registry)))
        app = {**base, **{p: file(oid) for p, (_, oid) in blobs.items()}, github.DOC_REGISTRY: file(github.DEV_REOPEN_REGISTRY)}
        # H1 had an additional unpackaged module and a different import in png-replay.ts.
        initial = {**app, "src/drawing/sheet-replay.ts": file(artwork.ident("old module")), PRODUCT: file(artwork.ident("old import"))}
        protected = {**base, **{p: file(artwork.ident("control " + p)) for p in github.DEV_REOPEN_CONTROL_PATHS},
                     LEDGER: app[LEDGER], github.DOC_REGISTRY: file(api.put_registry(protected_registry))}
        merged = {**protected, PRODUCT: app[PRODUCT], ADDED: app[ADDED], github.DOC_REGISTRY: file(api.put_registry(merged_registry))}
        self.app_registry = app_registry
        self.protected_registry = protected_registry
        self.merged_registry = merged_registry
        for commit, parents, tree_id, files in (
                (github.DEV_REOPEN_DOCS_HEAD, [artwork.DRAWING_MERGE], github.DEV_REOPEN_BASE_TREE, base),
                (github.DEV_REOPEN_BASE, [artwork.DRAWING_MERGE, github.DEV_REOPEN_DOCS_HEAD], github.DEV_REOPEN_BASE_TREE, base),
                (github.DEV_REOPEN_INITIAL_HEAD, [github.DEV_REOPEN_BASE], github.DEV_REOPEN_INITIAL_TREE, initial),
                (github.DEV_REOPEN_HEAD, [github.DEV_REOPEN_INITIAL_HEAD], artwork.ident("corrected app tree"), app),
                (CONTROL_HEAD, [github.DEV_REOPEN_BASE], artwork.ident("controls tree"), protected),
                (INSTALLED, [github.DEV_REOPEN_BASE, CONTROL_HEAD], artwork.ident("controls tree"), protected),
                (SYNC, [github.DEV_REOPEN_HEAD, INSTALLED], artwork.ident("sync tree"), merged),
                (MERGED, [INSTALLED, SYNC], artwork.ident("sync tree"), merged),
                (LATER, [MERGED], artwork.ident("later docs tree"), {**merged, LEDGER: file(artwork.ident("later readback"))})):
            api.parents[commit] = parents
            api.tree_ids[commit] = tree_id
            api.trees[tree_id] = files

        def pr(number, branch, base_sha, head, merged_sha):
            return {**copy.deepcopy(api.drawing), "number": number, "merge_commit_sha": merged_sha,
                    "base": {"repo": dict(REPO), "ref": "main", "sha": base_sha},
                    "head": {"repo": dict(REPO), "ref": branch, "sha": head}}
        self.app = pr(279, github.DEV_REOPEN_BRANCH, INSTALLED, SYNC, MERGED)
        self.control = pr(991, github.DEV_REOPEN_CONTROL_BRANCH, github.DEV_REOPEN_BASE, CONTROL_HEAD, INSTALLED)
        self.links = [copy.deepcopy(self.control)]
        request, pages = api.request, api.pages

        def read(endpoint):
            if endpoint == f"{github.PREFIX}/pulls/279":
                return copy.deepcopy(self.app)
            if endpoint == f"{github.PREFIX}/pulls/991":
                return copy.deepcopy(self.control)
            return request(endpoint)

        def list_rows(endpoint, key=None):
            if endpoint == f"{github.PREFIX}/commits/{INSTALLED}/pulls":
                return copy.deepcopy(self.links)
            return pages(endpoint, key)

        self.enterContext(patch.object(api, "request", side_effect=read))
        self.enterContext(patch.object(api, "pages", side_effect=list_rows))

    def hold(self, sha):
        self.api.main = sha
        with patch.object(github, "check_source") as checks:
            result = github.choose_candidate(self.api, 99, [])
            checks.assert_not_called()
            self.assertEqual(result, {"eligible": False, "reason": "STATIC_TEST_HELD_FOR_DEV_ONLY_MERGE"})

    def reject(self):
        self.assertRaises(github.GitHubError, github.reviewed_dev_repair, self.api, MERGED)
        self.api.main = MERGED
        with patch.object(github, "check_source") as checks:
            result = github.choose_candidate(self.api, 99, [])
            checks.assert_not_called()
            self.assertEqual(result, {"eligible": False, "reason": "SOURCE_NO_LONGER_CURRENT"})

    def test_verified_release_holds_app_and_operations_only_successor(self):
        self.assertTrue(github.is_drawing_reopen_merge(self.api, MERGED))
        self.assertTrue(github.reviewed_dev_repair(self.api, MERGED))
        for sha in (MERGED, LATER):
            self.hold(sha)
        for sha in (artwork.DRAWING_MERGE, github.DEV_REOPEN_BASE, github.DEV_REOPEN_INITIAL_HEAD,
                    github.DEV_REOPEN_HEAD, INSTALLED, SYNC, LATER):
            with self.subTest(sha=sha):
                self.assertFalse(github.is_drawing_reopen_merge(self.api, sha))
                if sha != artwork.DRAWING_MERGE:
                    self.assertFalse(github.reviewed_dev_repair(self.api, sha))

    def test_control_held_with_application_still_open_but_changed_control_is_rejected(self):
        with patch.dict(self.app, state="open", merged=False):
            self.hold(INSTALLED)
            self.assertTrue(github.reviewed_dev_repair(self.api, artwork.DRAWING_MERGE))
        for obj, changes in ((self.control["head"], {"ref": "lookalike"}),
                             (self.api.tree(INSTALLED), {PRODUCT: file(artwork.ident("app on control"))}),
                             (self.api.tree(INSTALLED), {LEDGER: file(artwork.ident("unreviewed ledger"))})):
            with self.subTest(changes=changes), patch.dict(obj, changes), self.assertRaises(github.GitHubError):
                github._current_target(self.api, INSTALLED)

    def test_exact_application_changes_include_the_previously_absent_regular_test(self):
        for sha, edits in ((github.DEV_REOPEN_BASE, {ADDED: file(artwork.ident("already present"))}),
                           (github.DEV_REOPEN_HEAD, {ADDED: ("100755", "blob", github.DEV_REOPEN_BLOBS[ADDED][1])}),
                           (MERGED, {ADDED: ("120000", "blob", github.DEV_REOPEN_BLOBS[ADDED][1])}),
                           (MERGED, {"src/drawing/sheet-replay.ts": file(artwork.ident("unpackaged module"))}),
                           (MERGED, {"src/unreviewed.ts": file(artwork.ident("unexpected"))})):
            with self.subTest(sha=sha, edits=edits), patch.dict(self.api.tree(sha), edits):
                self.reject()

    def test_documents_checkpoints_sync_and_protected_parents_are_independent(self):
        for obj, changed in (
                (self.api.parents, {github.DEV_REOPEN_BASE: [github.DEV_REOPEN_DOCS_HEAD]}),
                (self.api.parents, {github.DEV_REOPEN_DOCS_HEAD: [github.DEV_REOPEN_BASE]}),
                (self.api.tree_ids, {github.DEV_REOPEN_BASE: self.api.tree_ids[CONTROL_HEAD]}),
                (self.api.parents, {github.DEV_REOPEN_INITIAL_HEAD: [INSTALLED]}),
                (self.api.tree_ids, {github.DEV_REOPEN_INITIAL_HEAD: self.api.tree_ids[github.DEV_REOPEN_HEAD]}),
                (self.api.parents, {github.DEV_REOPEN_HEAD: [github.DEV_REOPEN_BASE]}),
                (self.api.tree_ids, {CONTROL_HEAD: self.api.tree_ids[github.DEV_REOPEN_HEAD]}),
                (self.api.parents, {INSTALLED: [CONTROL_HEAD, github.DEV_REOPEN_BASE]}),
                (self.api.tree_ids, {SYNC: self.api.tree_ids[github.DEV_REOPEN_HEAD]})):
            with self.subTest(changed=changed), patch.dict(obj, changed):
                self.reject()

    def test_pr_metadata_lag_fork_or_missing_control_link_fails_closed(self):
        for obj, change in ((self.app, {"state": "open"}), (self.app["head"], {"repo": {"id": 0, "full_name": "fork/project"}}),
                            (self.control["head"], {"sha": github.DEV_REOPEN_HEAD}),
                            (self.control["base"], {"sha": artwork.DRAWING_MERGE})):
            with self.subTest(change=change), patch.dict(obj, change):
                self.reject()
        with patch.object(self, "links", []):
            self.reject()
        with patch.object(self, "links", self.links * 2):
            self.reject()

    def test_lag_or_stale_checkpoint_never_enters_static_test(self):
        for parents in ([github.DEV_REOPEN_INITIAL_HEAD, INSTALLED], [INSTALLED, github.DEV_REOPEN_HEAD]):
            with self.subTest(parents=parents), patch.dict(self.api.parents, {SYNC: parents}):
                self.api.main = MERGED
                self.assertFalse(github.is_drawing_reopen_merge(self.api, MERGED))
                self.assertFalse(github.reviewed_dev_repair(self.api, MERGED))
                with self.assertRaises(github.GitHubError):
                    github._current_target(self.api, MERGED)

    def test_merge_requires_four_reviewed_rows_and_protected_delivery_row(self):
        for registry in (self.app_registry, self.protected_registry):
            with patch.dict(self.api.tree(MERGED), {github.DOC_REGISTRY: file(self.api.put_registry(registry))}):
                self.reject()

    def test_integrated_validation_pins_review_fields_and_exact_checkpoint_digest(self):
        self.assertEqual(set(github.DEV_REOPEN_INTEGRATED_VALIDATION), {"reviewedAt", "reviewOutcome", "reviewReason"})
        for changes in ({"reviewOutcome": "updated"}, {"reviewedAt": "later"}, {"reviewReason": "unreviewed"},
                        {"sourceDigest": "protected base digest"}, {"sources": ["different/*"]}):
            registry = copy.deepcopy(self.merged_registry)
            next(area for area in registry["areas"] if area["id"] == "validation").update(changes)
            with self.subTest(changes=changes), patch.dict(self.api.tree(MERGED), {
                    github.DOC_REGISTRY: file(self.api.put_registry(registry))}):
                self.reject()
        protected = copy.deepcopy(self.protected_registry)
        next(area for area in protected["areas"] if area["id"] == "validation")["reviewReason"] = "changed independently"
        with patch.dict(self.api.tree(INSTALLED), {github.DOC_REGISTRY: file(self.api.put_registry(protected))}):
            self.reject()

    def test_live_control_and_application_pr_are_reread_after_tree_checks(self):
        original = self.api.request
        for number, final_read in ((279, 3), (991, 2)):
            calls = 0

            def change_on_reread(endpoint):
                nonlocal calls
                value = original(endpoint)
                if endpoint == f"{github.PREFIX}/pulls/{number}":
                    calls += 1
                    if calls == final_read:
                        value["head"]["sha"] = github.DEV_REOPEN_INITIAL_HEAD
                return value

            with self.subTest(number=number), patch.object(self.api, "request", side_effect=change_on_reread):
                with self.assertRaisesRegex(github.GitHubError, "DEV_REOPEN_PR_CHANGED"):
                    github.reviewed_dev_repair(self.api, MERGED)
                self.assertEqual(calls, final_read)

    def test_copied_application_outside_approved_merge_is_ineligible(self):
        self.api.main = LATER
        with patch.dict(self.api.parents, {LATER: [github.DEV_REOPEN_BASE]}):
            self.assertFalse(github.reviewed_dev_repair(self.api, LATER))
            with self.assertRaisesRegex(github.GitHubError, "DEV_DRAWING_RELEASE_UNVERIFIED"):
                github._current_target(self.api, LATER)

    def test_later_unrelated_application_uses_normal_test_policy(self):
        self.api.main = LATER
        with patch.dict(self.api.tree(LATER), {"src/new-feature.ts": file(artwork.ident("separately reviewed"))}):
            self.assertEqual(github._current_target(self.api, LATER), ("test", None))
