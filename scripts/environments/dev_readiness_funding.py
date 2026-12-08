"""Verify the privately handed-off sanitized inspect journal against the protected producer's actual output."""
import hashlib
import os
from pathlib import Path
import re
import tempfile

import ci_evidence
import dev_experience as audit
from production_gate import json_bytes

REPOSITORY = "jzwyrzyk/family-game-factory"
ACTIONS = "repos/" + REPOSITORY + "/actions/"
WORKFLOW = ".github/workflows/jems-dev-runtime-update.yml"
STEP = "Run the verified phase and report the immutable private journal reference"
OWNER = 356692244
DISPATCHER = {"id": 362406375, "login": "jems-dev-plan-initiator[bot]"}
NUM = r"[1-9][0-9]{0,19}"


def ref(value):
    audit.keys(value, {"generation", "sha256"}, "immutable finance reference")
    audit.require(isinstance(value["generation"], str) and re.fullmatch(NUM, value["generation"])
                  and audit.hexadecimal(value["sha256"], 64), "Invalid finance reference")
    return value


def validate_settled_job(job):
    audit.keys(job, {"jobSha256", "workerRunId", "workerAttempt", "queuedAt", "readyAt", "stages",
                     "imageAllowanceMicroUsd", "reservedAtAdmissionMicroUsd", "settledMicroUsd"}, "settled job")
    stages = job["stages"]
    audit.require(audit.hexadecimal(job["jobSha256"], 64) and isinstance(job["workerRunId"], str)
                  and re.fullmatch(r"[1-9][0-9]{0,15}", job["workerRunId"])
                  and audit.integer(job["workerAttempt"], 0) and job["workerAttempt"] <= 2
                  and all(audit.integer(job[k]) for k in ("queuedAt", "readyAt", "reservedAtAdmissionMicroUsd", "settledMicroUsd"))
                  and job["queuedAt"] <= job["readyAt"] and audit.integer(job["imageAllowanceMicroUsd"], 0)
                  and job["settledMicroUsd"] <= job["reservedAtAdmissionMicroUsd"] <= 5_000_000
                  and isinstance(stages, list) and 3 <= len(stages) <= 12, "Invalid bounded settled job")
    seen = set()
    total = job["imageAllowanceMicroUsd"]
    for row in stages:
        audit.keys(row, {"stage", "attempt", "model", "reasoningEffort", "inputTokens", "outputTokens",
                         "reasoningTokens", "costMicroUsd"}, "metered stage")
        stage, attempt = row["stage"], row["attempt"]
        audit.require(stage in ("planning", "construction", "repair", "review")
                      and audit.integer(attempt, 0) and attempt <= job["workerAttempt"] and (attempt, stage) not in seen
                      and row["model"] == ("gpt-6.2-astra" if stage in ("construction", "repair") else "gpt-6.2-sol")
                      and row["reasoningEffort"] == "high" and audit.integer(row["costMicroUsd"])
                      and all(audit.integer(row[k], 0) for k in ("inputTokens", "outputTokens", "reasoningTokens"))
                      and row["inputTokens"] <= 64_000 and row["reasoningTokens"] <= row["outputTokens"] <= 32_000,
                      "Invalid sanitized stage accounting")
        seen.add((attempt, stage))
        total += row["costMicroUsd"]
    final = job["workerAttempt"]
    audit.require({(0, "planning"), (0, "construction"), (final, "review")} <= seen
                  and (final == 0 or (final, "repair") in seen) and total == job["settledMicroUsd"],
                  "Incomplete stage settlement")


