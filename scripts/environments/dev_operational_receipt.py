"""Authenticate the bounded operations status for the currently observed DEV release."""
from dataclasses import dataclass

import dev_experience as audit
from dev_workshop_evidence import Producer as ActionsProducer, read_workshop_run

FRESH_MS = 60 * 60_000
SCOPE = "dev-operational-access"


@dataclass(frozen=True)
class Producer(ActionsProducer):
    actor_id: int = 0
    runner_id: int = 0
    runner_group_id: int = 0


def authenticate(api, producer, run_id, *, source, entry, manifest, serving, now):
    audit.require(all(audit.integer(v) for v in (producer.actor_id, producer.runner_id, producer.runner_group_id))
                  and all(audit.hexadecimal(v, 64) for v in (manifest, serving)), "Invalid enrollment or release")

    def matches(run, job, policy):
        return (all(run.get(key, {}).get("id") == policy.actor_id for key in ("actor", "triggering_actor"))
                and job.get("runner_id") == policy.runner_id and job.get("runner_group_id") == policy.runner_group_id
                and "self-hosted" in job.get("labels", []))

    def verify(report, _policy, expected_source, expected_entry):
        audit.keys(report, {"version", "scope", "sourceSha", "entrySha256", "manifestSha256", "servingSha256",
                            "status", "startedAt", "finishedAt"}, "operations receipt")
        audit.require(type(report["version"]) is int and report["version"] == 1 and report["scope"] == SCOPE
                      and report["status"] == "verified" and report["sourceSha"] == expected_source
                      and report["entrySha256"] == expected_entry and report["manifestSha256"] == manifest
                      and report["servingSha256"] == serving and audit.integer(report["finishedAt"])
                      and 0 <= now - report["finishedAt"] < FRESH_MS, "Incomplete, stale or foreign operations receipt")
        return {"observedAt": report["finishedAt"]}

    observed = read_workshop_run(api, producer, run_id, application_sha=source, current_entry_sha256=entry, now=now,
                                 job_matches=matches, verify_report=verify, artifact_prefix="dev-operations",
                                 member="operations.json", max_duration_ms=30 * 60_000)
    return {"status": "verified", "sourceSha": source, "observedAt": observed["verifiedSteps"]["observedAt"],
            "receiptSha256": observed["receipt"]["memberSha256"]}
