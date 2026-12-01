"""Only the exact artwork repair merge may extend the established DEV source and static TEST hold."""
import copy
import hashlib
import unittest
from unittest.mock import patch

from test_dev_repair_hold import RepairRepository, MERGE, REPO, file, github


def ident(name):
    return hashlib.sha1(name.encode()).hexdigest()


APP, OPERATOR, BASE, SYNC, FINAL, LATER = map(ident, ("art", "operator", "base", "sync", "final", "later"))


DRAWING_CHECKPOINT, DRAWING_CONTROLS, INSTALLED_CONTROLS, DRAWING_SYNC, DRAWING_MERGE, DRAWING_LATER = (
    ident("drawing-" + stage) for stage in ("checkpoint", "controls", "installed", "sync", "merge", "docs"))
DRAWING_INITIAL = ident("first drawing application head")
DRAWING_RECHECK = ident("second drawing fixture checkpoint")
PAINT = "src/drawing/paint.ts"
PROFILE_TEST = "tests/adult-profile-browser.cjs"
PARENT_TEST = "tests/parent-center-browser.ts"
DRAWING_TEST = "tests/sketch-draft-recovery.cjs"


class ArtworkRepository(RepairRepository):
    def pages(self, endpoint, key=None):
        if endpoint == f"{github.PREFIX}/commits/{INSTALLED_CONTROLS}/pulls" and key is None:
            return copy.deepcopy(self.control_links)
        raise AssertionError(endpoint)

    def request(self, endpoint):
        if endpoint == f"{github.PREFIX}/pulls/{github.DEV_ARTWORK_PR}":
            return copy.deepcopy(self.art)
        if hasattr(self, "navi") and endpoint == f"{github.PREFIX}/pulls/274":
            return copy.deepcopy(self.navi)
        if hasattr(self, "drawing") and endpoint == f"{github.PREFIX}/pulls/{github.DEV_DRAWING_PR}":
            return copy.deepcopy(self.drawing)
        if hasattr(self, "drawing_control") and endpoint == f"{github.PREFIX}/pulls/904":
            return copy.deepcopy(self.drawing_control)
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

    def assert_static_test_held(self, source):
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
                self.assert_static_test_held(source)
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

    def drawing_repository(self):
        """Model the three application checkpoints and the independent protected control merge."""
        api = self.api
        _, _, _, _, previous_control, _ = self.navi_repository()
        navi = "423f0d47da36113f2e17cc4deb3bd350e4b70794"
        api.parents[navi] = list(api.parents[previous_control])
        api.tree_ids[navi] = api.tree_ids[previous_control]
        api.navi["merge_commit_sha"] = navi

        base = github.DEV_DRAWING_BASE
        baseline_head = "48b81b46c4f0fdfa8b58395e631d5f600f9c1db1"
        api.parents.update({baseline_head:[navi], base:[navi,baseline_head], DRAWING_INITIAL:[base],
                            DRAWING_RECHECK:[DRAWING_INITIAL], DRAWING_CHECKPOINT:[DRAWING_RECHECK],
                            DRAWING_CONTROLS:[base], INSTALLED_CONTROLS:[base,DRAWING_CONTROLS],
                            DRAWING_SYNC:[DRAWING_CHECKPOINT,INSTALLED_CONTROLS],
                            DRAWING_MERGE:[INSTALLED_CONTROLS,DRAWING_SYNC], DRAWING_LATER:[DRAWING_MERGE]})
        changes = {path:(ident("old-" + path), ident("new-" + path)) for path in (
            PAINT, DRAWING_TEST, PARENT_TEST, PROFILE_TEST, "DELIVERY-STATE.md")}
        for tree in api.trees.values():
            tree.update({path:file(old) for path,(old,_) in changes.items()})
        inherited = {**api.tree(navi), "docs/operations/DEV-RUNTIME-UPDATES.md":file(ident("promoted"))}
        policy = "scripts/environments/github.py"
        image_policy = "scripts/ops/dev_runtime_images.py"
        for tree in api.trees.values():
            tree[policy] = file(ident("previous controls"))
            tree[image_policy] = file(ident("previous image gate"))
        inherited.update({policy:api.tree(navi)[policy], image_policy:api.tree(navi)[image_policy]})

        areas, _ = github.ci_evidence.policy_json(api, inherited, github.DOC_REGISTRY)
        original_review = copy.deepcopy(areas)
        protected_review = copy.deepcopy(areas)
        reviewed = next(row for row in original_review["areas"] if row["id"] == "validation")
        reviewed.update(sourceDigest="drawing", reviewReason="drawing-save fixture")
        next(row for row in original_review["areas"] if row["id"] == "delivery").update(
            sourceDigest="drawing-ledger", reviewReason="app-only delivery notes")
        next(row for row in protected_review["areas"] if row["id"] == "delivery").update(
            sourceDigest="drawing-controls", reviewReason="protected drawing qualification")
        resolved_review = copy.deepcopy(protected_review)
        next(row for row in resolved_review["areas"] if row["id"] == "validation").update(reviewed)
        app_registry = api.put_registry(original_review)
        first_review = copy.deepcopy(original_review)
        next(row for row in first_review["areas"] if row["id"] == "validation")["sourceDigest"] = "first fixtures"
        first_fields = {github.DOC_REGISTRY: api.put_registry(first_review),
                        PROFILE_TEST: changes[PROFILE_TEST][0], PARENT_TEST: ident("first parent fixture")}
        recheck_review = copy.deepcopy(original_review)
        next(row for row in recheck_review["areas"] if row["id"] == "validation")["sourceDigest"] = "second fixtures"
        recheck_fields = {github.DOC_REGISTRY: api.put_registry(recheck_review), PARENT_TEST: ident("second parent fixture")}
        self.enterContext(patch.multiple(github, DEV_DRAWING_HEAD=DRAWING_CHECKPOINT, DEV_DRAWING_PR=903,
                                        DEV_DRAWING_RECHECK_HEAD=DRAWING_RECHECK, DEV_DRAWING_RECHECK_FIELDS=recheck_fields,
                                        DEV_DRAWING_INITIAL_HEAD=DRAWING_INITIAL, DEV_DRAWING_INITIAL_FIELDS=first_fields,
                                        DEV_DRAWING_BLOBS=changes, DEV_DRAWING_REGISTRY=app_registry,
                                        DEV_DRAWING_AREAS=("validation",),
                                        DEV_DRAWING_CONTROL_PATHS=frozenset((
                                            policy, image_policy, "DELIVERY-STATE.md", github.DOC_REGISTRY))))
        app_edits = {path:file(after) for path,(_,after) in changes.items()}
        app = {**inherited, **app_edits, github.DOC_REGISTRY:file(app_registry)}
        first_app = {**app, **{path:file(blob) for path,blob in first_fields.items()}}
        rechecked = {**app, **{path:file(blob) for path,blob in recheck_fields.items()}}
        controls = {**inherited, policy:file(ident("installed controls")), image_policy:file(ident("new image gate")),
                    "DELIVERY-STATE.md":app["DELIVERY-STATE.md"],
                    github.DOC_REGISTRY:file(api.put_registry(protected_review))}
        merged = {**controls, **app_edits, github.DOC_REGISTRY:file(api.put_registry(resolved_review))}
        baseline_tree = "9be3ca9cc3e4983bc477d3a7e0d2217b7d63eba8"
        for sha, tree_id, tree in (
            (base, baseline_tree, inherited), (baseline_head, baseline_tree, inherited),
            (DRAWING_INITIAL, ident("first app tree"), first_app), (DRAWING_RECHECK, ident("recheck tree"), rechecked),
            (DRAWING_CHECKPOINT, ident("app tree"), app),
            (DRAWING_CONTROLS, ident("control tree"), controls),
            (INSTALLED_CONTROLS, ident("control tree"), controls),
            (DRAWING_SYNC, ident("merged tree"), merged), (DRAWING_MERGE, ident("merged tree"), merged),
            (DRAWING_LATER, ident("later tree"), {**merged, "DELIVERY-STATE.md":file(ident("new rollout evidence")),
                                                "docs/operations/next.md":file(ident("next"))}),
        ):
            api.tree_ids[sha] = tree_id
            api.trees[tree_id] = tree
        api.drawing = {**copy.deepcopy(api.art), "number":903, "merge_commit_sha":DRAWING_MERGE,
                       "base":{"repo":dict(REPO), "ref":"main", "sha":INSTALLED_CONTROLS},
                       "head":{"repo":dict(REPO), "ref":github.DEV_DRAWING_BRANCH, "sha":DRAWING_SYNC}}
        api.drawing_control = {**copy.deepcopy(api.drawing), "number":904, "merge_commit_sha":INSTALLED_CONTROLS,
                               "base":{"repo":dict(REPO), "ref":"main", "sha":base},
                               "head":{"repo":dict(REPO), "ref":"ops/dev-drawing-save-qualification", "sha":DRAWING_CONTROLS}}
        api.control_links = [copy.deepcopy(api.drawing_control)]

    def test_drawing_candidate_needs_the_actual_protected_merge_and_preserves_test_hold(self):
        import dev_runtime_update as update
        self.drawing_repository()
        api = self.api
        for source in (DRAWING_MERGE, DRAWING_LATER):
            with self.subTest(source=source):
                self.assert_static_test_held(source)
                request = {"source":source, "candidate":DRAWING_MERGE, "operation":"prepare"}
                self.assertEqual(update.image_ops.verify_update_candidate(request, api), "release")
                with patch.object(update.image_ops, "repaired_ci", return_value={"testedSha":DRAWING_MERGE}) as proof:
                    self.assertEqual(update.qualify_source(request, api), {"testedSha":DRAWING_MERGE})
                    proof.assert_called_once_with(request, api)
                for candidate in (DRAWING_INITIAL, DRAWING_RECHECK, DRAWING_CHECKPOINT, INSTALLED_CONTROLS, DRAWING_SYNC, DRAWING_LATER,
                                  github.DEV_OFFLINE_CANDIDATE):
                    with self.subTest(candidate=candidate), self.assertRaises((github.GitHubError, update.planner.DevError)):
                        update.image_ops.verify_update_candidate({"source":source, "candidate":candidate}, api)

    def test_installed_drawing_controls_hold_the_previous_application_during_open_review(self):
        import dev_runtime_update as update
        self.drawing_repository()
        api = self.api
        with patch.dict(api.drawing, state="open", draft=True, merged=False):
            self.assert_static_test_held(INSTALLED_CONTROLS)
            self.assertEqual(update.image_ops.verify_update_candidate(
                {"source":INSTALLED_CONTROLS, "candidate":github.DEV_OFFLINE_CANDIDATE}, api), "release")
            with self.assertRaises((github.GitHubError, update.planner.DevError)):
                update.image_ops.verify_update_candidate({"source":INSTALLED_CONTROLS, "candidate":DRAWING_CHECKPOINT}, api)

    def assert_drawing_rejected(self):
        import dev_runtime_update as update
        api = self.api
        api.main = DRAWING_MERGE
        with self.assertRaises((github.GitHubError, update.planner.DevError)):
            update.image_ops.verify_update_candidate({"source":api.main,"candidate":api.main}, api)
        with patch.object(github, "check_source") as checks:
            self.assertFalse(github.choose_candidate(api, 99, [])["eligible"])
            checks.assert_not_called()
        self.assertFalse(github.current_target(api, {"sourceSha":api.main, "environment":"test"}))

    def test_drawing_candidate_checks_all_reviewed_paths_modes_and_sync(self):
        self.drawing_repository()
        api = self.api
        bad = file(ident("unreviewed change"))
        for tree, updates in (
            (api.tree(DRAWING_CHECKPOINT), {"scripts/ops/extra.py":bad}),
            (api.tree(DRAWING_CHECKPOINT), {PAINT:bad}),
            (api.tree(INSTALLED_CONTROLS), {"DELIVERY-STATE.md":bad}),
            (api.tree(DRAWING_MERGE), {"DELIVERY-STATE.md":bad}),
            (api.tree(INSTALLED_CONTROLS), {"tests/offline-shell.cjs":bad}),
            (api.tree(INSTALLED_CONTROLS), {"scripts/ops/unreviewed.py":bad}),
            (api.tree(DRAWING_MERGE), {PAINT:("100755","blob",api.tree(DRAWING_MERGE)[PAINT][2])}),
            (api.tree(DRAWING_MERGE), {DRAWING_TEST:("120000","blob",api.tree(DRAWING_MERGE)[DRAWING_TEST][2])}),
            (api.tree(DRAWING_MERGE), {"src/unreviewed.ts":bad}),
            (api.tree(DRAWING_MERGE), {".github/workflows/test.yml":bad}),
            (api.tree(DRAWING_MERGE), {"scripts/ops/unreviewed.py":bad}),
            (api.tree(DRAWING_MERGE), {github.DOC_REGISTRY:api.tree(DRAWING_CHECKPOINT)[github.DOC_REGISTRY]}),
        ):
            with self.subTest(change=updates), patch.dict(tree,updates):
                self.assert_drawing_rejected()
        with patch.dict(api.tree(DRAWING_MERGE)):
            del api.tree(DRAWING_MERGE)[DRAWING_TEST]
            self.assert_drawing_rejected()
        with patch.dict(api.tree_ids, {DRAWING_MERGE:api.tree_ids[DRAWING_CHECKPOINT]}):
            self.assert_drawing_rejected()

    def test_drawing_fixture_followup_must_be_the_exact_reviewed_transition(self):
        self.drawing_repository()
        api = self.api
        for prior, successor, changed in (
            (DRAWING_INITIAL, DRAWING_RECHECK, (PROFILE_TEST, PARENT_TEST, github.DOC_REGISTRY)),
            (DRAWING_RECHECK, DRAWING_CHECKPOINT, (PARENT_TEST, github.DOC_REGISTRY)),
        ):
            old, new = api.tree(prior), api.tree(successor)
            for path in changed:
                with self.subTest(prior=prior, omitted=path), patch.dict(old, {path:new[path]}):
                    self.assert_drawing_rejected()
            for path in (PAINT, DRAWING_TEST, "scripts/ops/unreviewed.py"):
                with self.subTest(prior=prior, extra=path), patch.dict(old, {path:file(ident("unreviewed " + path))}):
                    self.assert_drawing_rejected()
            old_fixtures = {path:old[path] for path in (PROFILE_TEST, PARENT_TEST)}
            with self.subTest(stale=prior), patch.dict(api.parents, {DRAWING_SYNC:[prior,INSTALLED_CONTROLS]}), patch.dict(
                    api.tree(DRAWING_MERGE), old_fixtures):
                self.assert_drawing_rejected()

    def test_drawing_application_pr_and_parent_graph_are_not_interchangeable(self):
        self.drawing_repository()
        api = self.api
        for obj, changed in (
            (api.drawing, {"state":"open","merged":False}), (api.drawing, {"draft":True}),
            (api.drawing, {"number":271}), (api.drawing["base"], {"ref":"other"}),
            (api.drawing["head"], {"ref":"other"}), (api.drawing["head"], {"repo":{"id":1,"full_name":"elsewhere/other"}}),
            (api.parents, {DRAWING_INITIAL:[INSTALLED_CONTROLS]}),
            (api.parents, {DRAWING_RECHECK:[github.DEV_DRAWING_BASE]}),
            (api.parents, {DRAWING_RECHECK:[DRAWING_INITIAL,INSTALLED_CONTROLS]}),
            (api.parents, {DRAWING_CHECKPOINT:[github.DEV_DRAWING_BASE]}),
            (api.parents, {DRAWING_CHECKPOINT:[DRAWING_INITIAL]}),
            (api.parents, {DRAWING_CHECKPOINT:[DRAWING_RECHECK,INSTALLED_CONTROLS]}),
            (api.parents, {DRAWING_CHECKPOINT:[INSTALLED_CONTROLS]}),
            (api.parents, {INSTALLED_CONTROLS:[DRAWING_CONTROLS,github.DEV_DRAWING_BASE]}),
            (api.parents, {DRAWING_SYNC:[INSTALLED_CONTROLS,DRAWING_CHECKPOINT]}),
            (api.parents, {DRAWING_MERGE:[DRAWING_SYNC,INSTALLED_CONTROLS]}),
        ):
            with self.subTest(change=changed), patch.dict(obj,changed):
                self.assert_drawing_rejected()

    def test_drawing_requires_all_installed_controls_and_their_actual_protected_pr(self):
        self.drawing_repository()
        api = self.api
        images = "scripts/ops/dev_runtime_images.py"
        original = {images:api.tree(github.DEV_DRAWING_BASE)[images]}
        with patch.dict(api.tree(INSTALLED_CONTROLS), original), patch.dict(api.tree(DRAWING_MERGE), original):
            self.assert_drawing_rejected()
        with patch.object(api, "control_links", []):
            self.assert_drawing_rejected()
        with patch.dict(api.drawing_control["head"], ref="ops/another-release"):
            self.assert_drawing_rejected()
        with patch.dict(api.drawing_control["head"], sha=ident("changed controls head")):
            self.assert_drawing_rejected()

    def test_drawing_pr_change_during_readback_refuses_dev_and_test_traffic(self):
        import dev_runtime_update as update
        self.drawing_repository()
        api = self.api
        original = api.request
        for lane in ("dev", "test"):
            reads = 0

            def moved(endpoint):
                nonlocal reads
                record = original(endpoint)
                if endpoint == f"{github.PREFIX}/pulls/{github.DEV_DRAWING_PR}":
                    reads += 1
                    if reads >= 2:
                        record["head"]["sha"] = ident("new unreviewed head")
                return record

            api.main = DRAWING_MERGE
            with self.subTest(lane=lane), patch.object(api, "request", side_effect=moved):
                if lane == "dev":
                    with self.assertRaises((github.GitHubError, update.planner.DevError)):
                        update.image_ops.verify_update_candidate({"source":api.main, "candidate":api.main}, api)
                else:
                    with patch.object(github, "check_source") as checks:
                        self.assertFalse(github.choose_candidate(api, 99, [])["eligible"])
                        checks.assert_not_called()
                self.assertGreaterEqual(reads, 2)

    def test_genuinely_different_application_does_not_inherit_drawing_release(self):
        import dev_runtime_update as update
        self.drawing_repository()
        api = self.api
        api.main = DRAWING_LATER
        with patch.dict(api.tree(DRAWING_LATER), {"src/new-app.ts":file(ident("different app"))}):
            self.assertEqual(github._current_target(api, DRAWING_LATER), ("test", None))
            with self.assertRaises((github.GitHubError, update.planner.DevError)):
                update.image_ops.verify_update_candidate({"source":DRAWING_LATER, "candidate":DRAWING_MERGE}, api)


if __name__ == "__main__":
    unittest.main()
