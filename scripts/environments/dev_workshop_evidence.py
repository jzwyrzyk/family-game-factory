"""Read-only receipt intake for the persistent DEV workshop browser journey.

The independently installed private controller supplies its own immutable
producer identity, approved workflow/job and the current serving fingerprint.
Run IDs are untrusted. The transport exposes request/pages/download as used by
production_gate. This module has no deployment, token or allowance authority.
"""
from dataclasses import dataclass
import re

import ci_evidence
import dev_experience as audit
import production_gate as intake

STEPS = [
    "menu-dismissal-and-focus",
    "exact-editable-draft-before-keep",
    "reload-and-reopen-interrupted-draft",
    "keep-preserves-original-and-owner",
    "home-reload-and-reopen-original",
]
REVISION_STEPS = [*STEPS, "recover-interrupted-keep-to-exact-editable-revision",
                  "reload-and-reopen-pinned-original-after-revision"]


@dataclass(frozen=True)
class Producer:
    repository: str
    repository_id: int
    controller_sha: str
    workflow: str
    job: str
    probe_step: str
    machine_observer: bool = False


def _hosted_report(report, producer, application_sha, current_entry_sha256):
    need = audit.require
    extra = {"machineApiDenied"} if producer.machine_observer else set()
    if producer.machine_observer:
        need(report.get("machineApiDenied") is True, "Machine API denial missing")
    audit.keys(report, {*extra, "version", "scope", "sourceSha", "startedAt", "finishedAt", "status", "stage",
                        "steps", "completeUatPassed", "authorizesMutation", "beforeSha256", "afterSha256"},
               "workshop report")
    steps = REVISION_STEPS if report["version"] == 2 else STEPS
    need(type(report["version"]) is int and report["version"] in (1, 2) and report["scope"] == "persistent-dev-local-drawing"
         and report["sourceSha"] == application_sha and report["status"] == "passed" and report["stage"] == "final-readback"
         and report["steps"] == steps and report["completeUatPassed"] is False and report["authorizesMutation"] is False
         and report["beforeSha256"] == report["afterSha256"] == current_entry_sha256,
         "Partial, substituted or mismatched workshop observation")
    return list(steps)


def enrolled_actor(run):
    return all(run.get(field, {}).get("id") == 356692244 and run[field].get("login") == "jzwyrzyk"
               for field in ("actor", "triggering_actor"))


def _hosted_job(run, job, producer):
    if producer.machine_observer and producer.repository == "family-game-factory-lab/jems-release-dispatch-dev" and not enrolled_actor(run):
        return False
    return (job.get("runner_group_name") == "GitHub Actions" and "ubuntu-24.04" in job.get("labels", [])
            and "self-hosted" not in job["labels"])


def authenticate_workshop(api, producer, run_id, *, application_sha, current_entry_sha256, now):
    """Read immutable evidence from a pinned producer. Never validate a supplied report."""
    audit.require(type(producer.machine_observer) is bool, "Invalid static workshop producer")
    return read_workshop_run(api, producer, run_id, application_sha=application_sha, current_entry_sha256=current_entry_sha256,
                             now=now, job_matches=_hosted_job, verify_report=_hosted_report,
                             artifact_prefix="dev-workshop", member="workshop.json")


