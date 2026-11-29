#!/usr/bin/env python3
"""Install the approved DEV API executor identity using the administrator's Cloud Shell login."""

import argparse
from datetime import datetime, timezone
import json
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

import b1_admin_bootstrap as bootstrap
from b1_admin_bootstrap import BUCKET, FEDERATION_ROLE, NUMBER, POOL, PROJECT, Stop, require


ENVIRONMENT = 'jems-dev-api-enablement'
ACCOUNT = 'jems-dev-api-enable'
EMAIL = f'{ACCOUNT}@{PROJECT}.iam.gserviceaccount.com'
MEMBER = f'serviceAccount:{EMAIL}'
BOT = 'jems-dev-plan-initiator[bot]'
BOT_ID = '362406375'
SUBJECT = bootstrap.SUBJECT.replace('environment:jems-dev-foundation-plan', f'environment:{ENVIRONMENT}')
ROLE_PARENT = f'projects/{PROJECT}/roles'
PROJECT_PATH = f'/v3/projects/{NUMBER}'
BUCKET_IAM = f'/storage/v1/b/{BUCKET}/iam'
ACCOUNT_PATH = f'/v1/projects/{PROJECT}/serviceAccounts/{EMAIL}'
PROVIDER_ID = 'github-dev-api-enablement'
PROVIDER = f'{POOL}/providers/{PROVIDER_ID}'
EXECUTOR_ROLE = 'jemsDevApiExecutor'
READ_ROLE = 'jemsDevApiEvidenceReader'
APPEND_ROLE = 'jemsDevApiEvidenceAppender'
ROLES = {
    EXECUTOR_ROLE: ('Jems DEV API executor', [
        'resourcemanager.projects.get', 'serviceusage.services.get', 'serviceusage.services.list',
        'serviceusage.services.use', 'serviceusage.services.enable', 'serviceusage.operations.get',
    ]),
    READ_ROLE: ('Jems DEV API evidence reader', ['storage.buckets.get', 'storage.objects.get']),
    APPEND_ROLE: ('Jems DEV API evidence appender', ['storage.objects.create']),
}
BUCKET_NAME = f'projects/_/buckets/{BUCKET}'
OBJECT = "resource.type == 'storage.googleapis.com/Object'"
API_PREFIX = f"resource.name.startsWith('{BUCKET_NAME}/objects/api-enablement/')"
PLAN_PREFIX = f"resource.name.startsWith('{BUCKET_NAME}/objects/foundation/')"
BUCKET_READ = f"resource.type == 'storage.googleapis.com/Bucket' && resource.name == '{BUCKET_NAME}'"
EVIDENCE_GRANTS = {
    f'{ROLE_PARENT}/{READ_ROLE}': {
        'title': 'dev-api-evidence-read',
        'expression': f"({BUCKET_READ}) || ({OBJECT} && ({PLAN_PREFIX} || {API_PREFIX}))",
    },
    f'{ROLE_PARENT}/{APPEND_ROLE}': {
        'title': 'dev-api-evidence-append',
        'expression': f'{OBJECT} && {API_PREFIX}',
    },
}


