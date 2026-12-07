"""Qualify the real operator entry point, #294 application preservation and static TEST hold."""
import base64
import hashlib
import unittest
from unittest.mock import patch

import dev_runtime_update as update
import test_dev_approved_qualification as app

f, g, file, ident = app.f, app.g, app.file, app.ident
REVIEWED, BASELINE, QUALIFIED, ENROLLED, SYNC, INSTALLED = [
    ident("promoted-operator-" + name) for name in ("reviewed", "baseline", "qualified", "enrolled", "sync", "installed")
]
REVISION, SEALED, CHECKPOINT = (ident(name) for name in ("additive revision", "second seal", "CI checkpoint"))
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
                 SYNC: [ENROLLED, app.MERGED], REVISION: [SYNC], SEALED: [REVISION],
                 INSTALLED: [app.MERGED, SEALED], CHECKPOINT: [app.MERGED]}
        api.parents.update(chain)
        api.tree_ids.update({sha: ident("tree-" + sha) for sha in chain})
        api.tree_ids[SYNC] = api.tree_ids[ENROLLED]
        api.tree_ids[INSTALLED] = api.tree_ids[SEALED]
        for tree in api.trees.values():
            for path in f.FORWARD_PATHS - {f.REGISTRY}:
                tree.setdefault(path, file(ident("prior " + path)))
        original_tree = api.tree(app.MERGED)
        bounded = {**original_tree, **{path: file(ident("bounded " + path)) for path in f.FORWARD_PATHS - {f.REGISTRY}}}
        registry, _ = g.ci_evidence.policy_json(api, original_tree, f.REGISTRY)
        registry["areas"][-1]["reviewReason"] = "Reviewed bounded workflow"
        bounded[f.REGISTRY] = file(api.blob(registry))
        self.enterContext(patch.multiple(f, PUBLISHED_OPERATOR_SYNC=SYNC, PUBLISHED_OPERATOR_TREE=api.tree_ids[SYNC],
                                         FORWARD_BASE=app.MERGED, FORWARD_BASE_TREE=api.tree_ids[app.MERGED],
                                         FORWARD_HEAD=CHECKPOINT, FORWARD_TREE=api.tree_ids[CHECKPOINT],
                                         FORWARD_NATIVE_BLOB=bounded[f.FORWARD_NATIVE][2]))
        api.trees[api.tree_ids[CHECKPOINT]] = bounded
        reviewed = {**api.tree(app.MERGED), RUNTIME: file(ident("frozen runtime")), CONSUMER: file(ident("held"))}
        baseline = {**reviewed, CONSUMER: file(ident("pinned consumer")), f.PROMOTED_BASELINE_RECORD: file(ident("receipt"))}
        qualified = {**baseline, f.MODULE: file(ident("admission")),
                     "docs/operations/DEV-RUNTIME-UPDATES.md": file(ident("procedure")),
                     "scripts/ops/test_dev_feedback_stage.py": file(ident("pre-enrollment fixture")),
                     "scripts/ops/test_dev_promoted_operator.py": file(ident("regression"))}
        enrolled = {**qualified, f.PROMOTED_OPERATOR_SEAL: file(api.blob({"checkpoint": QUALIFIED}))}
        revised = dict(enrolled)
        for path in (f.MODULE, "docs/operations/DEV-RUNTIME-UPDATES.md", "scripts/ops/test_dev_promoted_operator.py",
                     "scripts/ops/test_dev_feedback_stage.py", "scripts/ops/dev_runtime_images.py", "scripts/ops/dev_drawing_stage.py",
                     "scripts/ops/test_dev_approved_qualification.py", "scripts/ops/test_dev_approved_runtime_baseline.py"):
            revised[path] = file(ident("CI qualified " + path))
        revised.update({path: bounded[path] for path in f.FORWARD_CARRIED})
        sealed = {**revised, f.PROMOTED_OPERATOR_SEAL: file(api.blob({"checkpoint": REVISION}))}
        for sha, tree in ((REVIEWED, reviewed), (BASELINE, baseline), (QUALIFIED, qualified), (ENROLLED, enrolled),
                          (REVISION, revised), (SEALED, sealed)):
            api.trees[api.tree_ids[sha]] = tree
        api.prs[f.PROMOTED_OPERATOR_PR] = api.pr(f.PROMOTED_OPERATOR_PR, f.PROMOTED_OPERATOR_BRANCH,
                                                 app.MERGED, SEALED, INSTALLED)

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
        for sha in (BASELINE, QUALIFIED, ENROLLED, REVISION, SEALED):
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
        for sha in (BASELINE, QUALIFIED, ENROLLED, SYNC, REVISION, SEALED, INSTALLED):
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
        with patch.dict(self.api.trees, {alternate: self.api.tree(SEALED)}), patch.dict(self.api.tree_ids, {SEALED: alternate}), \
                self.assertRaisesRegex(g.GitHubError, "TREE_CHANGED"):
            self.operator()

    def test_rereads_native_pr_after_all_source_checks(self):
        def change(number, count, record):
            if number == f.PROMOTED_OPERATOR_PR and count == 2:
                record["head"]["sha"] = QUALIFIED
        self.api.on_read = change
        with self.assertRaisesRegex(g.GitHubError, "PR_CHANGED"):
            self.operator()