def read_workshop_run(api, producer, run_id, *, application_sha, current_entry_sha256, now, job_matches,
                      verify_report, artifact_prefix, member, max_duration_ms=240_000):
    """Fetch the original bounded artifact for a validated workflow and exact successful probe step."""
    need = audit.require
    need(re.fullmatch(r"[\w.-]+/[\w.-]+", producer.repository)
         and audit.integer(producer.repository_id) and audit.integer(run_id)
         and audit.hexadecimal(producer.controller_sha, 40) and audit.hexadecimal(application_sha, 40)
         and audit.hexadecimal(current_entry_sha256, 64) and audit.integer(now)
         and re.fullmatch(r"\.github/workflows/[\w-]+\.ya?ml", producer.workflow)
         and producer.job and producer.probe_step, "Invalid protected producer or serving identity")
    root = f"repos/{producer.repository}/actions"
    run_url = f"{root}/runs/{run_id}"
    run = api.request(run_url)
    for key in ("repository", "head_repository"):
        repo = run.get(key, {})
        need(repo.get("id") == producer.repository_id and repo.get("full_name") == producer.repository and repo.get("private") is True,
             "Foreign evidence repository")
    need(run.get("id") == run_id and run.get("head_sha") == producer.controller_sha
         and run.get("path") == producer.workflow and run.get("event") == "workflow_dispatch"
         and run.get("head_branch") == "main" and run.get("run_attempt") == 1
         and run.get("status") == "completed" and run.get("conclusion") == "success",
         "Unqualified evidence workflow")
    jobs = [job for job in api.pages(f"{run_url}/attempts/1/jobs", "jobs") if job.get("name") == producer.job]
    need(len(jobs) == 1, "Expected one protected browser job")
    job = jobs[0]
    need(job.get("head_sha") == producer.controller_sha and job.get("run_id") == run_id
         and job.get("run_attempt") == 1 and job.get("status") == "completed" and job.get("conclusion") == "success"
         and job_matches(run, job, producer), "Unqualified browser job")
    steps = [s for s in job.get("steps", []) if s.get("name") == producer.probe_step]
    need(len(steps) == 1 and steps[0].get("status") == "completed" and steps[0].get("conclusion") == "success",
         "Browser probe skipped or unsuccessful")
    name = f"{artifact_prefix}-{run_id}-1"
    artifacts = [a for a in api.pages(f"{run_url}/artifacts", "artifacts") if a.get("name") == name]
    need(len(artifacts) == 1, "Expected one first-attempt workshop artifact")
    row = artifacts[0]
    ref = row.get("workflow_run", {})
    need(audit.integer(row.get("id")) and row.get("expired") is False
         and audit.integer(row.get("size_in_bytes")) and row["size_in_bytes"] <= 65536
         and re.fullmatch(r"sha256:[a-f0-9]{64}", str(row.get("digest")))
         and ref.get("id") == run_id and ref.get("head_sha") == producer.controller_sha
         and ref.get("repository_id") == ref.get("head_repository_id") == producer.repository_id,
         "Artifact identity mismatch")
    millis = lambda timestamp: int(ci_evidence.timestamp(timestamp) * 1000)
    created = millis(row.get("created_at"))
    need(millis(run.get("run_started_at")) <= created <= millis(run.get("updated_at")) <= now
         and now < millis(row.get("expires_at")), "Stale artifact metadata")

    # The existing production intake bounds the ZIP, authenticates its actual
    # bytes and parses the single expected member as data without executing it.
    report, member_hash = intake.receipt(api, row, member)
    verified_steps = verify_report(report, producer, application_sha, current_entry_sha256)
    # GitHub step timestamps may truncate fractional seconds. The observation
    # must still be inside this particular probe step, before artifact creation.
    need(audit.integer(report["startedAt"]) and audit.integer(report["finishedAt"])
         and report["finishedAt"] - report["startedAt"] <= max_duration_ms
         and millis(run.get("run_started_at")) <= millis(steps[0].get("started_at")) <= report["startedAt"] <= report["finishedAt"]
         < millis(steps[0].get("completed_at")) + 1000 and report["finishedAt"] < created + 1000 and report["finishedAt"] <= now,
         "Workshop observation outside verified job")
    fresh = api.request(f"{root}/artifacts/{row['id']}")
    need(all(fresh.get(k) == row.get(k) for k in
             ("id", "name", "expired", "digest", "size_in_bytes", "workflow_run", "created_at", "expires_at"))
         and api.request(run_url) == run, "Evidence changed during collection")
    return {"scope": report["scope"], "sourceSha": application_sha, "observedEntrySha256": current_entry_sha256,
            "receipt": {"runId": run_id, "runAttempt": 1, "artifactId": row["id"],
                        "archiveSha256": row["digest"][7:], "memberSha256": member_hash},
            "startedAt": report["startedAt"], "finishedAt": report["finishedAt"],
            "verifiedSteps": verified_steps, "functionalAcceptanceVerified": False, "authorizesMutation": False}
