import copy
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/environments"))
import dev_workshop_evidence as evidence

NOW = 1_796_250_000_000
SOURCE, ENTRY = "b" * 40, "c" * 64
PRODUCER = evidence.Producer("example/private-dev", 77, "a" * 40,
                             ".github/workflows/workshop.yml", "workshop", "Run reviewed browser probe")


def iso(offset):
    return datetime.fromtimestamp((NOW + offset) / 1000, timezone.utc).isoformat()


class FixtureAPI:
    """An offline transport using the real ZIP parsing/digest path."""
    def __init__(self, producer=PRODUCER, run_id=11):
        self.root = f"repos/{producer.repository}/actions"
        self.run_path = f"{self.root}/runs/{run_id}"
        repo = {"private": True, "id": producer.repository_id, "full_name": producer.repository}
        self.run = {"id": run_id, "run_attempt": 1, "repository": repo, "head_repository": dict(repo),
                    "head_sha": producer.controller_sha, "path": producer.workflow, "event": "workflow_dispatch",
                    "head_branch": "main", "status": "completed", "conclusion": "success",
                    "run_started_at": iso(-60000), "updated_at": iso(-4000)}
        self.job = {"name": producer.job, "head_sha": producer.controller_sha, "run_id": run_id, "run_attempt": 1,
                    "runner_group_name": "GitHub Actions", "labels": ["ubuntu-24.04"],
                    "status": "completed", "conclusion": "success", "steps": [
                        {"name": producer.probe_step, "status": "completed", "conclusion": "success",
                         "started_at": iso(-40000), "completed_at": iso(-10000)}]}
        self.row = {"id": 22, "name": f"dev-workshop-{run_id}-1", "expired": False, "expires_at": iso(300000),
                    "created_at": iso(-8000), "workflow_run": {"id": run_id, "repository_id": producer.repository_id,
                    "head_repository_id": producer.repository_id, "head_sha": producer.controller_sha}}
        self.data = {"version": 1, "scope": "persistent-dev-local-drawing", "sourceSha": SOURCE,
                     "startedAt": NOW-36000, "finishedAt": NOW-12000, "status": "passed", "stage": "final-readback",
                     "steps": list(evidence.STEPS), "beforeSha256": ENTRY, "afterSha256": ENTRY,
                     "completeUatPassed": False, "authorizesMutation": False}
        self.archive()
        self.fresh = None

    def archive(self, name="workshop.json"):
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, "w") as archive:
            archive.writestr(name, json.dumps(self.data))
        self.bytes = raw.getvalue()
        self.row.update({"digest": "sha256:" + hashlib.sha256(self.bytes).hexdigest(), "size_in_bytes": len(self.bytes)})

    def request(self, path):
        if path == self.run_path:
            return copy.deepcopy(self.run)
        if path == self.root + "/artifacts/22":
            return copy.deepcopy(self.fresh or self.row)
        raise AssertionError("Unexpected lookup")

    def pages(self, path, key):
        if (path, key) == (self.run_path + "/attempts/1/jobs", "jobs"):
            return [self.job]
        if (path, key) == (self.run_path + "/artifacts", "artifacts"):
            return [self.row]
        raise AssertionError("Unexpected enumeration")

    def download(self, artifact_id, destination):
        assert artifact_id == 22
        destination.write_bytes(self.bytes)


def collect(api):
    return evidence.authenticate_workshop(api, PRODUCER, 11, application_sha=SOURCE,
                                         current_entry_sha256=ENTRY, now=NOW)


class WorkshopEvidenceTests(unittest.TestCase):
    def test_verified_scope_contains_only_reviewed_observations(self):
        api = FixtureAPI()
        result = collect(api)
        self.assertEqual(result["verifiedSteps"], evidence.STEPS)
        self.assertEqual(result["receipt"]["archiveSha256"], hashlib.sha256(api.bytes).hexdigest())
        self.assertFalse(result["functionalAcceptanceVerified"])
        self.assertFalse(result["authorizesMutation"])

    def test_machine_producer_requires_the_actual_api_denial_observation(self):
        api = FixtureAPI()
        machine = replace(PRODUCER, machine_observer=True)
        def intake():
            return evidence.authenticate_workshop(api, machine, 11, application_sha=SOURCE,
                                                 current_entry_sha256=ENTRY, now=NOW)
        with self.assertRaises(ValueError):
            intake()
        api.data["machineApiDenied"] = True
        api.archive()
        self.assertEqual(intake()["verifiedSteps"], evidence.STEPS)
        with self.assertRaises(ValueError):
            collect(api)  # A distinct producer cannot relabel its observation.

    def test_controller_candidate_substitution_or_skipped_job_fails(self):
        changes = [("run", "head_repository", {"id": 77, "full_name": "fork/unknown"}),
                   ("run", "head_sha", SOURCE), ("run", "head_branch", "candidate"),
                   ("run", "run_attempt", 2), ("run", "event", "pull_request"),
                   ("job", "labels", ["self-hosted", "ubuntu-24.04"]),
                   ("job", "conclusion", "skipped"), ("job", "steps", []),
                   ("row", "workflow_run", {}), ("row", "expires_at", iso(-100)),
                   ("row", "name", "dev-experience-unverified-11-1")]
        for obj, key, value in changes:
            with self.subTest(obj=obj, key=key), self.assertRaises(ValueError):
                api = FixtureAPI()
                getattr(api, obj)[key] = value
                collect(api)
        api = FixtureAPI()
        api.job["steps"][0]["conclusion"] = "skipped"
        with self.assertRaises(ValueError):
            collect(api)

    def test_live_behavior_cannot_be_substituted_or_backdated(self):
        for field, value in [("steps", evidence.STEPS[:-1]), ("beforeSha256", "1" * 64),
                             ("sourceSha", PRODUCER.controller_sha), ("status", "failed"), ("startedAt", NOW-50000),
                             ("finishedAt", NOW-3000), ("scope", "deployed-disconnected-frontend-smoke"),
                             ("completeUatPassed", True), ("authorizesMutation", True)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                api = FixtureAPI()
                api.data[field] = value
                api.archive()
                collect(api)

    def test_public_or_unconfirmed_repository_visibility_cannot_produce_private_evidence(self):
        for key in ("repository", "head_repository"):
            api = FixtureAPI()
            api.run[key]["private"] = False
            with self.subTest(key=key), self.assertRaises(ValueError):
                collect(api)

    def test_archive_contents_and_metadata_are_independently_bound(self):
        api = FixtureAPI()
        api.bytes = api.bytes[:-1] + b"X"
        with self.assertRaises(ValueError):
            collect(api)
        api = FixtureAPI()
        api.archive(name="other.json")
        with self.assertRaises(ValueError):
            collect(api)
        api = FixtureAPI()
        api.fresh = {**api.row, "expired": True}
        with self.assertRaises(ValueError):
            collect(api)


if __name__ == "__main__":
    unittest.main()
