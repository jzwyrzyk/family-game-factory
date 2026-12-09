"""Credential-free regression for explicit synthetic premium DEV rendering."""
import copy
from datetime import date
from pathlib import Path
import sys
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "deployment"))
from dev_config import premium_reservation, render
from dev_contract import DevError


def fixture():
    now = int(time.time() * 1000)
    expiry = now + 30 * 86400000
    application, worker = "a" * 40, "b" * 40
    privacy = {"mode": "jems-dev-adult-synthetic-standard-retention-v1",
        "projectId": "jems-jzw-dev", "projectNumber": "300049441641",
        "familyId": "dev-synthetic", "workspace": "dev-synthetic",
        "applicationSha": application, "workerSha": worker,
        "startsAtUtcMs": now, "expiresAtUtcMs": expiry,
        "adultOnly": True, "syntheticDataOnly": True,
        "standardRetentionAcknowledged": True}
    today = date.today().isoformat()
    stages = {}
    for name in ("planning", "construction", "review", "repair"):
        coding = name in ("construction", "repair")
        stages[name] = {"model": "gpt-6.2-astra" if coding else "gpt-6.2-sol",
            "reasoningEffort": "high", "maxInputTokens": 64000,
            "maxOutputTokens": 24000 if coding else 6000,
            "inputUsdPerMillion": 8 if coding else 2,
            "outputUsdPerMillion": 40 if coding else 10,
            "priceReviewedOn": today, "providerAccessReviewedOn": today,
            "lowDetailImageTokens": 4096, "zdrApproved": False}
    approval = {"version": "adult-astra-high-v1", "enabled": True,
        "approvalId": "offline-synthetic-fixture", "maxRepairAttempts": 1,
        "stages": stages, "syntheticDevPrivacy": privacy}
    manifest = {"environment": "development", "projectId": "jems-jzw-dev",
        "projectNumber": "300049441641", "region": "us-east5",
        "sourceSha": application, "generationEnabled": True,
        "worker": {"sha": worker,
            "repository": "family-game-factory-lab/family-game-factory-worker-dev",
            "repositoryId": "1476797549", "ownerId": "357047835",
            "workflow": "factory-private-dev.yml", "githubAppId": "1",
            "githubInstallationId": "2"},
        "budget": {"totalMicroUsd": 25_000_000, "maxJobMicroUsd": 1,
            "maxCoachTurnMicroUsd": 100_000, "expiresAt": expiry},
        "allowedAdults": [{"subject": "accounts.google.com:123456789",
            "email": "synthetic@example.invalid", "operatorConfirmedAdult": True}],
        "iap": {}, "secretVersions": {"gateway-config": None},
        "coachEnvironment": {"FACTORY_PREMIUM_BUILDER_APPROVED": "true"}}
    return manifest, approval


class SyntheticPremiumRendererTests(unittest.TestCase):
    def test_explicit_synthetic_plan_and_exact_render(self):
        manifest, approval = fixture()
        self.assertEqual(premium_reservation(approval), 3_696_000)
        gateway = render(manifest, approval=approval)["gateway-config"]
        self.assertEqual(gateway["premiumApproval"], approval)
        self.assertEqual(gateway["premiumWorkerApprovedSha"], manifest["worker"]["sha"])
        self.assertEqual(gateway["premiumMaxJobMicroUsd"], 5_000_000)
        self.assertEqual(gateway["maxJobMicroUsd"], 1)
        self.assertEqual(gateway["approval"]["model"], "gpt-6.2-sol")

    def test_legacy_zdr_path_is_unchanged_and_cannot_accept_false(self):
        _, approval = fixture()
        del approval["syntheticDevPrivacy"]
        with self.assertRaises(DevError):
            premium_reservation(approval)
        for stage in approval["stages"].values():
            stage["zdrApproved"] = True
        self.assertEqual(premium_reservation(approval), 3_696_000)

    def test_synthetic_declaration_rejects_mixed_zdr_or_model_downgrade(self):
        _, approval = fixture()
        for key, value in (("zdrApproved", True), ("model", "gpt-5.4-mini"),
                           ("reasoningEffort", "low")):
            with self.subTest(key=key):
                bad = copy.deepcopy(approval)
                bad["stages"]["construction"][key] = value
                with self.assertRaises(DevError):
                    premium_reservation(bad)

    def test_exact_privacy_fields_and_window(self):
        _, approval = fixture()
        for key, value in (("adultOnly", False), ("syntheticDataOnly", False),
                           ("standardRetentionAcknowledged", False),
                           ("projectId", "jems-jzw-nonprod"),
                           ("workspace", "other"), ("applicationSha", "main"),
                           ("expiresAtUtcMs", 1), ("unknown", True)):
            with self.subTest(key=key):
                bad = copy.deepcopy(approval)
                bad["syntheticDevPrivacy"][key] = value
                with self.assertRaises(DevError):
                    premium_reservation(bad)
        bad = copy.deepcopy(approval)
        bad["syntheticDevPrivacy"]["startsAtUtcMs"] -= 31 * 86400000
        bad["syntheticDevPrivacy"]["expiresAtUtcMs"] -= 31 * 86400000
        with self.assertRaises(DevError):
            premium_reservation(bad)

    def test_manifest_scope_and_source_binding_are_fail_closed(self):
        manifest, approval = fixture()
        for key, value in (("sourceSha", "c" * 40), ("environment", "production"),
                           ("region", "us-west1"), ("generationEnabled", False),
                           ("familyCoach", {})):
            with self.subTest(key=key):
                bad = copy.deepcopy(manifest)
                bad[key] = value
                with self.assertRaises(DevError):
                    render(bad, approval=approval)
        for key, value in (("sha", "c" * 40), ("ownerId", "999"),
                           ("workflow", "arbitrary.yml")):
            with self.subTest(worker=key):
                bad = copy.deepcopy(manifest)
                bad["worker"][key] = value
                with self.assertRaises(DevError):
                    render(bad, approval=approval)
        for key, value in (("expiresAt", manifest["budget"]["expiresAt"] + 1),
                           ("maxJobMicroUsd", 2), ("totalMicroUsd", 25_000_001),
                           ("totalMicroUsd", 3_000_000)):
            with self.subTest(budget=key, value=value):
                bad = copy.deepcopy(manifest)
                bad["budget"][key] = value
                with self.assertRaises(DevError):
                    render(bad, approval=approval)


if __name__ == "__main__":
    unittest.main()
