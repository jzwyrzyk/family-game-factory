#!/usr/bin/env python3
"""Read-only DEV foundation planning through protected GitHub; never apply.

Reuse the qualified foundation inventory and additive command generator. Runtime
adult/worker/model settings are deliberately not needed to inventory a project.
Raw inventory/commands stay in a separate private DEV planning bucket.
"""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'deployment'))
import dev_bootstrap as foundation
from dev_contract import DevError, require

REPOSITORY = 'jzwyrzyk/family-game-factory'
WORKFLOW = REPOSITORY + '/.github/workflows/jems-dev-foundation-plan.yml@refs/heads/main'
PROJECT = 'jems-jzw-dev'
PROJECT_NUMBER = '300049441641'
BUCKET = PROJECT + '-infrastructure-plans'
ACCOUNT = 'jems-dev-infra-plan@' + PROJECT + '.iam.gserviceaccount.com'
READ_PREFIXES = (
 ('projects','describe'), ('projects','get-iam-policy'), ('services','list'),
 ('iam','service-accounts','describe'), ('iam','service-accounts','list'),
 ('iam','service-accounts','keys','list'), ('iam','roles','list'), ('iam','roles','describe'),
 ('iam','workload-identity-pools','list'), ('firestore','databases','list'),
 ('storage','buckets','list'), ('storage','buckets','get-iam-policy'),
 ('artifacts','repositories','list'), ('artifacts','repositories','get-iam-policy'),
 ('secrets','list'), ('secrets','get-iam-policy'),
)
PLAN_ERRORS = (DevError, OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired)
SAFE_INVENTORY_CHECKS = {
    'DEV_PROJECT_IDENTITY_MISMATCH',
    'DEV_PROJECT_LABELS_REQUIRED',
    'DEV_OPERATOR_IDENTITY_REQUIRED',
    'DEV_OPERATOR_MUST_BE_KEYLESS',
    'API inventory unavailable',
    'Project policy unavailable',
    'Malformed DEV inventory',
    'DEV role metadata unavailable',
    'Unexpected DEV runtime/project grant; refuse privilege inheritance',
    'Unexpected conditional DEV binding requires review',
    'Unexpected conditional DEV worker role',
    'Unexpected DEV worker privilege; companion review required',
    'DEV companion worker role changed',
}
GCLOUD_FAILURE_MARKERS = (
    ('IMPERSONATION_DENIED', ('IAM.SERVICEACCOUNTS.GETACCESSTOKEN',)),
    ('FEDERATION_CONDITION_REJECTED', ('REJECTED BY THE ATTRIBUTE CONDITION',)),
    ('USER_PROJECT_DENIED', ('USER_PROJECT_DENIED', 'SERVICEUSAGE.SERVICES.USE')),
    ('SERVICE_DISABLED', ('SERVICE_DISABLED', 'IT IS DISABLED', 'HAS NOT BEEN USED IN PROJECT')),
    ('BILLING_DISABLED', ('BILLING_DISABLED',)),
    ('UNAUTHENTICATED', ('UNAUTHENTICATED', 'ACCESS_TOKEN_SCOPE_INSUFFICIENT')),
    ('PERMISSION_DENIED', ('PERMISSION_DENIED', 'DOES NOT HAVE PERMISSION', 'PERMISSION DENIED')),
    ('NOT_FOUND', ('NOT_FOUND', 'WAS NOT FOUND')),
    ('INVALID_ARGUMENT', ('INVALID_ARGUMENT', 'UNRECOGNIZED ARGUMENTS')),
)


# These labels can be exposed by the image-only release job. Match fixed verbs and
# route shapes only. Arguments, identities, URLs and subprocess output stay private.
RUNTIME_GCLOUD_OPERATIONS = (
    ('projects', 'describe'), ('storage', 'buckets', 'describe'), ('auth', 'print-access-token'),
    ('run', 'services', 'list'), ('run', 'services', 'describe'), ('run', 'services', 'get-iam-policy'),
    ('run', 'revisions', 'describe'), ('run', 'services', 'update-traffic'), ('run', 'services', 'update'),
    ('iam', 'service-accounts', 'describe'), ('iam', 'service-accounts', 'keys', 'list'),
    ('iap', 'web', 'get-iam-policy'), ('secrets', 'versions', 'describe'),
    ('artifacts', 'docker', 'images', 'describe'), ('builds', 'describe'),
)
RUNTIME_GITHUB_OPERATIONS = {
    r'branches/main': 'github_main_read',
    r'actions/runs/[1-9][0-9]{0,19}': 'github_run_read',
    r'actions/runs/[1-9][0-9]{0,19}/approvals': 'github_environment_review_read',
    r'actions/jobs/[1-9][0-9]{0,19}': 'github_job_read',
    r'actions/jobs/[1-9][0-9]{0,19}/logs': 'github_job_log_read',
}
RUNTIME_COMMAND_LABELS = set(RUNTIME_GITHUB_OPERATIONS.values()) | {
    'gcloud_' + '_'.join(operation).replace('-', '_') for operation in RUNTIME_GCLOUD_OPERATIONS
}


