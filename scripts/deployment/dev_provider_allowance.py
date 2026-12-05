"""Set the synthetic family's financial allowance for an approved DEV provider rollout."""
import argparse
import json
import os
from pathlib import Path
import subprocess

from dev_bootstrap import Cloud
from dev_config import dev_access
from dev_contract import DevError, fingerprint, read_manifest, require
from dev_release import describe, environment, inspect_revision, verify_access, verify_service

ROOT = Path(__file__).resolve().parents[2]


def approved_inputs(manifest, digest, capabilities="chat-read-aloud"):
    require(fingerprint(manifest) == digest
            and manifest["projectId"] == "jems-jzw-dev"
            and manifest["projectNumber"] == "300049441641" and manifest["region"] == "us-east5",
            "Exact isolated DEV release required")
    env = environment(manifest, "gateway")
    if capabilities == "full-synthetic-ai":
        require(manifest["generationEnabled"] and all(env.get(key) == "true" for key in
                ("FACTORY_COACH_APPROVED", "FACTORY_COACH_AUDIO_APPROVED", "FACTORY_NARRATION_APPROVED")),
                "All four capabilities must be explicitly enabled in the reviewed manifest")
    else:
        require(capabilities == "chat-read-aloud" and not manifest["generationEnabled"]
            and env.get("FACTORY_COACH_AUDIO_APPROVED", "false") == "false"
            and "true" in (env.get("FACTORY_COACH_APPROVED"), env.get("FACTORY_NARRATION_APPROVED")),
            "An explicitly approved DEV chat or narration capability is required")
    return {"capabilities": capabilities, "manifestSha256": digest, "devAccess": dev_access(manifest, "app"), "providerEnv": env}


class OperatorReadback(Cloud):
    def command(self, args):
        return ["gcloud", *args, "--project", self.manifest["projectId"], "--format=json", "--quiet"]


def verify_serving(manifest, cloud):
    states = {}
    for component in ("app", "gateway", "coach", "preview"):
        service = verify_service(manifest, component, describe(manifest, cloud, component))
        require(service["generation"].isascii() and service["generation"].isdigit() and int(service["generation"]) > 0,
                "Concrete reconciled DEV service generation required")
        require(service["traffic"] == {service["revision"]: 100},
                "Provider allowance requires the reviewed revision to serve all traffic")
        revision = inspect_revision(manifest, cloud, component, service["revision"], exact_image=True)
        require(all(service[key] == revision[key] for key in ("image", "revision", "runtimeSha256")),
                "Serving revision differs from the reviewed DEV service template")
        verify_access(manifest, cloud, component)
        states[component] = {**revision, "generation": service["generation"], "traffic": service["traffic"]}
    return states


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--month", required=True, help="Reviewed UTC billing month, YYYY-MM")
    parser.add_argument("--window-start-utc-ms", type=int, help="Protected activation start for the full 30-day DEV allowance")
    parser.add_argument("--allowance-micro-usd", required=True, type=int)
    parser.add_argument("--capabilities", choices=("chat-read-aloud", "full-synthetic-ai"), default="chat-read-aloud",
                        help="Must match the already serving, separately approved provider configuration")
    parser.add_argument("--apply", action="store_true", help="Apply the approved monthly limit")
    args = parser.parse_args()
    try:
        require(not (os.environ.get("K_SERVICE") or os.environ.get("FIRESTORE_EMULATOR_HOST")),
                "Authenticated DEV operator environment required")
        manifest = read_manifest(args.manifest, release=True)
        values = approved_inputs(manifest, args.manifest_sha256, args.capabilities)
        verify_serving(manifest, OperatorReadback(manifest))
        cmd = ["node", "--import", "tsx", "scripts/deployment/dev_provider_ledger.ts"]
        return subprocess.run(cmd, cwd=ROOT, input=json.dumps({**values, "month": args.month, "windowStart": args.window_start_utc_ms,
                              "allowance": args.allowance_micro_usd, "apply": args.apply}), text=True).returncode
    except (DevError, OSError) as error:
        print(str(error) if isinstance(error, DevError) else "DEV allowance preparation unavailable")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
