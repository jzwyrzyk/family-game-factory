#!/usr/bin/env bash
# Owner-terminal DEV renewal using the unchanged, checksum-verified helper.
# Deliver/run only after full protected-main qualification of the source below.
# No build or deployment is performed. Empty approval input makes no IAM change.
set -euo pipefail
umask 077
[[ $# -eq 0 && -t 0 ]] || { echo 'Run without arguments in your interactive owner terminal.' >&2; exit 2; }
readonly DEV_OPS_SOURCE='4db5dbe5347089fab716d08341765c7e79b2ba12'
readonly DEV_APP_SOURCE='4db5dbe5347089fab716d08341765c7e79b2ba12'
for required_tool in git python3 gcloud gh; do
  command -v "$required_tool" >/dev/null || { echo "Required tool missing: $required_tool" >&2; exit 2; }
done
python3 -I - <<'PY'
import os, sys, subprocess
assert sys.version_info >= (3, 11), 'Python 3.11+ required'
for name in os.environ:
    if name in {'OIC_MANIFEST_PATH', 'GOOGLE_APPLICATION_CREDENTIALS', 'GOOGLE_OAUTH_ACCESS_TOKEN',
                'GOOGLE_CREDENTIALS', 'CLOUDSDK_AUTH_ACCESS_TOKEN', 'CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE',
                'CLOUDSDK_AUTH_IMPERSONATE_SERVICE_ACCOUNT', 'CLOUDSDK_AUTH_LOGIN_CONFIG_FILE'} or name.startswith(
                ('CLOUDSDK_API_ENDPOINT_OVERRIDES_', 'GOOGLE_ENDPOINT', 'GOOGLE_IMPERSONATE_')):
        raise SystemExit('Use your existing owner CLI session; do not remove managed identity guards.')
assert os.environ.get('GITHUB_ACTIONS') != 'true', 'Owner terminal required'
impersonation = subprocess.check_output(['gcloud', 'config', 'get-value', 'auth/impersonate_service_account'],
                                       stderr=subprocess.DEVNULL, text=True, timeout=20).strip()
assert impersonation in {'', '(unset)'}, 'An impersonation configuration is not supported'
account = subprocess.check_output(['gcloud', 'auth', 'list', '--filter=status:ACTIVE', '--format=value(account)'],
                                 stderr=subprocess.DEVNULL, text=True, timeout=20).strip()
assert account and len(account.split()) == 1 and not account.endswith('.gserviceaccount.com'), 'Existing human owner login required'
assert subprocess.check_output(['gh', 'api', 'user', '--jq', '.login'], text=True, timeout=45).strip() == 'jzwyrzyk', 'Expected GitHub owner login'
print('Active Google account (verify this is your authorized DEV administrator): ' + account)
print('No authentication or permissions were changed by this preflight.')
PY
DEV_ADMIN_CHECKOUT="$(mktemp -d "$PWD/jems-dev-admin.XXXXXXXX")"
DEV_ADMIN_RECEIPTS="$(mktemp -d "$PWD/jems-dev-receipts.XXXXXXXX")"
readonly DEV_ADMIN_CHECKOUT DEV_ADMIN_RECEIPTS
printf 'Source checkout: %s\nPrivate receipts: %s\n' "$DEV_ADMIN_CHECKOUT" "$DEV_ADMIN_RECEIPTS"
trap 'result=$?; if [[ $result -ne 0 ]]; then printf "Stopped (exit %s). Preserve the private receipts. Do not repeat an uncertain apply without readback.\n" "$result" >&2; fi' EXIT
git -C "$DEV_ADMIN_CHECKOUT" init --quiet
git -C "$DEV_ADMIN_CHECKOUT" config core.hooksPath /dev/null
git -C "$DEV_ADMIN_CHECKOUT" remote add origin https://github.com/jzwyrzyk/family-game-factory.git
git -C "$DEV_ADMIN_CHECKOUT" sparse-checkout init --cone
git -C "$DEV_ADMIN_CHECKOUT" sparse-checkout set scripts/ops scripts/deployment scripts/environments infra/nonproduction ops .github/workflows
git -C "$DEV_ADMIN_CHECKOUT" fetch --quiet --filter=blob:none --depth=1 origin "$DEV_OPS_SOURCE"
git -C "$DEV_ADMIN_CHECKOUT" checkout --quiet --detach FETCH_HEAD
cd "$DEV_ADMIN_CHECKOUT"
[[ "$(git rev-parse HEAD)" == "$DEV_OPS_SOURCE" ]]
[[ -z "$(git status --porcelain --untracked-files=all)" ]]
python3 -I - <<'PY'
import hashlib
from pathlib import Path
expected = {
    'scripts/ops/dev_image_access_renewal.py': '3ed4fdc55207d81792e7e370195e514645df6483a2682f300eeb8b1da2a43e37',
    'scripts/ops/dev_image_reader_cleanup.py': '5d479a85f5439753b79ef1fb45f8dd561651d3579b668ade3eb302f1eee228a3',
}
for name, digest in expected.items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, 'Reviewed helper changed: ' + name
print('Unchanged renewal and cleanup helpers verified at the exact application merge.')
PY
DEV_BUILD_EXPIRES="$(python3 -I - <<'PY'
from datetime import datetime, timedelta, timezone
print((datetime.now(timezone.utc) + timedelta(hours=3)).strftime('%Y-%m-%dT%H:%M:%SZ'))
PY
)"
readonly DEV_BUILD_EXPIRES
DEV_RENEW=(python3 -B -E -s scripts/ops/dev_image_access_renewal.py
  --source "$DEV_OPS_SOURCE" --candidate "$DEV_APP_SOURCE" --expires-at "$DEV_BUILD_EXPIRES")
"${DEV_RENEW[@]}" | tee "$DEV_ADMIN_RECEIPTS/renewal-plan.json"
cat <<'REVIEW'
Review the displayed DEV_IMAGE_RENEWAL_PLAN locally before continuing.
It must name jems-jzw-dev / 300049441641 / us-east5 and the exact source above.
Approve only the existing bounded submitter/builder/bucket/federation scope,
contract-exact expired memberships, and the two temporary repository readers.
newPersistentAuthority and buildSubmitted must both be false.
Unexpected scope, a stopped result or a different active window means stop.
An empty response below exits without applying a plan.
REVIEW
read -r -p 'Type the exact reviewed planSha256 to apply this DEV-only renewal: ' DEV_RENEWAL_APPROVAL
if [[ -z "$DEV_RENEWAL_APPROVAL" ]]; then
  echo 'Stopped after the read-only plan. No renewal was applied.'
  exit 0
fi
[[ "$DEV_RENEWAL_APPROVAL" =~ ^[a-f0-9]{64}$ ]] || { echo 'Expected the exact 64-character plan digest.' >&2; exit 2; }
python3 -I - "$DEV_ADMIN_RECEIPTS/renewal-plan.json" "$DEV_RENEWAL_APPROVAL" "$DEV_OPS_SOURCE" "$DEV_BUILD_EXPIRES" <<'PY'
import json, sys
from pathlib import Path
plan = json.loads(Path(sys.argv[1]).read_text())
assert plan['status'] == 'DEV_IMAGE_RENEWAL_PLAN' and plan['planSha256'] == sys.argv[2], 'Typed digest does not match the displayed plan'
assert plan['operatorSource'] == plan['candidate'] == sys.argv[3] and plan['expiresAt'] == sys.argv[4]
assert plan['target'] == {'projectId':'jems-jzw-dev','projectNumber':'300049441641','region':'us-east5'}
assert plan['newPersistentAuthority'] is False and plan['buildSubmitted'] is False
PY
"${DEV_RENEW[@]}" --approve-plan-sha256 "$DEV_RENEWAL_APPROVAL" | tee "$DEV_ADMIN_RECEIPTS/renewal-verified.json"
python3 -I - "$DEV_ADMIN_RECEIPTS/renewal-verified.json" "$DEV_OPS_SOURCE" "$DEV_RENEWAL_APPROVAL" <<'PY'
import json, sys
from pathlib import Path
receipt = json.loads(Path(sys.argv[1]).read_text())
assert receipt['status'] == 'DEV_IMAGE_RENEWAL_VERIFIED'
assert receipt['source'] == receipt['candidate'] == sys.argv[2] and receipt['planSha256'] == sys.argv[3]
assert receipt['buildSubmitted'] is False
print('Verified bounded DEV renewal. Expires: ' + receipt['expiresAt'])
print('Tell Codex the renewal completed; it will continue through the protected GitHub build.')
print('Keep this private JSON receipt. Two-reader cleanup follows the verified five-image build.')
PY