class ForwardQualification(unittest.TestCase):
    def setUp(self):
        prior = PromotedOperator()
        prior.setUp()
        self.addCleanup(prior.doCleanups)
        self.api = api = prior.api
        self.head, self.sync, self.merge = CHECKPOINT, ident("CI sync"), ident("CI merge")
        reviewed = api.tree(self.head)
        merged = {**api.tree(INSTALLED), **{p: reviewed[p] for p in f.FORWARD_PATHS}}
        for sha, parents in ((self.sync, [self.head, INSTALLED]), (self.merge, [INSTALLED, self.sync])):
            api.parents[sha] = parents
            api.tree_ids[sha] = ident("CI merged tree")
            api.trees[api.tree_ids[sha]] = merged
        self.number = f.FORWARD_PR
        api.prs[self.number] = api.pr(self.number, f.FORWARD_BRANCH, INSTALLED, self.sync, self.merge)
        self.rows = [api.prs[self.number]]
        original_pages = api.pages
        self.enterContext(patch.object(api, "pages", side_effect=lambda ep, key=None:
            self.rows if ep == f"{g.PREFIX}/commits/{self.merge}/pulls" else original_pages(ep, key)))

    def test_two_closed_reviews_and_one_independent_application_source_at_both_entry_points(self):
        images = app.design.images
        self.assertTrue(g.reviewed_dev_repair(self.api, self.merge))
        self.assertEqual(images.feedback_marker(self.api, self.merge), images.APPROVED_PROOF)
        with patch.object(images, "github", return_value={}), patch.object(images, "candidate_record", return_value={
                "state": "closed", "merged": True, "draft": False, "merge": g.DEV_ONLY_MERGED_SOURCE}), \
                patch.object(images.protected, "current_main"):
            self.assertEqual(images.verify_update_candidate({"candidate": self.merge, "source": self.merge}, self.api), "release")
            self.assertFalse(f.operator_matches(g, self.api, self.merge, self.sync))
        for sha in (INSTALLED, self.merge):
            self.api.main = sha
            with self.subTest(sha=sha), self.assertRaises(g.StaticTestHeld):
                g._current_target(self.api, sha)

    def test_same_tree_on_unrelated_parent_or_unreviewed_application_cannot_replace_checkpoint(self):
        for sha in (self.head, self.sync, self.merge):
            with self.subTest(parent=sha), patch.dict(self.api.parents, {sha: [app.MERGED, app.HEAD]}), \
                    self.assertRaises(g.GitHubError):
                f.release_verify_merge(g, self.api, self.release(), self.merge)
        for path in (app.APP, f.FORWARD_NATIVE, "scripts/ops/dev_provider_controller.py", "unknown"):
            with self.subTest(file=path), patch.dict(self.api.tree(self.merge), {path: file(ident("swapped"))}), \
                    self.assertRaises(g.GitHubError):
                f.release_verify_merge(g, self.api, self.release(), self.merge)
        for row in (self.api.prs[self.number], self.api.prs[f.PROMOTED_OPERATOR_PR], self.api.prs[f.APPROVED_PR]):
            with self.subTest(pr=row["number"]), patch.dict(row, draft=True), self.assertRaises(g.GitHubError):
                f.release_verify_merge(g, self.api, self.release(), self.merge)

    def test_enrolled_provider_can_verify_source_without_build_runtime_or_finance_authority(self):
        self.verify_provider_reads()

    def test_provider_requires_the_original_runtime_repair_and_separate_source_gates(self):
        from test_dev_runtime_history_controller import RuntimeHistoryController
        runtime = RuntimeHistoryController()
        runtime.setUp()
        self.addCleanup(runtime.doCleanups)
        self.verify_provider_reads(runtime.api, runtime.pr)

    def test_provider_requires_protected_recovery_and_preserves_the_historical_pr_base(self):
        from test_dev_documentation_continuation import DocumentationContinuation
        recovery = DocumentationContinuation()
        recovery.setUp()
        self.addCleanup(recovery.doCleanups)
        history = next(row for row in recovery.api.prs.values() if row["head"]["ref"] == f.RUNTIME_HISTORY_BRANCH)
        self.verify_provider_reads(recovery.api, history, recovery)

    def test_provider_requires_original_app_stage_release_evidence(self):
        from test_dev_source_read_continuation import SourceReadContinuation
        stage = SourceReadContinuation()
        stage.setUp()
        self.addCleanup(stage.doCleanups)
        history = next(row for row in stage.api.prs.values() if row["head"]["ref"] == f.RUNTIME_HISTORY_BRANCH)
        self.verify_provider_reads(stage.api, history, stage.history, stage)

    def test_post_promotion_controller_is_a_linear_successor_of_the_prior_seal(self):
        from test_dev_source_read_continuation import SourceReadContinuation
        stage = SourceReadContinuation()
        stage.setUp()
        self.addCleanup(stage.doCleanups)
        history = next(row for row in stage.api.prs.values() if row["head"]["ref"] == f.RUNTIME_HISTORY_BRANCH)
        self.verify_provider_reads(stage.api, history, stage.history, stage, serving=True)

    def verify_provider_reads(self, api=None, history=None, recovery=None, stage=None, *, serving=False):
        api = api or self.api
        runtime_base = history["merge_commit_sha"] if history else self.merge
        base = stage.source if stage else recovery.anchor if recovery else runtime_base
        read_blobs = f.FORWARD_PROVIDER_POST_REPAIR_READ_BLOBS if history else f.FORWARD_PROVIDER_READ_BLOBS
        if recovery:
            read_blobs = f.FORWARD_PROVIDER_APP_STAGE_READ_BLOBS if stage else f.FORWARD_PROVIDER_RECOVERY_READ_BLOBS
        original, prepared, qualified, sealed, installed = (ident("handoff " + name) for name in
            ("original", "sync", "registration", "seal", "installed"))
        self.enterContext(patch.object(f, "FORWARD_PROVIDER_HEAD", original))
        if history:
            self.enterContext(patch.multiple(f, FORWARD_PROVIDER_RUNTIME_PR=history["number"],
                                            FORWARD_PROVIDER_RUNTIME_HEAD=history["head"]["sha"], FORWARD_PROVIDER_PRE_REPAIR_HEAD=original))
        if recovery:
            self.enterContext(patch.object(f, "FORWARD_PROVIDER_POST_HISTORY_HEAD", original))
        if stage:
            self.enterContext(patch.object(f, "FORWARD_PROVIDER_POST_RECOVERY_HEAD", original))
        chain = {original: [REVIEWED], prepared: [original, base], qualified: [prepared],
                 sealed: [qualified], installed: [base, sealed]}
        if serving:
            prior = ident("previous provider seal")
            self.enterContext(patch.multiple(f, FORWARD_PROVIDER_POST_APP_STAGE_HEAD=prior, FORWARD_SERVING_CONTROLLER=base,
                                            RUNTIME_HISTORY_APPLICATION=self.merge))
            chain[prior] = [original]
            chain[prepared] = [prior]
            read_blobs = f.FORWARD_PROVIDER_SERVING_READ_BLOBS
        for sha, parents in chain.items():
            api.parents[sha] = parents
            api.tree_ids[sha] = ident("provider tree " + sha)
        api.tree_ids[installed] = api.tree_ids[sealed]
        # This original file exists in every synthetic application and control tree.
        provider = "scripts/ops/dev_provider_controller.py"
        for tree in api.trees.values():
            tree.setdefault(provider, file(ident("old provider pin")))
            for name in read_blobs:
                tree.setdefault(name, file(ident("pre-provider read " + name)))
        updated = {provider: file(ident("reviewed private worker pin"))}
        updated.update({name: file(sha) for name, sha in read_blobs.items()})
        api.trees[api.tree_ids[original]] = {**api.tree(REVIEWED), **updated}
        enrollment = (self.merge, api.tree_ids[self.merge], prepared, api.tree_ids[prepared])
        if history:
            enrollment += (runtime_base,)
        if recovery:
            enrollment += (recovery.anchor,)
        if stage:
            enrollment += (base,)
        if serving:
            enrollment += (prior,)
            old_seal = file(api.blob({"checkpoint": ident("previous registration")}))
            api.trees[api.tree_ids[prior]] = {**api.tree(base), f.PROMOTED_OPERATOR_SEAL: old_seal}
            updated[f.PROMOTED_OPERATOR_SEAL] = old_seal
        def stored(source):
            content = source.encode()
            sha = hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()
            api.blobs[sha] = {"sha": sha, "encoding": "base64", "content": base64.b64encode(content).decode()}
            return file(sha)
        source = "import hashlib\nFORWARD_PROVIDER_CHECKPOINT = None\n"
        before = api.trees[api.tree_ids[prepared]] = {**api.tree(base), **updated, f.MODULE: stored(source)}
        active = api.trees[api.tree_ids[qualified]] = {**before, f.MODULE: stored(source.replace("None", repr(enrollment)))}
        api.trees[api.tree_ids[sealed]] = {**active, f.PROMOTED_OPERATOR_SEAL: file(api.blob({"checkpoint": qualified}))}
        record = api.pr(f.FORWARD_PROVIDER_PR, f.FORWARD_PROVIDER_BRANCH, base, sealed, installed)
        api.prs[f.FORWARD_PROVIDER_PR] = record
        old_pages = api.pages
        self.enterContext(patch.object(api, "pages", side_effect=lambda ep, key=None:
            [record] if ep == f"{g.PREFIX}/commits/{installed}/pulls" else old_pages(ep, key)))
        api.main = installed
        with self.assertRaisesRegex(g.GitHubError, "STATIC_HOLD_UNVERIFIED"):
            g._current_target(api, installed)
        with patch.object(f, "FORWARD_PROVIDER_CHECKPOINT", enrollment):
            with self.assertRaises(g.StaticTestHeld):
                g._current_target(api, installed)
            self.assertFalse(f.operator_matches(g, api, self.merge, installed))
            images = app.design.images
            request = {"candidate": self.merge, "source": installed}
            with patch.object(images, "github", return_value={}), patch.object(images, "candidate_record", return_value={
                    "state": "closed", "merged": True, "draft": False, "merge": g.DEV_ONLY_MERGED_SOURCE}), \
                    patch.object(images.protected, "current_main"), patch.object(update.approved, "reviewed"):
                for operation in ("prepare", "stage", "promote", "provider-readback"):
                    with self.subTest(normal=operation), self.assertRaisesRegex(images.planner.DevError, "OPERATOR_CHANGED"):
                        images.verify_update_candidate({**request, "operation": operation}, api)
                with self.assertRaisesRegex(images.planner.DevError, "QUALIFICATION_READ_REQUIRED"):
                    images.verify_update_candidate({**request, "operation": "prepare"}, api, provider_preflight=True)
                def source_ci(inputs, session, *, recheck):
                    self.assertIs(session, api)
                    self.assertEqual(recheck(inputs, session), "release")
                    return {images.APPROVED_PROOF: self.merge, "testedSha": self.merge, "sourceHeadSha": self.merge, "runAttempt": 1}
                with patch.object(images, "repaired_ci", side_effect=source_ci) as ci:
                    for operation in images.PROVIDER_READ_OPERATIONS:
                        request_phase = {**request, "operation": operation}
                        if serving:
                            with self.subTest(provider=operation), patch.object(update, "verify_provider_release") as original_release:
                                self.assertEqual(update.qualify_source(request_phase, api)["testedSha"], self.merge)
                                original_release.assert_called_once_with(request_phase)
                        else:
                            with self.subTest(provider=operation), self.assertRaisesRegex(
                                    images.planner.DevError, "DEV_APPROVED_PROVIDER_RELEASE_STATE_REQUIRED"):
                                update.qualify_source(request_phase, api)
                    self.assertEqual(ci.call_count, len(images.PROVIDER_READ_OPERATIONS))
            if recovery:
                with patch.dict(record["base"], sha=runtime_base):
                    self.assertTrue(f.forward_provider_controller(g, api, self.merge, installed))
                    with patch.dict(api.parents, {installed: [runtime_base, sealed]}), self.assertRaises(g.GitHubError):
                        f.forward_provider_controller(g, api, self.merge, installed)
                if stage:
                    jobs = f"{g.PREFIX}/actions/runs/902/attempts/1/jobs"
                    with patch.dict(recovery.pages, {jobs: []}), self.assertRaisesRegex(
                            g.GitHubError, "SOURCE_READ_PROTECTED_CHECK_REQUIRED"):
                        f.forward_provider_controller(g, api, self.merge, installed)
                else:
                    recovery.docs(base, False)
                    with self.assertRaisesRegex(g.GitHubError, "RECOVERY_BASE_CHANGED"):
                        f.forward_provider_controller(g, api, self.merge, installed)
                    recovery.docs(base)
            if history:
                for field, other in (("head", {**history["head"], "sha": self.merge}),
                                     ("base", {**history["base"], "sha": original})):
                    with self.subTest(field=field), patch.dict(history, {field: other}), self.assertRaises(g.GitHubError):
                        f.forward_provider_controller(g, api, self.merge, installed)
                with patch.dict(api.tree(runtime_base), {f.RUNTIME_HISTORY_SEAL: file(api.blob({"checkpoint": original}))}), self.assertRaises(g.GitHubError):
                    f.forward_provider_controller(g, api, self.merge, installed)
            for name in read_blobs:
                with self.subTest(swapped=name), patch.dict(before, {name: file(ident("swapped read hook"))}), \
                        self.assertRaisesRegex(g.GitHubError, "APPLICATION_FILES_CHANGED"):
                    f.forward_provider_controller(g, api, self.merge, installed)
            with patch.dict(before, {app.APP: file(ident("substituted artwork"))}), self.assertRaisesRegex(
                    g.GitHubError, "APPLICATION_FILES_CHANGED"):
                f.forward_provider_controller(g, api, self.merge, installed)
            with patch.dict(active, {provider: file(ident("different operator"))}), self.assertRaisesRegex(
                    g.GitHubError, "FILES_CHANGED"):
                f.forward_provider_controller(g, api, self.merge, installed)
            altered = {f.MODULE: stored(source.replace("None", repr(enrollment)) + "extra_call()")}
            with patch.dict(active, altered), patch.dict(api.tree(sealed), altered), \
                    self.assertRaisesRegex(g.GitHubError, "SOURCE_CHANGED"):
                f.forward_provider_controller(g, api, self.merge, installed)
            with patch.dict(record["base"], sha=original), self.assertRaisesRegex(g.GitHubError, "MERGE_CHANGED"):
                f.forward_provider_controller(g, api, self.merge, installed)

    def release(self):
        return f.ExactRelease(f.FORWARD_BASE, f.FORWARD_HEAD, self.number, f.FORWARD_BRANCH, f.PROMOTED_OPERATOR_BRANCH,
                              frozenset(), f.FORWARD_CARRIED, f.forward_checkpoint)

    def test_ambiguous_or_missing_native_association_fails_before_test(self):
        self.api.main = self.merge
        for rows in ([], self.rows * 2, [{"number": self.number, "merge_commit_sha": self.head}]):
            with self.subTest(rows=len(rows)), patch.object(self, "rows", rows), \
                    self.assertRaisesRegex(g.GitHubError, "UNIQUE_PR_REQUIRED"):
                g._current_target(self.api, self.merge)


