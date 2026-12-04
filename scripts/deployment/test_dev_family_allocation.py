import json
import unittest
from unittest.mock import Mock
import dev_contract as contract
import dev_release as release
from dev_family_allocation import allocation_input
from test_dev_stack import fixture_manifest


def fixture():
    s = json.dumps(fixture_manifest()).replace("fixture-jems-dev", "jems-jzw-dev").replace("1234567890123", "300049441641").replace("us-east4", "us-east5")
    m = json.loads(s)
    settings = {k:"true" for k in ("APPROVED","PRIVACY_APPROVED","SAFEGUARDS_APPROVED","ZDR_VERIFIED","PRIVATE_EXECUTION_APPROVED")}
    settings.update({"MODEL":"fixture", "INPUT_CHARS":"16000", "OUTPUT_TOKENS":"800", "INPUT_PRICE":"1", "OUTPUT_PRICE":"10", "PRICES_REVIEWED":"2026-12-01T00:00:00Z"})
    m["coachEnvironment"] = {"FACTORY_COACH_"+k:v for k,v in settings.items()}
    terms = {**m["coachEnvironment"], "FACTORY_COACH_MAX_MICRO_USD":str(m["budget"]["maxCoachTurnMicroUsd"])}
    m["familyCoach"] = {"policySha256":"a"*64, "termsSha256":contract.fingerprint(terms), "ownerApprovalSha256":"b"*64,
                        "maxMicroUsd":m["budget"]["maxCoachTurnMicroUsd"], "expiresAt":m["budget"]["expiresAt"], "month":"2029-12",
                        "familyId":"55c8f3a5-93ab-45ce-8fbb-50dacbdda464"}
    return contract.validate(m, release=True)


class FamilyAllocationTest(unittest.TestCase):
    def test_reviewed_terms_and_invoker_are_exact_and_provider_receipt_is_separate(self):
        m = fixture()
        terms = m["familyCoach"]
        env = release.environment(m, "coach")
        self.assertEqual(env["JEMS_DEV_FAMILY_COACH_POLICY_SHA256"], terms["policySha256"])
        self.assertNotIn("JEMS_DEV_FAMILY_COACH_POLICY_SHA256", release.environment(m, "gateway"))
        allocation, household = allocation_input(m, contract.fingerprint(m), "chat-read-aloud", terms["maxMicroUsd"])
        self.assertEqual(allocation["familyId"], terms["familyId"])
        self.assertEqual(household["month"], terms["month"])
        with self.assertRaises(contract.DevError):
            allocation_input(m, "a"*64, "chat-read-aloud", terms["maxMicroUsd"])
        original = {"serviceAccount:"+contract.account(m,"gateway")}
        additional = "serviceAccount:jems-dev-family-gateway@jems-jzw-dev.iam.gserviceaccount.com"
        cloud = Mock()
        def policy(members):
            cloud.run.return_value = {"bindings":[{"role":"roles/run.invoker","members":list(members)}]}
        policy(original)
        with self.assertRaises(contract.DevError):
            release.verify_access(m, cloud, "coach")
        policy(original | {additional})
        release.verify_access(m, cloud, "coach")
        self.assertFalse(any(additional in row for row in release.first_deploy_commands(m,"coach")[1:]))
        with self.assertRaises(contract.DevError):
            release.verify_access({k:v for k,v in m.items() if k!="familyCoach"}, cloud, "coach")
        m["coachEnvironment"]["FACTORY_COACH_MODEL"] = "other"
        with self.assertRaises(contract.DevError):
            contract.validate(m, release=True)

    def test_generation_transfer_pins_the_reviewed_private_installation_and_sandbox(self):
        m = fixture()
        m["familyCoach"].update(includeGeneration=True, sandboxSourceSha="d" * 40)
        m["generationEnabled"] = True
        m["worker"].update(repository="family-game-factory-lab/family-game-factory-worker-dev",
                           repositoryId="1476797549", ownerId="357047835")
        m["coachEnvironment"].update(FACTORY_COACH_AUDIO_APPROVED="true", FACTORY_NARRATION_APPROVED="true")
        contract.validate(m, release=True)
        _, source = allocation_input(m, contract.fingerprint(m), "full-synthetic-ai", m["familyCoach"]["maxMicroUsd"])
        self.assertEqual(source["familyGeneration"], {
            "workerSha": m["worker"]["sha"], "sandboxSourceSha": m["familyCoach"]["sandboxSourceSha"],
            "sandboxImage": m["images"]["sandbox"], "githubAppId": str(m["worker"]["githubAppId"]),
            "githubInstallationId": str(m["worker"]["githubInstallationId"]), "maxJobMicroUsd": m["budget"]["maxJobMicroUsd"]})
        for group, key, invalid in (("familyCoach", "sandboxSourceSha", "unknown"), ("worker", "repositoryId", "12345"),
                                    ("images", "sandbox", "sandbox:latest")):
            stale = json.loads(json.dumps(m))
            stale[group][key] = invalid
            with self.assertRaises(contract.DevError):
                contract.validate(stale, release=True)
        with self.assertRaises(contract.DevError):
            allocation_input(m, contract.fingerprint(m), "chat-read-aloud", m["familyCoach"]["maxMicroUsd"])
