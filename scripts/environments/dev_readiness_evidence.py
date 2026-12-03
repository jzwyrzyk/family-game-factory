"""Capture or verify the single household current-readiness cell on the installed private operator."""
from dataclasses import dataclass
import os

import dev_experience as audit
import dev_readiness_identity as identity
import dev_readiness_funding as funding
import dev_workshop_evidence as workshop

SCOPE = "persistent-dev-household-readiness"
CELL = {"surface": "household-dev", "requirement": "current-paid-capabilities", "proof": "current-readiness"}


@dataclass(frozen=True)
class Producer:
    controller_sha: str
    probe_sha: str
    runner_id: int
    runner_group_id: int
    repository = "family-game-factory-lab/jems-release-dispatch-dev"
    repository_id = 1475811670
    workflow = ".github/workflows/dev-household-readiness.yml"
    job = "Observe household DEV readiness"
    probe_step = "Capture the current release and four readiness responses"


class Runtime:
    def __init__(self, worker_get, github_get):
        self.worker_get = worker_get
        self.github_get = github_get

    def current(self, manifest, manifest_digest, now):
        worker = identity.worker_settings(manifest, self.worker_get)
        audit.require(worker["settingsSha256"] == os.environ["JEMS_DEV_READINESS_WORKER_CONFIG_SHA256"],
                      "Worker differs from the separately approved configuration")
        return worker, funding.load(manifest, manifest_digest, now, self.github_get)

    def immutable(self, manifest, cloud, site, worker):
        # The private build receipts are untrusted locators. Verify both original Cloud Builds,
        # their recipes, Git archive hashes, exact outputs and current registry digests.
        from dev_images import verify_release_images
        receipts = [audit.read_json(os.environ[k]) for k in ("JEMS_DEV_APP_BUILD_RECEIPT", "JEMS_DEV_SERVICES_BUILD_RECEIPT")]
        builds = verify_release_images(manifest, cloud, receipts)["builds"]
        sandbox, = [b for b in builds if "sandbox" in b["images"]]
        audit.require(sandbox["sourceSha"] == worker["sandboxSourceSha"], "Worker sandbox build source mismatch")
        statement = identity.signed_sandbox(cloud, manifest["images"]["sandbox"], sandbox["buildId"])
        return identity.frontend(manifest, site), {"buildId": sandbox["buildId"], "statementSha256": statement}


def enrolled_job(run, job, producer):
    actor = {"id": 356692244, "login": "jzwyrzyk"}
    return (all(all(run.get(key, {}).get(k) == v for k, v in actor.items()) for key in ("actor", "triggering_actor"))
            and job.get("runner_group_name") == "jems-dev-household-acceptance"
            and job.get("runner_id") == producer.runner_id and job.get("runner_group_id") == producer.runner_group_id
            and {"self-hosted", "jems-dev-household-acceptance"}.issubset(job.get("labels", [])))


def release_fields(expected, manifest):
    return {**expected, "familyReleaseIdentitySha256": None,
            "sandboxSha256": manifest["images"]["sandbox"].split("@sha256:")[1]}


def observation(release, entry, worker, funding, status, start, finish, probe, sandbox):
    audit.require(audit.hexadecimal(probe, 40) and all(row["available"] is True for row in status.values())
                  and set(status) == {"conversation", "generation", "dictation", "narration"}, "Four live capabilities required")
    return {"version": 1, "scope": SCOPE, **CELL, "sourceSha": release["sourceSha"], "probeSha": probe,
            "entrySha256": entry, "release": release, "releaseIdentitySha256": audit.validate_identity(release),
            "workerSettingsSha256": worker["settingsSha256"], "retainedAllowance": funding,
            "statuses": status, "startedAt": start, "finishedAt": finish, "sandboxBuild": sandbox}


def authenticate(api, producer, run_id, *, expected, entry, worker, funding, status, now):
    from dev_images import UUID
    audit.require(type(producer) is Producer and audit.integer(producer.runner_id) and audit.integer(producer.runner_group_id, 2)
                  and audit.hexadecimal(producer.probe_sha, 40), "Independently installed private producer required")

    def check(report, _, source, current_entry):
        # Only the two heavy immutable measurements (complete serving inventory and signed sandbox
        # build) are taken from the protected source. Fresh local readbacks bind the same live tuple.
        release = {**expected, "frontendSha256": report["release"]["frontendSha256"]}
        sandbox = report["sandboxBuild"]
        audit.keys(sandbox, {"buildId", "statementSha256"}, "signed build")
        audit.require(isinstance(sandbox["buildId"], str) and UUID.fullmatch(sandbox["buildId"])
                      and audit.hexadecimal(sandbox["statementSha256"], 64), "Invalid signed build identity")
        wanted = observation(release, current_entry, worker, funding, status, report["startedAt"], report["finishedAt"],
                             producer.probe_sha, sandbox)
        audit.require(audit.integer(report["startedAt"]), "Invalid observation time")
        expires = min(report["startedAt"] + 300_000, release["allowanceExpiresAt"], identity.month_expires(report["startedAt"]))
        audit.require(type(report.get("version")) is int and audit.digest(report) == audit.digest(wanted)
                      and source == release["sourceSha"] and now < expires,
                      "Foreign, unavailable, substituted or expired readiness evidence")
        return {"release": release, "observedAt": report["finishedAt"],
                "expiresAt": expires,
                "sandboxBuild": sandbox}

    result = workshop.read_workshop_run(api, producer, run_id, application_sha=expected["sourceSha"],
                                        current_entry_sha256=entry, now=now, job_matches=enrolled_job, verify_report=check,
                                        artifact_prefix="dev-household-readiness", member="readiness.json")
    bound = result["verifiedSteps"]
    return bound["release"], {**CELL, "observedAt": bound["observedAt"], "expiresAt": bound["expiresAt"],
                               "releaseIdentitySha256": audit.validate_identity(bound["release"]), "statuses": status,
                               "retainedAllowance": funding, "sandboxBuild": bound["sandboxBuild"],
                               "receipt": {**result["receipt"], "controllerSha": producer.controller_sha,
                                           "probeSha": producer.probe_sha}}