class ProviderServingReceiptTests(unittest.TestCase):
    def setUp(self):
        import dev_promoted_design_baseline as baseline
        source = update.approved_recovery.CANDIDATE
        self.request = {'candidate': source, 'source': ident('exact merged provider'), 'operation': 'provider-plan'}
        checkpoint = (source,) + (ident('earlier'),) * 5 + (f.FORWARD_SERVING_CONTROLLER, f.FORWARD_PROVIDER_POST_APP_STAGE_HEAD)
        self.enterContext(patch.object(f, 'FORWARD_PROVIDER_CHECKPOINT', checkpoint))
        self.calls = []
        self.runs = dict(update.PROVIDER_RELEASE_RUNS)
        self.enterContext(patch.object(update, 'PROVIDER_RELEASE_RUNS', self.runs))
        objects = {name: {'generation': gen, 'sha256': digest} for name, (gen, digest) in update.approved_recovery.OBJECTS.items()}
        for name in (update.approved_recovery.INTENT, update.approved_recovery.APP_INTENT, 'stage-verified', 'promote-intent', 'promote-verified'):
            objects[name] = {'generation': '1234', 'sha256': 'a' * 64}
        services = {}
        for c in update.release.ORDER:
            revision = update.service(c) + '-d' + source[:8] + objects['manifest']['sha256'][:8]
            services[c] = {'configurationAndAccessVerified': True, 'latestIdentity': 'candidate', 'latestRevision': revision,
                           'latestImage': 'exact-image', 'traffic': {revision: {'identity': 'candidate', 'percent': 100, 'image': 'exact-image'}}}
        self.reports = {'stage': {'status': 'DEV_UPDATE_STAGED', 'stageRunId': self.runs['stage'][0],
                                  'stageGeneration': '1234', 'stageSha256': 'a' * 64},
                        'promote': {'status': 'DEV_UPDATE_PROMOTED', 'receiptGeneration': '1234', 'authenticatedJourneysVerified': False},
                        'inspect': {'status': 'DEV_UPDATE_OBSERVED', 'retryAuthorized': False, 'objects': objects, 'services': services}}
        self.preflight = {'name': update.recovery.PREFLIGHT_STEP, 'status': 'completed', 'conclusion': 'success'}
        def original(phase, run, fetch, log_reader, *, release_source):
            self.assertEqual(release_source, (source, f.FORWARD_SERVING_CONTROLLER))
            self.calls.append(phase)
            job = self.runs[phase][1]
            return self.reports[phase], {'run': run, 'job': str(job)}, {'id': job, 'steps': [self.preflight]}
        self.enterContext(patch.object(baseline, 'github_report', side_effect=original))
        self.reseal()

    def reseal(self):
        for phase, report in self.reports.items():
            run, job, _ = self.runs[phase]
            self.runs[phase] = (run, job, update.planner.digest(report))

    def test_all_three_original_protected_reports_are_required(self):
        update.verify_provider_release(self.request)
        self.assertEqual(self.calls, ['stage', 'promote', 'inspect'])
        self.reports['stage']['stageGeneration'] = '1235'
        with self.assertRaisesRegex(update.planner.DevError, 'ORIGINAL_RELEASE_CHANGED'):
            update.verify_provider_release(self.request)
        self.reseal()
        with self.assertRaisesRegex(update.planner.DevError, 'RELEASE_RECEIPTS_CHANGED'):
            update.verify_provider_release(self.request)

    def test_incomplete_history_or_partial_serving_stays_held(self):
        with patch.dict(self.preflight, conclusion='skipped'), self.assertRaisesRegex(update.planner.DevError, 'ORIGINAL_RELEASE_CHANGED'):
            update.verify_provider_release(self.request)
        service = self.reports['inspect']['services']['gateway']
        service['traffic'][service['latestRevision']]['percent'] = 99
        self.reseal()
        with self.assertRaisesRegex(update.planner.DevError, 'SERVING_RELEASE_CHANGED'):
            update.verify_provider_release(self.request)
        with patch.object(f, 'FORWARD_PROVIDER_CHECKPOINT', None), self.assertRaisesRegex(update.planner.DevError, 'RELEASE_STATE_REQUIRED'):
            update.verify_provider_release(self.request)
        with self.assertRaisesRegex(update.planner.DevError, 'RELEASE_STATE_REQUIRED'):
            update.verify_provider_release({**self.request, 'source': self.request['candidate']})
        with self.assertRaisesRegex(update.planner.DevError, 'RELEASE_STATE_REQUIRED'):
            update.verify_provider_release({**self.request, 'operation': 'stage'})


