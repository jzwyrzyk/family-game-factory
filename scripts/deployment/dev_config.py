#!/usr/bin/env python3
"""Render DEV-only config templates, or initialize fresh private signing keys.

No cloud access. A new output directory is required; existing files are never
overwritten. --initialize-private creates random keys only for a first DEV
installation. For a config update, additionally pass --existing-gateway so both
signing keys remain unchanged. Provider approvals are explicit operator inputs.
Files containing private material have mode 0600 in a directory with mode 0700.
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta
import json
import math
import os
import re
from pathlib import Path
import secrets
import sys
import time
from dev_contract import (DevError, fingerprint, native_origin, read_manifest, record,
                          reject_production, require, resource_summary)


def read_private(path: str) -> dict:
    try:
        data = Path(path).read_bytes()
        require(len(data) < 100_000, "DEV private input too large")
        value = json.loads(data)
        require(isinstance(value, dict), "DEV private input must be an object")
        reject_production(value)
        return value
    except (OSError, ValueError) as exc:
        raise DevError("Cannot read private DEV input; contents suppressed") from exc


PREMIUM_VERSION = "adult-astra-high-v1"
PREMIUM_MODELS = {"planning": "gpt-6.2-sol", "construction": "gpt-6.2-astra",
                  "review": "gpt-6.2-sol", "repair": "gpt-6.2-astra"}
PREMIUM_RATES = {"gpt-6.2-sol": (2, 10), "gpt-6.2-astra": (8, 40)}


def current_review(value) -> bool:
    try:
        at = date.fromisoformat(value)
        return at.isoformat() == value and date.today() - timedelta(days=31) < at <= date.today()
    except (ValueError, TypeError):
        return False


SYNTHETIC_PREMIUM_MODE = "jems-dev-adult-synthetic-standard-retention-v1"
SYNTHETIC_WINDOW_MS = 30 * 86400000
MAX_SAFE_INTEGER = 9007199254740991


def validate_synthetic_privacy(value: dict) -> dict:
    """Offline schema check only. It cannot mint runtime provider authority."""
    p = record(value, {"mode", "projectId", "projectNumber", "familyId", "workspace",
        "applicationSha", "workerSha", "startsAtUtcMs", "expiresAtUtcMs",
        "adultOnly", "syntheticDataOnly", "standardRetentionAcknowledged"},
        "synthetic DEV premium privacy")
    require(p["mode"] == SYNTHETIC_PREMIUM_MODE and
            (p["projectId"], p["projectNumber"], p["familyId"], p["workspace"]) ==
            ("jems-jzw-dev", "300049441641", "dev-synthetic", "dev-synthetic") and
            all(p[k] is True for k in ("adultOnly", "syntheticDataOnly", "standardRetentionAcknowledged")) and
            all(isinstance(p[k], str) and re.fullmatch(r"[a-f0-9]{40}", p[k])
                for k in ("applicationSha", "workerSha")) and
            all(type(p[k]) is int and 0 < p[k] <= MAX_SAFE_INTEGER
                for k in ("startsAtUtcMs", "expiresAtUtcMs")) and
            p["expiresAtUtcMs"] - p["startsAtUtcMs"] == SYNTHETIC_WINDOW_MS and
            int(time.time() * 1000) < p["expiresAtUtcMs"],
            "Exact adult-synthetic DEV premium privacy window required")
    return p


def bind_synthetic_privacy(p: dict, m: dict) -> None:
    """Bind rendered private configuration to the exact isolated DEV manifest."""
    validate_synthetic_privacy(p)
    w, b = m["worker"], m["budget"]
    require((m.get("environment"), m["projectId"], m["projectNumber"], m["region"]) ==
            ("development", "jems-jzw-dev", "300049441641", "us-east5") and
            "familyCoach" not in m and m["generationEnabled"] is True and
            p["applicationSha"] == m["sourceSha"] and p["workerSha"] == w["sha"] and
            (w["repository"], w["repositoryId"], w["ownerId"], w["workflow"]) ==
            ("family-game-factory-lab/family-game-factory-worker-dev", "1476797549",
             "357047835", "factory-private-dev.yml") and
            p["expiresAtUtcMs"] == b["expiresAt"] and
            type(b["totalMicroUsd"]) is int and 0 < b["totalMicroUsd"] <= 25_000_000 and
            type(b["maxJobMicroUsd"]) is int and b["maxJobMicroUsd"] == 1,
            "Synthetic premium privacy must match the exact bounded DEV manifest")


def premium_reservation(raw: dict) -> int:
    """Strict offline projection of the runtime's reviewed premium policy.

    Protected commissioning also invokes the exact serving application's TS
    validator/reservation, including its minimum prompt and capture bounds.
    """
    keys = {"version", "enabled", "approvalId", "maxRepairAttempts", "stages"}
    synthetic = "syntheticDevPrivacy" in raw
    record(raw, keys | ({"images"} if "images" in raw else set()) |
           ({"syntheticDevPrivacy"} if synthetic else set()), "premium approval")
    if synthetic:
        validate_synthetic_privacy(raw["syntheticDevPrivacy"])
    require(raw["version"] == PREMIUM_VERSION and raw["enabled"] is True and
            isinstance(raw["approvalId"], str) and re.fullmatch(r"[-a-zA-Z0-9._:]{1,100}", raw["approvalId"]) and
            type(raw["maxRepairAttempts"]) is int and raw["maxRepairAttempts"] in (1, 2),
            "Explicit premium generation approval required")
    stages = record(raw["stages"], set(PREMIUM_MODELS), "premium stages")
    costs = {}
    for stage, model in PREMIUM_MODELS.items():
        policy = record(stages[stage], {"model", "reasoningEffort", "maxInputTokens", "maxOutputTokens",
            "inputUsdPerMillion", "outputUsdPerMillion", "priceReviewedOn", "providerAccessReviewedOn",
            "lowDetailImageTokens", "zdrApproved"}, "premium stage")
        require(policy["model"] == model and policy["reasoningEffort"] == "high" and
                (policy["inputUsdPerMillion"], policy["outputUsdPerMillion"]) == PREMIUM_RATES[model] and
                all(type(policy[k]) in (int, float) for k in ("inputUsdPerMillion", "outputUsdPerMillion")) and
                type(policy["maxInputTokens"]) is int and 2000 <= policy["maxInputTokens"] <= 64000 and
                type(policy["maxOutputTokens"]) is int and 1000 <= policy["maxOutputTokens"] <=
                    (32000 if stage in ("construction", "repair") else 16000) and
                type(policy["lowDetailImageTokens"]) is int and 4096 <= policy["lowDetailImageTokens"] <= 64000 and
                policy["zdrApproved"] is (not synthetic) and current_review(policy["priceReviewedOn"]) and
                current_review(policy["providerAccessReviewedOn"]), "Premium model, pricing, privacy or token policy invalid")
        costs[stage] = math.ceil(policy["maxInputTokens"] * policy["inputUsdPerMillion"] +
                                 policy["maxOutputTokens"] * policy["outputUsdPerMillion"])
    art = 0
    if "images" in raw:
        image = raw["images"]
        image_keys = {"enabled", "approvalId", "model", "maxImages", "maxMicroUsdPerImage", "priceReviewedOn"}
        record(image, image_keys | ({"sheetFormat"} if "sheetFormat" in image else set()), "premium image approval")
        require(type(image["enabled"]) is bool and isinstance(image["approvalId"], str) and
                re.fullmatch(r"[-a-zA-Z0-9._:]{1,100}", image["approvalId"]) and isinstance(image["model"], str) and
                re.fullmatch(r"[-a-zA-Z0-9.]{1,100}", image["model"]) and
                type(image["maxImages"]) is int and image["maxImages"] in (1, 2) and
                type(image["maxMicroUsdPerImage"]) is int and 1 <= image["maxMicroUsdPerImage"] <= 500000 and
                current_review(image["priceReviewedOn"]) and image.get("sheetFormat", "rgba8-png-grid-v1") == "rgba8-png-grid-v1",
                "Separate reviewed image approval required")
        if image["enabled"]:
            art = image["maxImages"] * image["maxMicroUsdPerImage"]
    return (costs["planning"] + costs["construction"] + costs["review"] + art +
            raw["maxRepairAttempts"] * (costs["planning"] + costs["repair"] + costs["review"] + art))


def validate_approval(raw: dict, enabled: bool) -> dict:
    if isinstance(raw, dict) and ("version" in raw or "stages" in raw):
        require(enabled is True, "Disabled DEV cannot carry an active premium approval")
        premium_reservation(raw)
        return raw
    record(raw, {"enabled", "approvalId", "model", "inputUsdPerMillion", "outputUsdPerMillion",
        "maxInputTokens", "maxOutputTokens", "priceReviewedOn"}, "generation approval")
    require(type(raw["enabled"]) is bool and raw["enabled"] == enabled, "Explicit generation approval must match DEV activation")
    if not enabled:
        return raw
    require(isinstance(raw["approvalId"], str) and 1 <= len(raw["approvalId"]) <= 200 and
            isinstance(raw["model"], str) and bool(re.fullmatch(r"[-a-zA-Z0-9.]{1,100}", raw["model"])),
            "Actual reviewed generation approval/model required")
    for key in ("inputUsdPerMillion", "outputUsdPerMillion"):
        require(type(raw[key]) in (int, float) and math.isfinite(raw[key]) and raw[key] > 0,
                "Actual positive reviewed provider prices required")
    require(type(raw["maxInputTokens"]) is int and 2000 <= raw["maxInputTokens"] <= 64000 and
            type(raw["maxOutputTokens"]) is int and 1000 <= raw["maxOutputTokens"] <= 16000, "Reviewed bounded token limits required")
    try:
        at = date.fromisoformat(raw["priceReviewedOn"])
    except (ValueError, TypeError) as exc:
        raise DevError("Current provider price review date required") from exc
    require(date.today() - timedelta(days=31) < at <= date.today(), "Current provider price review date required")
    return raw


def dev_access(m: dict, component: str) -> dict:
    require(component in ("app", "preview"), "DEV IAP scope must be app or preview")
    return {"environment": "development", "projectNumber": m["projectNumber"],
        "iapAudience": f"/projects/{m['projectNumber']}/locations/{m['region']}/services/jems-dev-{component}",
        "allowedAdults": m["allowedAdults"], "syntheticDataOnly": True,
        "syntheticFamilyId": "dev-synthetic", "syntheticWorkspace": "dev-synthetic",
        "workerOwner": m["worker"]["repository"].split("/")[0], "workerOwnerId": m["worker"]["ownerId"],
        "maxTotalMicroUsd": m["budget"]["totalMicroUsd"], "allowanceExpiresAt": m["budget"]["expiresAt"]}


def render(m: dict, *, initialize: bool = False, previous: dict | None = None, approval: dict | None = None) -> dict[str, dict]:
    require(previous is None or initialize, "Existing signing keys are used only for private config output")
    require(not initialize or previous is not None or m["secretVersions"]["gateway-config"] is None,
            "Existing DEV installation requires --existing-gateway; never rotate signing keys implicitly")
    if previous is not None:
        reject_production(previous)
        require(previous.get("projectId") == m["projectId"] and previous.get("familyId") == "dev-synthetic" and
                previous.get("workspace") == "dev-synthetic" and previous.get("artifactBucket") == m["projectId"] + "-artifacts" and
                previous.get("devAccess", {}).get("projectNumber") == m["projectNumber"],
                "Existing config must belong to this isolated DEV stack")
        session, preview = previous.get("sessionKey"), previous.get("previewKey")
        require(isinstance(session, str) and isinstance(preview, str) and min(len(session), len(preview)) >= 32 and
                session != preview and "REQUIRED_" not in session and "REQUIRED_" not in preview, "Valid distinct existing DEV signing keys required")
    else:
        session = secrets.token_urlsafe(48) if initialize else "REQUIRED_NEW_DEV_SESSION_SIGNING_KEY"
        preview = secrets.token_urlsafe(48) if initialize else "REQUIRED_DISTINCT_DEV_PREVIEW_SIGNING_KEY"
    if approval is None:
        require(not (initialize and m["generationEnabled"]), "Generation activation requires an explicit reviewed approval file")
        approval = {"enabled": False, "approvalId": "", "model": "", "inputUsdPerMillion": 0,
            "outputUsdPerMillion": 0, "maxInputTokens": 24000, "maxOutputTokens": 4000, "priceReviewedOn": ""}
    else:
        approval = validate_approval(approval, m["generationEnabled"])
    premium = "stages" in approval
    premium_flag = m["coachEnvironment"].get("FACTORY_PREMIUM_BUILDER_APPROVED") == "true"
    require(premium == premium_flag, "Explicit premium DEV flag and approval must match")
    premium_fields = {}
    if premium:
        if "syntheticDevPrivacy" in approval:
            bind_synthetic_privacy(approval["syntheticDevPrivacy"], m)
        ceiling = min(5_000_000, m["budget"]["totalMicroUsd"])
        require(m["generationEnabled"] and m["budget"]["maxJobMicroUsd"] == 1 and
                0 < premium_reservation(approval) <= ceiling,
                "Premium reservation exceeds the DEV game-lineage ceiling")
        premium_fields = {"premiumApproval": approval, "premiumWorkerApprovedSha": m["worker"]["sha"],
                          "premiumMaxJobMicroUsd": ceiling}
        # The existing gateway startup contract still requires an enabled
        # legacy-shaped envelope. Its one-micro-dollar legacy cap is incapable
        # of funding inference; the explicit premium flag selects the pilot.
        planning = approval["stages"]["planning"]
        approval = {"enabled": True, "approvalId": approval["approvalId"],
                    **{k: planning[k] for k in ("model", "inputUsdPerMillion", "outputUsdPerMillion",
                                                "maxInputTokens", "maxOutputTokens", "priceReviewedOn")}}
        validate_approval(approval, True)
    shared = {"projectId": m["projectId"], "artifactBucket": m["projectId"] + "-artifacts",
        "workspace": "dev-synthetic", "previewOrigin": native_origin(m, "preview"), "previewKey": preview}
    gateway = {**shared, "active": m["generationEnabled"], "appOrigin": native_origin(m, "app"),
        "gatewayOrigin": native_origin(m, "gateway"), "sessionKey": session, "familyId": "dev-synthetic",
        "repository": "jzwyrzyk/family-game-factory", "repositoryId": "1458033181", "workflow": "factory-agent.yml",
        "approvedSha": m["sourceSha"], "workerRepository": m["worker"]["repository"],
        "workerRepositoryId": m["worker"]["repositoryId"], "workerWorkflow": m["worker"]["workflow"],
        "workerApprovedSha": m["worker"]["sha"], "githubAppId": m["worker"]["githubAppId"],
        "githubInstallationId": m["worker"]["githubInstallationId"],
        "githubPrivateKeyFile": "/var/run/factory-github/key.pem", "approval": approval,
        "maxJobMicroUsd": m["budget"]["maxJobMicroUsd"], "coachPrivateOrigin": native_origin(m, "coach"),
        "devAccess": dev_access(m, "app"), **premium_fields}
    return {"app-config": {"version": 1, "environment": "development", "projectId": m["projectId"],
                "appOrigin": native_origin(m, "app"), "gatewayServiceOrigin": native_origin(m, "gateway"),
                "previewOrigin": native_origin(m, "preview"), "devAccess": dev_access(m, "app"),
                **({"workshopReader": m["iap"]["workshopReader"]} if "workshopReader" in m["iap"] else {})},
            "gateway-config": gateway, "preview-config": {**shared, "devAccess": dev_access(m, "preview")}}


def write_new(directory: str, payloads: dict[str, dict]) -> list[str]:
    target = Path(directory).absolute()
    require(not target.exists(), "New DEV config output directory required; never overwrite signing keys")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.mkdir(mode=0o700)
    paths = []
    for name, value in payloads.items():
        path = target / (name + ".json")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as output:
            json.dump(value, output, indent=2, sort_keys=True)
            output.write("\n")
        paths.append(str(path))
    return paths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--initialize-private", action="store_true")
    parser.add_argument("--existing-gateway", help="Prior private DEV gateway JSON; preserves signing keys for an explicit config change")
    parser.add_argument("--approval", help="Explicit generation approval JSON with current reviewed model/prices")
    args = parser.parse_args()
    try:
        manifest = read_manifest(args.manifest)
        payloads = render(manifest, initialize=args.initialize_private,
            previous=read_private(args.existing_gateway) if args.existing_gateway else None,
            approval=read_private(args.approval) if args.approval else None)
        paths = write_new(args.out, payloads)
        print(json.dumps({**resource_summary(manifest), "mode": "private-config-created" if args.initialize_private else "templates-only",
            "configFiles": paths, "manifestSha256": fingerprint(manifest), "secretPayloadsPrinted": False,
            "cloudWrites": False, "deployableKeys": bool(args.initialize_private),
            "remaining": ["Store configs and independently provisioned DEV GitHub/coach keys only in the five named DEV secrets",
                "Pin each resulting numeric version in a new manifest", "Verify exact live IAP audiences and build receipts before release"]}, indent=2))
        return 0
    except (DevError, OSError, TypeError, ValueError, KeyError) as exc:
        print(str(exc) if isinstance(exc, DevError) else "DEV_CONFIG_FAILED: contents suppressed", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