class Cloud(bootstrap.Cloud):
    policy_reads = frozenset({
        ('cloudresourcemanager', PROJECT_PATH + ':getIamPolicy'),
        ('iam', ACCOUNT_PATH + ':getIamPolicy'),
    })

    @staticmethod
    def allowed_writes():
        return {
            ('iam', 'POST', f'/v1/{ROLE_PARENT}'),
            ('iam', 'POST', f'/v1/projects/{PROJECT}/serviceAccounts'),
            ('iam', 'POST', f'/v1/{POOL}/providers'),
            ('iam', 'POST', ACCOUNT_PATH + ':setIamPolicy'),
            ('cloudresourcemanager', 'POST', PROJECT_PATH + ':setIamPolicy'),
            ('storage', 'PUT', BUCKET_IAM),
        }

    def request(self, host, path, method='GET', body=None, query=None, missing=False, read_policy=False):
        require(host in {'cloudresourcemanager', 'iam', 'storage'} and path.startswith('/')
                and '?' not in path and '#' not in path, 'invalid_endpoint')
        mutation = method != 'GET' and not read_policy
        if read_policy:
            require(method == 'POST' and (host, path) in self.policy_reads, 'invalid_policy_read')
        if mutation:
            require(self.apply and (host, method, path) in self.allowed_writes(), 'write_outside_approved_targets')
            self.changes.append({
                'host': host, 'method': method, 'path': path, 'request_sha256': bootstrap.digest(body),
                'outcome': 'submitted_unverified',
            })
        url = f'https://{host}.googleapis.com{path}'
        if query:
            url += '?' + urllib.parse.urlencode(query)
        request = urllib.request.Request(
            url, method=method, headers={'Authorization': 'Bearer ' + self.token, 'Content-Type': 'application/json'},
            data=None if body is None else json.dumps(body).encode(),
        )
        try:
            with self.opener.open(request, timeout=40) as response:
                payload = response.read()
                result = json.loads(payload) if payload else {}
        except urllib.error.HTTPError as error:
            if error.code == 404 and missing and not mutation:
                return None
            if mutation:
                self.changes[-1]['outcome'] = f'http_{error.code}'
            self.evidence['last_http_error'] = {'host': host, 'path': path, 'method': method,
                                                'status': error.code, **bootstrap.sanitized_error(error)}
            raise Stop(f'http_{error.code}; {host} {method} {path}') from None
        except (OSError, ValueError):
            raise Stop('transport_or_response_error; read back before another apply') from None
        if mutation:
            self.changes[-1]['outcome'] = 'response_received'
        return result


def comparable_policy(policy):
    return bootstrap.comparable_policy({'version': 1, **policy})


def github_preflight():
    condition = bootstrap.verify_bot(BOT, BOT_ID)
    opener = urllib.request.build_opener(bootstrap.NoRedirect())

    def get(path):
        url = 'https://api.github.com/repos/jzwyrzyk/family-game-factory' + path
        try:
            with opener.open(url, timeout=20) as response:
                return json.load(response)
        except Exception:
            raise Stop('github_protection_read_failed') from None

    env_path = f'/environments/{ENVIRONMENT}'
    environment = get(env_path)
    rules = environment.get('protection_rules', [])
    reviewers = [rule for rule in rules if rule.get('type') == 'required_reviewers']
    require(environment.get('id') == 28896297107 and environment.get('name') == ENVIRONMENT
            and environment.get('can_admins_bypass') is False and len(reviewers) == 1
            and reviewers[0].get('prevent_self_review') is True
            and [(item.get('type'), item.get('reviewer', {}).get('id'))
                 for item in reviewers[0].get('reviewers', [])] == [('User', 356692244)]
            and environment.get('deployment_branch_policy') == {
                'protected_branches': False, 'custom_branch_policies': True,
            }, 'github_executor_approval_gate_mismatch')
    branches = get(env_path + '/deployment-branch-policies')
    require(branches.get('total_count') == 1
            and [(rule.get('type'), rule.get('name')) for rule in branches.get('branch_policies', [])]
            == [('branch', 'main')] and get('/branches/main').get('protected') is True,
            'github_executor_requires_protected_main_only')
    require(get('/actions/oidc/customization/sub').get('use_default') is True, 'github_oidc_subject_changed')
    return condition


def verify_provider(provider, condition):
    require(provider.get('state') == 'ACTIVE' and not provider.get('disabled')
            and provider.get('attributeMapping') == {'google.subject': 'assertion.sub'}
            and provider.get('attributeCondition') == condition
            and provider.get('oidc', {}).get('issuerUri') == 'https://token.actions.githubusercontent.com'
            and not any(provider['oidc'].get(key) for key in ('allowedAudiences', 'jwksJson')),
            'conflicting_existing_federation_provider')


