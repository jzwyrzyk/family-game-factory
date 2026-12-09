from dataclasses import asdict
import unittest

from test_environment_dev_workshop_evidence import ENTRY, NOW, PRODUCER, SOURCE, FixtureAPI, iso
import dev_operational_receipt as receipt

POLICY = receipt.Producer(**asdict(PRODUCER), actor_id=12, runner_id=13, runner_group_id=14)
MANIFEST, SERVING = "d" * 64, "e" * 64


def fixture():
    api = FixtureAPI()
    api.run.update(actor={"id": 12}, triggering_actor={"id": 12})
    api.job.update(runner_id=13, runner_group_id=14, labels=["self-hosted"])
    api.row.update(name="dev-operations-11-1", expires_at=iso(10_000_000))
    api.data = {"version": 1, "scope": receipt.SCOPE, "status": "verified", "sourceSha": SOURCE,
                "entrySha256": ENTRY, "manifestSha256": MANIFEST, "servingSha256": SERVING,
                "startedAt": NOW-35_000, "finishedAt": NOW-15_000}
    api.archive(name="operations.json")
    return api


def read(api, now=NOW):
    return receipt.authenticate(api, POLICY, 11, source=SOURCE, entry=ENTRY, manifest=MANIFEST, serving=SERVING, now=now)


class OperationsReceiptTests(unittest.TestCase):
    def test_limits_public_result_to_current_release_status_and_provenance(self):
        result = read(fixture())
        self.assertEqual(set(result), {"status", "sourceSha", "receiptSha256", "observedAt"})
        self.assertEqual((result["status"], result["sourceSha"], result["observedAt"]), ("verified", SOURCE, NOW-15_000))

    def test_rejects_substitution_and_additional_data(self):
        for target, key, value in [("run", "actor", {"id": 99}), ("run", "triggering_actor", {"id": 99}),
                                   ("job", "runner_id", 0), ("job", "runner_group_id", 99),
                                   ("job", "labels", ["unregistered"]), ("data", "status", "partial"),
                                   ("data", "manifestSha256", SERVING), ("data", "servingSha256", MANIFEST),
                                   ("data", "entrySha256", SERVING), ("data", "unexpected", "content")]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                api = fixture()
                getattr(api, target)[key] = value
                api.archive(name="operations.json")
                read(api)
        with self.assertRaises(ValueError):
            read(fixture(), NOW + receipt.FRESH_MS)
