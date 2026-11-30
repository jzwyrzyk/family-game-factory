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


if __name__ == "__main__":
    unittest.main()
