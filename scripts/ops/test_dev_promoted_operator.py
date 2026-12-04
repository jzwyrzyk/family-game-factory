"""Qualify the real operator entry point, #294 application preservation and static TEST hold."""
import unittest
from unittest.mock import patch

import test_dev_approved_qualification as app

f, g, file, ident = app.f, app.g, app.file, app.ident
REVIEWED, BASELINE, QUALIFIED, ENROLLED, SYNC, INSTALLED = [
    ident("promoted-operator-" + name) for name in ("reviewed", "baseline", "qualified", "enrolled", "sync", "installed")
]
CONSUMER = "scripts/ops/dev_approved_runtime_baseline.py"
RUNTIME = "scripts/ops/dev_runtime_update.py"


class PromotedOperator(unittest.TestCase):
    def setUp(self):
        original = app.ApprovedQualification()
        original.setUp()
        self.addCleanup(original.doCleanups)
        self.api = api = original.api
        self.enterContext(patch.multiple(f, PROMOTED_OPERATOR_SOURCE=REVIEWED, PROMOTED_APPLICATION_SYNC=app.SYNC,
                                         PROMOTED_BASELINE_CHECKPOINT=BASELINE))
        chain = {REVIEWED: [app.SYNC], BASELINE: [REVIEWED], QUALIFIED: [BASELINE], ENROLLED: [QUALIFIED],
                 SYNC: [ENROLLED, app.MERGED], INSTALLED: [app.MERGED, SYNC]}
        api.parents.update(chain)
        api.tree_ids.update({sha: ident("tree-" + sha) for sha in chain})
        api.tree_ids[SYNC] = api.tree_ids[INSTALLED] = api.tree_ids[ENROLLED]
        reviewed = {**api.tree(app.MERGED), RUNTIME: file(ident("frozen runtime")), CONSUMER: file(ident("held"))}
        baseline = {**reviewed, CONSUMER: file(ident("pinned consumer")), f.PROMOTED_BASELINE_RECORD: file(ident("receipt"))}
        qualified = {**baseline, f.MODULE: file(ident("admission")),
                     "docs/operations/DEV-RUNTIME-UPDATES.md": file(ident("procedure")),
                     "scripts/ops/test_dev_feedback_stage.py": file(ident("pre-enrollment fixture")),
                     "scripts/ops/test_dev_promoted_operator.py": file(ident("regression"))}
        enrolled = {**qualified, f.PROMOTED_OPERATOR_SEAL: file(api.blob({"checkpoint": QUALIFIED}))}
        for sha, tree in ((REVIEWED, reviewed), (BASELINE, baseline), (QUALIFIED, qualified), (ENROLLED, enrolled)):
            api.trees[api.tree_ids[sha]] = tree
        api.prs[f.PROMOTED_OPERATOR_PR] = api.pr(f.PROMOTED_OPERATOR_PR, f.PROMOTED_OPERATOR_BRANCH,
                                                 app.MERGED, SYNC, INSTALLED)

    def operator(self):
        return f.operator_matches(g, self.api, app.MERGED, INSTALLED)

    def test_closed_record_admits_exact_merged_operator_at_normal_source_and_test_entry_points(self):
        images = app.design.images
        with patch.object(images, "github", return_value={}), patch.object(images, "candidate_record", return_value={
                "state": "closed", "merged": True, "draft": False, "merge": g.DEV_ONLY_MERGED_SOURCE}), \
                patch.object(images.protected, "current_main"):
            self.assertEqual(images.verify_update_candidate({"source": INSTALLED, "candidate": app.MERGED}, self.api), "release")
        self.api.main = INSTALLED
        with self.assertRaises(g.StaticTestHeld):
            g._current_target(self.api, INSTALLED)

    def test_missing_or_substituted_enrollment_preserves_hold(self):
        with patch.object(f, "PROMOTED_BASELINE_CHECKPOINT", None):
            self.assertFalse(self.operator())
        row = self.api.tree(INSTALLED)
        with patch.dict(row):
            del row[f.PROMOTED_OPERATOR_SEAL]
            self.assertFalse(self.operator())
        for value in ({"checkpoint": ENROLLED}, {"checkpoint": None}, {"checkpoint": QUALIFIED, "override": True}):
            with self.subTest(value=value), patch.dict(row, {f.PROMOTED_OPERATOR_SEAL: file(self.api.blob(value))}), \
                    self.assertRaisesRegex(g.GitHubError, "OPERATOR_"):
                self.operator()

    def test_each_phase_preserves_reviewed_application_and_runtime_blobs_and_modes(self):
        for sha in (BASELINE, QUALIFIED, ENROLLED):
            for path in (app.APP, RUNTIME, "unrelated-new-file"):
                with self.subTest(sha=sha, path=path), patch.dict(self.api.tree(sha), {path: file(ident("substituted"))}), \
                        self.assertRaisesRegex(g.GitHubError, "CHECKPOINT_FILES_CHANGED"):
                    self.operator()
        for sha in (QUALIFIED, ENROLLED):
            for path in (CONSUMER, f.PROMOTED_BASELINE_RECORD):
                with self.subTest(sha=sha, swapped=path), patch.dict(self.api.tree(sha), {path: file(ident("other baseline"))}), \
                        self.assertRaisesRegex(g.GitHubError, "CHECKPOINT_FILES_CHANGED"):
                    self.operator()
        for sha, path in ((BASELINE, CONSUMER), (QUALIFIED, f.MODULE), (ENROLLED, f.PROMOTED_OPERATOR_SEAL)):
            tree = self.api.tree(sha)
            with self.subTest(sha=sha, mode=path), patch.dict(tree, {path: ("100755", "blob", tree[path][2])}), \
                    self.assertRaises((g.GitHubError, g.ci_evidence.EvidenceError)):
                self.operator()

    def test_pins_all_parents_reviewed_repository_and_merge_tree(self):
        for sha in (BASELINE, QUALIFIED, ENROLLED, SYNC, INSTALLED):
            parents = self.api.parents[sha]
            with self.subTest(sha=sha), patch.dict(self.api.parents, {sha: [*parents, app.MERGED]}), \
                    self.assertRaises(g.GitHubError):
                self.operator()
        record = self.api.prs[f.PROMOTED_OPERATOR_PR]
        for row, change in ((record, {"merged": False}), (record["base"], {"sha": BASELINE}),
                            (record["head"], {"ref": "another"}), (record["head"]["repo"], {"id": 42})):
            with self.subTest(change=change), patch.dict(row, change), self.assertRaises(g.GitHubError):
                self.operator()
        alternate = ident("same files different tree")
        with patch.dict(self.api.trees, {alternate: self.api.tree(SYNC)}), patch.dict(self.api.tree_ids, {SYNC: alternate}), \
                self.assertRaisesRegex(g.GitHubError, "TREE_CHANGED"):
            self.operator()

    def test_rereads_native_pr_after_all_source_checks(self):
        def change(number, count, record):
            if number == f.PROMOTED_OPERATOR_PR and count == 2:
                record["head"]["sha"] = QUALIFIED
        self.api.on_read = change
        with self.assertRaisesRegex(g.GitHubError, "PR_CHANGED"):
            self.operator()


if __name__ == "__main__":
    unittest.main()
