"""GitHub provenance and stale-source negative controls; no network access."""
import copy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import sys
from unittest.mock import patch
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/environments'))
spec = importlib.util.spec_from_file_location("environment_github", ROOT / "scripts/environments/github.py")
github = importlib.util.module_from_spec(spec)
spec.loader.exec_module(github)

SOURCE = "a" * 40
OLD = "b" * 40
REPO = {"id": github.REPOSITORY_ID, "full_name": github.REPOSITORY}
POLICY = [{"context": "browser", "integration_id": 15368}]
PRE_MERGE_MAIN = "3da283d718b851e18cbc1dc661c76140d0e8617c"
REVIEWED_RELEASE_HEAD = "a764ca525db4e7b0862a9ea0aab1d174a7825bee"
HOLD_HEAD = "c" * 40


def run(identifier=100, workflow=github.BUNDLE_WORKFLOW, event="pull_request"):
    return {"id": identifier, "run_attempt": 1, "repository": copy.deepcopy(REPO),
            "head_repository": copy.deepcopy(REPO), "head_sha": SOURCE, "head_branch": "feature/example",
            "path": workflow, "event": event, "status": "completed", "conclusion": "success",
            "pull_requests": [{"number": 12, "head": {"sha": SOURCE}}]}


class FakeGitHub:
    def __init__(self):
        self.trigger = run(99)
        self.bundle_run = run()
        self.ci = run(50, ".github/workflows/test.yml", "push")
        self.checks = [{"id": 1, "name": "browser", "head_sha": SOURCE, "app": {"id": 15368},
                        "status": "completed", "conclusion": "success",
                        "details_url": f"https://github.com/{github.REPOSITORY}/actions/runs/50/job/80"}]
        self.job = {"id": 80, "run_id": 50, "name": "browser", "head_sha": SOURCE,
                    "status": "completed", "conclusion": "success",
                    "check_run_url": f"https://api.github.com/{github.PREFIX}/check-runs/1"}
        self.main = OLD
        self.commit_parents = {SOURCE: [OLD]}
        self.commit_trees = {}
        self.trees = {}
        self.comparison = {'status': 'behind', 'merge_base_commit': {'sha': SOURCE}}
        self.comparisons = {}
        self.pr = {"number": 12, "state": "open", "head": {"sha": SOURCE, "repo": copy.deepcopy(REPO)},
                   "base": {"ref": "main", "repo": copy.deepcopy(REPO)}}
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as payload:
            payload.writestr("bundle.tgz", b"untrusted data, never execute")
        self.zip_bytes = buffer.getvalue()
        self.artifact = {"id": 200, "name": "jems-site-bundle", "expired": False,
                         "size_in_bytes": len(self.zip_bytes), "digest": "sha256:" + hashlib.sha256(self.zip_bytes).hexdigest(),
                         "workflow_run": {"id": 100, "head_sha": SOURCE, "repository_id": github.REPOSITORY_ID,
                                          "head_repository_id": github.REPOSITORY_ID}}
        self.comments = []
        self.mutations = []
        self.downloads = []
        self.artifact_reads = 0
        self.after_download = None
        self.deployments = []
        self.statuses = []

    def request(self, endpoint, method="GET", data=None):
        github.GitHub._endpoint(endpoint)
        if method != "GET":
            self.mutations.append((endpoint, method, data))
            return {"id": 700}
        if endpoint.endswith("/actions/runs/99"):
            return copy.deepcopy(self.trigger)
        if endpoint.endswith("/actions/runs/50"):
            return copy.deepcopy(self.ci)
        if endpoint.endswith("/actions/jobs/80"):
            return copy.deepcopy(self.job)
        if endpoint.endswith("/git/ref/heads/main"):
            return {"object": {"sha": self.main}}
        if endpoint.startswith(f"{github.PREFIX}/git/commits/"):
            source = endpoint.rsplit("/", 1)[1]
            return {"sha": source, "parents": [{"sha": p} for p in self.commit_parents[source]],
                    "tree": {"sha": self.commit_trees.get(source)}}
        if endpoint.startswith(f"{github.PREFIX}/compare/"):
            return copy.deepcopy(self.comparisons.get(endpoint, self.comparison))
        if endpoint.startswith(f"{github.PREFIX}/git/trees/"):
            return copy.deepcopy(self.trees[endpoint.rsplit('/', 1)[1].split('?')[0]])
        if endpoint.endswith("/issues/8"):
            return {"body": github.DIRECTORY_MARKER + "\nDirectory"}
        raise AssertionError(endpoint)

    def pages(self, endpoint, key=None):
        github.GitHub._endpoint(endpoint)
        if "/check-runs?" in endpoint:
            return copy.deepcopy(self.checks)
        if "/workflows/test.yml/" in endpoint:
            return [copy.deepcopy(self.ci)]
        if "/workflows/jems-preview-build.yml/" in endpoint:
            return [copy.deepcopy(self.bundle_run)] if self.bundle_run else []
        if endpoint.endswith("/pulls"):
            return [copy.deepcopy(self.pr)]
        if endpoint.endswith("/artifacts"):
            self.artifact_reads += 1
            return [copy.deepcopy(self.artifact)] if self.artifact else []
        if endpoint.endswith("/comments"):
            return copy.deepcopy(self.comments)
        if endpoint.endswith("/deployments"):
            return copy.deepcopy(self.deployments)
        if endpoint.endswith("/statuses"):
            return copy.deepcopy(self.statuses)
        raise AssertionError(endpoint)

    def download(self, artifact_id, destination):
        self.downloads.append(artifact_id)
        destination.write_bytes(self.zip_bytes)
        if self.after_download:
            self.after_download()


