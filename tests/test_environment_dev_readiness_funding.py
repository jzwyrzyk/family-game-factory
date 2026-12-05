import copy
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/environments"))
import dev_experience as audit
import dev_readiness_funding as funding
from dev_readiness_identity import month_at
from test_environment_dev_journey_evidence import manifest
from test_environment_dev_workshop_evidence import NOW, iso


class FinanceReadbackTests(unittest.TestCase):
    def setUp(self):
        self.m = manifest()
        self.digest = audit.digest(self.m)
        self.pins = {"operator":"2"*40, "controller":"3"*40, "packet":{"generation":"41","sha256":"4"*64}}
        self.request = {"application":self.m["sourceSha"], "phase":"readback", **self.pins, "previous":{"generation":"51","sha256":"5"*64}}
        budget = self.m["budget"]
        self.proof = {"status":"DEV_PROVIDER_ALLOWANCE_VERIFIED", "capabilities":"full-synthetic-ai",
                      "manifestSha256":self.digest, "window":{"startsAt": NOW-10_000_000,
                      "expiresAt":budget["expiresAt"],"totalMicroUsd":budget["totalMicroUsd"]}, "month":month_at(NOW),
                      "allowance":50000, "used":3000,"reserved":1000,
                      "admittedMicroUsd":4000,"remainingMicroUsd":budget["totalMicroUsd"]-4000,"familyAllocationActive":False}
        self.record = {**self.request, "manifestSha256":self.digest, "runId":"73", "proof":self.proof}
        self.run = {"id":73,"actor": dict(funding.DISPATCHER),"head_sha":self.pins["controller"],"head_branch":"main",
                    "repository":{"id":1458033181,"full_name":funding.REPOSITORY},
                    "head_repository":{"id":1458033181,"full_name":funding.REPOSITORY},"event":"workflow_dispatch",
                    "run_attempt":1,"path":funding.WORKFLOW,"status":"completed","conclusion":"success",
                    "display_title":"DEV provider readback "+audit.digest(self.request), "updated_at":iso(-1_000)}
        self.review = {"state":"approved","user":{"id":funding.OWNER},"environments":[{"name":"jems-dev-runtime-update"}]}
        self.step = {"name":funding.STEP,"started_at":iso(-40_000),"completed_at":iso(-10_000),"status":"completed","conclusion":"success"}
        self.job = {"id":99,"run_id":73,"run_attempt":1,"head_sha":self.pins["controller"],"name":"provider","labels":["ubuntu-24.04"],
                    "runner_group_name":"GitHub Actions","status":"completed","conclusion":"success","steps":[self.step]}
        self.index = {"runs/73":self.run,"runs/73/approvals":[self.review],"runs/73/attempts/1/jobs?per_page=100":{"total_count":1,"jobs":[self.job]}}
        self.emit()

    def emit(self, at=-20_000):
        self.raw = json.dumps(self.record,sort_keys=True,separators=(",",":")).encode()
        self.ref = {"generation":"871","sha256":hashlib.sha256(self.raw).hexdigest()}
        self.log = (iso(at).replace("+00:00", "Z")+" "+json.dumps(self.ref,sort_keys=True)+"\n").encode()

    def get(self,path,limit):
        assert limit <= 8*1024*1024
        if path == "jobs/99/logs":
            return self.log
        return json.dumps(self.index[path]).encode()

    def read(self):
        return funding.verify(self.m,self.digest,NOW,self.raw,self.pins,self.get)

    def test_private_handoff_authenticated_by_public_owner_review_and_actual_logged_byte_digest(self):
        observed = self.read()
        self.assertEqual(observed["sha256"], self.ref["sha256"])
        self.assertEqual(observed["inspectedAt"],NOW-20_000)
        self.assertEqual(observed["readbackRunId"],73)
        self.assertEqual(observed["allowanceMicroUsd"],50000)

    def test_other_approval_job_or_step_cannot_authenticate_the_sealed_bytes(self):
        for target, key, value in ((self.review,"state","pending"),(self.review,"user",{"id":7}),
                                   (self.run,"display_title","DEV provider fund "+audit.digest(self.request)),
                                   (self.job,"runner_group_name","private"),(self.step,"conclusion","skipped"),
                                   (self.run,"head_sha","9"*40),(self.run,"run_attempt",2)):
            old=target[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                target[key]=value
                self.read()
            target[key]=old
        self.emit(at=-60_000)
        with self.assertRaises(ValueError):
            self.read()

    def test_uncorroborated_submitted_journal_and_different_funded_period_fail(self):
        original=copy.deepcopy(self.record)
        self.raw += b"\n"
        with self.assertRaisesRegex(ValueError, "Journal bytes"):
            self.read()
        for key, value in (("month","2000-01"),("capabilities","chat-read-aloud"),("used",60000),
                           ("status","DEV_PROVIDER_ALLOWANCE_PLAN"),("remainingMicroUsd",0),("manifestSha256","1"*64)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.record=copy.deepcopy(original)
                self.record["proof"][key]=value
                self.emit()
                self.read()
        self.record = original
        self.emit()
        self.log += self.log
        with self.assertRaises(ValueError):
            self.read()
