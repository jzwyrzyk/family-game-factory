import pathlib
import re
import sys
import unittest

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"/"environments"))
import dev_android_evidence as android
from test_environment_dev_workshop_evidence import FixtureAPI, PRODUCER, SOURCE, ENTRY, NOW


class AndroidAPI(FixtureAPI):
    producer=android.Producer(PRODUCER.controller_sha, "2"*40, 12345, 8765)

    def __init__(self):
        super().__init__()
        p=self.producer
        self.run.update(path=p.workflow, actor={"id":356692244,"login":"jzwyrzyk"},
                        triggering_actor={"id":356692244,"login":"jzwyrzyk"})
        for field in ("head_repository","repository"):
            self.run[field].update(id=p.repository_id,full_name=p.repository)
        self.job.update(name=p.job,runner_id=p.runner_id,runner_group_id=p.runner_group_id,
                        runner_group_name="jems-dev-attended-device",labels=["self-hosted","jems-dev-android-tablet"])
        self.job["steps"][0]["name"]=p.probe_step
        self.row["workflow_run"].update(repository_id=p.repository_id,head_repository_id=p.repository_id)
        self.row["name"]="dev-android-workshop-11-1"
        self.data.update(scope=android.SCOPE,probeSha=p.probe_sha,androidApi=34,chromeVersion="148.0.7777.10",steps=list(android.STEPS))
        self.archive("android-workshop.json")

    def request(self,path):
        return super().request(path.replace(self.producer.repository,"example/private-dev"))

    def pages(self,path,key):
        return super().pages(path.replace(self.producer.repository,"example/private-dev"),key)

    def read(self):
        return android.authenticate_android(self,self.producer,11,application_sha=SOURCE,current_entry_sha256=ENTRY,now=NOW)


class AndroidWorkshopIntakeTests(unittest.TestCase):
    def test_authenticated_transport_binds_exact_native_runner_and_returns_partial_steps(self):
        result=AndroidAPI().read()
        self.assertEqual(result["verifiedSteps"],android.STEPS)
        self.assertFalse(result["functionalAcceptanceVerified"])
        self.assertFalse(result["authorizesMutation"])

    def test_wrong_actor_runner_container_or_unsigned_local_report_cannot_supply_physical_observation(self):
        changes=[("run","triggering_actor",{"id":111,"login":"jzwyrzyk"}),("job","runner_id",17),
                 ("job","runner_group_id",17),("job","labels",["ubuntu-24.04"]),
                 ("row","name","dev-workshop-11-1"),("run","path",PRODUCER.workflow),
                 ("run","run_attempt",2)]
        for kind,key,value in changes:
            with self.subTest(kind=kind,key=key),self.assertRaises(ValueError):
                api=AndroidAPI(); getattr(api,kind)[key]=value; api.read()
        for key,value in (("scope","loopback-workshop-fixture"),("steps",android.STEPS[:-1]),
                          ("completeUatPassed",True),("probeSha","f"*40),("sourceSha","f"*40),("beforeSha256","0"*64),
                          ("androidApi",0),("screenshot","unknown")):
            with self.subTest(field=key),self.assertRaises(ValueError):
                api=AndroidAPI();api.data[key]=value;api.archive("android-workshop.json");api.read()
        with self.assertRaises(ValueError):
            api=AndroidAPI();api.archive("workshop.json");api.read()

    def test_control_template_matches_verifier_and_has_no_cloud_or_dispatch_authority(self):
        text=(pathlib.Path(__file__).resolve().parents[1]/"scripts/environments/templates/dev-android-workshop.yml").read_text()
        for value in (android.JOB,android.STEP,android.WORKFLOW,"dev-android-workshop-","android-workshop.json",
                      "labels: [self-hosted, jems-dev-android-tablet]","INSTALL_REVIEWED_PUBLIC_PROBE_SHA",'ref: ${{ env.REVIEWED_PUBLIC_PROBE_SHA }}',"DEV_ANDROID_CONTROLLER_SHA","DEV_ANDROID_PROBE_SHA","DEV_ANDROID_DEVICE_SHA256","persist-credentials: false"):
            self.assertIn(value,text)
        self.assertNotIn("id-token:",text);self.assertNotIn("pull_request:",text)
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{40}",sha) for sha in re.findall(r"uses: [^@]+@(\S+)",text)))