class InitialProviderEnrollmentTests(unittest.TestCase):
    def test_pinned_checkpoint_registration_owner_merge_and_original_checks(self):
        from unittest.mock import Mock
        base, checkpoint, registered, head, merge, application, tree = (
            ident("initial provider " + name) for name in ("base", "checkpoint", "registered", "head", "merge", "app", "tree"))
        api = Mock()
        parent_rows = {merge: [base, head], head: [registered], registered: [checkpoint]}
        old = {path: file(ident("before " + path)) for path in f.INITIAL_PROVIDER_PATHS}
        old[app.APP] = file(ident("original application"))
        prepared = {**old, **{path: file(ident("after " + path)) for path in f.INITIAL_PROVIDER_PATHS}}
        qualified = {**prepared, f.MODULE: file(ident("registered verifier"))}
        sealed = {**qualified, f.REGISTRY: file(ident("final registry stamp"))}
        files = {base: old, checkpoint: prepared, registered: qualified, head: sealed, merge: dict(sealed)}
        record = {"merge_commit_sha": merge, "base": {"sha": base}, "head": {"sha": head},
                  "merged_by": {"id": 356692244}}
        api.pages.return_value = [{"number": f.INITIAL_PROVIDER_PR, "merge_commit_sha": merge}]
        with patch.multiple(f, INITIAL_PROVIDER_BASE=base, INITIAL_PROVIDER_CHECKPOINT=(checkpoint, tree),
                            RUNTIME_HISTORY_APPLICATION=application), \
             patch.object(f, "fixed_build_controller", return_value=f.INITIAL_PROVIDER_FIXED_SOURCE), \
             patch.object(f, "registry_matches"), patch.object(f, "fixed_pin_change") as pin, \
             patch.object(f, "original_readback_ci") as ci, patch.object(f, "protected_documentation_passed", return_value=True) as docs, \
             patch.object(g, "_commit_parents", side_effect=lambda api, source: parent_rows[source]), \
             patch.object(g, "_files", side_effect=lambda api, source: files[source]), patch.object(g, "_descends_from", return_value=True), \
             patch.object(g, "_repair_pr", return_value=record), \
             patch.object(g.ci_evidence, "commit", side_effect=lambda api, source: {"tree": {"sha": tree if source == checkpoint else merge}}):
            self.assertTrue(f.initial_provider_controller(g, api, application, merge, sealed, provider_read=True))
            pin.assert_called_once()
            ci.assert_called_once()
            docs.assert_called_once()
            ci.reset_mock()
            self.assertTrue(f.initial_provider_controller(g, api, application, merge, sealed))
            ci.assert_not_called()
            self.assertFalse(f.initial_provider_controller(g, api, base, merge, sealed))
            for row, change in ((record, {"merged_by": {"id": 42}}),
                                (parent_rows, {registered: [base]}),
                                (prepared, {app.APP: file(ident("new app"))}),
                                (qualified, {"scripts/ops/dev_provider_controller.py": file(ident("changed operator"))}),
                                (files[merge], {app.APP: file(ident("different merge tree"))})):
                with self.subTest(change=change), patch.dict(row, change), self.assertRaises(g.GitHubError):
                    f.initial_provider_controller(g, api, application, merge, sealed, provider_read=True)
            docs.return_value = False
            with self.assertRaisesRegex(g.GitHubError, "PROTECTED_CHECK_REQUIRED"):
                f.initial_provider_controller(g, api, application, merge, sealed, provider_read=True)



if __name__ == "__main__":
    unittest.main()
