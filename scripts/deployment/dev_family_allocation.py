"""Operate an explicitly approved DEV family Coach allocation from the existing household balance."""
import argparse
import json
import os
import subprocess
from dev_contract import DevError, read_manifest, require
from dev_provider_allowance import ROOT, OperatorReadback, approved_inputs, verify_serving


def allocation_input(m, digest, capabilities, monthly_allowance):
    household = approved_inputs(m, digest, capabilities)
    terms = m.get("familyCoach")
    require(terms and 0 < terms["maxMicroUsd"] <= monthly_allowance <= m["budget"]["totalMicroUsd"],
            "Reviewed family allocation within household allowance required")
    allocation = {k: terms[k] for k in ("familyId", "month", "maxMicroUsd", "expiresAt", "ownerApprovalSha256", "policySha256")}
    allocation.update({"source": m["sourceSha"], "householdManifestSha256": digest})
    if terms.get("includeGeneration"):
        require(capabilities == "full-synthetic-ai" and m["generationEnabled"] is True, "Reviewed full synthetic generation required")
        household["familyGeneration"] = {"workerSha": m["worker"]["sha"], "sandboxSourceSha": terms["sandboxSourceSha"],
                                         "sandboxImage": m["images"]["sandbox"], "githubAppId": str(m["worker"]["githubAppId"]),
                                         "githubInstallationId": str(m["worker"]["githubInstallationId"]), "maxJobMicroUsd": m["budget"]["maxJobMicroUsd"]}
    household.update({"month": terms["month"], "allowance": monthly_allowance, "apply": False})
    return allocation, household


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--household-allowance-micro-usd", type=int, required=True)
    parser.add_argument("--household-capabilities", choices=("chat-read-aloud", "full-synthetic-ai"), required=True)
    parser.add_argument("--operation", choices=("reserve", "settle"), required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    require(not (os.environ.get("K_SERVICE") or os.environ.get("FIRESTORE_EMULATOR_HOST")), "DEV operator required")
    manifest = read_manifest(args.manifest, release=True)
    allocation, household = allocation_input(manifest, args.manifest_sha256, args.household_capabilities, args.household_allowance_micro_usd)
    # New spending always requires all four approved revisions serving. A settlement
    # can be replayed with the original receipt after the old release expires or retires.
    if args.operation == "reserve":
        verify_serving(manifest, OperatorReadback(manifest))
    if not args.apply:
        print(json.dumps({"operation": args.operation, "amount": allocation["maxMicroUsd"], "changes": False}))
        return
    result = subprocess.run(["node", "--import", "tsx", "scripts/deployment/dev_family_allocation.ts"], cwd=ROOT,
                            input=json.dumps({"operation": args.operation, "allocation": allocation, "householdInput": household}),
                            text=True, timeout=120, check=False)
    require(result.returncode == 0, "DEV allocation unconfirmed; replay the same authorization")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, DevError, subprocess.SubprocessError) as error:
        raise SystemExit(str(error))
