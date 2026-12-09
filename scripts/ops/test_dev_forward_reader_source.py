"""The history-reader successor reopens both reviews and can never change the writer."""
import base64
import unittest
from unittest.mock import call, patch

import test_dev_forward_promotion_source as original
from test_dev_feedback_qualification import file, ident
from test_dev_repair_hold import git_blob

g, f = original.g, original.f


class ForwardReaderSource(unittest.TestCase):
    def setUp(self):
        # Start with a fully represented #325 DAG, including its registration and CI.
        upstream = original.ForwardPromotionSource()
        upstream.setUp()
        self.addCleanup(upstream.doCleanups)
        self.upstream = upstream
        self.api = api = upstream.api
        self.base = upstream.merge
        self.enterContext(patch.object(f, "FORWARD_READER_BASE", self.base))
        checkpoint, head, self.merge = map(ident, ("reader prepared", "reader pinned", "reader merge"))
        self.checkpoint, self.head = checkpoint, head
        api.parents.update({checkpoint: [self.base], head: [checkpoint], self.merge: [self.base, head]})
        for sha in (checkpoint, head):
            api.tree_ids[sha] = ident("tree " + sha)
        api.tree_ids[self.merge] = api.tree_ids[head]
        number, branch = 990, "repair/test-reader-fixture"
        self.enrollment = (number, branch, checkpoint, api.tree_ids[checkpoint])
        self.enterContext(patch.object(f, "FORWARD_READER_ENROLLMENT", self.enrollment))
        prepared = {**api.tree(self.base), **{path: file(ident("reader " + path)) for path in f.FORWARD_READER_REQUIRED}}
        raw = b"# fixture\nFORWARD_READER_ENROLLMENT = None\n"
        prepared[f.MODULE] = file(git_blob(raw))
        api.blobs[git_blob(raw)] = {"sha": git_blob(raw), "encoding": "base64", "content": base64.b64encode(raw).decode()}
        sealed = {**prepared, f.MODULE: file(git_blob(raw.replace(b"None", repr(self.enrollment).encode())))}
        api.trees[api.tree_ids[checkpoint]] = prepared
        api.trees[api.tree_ids[head]] = sealed
        pr = api.pr(number, branch, self.base, head, self.merge)
        self.pr = api.prs[number] = {**pr, "user": {"id": 356692244}, "merged_by": {"id": 356692244}}
        links = {sha: pr for pr in (self.pr, upstream.pr) for sha in (pr["merge_commit_sha"], pr["head"]["sha"])}
        upstream.linked.side_effect = lambda endpoint: [links[endpoint.split("/")[-2]]]
        api.main = self.merge

    def verify(self, *, ci=True):
        return f.interrupted_promotion_controller(g, self.api, self.upstream.candidate, self.merge, verify_ci=ci)

    def test_reopens_original_and_reader_review_ci_and_exact_push(self):
        self.assertTrue(self.verify())
        self.assertEqual(self.upstream.contracts.call_args_list,
                         [call(g, self.api, self.upstream.pr), call(g, self.api, self.pr)])
        self.assertEqual(self.upstream.doc_ci.call_args_list,
                         [call(g, self.api, self.base), call(g, self.api, self.merge)])
        self.assertEqual(self.upstream.pr_ci.call_count, 2)
        self.upstream.original_stage.assert_called_once()
        self.assertTrue(self.upstream.original_stage.call_args.kwargs["verify_ci"])
        self.assertEqual(self.api.reads[self.pr["number"]], 2)
        self.assertEqual(self.api.reads[self.upstream.pr["number"]], 2)

    def test_current_target_never_selects_static_test_for_reader(self):
        with self.assertRaises(g.StaticTestHeld):
            g._current_target(self.api, self.merge)
        for enrollment in (None, (0, *self.enrollment[1:]), (*self.enrollment[:3], ident("other tree"))):
            with self.subTest(enrollment=enrollment), patch.object(f, "FORWARD_READER_ENROLLMENT", enrollment):
                with self.assertRaises(g.GitHubError) as err:
                    g._current_target(self.api, self.merge)
                self.assertNotIsInstance(err.exception, g.StaticTestHeld)
                with self.assertRaises(g.GitHubError):
                    self.verify()

    def test_rejects_changed_original_review_branch_or_registration(self):
        with patch.dict(self.upstream.pr, {"merged_by": {"id": 3}}), self.assertRaisesRegex(g.GitHubError, "OWNER_MERGE"):
            self.verify()
        with patch.dict(self.pr["head"], {"ref": "unreviewed"}), self.assertRaises(g.GitHubError):
            self.verify()
        with patch.dict(self.api.tree(self.head), {f.MODULE: file(ident("alternate"))}), self.assertRaisesRegex(
                g.GitHubError, "FIXED_PIN_CHANGE"):
            self.verify()

    def test_protected_tree_rejects_changes_to_application_writer_or_workflow(self):
        for path in ("src/app.ts", ".github/workflows/jems-dev-runtime-update.yml",
                     "scripts/ops/dev_interrupted_promotion_completion.py", "scripts/ops/dev_runtime_update.py",
                     "scripts/ops/dev_incident_native_logs.py", "server/worker.js"):
            with self.subTest(path=path), patch.dict(self.api.tree(self.checkpoint), {path: file(ident(path))}):
                with self.assertRaisesRegex(g.GitHubError, "PREPARED_FILES_CHANGED"):
                    self.verify()

    def test_diagnostics_are_byte_pinned_and_native_module_requires_tests(self):
        required = {path: (None, file(ident(path))) for path in f.FORWARD_READER_REQUIRED}
        paired = {path: (None, file(ident(path))) for path in f.FORWARD_READER_NATIVE_FILES}
        diagnostics = {path: (None, file(sha)) for path, sha in f.FORWARD_READER_DIAGNOSTICS.items()}
        self.assertTrue(f.forward_reader_files_match({**required, **paired, **diagnostics}))
        for path in diagnostics:
            with self.subTest(path=path):
                self.assertFalse(f.forward_reader_files_match({**required, **diagnostics, path: (None, file(ident(path)))}))
        for path in paired:
            with self.subTest(path=path):
                self.assertFalse(f.forward_reader_files_match({**required, path: paired[path]}))
