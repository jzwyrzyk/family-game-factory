#!/usr/bin/env python3
"""Install the narrow, expiring authority for the protected DEV image build."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import re
import sys
import urllib.request

import b1_admin_bootstrap as bootstrap
import dev_foundation_admin_setup as foundation_admin
import dev_foundation_apply as policy_tools
import dev_foundation_plan as planner
import dev_runtime_images as runtime
from dev_contract import account


TARGET = planner.target(planner.PROJECT_NUMBER)
PROJECT = TARGET['projectId']
ENV_ID = 28939181087
FOUNDATION_GENERATION = '1795967173726568'
FOUNDATION_OPERATIONS = '3101edd18dab774fe4c8f9b05ececc1340aa9d11a53e50145e7201497ee00e09'
FOUNDATION_RUN = '46279697286'
MEMBER = 'serviceAccount:' + runtime.ACCOUNT
SUBJECT = bootstrap.SUBJECT.replace('jems-dev-foundation-plan', runtime.ENVIRONMENT)
PROVIDER = bootstrap.POOL + '/providers/' + runtime.PROVIDER
ACCOUNT_POLICY = (('iam', 'service-accounts'), runtime.ACCOUNT, ())
ACCOUNT_ENDPOINT = f'https://iam.googleapis.com/v1/projects/{PROJECT}/serviceAccounts/{runtime.ACCOUNT}'
SOURCE_BUCKET = PROJECT + '-build-source'
ROLES = {
    'jemsDevImageSubmitter': {'cloudbuild.builds.create', 'cloudbuild.builds.get',
                             'resourcemanager.projects.get', 'serviceusage.services.use'},
    'jemsDevImageIdentityRead': {'iam.serviceAccounts.get', 'iam.serviceAccountKeys.list'},
    'jemsDevImageBucketRead': {'storage.buckets.get'},
}
require = planner.require


class AdminCloud(foundation_admin.AdminCloud):
    def get_policy(self, key):
        if key == ACCOUNT_POLICY:
            policy = self.iam_request(ACCOUNT_ENDPOINT + ':getIamPolicy', 'POST', {'options': {'requestedPolicyVersion': 3}})
            policy_tools.exact_policy(policy)
            return policy
        return super().get_policy(key)

    def set_policy(self, key, policy):
        if key == ACCOUNT_POLICY:
            policy_tools.exact_policy(policy)
            self.iam_request(ACCOUNT_ENDPOINT + ':setIamPolicy', 'POST', {'policy': policy})
            return
        super().set_policy(key, policy)


def scope(expires_at):
    expiry = foundation_admin.time_condition(expires_at)

    def condition(label, expression=expiry):
        return {'title': 'dev-image-' + label, 'expression': expression}

    def custom(name):
        return f'projects/{PROJECT}/roles/{name}'

    def bucket_key(name):
        return ('storage', 'buckets'), 'gs://' + name, ()

    def bucket_access(name, prefix, read_objects=False):
        root = f'projects/_/buckets/{name}'
        obj = expiry + f" && resource.name.startsWith('{root}/objects/{prefix}/')"
        return [(MEMBER, custom('jemsDevImageBucketRead'), condition('metadata')),
                (MEMBER, 'roles/storage.objectCreator', condition('append-' + prefix, obj)),
                *([(MEMBER, 'roles/storage.objectViewer', condition('read-' + prefix, obj))] if read_objects else [])]

    project = (('projects',), PROJECT, ())
    builder = (('iam', 'service-accounts'), account(TARGET, 'build'), ())
    registry = ('artifacts', 'repositories')
    location = ('--location', TARGET['region'])
    return {
        project: [(MEMBER, custom('jemsDevImageSubmitter'), condition('submit'))],
        builder: [(MEMBER, 'roles/iam.serviceAccountUser', condition('builder'))],
        bucket_key(SOURCE_BUCKET): bucket_access(SOURCE_BUCKET, 'source'),
        bucket_key(planner.BUCKET): bucket_access(planner.BUCKET, 'runtime-images', read_objects=True),
        # Repository policies reject IAM conditions. The keyless submitter
        # still requires its exact, expiring GitHub federation grant below.
        (registry, 'jems-dev-images', location): [(MEMBER, 'roles/artifactregistry.reader', None)],
        (registry, 'jems-dev-sandbox', location): [(MEMBER, 'roles/artifactregistry.reader', None)],
        ACCOUNT_POLICY: [(MEMBER, custom('jemsDevImageIdentityRead'), condition('keyless-read')),
                         (SUBJECT, bootstrap.FEDERATION_ROLE, condition('federation'))],
    }


def github_gate(source):
    opener = urllib.request.build_opener(bootstrap.NoRedirect())

    def get(path):
        with opener.open('https://api.github.com/repos/' + planner.REPOSITORY + path, timeout=20) as response:
            return json.load(response)

    main = get('/branches/main')
    require(main.get('protected') is True and main.get('commit', {}).get('sha') == source, 'DEV_IMAGE_MAIN_CHANGED')
    workflow = get(f'/actions/workflows/{runtime.ENVIRONMENT}.yml')
    require(workflow.get('state') == 'active' and workflow.get('path') == runtime.WORKFLOW_PATH, 'DEV_IMAGE_WORKFLOW_NOT_INSTALLED')
    path = '/environments/' + runtime.ENVIRONMENT
    env = get(path)
    rules = [rule for rule in env.get('protection_rules', []) if rule.get('type') == 'required_reviewers']
    require(env.get('id') == ENV_ID and env.get('can_admins_bypass') is False
            and env.get('deployment_branch_policy') == {'protected_branches': False, 'custom_branch_policies': True}
            and len(rules) == 1 and rules[0].get('prevent_self_review') is True
            and [(r.get('type'), r.get('reviewer', {}).get('id')) for r in rules[0]['reviewers']] == [('User', 356692244)],
            'DEV_IMAGE_EXACT_OWNER_GATE_REQUIRED')
    branch = get(path + '/deployment-branch-policies')
    require(branch.get('total_count') == 1 and [(b.get('type'), b.get('name')) for b in branch['branch_policies']] == [('branch', 'main')]
            and get('/actions/oidc/customization/sub').get('use_default') is True, 'DEV_IMAGE_GITHUB_SCOPE_CHANGED')
    return bootstrap.verify_bot(foundation_admin.BOT, foundation_admin.BOT_ID).replace('jems-dev-foundation-plan', runtime.ENVIRONMENT)


def inspect_provider(cloud, condition):
    url = 'https://iam.googleapis.com/v1/' + bootstrap.POOL
    pool = cloud.iam_request(url, 'GET')
    require(pool.get('name') == bootstrap.POOL and pool.get('state') == 'ACTIVE' and not pool.get('disabled'), 'DEV_IMAGE_POOL_MISMATCH')
    result = cloud.iam_request(url + '/providers?pageSize=100&showDeleted=true', 'GET')
    require(not result.get('nextPageToken'), 'DEV_IMAGE_PROVIDER_LIST_INCOMPLETE')
    old = {'github-dev-foundation-plan': 'jems-dev-foundation-plan', 'github-dev-api-enablement': 'jems-dev-api-enablement',
           'github-dev-foundation-apply': 'jems-dev-foundation-apply'}
    expected = {bootstrap.POOL + '/providers/' + name: condition.replace(runtime.ENVIRONMENT, env) for name, env in old.items()}
    provider_names = set(expected)
    expected[PROVIDER] = condition
    # The pool principal is shared by all providers. Recognize only the exact
    # later runtime contracts, each bound to a different environment subject.
    expected = {name: re.escape(value) for name, value in expected.items()}
    runtime_condition = condition.replace(runtime.ENVIRONMENT, 'jems-dev-runtime-create')
    expected[bootstrap.POOL + '/providers/github-dev-runtime-create'] = re.escape(runtime_condition) + (
        r" && assertion\.sha == '([a-f0-9]{40})' && assertion\.workflow_sha == '\1'")
    update_condition = condition.replace(runtime.ENVIRONMENT, 'jems-dev-runtime-update') + (
        " && assertion.ref_protected == 'true' && assertion.run_attempt == '1' && assertion.workflow_sha == assertion.sha")
    expected[bootstrap.POOL + '/providers/github-dev-runtime-update'] = re.escape(update_condition)
    present = set()
    for provider in result.get('workloadIdentityPoolProviders', []):
        name = provider['name']
        if provider.get('state') == 'DELETED' and name not in expected:
            continue
        oidc = provider.get('oidc', {})
        require(name not in present and name in expected and provider.get('state') == 'ACTIVE' and not provider.get('disabled')
                and provider.get('attributeMapping') == {'google.subject': 'assertion.sub'}
                and re.fullmatch(expected[name], provider.get('attributeCondition', ''))
                and oidc.get('issuerUri') == 'https://token.actions.githubusercontent.com'
                and not oidc.get('allowedAudiences') and not oidc.get('jwksJson'), 'DEV_IMAGE_PROVIDER_CONFLICT')
        present.add(name)
    require(provider_names <= present, 'DEV_IMAGE_EXISTING_PROVIDER_MISSING')
    return PROVIDER in present


def read_setup(cloud, condition, expires_at):
    cloud.verify_target()
    receipt = json.loads(cloud.read('foundation-apply/verified.json', FOUNDATION_GENERATION, 16000))
    require(receipt.get('status') == 'DEV_FOUNDATION_VERIFIED' and receipt.get('target') == TARGET
            and receipt.get('applyRunId') == FOUNDATION_RUN and receipt.get('operationsSha256') == FOUNDATION_OPERATIONS,
            'DEV_IMAGE_FOUNDATION_RECEIPT_MISMATCH')
    account_rows = cloud.gcloud('iam', 'service-accounts', 'list')
    ids = {row['email']: row for row in account_rows}
    for email in ({runtime.ACCOUNT} if runtime.ACCOUNT in ids else set()) | {account(TARGET, 'build')}:
        require(ids[email].get('projectId') == PROJECT and not ids[email].get('disabled')
                and cloud.gcloud('iam', 'service-accounts', 'keys', 'list', '--iam-account', email,
                                 '--managed-by=user') == [], 'DEV_IMAGE_KEYLESS_ACCOUNTS_REQUIRED')
    bucket = cloud.gcloud('storage', 'buckets', 'describe', 'gs://' + SOURCE_BUCKET, '--raw')
    iam = bucket.get('iamConfiguration', {})
    require(str(bucket.get('projectNumber', bucket.get('project_number'))) == TARGET['projectNumber']
            and str(bucket.get('location', '')).lower() == TARGET['region']
            and bucket.get('uniform_bucket_level_access', iam.get('uniformBucketLevelAccess', {}).get('enabled')) is True
            and bucket.get('public_access_prevention', iam.get('publicAccessPrevention')) == 'enforced', 'DEV_IMAGE_SOURCE_BUCKET_MISMATCH')
    roles = {entry['name']: entry for entry in cloud.gcloud('iam', 'roles', 'list', '--show-deleted')}
    missing = []
    for name, permissions in sorted(ROLES.items()):
        full = f'projects/{PROJECT}/roles/{name}'
        if full not in roles:
            missing.append(name)
            continue
        role = cloud.gcloud('iam', 'roles', 'describe', name)
        require(role.get('name') == full and role.get('stage') == 'GA' and not role.get('deleted')
                and set(role.get('includedPermissions', [])) == permissions, 'DEV_IMAGE_CUSTOM_ROLE_MISMATCH')
    grants = {}
    for key, additions in scope(expires_at).items():
        current = cloud.get_policy(key) if key != ACCOUNT_POLICY or runtime.ACCOUNT in ids else {'bindings': []}
        seen = [(member, binding['role'], binding.get('condition')) for binding in current.get('bindings', [])
                for member in binding['members'] if key == ACCOUNT_POLICY or member in {MEMBER, SUBJECT}]
        require(all(entry in additions for entry in seen), 'DEV_IMAGE_UNEXPECTED_EXISTING_GRANT')
        grants[key] = [entry for entry in additions if entry not in seen]
    return missing, runtime.ACCOUNT not in ids, not inspect_provider(cloud, condition), grants


def proposal(source, expires_at, condition, delta):
    roles, create_account, create_provider, grants = delta
    return {'version': 1, 'target': TARGET, 'operatorSource': source, 'expiresAt': expires_at,
            'account': runtime.ACCOUNT, 'provider': PROVIDER, 'providerCondition': condition,
            'rolesToCreate': {name: sorted(ROLES[name]) for name in roles}, 'createAccount': create_account,
            'createProvider': create_provider, 'grantsToAdd': [{'resource': key[1], 'grants': grants[key]}
                                                             for key in grants if grants[key]]}


def install(cloud, source, expires_at, condition, approved_sha):
    delta = read_setup(cloud, condition, expires_at)
    reviewed = proposal(source, expires_at, condition, delta)
    digest = planner.digest(reviewed)
    if approved_sha is None:
        return {'status': 'DEV_IMAGE_SETUP_PLAN', 'planSha256': digest, **reviewed}
    require(digest == approved_sha, 'DEV_IMAGE_SETUP_PLAN_CHANGED')
    roles, create_account, create_provider, grants = delta
    for name in roles:
        cloud.gcloud('iam', 'roles', 'create', name, '--title=' + name, '--stage=GA',
                     '--permissions=' + ','.join(sorted(ROLES[name])))
    if create_account:
        cloud.gcloud('iam', 'service-accounts', 'create', 'jems-dev-image-submit', '--display-name=Jems DEV image submitter')
    if create_provider:
        cloud.gcloud('iam', 'workload-identity-pools', 'providers', 'create-oidc', PROVIDER,
                     '--issuer-uri=https://token.actions.githubusercontent.com', '--attribute-mapping=google.subject=assertion.sub',
                     '--attribute-condition=' + condition)
    for key, additions in grants.items():
        if not additions:
            continue
        current = cloud.get_policy(key)
        permitted = scope(expires_at)[key]
        for entry in current.get('bindings', []):
            for member in entry['members']:
                if key == ACCOUNT_POLICY or member in {MEMBER, SUBJECT}:
                    require((member, entry['role'], entry.get('condition')) in permitted, 'DEV_IMAGE_UNEXPECTED_EXISTING_GRANT')
        updated = current
        for member, role, guard in additions:
            updated, _ = bootstrap.add_binding(updated, member, role, guard)
        expected = policy_tools.exact_policy(updated)
        if expected != policy_tools.exact_policy(current):
            cloud.set_policy(key, updated)
        require(policy_tools.exact_policy(cloud.get_policy(key)) == expected, 'DEV_IMAGE_POLICY_READBACK_MISMATCH')
    remaining_roles, missing_account, missing_provider, remaining = read_setup(cloud, condition, expires_at)
    require(not (remaining_roles or missing_account or missing_provider or any(remaining.values())), 'DEV_IMAGE_SETUP_READBACK_FAILED')
    return {'status': 'DEV_IMAGE_SETUP_VERIFIED', 'target': TARGET, 'planSha256': digest,
            'expiresAt': expires_at, 'rolesCreated': len(roles), 'grantsAdded': sum(map(len, grants.values())), 'buildSubmitted': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True)
    parser.add_argument('--expires-at', required=True)
    parser.add_argument('--approve-plan-sha256')
    args = parser.parse_args()
    try:
        require(bool(re.fullmatch('[a-f0-9]{40}', args.source)), 'DEV_IMAGE_PROTECTED_SOURCE_REQUIRED')
        require(bool(re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', args.expires_at)), 'DEV_IMAGE_EXACT_UTC_EXPIRY_REQUIRED')
        now = datetime.now(timezone.utc)
        require(now + timedelta(hours=1) < datetime.fromisoformat(args.expires_at) <= now + timedelta(hours=4),
                'DEV_IMAGE_SETUP_EXPIRY_OUT_OF_RANGE')
        require(args.approve_plan_sha256 is None or bool(re.fullmatch('[a-f0-9]{64}', args.approve_plan_sha256)), 'DEV_IMAGE_APPROVAL_DIGEST_REQUIRED')
        condition = github_gate(args.source)
        token = planner.command(['gcloud', 'auth', 'print-access-token', '--quiet']).decode().strip()
        require(bool(token) and len(token.split()) == 1, 'DEV_IMAGE_ADMIN_LOGIN_REQUIRED')
        result = install(AdminCloud(token), args.source, args.expires_at, condition, args.approve_plan_sha256)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (planner.DevError, bootstrap.Stop, KeyError, ValueError, OSError, TypeError) as error:
        check = str(error)
        print(json.dumps({'status': 'DEV_IMAGE_SETUP_STOPPED',
                          'check': check if re.fullmatch(r'[A-Z_0-9]{5,95}', check) else type(error).__name__,
                          'stage': getattr(error, 'stage', None)}, sort_keys=True))
        return 2


if __name__ == '__main__':
    sys.exit(main())
