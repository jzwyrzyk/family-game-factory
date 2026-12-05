"""Collect bounded observations from persistent DEV in an already authorized private operator context.

Only first-attempt run IDs can come from a submitter. The operator owns the manifest pin,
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
import tarfile
import tempfile
import time
import zipfile
from urllib.parse import quote, urlsplit

import bundle
import dev_experience as audit
import dev_workshop_evidence as workshop
import dev_android_evidence as android
import dev_readiness_evidence as funded
import dev_operational_receipt as operations
import dev_studio_evidence as studio
import dev_readiness_identity as identity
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
        return self._get(path, limit, api=api, anonymous=anonymous)

    def get_asset(self, name):
        identity.asset_path(name)
        return self._get("/" + quote(name, safe="/"), bundle.MAX_FILE_BYTES)

    def _get(self, path, limit, *, api=False, anonymous=False):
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
        states[name] = validate_status(name, json_bytes(site.get(route)))
    return states


def validate_status(name, row):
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
    return row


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


def read_worker_setting(endpoint):
    root = "repos/" + identity.WORKER
    routes = {root + "/actions/variables/" + key for key in identity.VARIABLES}
    routes |= {root + "/environments/" + name + "/variables?per_page=100" for name in identity.ENVIRONMENTS}
    audit.require(endpoint in routes, "Unknown worker setting read")
    return github_json(endpoint, 512 * 1024)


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
            actions=None, worker_api=None, android_run=None, android_producer=None, android_actions=None,
            capture_probe=None, readiness_run=None, readiness_producer=None, readiness_actions=None, runtime=None,
            studio_run=None, studio_producer=None, studio_actions=None, studio_worker_get=None,
            operations_run=None, operations_producer=None, operations_actions=None,
            clock=lambda: time.time_ns() // 1_000_000):
    validate(manifest, release=True)
    audit.require(fingerprint(manifest) == installed_manifest_sha256 and manifest["projectId"] == "jems-jzw-dev"
                  and manifest["projectNumber"] == "300049441641" and manifest["region"] == "us-east5",
                  "Protected DEV manifest mismatch")
    audit.require(workshop_run is None or (audit.integer(workshop_run) and producer is not None and actions is not None),
                  "Expected only a first-attempt run ID and installed observer policy")
    audit.require(operations_run is None or capture_probe is None, "Operations intake requires collection mode")
    source = manifest["sourceSha"]
    before = verify_serving(manifest, cloud)
    worker = worker_identity(manifest["worker"], worker_api) if worker_api else None
    entry = entry_identity(site, source)
    complete = capture_probe is not None or readiness_run is not None
    audit.require(studio_run is None or (readiness_run is not None and audit.integer(studio_run) and
                  studio_producer is not None and studio_actions is not None and studio_worker_get is not None),
                  "Attended Studio requires a fresh independent household readiness proof")
    if complete:
        audit.require(runtime is not None and worker is not None and site.session is not None
                      and not (capture_probe is not None and readiness_run is not None),
                      "Authorized household session, worker and operator readback required")
        settings, funding = runtime.current(manifest, installed_manifest_sha256, clock())
        if capture_probe is not None:
            frontend, signed_build = runtime.immutable(manifest, cloud, site, settings)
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
    def check_current():
        audit.require(verify_serving(manifest, cloud) == before and entry_identity(site, source) == entry,
                      "DEV changed during observation")
        if worker is not None:
            audit.require(worker_identity(manifest["worker"], worker_api) == worker, "Worker changed during collection")
        if complete:
            audit.require(runtime.current(manifest, installed_manifest_sha256, clock()) == (settings, funding),
                          "Worker settings or funding changed during observation")

    if readiness_run is None:
        check_current()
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
        for name, steps in (("navigation-and-safe-exits", workshop.STEPS[:1]), ("original-art-drafts-and-keep", observed["verifiedSteps"][1:])):
            evidence.append({"requirement": name, "proof": "deployed-ui", "scope": observed["scope"],
                             "steps": steps, "receipt": observed["receipt"]})
    if native:
        for name, steps in (("navigation-and-safe-exits", [workshop.STEPS[0]]),
                            ("original-art-drafts-and-keep", native["verifiedSteps"][3:])):
            evidence.append({"requirement": name, "proof": "physical-android-tablet", "scope": native["scope"],
                             "steps": steps, "receipt": native["receipt"]})
    verified = []
    release_digest = None
    if complete:
        scoped = funded.release_fields(expected, manifest)
        if capture_probe is not None:
            return funded.observation({**scoped, "frontendSha256": frontend}, entry, settings, funding, status,
                                      started, finished, capture_probe, signed_build)
        audit.require(readiness_producer is not None and readiness_actions is not None and audit.integer(readiness_run),
                      "Installed readiness producer and first attempt required")
        expected, proof = funded.authenticate(readiness_actions, readiness_producer, readiness_run, expected=scoped,
                                              entry=entry, worker=settings, funding=funding, status=status, now=now)
        check_current()
        audit.require(readiness(site) == status, "Readiness changed during receipt intake")
        last = clock()
        audit.require(now <= last < proof["expiresAt"] and last - started < 300_000,
                      "Receipt or independent readback expired during intake")
        release_digest = audit.validate_identity(expected)
        if observed and producer.machine_observer and observed["verifiedSteps"] == workshop.REVISION_STEPS:
            audit.require(workshop_run != readiness_run and producer.repository == readiness_producer.repository
                          and producer.repository_id == readiness_producer.repository_id
                          and producer.controller_sha == readiness_producer.controller_sha
                          and producer.workflow == ".github/workflows/dev-workshop.yml"
                          and producer.job == "Persistent DEV browser" and producer.probe_step == "Run reviewed machine-authenticated drawing probe"
                          and proof["observedAt"] <= observed["startedAt"] <= observed["finishedAt"] <= last,
                          "The current release readiness observation must precede the enrolled drawing workshop")
            verified.append({"surface":"household-dev", "requirement":"original-art-drafts-and-keep", "proof":"deployed-ui",
                             "releaseIdentitySha256":release_digest, "observedAt":observed["finishedAt"],
                             "expiresAt":proof["expiresAt"], "receipt":observed["receipt"]})
        if native and native["verifiedSteps"] == android.REVISION_STEPS:
            audit.require(android_run != readiness_run and android_producer.repository == readiness_producer.repository
                          and android_producer.repository_id == readiness_producer.repository_id
                          and android_producer.controller_sha == readiness_producer.controller_sha
                          and proof["observedAt"] <= native["startedAt"] <= native["finishedAt"] <= last,
                          "The current release readiness observation must precede the enrolled Android workshop")
            verified.append({"surface":"household-dev", "requirement":"original-art-drafts-and-keep",
                             "proof":"physical-android-tablet", "releaseIdentitySha256":release_digest,
                             "observedAt":native["finishedAt"], "expiresAt":proof["expiresAt"], "receipt":native["receipt"]})
        if studio_run is not None:
            observed_studio = studio.authenticate(studio_actions, studio_producer, studio_run, release=expected, entry=entry,
                settings=settings["settingsSha256"], sandbox=proof["sandboxBuild"], get=studio_worker_get, now=last)
            check_current()
            audit.require(clock() < proof["expiresAt"], "Fresh readiness expired during Studio receipt intake")
            verified.append(observed_studio)
        verified.append(proof)
    operations_status = {"status": "outstanding"}
    if operations_run is not None:
        audit.require(operations_producer is not None and operations_actions is not None, "Operations enrollment required")
        operations_status = operations.authenticate(operations_actions, operations_producer, operations_run,
            source=source, entry=entry, manifest=installed_manifest_sha256, serving=audit.digest(before), now=clock())
        check_current()
        last = clock()
        audit.require(0 <= last - operations_status["observedAt"] < operations.FRESH_MS, "Expired operations status")
        if complete:
            audit.require(last < proof["expiresAt"], "Readiness expired during operations intake")
    catalog = audit.catalog()
    inventory = [{"requirement": row["id"], "surface": row["surface"], "proof": kind, "requires": NEEDS[kind],
                  "partialObservation": any(e["requirement"] == row["id"] and e["proof"] == kind for e in evidence)}
                 for row in catalog["requirements"] if row["surface"] != "external-family-release" for kind in row["proofs"]
                 if not any((row["surface"], row["id"], kind) == (p["surface"], p["requirement"], p["proof"]) for p in verified)]
    verified_journeys = [row["id"] for row in catalog["requirements"] if row["surface"] != "external-family-release"
                         and not any(cell["requirement"] == row["id"] for cell in inventory)]
    return {"schemaVersion": 1, "scope": "full-dev-experience", "catalogueSha256": audit.digest(catalog),
            "observedReleaseFields": expected, "unverifiedReleaseFields": sorted(audit.IDENTITY_FIELDS - set(expected)),
            "observedEntrySha256": entry, "releaseIdentitySha256": release_digest, "verifiedProofs": verified,
            "verifiedJourneys": verified_journeys, "observations": evidence, "outstandingProofs": inventory,
            "permanentOperations": operations_status,
            "functionalAcceptanceVerified": bool(verified) and not inventory and bool(expected.get("familyReleaseIdentitySha256"))
                                          and operations_status["status"] == "verified",
            "authorizesMutation": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, help="Private reviewed DEV manifest")
    parser.add_argument("--read-worker", action="store_true", help="Use existing private worker contents-read access to check its pinned refs")
    parser.add_argument("--studio-run", type=int, help="Original attended Studio run, with a separate current --readiness-run")
    parser.add_argument("--workshop-run", type=int, help="First-attempt run ID from the independently pinned private machine workshop")
    parser.add_argument("--android-run", type=int, help="First-attempt run ID from the independently installed physical tablet producer")
    parser.add_argument("--operations-run", type=int, help="Original operational qualification run for the serving release")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--capture-readiness", action="store_true", help="Produce the enrolled private observer's typed household report")
    mode.add_argument("--readiness-run", type=int, help="Authenticate the installed household observer's first-attempt run")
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
        complete = args.capture_readiness or args.readiness_run is not None
        readiness_producer = readiness_actions = None
        if args.readiness_run is not None:
            readiness_producer = funded.Producer(os.environ["JEMS_DEV_READINESS_CONTROLLER_SHA"], os.environ["JEMS_DEV_READINESS_PROBE_SHA"],
                                                 int(os.environ["JEMS_DEV_READINESS_RUNNER_ID"]), int(os.environ["JEMS_DEV_READINESS_RUNNER_GROUP_ID"]))
            readiness_actions = WorkshopActions(readiness_producer, args.readiness_run)
        studio_producer = studio_actions = None
        if args.studio_run is not None:
            audit.require(readiness_producer is not None, "Fresh --readiness-run is required")
            studio_producer = studio.Producer(readiness_producer.controller_sha, readiness_producer.probe_sha,
                                              readiness_producer.runner_id, readiness_producer.runner_group_id)
            studio_actions = WorkshopActions(studio_producer, args.studio_run)
        operations_producer = operations_actions = None
        if args.operations_run is not None:
            prefix = "JEMS_DEV_OPERATIONS_"
            enrollment = {name: os.environ[prefix + name.upper()] for name in
                          ("repository", "repository_id", "controller_sha", "workflow", "job", "probe_step",
                           "actor_id", "runner_id", "runner_group_id")}
            for name in ("repository_id", "actor_id", "runner_id", "runner_group_id"):
                enrollment[name] = int(enrollment[name])
            operations_producer = operations.Producer(**enrollment)
            operations_actions = WorkshopActions(operations_producer, args.operations_run)
        result = collect(manifest, os.environ["JEMS_DEV_APPROVED_MANIFEST_SHA256"], OperatorReadback(manifest), site,
                         operations_run=args.operations_run, operations_producer=operations_producer, operations_actions=operations_actions,
                         workshop_run=args.workshop_run, producer=producer, actions=actions,
                         android_run=args.android_run, android_producer=android_producer, android_actions=android_actions,
                         worker_api=read_worker_github if args.read_worker or complete else None,
                         runtime=funded.Runtime(read_worker_setting, github_get) if complete else None,
                         capture_probe=os.environ["JEMS_DEV_READINESS_PROBE_SHA"] if args.capture_readiness else None,
                         readiness_run=args.readiness_run, readiness_producer=readiness_producer, readiness_actions=readiness_actions,
                         studio_run=args.studio_run, studio_producer=studio_producer, studio_actions=studio_actions,
                         studio_worker_get=lambda path: github_json(path, 2 * 1024 * 1024))
        print(json.dumps(result, indent=2))
        return 0 if args.capture_readiness or result["functionalAcceptanceVerified"] else 2
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, DevError, OSError, subprocess.SubprocessError, http.client.HTTPException, zipfile.BadZipFile, tarfile.TarError):
        print("DEV_JOURNEY_COLLECTION_INCOMPLETE", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
