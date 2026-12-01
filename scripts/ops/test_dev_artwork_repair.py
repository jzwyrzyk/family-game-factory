"""Only the exact artwork repair merge may extend the established DEV source and static TEST hold."""
import copy
import hashlib
import unittest
from unittest.mock import patch

from test_dev_repair_hold import RepairRepository, MERGE, REPO, file, github


def ident(name):
    return hashlib.sha1(name.encode()).hexdigest()


APP, OPERATOR, BASE, SYNC, FINAL, LATER = map(ident, ("art", "operator", "base", "sync", "final", "later"))


class ArtworkRepository(RepairRepository):
    def request(self, endpoint):
        if endpoint == f"{github.PREFIX}/pulls/{github.DEV_ARTWORK_PR}":
            return copy.deepcopy(self.art)
        if hasattr(self, "navi") and endpoint == f"{github.PREFIX}/pulls/274":
            return copy.deepcopy(self.navi)
        return super().request(endpoint)


class ArtworkRepairTests(unittest.TestCase):
    def setUp(self):
        self.api = a = ArtworkRepository()
        paths = {p:(ident("old"+p), ident("new"+p)) for p in ("tests/beta-early-browser.ts","docs/storage/ARTWORK-CONTINUITY.md")}
        self.enterContext(patch.multiple(github, DEV_ARTWORK_BASE=MERGE, DEV_ARTWORK_PR=901,
                         DEV_ARTWORK_HEAD=APP, DEV_ARTWORK_BLOBS=paths, DEV_ARTWORK_AREAS=("validation",),
                         DEV_REPAIR_REGISTRY=a.app_registry, DEV_NATIVE_REGISTRY=a.native_registry))
        old = {path:file(before) for path,(before,_) in paths.items()}
        new = {path:file(after) for path,(_,after) in paths.items()}
        for tree in a.trees.values():
            tree.update(old)
        reviewed = copy.deepcopy(a.merged_registry)
        self.review = next(row for row in reviewed["areas"] if row["id"] == "validation")
        self.review.update(sourceDigest="reviewed-art", reviewReason="artwork-navigation")
        registry = a.put_registry(reviewed)
        self.enterContext(patch.object(github, "DEV_ARTWORK_REGISTRY", registry))
        protected = copy.deepcopy(a.merged_registry)
        other = next(row for row in protected["areas"] if row["id"] == "delivery")
        other["reviewReason"] = "protected operations changes"
        resolved = copy.deepcopy(protected)
        next(row for row in resolved["areas"] if row["id"] == "validation").update(self.review)
        ops = {**a.tree(MERGE), "scripts/ops/art.py":file(ident("ops")), github.DOC_REGISTRY:file(a.put_registry(protected))}
        a.parents.update({APP:[MERGE], OPERATOR:[MERGE], BASE:[MERGE, OPERATOR], SYNC:[APP, BASE], FINAL:[BASE, SYNC], LATER:[FINAL]})
        for sha,tree in ((APP,{**a.tree(MERGE), **new, github.DOC_REGISTRY:file(registry)}),
                         (OPERATOR,ops), (BASE,dict(ops)), (FINAL,{**ops, **new, github.DOC_REGISTRY:file(a.put_registry(resolved))})):
            a.tree_ids[sha] = ident(sha)
            a.trees[a.tree_ids[sha]] = tree
        a.tree_ids[OPERATOR] = a.tree_ids[BASE]
        a.tree_ids[SYNC] = a.tree_ids[FINAL]
        a.tree_ids[LATER] = ident(LATER)
        a.trees[a.tree_ids[LATER]] = {**a.tree(FINAL), "docs/operations/evidence.md": file(ident("ops-evidence"))}
        a.art = {**copy.deepcopy(a.pr),"number":901,"merge_commit_sha":FINAL,
                 "base":{"ref":"main","sha":BASE,"repo":dict(REPO)},
                 "head":{"ref":github.DEV_ARTWORK_BRANCH,"sha":SYNC,"repo":dict(REPO)}}

    def test_exact_successor_and_its_ops_descendant_hold_before_traffic(self):
        self.assertTrue(github.reviewed_dev_repair(self.api, MERGE))
        self.assertTrue(github.reviewed_dev_repair(self.api, FINAL))
        for sha in (APP, BASE, SYNC, LATER):
            self.assertFalse(github.reviewed_dev_repair(self.api, sha))
        for sha in (BASE, FINAL, LATER):
            self.api.main = sha
            with patch.object(github,"check_source") as checks:
                self.assertEqual(github.choose_candidate(self.api,99,[]), {"eligible":False,"reason":"STATIC_TEST_HELD_FOR_DEV_ONLY_MERGE"})
                checks.assert_not_called()

    def test_app_parent_branch_repository_modes_and_every_stage_are_bound(self):
        a = self.api
        path = "tests/beta-early-browser.ts"
        for src,parents in ((APP,[BASE]),(BASE,[OPERATOR,MERGE]),(SYNC,[BASE,APP]),(FINAL,[BASE,APP])):
            with self.subTest(src=src), patch.dict(a.parents,{src:parents}), self.assertRaises(github.GitHubError):
                github.reviewed_dev_repair(a, FINAL)
        for row,field,wrong in ((a.art["head"],"ref","wrong"),(a.art["base"],"ref","other"),
                                (a.art["head"]["repo"],"id",1),(a.art,"merged",False)):
            with self.subTest(field=field), patch.dict(row,{field:wrong}), self.assertRaises(github.GitHubError):
                github.reviewed_dev_repair(a,FINAL)
        for src,change in ((APP,{"extra.txt":file(ident("extra"))}), (BASE,{"docs/evidence/README.md":file(ident("drift"))}),
                           (FINAL,{"scripts/ops/other.py":file(ident("bad"))}), (FINAL,{path:("100755","blob",a.tree(FINAL)[path][2])}),
                           (FINAL,{github.DOC_REGISTRY:a.tree(APP)[github.DOC_REGISTRY]})):
            with self.subTest(src=src,change=change), patch.dict(a.tree(src),change):
                with self.assertRaises(github.GitHubError):
                    github.reviewed_dev_repair(a,FINAL)
                a.main = FINAL
                self.assertFalse(github.current_target(a,{"sourceSha":FINAL,"environment":"test"}))

    def test_lag_and_lookalike_fail_closed_but_unrelated_product_follows_test_policy(self):
        a = self.api
        a.main = FINAL
        with patch.dict(a.art, state="open", merged=False):
            self.assertFalse(github.choose_candidate(a,99,[])["eligible"])
        a.main = LATER
        with patch.dict(a.parents,{LATER:[github.DEV_REPAIR_BASE]}):
            self.assertFalse(github.current_target(a,{"sourceSha":LATER,"environment":"test"}))
        a.tree(LATER)["src/unrelated.ts"] = file(ident("other"))
        self.assertEqual(github._current_target(a,LATER), ("test",None))

    def navi_repository(self):
        """Keep the original #271 tree and model its protected, operator-only successor."""
        from test_dev_repair_qualification import images, original_pr
        self.enterContext(patch.object(images, "github", return_value=original_pr()))
        self.enterContext(patch.object(images.protected, "current_main"))
        self.enterContext(patch.object(github, "DEV_ARTWORK_PR", 271))
        api = self.api
        candidate = "05ca43500795fb185ecda9a401574a11deb96ace"
        base = "6ea91eebba9971aef6a745dcab83e9a3e5f3da6c"
        checkpoint = "b2f3607db64f26a53a264b048aaf463909f7764f"
        path = "tests/offline-shell.cjs"
        old = "76e761e5bd24037d1a66c211a3ac88759bdf48b5"
        new = "9712ba6621b5bb32846bce608550e30aeeaf3a88"
        self.assertFalse(github._dev_only_operation_path(path))
        for tree in api.trees.values():
            tree[path] = file(old)
        api.parents[candidate] = api.parents[FINAL][:]
        api.tree_ids[candidate] = api.tree_ids[FINAL]
        api.art.update(number=271, merge_commit_sha=candidate)
        control, head, merged, later = map(ident, ("stage-control", "navi-control", "navi-merge", "navi-later"))
        api.parents.update({control:[candidate], base:[candidate, control], checkpoint:[base],
                            head:[checkpoint], merged:[base, head], later:[merged]})
        control_tree = {**api.tree(candidate), "scripts/ops/stage-recovery.py": file(ident("stage-control"))}
        checkpoint_tree = {**control_tree, path:file(new)}
        head_tree = {**checkpoint_tree, "scripts/ops/navi-control.py":file(ident("navi-control-bytes"))}
        later_tree = {**head_tree, "docs/operations/evidence.md":file(ident("later-evidence"))}
        for sha, tree in ((control, control_tree), (base, control_tree), (checkpoint, checkpoint_tree),
                          (head, head_tree), (later, later_tree)):
            api.tree_ids[sha] = ident(sha + "-tree")
            api.trees[api.tree_ids[sha]] = tree.copy()
        api.tree_ids[merged] = api.tree_ids[head]
        api.navi = {**copy.deepcopy(api.art), "number":274, "merge_commit_sha":merged,
                    "base":{"ref":"main","sha":base,"repo":dict(REPO)},
                    "head":{"ref":"ops/dev-offline-navi-qualification","sha":head,"repo":dict(REPO)}}
        return candidate, base, checkpoint, head, merged, later

    def assert_navi_held(self, source):
        self.api.main = source
        with patch.object(github, "check_source") as checks:
            self.assertEqual(github.choose_candidate(self.api, 99, []), {
                "eligible":False, "reason":"STATIC_TEST_HELD_FOR_DEV_ONLY_MERGE"})
            checks.assert_not_called()
        self.assertFalse(github.current_target(self.api, {"sourceSha":source, "environment":"test"}))

    def test_navi_operator_retains_frozen_candidate_ci_and_holds_test_before_artifacts(self):
        import dev_runtime_update as update
        candidate, _, checkpoint, head, merged, later = self.navi_repository()
        for source in (merged, later):
            with self.subTest(source=source):
                self.assert_navi_held(source)
                request = {"source":source, "candidate":candidate, "operation":"stage"}
                with patch.object(update.image_ops, "repaired_ci", return_value={"testedSha":candidate}) as proof:
                    self.assertEqual(update.qualify_source(request, self.api), {"testedSha":candidate})
                    proof.assert_called_once_with(request, self.api)
        for target in (MERGE, checkpoint, head, merged, later):
            with self.subTest(candidate=target), self.assertRaises((github.GitHubError, update.planner.DevError)):
                update.image_ops.verify_update_candidate({"source":later, "candidate":target}, self.api)
        for unmerged in (checkpoint, head):
            with self.subTest(unmerged=unmerged), self.assertRaises((github.GitHubError, update.planner.DevError)):
                update.image_ops.verify_update_candidate({"source":unmerged, "candidate":candidate}, self.api)

    def test_navi_operator_rejects_tampered_source_trees_ancestry_and_pr(self):
        import dev_runtime_update as update
        candidate, base, checkpoint, head, merged, _ = self.navi_repository()
        path = "tests/offline-shell.cjs"
        api = self.api
        reviewed = api.tree(head)[path][2]
        changes = [
            (api.tree(candidate), {path:file(ident("different original bytes"))}),
            (api.tree(checkpoint), {path:file(ident("other probe"))}),
            (api.tree(checkpoint), {"scripts/ops/extra.py":file(ident("extra checkpoint file"))}),
            (api.tree(head), {path:("100755","blob",reviewed)}),
            (api.tree(head), {path:("120000","blob",reviewed)}),
            (api.tree(head), {path:file(ident("new probe"))}),
            (api.tree(head), {"src/other.ts":file(ident("unreviewed app"))}),
            (api.tree(head), {".github/workflows/test.yml":file(ident("changed CI"))}),
            (api.parents, {checkpoint:[candidate]}),
            (api.parents, {head:[base]}),
            (api.parents, {merged:[head, base]}),
            (api.tree_ids, {merged:api.tree_ids[checkpoint]}),
            (api.navi, {"state":"open", "merged":False}),
            (api.navi, {"draft":True}),
            (api.navi["head"], {"ref":"other-operator"}),
            (api.navi["head"], {"repo":{"id":1,"full_name":"elsewhere/other"}}),
        ]
        api.main = merged
        for row, change in changes:
            with self.subTest(change=change), patch.dict(row, change):
                with self.assertRaises((github.GitHubError, update.planner.DevError)):
                    update.image_ops.verify_update_candidate({"source":merged, "candidate":candidate}, api)
                self.assertFalse(github.current_target(api, {"sourceSha":merged, "environment":"test"}))
                with patch.object(github, "check_source") as checks:
                    self.assertFalse(github.choose_candidate(api, 99, [])["eligible"])
                    checks.assert_not_called()

    def test_genuine_later_application_rejoins_test_policy_and_cannot_operate_frozen_dev(self):
        import dev_runtime_update as update
        candidate, _, _, _, _, later = self.navi_repository()
        self.api.main = later
        with patch.dict(self.api.tree(later), {"src/unrelated.ts":file(ident("new app"))}):
            self.assertEqual(github._current_target(self.api, later), ("test", None))
            with self.assertRaises((github.GitHubError, update.planner.DevError)):
                update.image_ops.verify_update_candidate({"source":later, "candidate":candidate}, self.api)

    def test_navi_operator_rereads_pr_and_current_main_before_qualification(self):
        import dev_runtime_update as update
        candidate, _, _, _, merged, _ = self.navi_repository()
        api = self.api
        api.main = merged
        original = api.request
        for changed in ("pull request", "protected main"):
            for lane in ("test", "dev"):
                pr_reads = 0

                def observe(endpoint):
                    nonlocal pr_reads
                    value = original(endpoint)
                    if endpoint == f"{github.PREFIX}/pulls/274":
                        pr_reads += 1
                        if changed == "pull request" and pr_reads == 2:
                            value["head"]["sha"] = ident("moved head")
                    if changed == "protected main" and pr_reads == 2 and endpoint.endswith("/git/ref/heads/main"):
                        value["object"]["sha"] = ident("moved main")
                    return value

                with self.subTest(changed=changed, lane=lane), patch.object(api, "request", side_effect=observe):
                    if lane == "test":
                        with patch.object(github, "check_source") as checks:
                            self.assertFalse(github.choose_candidate(api, 99, [])["eligible"])
                            checks.assert_not_called()
                    else:
                        with self.assertRaises((github.GitHubError, update.planner.DevError)):
                            update.image_ops.verify_update_candidate({"source":merged, "candidate":candidate}, api)
                    self.assertEqual(pr_reads, 2)


if __name__ == "__main__":
    unittest.main()