class HistoricalReleaseReads(unittest.TestCase):
    def setUp(self):
        self.api = FakeGitHub()
        self.repo = {"id": github.REPOSITORY_ID, "full_name": github.REPOSITORY, "owner": {"id": 356692244},
                     "private": False, "has_projects": True, "pushed_at": "2026-12-02T12:00:00Z",
                     "open_issues": 10, "open_issues_count": 10}
        self.pr = {"number": 279, "state": "closed", "merged": True, "draft": False,
                   "merged_at": "2026-12-02T12:00:00Z", "merge_commit_sha": "a"*40,
                   "base": {"ref":"main", "sha":"b"*40, "repo":copy.deepcopy(self.repo)},
                   "head": {"ref":"fix/dev-artwork-reopen", "sha":"c"*40, "repo":copy.deepcopy(self.repo)},
                   "requested_teams": [], "labels": [{"name":"release"}], "open_issues_count": 7}

    def reads(self, records):
        with patch.object(self.api, "request", side_effect=records) as request:
            results = [github._repair_pr(self.api, 279, "fix/dev-artwork-reopen") for _ in records]
            self.assertEqual(request.call_count, len(records))
            return results

    def test_unrelated_nested_repository_activity_does_not_change_fresh_release_readback(self):
        second = copy.deepcopy(self.pr)
        second["base"]["repo"].update(open_issues=13, open_issues_count=13)
        second["head"]["repo"].update(pushed_at="2026-12-03T15:00:00Z")
        first, reread = self.reads([self.pr, second])
        self.assertEqual(first, reread)
        self.assertEqual(second["base"]["repo"]["open_issues"], 13)
        self.assertEqual(self.pr["base"]["repo"], self.repo)

    def test_every_other_repository_membership_and_pr_binding_survives_comparison(self):
        for path, changed in ((("base","sha"),"d"*40), (("head","sha"),"e"*40), (("merge_commit_sha",),"f"*40),
                    (("merged_at",),"2026-12-02T13:00:00Z"), (("requested_teams",),[{"id":1}]),
                    (("labels",),[]), (("head","repo","owner","id"),42), (("base","repo","private"),True),
                    (("head","repo","has_projects"),False), (("open_issues_count",),8)):
            with self.subTest(path=path):
                second = copy.deepcopy(self.pr)
                target = second
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = changed
                first, reread = self.reads([self.pr, second])
                self.assertNotEqual(first, reread)

    def test_wrong_repository_pr_state_or_branch_is_still_refused_on_reread(self):
        for path, changed in ((("number",), 280), (("state",),"open"), (("draft",),True), (("merged",),False),
                    (("base","ref"),"other"), (("head","ref"),"another-repair"),
                    (("head","repo","id"),42), (("base","repo","full_name"),"other/repository")):
            with self.subTest(path=path):
                second = copy.deepcopy(self.pr)
                target = second
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = changed
                with self.assertRaises(github.GitHubError):
                    self.reads([self.pr, second])


