import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("dev_experience", ROOT / "scripts/environments/dev_experience.py")
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)
NOW = 1_796_250_000_000


def identity():
    return {"sourceSha": "a" * 40, "frontendSha256": "b" * 64,
            "deploymentManifestSha256": "c" * 64, "householdConfigurationSha256": "d" * 64,
            "familyReleaseIdentitySha256": "e" * 64, "workerSha": "f" * 40,
            "sandboxSha256": "1" * 64, "allowanceExpiresAt": NOW + 3_600_000}


def records(current=None):
    current = current or identity()
    result = []
    for row in audit.catalog()["requirements"]:
        for proof in row["proofs"]:
            result.append({"requirement": row["id"], "proof": proof, "result": "success",
                           "releaseIdentitySha256": audit.validate_identity(current), "observedAt": NOW,
                           "receipt": {"runId": 123, "runAttempt": 1, "artifactId": 456, "archiveSha256": "2" * 64}})
    return result


class DevExperienceAuditTests(unittest.TestCase):
    def test_all_critical_intent_families_remain_in_the_catalogue(self):
        rows = {r["id"]: r for r in audit.catalog()["requirements"]}
        self.assertEqual(set(rows), {
            "access-and-profile-isolation", "current-paid-capabilities", "child-led-create-to-keep",
            "intent-faithful-edit-and-repair", "conversation-and-job-continuity", "waiting-and-ready-handoff",
            "navigation-and-safe-exits", "dictation-draft-and-send", "read-aloud-and-cancellation",
            "learning-settings-and-evidence", "practice-and-early-local-activities", "original-art-drafts-and-keep",
            "capacity-and-recovery", "art-in-generated-games", "rewards-pals-and-return", "parent-controls-and-help",
            "bounded-operations-and-recovery", "early-parent-guided-ai", "native-art-copy-portability",
            "fresh-device-whole-experience", "independent-artwork-recovery", "consent-revocation-and-late-work",
            "family-lifecycle-and-support", "public-domain-and-migration",
        })
        self.assertIn("live-studio-ui", rows["child-led-create-to-keep"]["proofs"])
        self.assertIn("observed-coaching-quality", rows["child-led-create-to-keep"]["proofs"])
        self.assertIn("live-studio-ui", rows["art-in-generated-games"]["proofs"])
        self.assertIn("native-copy-webkit", rows["native-art-copy-portability"]["proofs"])
        self.assertIn("physical-ipad-safari", rows["dictation-draft-and-send"]["proofs"])
        self.assertEqual(rows["early-parent-guided-ai"]["surface"], "private-family-dev")

    def test_no_evidence_never_means_no_required_journeys(self):
        report = audit.assess(now=NOW)
        self.assertEqual(report["requiredJourneys"], 22)
        self.assertEqual(len(report["gaps"]), report["requiredProofs"])
        self.assertFalse(report["reportedCoverageComplete"])
        self.assertFalse(report["functionalAcceptanceVerified"])
        self.assertFalse(report["authorizesMutation"])

    def test_even_fully_reported_success_never_authenticates_or_authorizes(self):
        report = audit.assess(identity(), records(), now=NOW)
        self.assertTrue(report["reportedCoverageComplete"])
        self.assertEqual(report["status"], "EVIDENCE_REPORTED_NOT_AUTHENTICATED")
        self.assertEqual(report["blockers"], ["authenticated-receipt-adapter-required"])
        self.assertFalse(report["functionalAcceptanceVerified"])
        self.assertFalse(report["authorizesMutation"])

    def test_external_release_has_additional_requirements_without_activating_it(self):
        report = audit.assess(now=NOW, include_external=True)
        self.assertEqual(report["requiredJourneys"], 24)
        self.assertTrue(any(r["surface"] == "external-family-release" for r in report["gaps"]))
        self.assertFalse(report["authorizesMutation"])

    def test_every_tuple_change_invalidates_previous_claims(self):
        original = records()
        for field in audit.IDENTITY_FIELDS:
            changed = identity()
            changed[field] = NOW + 7_200_000 if field == "allowanceExpiresAt" else "9" * len(changed[field])
            with self.subTest(field=field):
                report = audit.assess(changed, original, now=NOW)
                self.assertFalse(report["reportedCoverageComplete"])
                self.assertTrue(all(g["reason"] == "different-release-identity" for g in report["gaps"]))

    def test_partial_chat_and_narration_cannot_cover_generation_or_artwork(self):
        subset = [r for r in records() if r["requirement"] in {"read-aloud-and-cancellation", "current-paid-capabilities"}]
        gaps = {g["requirement"] for g in audit.assess(identity(), subset, now=NOW)["gaps"]}
        self.assertTrue({"child-led-create-to-keep", "dictation-draft-and-send", "art-in-generated-games",
                         "early-parent-guided-ai", "native-art-copy-portability"}.issubset(gaps))

    def test_failed_skipped_unsupported_unknown_cancelled_are_never_complete(self):
        for result in audit.RESULTS - {"success"}:
            rows = records()
            row = next(r for r in rows if r["proof"] == "native-copy-webkit")
            row["result"] = result
            with self.subTest(result=result):
                report = audit.assess(identity(), rows, now=NOW)
                self.assertFalse(report["reportedCoverageComplete"])
                self.assertEqual(report["gaps"][0]["reason"], "reported-" + result)

    def test_fixture_api_or_viewport_labels_cannot_replace_declared_required_kind(self):
        for proof in ("fixture", "api-build-keep", "viewport-tablet"):
            rows = records()
            rows[0]["proof"] = proof
            with self.subTest(proof=proof), self.assertRaises(audit.AuditError):
                audit.assess(identity(), rows, now=NOW)
        # This tests labels only. Relabelled artifacts still require independent
        # authentication; even every declared success above never grants a pass.

    def test_missing_current_identity_and_private_family_surface_are_explicit(self):
        report = audit.assess(None, records(), now=NOW)
        self.assertIn("current-release-identity-required", report["blockers"])
        current = identity()
        current["familyReleaseIdentitySha256"] = None
        report = audit.assess(current, records(current), now=NOW)
        self.assertIn("private-family-surface-unqualified", report["blockers"])
        self.assertTrue(report["gaps"])
        self.assertTrue(all(g["surface"] == "private-family-dev" for g in report["gaps"]))

    def test_expired_allowance_and_stale_or_future_observations_block_completion(self):
        current = identity()
        current["allowanceExpiresAt"] = NOW
        self.assertIn("reviewed-paid-allowance-expired", audit.assess(current, records(current), now=NOW)["blockers"])
        rows = records()
        readiness = next(r for r in rows if r["proof"] == "current-readiness")
        readiness["observedAt"] = NOW - 300_001
        self.assertEqual(audit.assess(identity(), rows, now=NOW)["gaps"][0]["reason"], "stale-current-readiness")
        readiness["observedAt"] = NOW + 1
        self.assertEqual(audit.assess(identity(), rows, now=NOW)["gaps"][0]["reason"], "future-observation")

    def test_missing_proof_not_rescued_by_other_complete_rows(self):
        rows = records()
        removed = next(r for r in rows if r["requirement"] == "child-led-create-to-keep")
        rows.remove(removed)
        report = audit.assess(identity(), rows, now=NOW)
        self.assertEqual(report["gaps"], [{"requirement": "child-led-create-to-keep", "surface": "household-dev",
                                         "proof": "live-studio-ui", "reason": "missing-evidence"}])

    def test_duplicate_unknown_claimed_authority_and_malformed_receipts_rejected(self):
        bad = []
        rows = records()
        bad.append(rows + [copy.deepcopy(rows[0])])
        for key, value in (("requirement", "made-up"), ("result", "passed"), ("observedAt", True),
                           ("releaseIdentitySha256", "bad"), ("functionalAcceptanceVerified", True)):
            changed = copy.deepcopy(rows)
            changed[0][key] = value
            bad.append(changed)
        for key, value in (("runId", True), ("runAttempt", 2), ("artifactId", -1), ("archiveSha256", "missing")):
            changed = copy.deepcopy(rows)
            changed[0]["receipt"][key] = value
            bad.append(changed)
        for i, changed in enumerate(bad):
            with self.subTest(case=i), self.assertRaises(audit.AuditError):
                audit.assess(identity(), changed, now=NOW)

    def test_json_rejects_duplicate_nonfinite_oversize_and_deeply_nested_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "input.json"
            for raw in ('{"a":1,"a":2}', '{"a":NaN}', ' ' * (512 * 1024 + 1)):
                path.write_text(raw)
                with self.subTest(length=len(raw)), self.assertRaises(audit.AuditError):
                    audit.read_json(path)
            path.write_text('[' * 2000 + '0' + ']' * 2000)
            with self.assertRaises(audit.AuditError):
                audit.assess(identity(), audit.read_json(path), now=NOW)

    def test_cli_never_exits_success_for_an_acceptance_audit(self):
        script = str(ROOT / "scripts/environments/dev_experience.py")
        check = subprocess.run([sys.executable, script, "--check-catalog"], text=True, capture_output=True)
        self.assertEqual(check.returncode, 0, check.stderr)
        absent = subprocess.run([sys.executable, script], text=True, capture_output=True)
        self.assertEqual(absent.returncode, 2, absent.stderr)
        self.assertFalse(json.loads(absent.stdout)["functionalAcceptanceVerified"])
        with tempfile.TemporaryDirectory() as temp:
            current = identity()
            current["allowanceExpiresAt"] = 8_000_000_000_000
            rows = records(current)
            for row in rows:
                row["observedAt"] = int(audit.time.time() * 1000)
            target, proof = Path(temp) / "identity.json", Path(temp) / "evidence.json"
            target.write_text(json.dumps(current))
            proof.write_text(json.dumps(rows))
            complete = subprocess.run([sys.executable, script, "--identity", str(target), "--evidence", str(proof)], text=True, capture_output=True)
            self.assertEqual(complete.returncode, 3, complete.stderr)
            self.assertFalse(json.loads(complete.stdout)["functionalAcceptanceVerified"])

    def test_ci_publishes_gaps_and_does_not_execute_a_paid_or_privileged_lane(self):
        workflow = (ROOT / ".github/workflows/jems-dev-experience-audit.yml").read_text()
        for required in ("pull_request:", "push:", "contents: read", "--check-catalog", "--markdown", "GITHUB_STEP_SUMMARY", "test_environment_dev_experience.py"):
            self.assertIn(required, workflow)
        for forbidden in ("pull_request_target", "id-token: write", "secrets.", "workflow_dispatch:", "continue-on-error"):
            self.assertNotIn(forbidden, workflow)


if __name__ == "__main__":
    unittest.main()
