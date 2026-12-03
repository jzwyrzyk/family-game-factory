"""Household DEV identity from serving bytes, worker settings and signed Cloud Build evidence."""
import base64
import calendar
from concurrent.futures import ThreadPoolExecutor
import datetime
import hashlib
import http.client
from pathlib import Path
import re
import resource
import subprocess
import tarfile
import tempfile

import bundle
import dev_experience as audit
from production_gate import json_bytes

WORKER = "family-game-factory-lab/family-game-factory-worker-dev"
VARIABLES = ("JEMS_DEV_ENABLED", "JEMS_DEV_WORKER_SHA", "JEMS_DEV_REPOSITORY", "JEMS_DEV_REPOSITORY_ID", "JEMS_DEV_WORKER_CONFIG")
ENVIRONMENTS = ("jems-dev-generation", "jems-dev-sandbox", "jems-dev-infrastructure", "jems-dev-quality")
KEY = "projects/verified-builder/locations/global/keyRings/attestor/cryptoKeys/google-hosted-worker/cryptoKeyVersions/1"
DYNAMIC = {"factory-config.json", "jems-dev.json", "jems-dev.css", "sw.js"}


def worker_settings(manifest, get):
    w = manifest["worker"]
    audit.require(w["repository"] == WORKER and str(w["repositoryId"]) == "1476797549" and str(w["ownerId"]) == "357047835",
                  "Isolated DEV worker required")
    root = "repos/" + WORKER
    settings = {}
    for key in VARIABLES:
        row = get(root + "/actions/variables/" + key)
        audit.require(row.get("name") == key and isinstance(row.get("value"), str), "Missing worker setting")
        settings[key] = row["value"]
    audit.require([settings[k] for k in VARIABLES[:-1]] == ["true", w["sha"], WORKER, str(w["repositoryId"])],
                  "Inactive or substituted worker")
    for name in ENVIRONMENTS:
        page = get(root + "/environments/" + name + "/variables?per_page=100")
        rows = page.get("variables")
        audit.require(isinstance(rows, list) and type(page.get("total_count")) is int
                      and len(rows) == page["total_count"] <= 100
                      and all(row["name"] not in settings or row["value"] == settings[row["name"]] for row in rows),
                      "Worker environment changed a protected setting")
    config = json_bytes(settings[VARIABLES[-1]].encode())
    audit.require(type(config.get("version")) is int and config["version"] == 1 and config.get("environment") == "development"
                  and config.get("generationEnabled") is True and manifest["generationEnabled"] is True
                  and all(config.get(k) == manifest[k] for k in ("projectId", "projectNumber", "region", "sourceSha"))
                  and config.get("sandboxImage") == manifest["images"]["sandbox"]
                  and audit.hexadecimal(config.get("sandboxSourceSha"), 40)
                  and config.get("worker") == {k: w[k] for k in ("repository", "repositoryId", "ownerId", "workflow", "sha", "runnerGroupId")},
                  "Active worker sandbox or reviewed runtime mismatch")
    return {"settingsSha256": audit.digest(config), "sandboxSourceSha": config["sandboxSourceSha"]}


def asset_path(name):
    bundle.safe_path(name)
    audit.require(name.split("/")[0] not in {"v1", "health", "auth", "beta"}, "API route in frontend inventory")


def image_files(archive):
    files = {}
    total = 0
    with tarfile.open(archive, "r:") as tar:
        for item in tar:
            name = item.name.removeprefix("./").rstrip("/")
            if name in ("app", "app/site"):
                audit.require(item.isdir(), "Unexpected image site root")
            if not name.startswith("app/site/") or item.isdir():
                continue
            name = name[len("app/site/"):]
            asset_path(name)
            audit.require(item.isfile() and not item.linkname and not item.sparse and name not in files
                          and 0 <= item.size <= bundle.MAX_FILE_BYTES, "Unsafe or duplicate site member")
            total += item.size
            audit.require(len(files) < bundle.MAX_FILES and total <= bundle.MAX_BYTES, "Oversized image site")
            raw = tar.extractfile(item).read(item.size + 1)
            audit.require(len(raw) == item.size, "Truncated image site")
            files[name] = bundle.digest(raw)
    audit.require({"index.html", "build-info.json", "sw.js", "factory-config.json"} <= files.keys(),
                  "Incomplete app image inventory")
    return files


def frontend(manifest, site):
    with tempfile.TemporaryDirectory(prefix="jems-dev-site-") as temp:
        archive = Path(temp) / "rootfs.tar"
        subprocess.run(["crane", "export", "--platform=linux/amd64", manifest["images"]["app"], str(archive)],
                       check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=180, preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (2**31, 2**31)))
        files = image_files(archive)
    def observe(name):
        raw = site.get_asset(name)
        entry = bundle.inspect_bytes(name, raw)
        if name not in DYNAMIC and not name.endswith(".html"):
            audit.require(entry["sha256"] == files[name], "Serving frontend differs from immutable image")
        return entry
    # Dynamic DEV HTML/worker/config are runtime transforms. Hash the actual served bytes for every path.
    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(observe, sorted(files.keys() | DYNAMIC)))
    audit.require(sum(row["bytes"] for row in rows) <= bundle.MAX_BYTES, "Oversized served site")
    return audit.digest(rows)