class CandidateTests(unittest.TestCase):
    def setUp(self):
        # Full receipt authentication has its own adversarial API/archive tests.
        # These existing cases isolate the surrounding current-source/bundle gates.
        self.ci_gate = patch.object(github.ci_evidence, 'verify_full_ci', return_value={'scope': 'verified-fixture'})
        self.ci_gate.start()
        self.addCleanup(self.ci_gate.stop)

    def test_candidate_binds_run_repo_sha_and_current_pr(self):
        api = FakeGitHub()
        candidate = github.choose_candidate(api, 99, POLICY)
        self.assertTrue(candidate["eligible"])
        self.assertEqual(candidate["sourceSha"], SOURCE)
        self.assertEqual(candidate["prNumber"], 12)
        self.assertEqual(candidate["artifactId"], 200)
        self.assertEqual(api.mutations, [])

    def test_exact_current_main_only_for_test(self):
        api = FakeGitHub()
        api.main = SOURCE
        api.bundle_run.update(event="push", head_branch="main", pull_requests=[])
        candidate = github.choose_candidate(api, 99, POLICY)
        self.assertEqual(candidate["environment"], "test")
        self.assertIsNone(candidate["prNumber"])
        api.main = OLD
        api.pr["state"] = "closed"
        self.assertFalse(github.choose_candidate(api, 99, POLICY)["eligible"])

    def test_dev_only_merge_stops_static_test_before_checks_and_artifact_on_every_attempt(self):
        api = FakeGitHub()
        api.main = SOURCE
        api.commit_parents = {SOURCE: [PRE_MERGE_MAIN, HOLD_HEAD], HOLD_HEAD: [REVIEWED_RELEASE_HEAD]}
        api.bundle_run.update(event="push", head_branch="main", pull_requests=[])
        with tempfile.TemporaryDirectory() as directory, patch.object(github, "check_source") as check:
            for attempt in (1, 2):
                api.trigger["run_attempt"] = attempt
                result = github.choose_candidate(api, 99, POLICY, Path(directory))
                self.assertEqual(result, {"eligible": False, "reason": "STATIC_TEST_HELD_FOR_DEV_ONLY_MERGE"})
            check.assert_not_called()
        self.assertFalse(github.current_target(api, {"environment": "test", "sourceSha": SOURCE}))
        self.assertEqual(api.artifact_reads, 0)
        self.assertEqual(api.downloads, [])
        self.assertEqual(api.mutations, [])

    def test_unrelated_following_merge_retains_ordinary_test_policy(self):
        api = FakeGitHub()
        prior_merge = "d" * 40
        api.main = SOURCE
        api.commit_parents = {SOURCE: [prior_merge, OLD], prior_merge: [PRE_MERGE_MAIN, HOLD_HEAD],
                              HOLD_HEAD: [REVIEWED_RELEASE_HEAD], OLD: [REVIEWED_RELEASE_HEAD]}
        api.bundle_run.update(event="push", head_branch="main", pull_requests=[])
        candidate = github.choose_candidate(api, 99, POLICY)
        self.assertTrue(candidate["eligible"])
        self.assertEqual(candidate["environment"], "test")
        self.assertTrue(github.current_target(api, candidate))

    def operation_followup(self):
        api = FakeGitHub()
        held = github.DEV_ONLY_MERGED_SOURCE
        api.main = SOURCE
        # Successor recognition also reads the second parent before choosing TEST.
        api.commit_parents = {SOURCE: [held, OLD], OLD: [held], held: [PRE_MERGE_MAIN, HOLD_HEAD], HOLD_HEAD: [REVIEWED_RELEASE_HEAD]}
        api.commit_trees = {SOURCE: 'd' * 40, held: 'e' * 40}
        api.comparison = {'status': 'ahead', 'merge_base_commit': {'sha': held}, 'files': []}
        # This legacy fixture predates PR281. Its comparison with the newly
        # pinned recovery base is a different request, not the held ancestor.
        api.comparisons[f'{github.PREFIX}/compare/{github.dev_feedback.SUCCESSOR_BASE}...{SOURCE}'] = {
            'status': 'diverged', 'merge_base_commit': {'sha': PRE_MERGE_MAIN}}
        application = [
            {'path': path, 'mode': '100644', 'type': 'blob', 'sha': '1' * 40}
            for path in ('src/main.ts', 'public/art.webp', 'server/gateway.ts', 'package.json', 'package-lock.json',
                         'index.html', 'vite.config.ts', 'Dockerfile', 'scripts/environments/build-preview.mjs')]
        api.trees['e' * 40] = {'truncated': False, 'tree': copy.deepcopy(application)}
        api.trees['d' * 40] = {'truncated': False, 'tree': copy.deepcopy(application) + [
            {'path': 'scripts/ops/dev_runtime_images.py', 'mode': '100644', 'type': 'blob', 'sha': '2' * 40},
            {'path': 'docs/operations/DEV-RUNTIME-UPDATES.md', 'mode': '100644', 'type': 'blob', 'sha': '3' * 40},
            {'path': 'scripts', 'mode': '040000', 'type': 'tree', 'sha': '4' * 40}]}
        api.bundle_run.update(event='push', head_branch='main', pull_requests=[])
        return api

    def test_same_application_operations_descendants_are_held_before_artifacts_and_traffic(self):
        for parent in (github.DEV_ONLY_MERGED_SOURCE, 'f' * 40):
            api = self.operation_followup()
            api.commit_parents[SOURCE][0] = parent
            with patch.object(github, 'check_source') as check:
                for attempt in (1, 2):
                    api.trigger['run_attempt'] = attempt
                    self.assertEqual(github.choose_candidate(api, 99, POLICY),
                                     {'eligible': False, 'reason': 'STATIC_TEST_HELD_FOR_DEV_ONLY_MERGE'})
                self.assertFalse(github.current_target(api, {'environment': 'test', 'sourceSha': SOURCE}))
                check.assert_not_called()
            self.assertEqual((api.artifact_reads, api.downloads, api.mutations), (0, [], []))

    def test_application_and_build_input_changes_follow_ordinary_test_policy(self):
        for path in ('src/main.ts', 'public/art.webp', 'server/gateway.ts', 'package.json', 'package-lock.json',
                     'index.html', 'vite.config.ts', 'Dockerfile', 'scripts/environments/build-preview.mjs'):
            api = self.operation_followup()
            next(row for row in api.trees['d' * 40]['tree'] if row['path'] == path)['sha'] = '9' * 40
            with self.subTest(path=path):
                candidate = github.choose_candidate(api, 99, POLICY)
                self.assertTrue(candidate['eligible'])
                self.assertTrue(github.current_target(api, candidate))

    def test_full_trees_preserve_modes_deletions_and_changes_beyond_compare_file_limit(self):
        for change in ('mode', 'delete', 'after-limit'):
            api = self.operation_followup()
            rows = api.trees['d' * 40]['tree']
            if change == 'mode':
                rows[0]['mode'] = '100755'
            elif change == 'delete':
                rows.pop(0)
            else:
                rows.extend({'path': f'scripts/ops/fixture-{i}.py', 'mode': '100644', 'type': 'blob', 'sha': '2' * 40}
                            for i in range(301))
                api.comparison['files'] = [{'filename': row['path']} for row in rows if row['path'].startswith('scripts/ops/')][:300]
                next(row for row in rows if row['path'] == 'package.json')['sha'] = '9' * 40
            with self.subTest(change=change):
                self.assertTrue(github.choose_candidate(api, 99, POLICY)['eligible'])

    def test_unverifiable_continuation_ancestry_or_trees_stops_before_artifacts(self):
        mutations = [lambda a: a.comparison.update(status='unknown'),
            lambda a: a.comparison.update(merge_base_commit={'sha': OLD}),
            lambda a: a.comparison.update(status='diverged'),
            lambda a: a.trees['d' * 40].update(truncated=True),
            lambda a: a.trees['e' * 40].update(truncated=True),
            lambda a: a.trees['d' * 40]['tree'].append(a.trees['d' * 40]['tree'][0]),
            lambda a: a.trees['d' * 40]['tree'][0].update(sha='invalid')]
        for index, mutate in enumerate(mutations):
            api = self.operation_followup()
            mutate(api)
            with self.subTest(mutation=index), patch.object(github, 'check_source') as check:
                self.assertFalse(github.choose_candidate(api, 99, POLICY)['eligible'])
                self.assertFalse(github.current_target(api, {'environment': 'test', 'sourceSha': SOURCE}))
                check.assert_not_called()
            self.assertEqual((api.artifact_reads, api.downloads, api.mutations), (0, [], []))

    def test_unchanged_application_empty_followup_and_exact_held_sha_stay_held(self):
        api = self.operation_followup()
        api.trees['d' * 40] = copy.deepcopy(api.trees['e' * 40])
        self.assertEqual(github.choose_candidate(api, 99, POLICY)['reason'], 'STATIC_TEST_HELD_FOR_DEV_ONLY_MERGE')
        api.main = github.DEV_ONLY_MERGED_SOURCE
        self.assertFalse(github.current_target(api, {'environment': 'test', 'sourceSha': api.main}))

    def test_other_merges_on_the_same_main_base_remain_eligible(self):
        for other_parents in ([OLD], [REVIEWED_RELEASE_HEAD, OLD]):
            with self.subTest(parents=other_parents):
                api = FakeGitHub()
                api.main = SOURCE
                api.commit_parents = {SOURCE: [PRE_MERGE_MAIN, HOLD_HEAD], HOLD_HEAD: other_parents}
                api.bundle_run.update(event="push", head_branch="main", pull_requests=[])
                candidate = github.choose_candidate(api, 99, POLICY)
                self.assertTrue(candidate["eligible"])
                self.assertTrue(github.current_target(api, candidate))

    def test_unreadable_merge_or_head_parents_cannot_admit_static_test(self):
        for unavailable in (SOURCE, HOLD_HEAD):
            with self.subTest(commit=unavailable):
                api = FakeGitHub()
                api.main = SOURCE
                api.commit_parents = {SOURCE: [PRE_MERGE_MAIN, HOLD_HEAD], HOLD_HEAD: [REVIEWED_RELEASE_HEAD]}
                normal_request = api.request

                def missing_parents(endpoint):
                    if endpoint == f"{github.PREFIX}/git/commits/{unavailable}":
                        return {"sha": unavailable}
                    return normal_request(endpoint)

                with patch.object(api, "request", side_effect=missing_parents), patch.object(github, "check_source") as check:
                    self.assertFalse(github.choose_candidate(api, 99, POLICY)["eligible"])
                    self.assertFalse(github.current_target(api, {"environment": "test", "sourceSha": SOURCE}))
                    check.assert_not_called()
                self.assertEqual(api.artifact_reads, 0)

    def test_dev_preview_remains_eligible_on_the_hold_commit_before_merge(self):
        api = FakeGitHub()
        api.main = PRE_MERGE_MAIN
        api.pr["number"] = 226
        api.bundle_run["pull_requests"][0]["number"] = 226
        api.commit_parents = {SOURCE: [REVIEWED_RELEASE_HEAD]}
        candidate = github.choose_candidate(api, 99, POLICY)
        self.assertTrue(candidate["eligible"])
        self.assertEqual((candidate["environment"], candidate["prNumber"]), ("dev", 226))

    def test_failed_or_foreign_trigger_does_not_download(self):
        for mutation in (lambda a: a.trigger.update(conclusion="failure"),
                         lambda a: a.trigger.update(path=".github/workflows/fake.yml"),
                         lambda a: a.trigger["head_repository"].update(id=5),
                         lambda a: a.trigger["repository"].update(full_name="attacker/repo")):
            api = FakeGitHub()
            mutation(api)
            self.assertFalse(github.choose_candidate(api, 99, POLICY)["eligible"])
            self.assertEqual(api.downloads, [])

    def test_stale_closed_fork_and_nonmain_pr_fail_closed(self):
        for mutation in (lambda a: a.pr["head"].update(sha=OLD),
                         lambda a: a.pr.update(state="closed"),
                         lambda a: a.pr["head"]["repo"].update(id=999),
                         lambda a: a.pr["base"].update(ref="release")):
            api = FakeGitHub()
            mutation(api)
            self.assertFalse(github.choose_candidate(api, 99, POLICY)["eligible"])

    def test_latest_failed_rerun_does_not_reuse_old_check_success(self):
        api = FakeGitHub()
        api.checks.append({**api.checks[0], "id": 2, "conclusion": "failure"})
        self.assertFalse(github.choose_candidate(api, 99, POLICY)["eligible"])

    def test_wrong_app_wrong_sha_skipped_or_missing_check_rejected(self):
        for mutation in (lambda a: a.checks[0].update(app={"id": 6}),
                         lambda a: a.checks[0].update(head_sha=OLD),
                         lambda a: a.checks[0].update(conclusion="skipped"),
                         lambda a: a.checks.clear()):
            api = FakeGitHub()
            mutation(api)
            self.assertFalse(github.choose_candidate(api, 99, POLICY)["eligible"])

    def test_wrong_source_failed_and_unrecognized_ci_events_fail(self):
        for key, value in (("head_sha", OLD), ("event", "schedule"), ("conclusion", "cancelled"), ("path", "other.yml")):
            api = FakeGitHub()
            api.ci[key] = value
            self.assertFalse(github.choose_candidate(api, 99, POLICY)["eligible"])

    def test_spoofed_check_name_cannot_substitute_a_different_job_or_workflow(self):
        for mutation in (lambda a: a.job.update(run_id=999),
                         lambda a: a.job.update(name="pretend-browser"),
                         lambda a: a.job.update(check_run_url="https://api.github.com/repos/attacker/repo/check-runs/1"),
                         lambda a: a.ci.update(path=".github/workflows/pretend-tests.yml"),
                         lambda a: a.checks[0].update(details_url="https://attacker.example/run/50")):
            api = FakeGitHub()
            mutation(api)
            self.assertFalse(github.choose_candidate(api, 99, POLICY)["eligible"])

    def test_bundle_workflow_and_pr_are_bound(self):
        api = FakeGitHub()
        api.bundle_run["path"] = ".github/workflows/attack.yml"
        self.assertFalse(github.choose_candidate(api, 99, POLICY)["eligible"])
        api = FakeGitHub()
        api.bundle_run["pull_requests"][0]["number"] = 13
        with self.assertRaisesRegex(github.GitHubError, "BUNDLE_PR_MISMATCH"):
            github.choose_candidate(api, 99, POLICY)

    def test_successful_docs_only_bundle_run_without_artifact_is_a_clean_skip(self):
        api = FakeGitHub()
        api.artifact = None
        self.assertEqual(github.choose_candidate(api, 99, POLICY),
                         {"eligible": False, "reason": "NO_DEPLOYABLE_BUNDLE"})
        self.assertEqual(api.downloads, [])

    def test_artifact_envelope_source_run_and_digest_are_required(self):
        for mutation in (lambda a: a.artifact.update(expired=True),
                         lambda a: a.artifact.update(digest=None),
                         lambda a: a.artifact["workflow_run"].update(id=999),
                         lambda a: a.artifact["workflow_run"].update(head_sha=OLD),
                         lambda a: a.artifact["workflow_run"].update(head_repository_id=999)):
            api = FakeGitHub()
            mutation(api)
            with self.assertRaises(github.GitHubError):
                github.choose_candidate(api, 99, POLICY)

    def test_download_is_digest_checked_and_data_only(self):
        api = FakeGitHub()
        with tempfile.TemporaryDirectory() as temp:
            candidate = github.choose_candidate(api, 99, POLICY, Path(temp))
            self.assertEqual(Path(candidate["bundlePath"]).read_bytes(), b"untrusted data, never execute")
            self.assertEqual(candidate["bundleSha256"], hashlib.sha256(b"untrusted data, never execute").hexdigest())
            self.assertEqual(api.artifact_reads, 2)

    def test_artifact_replacement_or_concurrent_source_change_rejected(self):
        api = FakeGitHub()
        api.after_download = lambda: api.artifact.update(id=201)
        with tempfile.TemporaryDirectory() as temp, self.assertRaisesRegex(github.GitHubError, "ARTIFACT_CHANGED"):
            github.choose_candidate(api, 99, POLICY, Path(temp))
        api = FakeGitHub()
        api.after_download = lambda: api.pr["head"].update(sha=OLD)
        with tempfile.TemporaryDirectory() as temp:
            self.assertFalse(github.choose_candidate(api, 99, POLICY, Path(temp))["eligible"])

    def test_zip_traversal_extra_entries_and_symlinks_rejected(self):
        for name, link, extra in (("../bundle.tgz", False, False), ("bundle.tgz", False, True), ("bundle.tgz", True, False)):
            with tempfile.TemporaryDirectory() as temp:
                archive = Path(temp) / "artifact.zip"
                with zipfile.ZipFile(archive, "w") as payload:
                    info = zipfile.ZipInfo(name)
                    if link:
                        info.external_attr = 0o120777 << 16
                    payload.writestr(info, b"data")
                    if extra:
                        payload.writestr("server.py", b"arbitrary code")
                digest = "sha256:" + hashlib.sha256(archive.read_bytes()).hexdigest()
                with self.assertRaises(github.GitHubError):
                    github.extract_artifact(archive, Path(temp) / "bundle.tgz", digest)

    def test_policy_cannot_be_empty_or_non_github_app(self):
        for ruleset in ({}, {"rules": [{"type": "required_status_checks", "parameters": {"required_status_checks": [{"context": "browser", "integration_id": 1}]}}]}):
            with self.assertRaises(github.GitHubError):
                github.required_checks(ruleset)


