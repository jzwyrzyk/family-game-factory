"""Collect bounded observations from persistent DEV in an already authorized private operator context.

Only the workshop run ID can come from a submitter. The operator owns the manifest pin,
API transports, installation policy and clock. Public PR jobs only test this code.
"""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import resource
import subprocess
import sys
import tempfile
import time
import zipfile
from urllib.parse import urlsplit

import dev_experience as audit
import dev_workshop_evidence as workshop
import dev_android_evidence as android
from production_gate import json_bytes
from github import GitHub

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deployment"))
from dev_contract import DevError, fingerprint, read_manifest, validate
from dev_provider_allowance import OperatorReadback, verify_serving

HOST = "jems-dev-app-300049441641.us-east5.run.app"
ORIGIN = "https://" + HOST
STATUS = {
    "conversation": "/v1/coach/status", "generation": "/v1/builder/status",
    "dictation": "/v1/coach/audio/status", "narration": "/v1/coach/narration/status",
}
METADATA = {"/jems-dev.json": 4096, "/build-info.json": 65536, "/factory-config.json": 4096, "/": 512 * 1024}
ENTRY = re.compile(r"/assets/index-[A-Za-z0-9_-]+\.(?:js|css)\Z")
# These scopes describe the evidence required by the existing inventory. They are never
# observations, positive claims, producer identifiers or permission to collect family data.
NEEDS = {
    "deployed-ui": "observed complete journey on authenticated serving UI",
    "current-readiness": "fresh four-capability readback, retained against current release",
    "live-studio-ui": "connected Studio actions and resulting game, revision and provider receipts",
    "live-voice-ui": "connected voice input/output, cancellation and provider receipts",
    "physical-ipad-safari": "independently witnessed iPad Safari operation",
    "physical-android-tablet": "independently witnessed physical Android tablet operation",
    "physical-desktop": "independently witnessed physical desktop operation",
    "deployed-recovery": "observed interruption, retained state and recovery on the deployed surface",
    "operational-receipt": "protected operational run with tested admission, denial and recovery",
    "native-copy-chromium": "verified native and derivative copies on Chromium",
    "native-copy-webkit": "verified native and derivative copies on WebKit",
    "fresh-device-recovery": "cross-device restoration of all promised domains with audience isolation",
    "source-unavailable-recovery": "independent restore, reference closure and erasure exclusions",
    "observed-coaching-quality": "independent human evaluation of the observed conversation",
}


class DevSite:
    """No configurable destination, redirects, automatic retries, proxy or browser session renewal."""
    def __init__(self, iap_token, session=None):
        audit.require(isinstance(iap_token, str) and re.fullmatch(r"[a-zA-Z0-9_.-]{20,8192}", iap_token),
                      "Short-lived IAP credential required")
        audit.require(session is None or (isinstance(session, str) and re.fullmatch(r"[a-zA-Z0-9_.-]{20,8192}", session)),
                      "Existing trusted synthetic session required")
        self.iap_token = iap_token
        self.session = session

    def get(self, path, *, anonymous=False):
        api = path in STATUS.values()
        limit = METADATA.get(path)
        if api:
            audit.require(self.session is not None, "Existing trusted synthetic session required")
            limit = 4096
        elif ENTRY.fullmatch(path):
            limit = 16 * 1024 * 1024
        audit.require(limit and (not anonymous or path == "/jems-dev.json"), "Unreviewed request")
        headers = {"Cache-Control": "no-cache", "Accept-Encoding": "identity"}
        if not anonymous:
            headers["Authorization"] = "Bearer " + self.iap_token
        if api:
            headers["Cookie"] = "factory_session=" + self.session
        conn = http.client.HTTPSConnection(HOST, timeout=20)
        try:
            conn.request("GET", path, headers=headers)
            res = conn.getresponse()
            if anonymous:
                if res.status in (302, 303, 307):
                    target = urlsplit(res.getheader("Location") or "")
                    audit.require(target.scheme == "https" and target.netloc == "accounts.google.com", "Anonymous boundary unverified")
                else:
                    audit.require(res.status in (401, 403), "Anonymous boundary unverified")
                return None
            audit.require(res.status == 200, "Protected DEV read denied or unavailable")
            raw = res.read(limit + 1)
            audit.require(0 < len(raw) <= limit, "Invalid protected response size")
            return raw
        finally:
            conn.close()