def month_at(now):
    return datetime.datetime.fromtimestamp(now / 1000, datetime.timezone.utc).strftime("%Y-%m")


def month_expires(now):
    year, month = map(int, month_at(now).split("-"))
    return calendar.timegm((year + (month == 12), month % 12 + 1, 1, 0, 0, 0)) * 1000


def retained_allowance(manifest, fingerprint, now):
    month = month_at(now)
    document = "projects/jems-jzw-dev/databases/(default)/documents/factoryWorkspaces/dev-synthetic/providerAllowances/" + month + "-" + fingerprint
    fields = ("manifestSha256", "capabilities", "month", "allowance")
    token = subprocess.check_output(["gcloud", "auth", "print-access-token", "--quiet"], stderr=subprocess.DEVNULL, timeout=20).decode().strip()
    audit.require(re.fullmatch(r"[a-zA-Z0-9._~-]{20,8192}", token), "Existing operator credential required")
    conn = http.client.HTTPSConnection("firestore.googleapis.com", timeout=15)
    try:
        conn.request("GET", "/v1/" + document + "?" + "&".join("mask.fieldPaths=" + f for f in fields),
                     headers={"Authorization": "Bearer " + token})
        response = conn.getresponse()
        audit.require(response.status == 200, "Retained allowance unavailable")
        raw = response.read(8193)
        audit.require(len(raw) <= 8192, "Unexpected allowance response")
        row = json_bytes(raw)
    finally:
        conn.close()
    audit.require(row.get("name") == document, "Foreign allowance")
    values = row["fields"]
    audit.keys(values, set(fields), "allowance")
    limit = values["allowance"].get("integerValue")
    audit.require(isinstance(limit, str) and re.fullmatch(r"[1-9][0-9]{0,8}", limit)
                  and int(limit) <= manifest["budget"]["totalMicroUsd"] and now < manifest["budget"]["expiresAt"]
                  and values["month"] == {"stringValue": month} and values["manifestSha256"] == {"stringValue": fingerprint}
                  and values["capabilities"] == {"stringValue": "full-synthetic-ai"}, "Wrong allowance scope or expiry")
    return {"month": month, "allowanceMicroUsd": int(limit), "documentSha256": audit.digest(row)}


def signed_sandbox(cloud, image, build_id):
    metadata = cloud.run("artifacts", "docker", "images", "describe", image, "--show-provenance")
    audit.require(metadata["image_summary"]["fully_qualified_digest"] == image, "Foreign signed image")
    image_name, digest = image.split("@sha256:")
    envelopes = [r["envelope"] for r in metadata["provenance_summary"]["provenance"]
                 if r.get("resourceUri") == "https://" + image and r.get("kind") == "BUILD" and
                 any(s.get("keyid") == KEY for s in r.get("envelope", {}).get("signatures", []))]
    audit.require(1 <= len(envelopes) <= 8, "Google-hosted build signature required")
    matched = []
    for env in envelopes:
        payload_type = b"application/vnd.in-toto+json"
        audit.require(env.get("payloadType") == payload_type.decode(), "Invalid DSSE payload type")
        raw = base64.b64decode(env["payload"], altchars=b"-_", validate=True)
        statement = json_bytes(raw)
        run = statement.get("predicate", {}).get("runDetails", {})
        invocations = {f"https://cloudbuild.googleapis.com/v1/projects/{project}/locations/us-east5/builds/{build_id}"
                       for project in ("jems-jzw-dev", "300049441641")}
        if run.get("metadata", {}).get("invocationId") not in invocations:
            continue
        audit.require(statement.get("_type") == "https://in-toto.io/Statement/v1"
                      and statement.get("predicateType") == "https://slsa.dev/provenance/v1"
                      and run.get("builder", {}).get("id") == "https://cloudbuild.googleapis.com/GoogleHostedWorker"
                      and {"name": "https://" + image_name, "digest": {"sha256": digest}} in statement["subject"],
                      "Wrong signed sandbox subject or builder")
        sigs = [s["sig"] for s in env["signatures"] if s.get("keyid") == KEY]
        audit.require(len(sigs) == 1, "Ambiguous sandbox signature")
        pae = b"DSSEv1 " + str(len(payload_type)).encode() + b" " + payload_type + b" " + str(len(raw)).encode() + b" " + raw
        with tempfile.TemporaryDirectory(prefix="jems-dev-provenance-") as temp:
            key, sig = Path(temp) / "public.pem", Path(temp) / "signature"
            sig.write_bytes(base64.b64decode(sigs[0], altchars=b"-_", validate=True))
            subprocess.run(["gcloud", "kms", "keys", "versions", "get-public-key", "1", "--project=verified-builder",
                            "--location=global", "--keyring=attestor", "--key=google-hosted-worker", "--output-file", str(key), "--quiet"],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
            subprocess.run(["openssl", "dgst", "-sha256", "-verify", str(key), "-signature", str(sig)],
                           input=pae, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        matched.append(hashlib.sha256(raw).hexdigest())
    audit.require(len(matched) == 1, "Unique verified sandbox build statement required")
    return matched[0]