def validate_settled_journey(proof, manifest, start, observed):
    journey = proof["settledJourney"]
    audit.keys(journey, {"inspector", "snapshot"}, "sanitized settlement")
    inspector = journey["inspector"]
    audit.keys(inspector, {"execution", "generation", "sha256"}, "read-only financial inspector")
    ref({k:inspector[k] for k in ("generation", "sha256")})
    audit.require(isinstance(inspector["execution"], str) and re.fullmatch(
        r"projects/jems-jzw-dev/locations/us-east5/jobs/jems-dev-provider-inspect/executions/jems-dev-provider-inspect-[a-z0-9]{1,12}",
        inspector["execution"]), "Unrecognized read-only inspector")
    snapshot = journey["snapshot"]
    audit.keys(snapshot, {"version", "observedAt", "manifestSha256", "workerSha", "policySha256", "window", "month",
                          "allowanceMicroUsd", "usedMicroUsd", "reservedMicroUsd", "admittedMicroUsd",
                          "lineageSettledMicroUsd", "lineageAdmittedMicroUsd", "build", "edit"}, "settled journey")
    window = proof["window"]
    audit.require(type(snapshot["version"]) is int and snapshot["version"] == 1 and audit.integer(snapshot["observedAt"])
                  and start <= snapshot["observedAt"] <= observed + 1000 and snapshot["window"] == window
                  and window["totalMicroUsd"] == 25_000_000 and window["expiresAt"] - window["startsAt"] == 30 * 86_400_000
                  and proof["familyAllocationActive"] is False and snapshot["month"] == proof["month"]
                  and snapshot["manifestSha256"] == proof["manifestSha256"] and snapshot["workerSha"] == manifest["worker"]["sha"]
                  and audit.hexadecimal(snapshot["policySha256"], 64) and proof["reserved"] == 0
                  and all(audit.integer(snapshot[k], 0) for k in ("lineageSettledMicroUsd", "lineageAdmittedMicroUsd",
                          "allowanceMicroUsd", "reservedMicroUsd", "admittedMicroUsd", "usedMicroUsd"))
                  and all(snapshot[k] == proof[p] for k,p in (("allowanceMicroUsd","allowance"),("usedMicroUsd","used"),
                          ("reservedMicroUsd","reserved"),("admittedMicroUsd","admittedMicroUsd"))),
                  "Settlement differs from the protected allowance")
    build, edit = snapshot["build"], snapshot["edit"]
    for job in (build, edit):
        validate_settled_job(job)
    settled = build["settledMicroUsd"] + edit["settledMicroUsd"]
    audit.require(build["jobSha256"] != edit["jobSha256"] and build["workerRunId"] != edit["workerRunId"]
                  and window["startsAt"] <= build["queuedAt"] <= build["readyAt"] <= edit["queuedAt"]
                  and edit["readyAt"] <= snapshot["observedAt"] < window["expiresAt"] and settled <= proof["used"]
                  and settled <= snapshot["lineageSettledMicroUsd"] <= snapshot["lineageAdmittedMicroUsd"] <= 5_000_000,
                  "Invalid settled lineage")


def load(manifest, digest, now, github_get):
    with Path(os.environ["JEMS_DEV_READINESS_FINANCE_RECEIPT"]).open("rb") as stream:
        journal = stream.read(16385)
    def get(path, limit):
        with tempfile.TemporaryFile() as output:
            github_get(ACTIONS + path, output, limit)
            output.seek(0)
            return output.read(limit)
    pins = json_bytes(os.environ["JEMS_DEV_READINESS_FINANCE_PINS"].encode())
    return verify(manifest, digest, now, journal, pins, get)