def entry_identity(site, source):
    """Independently recompute the exact bounded byte fingerprint of the existing workshop producer."""
    site.get("/jems-dev.json", anonymous=True)
    dev, build, config, shell = (site.get(p) for p in METADATA)
    expected = {"version": 1, "environment": "development", "sourceSha": source, "adultsOnly": True,
                "syntheticProfilesOnly": True, "experiences": ["child", "adult"], "backendStatus": "check-authorized-readiness"}
    info, marker = json_bytes(build), json_bytes(dev)
    audit.require(isinstance(marker, dict) and isinstance(info, dict), "Invalid serving metadata")
    if "readOnlyWorkshop" in marker:
        expected["readOnlyWorkshop"] = True
    audit.require(marker == expected and type(marker["version"]) is int and marker["adultsOnly"] is True
                  and marker["syntheticProfilesOnly"] is True and marker.get("readOnlyWorkshop", True) is True,
                  "DEV entry marker mismatch")
    audit.require(info.get("environment") == "development" and info.get("dirty") is False and info.get("sha") == source,
                  "Serving source mismatch")
    remote = json_bytes(config)
    audit.require(isinstance(remote, dict) and remote == {"version": 1, "mode": "remote", "apiBaseUrl": ORIGIN,
                             "previewOrigin": ORIGIN.replace("-app-", "-preview-")} and type(remote["version"]) is int,
                  "Serving configuration mismatch")
    names = sorted(re.findall(r'(?:src|href)="(?:\./|/)?(assets/index-[a-zA-Z0-9_-]+\.(?:js|css))"', shell.decode("utf-8")))
    audit.require(2 <= len(names) <= 16 and len(names) == len(set(names))
                  and {name.split(".")[-1] for name in names} == {"js", "css"}, "Missing or ambiguous entry bundles")
    sha = lambda raw: hashlib.sha256(raw).hexdigest()
    entries = [[name, sha(site.get("/" + name))] for name in names]
    return audit.digest([sha(dev), sha(build), sha(config), sha(shell), entries])


def readiness(site):
    states = {}
    for name, route in STATUS.items():
        row = json_bytes(site.get(route))
        audit.require(isinstance(row, dict) and type(row.get("available")) is bool, "Invalid capability status")
        available = row["available"]
        if name == "generation":
            audit.keys(row, {"available", "reason"} | ({"modelPolicy"} if "modelPolicy" in row else set()), "generation")
            reason = row["reason"]
            audit.require(reason == "READY" if available else reason in ("UNAVAILABLE", "ALLOWANCE_REQUIRED"),
                          "Invalid generation status")
            if "modelPolicy" in row:
                model = row["modelPolicy"]
                audit.keys(model, {"configuredVersion", "activeVersion"} | ({"reason"} if isinstance(model, dict) and "reason" in model else set()), "model policy")
                audit.require(model["configuredVersion"] in ("legacy", "adult-astra-high-v1")
                              and model["activeVersion"] == (model["configuredVersion"] if available else None)
                              and ("reason" not in model or not available and model["reason"] == "MODEL_POLICY_UNAVAILABLE"),
                              "Invalid generation policy")
        else:
            audit.keys(row, {"available", "mode"}, name)
            mode = {"conversation": "model", "dictation": "private", "narration": "natural"}[name]
            audit.require(row["mode"] == (mode if available else "unavailable"), "Fixture or mismatched provider mode")
        states[name] = row
    return states


def worker_identity(worker, github):
    """Read the same lightweight tag, protected main and commit used by the DEV dispatcher."""
    root = "repos/" + worker["repository"]
    meta = github(root)
    audit.require(meta.get("full_name") == worker["repository"] and meta.get("private") is True
                  and audit.integer(meta.get("id")) and meta.get("id") == int(worker["repositoryId"]) and meta.get("owner", {}).get("id") == int(worker["ownerId"])
                  and meta.get("default_branch") == "main", "DEV worker repository mismatch")
    sha = worker["sha"]
    for ref in ("heads/main", "tags/jems-dev-execution-" + sha):
        observed = github(root + "/git/ref/" + ref)
        value = observed.get("object", {})
        audit.require(observed.get("ref") == "refs/" + ref and value.get("type") == "commit" and value.get("sha") == sha,
                      "DEV worker ref mismatch")
    main = github(root + "/branches/main")
    audit.require(main.get("name") == "main" and main.get("protected") is True and main.get("commit", {}).get("sha") == sha,
                  "DEV worker main unprotected or superseded")
    return sha


def read_worker_github(endpoint):
    # The CLI's selected repository, route and hostname are closed. The caller's
    # existing private contents-read permission is sufficient; issue no token.
    root = "repos/family-game-factory-lab/family-game-factory-worker-dev"
    audit.require(endpoint in (root, root + "/git/ref/heads/main", root + "/branches/main")
                  or re.fullmatch(re.escape(root) + "/git/ref/tags/jems-dev-execution-[0-9a-f]{40}", endpoint),
                  "Unknown DEV worker read")
    return github_json(endpoint, 65536)


