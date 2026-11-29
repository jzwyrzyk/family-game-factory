#!/usr/bin/env bash
(
  set -euo pipefail
  umask 077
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
  sha256sum --check SHA256SUMS
  gcloud auth print-access-token --quiet >/dev/null 2>&1 || gcloud auth login
  jems_admin="$(gcloud auth list --filter=status:ACTIVE --format='value(account)')"
  jems_renew=(python3 -B scripts/ops/dev_image_admin_renew.py
    --account "$jems_admin" --source 836b47b28b0d90e4fd2a4eea4e609d2722d1b372
    --expires-at 2026-11-30T00:49:49Z)
  if ! "${jems_renew[@]}" > plan.json; then
    cat plan.json
    exit 2
  fi
  python3 -m json.tool plan.json
  jems_plan_sha="$(python3 -c 'import json; print(json.load(open("plan.json"))["planSha256"])')"
  printf '\nType APPLY to renew the listed DEV image permissions: '
  read -r jems_answer </dev/tty
  if [ "$jems_answer" = APPLY ]; then
    "${jems_renew[@]}" --approve-plan-sha256 "$jems_plan_sha"
  fi
)