def runtime_command_operation(args):
    if args[0] == 'gcloud':
        for operation in RUNTIME_GCLOUD_OPERATIONS:
            if tuple(args[1:1 + len(operation)]) == operation:
                return 'gcloud_' + '_'.join(operation).replace('-', '_')
    elif len(args) == 3 and tuple(args[:2]) == ('gh', 'api'):
        for route, label in RUNTIME_GITHUB_OPERATIONS.items():
            if re.fullmatch(re.escape(f'repos/{REPOSITORY}/') + route, args[2]):
                return label
    return None


class PlanCommandFailure(DevError):
    """The argument is a fixed category, independent of raw command output."""


class PlanStageFailure(DevError):
    def __init__(self, stage, error):
        super().__init__(*error.args)
        self.stage = stage
        self.error_type = type(error).__name__
        self.check = None
        self.command_operation = None
        if isinstance(error, PlanCommandFailure):
            self.command_operation = getattr(error, 'command_operation', None)
            self.check = error.args[0]
        elif isinstance(error, DevError) and str(error) in SAFE_INVENTORY_CHECKS:
            self.check = str(error)


@contextmanager
def plan_stage(stage):
    try:
        yield
    except PlanStageFailure:
        raise
    except PLAN_ERRORS as error:
        raise PlanStageFailure(stage, error) from None


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def target(number):
    require(number == PROJECT_NUMBER, 'ACTUAL_SEPARATE_DEV_PROJECT_NUMBER_REQUIRED')
    return {'projectId': PROJECT, 'projectNumber': number, 'region': 'us-east5'}


def context(env):
    require(env.get('GITHUB_ACTIONS') == 'true' and env.get('GITHUB_REPOSITORY') == REPOSITORY
            and env.get('GITHUB_REPOSITORY_ID') == '1458033181'
            and env.get('GITHUB_REPOSITORY_OWNER_ID') == '356692244'
            and env.get('GITHUB_REF') == 'refs/heads/main' and env.get('GITHUB_REF_PROTECTED') == 'true'
            and env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch'
            and env.get('GITHUB_RUN_ATTEMPT') == '1'
            and env.get('GITHUB_WORKFLOW_REF') == WORKFLOW
            and env.get('DEV_PLAN_ENVIRONMENT') == 'jems-dev-foundation-plan', 'PROTECTED_DEV_PLAN_WORKFLOW_REQUIRED')
    # Installation-token dispatch and human environment approval are distinct.
    # Missing/unallocated identity pins never fall back to the owner or GITHUB_TOKEN.
    actor = env.get('DEV_PLAN_DISPATCHER_LOGIN', '')
    actor_id = env.get('DEV_PLAN_DISPATCHER_ID', '')
    require(isinstance(actor, str) and re.fullmatch(r'[a-z0-9][a-z0-9-]*\[bot\]', actor)
            and isinstance(actor_id, str) and re.fullmatch(r'[1-9][0-9]*', actor_id)
            and actor_id not in {'356692244', '41898282'}
            and actor != 'github-actions[bot]'
            and env.get('GITHUB_ACTOR') == actor
            and env.get('GITHUB_ACTOR_ID') == actor_id
            and env.get('GITHUB_TRIGGERING_ACTOR') == actor,
            'PINNED_DEV_DISPATCHER_REQUIRED')
    sha = env.get('GITHUB_SHA', '')
    require(re.fullmatch('[a-f0-9]{40}', sha) and env.get('DEV_PLAN_SOURCE') == sha
            and env.get('GITHUB_WORKFLOW_SHA') == sha, 'EXACT_PROTECTED_OPERATOR_SOURCE_REQUIRED')
    require(re.fullmatch('[1-9][0-9]*', env.get('GITHUB_RUN_ID', '')), 'RUN_ID_REQUIRED')
    return target(env.get('DEV_PROJECT_NUMBER')), sha