def github_get(endpoint, output, limit):
    env = {k: os.environ[k] for k in ("PATH", "HOME", "GH_CONFIG_DIR", "GH_TOKEN", "GITHUB_TOKEN",
                                      "HTTPS_PROXY", "NO_PROXY") if k in os.environ}
    env["GH_PROMPT_DISABLED"] = "1"
    subprocess.run(["gh", "api", "--hostname", "github.com", "--method", "GET", endpoint],
                   stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.DEVNULL, env=env, timeout=30,
                   check=True, preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit)))


def github_json(endpoint, limit):
    with tempfile.TemporaryFile() as output:
        github_get(endpoint, output, limit)
        output.seek(0)
        return json_bytes(output.read(limit))


class WorkshopActions:
    """Read-only Actions intake restricted to one installed repository and selected first-attempt run."""
    pages = GitHub.pages

    def __init__(self, producer, run):
        audit.require(re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", producer.repository) and audit.integer(run),
                      "Invalid protected workshop repository or run")
        self.root = "repos/" + producer.repository + "/actions/"
        self.run = str(run)

    def request(self, endpoint):
        path = endpoint.removeprefix(self.root)
        valid = (path == "runs/" + self.run or re.fullmatch(r"artifacts/[1-9][0-9]*", path)
                 or re.fullmatch("runs/" + self.run + r"/(?:artifacts|attempts/1/jobs)\?per_page=100&page=(?:[1-9]|1[0-9]|20)", path))
        audit.require(endpoint.startswith(self.root) and valid, "Unknown protected workshop read")
        return github_json(endpoint, 2 * 1024 * 1024)

    def download(self, artifact_id, destination):
        audit.require(audit.integer(artifact_id), "Invalid protected workshop artifact")
        with destination.open("xb") as output:
            github_get(self.root + "artifacts/" + str(artifact_id) + "/zip", output, 65536)


