#!/usr/bin/env bash
# Owner-terminal cleanup using the unchanged, checksum-verified DEV helper.
# No build, deployment, IAM expansion, automatic approval or retry is performed.
set -euo pipefail
umask 077
[[ $# -eq 0 && -t 0 ]] || { echo 'Run without arguments in your interactive owner terminal.' >&2; exit 2; }
readonly DEV_OPS_SOURCE='4db5dbe5347089fab716d08341765c7e79b2ba12'
readonly DEV_APP_SOURCE='4db5dbe5347089fab716d08341765c7e79b2ba12'
readonly DEV_SUBMIT_RUN='46932252408'
readonly DEV_BUILD_PLAN_SHA256='ebd3c156aa63f8952fafdcea4b4f810a19d78bd9de75282c18b3380143eaaaa8'
readonly DEV_APP_IMAGE_GENERATION='1796232695439910'
readonly DEV_SERVICE_IMAGE_GENERATION='1796232883130621'
[[ "$DEV_APP_IMAGE_GENERATION" =~ ^[1-9][0-9]{0,19}$ && "$DEV_SERVICE_IMAGE_GENERATION" =~ ^[1-9][0-9]{0,19}$ ]] || {
  echo 'Stop: both independently verified build receipt generations must be filled before this script is delivered.' >&2
  exit 2
}
for required_tool in git python3 gcloud gh; do
  command -v "$required_tool" >/dev/null || { echo "Required tool missing: $required_tool" >&2; exit 2; }
done

dev_owner_session_check() {
  python3 -I - <<'PY'
import os, sys, subprocess
assert sys.version_info >= (3, 11), 'Python 3.11+ required'
assert os.environ.get('GITHUB_ACTIONS') != 'true', 'Owner terminal required'
for name in os.environ:
    if name in {'OIC_MANIFEST_PATH','GOOGLE_APPLICATION_CREDENTIALS','GOOGLE_OAUTH_ACCESS_TOKEN',
                'GOOGLE_CREDENTIALS','CLOUDSDK_AUTH_ACCESS_TOKEN','CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE',
                'CLOUDSDK_AUTH_IMPERSONATE_SERVICE_ACCOUNT','CLOUDSDK_AUTH_LOGIN_CONFIG_FILE'} or name.startswith(
                ('CLOUDSDK_API_ENDPOINT_OVERRIDES_','GOOGLE_ENDPOINT','GOOGLE_IMPERSONATE_')):
        raise SystemExit('Use your existing owner CLI session; do not remove managed identity guards.')
impersonation = subprocess.check_output(['gcloud','config','get-value','auth/impersonate_service_account'],
                                       stderr=subprocess.DEVNULL,text=True,timeout=20).strip()
assert impersonation in {'','(unset)'}, 'An impersonation configuration is not supported'
account = subprocess.check_output(['gcloud','auth','list','--filter=status:ACTIVE','--format=value(account)'],
                                 stderr=subprocess.DEVNULL,text=True,timeout=20).strip()
assert account and len(account.split()) == 1 and not account.endswith('.gserviceaccount.com'), 'Existing human owner login required'
assert subprocess.check_output(['gh','api','user','--jq','.login'],text=True,timeout=45).strip() == 'jzwyrzyk', 'Expected GitHub owner login'
print('Active Google account (verify your authorized DEV administrator): ' + account)
PY
}

dev_source_check() {
  [[ "$(git rev-parse HEAD)" == "$DEV_OPS_SOURCE" ]]
  [[ "$(git config --get remote.origin.url)" == 'https://github.com/jzwyrzyk/family-game-factory.git' ]]
  [[ -z "$(git status --porcelain --untracked-files=all)" ]]
  python3 -I - <<'PY'
import hashlib
from pathlib import Path
path = Path('scripts/ops/dev_image_reader_cleanup.py')
assert hashlib.sha256(path.read_bytes()).hexdigest() == '5d479a85f5439753b79ef1fb45f8dd561651d3579b668ade3eb302f1eee228a3', 'Reviewed cleanup helper changed'
PY
}

dev_owner_session_check
DEV_ADMIN_CHECKOUT="$(mktemp -d "$PWD/jems-dev-cleanup-source.XXXXXXXX")"
DEV_ADMIN_RECEIPTS="$(mktemp -d "$PWD/jems-dev-cleanup-receipts.XXXXXXXX")"
readonly DEV_ADMIN_CHECKOUT DEV_ADMIN_RECEIPTS
printf 'Source checkout: %s\nPrivate receipts: %s\n' "$DEV_ADMIN_CHECKOUT" "$DEV_ADMIN_RECEIPTS"
trap 'result=$?; if [[ $result -ne 0 ]]; then printf "Stopped (exit %s). Preserve the private receipts. Do not retry an uncertain cleanup without live readback and reviewed remaining scope.\n" "$result" >&2; fi' EXIT
git -C "$DEV_ADMIN_CHECKOUT" init --quiet
git -C "$DEV_ADMIN_CHECKOUT" config core.hooksPath /dev/null
git -C "$DEV_ADMIN_CHECKOUT" remote add origin https://github.com/jzwyrzyk/family-game-factory.git
git -C "$DEV_ADMIN_CHECKOUT" sparse-checkout init --cone
git -C "$DEV_ADMIN_CHECKOUT" sparse-checkout set scripts/ops scripts/deployment scripts/environments infra/nonproduction ops .github/workflows
git -C "$DEV_ADMIN_CHECKOUT" fetch --quiet --filter=blob:none --depth=1 origin "$DEV_OPS_SOURCE"
git -C "$DEV_ADMIN_CHECKOUT" checkout --quiet --detach FETCH_HEAD
cd "$DEV_ADMIN_CHECKOUT"
DEV_CLEANUP=(python3 -B -E -s scripts/ops/dev_image_reader_cleanup.py
  --candidate "$DEV_APP_SOURCE" --submit-run "$DEV_SUBMIT_RUN" --build-plan-sha256 "$DEV_BUILD_PLAN_SHA256"
  --app-image-generation "$DEV_APP_IMAGE_GENERATION" --service-image-generation "$DEV_SERVICE_IMAGE_GENERATION")
dev_owner_session_check
dev_source_check
"${DEV_CLEANUP[@]}" | tee "$DEV_ADMIN_RECEIPTS/cleanup-plan.json"
cat <<'REVIEW'
Review the displayed DEV_IMAGE_READER_CLEANUP_PLAN locally before continuing.
It must name jems-jzw-dev / 300049441641 / us-east5, this application and build,
and the two independently verified receipt generations supplied in this script.
The only removals are the image submitter's unconditional roles/artifactregistry.reader
memberships on jems-dev-images and jems-dev-sandbox. Other principals remain.
Unexpected scope or a stopped result means stop. Empty approval makes no change.
REVIEW
python3 -I - "$DEV_ADMIN_RECEIPTS/cleanup-plan.json" "$DEV_APP_SOURCE" "$DEV_SUBMIT_RUN" "$DEV_BUILD_PLAN_SHA256" "$DEV_APP_IMAGE_GENERATION" "$DEV_SERVICE_IMAGE_GENERATION" <<'PY_SCOPE'
import json, re, sys
from pathlib import Path
plan = json.loads(Path(sys.argv[1]).read_text())
assert plan['status'] == 'DEV_IMAGE_READER_CLEANUP_PLAN' and re.fullmatch(r'[a-f0-9]{64}',plan['planSha256']), 'Valid live cleanup plan required'
assert plan['target'] == {'projectId':'jems-jzw-dev','projectNumber':'300049441641','region':'us-east5'}
assert plan['candidate'] == sys.argv[2]
assert plan['imageBuilds'] == {group:{'submitRunId':sys.argv[3],'buildPlanSha256':sys.argv[4]} for group in ('app','services')}
assert plan['receiptGenerations'] == {'app':sys.argv[5],'services':sys.argv[6]}
assert plan['member'] == 'serviceAccount:jems-dev-image-submit@jems-jzw-dev.iam.gserviceaccount.com'
assert plan['role'] == 'roles/artifactregistry.reader'
assert plan['repositories'] == ['jems-dev-images','jems-dev-sandbox']
assert isinstance(plan['bindingsToRemove'],list) and len(plan['bindingsToRemove']) == len(set(plan['bindingsToRemove']))
assert set(plan['bindingsToRemove']) <= {'jems-dev-images','jems-dev-sandbox'}
print('\nValidated scope: remove only the image submitter temporary reader memberships.')
print('Allowed repositories: jems-dev-images and jems-dev-sandbox (DEV only).')
print('Pending removals: '+(', '.join(plan['bindingsToRemove']) or 'none; both readers are already absent'))
print('Other principals and roles remain unchanged.')
print('\nLive cleanup approval digest — copy the complete next line after reviewing the scope:')
print(plan['planSha256'])
print()
PY_SCOPE
read -r -p 'Type the exact reviewed cleanup planSha256 to remove these temporary readers: ' DEV_CLEANUP_APPROVAL
if [[ -z "$DEV_CLEANUP_APPROVAL" ]]; then
  echo 'Stopped after the read-only cleanup plan. No cleanup was applied.'
  exit 0
fi
[[ "$DEV_CLEANUP_APPROVAL" =~ ^[a-f0-9]{64}$ ]] || { echo 'Expected the exact 64-character plan digest.' >&2; exit 2; }
python3 -I - "$DEV_ADMIN_RECEIPTS/cleanup-plan.json" "$DEV_CLEANUP_APPROVAL" "$DEV_APP_SOURCE" "$DEV_SUBMIT_RUN" "$DEV_BUILD_PLAN_SHA256" "$DEV_APP_IMAGE_GENERATION" "$DEV_SERVICE_IMAGE_GENERATION" <<'PY'
import json, sys
from pathlib import Path
plan = json.loads(Path(sys.argv[1]).read_text())
assert plan['status'] == 'DEV_IMAGE_READER_CLEANUP_PLAN' and plan['planSha256'] == sys.argv[2], 'Typed digest does not match displayed plan'
assert plan['target'] == {'projectId':'jems-jzw-dev','projectNumber':'300049441641','region':'us-east5'}
assert plan['candidate'] == sys.argv[3]
assert plan['imageBuilds'] == {group:{'submitRunId':sys.argv[4],'buildPlanSha256':sys.argv[5]} for group in ('app','services')}
assert plan['receiptGenerations'] == {'app':sys.argv[6],'services':sys.argv[7]}
assert plan['member'] == 'serviceAccount:jems-dev-image-submit@jems-jzw-dev.iam.gserviceaccount.com'
assert plan['role'] == 'roles/artifactregistry.reader'
assert plan['repositories'] == ['jems-dev-images','jems-dev-sandbox']
assert isinstance(plan['bindingsToRemove'],list) and len(plan['bindingsToRemove']) == len(set(plan['bindingsToRemove']))
assert set(plan['bindingsToRemove']) <= {'jems-dev-images','jems-dev-sandbox'}
PY
# Refresh these guards after local review, immediately before the only write-capable call.
dev_owner_session_check
dev_source_check
"${DEV_CLEANUP[@]}" --approve-plan-sha256 "$DEV_CLEANUP_APPROVAL" | tee "$DEV_ADMIN_RECEIPTS/cleanup-verified.json"
python3 -I - "$DEV_ADMIN_RECEIPTS/cleanup-verified.json" "$DEV_CLEANUP_APPROVAL" "$DEV_APP_SOURCE" "$DEV_SUBMIT_RUN" "$DEV_BUILD_PLAN_SHA256" "$DEV_APP_IMAGE_GENERATION" "$DEV_SERVICE_IMAGE_GENERATION" <<'PY'
import json, sys
from pathlib import Path
receipt = json.loads(Path(sys.argv[1]).read_text())
assert receipt['status'] == 'DEV_IMAGE_READER_CLEANUP_VERIFIED' and receipt['planSha256'] == sys.argv[2]
assert receipt['target'] == {'projectId':'jems-jzw-dev','projectNumber':'300049441641','region':'us-east5'}
assert receipt['candidate'] == sys.argv[3]
assert receipt['imageBuilds'] == {group:{'submitRunId':sys.argv[4],'buildPlanSha256':sys.argv[5]} for group in ('app','services')}
assert receipt['receiptGenerations'] == {'app':sys.argv[6],'services':sys.argv[7]}
assert receipt['repositories'] == ['jems-dev-images','jems-dev-sandbox']
assert type(receipt['bindingsRemoved']) is int and 0 <= receipt['bindingsRemoved'] <= 2
print('Verified DEV reader cleanup; other principals and the protected release controls remain unchanged.')
print('Paste only the DEV_IMAGE_READER_CLEANUP_VERIFIED JSON receipt into chat. Keep other terminal output and private files local.')
PY
