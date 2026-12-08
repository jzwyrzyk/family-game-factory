"""Attended Studio observation on the existing enrolled household DEV operator.

The browser subprocess has only hashes and a fixed loopback browser endpoint.
Only the existing independent readiness collector and authenticated worker
metadata reads run in the protected parent process.
"""
import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

import ci_evidence
import dev_experience as audit
import dev_readiness_evidence as funded
import dev_readiness_identity as identity
import dev_workshop_evidence as workshop

ROOT = Path(__file__).resolve().parents[2]
SCOPE = "persistent-dev-attended-household-studio"
CELL = {"surface": "household-dev", "requirement": "child-led-create-to-keep", "proof": "live-studio-ui"}
ORIGINAL_STEPS = ["fresh-synthetic-idea", "multiple-connected-coach-turns", "ready-before-explicit-build",
         "one-admitted-metered-job", "generated-revision-play-and-input", "explicit-confirmed-keep",
         "home-and-fresh-document", "same-saved-conversation-and-generated-revision-reopened"]
STEPS = [*ORIGINAL_STEPS[:3], "metered-job-progress-to-ready", "generated-revision-play-input-and-score",
         *ORIGINAL_STEPS[5:]]
REPAIR_STEPS = [*STEPS, "explicit-change-from-reopened-kept-revision", "distinct-metered-repair-job",
                "repaired-revision-play-input-and-score", "repair-kept-and-reopened-with-score",
                "same-project-previous-version-reopened-and-scored"]
REPAIR_MAX_MS = 36 * 60_000
MAX_MS = 18 * 60_000
WORKER = "repos/" + identity.WORKER + "/actions"
WORKFLOW = "factory-private-dev.yml"
OPERATOR_DIR = Path("/run/jems-dev-acceptance")


@dataclass(frozen=True)
class Producer(funded.Producer):
    probe_step = "Observe the attended household Studio journey"


def worker_attempt(value):
    return audit.integer(value, 0) and value <= 2


def worker_run(get, run_id, worker_sha, job_hash, started, finished, *, premium=False, attempt=None):
    audit.require(audit.integer(run_id), "Invalid original worker run")
    path = f"{WORKER}/runs/{run_id}"
    r = get(path)
    title = re.fullmatch(r"Private DEV job ([\w-]{1,100}) / ([0-2])", r.get("display_title", ""))
    ms = lambda v: int(ci_evidence.timestamp(v) * 1000)
    audit.require(title and hashlib.sha256(title[1].encode()).hexdigest() == job_hash
                  and (attempt is None or (worker_attempt(attempt) and int(title[2]) == attempt))
                  and all(r.get(k, {}).get("id") == 1476797549 and r[k].get("full_name") == identity.WORKER
                          and r[k].get("private") is True for k in ("repository", "head_repository"))
                  and r.get("id") == run_id and r.get("run_attempt") == 1 and r.get("head_sha") == worker_sha
                  and r.get("head_branch") == "main" and r.get("event") == "workflow_dispatch"
                  and r.get("path") == ".github/workflows/" + WORKFLOW and r.get("status") == "completed"
                  and r.get("conclusion") == "success" and started - 1000 <= ms(r["created_at"]) <= finished,
                  "Completed first-attempt assigned DEV worker run required")
    data = get(path + "/attempts/1/jobs?per_page=100")
    jobs = data["jobs"]
    required_jobs = {"generate", "prepare", "test", "review", "cleanup"}
    job_names = {j.get("name") for j in jobs}
    audit.require(data["total_count"] == len(jobs) == len(job_names)
                  and job_names in (required_jobs, required_jobs | {"rehearsal"}),
                  "Expected complete generation job inventory")
    allowed_conclusions = {"review": {"success", "skipped"}, "rehearsal": {"skipped"}}
    audit.require(all(j.get("head_sha") == worker_sha
                  and j.get("run_id") == run_id and j.get("run_attempt") == 1 and j.get("status") == "completed"
                  and j.get("conclusion") in allowed_conclusions.get(j["name"], {"success"})
                  for j in jobs), "Original worker stages and cleanup required")
    test = next(j for j in jobs if j["name"] == "test")
    audit.require(test.get("runner_group_name") == "jems-dev-isolated" and audit.integer(test.get("runner_id"))
                  and any(s.get("name") == "Execute generated source only in networkless gVisor"
                          and s.get("conclusion") == "success" for s in test.get("steps", [])),
                  "Isolated execution of the observed game required")

    if premium:
        for job, step in (("generate", "Generate synthetic DEV game; never execute model source here"),
                          ("review", "Review source-bound captured play; never execute game source")):
            original = next(j for j in jobs if j["name"] == job)
            steps = [s for s in original.get("steps", []) if s.get("name") == step]
            audit.require(original.get("conclusion") == "success" and len(steps) == 1
                          and steps[0].get("status") == "completed" and steps[0].get("conclusion") == "success",
                          "Completed original generation and quality review steps required")


