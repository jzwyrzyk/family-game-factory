"""Static TEST hold and immutable merged DEV repair evidence, using read-only GitHub fixtures."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "environments"))
import github


MERGE, BASE, HEAD, LATER, UNRELATED = (hex(i)[2:] * 40 for i in range(1, 6))
REPO = {"id": github.REPOSITORY_ID, "full_name": github.REPOSITORY}


def canonical(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def file(blob):
    return ("100644", "blob", blob)


class RepairRepository:
    def __init__(self):
        anchor, original, initial_main = github.DEV_ONLY_MERGED_SOURCE, github.DEV_REPAIR_ORIGINAL_HEAD, github.DEV_REPAIR_BASE
        self.pr = {"number": github.DEV_REPAIR_PR, "state": "closed", "merged": True, "draft": False,
                   "merged_at": "2026-11-30T21:00:00Z", "merge_commit_sha": MERGE,
                   "base": {"repo": dict(REPO), "ref": "main", "sha": BASE},
                   "head": {"repo": dict(REPO), "ref": github.DEV_REPAIR_BRANCH, "sha": HEAD}}
        self.ops_head = "7" * 40
        self.parents = {
            anchor: [], initial_main: [anchor], github.DEV_PREVIEW_BASE: [initial_main],
            github.DEV_PREVIEW_HEAD: [github.DEV_PREVIEW_BASE], self.ops_head: [github.DEV_PREVIEW_HEAD],
            github.DEV_NATIVE_BASE: [github.DEV_PREVIEW_BASE, self.ops_head],
            github.DEV_SCENE_SYNC: [original, github.DEV_NATIVE_BASE],
            github.DEV_NATIVE_HEAD: [github.DEV_SCENE_SYNC], BASE: [github.DEV_NATIVE_BASE],
            HEAD: [github.DEV_NATIVE_HEAD, BASE], MERGE: [BASE, HEAD], LATER: [MERGE], UNRELATED: [initial_main],
        }
        parent = initial_main
        for checkpoint in github.DEV_REPAIR_CHECKPOINTS:
            self.parents[checkpoint] = [parent]
            parent = checkpoint
        self.tree_ids = {key: hashlib.sha1(key.encode()).hexdigest() for key in self.parents}
        self.tree_ids[HEAD] = self.tree_ids[MERGE]
        self.blobs = {}
        self.pr_reads = 0
        self.on_reread = None
        self.main = MERGE
        self.truncated = set()

        area_ids = list(dict.fromkeys(["creation", "validation", "delivery", *github.DEV_NATIVE_AREAS, "unrelated"]))
        records = [{"id": area, "sources": ["src/**"], "sourceDigest": "before", "reviewedAt": "before",
                    "reviewOutcome": "updated", "reviewReason": "reason", "reviewHistory": ["old"]}
                   for area in area_ids]
        original_registry = {"version": 1, "areas": records}
        self.anchor_registry = self.put_registry(original_registry)
        app_registry = copy.deepcopy(original_registry)
        for area in app_registry["areas"][:2]:
            area.update(sourceDigest="H3", reviewedAt="H3 date", reviewReason="reviewed H3 bytes")
        self.app_registry = self.put_registry(app_registry)

        preview_registry = copy.deepcopy(original_registry)
        preview_registry["areas"][1].update(github.DEV_PREVIEW_VALIDATION)
        preview_registry["areas"][2]["reviewReason"] = "protected operations review"
        scene_registry = copy.deepcopy(preview_registry)
        scene_registry["areas"][0] = copy.deepcopy(app_registry["areas"][0])
        scene_registry["areas"][1].update(github.DEV_INTEGRATED_VALIDATION)
        self.scene_registry = scene_registry
        native_registry = copy.deepcopy(scene_registry)
        for area in native_registry["areas"]:
            if area["id"] in github.DEV_NATIVE_AREAS:
                area.update(sourceDigest="H4 " + area["id"], reviewedAt="H4 date", reviewReason="reviewed H4 source")
        self.native_registry = self.put_registry(native_registry)
        self.protected_registry = copy.deepcopy(preview_registry)
        self.protected_registry["areas"][-1]["reviewReason"] = "new protected base review"
        self.merged_registry = copy.deepcopy(native_registry)
        self.merged_registry["areas"][-1] = copy.deepcopy(self.protected_registry["areas"][-1])

        # Files touched both before and after the integration sync start with the
        # original pre-H3 bytes. A native-only path already exists at its old blob.
        before = {path: file(blob) for path, blob in github.DEV_NATIVE_WEBKIT.items()}
        before.update({path: file(pair[0]) for path, pair in github.DEV_NATIVE_BLOBS.items()})
        before.update({path: file(pair[0]) for path, pair in github.DEV_REPAIR_BLOBS.items()})
        self.before_preview = {path: file(pair[0]) for path, pair in github.DEV_PREVIEW_BLOBS.items()}
        self.after_preview = {path: file(pair[1]) for path, pair in github.DEV_PREVIEW_BLOBS.items()}
        before.update(self.before_preview)
        before[github.DOC_REGISTRY] = file(self.anchor_registry)
        h3 = {path: file(pair[1]) for path, pair in github.DEV_REPAIR_BLOBS.items()}
        h4 = {path: file(pair[1]) for path, pair in github.DEV_NATIVE_BLOBS.items()}
        preview = {**before, **self.after_preview, "scripts/ops/installed.py": file("c" * 40),
                   github.DOC_REGISTRY: file(self.put_registry(preview_registry))}
        scene = {**preview, **h3, github.DOC_REGISTRY: file(self.put_registry(scene_registry))}
        native = {**scene, **h4, github.DOC_REGISTRY: file(self.native_registry)}
        protected = {**preview, "scripts/ops/next.py": file("d" * 40),
                     github.DOC_REGISTRY: file(self.put_registry(self.protected_registry))}
        merged = {**protected, **h3, **h4, github.DOC_REGISTRY: file(self.put_registry(self.merged_registry))}
        self.trees = {self.tree_ids[anchor]: dict(before), self.tree_ids[initial_main]: dict(before),
                      self.tree_ids[original]: {**before, **h3, github.DOC_REGISTRY: file(self.app_registry)},
                      self.tree_ids[github.DEV_NATIVE_BASE]: preview, self.tree_ids[github.DEV_SCENE_SYNC]: scene,
                      self.tree_ids[github.DEV_NATIVE_HEAD]: native, self.tree_ids[BASE]: protected,
                      self.tree_ids[MERGE]: merged, self.tree_ids[LATER]: {**merged, "docs/operations/evidence.md": file("a" * 40)},
                      self.tree_ids[UNRELATED]: dict(merged)}

        historical_blobs = {
            "24cc6e1d9fb6ca5a1d8d74ddf9221ce96e1f12d2": {
                "src/creation/ui.ts": "bb57638ac34ead252921824faee638cd2274cec7",
                "tests/storage-creation-ui.cjs": "e6a5f65e42816face6160ae5f499156d1b5046d9",
                "docs/creation-studio/README.md": "0d30722d8780bb16c070c1fe7aa2f39d9f709e6a",
                github.DOC_REGISTRY: "da737c85f49986ca85225953a50efe9918991a88",
            },
            "2e997fab9a5af779356cacb8f9db423f66daee1c": {
                "src/creation/ui.ts": "8bc48509f5e5ab98ade389838b4261402b70a20a",
                "tests/storage-creation-ui.cjs": "37386c2b78ac6825426cbe8f2a90b87e1e87cf61",
                "docs/creation-studio/README.md": "9a8a40819593acb4a0489ea825bca649d83fe6a6",
                github.DOC_REGISTRY: "d770b7f8b6971e0cd8445f005b9e311d21a04f16",
            },
        }
        for checkpoint, historical in historical_blobs.items():
            self.trees[self.tree_ids[checkpoint]] = {**before, **{name: file(sha) for name, sha in historical.items()}}

    def put_registry(self, data):
        raw = canonical(data)
        pointer = git_blob(raw)
        self.blobs[pointer] = {"sha": pointer, "encoding": "base64", "content": base64.b64encode(raw).decode()}
        return pointer

    def tree(self, commit):
        return self.trees[self.tree_ids[commit]]

    def request(self, endpoint):
        github.GitHub._endpoint(endpoint)
        route = endpoint.removeprefix(github.PREFIX + "/")
        if route == "actions/runs/99":
            return {"id": 99, "status": "completed", "conclusion": "success", "head_sha": self.main,
                    "path": github.BUNDLE_WORKFLOW, "repository": dict(REPO), "head_repository": dict(REPO)}
        if route == "git/ref/heads/main":
            return {"object": {"sha": self.main}}
        if route == f"pulls/{github.DEV_REPAIR_PR}":
            self.pr_reads += 1
            if self.pr_reads == 2 and self.on_reread:
                self.on_reread(self.pr)
            return copy.deepcopy(self.pr)
        if route.startswith("git/commits/"):
            key = route.rsplit("/", 1)[1]
            return {"sha": key, "parents": [{"sha": sha} for sha in self.parents[key]], "tree": {"sha": self.tree_ids[key]}}
        if route.startswith("git/trees/"):
            key = route.rsplit("/", 1)[1].removesuffix("?recursive=1")
            return {"truncated": key in self.truncated, "tree": [{"path": path, "mode": row[0], "type": row[1], "sha": row[2]}
                    for path, row in self.trees[key].items()]}
        if route.startswith("git/blobs/"):
            return self.blobs[route.rsplit("/", 1)[1]]
        if route.startswith("compare/"):
            ancestor, source = route.rsplit("/", 1)[1].split("...")
            visit, seen = [source], set()
            while visit:
                current = visit.pop()
                if current == ancestor:
                    return {"status": "ahead", "merge_base_commit": {"sha": ancestor}}
                if current not in seen:
                    seen.add(current)
                    visit.extend(self.parents[current])
            return {"status": "diverged", "merge_base_commit": {"sha": github.DEV_ONLY_MERGED_SOURCE}}
        raise AssertionError(endpoint)


class ReviewedRepairTests(unittest.TestCase):
    def setUp(self):
        self.api = RepairRepository()
        self.enterContext(patch.object(github, "DEV_REPAIR_REGISTRY", self.api.app_registry))
        self.enterContext(patch.object(github, "DEV_NATIVE_REGISTRY", self.api.native_registry))

    def test_exact_merge_and_operations_descendant_hold_before_traffic(self):
        self.assertTrue(github.reviewed_dev_repair(self.api, MERGE))
        for source in (MERGE, LATER):
            self.api.main = source
            with patch.object(github, "check_source") as checks:
                self.assertEqual(github.choose_candidate(self.api, 99, []),
                                 {"eligible": False, "reason": "STATIC_TEST_HELD_FOR_DEV_ONLY_MERGE"})
                checks.assert_not_called()
            self.assertFalse(github.current_target(self.api, {"environment": "test", "sourceSha": source}))
        for source in (BASE, LATER, HEAD, *github.DEV_REPAIR_CHECKPOINTS, github.DEV_SCENE_SYNC, github.DEV_NATIVE_HEAD):
            self.assertFalse(github.reviewed_dev_repair(self.api, source))
        self.assertGreaterEqual(self.api.pr_reads, 2)

    def test_mismatched_pr_state_identity_parents_or_tree_never_qualifies(self):
        def split_tree(api):
            api.tree_ids[HEAD] = api.tree_ids[BASE]

        def corrupt_registry(api):
            api.blobs[api.anchor_registry]["content"] = "e30="

        changes = [
            lambda a: a.pr.update(state="open", merged=False), lambda a: a.pr.update(draft=True),
            lambda a: a.pr.update(number=226), lambda a: a.pr["base"]["repo"].update(id=1),
            lambda a: a.pr["head"]["repo"].update(full_name="foreign/repo"),
            lambda a: a.pr["base"].update(ref="release"), lambda a: a.pr["head"].update(ref="other"),
            lambda a: a.pr.update(merged_at=None), lambda a: a.parents[MERGE].reverse(),
            lambda a: a.parents[HEAD].reverse(),
            lambda a: a.parents[BASE].clear(), lambda a: a.truncated.add(a.tree_ids[MERGE]),
            lambda a: a.tree(BASE).update({"package.json": file("a" * 40)}),
            lambda a: a.tree(github.DEV_REPAIR_ORIGINAL_HEAD).update({"scripts/ops/unrelated.py": file("b" * 40)}),
            lambda a: a.tree(MERGE).update({"scripts/ops/unreviewed.py": file("b" * 40)}),
            lambda a: a.tree(MERGE).update({"package.json": file("b" * 40)}),
            lambda a: a.tree(MERGE).pop("docs/creation-studio/README.md"),
            lambda a: a.tree(MERGE).update({"src/creation/ui.ts": ("100755", "blob", github.DEV_REPAIR_BLOBS["src/creation/ui.ts"][1])}),
            split_tree, corrupt_registry]
        for index, change in enumerate(changes):
            with self.subTest(index=index):
                api = RepairRepository()
                change(api)
                with self.assertRaises(github.GitHubError):
                    github.reviewed_dev_repair(api, MERGE)
                self.assertFalse(github.current_target(api, {"environment": "test", "sourceSha": MERGE}))

    def test_each_reviewed_checkpoint_has_exactly_its_reviewed_single_parent(self):
        for checkpoint in github.DEV_REPAIR_CHECKPOINTS:
            for parents in ([], [UNRELATED], [github.DEV_REPAIR_BASE, UNRELATED]):
                with self.subTest(checkpoint=checkpoint, parents=parents):
                    api = RepairRepository()
                    api.parents[checkpoint] = parents
                    with self.assertRaisesRegex(github.GitHubError, "DEV_REPAIR_PARENTS_UNVERIFIED"):
                        github.reviewed_dev_repair(api, MERGE)
                    self.assertFalse(github.current_target(api, {"environment": "test", "sourceSha": MERGE}))

    def test_native_checkpoint_and_both_protected_syncs_have_exact_parent_order(self):
        for source, bad_parents in (
            (github.DEV_SCENE_SYNC, [github.DEV_NATIVE_BASE, github.DEV_REPAIR_ORIGINAL_HEAD]),
            (github.DEV_SCENE_SYNC, [github.DEV_REPAIR_ORIGINAL_HEAD, github.DEV_REPAIR_BASE]),
            (github.DEV_SCENE_SYNC, [github.DEV_REPAIR_ORIGINAL_HEAD, github.DEV_NATIVE_BASE, UNRELATED]),
            (github.DEV_NATIVE_HEAD, [github.DEV_REPAIR_ORIGINAL_HEAD]),
            (github.DEV_NATIVE_HEAD, [github.DEV_SCENE_SYNC, UNRELATED]),
            (BASE, [github.DEV_PREVIEW_BASE]),
            (HEAD, [github.DEV_NATIVE_HEAD, github.DEV_NATIVE_BASE]),
            (HEAD, [BASE, github.DEV_NATIVE_HEAD]),
            (HEAD, [github.DEV_NATIVE_HEAD, BASE, UNRELATED]),
        ):
            with self.subTest(source=source, parents=bad_parents):
                api = RepairRepository()
                api.parents[source] = bad_parents
                with self.assertRaises(github.GitHubError):
                    github.reviewed_dev_repair(api, MERGE)
                self.assertFalse(github.current_target(api, {"environment": "test", "sourceSha": MERGE}))

    def test_changed_scene_sync_checkpoint_or_native_delta_never_qualifies(self):
        stages = ((github.DEV_SCENE_SYNC, github.DEV_REPAIR_BLOBS),
                  (github.DEV_NATIVE_HEAD, github.DEV_NATIVE_BLOBS),
                  (MERGE, github.DEV_NATIVE_BLOBS))
        for source, transitions in stages:
            for path, (_, blob) in transitions.items():
                for bad in (file("e" * 40), ("100755", "blob", blob), ("120000", "blob", blob)):
                    with (self.subTest(source=source, path=path, mode=bad[0]),
                          patch.dict(self.api.tree(source), {path: bad}), self.assertRaises(github.GitHubError)):
                        github.reviewed_dev_repair(self.api, MERGE)
            with (self.subTest(source=source), patch.dict(self.api.tree(source), {"scripts/ops/extra.py": file("e" * 40)}),
                  self.assertRaises(github.GitHubError)):
                github.reviewed_dev_repair(self.api, MERGE)
        for source in (github.DEV_SCENE_SYNC, github.DEV_NATIVE_HEAD):
            with (self.subTest(source=source), patch.dict(self.api.tree(source), {github.DOC_REGISTRY: file(self.api.app_registry)}),
                  self.assertRaises(github.GitHubError)):
                github.reviewed_dev_repair(self.api, MERGE)

    def test_webkit_sources_are_independently_pinned_even_if_the_same_change_is_inherited(self):
        from contextlib import ExitStack
        # A fabricated equal change in every tree must not disappear as an empty file delta.
        path = ".github/workflows/trusted-device-security.yml"
        blob = github.DEV_NATIVE_WEBKIT[path]
        self.assertEqual(blob, "c3b9013378b25864bcc7af0930f8f06337b150cd")
        for bad in (file("e" * 40), ("100755", "blob", blob)):
            with self.subTest(mode=bad[0]), ExitStack() as stack:
                for tree in self.api.trees.values():
                    stack.enter_context(patch.dict(tree, {path: bad}))
                with self.assertRaises(github.GitHubError):
                    github.reviewed_dev_repair(self.api, MERGE)

    def test_superseded_direct_or_synced_checkpoints_stop_before_checks_and_artifacts(self):
        for checkpoint in (*github.DEV_REPAIR_CHECKPOINTS, github.DEV_SCENE_SYNC, github.DEV_NATIVE_HEAD):
            variants = (False,) if checkpoint == github.DEV_NATIVE_HEAD else (False, True)
            for synced in variants:
                with self.subTest(checkpoint=checkpoint, synced=synced):
                    api = RepairRepository()
                    api.pr.update(state="open", merged=False, merge_commit_sha=None)
                    if synced:
                        api.parents[HEAD] = [checkpoint, BASE]
                    else:
                        api.parents[MERGE] = [BASE, checkpoint]
                    api.tree(MERGE)["src/creation/ui.ts"] = file("e" * 40)
                    with patch.object(github, "check_source") as checks:
                        self.assertFalse(github.choose_candidate(api, 99, [])["eligible"])
                        checks.assert_not_called()
                    self.assertFalse(github.current_target(api, {"environment": "test", "sourceSha": MERGE}))
                    with self.assertRaises(github.GitHubError):
                        github.reviewed_dev_repair(api, MERGE)
                    api.pr.update(state="closed", merged=True, merge_commit_sha=MERGE)
                    if not synced:
                        api.pr["head"]["sha"] = checkpoint
                    with self.assertRaisesRegex(github.GitHubError, "DEV_REPAIR_PARENTS_UNVERIFIED"):
                        github.reviewed_dev_repair(api, MERGE)

    def test_stale_pr_or_lookalike_does_not_send_test_traffic(self):
        for field, value in (("state", "open"), ("merge_commit_sha", None), ("merge_commit_sha", UNRELATED)):
            api = RepairRepository()
            api.pr[field] = value
            with patch.object(github, "check_source") as checks:
                self.assertFalse(github.choose_candidate(api, 99, [])["eligible"])
                checks.assert_not_called()
            self.assertFalse(github.current_target(api, {"environment": "test", "sourceSha": MERGE}))
        self.api.main = UNRELATED
        self.assertFalse(github.current_target(self.api, {"environment": "test", "sourceSha": UNRELATED}))
        self.api.on_reread = lambda pr: pr["head"].update(sha=UNRELATED)
        self.api.pr_reads = 0
        with self.assertRaisesRegex(github.GitHubError, "DEV_REPAIR_PR_CHANGED"):
            github.reviewed_dev_repair(self.api, MERGE)

    def test_modified_registry_policy_review_history_or_protected_data_is_rejected(self):
        for mutation in (lambda x: x.update(version=2),
                         lambda x: x["areas"][0]["reviewHistory"].append("new"),
                         lambda x: x["areas"][1].update(sources=["**"]),
                         lambda x: x["areas"][2].update(reviewReason="overwritten")):
            candidate = copy.deepcopy(self.api.merged_registry)
            mutation(candidate)
            self.api.tree(MERGE)[github.DOC_REGISTRY] = file(self.api.put_registry(candidate))
            with self.assertRaises(github.GitHubError):
                github.reviewed_dev_repair(self.api, MERGE)
        self.api.tree(MERGE)[github.DOC_REGISTRY] = file(self.api.put_registry(self.api.merged_registry))
        self.api.protected_registry["areas"][1]["reviewedAt"] = "overlapping review"
        self.api.tree(BASE)[github.DOC_REGISTRY] = file(self.api.put_registry(self.api.protected_registry))
        with self.assertRaisesRegex(github.GitHubError, "DEV_REPAIR_REGISTRY_UNVERIFIED"):
            github.reviewed_dev_repair(self.api, MERGE)

    def test_protected_base_preserves_each_native_registry_area_from_preview_merge(self):
        for area_id in github.DEV_NATIVE_AREAS:
            registry = copy.deepcopy(self.api.protected_registry)
            area = next(row for row in registry["areas"] if row["id"] == area_id)
            area["reviewReason"] = "unrelated intervening review of affected area"
            with (self.subTest(area=area_id), patch.dict(self.api.tree(BASE),
                  {github.DOC_REGISTRY: file(self.api.put_registry(registry))}),
                  self.assertRaisesRegex(github.GitHubError, "DEV_REPAIR_REGISTRY_UNVERIFIED")):
                github.reviewed_dev_repair(self.api, MERGE)

    def test_superseded_app_bytes_stay_held_across_later_operations_commits(self):
        self.api.main = LATER
        for checkpoint in github.DEV_REPAIR_CHECKPOINTS[:-1]:
            superseded = dict(self.api.tree(BASE))
            for path in github.DEV_REPAIR_BLOBS:
                superseded[path] = self.api.tree(checkpoint)[path]
            superseded["docs/operations/later.md"] = file("d" * 40)
            with (self.subTest(checkpoint=checkpoint), patch.dict(self.api.tree(LATER),superseded,clear=True),
                  patch.object(github,"check_source") as checks):
                self.assertEqual(github.choose_candidate(self.api,99,[]),
                                 {"eligible":False,"reason":"STATIC_TEST_HELD_FOR_DEV_ONLY_MERGE"})
                checks.assert_not_called()
                self.assertFalse(github.current_target(self.api,{"environment":"test","sourceSha":LATER}))
                self.assertFalse(github.reviewed_dev_repair(self.api,LATER))
                self.api.tree(LATER)["src/creation/ui.ts"] = file("f" * 40)
                self.assertEqual(github._current_target(self.api,LATER),("test",None))

    def test_unrelated_subsequent_product_change_retains_standard_test_policy(self):
        self.api.main = LATER
        for path in ("src/creation/ui.ts", "package.json", "tests/other.cjs"):
            old = dict(self.api.tree(LATER))
            self.api.tree(LATER)[path] = file("b" * 40)
            with self.subTest(path=path):
                self.assertEqual(github._current_target(self.api, LATER), ("test", None))
            self.api.trees[self.api.tree_ids[LATER]] = old


class PreviewHarnessHoldTests(unittest.TestCase):
    def setUp(self):
        self.api = RepairRepository()
        self.enterContext(patch.object(github, "DEV_REPAIR_REGISTRY", self.api.app_registry))
        self.enterContext(patch.object(github, "DEV_NATIVE_REGISTRY", self.api.native_registry))
        self.ops_head = self.api.ops_head
        self.before = self.api.before_preview
        self.after = self.api.after_preview

    def test_reviewed_harness_only_and_final_native_merge_with_inherited_harness_are_held(self):
        for source in (BASE, MERGE, LATER):
            self.api.main = source
            self.assertEqual(github.choose_candidate(self.api, 99, []),
                             {"eligible": False, "reason": "STATIC_TEST_HELD_FOR_DEV_ONLY_MERGE"})
        self.assertTrue(github.reviewed_dev_repair(self.api, MERGE))
        for source in (BASE, LATER, github.DEV_REPAIR_ORIGINAL_HEAD):
            self.assertFalse(github.reviewed_dev_repair(self.api, source))
        for path in self.after:
            self.assertFalse(github._dev_only_operation_path(path))

    def test_extra_partial_reverted_or_executable_harness_never_qualifies(self):
        path = next(iter(self.after))
        changes = [
            {path: self.before[path]}, {path: file("f" * 40)},
            {path: ("100755", "blob", self.after[path][2])},
            {path: ("120000", "blob", self.after[path][2])},
            {"src/unreviewed.ts": file("a" * 40)},
        ]
        for change in changes:
            with self.subTest(change=change), patch.dict(self.api.tree(github.DEV_NATIVE_BASE), change):
                self.api.main = github.DEV_NATIVE_BASE
                self.assertFalse(github.choose_candidate(self.api, 99, [])["eligible"])
                with self.assertRaisesRegex(github.GitHubError, "DEV_REPAIR_MERGE_BASE_UNVERIFIED"):
                    github.reviewed_dev_repair(self.api, MERGE)
        with patch.dict(self.api.tree(github.DEV_NATIVE_BASE), self.before):
            with self.assertRaisesRegex(github.GitHubError, "DEV_REPAIR_MERGE_BASE_UNVERIFIED"):
                github.reviewed_dev_repair(self.api, MERGE)
        with patch.dict(self.api.tree(MERGE), {path: self.before[path]}):
            with self.assertRaisesRegex(github.GitHubError, "DEV_REPAIR_MERGE_TREE_UNVERIFIED"):
                github.reviewed_dev_repair(self.api, MERGE)

    def test_lookalike_pair_has_no_harness_exemption_and_other_changes_use_normal_test_policy(self):
        self.api.parents[self.ops_head] = [github.DEV_PREVIEW_BASE]
        self.api.main = BASE
        self.assertFalse(github.choose_candidate(self.api, 99, [])["eligible"])
        with self.assertRaisesRegex(github.GitHubError, "DEV_REPAIR_MERGE_BASE_UNVERIFIED"):
            github.reviewed_dev_repair(self.api, MERGE)
        self.api.parents[self.ops_head] = [github.DEV_PREVIEW_HEAD]
        self.api.parents[github.DEV_PREVIEW_HEAD] = [github.DEV_REPAIR_BASE]
        with self.assertRaisesRegex(github.GitHubError, "DEV_PREVIEW_HARNESS_ANCESTRY_UNVERIFIED"):
            github.reviewed_dev_repair(self.api, MERGE)
        self.api.parents[github.DEV_PREVIEW_HEAD] = [github.DEV_PREVIEW_BASE]
        self.api.main = LATER
        self.api.tree(LATER)["src/unrelated.ts"] = file("8" * 40)
        self.assertEqual(github._current_target(self.api, LATER), ("test", None))

    def test_release_operator_cannot_replace_the_qualified_preview_harness(self):
        from test_dev_repair_qualification import images, original_pr
        request = {"candidate": MERGE, "source": LATER}
        with (patch.object(images, "github", return_value=original_pr()),
              patch.object(images.protected, "current_main")):
            self.assertEqual(images.verify_update_candidate(request, self.api), "release")
            path = next(iter(self.after))
            for change in ({path: self.before[path]}, self.before,
                           {path: ("100755", "blob", self.after[path][2])}):
                with (self.subTest(change=change), patch.dict(self.api.tree(LATER), change),
                      self.assertRaisesRegex(images.planner.DevError, "OPERATOR_CHANGED_APPLICATION")):
                    images.verify_update_candidate(request, self.api)

    def test_ordinary_operations_document_reviewed_in_native_app_stays_exact_at_operator(self):
        from test_dev_repair_qualification import images, original_pr
        path = "docs/evidence/README.md"
        self.assertIn(path, github.DEV_NATIVE_BLOBS)
        self.assertTrue(github._dev_only_operation_path(path))
        request = {"candidate": MERGE, "source": LATER}
        with (patch.object(images, "github", return_value=original_pr()),
              patch.object(images.protected, "current_main"),
              patch.dict(self.api.tree(LATER), {path: self.api.tree(BASE)[path]}),
              self.assertRaisesRegex(images.planner.DevError, "OPERATOR_CHANGED_APPLICATION")):
            images.verify_update_candidate(request, self.api)

    def test_harness_and_integrated_validation_evidence_cannot_replace_other_registry_fields(self):
        for key, wrong in (("sourceDigest", "wrong"), ("reviewedAt", "yesterday"), ("sources", ["**"]),
                           ("reviewHistory", ["changed"]), ("reviewOutcome", "wrong"), ("reviewReason", "wrong")):
            for source, original in ((github.DEV_SCENE_SYNC, self.api.scene_registry),
                                     (BASE, self.api.protected_registry), (MERGE, self.api.merged_registry)):
                registry = copy.deepcopy(original)
                registry["areas"][1][key] = wrong
                with (self.subTest(source=source, field=key),
                      patch.dict(self.api.tree(source), {github.DOC_REGISTRY: file(self.api.put_registry(registry))}),
                      self.assertRaises(github.GitHubError)):
                    github.reviewed_dev_repair(self.api, MERGE)


if __name__ == "__main__":
    unittest.main()
