import copy
import json
import unittest

from dev_contract import DevError, fingerprint, validate
from dev_provider_allowance import approved_inputs, verify_serving
from test_dev_stack import FakeCloud, fixture_manifest


class ProviderManifestTests(unittest.TestCase):
    def test_only_the_currently_serving_verified_configuration_can_fund_the_ledger(self):
        manifest = fixture_manifest()
        cloud = FakeCloud(manifest)
        verify_serving(manifest, cloud)
        gateway = cloud.services["jems-dev-gateway"]
        gateway["status"]["traffic"] = [{"percent": 100, "revisionName": "jems-dev-gateway-prior"}]
        with self.assertRaisesRegex(DevError, "serve all traffic"):
            verify_serving(manifest, cloud)
        gateway["status"]["traffic"][0]["revisionName"] = gateway["status"]["latestReadyRevisionName"]
        for entry in gateway["spec"]["template"]["spec"]["containers"][0]["env"]:
            if entry["name"] == "FACTORY_ACTIONS_APPROVED":
                entry["value"] = "true"
        with self.assertRaisesRegex(DevError, "config drift"):
            verify_serving(manifest, cloud)

    def test_requires_the_reviewed_isolated_source_and_provider_only_settings(self):
        values = json.dumps(fixture_manifest()).replace("fixture-jems-dev", "jems-jzw-dev")
        values = values.replace("1234567890123\"", "300049441641\"").replace("/1234567890123/", "/300049441641/").replace("us-east4", "us-east5")
        manifest = json.loads(values)
        manifest["coachEnvironment"]["FACTORY_NARRATION_APPROVED"] = "true"
        inputs = approved_inputs(validate(manifest, release=True), fingerprint(manifest))
        self.assertEqual(inputs["devAccess"]["syntheticFamilyId"], "dev-synthetic")
        self.assertEqual(inputs["providerEnv"]["FACTORY_ACTIONS_APPROVED"], "false")
        with self.assertRaises(DevError):
            approved_inputs(manifest, "0" * 64)
        for changes in ({"generationEnabled": True}, {"projectId": "family-game-factory-jzw"},
                        {"coachEnvironment": {"FACTORY_COACH_AUDIO_APPROVED": "true", "FACTORY_COACH_APPROVED": "true"}},
                        {"coachEnvironment": {}}):
            wrong = copy.deepcopy(manifest)
            wrong.update(changes)
            with self.assertRaises(DevError):
                approved_inputs(wrong, fingerprint(wrong))

        manifest["generationEnabled"] = True
        manifest["coachEnvironment"].update({"FACTORY_COACH_APPROVED": "true", "FACTORY_COACH_AUDIO_APPROVED": "true"})
        self.assertEqual(approved_inputs(manifest, fingerprint(manifest), "full-synthetic-ai")["capabilities"],
                         "full-synthetic-ai")
        with self.assertRaises(DevError):
            approved_inputs(manifest, fingerprint(manifest))
        for key in ("FACTORY_COACH_APPROVED", "FACTORY_COACH_AUDIO_APPROVED", "FACTORY_NARRATION_APPROVED"):
            partial = copy.deepcopy(manifest)
            partial["coachEnvironment"][key] = "false"
            with self.assertRaises(DevError):
                approved_inputs(partial, fingerprint(partial), "full-synthetic-ai")


if __name__ == "__main__":
    unittest.main()