def command(args, *, timeout=90):
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    if result.returncode:
        reason = 'COMMAND_FAILED'
        if args[0] == 'gcloud':
            error = result.stderr.decode(errors='replace').upper()
            reason = next((code for code, markers in GCLOUD_FAILURE_MARKERS if any(mark in error for mark in markers)),
                          reason)
        error = PlanCommandFailure(reason)
        error.command_operation = runtime_command_operation(args)
        raise error
    require(len(result.stdout) <= 4_000_000, 'DEV_PLANNING_RESPONSE_TOO_LARGE')
    return result.stdout


def credentials(env, m, *, pool='jems-dev-operations', provider_name='github-dev-foundation-plan', account=ACCOUNT, mode='planner'):
    path = Path(env.get('GOOGLE_APPLICATION_CREDENTIALS', '')).absolute()
    workspace = Path(env.get('GITHUB_WORKSPACE', '')).absolute()
    require(path.parent == workspace and re.fullmatch(r'gha-creds-[a-f0-9]+\.json', path.name)
            and not path.is_symlink() and path.stat().st_size < 100_000, 'ACTION_WIF_CREDENTIALS_REQUIRED')
    value = json.loads(path.read_bytes())
    provider = ('projects/' + m['projectNumber'] +
                '/locations/global/workloadIdentityPools/' + pool + '/providers/' + provider_name)
    require(value.get('type') == 'external_account' and value.get('audience') == '//iam.googleapis.com/' + provider
            and value.get('service_account_impersonation_url') ==
            'https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/' + account + ':generateAccessToken'
            and value.get('token_url') == 'https://sts.googleapis.com/v1/token'
            and value.get('subject_token_type') == 'urn:ietf:params:oauth:token-type:jwt'
            and env.get('CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE') == str(path), 'DEV_' + mode.upper() + '_WIF_REQUIRED')
    require(not any(k.startswith(('CLOUDSDK_API_ENDPOINT_OVERRIDES_', 'GOOGLE_ENDPOINT', 'GOOGLE_IMPERSONATE_'))
                    or k in {'GOOGLE_OAUTH_ACCESS_TOKEN', 'GOOGLE_CREDENTIALS', 'CLOUDSDK_AUTH_ACCESS_TOKEN',
                             'CLOUDSDK_AUTH_IMPERSONATE_SERVICE_ACCOUNT'} for k in env), 'AUTH_OVERRIDE_FORBIDDEN')
    with plan_stage('active_' + mode + '_account'):
        require(command(['gcloud','auth','list','--filter=status:ACTIVE','--format=value(account)']).decode().strip() == account,
                'DEV_' + mode.upper() + '_ACCOUNT_REQUIRED')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def account_token(account, error='INVALID_DEV_ACCESS_TOKEN'):
    token = command(['gcloud', 'auth', 'print-access-token', '--account=' + account,
                     '--project=' + PROJECT, '--quiet']).decode().strip()
    require(bool(re.fullmatch(r'[A-Za-z0-9._~+/=-]{1,16384}', token)), error)
    return token


def planner_token():
    return account_token(ACCOUNT, 'INVALID_PLANNER_TOKEN')


