import copy
from datetime import datetime, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/environments"))
import dev_studio_evidence as studio
import test_environment_dev_readiness_evidence as baseline


class StudioTests(unittest.TestCase):
    def setUp(self):
        setup = baseline.ReadinessTests()
        setup.setUp()
        self.before = setup.api.data
        self.after = copy.deepcopy(self.before)
        self.start = self.before["finishedAt"] + 100
        self.end = self.start + 8000
        self.after.update(startedAt=self.end + 100, finishedAt=self.end + 200)
        self.browser = {"steps":list(studio.STEPS), "turns":2, "startedAt":self.start, "finishedAt":self.end,
                        "workerJob":"synthetic-opaque-job", "workerAttempt":0}
        stamp = datetime.fromtimestamp((self.start+1000)/1000, timezone.utc).isoformat()
        repo = {"id":1476797549,"full_name":studio.identity.WORKER,"private":True}
        self.run = {"id":91, "head_sha":self.before["release"]["workerSha"], "run_attempt":1,
                    "repository":repo, "head_repository":repo, "event":"workflow_dispatch", "head_branch":"main",
                    "path":".github/workflows/factory-private-dev.yml", "status":"completed", "conclusion":"success",
                    "display_title":"Private DEV job synthetic-opaque-job / 0", "created_at":stamp}
        self.jobs = [{"name":s, "status":"completed", "conclusion":"success", "head_sha":self.run["head_sha"],
                      "run_id":91, "run_attempt":1} for s in ["generate","prepare","test","review","cleanup"]]
        for index, step in ((0, "Generate synthetic DEV game; never execute model source here"),
                            (3, "Review source-bound captured play; never execute game source")):
            self.jobs[index]["steps"] = [{"name":step, "status":"completed", "conclusion":"success"}]
        self.jobs[2].update(runner_group_name="jems-dev-isolated", runner_id=87,
                            steps=[{"name":"Execute generated source only in networkless gVisor","conclusion":"success"}])

    def get(self, path):
        if "/workflows/" in path:
            return {"total_count":1,"workflow_runs":[self.run]}
        if path.endswith("/attempts/1/jobs?per_page=100"):
            return {"total_count":len(self.jobs), "jobs":self.jobs}
        self.assertEqual(path,studio.WORKER+"/runs/91")
        return self.run

    def capture(self):
        return studio.capture(self.before,self.after,self.browser,baseline.PROBE,self.get)

    def test_funded_release_and_original_worker_are_bound_to_one_ui_cell(self):
        report=self.capture()
        self.assertNotIn("workerJob",report)
        self.assertNotIn(self.browser["workerJob"],str(report))
        self.assertEqual(studio.CELL["proof"],"live-studio-ui")
        self.assertEqual(report["workerRunId"],91)
        self.assertEqual(report["steps"],studio.STEPS)
        self.assertFalse(report["authorizesMutation"])
        actions=baseline.Actions(report)
        producer=studio.Producer(baseline.PRIVATE.controller_sha,baseline.PROBE,123,234)
        actions.job["steps"][0]["name"]=producer.probe_step
        actions.row["name"]="dev-household-studio-11-1"
        actions.archive("studio.json")
        step=actions.job["steps"][0]
        step["started_at"]=datetime.fromtimestamp((self.start-1000)/1000,timezone.utc).isoformat()
        step["completed_at"]=datetime.fromtimestamp((self.end+1000)/1000,timezone.utc).isoformat()
        result=studio.authenticate(actions,producer,11,release=report["release"],entry=report["entrySha256"],
            settings=report["workerSettingsSha256"],sandbox=report["sandboxBuild"],get=self.get,now=baseline.NOW)
        self.assertEqual(result["requirement"],"child-led-create-to-keep")

    def test_rejects_extra_data_incomplete_observation_and_foreign_pins(self):
        for field,value in (("turns",1),("steps",studio.STEPS[:-1]),("authorizesMutation",True),
                            ("transcript","unexpected"),("sourceSha","f"*40),("workerRunId",False)):
            report=self.capture()
            report[field]=value
            with self.subTest(field=field), self.assertRaises(ValueError):
                studio.validate_for_retention(report,baseline.PROBE)
        self.after["entrySha256"]="0"*64
        with self.assertRaises(ValueError):
            self.capture()

    def test_substituted_or_failed_worker_cannot_create_receipt(self):
        for field,value in (("head_sha","a"*40),("run_attempt",2),("path",".github/workflows/other.yml"),
                            ("conclusion","failure"),("display_title","Private DEV job wrong / 1")):
            with self.subTest(field=field),patch.dict(self.run, {field:value}),self.assertRaises(ValueError):
                self.capture()
        for change in ({"runner_group_name":"other"},{"steps":[]},{"conclusion":"skipped"}):
            with self.subTest(change=change),patch.dict(self.jobs[2],change),self.assertRaises(ValueError):
                self.capture()

    def test_score_and_quality_cannot_be_inferred_from_an_old_receipt_or_skipped_review(self):
        report = self.capture()
        self.assertEqual(report["version"], 2)
        with self.assertRaises(ValueError):
            studio.validate_for_retention({**report, "steps":studio.ORIGINAL_STEPS}, baseline.PROBE)
        studio.validate_for_retention({**report, "version":1, "steps":studio.ORIGINAL_STEPS}, baseline.PROBE)
        for change in ({"conclusion":"skipped"}, {"steps":[]}, {"steps":[self.jobs[3]["steps"][0]] * 2}):
            with self.subTest(change=change), patch.dict(self.jobs[3], change), self.assertRaises(ValueError):
                self.capture()

    def test_two_job_receipt_authenticates_distinct_original_worker_runs_and_rejects_substitutions(self):
        boundary = self.start + 4000
        other = {**self.run, "id":92, "display_title":"Private DEV job synthetic-repair / 2",
                 "created_at":datetime.fromtimestamp((boundary + 1000)/1000, timezone.utc).isoformat()}
        jobs = [{**job, "run_id":92} for job in self.jobs]
        def get(path):
            if "/workflows/" in path:
                return {"total_count":2, "workflow_runs":[self.run, other]}
            if path.endswith("/runs/92"):
                return other
            if "/runs/92/attempts/1/jobs" in path:
                return {"jobs":jobs, "total_count":len(jobs)}
            return self.get(path)
        browser = {**self.browser, "steps":studio.REPAIR_STEPS, "repairJob":"synthetic-repair", "repairWorkerAttempt":2, "repairStartedAt":boundary}
        def capture():
            return studio.capture(self.before, self.after, browser, baseline.PROBE, get, include_repair=True)
        report = capture()
        self.assertEqual((report["version"],report["workerRunId"],report["repairWorkerRunId"]), (3,91,92))
        self.assertNotIn("synthetic-repair", str(report))
        with self.assertRaises(ValueError):
            studio.capture(self.before,self.after,browser,baseline.PROBE,get)
        for field, value in (("repairJobSha256",report["jobSha256"]), ("repairWorkerRunId",91), ("repairWorkerAttempt",True), ("workerAttempt",3),
                             ("repairStartedAt",report["finishedAt"]), ("steps",studio.STEPS)):
            with self.subTest(field=field), patch.dict(report,{field:value}), self.assertRaises(ValueError):
                studio.validate_for_retention(report,baseline.PROBE)
        with patch.dict(other,{"created_at":self.run["created_at"]}), self.assertRaises(ValueError):
            capture()
        actions = baseline.Actions(report)
        producer = studio.Producer(baseline.PRIVATE.controller_sha, baseline.PROBE, 123, 234)
        step = actions.job["steps"][0]
        step.update(name=producer.probe_step,
                    started_at=datetime.fromtimestamp((self.start-1000)/1000,timezone.utc).isoformat(),
                    completed_at=datetime.fromtimestamp((self.end+1000)/1000,timezone.utc).isoformat())
        actions.row["name"] = "dev-household-studio-11-1"
        actions.archive("studio.json")
        def authenticate():
            return studio.authenticate(actions,producer,11,release=report["release"],entry=report["entrySha256"],
                settings=report["workerSettingsSha256"],sandbox=report["sandboxBuild"],get=get,now=baseline.NOW)
        result = authenticate()
        self.assertEqual((result["workerAttempt"],result["repair"]["repairWorkerRunId"],result["repair"]["repairWorkerAttempt"]),
                         (0,92,2))
        with patch.dict(other, {"display_title":"Private DEV job synthetic-repair / 1"}), self.assertRaises(ValueError):
            authenticate()
        with patch.dict(browser, {"repairWorkerAttempt":1}), self.assertRaises(ValueError):
            capture()
        with patch.dict(jobs[3],{"conclusion":"skipped"}),self.assertRaises(ValueError):
            authenticate()

    def test_selects_exact_ready_attempt_among_worker_dispatches_and_rejects_duplicates(self):
        earlier = {**self.run, "id":87, "display_title":"Private DEV job synthetic-opaque-job / 0"}
        final = {**self.run, "display_title":"Private DEV job synthetic-opaque-job / 1"}
        rows = [earlier, final]
        def get(path):
            if "/workflows/" in path:
                return {"total_count":len(rows), "workflow_runs":rows}
            if path.endswith("/runs/91"):
                return final
            return self.get(path)
        def capture():
            return studio.capture(self.before,self.after,{**self.browser, "workerAttempt":1},baseline.PROBE,get)
        self.assertEqual(capture()["workerRunId"],91)
        rows.append({**final, "id":93})
        with self.assertRaises(ValueError):
            capture()

    def test_generation_can_skip_the_separate_worker_rehearsal(self):
        rehearsal = dict(self.jobs[0], name="rehearsal", conclusion="skipped")
        self.jobs.insert(0, rehearsal)
        self.assertEqual(self.capture()["workerRunId"], self.run["id"])
        for change in ({"conclusion": "success"}, {"conclusion": "failure"}, {"status": "queued"},
                       {"run_attempt": 2}, {"head_sha": "f" * 40}, {"name": "unrelated"}, {"name": "test"}):
            with self.subTest(change=change), patch.dict(rehearsal, change), self.assertRaises(ValueError):
                self.capture()


if __name__=="__main__":
    unittest.main()