def reconcile_policy(policy, member, grants, *, only_executor=False):
    require(policy.get('etag'), 'missing_iam_policy_etag')
    for binding in policy.get('bindings', []):
        members, role = binding['members'], binding['role']
        require(not set(members) & {'allUsers', 'allAuthenticatedUsers'}, 'unexpected_public_iam_binding')
        if only_executor:
            require(members == [member] and role in grants, 'unexpected_executor_impersonation_grant')
        if member in members:
            expected = grants.get(role)
            require(role in grants and binding.get('condition', {}).get('expression')
                    == (expected or {}).get('expression'), 'unexpected_executor_iam_binding')
    result = policy
    for role, condition in grants.items():
        if not any(binding['role'] == role and member in binding['members'] for binding in result.get('bindings', [])):
            result, _ = bootstrap.add_binding(result, member, role, condition)
    return result


def execute(cloud, planner_condition):
    planned = []

    def write(label, host, method, path, body, query=None):
        planned.append(label)
        if cloud.apply:
            cloud.operation(host, cloud.request(host, path, method, body, query))

    def policy_read(host, path):
        if host == 'storage':
            return cloud.request(host, path, query={'optionsRequestedPolicyVersion': 3})
        return cloud.request(host, path + ':getIamPolicy', 'POST',
                             {'options': {'requestedPolicyVersion': 3}}, read_policy=True)

    def policy_write(label, host, path, old, updated):
        if old == updated:
            return
        if host == 'storage':
            write(label, host, 'PUT', path, updated)
        else:
            write(label, host, 'POST', path + ':setIamPolicy', {'policy': updated})
        if cloud.apply:
            require(comparable_policy(policy_read(host, path)) == comparable_policy(updated),
                    'iam_policy_readback_mismatch')

    project = cloud.request('cloudresourcemanager', PROJECT_PATH)
    require(project.get('name') == f'projects/{NUMBER}' and project.get('projectId') == PROJECT
            and project.get('state') == 'ACTIVE' and project.get('labels', {}).get('environment') == 'development'
            and project.get('labels', {}).get('application') == 'jems', 'wrong_dev_target')
    bucket = cloud.request('storage', f'/storage/v1/b/{BUCKET}')
    iam = bucket.get('iamConfiguration', {})
    require(str(bucket.get('projectNumber')) == NUMBER and bucket.get('location', '').lower() == 'us-east5'
            and iam.get('uniformBucketLevelAccess', {}).get('enabled') is True
            and iam.get('publicAccessPrevention') == 'enforced', 'private_dev_evidence_bucket_required')
    pool = cloud.request('iam', f'/v1/{POOL}')
    require(pool.get('state') == 'ACTIVE' and not pool.get('disabled')
            and pool.get('mode') in (None, 'MODE_UNSPECIFIED', 'FEDERATION_ONLY')
            and not pool.get('inlineCertificateIssuanceConfig') and not pool.get('inlineTrustConfig'),
            'existing_dev_federation_pool_required')
    providers = cloud.request('iam', f'/v1/{POOL}/providers', query={'pageSize': 100})
    require(not providers.get('nextPageToken') and all(provider.get('name') in {bootstrap.PROVIDER, PROVIDER}
            for provider in providers.get('workloadIdentityPoolProviders', [])), 'unexpected_dev_pool_provider')
    verify_provider(cloud.request('iam', f'/v1/{bootstrap.PROVIDER}'), planner_condition)
    condition = planner_condition.replace('jems-dev-foundation-plan', ENVIRONMENT)
    provider = cloud.request('iam', f'/v1/{PROVIDER}', missing=True)
    if provider is not None:
        verify_provider(provider, condition)
    missing_roles = []
    for role_id, (title, permissions) in ROLES.items():
        role = cloud.request('iam', f'/v1/{ROLE_PARENT}/{role_id}', missing=True)
        if role is None:
            missing_roles.append((role_id, title, permissions))
        else:
            require(not role.get('deleted') and role.get('stage') == 'GA'
                    and set(role.get('includedPermissions', [])) == set(permissions), 'conflicting_dev_executor_role')

    account = cloud.request('iam', ACCOUNT_PATH, missing=True)
    grants = {FEDERATION_ROLE: None}
    if account is not None:
        require(account.get('email') == EMAIL and not account.get('disabled'), 'conflicting_dev_executor_account')
        require(not cloud.request('iam', ACCOUNT_PATH + '/keys', query={'keyTypes': 'USER_MANAGED'}).get('keys'),
                'dev_executor_user_managed_key_present')
        existing = policy_read('iam', ACCOUNT_PATH)
        reconcile_policy(existing, SUBJECT, grants, only_executor=True)

    project_policy = policy_read('cloudresourcemanager', PROJECT_PATH)
    bucket_policy = policy_read('storage', BUCKET_IAM)
    project_target = reconcile_policy(project_policy, MEMBER, {f'{ROLE_PARENT}/{EXECUTOR_ROLE}': None})
    bucket_target = reconcile_policy(bucket_policy, MEMBER, EVIDENCE_GRANTS)

    for role_id, title, permissions in missing_roles:
        write('create_' + role_id, 'iam', 'POST', f'/v1/{ROLE_PARENT}', {
            'roleId': role_id, 'role': {'title': title, 'stage': 'GA', 'includedPermissions': permissions},
        })
    if account is None:
        write('create_keyless_dev_executor', 'iam', 'POST', f'/v1/projects/{PROJECT}/serviceAccounts', {
            'accountId': ACCOUNT, 'serviceAccount': {'displayName': 'Jems DEV API enablement executor'},
        })
    if provider is None:
        write('create_exact_github_oidc_provider', 'iam', 'POST', f'/v1/{POOL}/providers', {
            'attributeMapping': {'google.subject': 'assertion.sub'},
            'attributeCondition': condition,
            'oidc': {'issuerUri': 'https://token.actions.githubusercontent.com'},
        }, {'workloadIdentityPoolProviderId': PROVIDER_ID})

    policy_write('grant_dev_api_executor_role', 'cloudresourcemanager', PROJECT_PATH, project_policy, project_target)
    policy_write('grant_exact_evidence_access', 'storage', BUCKET_IAM, bucket_policy, bucket_target)
    # Enable impersonation last, after the two permission bindings have been verified.
    if account is not None or cloud.apply:
        policy = policy_read('iam', ACCOUNT_PATH)
        target = reconcile_policy(policy, SUBJECT, grants, only_executor=True)
        policy_write('bind_exact_immutable_github_subject', 'iam', ACCOUNT_PATH, policy, target)
    else:
        planned.append('bind_exact_immutable_github_subject')
    return planned


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Install the approved DEV-only identity and grants.')
    args = parser.parse_args()
    cloud = None
    try:
        condition = github_preflight()
        token = subprocess.run(
            ['gcloud', 'auth', 'print-access-token', '--quiet'],
            check=True, capture_output=True, timeout=30, text=True,
        ).stdout.strip()
        require(token and '\n' not in token, 'cloud_shell_admin_login_required')
        cloud = Cloud(token, False)
        planned = execute(cloud, condition)
        if args.apply and planned:
            cloud.apply = True
            execute(cloud, condition)
            cloud.apply = False
            require(not execute(cloud, condition), 'readback_incomplete')
        receipt = {
            'status': 'dev_api_setup_verified' if args.apply else 'read_only_check',
            'project': PROJECT, 'projectNumber': NUMBER, 'provider': PROVIDER_ID, 'account': EMAIL,
            'observed_at_utc': datetime.now(timezone.utc).isoformat(),
            'planned_changes': planned, 'writes': cloud.changes, 'api_batch_executed': False,
        }
        receipt['evidence_sha256'] = bootstrap.digest(receipt)
        print(json.dumps(receipt, sort_keys=True))
        return 0
    except (OSError, subprocess.SubprocessError):
        reason = 'cloud_shell_admin_login_required'
    except Stop as error:
        reason = str(error)
    except Exception:
        reason = 'unexpected_response'
    print(json.dumps({'status': 'stopped', 'reason': reason, 'writes': cloud.changes if cloud else [],
                      'evidence': cloud.evidence if cloud else {}}, sort_keys=True))
    return 1


if __name__ == '__main__':
    sys.exit(main())