def find_worker(get, job, attempt, sha, start, end):
    def stamp(t):
        return datetime.fromtimestamp(t / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    # The job ID stays inside this private process. Only its digest leaves it.
    audit.require(isinstance(job, str) and re.fullmatch(r"[\w-]{1,100}", job), "Invalid acknowledged job")
    audit.require(worker_attempt(attempt), "Assigned worker attempt missing")
    digest = hashlib.sha256(job.encode()).hexdigest()
    url = (f"{WORKER}/workflows/{WORKFLOW}/runs?event=workflow_dispatch&branch=main&head_sha={sha}"
           f"&created={stamp(start-1000)}..{stamp(end+1000)}&per_page=100")
    page = get(url)
    rows = page["workflow_runs"]
    audit.require(len(rows) == page["total_count"] <= 100, "Ambiguous worker run inventory")
    # GitHub run_attempt is one-based. The application names each original
    # dispatch with the zero-based attempt that the ready job actually used.
    matches = [r for r in rows if r.get("display_title") == f"Private DEV job {job} / {attempt}"]
    audit.require(len(matches) == 1, "Assigned worker run missing or duplicated")
    run_id = matches[0]["id"]
    # The UI may finish before always-run worker cleanup. Read that same original
    # execution; never retry or dispatch the job to obtain a receipt.
    for _ in range(25):
        status = get(f"{WORKER}/runs/{run_id}")
        if status.get("status") == "completed":
            break
        audit.require(status.get("status") in ("in_progress", "queued", "waiting"), "Unexpected worker status")
        time.sleep(5)
    worker_run(get, run_id, sha, digest, start, end, premium=True, attempt=attempt)
    return run_id, digest


def validate_for_retention(report, probe_sha):
    repair = report.get("version") == 3
    extra = {"workerAttempt", "repairWorkerAttempt", "repairStartedAt", "repairWorkerRunId", "repairJobSha256"} if repair else set()
    audit.keys(report, {*extra, "version", "scope", *CELL, "probeSha", "sourceSha", "release", "releaseIdentitySha256",
                        "entrySha256", "workerSettingsSha256", "jobSha256", "workerRunId", "sandboxBuild",
                        "startedAt", "finishedAt", "steps", "turns", "authorizesMutation"}, "Studio receipt")
    release = report["release"]
    digest = audit.validate_identity(release)
    sandbox = report["sandboxBuild"]
    audit.keys(sandbox, {"buildId", "statementSha256"}, "sandbox build")
    audit.require(re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", sandbox["buildId"])
                  and audit.hexadecimal(sandbox["statementSha256"], 64), "Invalid sandbox build")
    audit.require(type(report["version"]) is int and report["version"] in (1, 2, 3) and report["scope"] == SCOPE
                  and all(report[k] == v for k, v in CELL.items()) and report["steps"] == {1: ORIGINAL_STEPS, 2: STEPS, 3: REPAIR_STEPS}[report["version"]]
                  and report["authorizesMutation"] is False and release["familyReleaseIdentitySha256"] is None
                  and report["releaseIdentitySha256"] == digest and report["sourceSha"] == release["sourceSha"]
                  and audit.hexadecimal(probe_sha, 40) and report["probeSha"] == probe_sha
                  and all(audit.hexadecimal(report[k], 64) for k in ("jobSha256", "workerSettingsSha256", "entrySha256"))
                  and audit.integer(report["workerRunId"]) and audit.integer(report["turns"], 2) and report["turns"] <= 24
                  and audit.integer(report["startedAt"]) and audit.integer(report["finishedAt"])
                  and 0 < report["finishedAt"] - report["startedAt"] <= (REPAIR_MAX_MS if repair else MAX_MS)
                  and report["finishedAt"] < release["allowanceExpiresAt"]
                  and identity.month_at(report["startedAt"]) == identity.month_at(report["finishedAt"]),
                  "Invalid attended Studio observation")

    if repair:
        audit.require(worker_attempt(report["workerAttempt"]) and worker_attempt(report["repairWorkerAttempt"])
                      and audit.integer(report["repairStartedAt"]) and
                      report["startedAt"] < report["repairStartedAt"] < report["finishedAt"]
                      and audit.integer(report["repairWorkerRunId"]) and report["repairWorkerRunId"] != report["workerRunId"]
                      and audit.hexadecimal(report["repairJobSha256"], 64) and report["repairJobSha256"] != report["jobSha256"],
                      "Two distinct ordered Studio jobs required")


def capture(before, after, browser, probe, get, *, include_repair=False):
    for evidence in (before, after):
        funded.validate_for_retention(evidence, probe)
    extra = {"repairStartedAt", "repairJob", "repairWorkerAttempt"} if include_repair else set()
    audit.keys(browser, {*extra, "steps", "turns", "workerJob", "workerAttempt", "startedAt", "finishedAt"}, "browser observation")
    equal = ("sourceSha", "release", "releaseIdentitySha256", "entrySha256", "workerSettingsSha256", "sandboxBuild")
    audit.require(all(before[k] == after[k] for k in equal)
                  and before["finishedAt"] <= browser["startedAt"] < before["startedAt"] + 300_000
                  and browser["finishedAt"] <= after["startedAt"], "Serving release changed during Studio observation")
    cutoff = browser["repairStartedAt"] if include_repair else browser["finishedAt"]
    if include_repair:
        audit.require(audit.integer(cutoff) and browser["startedAt"] < cutoff < browser["finishedAt"] and
                      browser["workerJob"] != browser["repairJob"], "Distinct repair after original play required")
    worker = before["release"]["workerSha"]
    run, digest = find_worker(get, browser["workerJob"], browser["workerAttempt"], worker, browser["startedAt"], cutoff)
    report = {"version":2, "scope":SCOPE, **CELL, "probeSha":probe, **{k:before[k] for k in equal},
              **{k:browser[k] for k in ("steps","turns","startedAt","finishedAt")},
              "workerRunId":run, "jobSha256":digest, "authorizesMutation":False}
    if include_repair:
        second, second_digest = find_worker(get, browser["repairJob"], browser["repairWorkerAttempt"], worker, cutoff, browser["finishedAt"])
        report.update(version=3, workerAttempt=browser["workerAttempt"], repairWorkerAttempt=browser["repairWorkerAttempt"],
                      repairWorkerRunId=second, repairJobSha256=second_digest, repairStartedAt=cutoff)
    validate_for_retention(report, probe)
    return report


def authenticate(api, producer, run_id, *, release, entry, settings, sandbox, get, now):
    audit.require(type(producer) is Producer and audit.integer(producer.runner_id) and audit.integer(producer.runner_group_id, 2)
                  and audit.hexadecimal(producer.probe_sha, 40), "Installed Studio producer required")
    def check(report, _, source, entry_hash):
        validate_for_retention(report, producer.probe_sha)
        audit.require(report["release"] == release and report["sourceSha"] == source and report["entrySha256"] == entry_hash
                      and report["workerSettingsSha256"] == settings and report["sandboxBuild"] == sandbox
                      and now < min(release["allowanceExpiresAt"], identity.month_expires(report["startedAt"])), "Foreign Studio release")
        worker_run(get, report["workerRunId"], release["workerSha"], report["jobSha256"],
                   report["startedAt"], report.get("repairStartedAt", report["finishedAt"]), premium=report["version"] >= 2,
                   attempt=report.get("workerAttempt"))
        facts = {k:report[k] for k in ("startedAt","finishedAt","turns","workerRunId","jobSha256")}
        if report["version"] == 3:
            worker_run(get, report["repairWorkerRunId"], release["workerSha"], report["repairJobSha256"],
                       report["repairStartedAt"], report["finishedAt"], premium=True, attempt=report["repairWorkerAttempt"])
            facts["workerAttempt"] = report["workerAttempt"]
            facts["repair"] = {k:report[k] for k in ("repairWorkerRunId","repairWorkerAttempt","repairJobSha256","repairStartedAt")}
        return facts
    observed = workshop.read_workshop_run(api, producer, run_id, application_sha=release["sourceSha"], current_entry_sha256=entry,
        now=now, job_matches=funded.enrolled_job, verify_report=check, artifact_prefix="dev-household-studio",
        member="studio.json", max_duration_ms=REPAIR_MAX_MS)
    facts = observed["verifiedSteps"]
    return {**CELL, **({"workerAttempt":facts["workerAttempt"], "repair":facts["repair"]} if "repair" in facts else {}), "releaseIdentitySha256":audit.validate_identity(release), "observedAt":facts["finishedAt"],
            "expiresAt":min(release["allowanceExpiresAt"], identity.month_expires(facts["startedAt"])), "turns": facts["turns"], "workerRunId":facts["workerRunId"],
            "jobSha256":facts["jobSha256"], "receipt":{**observed["receipt"], "controllerSha":producer.controller_sha,
                                                     "probeSha":producer.probe_sha}}


def main():
    import dev_journey_evidence as collector
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readiness", required=True, type=Path)
    args = parser.parse_args()
    env = os.environ
    probe = env["JEMS_DEV_READINESS_PROBE_SHA"]
    before = audit.read_json(args.readiness)
    funded.validate_for_retention(before, probe)
    now = time.time_ns() // 1_000_000
    release = before["release"]
    audit.require(before["finishedAt"] <= now < min(before["startedAt"] + 300_000, release["allowanceExpiresAt"])
                  and release["sourceSha"] == env["JEMS_DEV_STUDIO_SOURCE_SHA"] and release["workerSha"] == env["JEMS_DEV_STUDIO_WORKER_SHA"],
                  "Fresh approved funded release and worker required")
    private = (OPERATOR_DIR / "synthetic-session").read_bytes().strip()
    clean = {k:env[k] for k in ("PATH","HOME","TMPDIR") if k in env}
    mode = env.get("JEMS_DEV_STUDIO_INCLUDE_REPAIR", "false")
    audit.require(mode in ("true", "false"), "Invalid Studio observation mode")
    clean.update(JEMS_DEV_STUDIO_INCLUDE_REPAIR=mode, JEMS_ENROLLED_SESSION_HASH=hashlib.sha256(private).hexdigest(),
                 JEMS_ENROLLED_PROFILE_HASH=env["JEMS_DEV_STUDIO_PROFILE_SHA256"], JEMS_VERIFIED_ENTRY_HASH=before["entrySha256"])
    raw = subprocess.check_output(["node", "tests/environments/run-attended-dev-studio.cjs"], env=clean,
                                  cwd=ROOT, timeout=2280 if mode == "true" else 1200)
    browser = json.loads(raw)
    # Repeat the original protected serving, artifact, allowance and worker checks. This
    # read-only operation cannot replay an uncertain browser action or start a model job.
    after = json.loads(subprocess.check_output([sys.executable, "-B", "scripts/environments/dev_journey_evidence.py",
        "--manifest", str(OPERATOR_DIR / "manifest.json"), "--capture-readiness"], cwd=ROOT, timeout=300))
    report = capture(before, after, browser, probe, lambda url: collector.github_json(url, 2 * 1024 * 1024),
                     include_repair=mode == "true")
    print(json.dumps(report, separators=(",", ":")))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit("Attended Studio evidence incomplete. Check the existing job before any further action.")