def verify(manifest, digest, now, raw, pins, get):
    from dev_readiness_identity import month_at
    audit.require(0 < len(raw) <= 16384, "Unexpected private journal size")
    audit.keys(pins, {"operator", "controller", "packet"}, "reviewed financial producer")
    audit.require(all(audit.hexadecimal(pins[k], 40) for k in ("operator", "controller")), "Immutable controller sources required")
    ref(pins["packet"])
    record = json_bytes(raw)
    audit.keys(record, {"phase", "packet", "application", "operator", "controller", "manifestSha256", "runId", "previous", "proof"},
               "protected financial inspection")
    run_id = record["runId"]
    audit.require(isinstance(run_id, str) and re.fullmatch(NUM, run_id) and record["phase"] == "readback"
                  and all(record[k] == v for k,v in pins.items()) and record["application"] == manifest["sourceSha"]
                  and record["manifestSha256"] == digest, "Wrong financial phase, producer, manifest or packet")
    ref(record["previous"])
    request = {k: record[k] for k in ("phase", "packet", "previous", "application", "operator", "controller")}
    run_path = "runs/" + run_id
    def read(path):
        return json_bytes(get(path, 2 * 1024 * 1024))
    run = read(run_path)
    audit.require(run.get("id") == int(run_id) and all(run.get(k, {}).get("id") == 1458033181 and
                  run[k].get("full_name") == REPOSITORY for k in ("repository", "head_repository"))
                  and all(run.get("actor", {}).get(k) == v for k,v in DISPATCHER.items())
                  and run.get("head_sha") == pins["controller"] and run.get("head_branch") == "main"
                  and run.get("path") == WORKFLOW and run.get("event") == "workflow_dispatch"
                  and run.get("run_attempt") == 1 and run.get("status") == "completed" and run.get("conclusion") == "success"
                  and run.get("display_title") == "DEV provider readback " + audit.digest(request), "Unqualified protected finance run")
    reviews = read(run_path + "/approvals")
    audit.require(isinstance(reviews, list) and any(r.get("state") == "approved" and r.get("user", {}).get("id") == OWNER
                  and [env.get("name") for env in r.get("environments", [])] == ["jems-dev-runtime-update"] for r in reviews),
                  "Original native finance review missing")
    page = read(run_path + "/attempts/1/jobs?per_page=100")
    rows = page["jobs"]
    audit.require(len(rows) == page["total_count"] <= 100, "Incomplete finance job list")
    jobs = [j for j in rows if j.get("name") == "provider"]
    audit.require(len(jobs) == 1, "Unique provider job required")
    job = jobs[0]
    audit.require(audit.integer(job.get("id")) and job.get("run_id") == int(run_id) and job.get("run_attempt") == 1
                  and job.get("head_sha") == pins["controller"] and job.get("status") == "completed"
                  and job.get("conclusion") == "success" and job.get("runner_group_name") == "GitHub Actions"
                  and "ubuntu-24.04" in job["labels"] and "self-hosted" not in job["labels"], "Invalid hosted finance job")
    steps = [s for s in job["steps"] if s.get("name") == STEP]
    audit.require(len(steps) == 1 and steps[0].get("status") == "completed" and steps[0].get("conclusion") == "success",
                  "Finance inspection did not execute")
    millis = lambda timestamp: int(ci_evidence.timestamp(timestamp) * 1000)
    start, end = [millis(steps[0][k]) for k in ("started_at", "completed_at")]
    log = get("jobs/" + str(job["id"]) + "/logs", 8 * 1024 * 1024)
    emitted = []
    for match in re.finditer(rb'(?m)^(\d{4}-\d\d-\d\dT[\d:.]+Z) (\{"generation": "[1-9][0-9]{0,19}", "sha256": "[a-f0-9]{64}"\})\r?$', log):
        when = millis(match[1].decode())
        if start <= when < end + 1000:
            emitted.append((when, ref(json_bytes(match[2]))))
    audit.require(len(emitted) == 1 and emitted[0][1]["sha256"] == hashlib.sha256(raw).hexdigest(),
                  "Journal bytes differ from the exact reference emitted by the protected inspector")
    observed, receipt = emitted[0]
    audit.require(observed <= now and start <= observed < end + 1000 and end <= millis(run["updated_at"]) <= now
                  and month_at(observed) == month_at(now), "Inspection outside the current allowance month")
    proof = record["proof"]
    audit.keys(proof, ({"settledJourney"} if "settledJourney" in proof else set()) | {"status","month","allowance","window","manifestSha256","capabilities",
                       "admittedMicroUsd","remainingMicroUsd","used","reserved","familyAllocationActive"}, "financial readback")
    window = proof["window"]
    audit.keys(window, {"startsAt","expiresAt","totalMicroUsd"}, "dated allowance")
    audit.require(proof["status"] == "DEV_PROVIDER_ALLOWANCE_VERIFIED" and proof["capabilities"] == "full-synthetic-ai"
                  and proof["manifestSha256"] == digest and proof["month"] == month_at(now) and
                  type(proof["familyAllocationActive"]) is bool and audit.integer(window["startsAt"])
                  and window["startsAt"] <= start <= now < window["expiresAt"] == manifest["budget"]["expiresAt"]
                  and window["totalMicroUsd"] == manifest["budget"]["totalMicroUsd"]
                  and audit.integer(proof["allowance"]) and proof["allowance"] <= window["totalMicroUsd"]
                  and all(audit.integer(proof[k], 0) for k in ("used","reserved","admittedMicroUsd","remainingMicroUsd"))
                  and proof["used"] + proof["reserved"] <= proof["allowance"]
                  and proof["admittedMicroUsd"] + proof["remainingMicroUsd"] == window["totalMicroUsd"],
                  "Invalid dated inspected allowance")
    if "settledJourney" in proof:
        validate_settled_journey(proof, manifest, start, observed)
    audit.require(read(run_path) == run, "Finance run changed during verification")
    return {"month": proof["month"], "allowanceMicroUsd": proof["allowance"], "inspectedAt": observed,
            "readbackRunId": int(run_id), "readbackJobId": job["id"], **receipt}
