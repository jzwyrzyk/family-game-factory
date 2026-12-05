"""Verify an independently installed, attended physical Android workshop run."""
from dataclasses import dataclass
import re

import dev_experience as audit
import dev_workshop_evidence as workshop

WORKFLOW = ".github/workflows/dev-android-workshop.yml"
JOB = "Attended Android workshop"
STEP = "Observe the physical Android drawing workshop"
SCOPE = "persistent-dev-attended-android-drawing"
STEPS = ["usb-tablet-and-native-chrome", "authenticated-trusted-synthetic-entry", workshop.STEPS[0],
         "actual-touch-on-drawing-paper", *workshop.STEPS[1:], "turned-copy-preserves-earlier-original"]

REVISION_STEPS = [*STEPS[:-1], "actual-touch-edit-on-kept-drawing",
                  *workshop.REVISION_STEPS[len(workshop.STEPS):], STEPS[-1]]


@dataclass(frozen=True)
class Producer:
    controller_sha: str
    probe_sha: str
    runner_id: int
    runner_group_id: int
    repository = "family-game-factory-lab/jems-release-dispatch-dev"
    repository_id = 1475811670
    workflow = WORKFLOW
    job = JOB
    probe_step = STEP


def enrolled_job(run, job, producer):
    actor = {"id": 356692244, "login": "jzwyrzyk"}
    return (all(all(run.get(key, {}).get(k) == v for k, v in actor.items()) for key in ("actor", "triggering_actor"))
            and job.get("runner_id") == producer.runner_id and job.get("runner_group_id") == producer.runner_group_id
            and {"self-hosted", "jems-dev-android-tablet"}.issubset(job.get("labels", [])))


def hardware_report(report, producer, application_sha, current_entry_sha256):
    audit.keys(report, {"version", "scope", "sourceSha", "startedAt", "finishedAt", "status", "stage",
                        "steps", "probeSha", "androidApi", "chromeVersion", "completeUatPassed", "authorizesMutation",
                        "beforeSha256", "afterSha256"}, "physical workshop report")
    steps = REVISION_STEPS if report["version"] == 2 else STEPS
    audit.require(type(report["version"]) is int and report["version"] in (1, 2) and report["scope"] == SCOPE
                  and report["probeSha"] == producer.probe_sha and report["sourceSha"] == application_sha and report["beforeSha256"] == report["afterSha256"] == current_entry_sha256
                  and report["completeUatPassed"] is False and report["authorizesMutation"] is False
                  and report["status"] == "passed" and report["stage"] == "final-readback" and report["steps"] == steps
                  and audit.integer(report["androidApi"], 24) and report["androidApi"] < 100
                  and isinstance(report["chromeVersion"], str) and re.fullmatch(r"[1-9][0-9]{1,3}(?:\.[0-9]{1,6}){3}", report["chromeVersion"]),
                  "Incomplete, substituted or mismatched physical workshop observation")
    return list(steps)


def authenticate_android(api, producer, run_id, *, application_sha, current_entry_sha256, now):
    audit.require(type(producer) is Producer and audit.hexadecimal(producer.probe_sha, 40)
                  and audit.integer(producer.runner_id) and audit.integer(producer.runner_group_id),
                  "Separately enrolled native runner and group required")
    return workshop.read_workshop_run(api, producer, run_id, application_sha=application_sha,
                                      current_entry_sha256=current_entry_sha256, now=now, job_matches=enrolled_job,
                                      verify_report=hardware_report, artifact_prefix="dev-android-workshop", member="android-workshop.json")