def planner_access_diagnostic():
    """Bounded read-only probe after a project-describe failure; never replay a plan."""
    permissions = ('resourcemanager.projects.get', 'serviceusage.services.use')
    report = {'status': 'DEV_PLANNER_ACCESS_DIAGNOSTIC', 'tokenExchange': 'NOT_VERIFIED',
              'projectGet': 'NOT_VERIFIED', 'permissionTest': 'NOT_VERIFIED',
              'permissions': {name: 'NOT_VERIFIED' for name in permissions}}
    try:
        token = planner_token()
    except PLAN_ERRORS as error:
        known = {'COMMAND_FAILED', *(code for code, _ in GCLOUD_FAILURE_MARKERS)}
        report['tokenExchange'] = error.args[0] if isinstance(error, PlanCommandFailure) and error.args[0] in known else 'FAILED'
        return report
    report['tokenExchange'] = 'SUCCEEDED'
    opener = urllib.request.build_opener(NoRedirect())
    endpoint = 'https://cloudresourcemanager.googleapis.com/v1/projects/' + PROJECT
    for label, method, url, body in (
        ('projectGet', 'GET', endpoint, None),
        ('permissionTest', 'POST', endpoint + ':testIamPermissions', {'permissions': list(permissions)}),
    ):
        request = urllib.request.Request(url, method=method,
            headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'},
            data=None if body is None else canonical(body))
        try:
            with opener.open(request, timeout=20) as response:
                data = response.read(65537)
            require(len(data) <= 65536, 'DIAGNOSTIC_RESPONSE_TOO_LARGE')
            value = json.loads(data)
            if label == 'projectGet':
                report[label] = 'SUCCEEDED' if (value.get('projectId') == PROJECT and
                    str(value.get('projectNumber')) == PROJECT_NUMBER) else 'IDENTITY_MISMATCH'
            else:
                granted = value.get('permissions', [])
                require(isinstance(granted, list) and all(isinstance(x, str) for x in granted),
                        'INVALID_PERMISSION_RESPONSE')
                report[label] = 'SUCCEEDED'
                report['permissions'] = {name: 'GRANTED' if name in granted else 'NOT_RETURNED'
                                         for name in permissions}
        except urllib.error.HTTPError as error:
            report[label] = 'HTTP_' + str(error.code)
            # Only allowlisted ErrorInfo reason codes; no messages, metadata or principals.
            try:
                payload = json.loads(error.read(65536))
                known = {'SERVICE_DISABLED', 'USER_PROJECT_DENIED', 'IAM_PERMISSION_DENIED',
                         'ACCESS_TOKEN_SCOPE_INSUFFICIENT', 'SECURITY_POLICY_VIOLATED'}
                report[label + 'Reasons'] = sorted({item.get('reason') for item in
                    payload.get('error', {}).get('details', []) if isinstance(item, dict)
                    and item.get('reason') in known})
            except Exception:
                pass
        except Exception:
            report[label] = 'NOT_VERIFIED'
    return report


class ReadOnlyCloud(foundation.Cloud):
    def __init__(self, m):
        self.manifest, self.identity = m, ACCOUNT

    def read_operation(self, args):
        prefix = next((prefix for prefix in READ_PREFIXES if tuple(args[:len(prefix)]) == prefix), ())
        require(bool(prefix), 'DEV_PLANNER_MUTATION_FORBIDDEN')
        return prefix

    def command(self, args):
        self.read_operation(args)
        if tuple(args) == ('storage', 'buckets', 'list'):
            # Existing DEV buckets are bound to the project number in the API response.
            args = (*args, '--raw')
        # Pinned action WIF already impersonates this exact reader. Never use user ADC.
        return ['gcloud', *args, '--project', PROJECT, '--billing-project', PROJECT, '--format=json', '--quiet']

    def run(self, *args):
        operation = '_'.join(self.read_operation(args))
        with plan_stage(f'gcloud_{operation}'):
            return json.loads(command(self.command(args), timeout=55) or b'null')


def build_plan(m, source, run, cloud, now=None):
    with plan_stage('dev_inventory'):
        observed = foundation.inventory(m, cloud)
    with plan_stage('proposal_validation'):
        if not observed.get('missingApis'):
            foundation.validate_resource_policies(m, cloud, observed)
        commands = foundation.mutations(m, observed)
    now = now or datetime.now(timezone.utc)
    # Future executor is the existing scoped bootstrap identity, never this reader.
    execution = foundation.Cloud(m)
    return {'version': 1, 'kind': 'dev-foundation-proposal', 'target': m, 'operatorSource': source,
            'runId': run, 'createdAt': now.isoformat(), 'reviewBy': (now+timedelta(hours=1)).isoformat(),
            'inventorySha256': digest(observed), 'inventory': observed,
            'pendingCommands': [execution.command(c) for c in commands],
            'stage': 'api-enablement' if observed.get('missingApis') else 'foundation',
            'infrastructureMutations': 0, 'applySupported': False, 'paidAIActivated': False,
            'requires': 'Explicit exact-plan approval, fresh observation and qualified protected executor; no shell replay'}


def storage_response(opener, request, limit):
    try:
        with opener.open(request, timeout=55) as response:
            payload = response.read(limit + 1)
    except urllib.error.HTTPError as error:
        error.close()
        raise PlanCommandFailure(f'STORAGE_HTTP_{error.code}') from None
    except (OSError, http.client.HTTPException):
        raise PlanCommandFailure('STORAGE_TRANSPORT_ERROR') from None
    require(len(payload) <= limit, 'PRIVATE_PLAN_RESPONSE_TOO_LARGE')
    return payload