class ReportingTests(unittest.TestCase):
    def receipt(self):
        return {"environment": "dev", "pr": 12, "sourceSha": SOURCE,
                "service": "jems-dev-pr-12", "url": "https://jems-dev-pr-12-example-ue.a.run.app",
                "bundleSha256": "c" * 64, "status": "deployed"}

    def test_report_creates_only_nonproduction_deployment_and_scoped_comment(self):
        api = FakeGitHub()
        result = github.report(api, self.receipt())
        self.assertEqual(result["production"], "not_deployed")
        self.assertFalse(api.mutations[0][2]["production_environment"])
        self.assertEqual(api.mutations[1][2]["state"], "success")
        self.assertIn("not production deployment", api.mutations[2][2]["body"])

    def test_own_bot_comment_updated_but_owner_comment_never_overwritten(self):
        api = FakeGitHub()
        api.comments = [{"id": 5, "user": {"login": "jzwyrzyk"}, "body": github.COMMENT_MARKER + " Owner note"},
                        {"id": 6, "user": {"login": "github-actions[bot]"}, "body": github.COMMENT_MARKER + " Old"}]
        github.report(api, self.receipt())
        self.assertTrue(api.mutations[-1][0].endswith("/comments/6"))
        self.assertEqual(api.mutations[-1][1], "PATCH")

    def test_stale_receipt_never_published(self):
        api = FakeGitHub()
        api.pr["state"] = "closed"
        with self.assertRaisesRegex(github.GitHubError, "SOURCE_CHANGED"):
            github.report(api, self.receipt())
        self.assertEqual(api.mutations, [])

    def test_arbitrary_url_prod_url_wrong_pr_and_unverified_receipt_rejected(self):
        for key, value in (("url", "https://attacker.example"),
                           ("url", "https://factory-gateway-ola734esta-ul.a.run.app"),
                           ("pr", 13), ("status", "planned")):
            api = FakeGitHub()
            receipt = self.receipt()
            receipt[key] = value
            with self.assertRaises(github.GitHubError):
                github.report(api, receipt)
            self.assertEqual(api.mutations, [])

    def test_inventory_uses_latest_status_and_never_labels_prod(self):
        api = FakeGitHub()
        api.deployments = [{"id": 3, "environment": "dev-pr-12", "sha": SOURCE, "production_environment": False,
                            "payload": {"jemsEnvironmentVersion": 1, "service": "jems-dev-pr-12"}},
                           {"id": 2, "environment": "production", "sha": SOURCE}]
        api.statuses = [{"id": 10, "state": "success", "environment_url": self.receipt()["url"]},
                        {"id": 11, "state": "inactive"}]
        data = github.inventory(api)
        self.assertEqual(len(data["environments"]), 1)
        self.assertEqual(data["environments"][0]["state"], "inactive")
        self.assertNotIn("url", data["environments"][0])
        self.assertEqual(data["production"]["status"], "not_observed")

    def test_directory_is_metadata_only_and_setup_unknown(self):
        api = FakeGitHub()
        github.directory(api, 8)
        text = api.mutations[0][2]["body"]
        self.assertIn("Not deployed", text)
        self.assertIn("not inferred from merges", text)
        self.assertIn("[Production website](https://jzwyrzyk.github.io/family-game-factory/)", text)

    def test_retire_only_verified_owned_dev_deployments(self):
        api = FakeGitHub()
        api.deployments = [{"id": 3, "environment": "dev-pr-12", "production_environment": False,
                            "payload": {"jemsEnvironmentVersion": 1, "service": "jems-dev-pr-12"}},
                           {"id": 4, "environment": "test", "production_environment": False,
                            "payload": {"jemsEnvironmentVersion": 1, "service": "jems-test"}},
                           {"id": 5, "environment": "production", "production_environment": True}]
        result = github.retire(api, {"status": "cleanup_verified", "deleted": [{"pr": 12, "service": "jems-dev-pr-12", "reason": "expired"}]})
        self.assertEqual(result["deploymentIds"], [3])
        self.assertEqual(len(api.mutations), 1)
        self.assertEqual(api.mutations[0][2]["state"], "inactive")

    def test_retire_refuses_test_and_unverified_receipts_before_mutation(self):
        for receipt in ({"status": "planned", "deleted": []},
                        {"status": "cleanup_verified", "deleted": [{"pr": 12, "service": "jems-test", "reason": "expired"}]}):
            api = FakeGitHub()
            with self.assertRaises(github.GitHubError):
                github.retire(api, receipt)
            self.assertEqual(api.mutations, [])

    def test_transport_rejects_foreign_api(self):
        for endpoint in ("https://example.com", "repos/attacker/repo/actions", github.PREFIX + "/../secrets"):
            with self.assertRaises(github.GitHubError):
                github.GitHub._endpoint(endpoint)

    def test_transport_allows_only_the_exact_fixed_repository_sha_compare(self):
        endpoint = f'{github.PREFIX}/compare/{SOURCE}...{OLD}'
        self.assertEqual(github.GitHub._endpoint(endpoint), endpoint)
        for suffix in (f'{SOURCE}..{OLD}', f'main...{OLD}', f'{SOURCE}...HEAD',
                       f'{SOURCE}...{OLD}/../secrets', f'{SOURCE}...{OLD}?page=1',
                       f'{SOURCE}...{OLD}#fragment'):
            with self.subTest(suffix=suffix), self.assertRaises(github.GitHubError):
                github.GitHub._endpoint(github.PREFIX + '/compare/' + suffix)


if __name__ == "__main__":
    unittest.main()