def collect(manifest, installed_manifest_sha256, cloud, site, *, workshop_run=None, producer=None,
            actions=None, worker_api=None, android_run=None, android_producer=None, android_actions=None, clock=lambda: time.time_ns() // 1_000_000):
    validate(manifest, release=True)
    audit.require(fingerprint(manifest) == installed_manifest_sha256 and manifest["projectId"] == "jems-jzw-dev"
                  and manifest["projectNumber"] == "300049441641" and manifest["region"] == "us-east5",
                  "Protected DEV manifest mismatch")
    audit.require(workshop_run is None or (audit.integer(workshop_run) and producer is not None and actions is not None),
                  "Expected only a first-attempt run ID and installed observer policy")
    source = manifest["sourceSha"]
    before = verify_serving(manifest, cloud)
    worker = worker_identity(manifest["worker"], worker_api) if worker_api else None
    entry = entry_identity(site, source)
    observed = None
    if workshop_run is not None:
        observed = workshop.authenticate_workshop(actions, producer, workshop_run, application_sha=source,
                                                 current_entry_sha256=entry, now=clock())
    native = None
    if android_run is not None:
        audit.require(audit.integer(android_run) and android_producer is not None and android_actions is not None,
                      "Independently installed Android producer required")
        native = android.authenticate_android(android_actions, android_producer, android_run, application_sha=source,
                                              current_entry_sha256=entry, now=clock())
    status = None
    started = clock()
    if site.session is not None:
        status = readiness(site)
    finished = clock()
    audit.require(verify_serving(manifest, cloud) == before and entry_identity(site, source) == entry,
                  "DEV changed during observation")
    if worker is not None:
        audit.require(worker_identity(manifest["worker"], worker_api) == worker, "Worker changed during collection")
    now = clock()
    audit.require(all(audit.integer(t) for t in (started, finished, now)) and started <= finished <= now
                  and now - started <= 300_000, "Stale or invalid observation window")
    expected = {"sourceSha": source, "deploymentManifestSha256": installed_manifest_sha256,
                "householdConfigurationSha256": audit.digest(before), "allowanceExpiresAt": manifest["budget"]["expiresAt"]}
    if worker is not None:
        expected["workerSha"] = worker
    evidence = []
    if status is not None:
        # Availability alone can never prove a paid job ran or that a human heard audio.
        configured = {"generation": manifest["generationEnabled"], **{name: manifest["coachEnvironment"].get(flag) == "true"
                      for name, flag in (("conversation","FACTORY_COACH_APPROVED"), ("dictation","FACTORY_COACH_AUDIO_APPROVED"),
                                        ("narration","FACTORY_NARRATION_APPROVED"))}}
        available = all(x["available"] for x in status.values())
        audit.require(all(not status[k]["available"] or enabled for k, enabled in configured.items()), "Readiness contradicts reviewed configuration")
        audit.require(not any(x["available"] for x in status.values()) or now < expected["allowanceExpiresAt"],
                      "Readiness contradicts expired allowance")
        evidence.append({"requirement": "current-paid-capabilities", "proof": "current-readiness",
                         "scope": "authenticated-service-readiness", "allFourReportAvailable": available, "statuses": status,
                         "startedAt": started, "finishedAt": finished})
    if observed:
        for name, steps in (("navigation-and-safe-exits", workshop.STEPS[:1]), ("original-art-drafts-and-keep", workshop.STEPS[1:])):
            evidence.append({"requirement": name, "proof": "deployed-ui", "scope": observed["scope"],
                             "steps": steps, "receipt": observed["receipt"]})
    if native:
        for name, steps in (("navigation-and-safe-exits", [workshop.STEPS[0]]),
                            ("original-art-drafts-and-keep", android.STEPS[3:])):
            evidence.append({"requirement": name, "proof": "physical-android-tablet", "scope": native["scope"],
                             "steps": steps, "receipt": native["receipt"]})
    catalog = audit.catalog()
    inventory = [{"requirement": row["id"], "surface": row["surface"], "proof": kind, "requires": NEEDS[kind],
                  "partialObservation": any(e["requirement"] == row["id"] and e["proof"] == kind for e in evidence)}
                 for row in catalog["requirements"] if row["surface"] != "external-family-release" for kind in row["proofs"]]
    return {"schemaVersion": 1, "scope": "full-dev-experience", "catalogueSha256": audit.digest(catalog),
            "observedReleaseFields": expected, "unverifiedReleaseFields": sorted(audit.IDENTITY_FIELDS - set(expected)),
            "observedEntrySha256": entry, "releaseIdentitySha256": None, "observations": evidence, "outstandingProofs": inventory,
            "functionalAcceptanceVerified": False, "authorizesMutation": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, help="Private reviewed DEV manifest")
    parser.add_argument("--read-worker", action="store_true", help="Use existing private worker contents-read access to check its pinned refs")
    parser.add_argument("--workshop-run", type=int, help="First-attempt run ID from the independently pinned private machine workshop")
    parser.add_argument("--android-run", type=int, help="First-attempt run ID from the independently installed physical tablet producer")
    args = parser.parse_args()
    try:
        manifest = read_manifest(args.manifest, release=True)
        site = DevSite(os.environ.pop("JEMS_UAT_IAP_TOKEN"), os.environ.pop("JEMS_DEV_TRUSTED_SESSION", None))
        producer = actions = None
        if args.workshop_run is not None:
            prefix = "JEMS_DEV_WORKSHOP_"
            producer = workshop.Producer(os.environ[prefix + "REPOSITORY"], int(os.environ[prefix + "REPOSITORY_ID"]),
                                         os.environ[prefix + "CONTROLLER_SHA"], os.environ[prefix + "WORKFLOW"],
                                         os.environ[prefix + "JOB"], os.environ[prefix + "STEP"], machine_observer=True)
            actions = WorkshopActions(producer, args.workshop_run)
        android_producer = android_actions = None
        if args.android_run is not None:
            android_producer = android.Producer(os.environ["JEMS_DEV_ANDROID_CONTROLLER_SHA"], os.environ["JEMS_DEV_ANDROID_PROBE_SHA"],
                                              int(os.environ["JEMS_DEV_ANDROID_RUNNER_ID"]), int(os.environ["JEMS_DEV_ANDROID_RUNNER_GROUP_ID"]))
            android_actions = WorkshopActions(android_producer, args.android_run)
        result = collect(manifest, os.environ["JEMS_DEV_APPROVED_MANIFEST_SHA256"], OperatorReadback(manifest), site,
                         workshop_run=args.workshop_run, producer=producer, actions=actions,
                         android_run=args.android_run, android_producer=android_producer, android_actions=android_actions,
                         worker_api=read_worker_github if args.read_worker else None)
        print(json.dumps(result, indent=2))
        return 2
    except (ValueError, KeyError, TypeError, DevError, OSError, subprocess.SubprocessError, http.client.HTTPException, zipfile.BadZipFile):
        print("DEV_JOURNEY_COLLECTION_INCOMPLETE", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
