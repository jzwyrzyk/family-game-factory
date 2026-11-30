#!/usr/bin/env bash
(
  set -euo pipefail
  umask 077
  echo 'One-time renewal is available Nov 29 from 7:49:50 p.m. until 8:19:49 p.m. Eastern. Complete APPLY before the end.'
  python3 - <<'JEMS_WAIT'
from datetime import datetime, timezone
import time
opens = datetime.fromisoformat('2026-11-30T00:49:50+00:00')
closes = datetime.fromisoformat('2026-11-30T01:19:49+00:00')
remaining = (opens - datetime.now(timezone.utc)).total_seconds()
if remaining > 0:
    print('Waiting for the previous DEV access window to expire...', flush=True)
    time.sleep(remaining)
if datetime.now(timezone.utc) >= closes:
    raise SystemExit('The reviewed renewal interval has ended.')
JEMS_WAIT
  cd "$(mktemp -d /tmp/jems-dev-image-renew.XXXXXX)"
  jems_src=https://raw.githubusercontent.com/jzwyrzyk/family-game-factory/cb44a0d7ba596a1f3ac66f3a7552f12dd6f4cee2
  cat > SHA256SUMS <<'JEMS_SHA'
864b00f9e353633c6c83bc30684d3dbf137ced647f95fb344b991148c0b619e5  scripts/deployment/build.py
37ea16032f69f5ce17607f303b443e7f9aed214d7e59d3652361bb7927f5e83b  scripts/deployment/dev_bootstrap.py
aefcef72c294242dcba340a59faed994f730f91b773bbb52725f91129a173db3  scripts/deployment/dev_contract.py
80f2dd65eeb601fbf2398aab1432dfdf4e6ca68a3e70d85c9e3d6442de88be69  scripts/deployment/dev_images.py
f9ff99f846367bfbbbb40eee4be890e1335b092279070b3e4180b165f1020c72  scripts/ops/b1_admin_bootstrap.py
94b41305f8ceff642b2ccf9af62780760fda852e22c259572ef4228e3a3a8d14  scripts/ops/dev_api_enablement.py
b61d454d502a05c57f67781b72bd1e6a138b12c821e863d366b72914929c97e1  scripts/ops/dev_foundation_admin_setup.py
91d0c733430f625cadf9c618c7988815b779d471e152a3479f2a065701807fd5  scripts/ops/dev_foundation_apply.py
7ec5cf0a29175ba7b7e857a901759fbd0ae1f2434313daca1822315698217a23  scripts/ops/dev_foundation_plan.py
7de939694accebb2fea4bb35f6f32f729c30a15731acecfc7653c94cf850ea0a  scripts/ops/dev_image_admin_setup.py
f533083e6d5a14c948087e8050d9899ee26ffc0ffa2c5d19e8df86fc97f2dd52  scripts/ops/dev_runtime_images.py
280a5dc96137c51880f125998f81a72b0f1722ed4cee6f40be29351ac44c8feb  scripts/ops/dev_image_admin_renew.py
JEMS_SHA
  while read -r jems_hash jems_path; do
    mkdir -p "$(dirname "$jems_path")"
    curl -fsS --max-time 45 "$jems_src/$jems_path" -o "$jems_path"
  done < SHA256SUMS
  sha256sum --strict --check SHA256SUMS
  patch --batch --forward --fuzz=0 -p1 <<'JEMS_REVIEWED_DIFF'
diff --git a/scripts/ops/dev_image_admin_renew.py b/scripts/ops/dev_image_admin_renew.py
index e4ab7bdec..bcc87c089 100644
--- a/scripts/ops/dev_image_admin_renew.py
+++ b/scripts/ops/dev_image_admin_renew.py
@@ -1,5 +1,5 @@
 #!/usr/bin/env python3
-"""Renew only the expired conditions from the installed DEV image setup."""
+"""Renew only the reviewed conditions from the installed DEV image setup."""
 
 import argparse
 from copy import deepcopy
@@ -15,7 +15,8 @@ import dev_foundation_plan as planner
 import dev_image_admin_setup as setup
 
 
-PREVIOUS_EXPIRY = '2026-11-29T21:49:49Z'
+PREVIOUS_EXPIRY = '2026-11-30T00:49:49Z'
+RENEWED_EXPIRY = '2026-11-30T02:19:49Z'
 TIMESTAMP = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ')
 require = planner.require
 
@@ -108,6 +109,13 @@ def renew(cloud, source, condition, expiry, approved_sha, *, verify_gate=setup.g
             'expiresAt': expiry, 'policiesUpdated': len(changes), 'buildSubmitted': False}
 
 
+def require_window(expiry, now):
+    end = datetime.fromisoformat(RENEWED_EXPIRY)
+    require(expiry == RENEWED_EXPIRY and datetime.fromisoformat(PREVIOUS_EXPIRY) <= now
+            and now + timedelta(hours=1) < end <= now + timedelta(hours=4),
+            'DEV_IMAGE_RENEW_EXPIRY_OUT_OF_RANGE')
+
+
 def main():
     parser = argparse.ArgumentParser(description=__doc__)
     parser.add_argument('--account', required=True)
@@ -124,10 +132,7 @@ def main():
         require(re.fullmatch(r'[a-f0-9]{40}', args.source) and TIMESTAMP.fullmatch(args.expires_at)
                 and (args.approve_plan_sha256 is None or re.fullmatch(r'[a-f0-9]{64}', args.approve_plan_sha256)),
                 'DEV_IMAGE_RENEW_EXACT_INPUTS_REQUIRED')
-        now = datetime.now(timezone.utc)
-        require(datetime.fromisoformat(PREVIOUS_EXPIRY) <= now
-                and now + timedelta(hours=1) < datetime.fromisoformat(args.expires_at) <= now + timedelta(hours=4),
-                'DEV_IMAGE_RENEW_EXPIRY_OUT_OF_RANGE')
+        require_window(args.expires_at, datetime.now(timezone.utc))
         condition = setup.github_gate(args.source)
         result = renew(Cloud(args.account), args.source, condition, args.expires_at, args.approve_plan_sha256)
         print(json.dumps(result, sort_keys=True))
JEMS_REVIEWED_DIFF
  echo "fb03a6ac1ea3c542f824dce4507d4e18faf618e380ed75f4240b7bebcf0a50e8  scripts/ops/dev_image_admin_renew.py" | sha256sum --strict --check
  gcloud auth print-access-token --quiet >/dev/null 2>&1 || gcloud auth login
  jems_admin="$(gcloud auth list --filter=status:ACTIVE --format='value(account)')"
  jems_main="$(curl -fsS --max-time 30 https://api.github.com/repos/jzwyrzyk/family-game-factory/branches/main |
    python3 -c 'import json,re,sys
branch=json.load(sys.stdin)
sha=branch.get("commit", {}).get("sha", "")
if branch.get("name") != "main" or branch.get("protected") is not True or not re.fullmatch("[a-f0-9]{40}", sha):
    sys.exit("Protected main could not be verified.")
print(sha)')"
  jems_renew=(python3 -B scripts/ops/dev_image_admin_renew.py
    --account "$jems_admin" --source "$jems_main"
    --expires-at 2026-11-30T02:19:49Z)
  if ! "${jems_renew[@]}" > plan.json; then
    cat plan.json
    exit 2
  fi
  python3 -m json.tool plan.json
  jems_plan_sha="$(python3 -c 'import json; print(json.load(open("plan.json"))["planSha256"])')"
  printf '\nType APPLY to renew the listed DEV image permissions through 9:19:49 p.m. Eastern: '
  read -r jems_answer </dev/tty
  if [ "$jems_answer" = APPLY ]; then
    "${jems_renew[@]}" --approve-plan-sha256 "$jems_plan_sha"
  fi
)