def store_plan(m, plan):
    with plan_stage('private_bucket_verification'):
        metadata = json.loads(command(['gcloud','storage','buckets','describe','gs://'+BUCKET,'--raw','--format=json']))
        iam = metadata.get('iamConfiguration', {})
        require(str(metadata.get('project_number', metadata.get('projectNumber'))) == m['projectNumber']
                and str(metadata.get('location', '')).lower() == m['region']
                and metadata.get('uniform_bucket_level_access', iam.get('uniformBucketLevelAccess', {}).get('enabled')) is True
                and metadata.get('public_access_prevention', iam.get('publicAccessPrevention')) == 'enforced',
                'PRIVATE_DEV_PLAN_BUCKET_REQUIRED')
    with plan_stage('private_plan_upload'):
        run_id = plan['runId']
        require(re.fullmatch('[1-9][0-9]*', run_id), 'RUN_ID_REQUIRED')
        object_name = f'foundation/{run_id}/plan.json'
        uri = f'gs://{BUCKET}/{object_name}'
        raw = canonical(plan)
        headers = {'Authorization': 'Bearer ' + planner_token()}
        opener = urllib.request.build_opener(NoRedirect())
        query = urllib.parse.urlencode({'uploadType': 'media', 'name': object_name,
                                        'ifGenerationMatch': '0', 'fields': 'bucket,name,generation'})
        url = f'https://storage.googleapis.com/upload/storage/v1/b/{BUCKET}/o?{query}'
        upload = urllib.request.Request(url, method='POST', data=raw,
                                        headers={**headers, 'Content-Type': 'application/json'})
        created = json.loads(storage_response(opener, upload, 4096))
        require(isinstance(created, dict) and created.get('bucket') == BUCKET
                and created.get('name') == object_name
                and re.fullmatch(r'[1-9][0-9]*', created.get('generation', '')),
                'PRIVATE_PLAN_OBJECT_MISMATCH')
        generation = created['generation']
    with plan_stage('private_plan_readback'):
        encoded_name = urllib.parse.quote(object_name, safe='')
        url = (f'https://storage.googleapis.com/storage/v1/b/{BUCKET}/o/{encoded_name}'
               f'?alt=media&generation={generation}')
        download = urllib.request.Request(url, headers=headers)
        require(storage_response(opener, download, len(raw)) == raw, 'PRIVATE_PLAN_READBACK_FAILED')
    return {'kind': plan['kind'], 'operatorSource': plan['operatorSource'], 'runId': plan['runId'],
            'stage': plan['stage'], 'planSha256': hashlib.sha256(raw).hexdigest(),
            'pendingCommandCount': len(plan['pendingCommands']), 'privatePlan': uri, 'objectGeneration': generation,
            'reviewBy': plan['reviewBy'], 'infrastructureMutations': 0, 'applySupported': False,
            'paidAIActivated': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preflight', action='store_true')
    args = parser.parse_args()
    with plan_stage('protected_source'):
        m, source = context(os.environ)
        main_branch = json.loads(command(['gh','api','repos/'+REPOSITORY+'/branches/main']))
        require(main_branch.get('protected') is True and main_branch.get('commit', {}).get('sha') == source,
                'CURRENT_PROTECTED_MAIN_REQUIRED')
    if args.preflight:
        return 0  # Before authentication; no cloud request.
    with plan_stage('planner_credentials'):
        credentials(os.environ, m)
    plan = build_plan(m, source, os.environ['GITHUB_RUN_ID'], ReadOnlyCloud(m))
    receipt = store_plan(m, plan)
    print(json.dumps(receipt, sort_keys=True))  # No raw metadata, principals or commands.
    return 0


def cli():
    try:
        return main()
    except PlanStageFailure as error:
        if error.stage == 'gcloud_projects_describe':
            print(json.dumps(planner_access_diagnostic(), sort_keys=True), file=sys.stderr)
        receipt = {'status': 'DEV_PLAN_FAILED', 'stage': error.stage, 'errorType': error.error_type}
        if error.check:
            receipt['check'] = error.check
        print(json.dumps(receipt), file=sys.stderr)
    except PLAN_ERRORS:
        print(json.dumps({'status': 'DEV_PLAN_FAILED', 'stage': 'unexpected'}), file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(cli())
