import pathlib
import re
import sys
import unittest
import tempfile
from unittest.mock import patch

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"/"environments"))
import dev_android_evidence as android
import prepare_attended_workshop as prepare
from test_environment_dev_workshop_evidence import FixtureAPI, PRODUCER, SOURCE, ENTRY, NOW


class AndroidAPI(FixtureAPI):
    producer=android.Producer(PRODUCER.controller_sha, "2"*40, 12345, 8765)

    def __init__(self, run_id=11):
        super().__init__(run_id=run_id)
        p=self.producer
        self.run.update(path=p.workflow, actor={"id":356692244,"login":"jzwyrzyk"},
                        triggering_actor={"id":356692244,"login":"jzwyrzyk"})
        for field in ("head_repository","repository"):
            self.run[field].update(id=p.repository_id,full_name=p.repository)
        self.job.update(name=p.job,runner_id=p.runner_id,runner_group_id=p.runner_group_id,
                        runner_group_name="jems-dev-attended-device",labels=["self-hosted","jems-dev-android-tablet"])
        self.job["steps"][0]["name"]=p.probe_step
        self.row["workflow_run"].update(repository_id=p.repository_id,head_repository_id=p.repository_id)
        self.row["name"]=f"dev-android-workshop-{run_id}-1"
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
        for value in (android.JOB,android.STEP,android.WORKFLOW,"android-workshop.json","./controller/.github/actions/retain-workshop",
                      "labels: [self-hosted, jems-dev-android-tablet]","INSTALL_REVIEWED_PUBLIC_PROBE_SHA",'test "$(git -C probe rev-parse HEAD)" = "$REVIEWED_PUBLIC_PROBE_SHA"',"DEV_ANDROID_CONTROLLER_SHA","DEV_ANDROID_PROBE_SHA","DEV_ANDROID_DEVICE_SHA256","DEV_ANDROID_SYNTHETIC_PROFILE_SHA256","credential.helper="):
            self.assertIn(value,text)
        self.assertNotIn("id-token:",text);self.assertNotIn("pull_request:",text)
        self.assertEqual(re.findall(r"^\s*uses: (.+)$", text, re.M), ["./controller/.github/actions/retain-workshop"])
        self.assertNotIn("- uses:", text)
        self.assertIn("github.ref_protected", text)


    def test_pinned_private_checkout_permits_only_the_enrolled_workflows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp); probe=root/"probe"; probe.mkdir(); local=probe/"scripts/environments/prepare_attended_workshop.py"
            env={"GITHUB_WORKSPACE":tmp,"RUNNER_TEMP":tmp,"GITHUB_ENV":str(root/"env"),"GITHUB_SHA":"1"*40,
                 "GITHUB_WORKFLOW_SHA":"1"*40,"JEMS_WORKSHOP_CONTROLLER_SHA":"1"*40,"JEMS_WORKSHOP_PROBE_SHA":"2"*40,
                 "GITHUB_WORKFLOW_REF":prepare.REPOSITORY+"/.github/workflows/dev-android-workshop.yml@refs/heads/main",
                 "GITHUB_JOB":"android","GITHUB_REPOSITORY":prepare.REPOSITORY,"GITHUB_REPOSITORY_ID":"1475811670",
                 "GITHUB_REPOSITORY_OWNER_ID":"357047835","GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_ACTOR_ID":"356692244",
                 "GITHUB_ACTOR":"jzwyrzyk","GITHUB_TRIGGERING_ACTOR":"jzwyrzyk","GITHUB_RUN_ATTEMPT":"1",
                 "RUNNER_ENVIRONMENT":"self-hosted","GITHUB_REF":"refs/heads/main","GITHUB_REF_PROTECTED":"true",
                 "SOURCE_READ_TOKEN":"synthetic"}
            def fake_git(args, **kwargs):
                if "fetch" in args:
                    self.assertIn("https://github.com/"+prepare.REPOSITORY+".git",args)
                    self.assertEqual(kwargs["env"]["SOURCE_READ_TOKEN"],"synthetic")
                else:self.assertNotIn("SOURCE_READ_TOKEN",kwargs["env"])
                return (("2"*40 if kwargs["cwd"]==probe else "1"*40) if "rev-parse" in args else "").encode()
            with patch.object(prepare,"__file__",str(local)),patch.object(prepare.subprocess,"check_output",side_effect=fake_git) as git:
                for key,value in (("GITHUB_JOB","workshop"),("GITHUB_REF_PROTECTED","false"),("GITHUB_ACTOR_ID","1"),
                                  ("JEMS_WORKSHOP_CONTROLLER_SHA","3"*40),("GITHUB_RUN_ATTEMPT","2")):
                    with self.subTest(key=key),self.assertRaises(ValueError):
                        prepare.run({**env,key:value})
                git.assert_not_called()
                prepare.run(env)
                self.assertEqual((root/"env").read_text(),"JEMS_CREATED_CONTROLLER=1\n")
                with self.assertRaises(FileExistsError):
                    prepare.run(env)
