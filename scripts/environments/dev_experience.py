#!/usr/bin/env python3
"""Read-only DEV experience gap audit. Submitted receipts are never authenticated here.

This report cannot grant release, provider, consent or spending authority. Even a
structurally complete submission remains unverified until a protected adapter
independently fetches and binds its real workflow/job/artifact and serving proof.
See production_gate.evidence for the existing authenticated intake boundary.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
CATALOG = Path(__file__).with_name("dev-experience.json")
SURFACES = {"household-dev", "private-family-dev", "external-family-release"}
PROOFS = {
    "deployed-ui", "current-readiness", "live-studio-ui", "live-voice-ui",
    "physical-ipad-safari", "physical-android-tablet", "physical-desktop",
    "deployed-recovery", "operational-receipt", "native-copy-chromium",
    "native-copy-webkit", "fresh-device-recovery", "source-unavailable-recovery", "observed-coaching-quality",
}
RESULTS = {"success", "failure", "skipped", "unsupported", "unknown", "cancelled"}
IDENTITY_FIELDS = {"sourceSha", "frontendSha256", "deploymentManifestSha256",
                   "householdConfigurationSha256", "familyReleaseIdentitySha256",
                   "workerSha", "sandboxSha256", "allowanceExpiresAt"}


class AuditError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise AuditError(message)


def keys(value, expected, name):
    require(isinstance(value, dict) and set(value) == set(expected), "Invalid " + name + " fields")


def integer(value, minimum=1):
    return type(value) is int and minimum <= value <= 9_007_199_254_740_991


def hexadecimal(value, length):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{" + str(length) + "}", value) is not None


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                    allow_nan=False).encode()).hexdigest()


def read_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "Duplicate JSON field")
            result[key] = value
        return result
    with Path(path).open("rb") as stream:
        raw = stream.read(512 * 1024 + 1)
    require(len(raw) <= 512 * 1024, "Audit input exceeds limit")
    try:
        return json.loads(raw, object_pairs_hook=unique,
                          parse_constant=lambda _: require(False, "Invalid JSON number"))
    except (ValueError, UnicodeError, RecursionError) as error:
        if isinstance(error, AuditError):
            raise
        raise AuditError("Invalid audit JSON") from None


def catalog():
    value = read_json(CATALOG)
    keys(value, {"schemaVersion", "requirements"}, "catalogue")
    require(type(value["schemaVersion"]) is int and value["schemaVersion"] == 1, "Invalid catalogue version")
    rows = value["requirements"]
    require(isinstance(rows, list) and 1 <= len(rows) <= 100, "Invalid requirement inventory")
    seen = set()
    for row in rows:
        keys(row, {"id", "surface", "title", "proofs", "references"}, "requirement")
        name = row["id"]
        require(isinstance(name, str) and re.fullmatch(r"[a-z][a-z0-9-]{1,79}", name)
                and name not in seen, "Invalid or duplicate requirement")
        seen.add(name)
        require(isinstance(row["surface"], str) and row["surface"] in SURFACES and isinstance(row["title"], str)
                and 1 <= len(row["title"]) <= 300, "Invalid requirement scope")
        proofs, refs = row["proofs"], row["references"]
        require(isinstance(proofs, list) and proofs and all(isinstance(p, str) and p in PROOFS for p in proofs)
                and len(set(proofs)) == len(proofs), "Invalid proof inventory")
        require(isinstance(refs, list) and refs, "Missing requirement references")
        for ref in refs:
            require(isinstance(ref, str) and not Path(ref).is_absolute() and ".." not in Path(ref).parts
                    and (ROOT / ref).is_file(), "Missing or unsafe requirement reference")
    return value


def validate_identity(value):
    keys(value, IDENTITY_FIELDS, "release identity")
    for key in IDENTITY_FIELDS - {"allowanceExpiresAt", "familyReleaseIdentitySha256"}:
        require(hexadecimal(value[key], 40 if key in {"sourceSha", "workerSha"} else 64), "Invalid release identity")
    require(value["familyReleaseIdentitySha256"] is None or hexadecimal(value["familyReleaseIdentitySha256"], 64),
            "Invalid private-family release identity")
    require(integer(value["allowanceExpiresAt"]), "Explicit reviewed allowance expiry required")
    return digest(value)


def assess(identity=None, records=None, *, now=None, include_external=False):
    """Check coverage, never authenticate user-supplied success or approval."""
    now = int(time.time() * 1000) if now is None else now
    require(integer(now), "Invalid observation time")
    expected = validate_identity(identity) if identity is not None else None
    value = catalog()
    rows = [r for r in value["requirements"] if include_external or r["surface"] != "external-family-release"]
    known = {r["id"]: r for r in value["requirements"]}
    require(records is None or isinstance(records, list), "Invalid evidence inventory")
    records = records if records is not None else []
    require(len(records) <= 400, "Too many evidence records")
    supplied = {}
    for record in records:
        keys(record, {"requirement", "proof", "result", "releaseIdentitySha256", "observedAt", "receipt"}, "evidence")
        name, proof = record["requirement"], record["proof"]
        require(isinstance(name, str) and name in known and isinstance(proof, str)
                and proof in known[name]["proofs"], "Unknown requirement or substituted proof kind")
        require(isinstance(record["result"], str) and record["result"] in RESULTS, "Invalid result")
        require(hexadecimal(record["releaseIdentitySha256"], 64) and integer(record["observedAt"]), "Invalid evidence identity/time")
        receipt = record["receipt"]
        keys(receipt, {"runId", "runAttempt", "artifactId", "archiveSha256"}, "receipt reference")
        require(integer(receipt["runId"]) and type(receipt["runAttempt"]) is int and record["receipt"]["runAttempt"] == 1
                and integer(receipt["artifactId"]) and hexadecimal(receipt["archiveSha256"], 64), "Invalid immutable first-attempt receipt")
        key = (name, proof)
        require(key not in supplied, "Duplicate requirement proof")
        supplied[key] = record
    gaps = []
    for row in rows:
        for proof in row["proofs"]:
            record = supplied.get((row["id"], proof))
            reason = None
            if record is None:
                reason = "missing-evidence"
            elif expected is None:
                reason = "missing-current-release-identity"
            elif record["releaseIdentitySha256"] != expected:
                reason = "different-release-identity"
            elif record["observedAt"] > now:
                reason = "future-observation"
            elif record["result"] != "success":
                reason = "reported-" + record["result"]
            elif proof == "current-readiness" and now - record["observedAt"] > 300_000:
                reason = "stale-current-readiness"
            elif row["surface"] == "private-family-dev" and identity["familyReleaseIdentitySha256"] is None:
                reason = "private-family-surface-unqualified"
            if reason:
                gaps.append({"requirement": row["id"], "surface": row["surface"], "proof": proof, "reason": reason})
    blockers = ["authenticated-receipt-adapter-required"]
    if expected is None:
        blockers.append("current-release-identity-required")
    elif identity["allowanceExpiresAt"] <= now:
        blockers.append("reviewed-paid-allowance-expired")
    if expected is not None and identity["familyReleaseIdentitySha256"] is None:
        blockers.append("private-family-surface-unqualified")
    complete = not gaps and len(blockers) == 1
    return {"schemaVersion": 1, "scope": "external-family-release" if include_external else "full-dev-experience",
            "status": "EVIDENCE_REPORTED_NOT_AUTHENTICATED" if complete else "EXPERIENCE_EVIDENCE_INCOMPLETE",
            "catalogueSha256": digest(value), "releaseIdentitySha256": expected,
            "functionalAcceptanceVerified": False, "authorizesMutation": False,
            "permanentOperations": {"status": "outstanding"},
            "reportedCoverageComplete": complete, "requiredJourneys": len(rows),
            "requiredProofs": sum(len(r["proofs"]) for r in rows), "blockers": blockers, "gaps": gaps}


def markdown(report):
    titles = {r["id"]: r["title"] for r in catalog()["requirements"]}
    lines = ["## DEV experience evidence", "", "**Functional acceptance is unverified.** This read-only gap audit does not activate or approve anything.",
             "", "Build, deployment and fixture results cannot close live-provider, recovery or physical-device requirements.",
             "Permanent DEV operational access also requires a current authenticated qualification receipt.",
             "No authenticated acceptance evidence is attached by the source-check workflow.", "",
             "| Journey | Surface | Missing or insufficient proof |", "| --- | --- | --- |"]
    grouped = {}
    for gap in report["gaps"]:
        grouped.setdefault((gap["requirement"], gap["surface"]), []).append(gap["proof"] + ": " + gap["reason"])
    for (name, surface), gaps in grouped.items():
        lines.append("| " + titles[name] + " | " + surface + " | " + "; ".join(gaps) + " |")
    lines += ["", "Unresolved authority/activation checks: " + ", ".join(report["blockers"]) + ".", "",
              "External-family invitations, support operations and public-domain cutover remain separately scoped; they are not activated by this audit."]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-catalog", action="store_true")
    parser.add_argument("--identity", type=Path, help="Current independently observed, sanitized release identity")
    parser.add_argument("--evidence", type=Path, help="Array of untrusted candidate receipt references; never an approval")
    parser.add_argument("--include-external", action="store_true")
    parser.add_argument("--markdown", action="store_true")
    args = parser.parse_args()
    try:
        if args.check_catalog:
            require(not (args.identity or args.evidence or args.include_external or args.markdown), "Catalogue check cannot assess evidence")
            print(json.dumps({"status": "CATALOGUE_VALID", "requirements": len(catalog()["requirements"]),
                              "functionalAcceptanceVerified": False, "authorizesMutation": False}))
            return 0
        report = assess(read_json(args.identity) if args.identity else None,
                        read_json(args.evidence) if args.evidence else None, include_external=args.include_external)
        print(markdown(report) if args.markdown else json.dumps(report, indent=2), end="\n")
        # A locally complete submission is still not an authenticated pass.
        return 3 if report["reportedCoverageComplete"] else 2
    except (AuditError, OSError) as error:
        print(json.dumps({"status": "AUDIT_INPUT_REJECTED", "reason": str(error) if isinstance(error, AuditError) else "Audit input unavailable",
                          "functionalAcceptanceVerified": False, "authorizesMutation": False}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
