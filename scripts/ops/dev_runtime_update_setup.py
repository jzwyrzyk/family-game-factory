#!/usr/bin/env python3
"""Review/install persistent DEV-only update federation and private evidence access.

Default execution is a read-only live delta plan. An unchanged explicit plan
digest is required for additive setup writes. Existing release privileges,
runtime services, secrets, App keys and production are never modified here.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

import b1_admin_bootstrap as bootstrap
import dev_foundation_admin_setup as admin
import dev_foundation_apply as policies
import dev_foundation_plan as planner
import dev_runtime_admin_setup as first_runtime
import dev_runtime_update as update
from dev_contract import account, required_secrets

TARGET = planner.target(planner.PROJECT_NUMBER)
PROJECT = TARGET['projectId']
MEMBER = 'serviceAccount:' + update.ACCOUNT
SUBJECT = bootstrap.SUBJECT.replace('jems-dev-foundation-plan', update.ENVIRONMENT)
PROVIDER = bootstrap.POOL + '/providers/' + update.PROVIDER
ACCOUNT_POLICY = (('iam', 'service-accounts'), update.ACCOUNT, ())
BUCKET_POLICY = (('storage', 'buckets'), 'gs://' + planner.BUCKET, ())
ROLE_PREFIX = f'projects/{PROJECT}/roles/'
ROLES = {'jemsDevUpdateBucketRead': {'storage.buckets.get'},
         'jemsDevUpdateEvidenceRead': {'storage.objects.get'},
         'jemsDevUpdateEvidenceAppend': {'storage.objects.create'}}
require = planner.require


class AdminCloud(first_runtime.AdminCloud):
    def __init__(self, token):
        super().__init__(token)
        self.identity = update.ACCOUNT


def scope():
    root = f'projects/_/buckets/{planner.BUCKET}'
    def condition(label, expression):
        return {'title': 'dev-update-' + label, 'expression': expression}
    reads = ' || '.join(f"resource.name.startsWith('{root}/objects/{prefix}')"
                       for prefix in ('runtime-release/', 'runtime-images/', update.RECEIPTS))
    return {
        ACCOUNT_POLICY: [(SUBJECT, bootstrap.FEDERATION_ROLE, None)],
        BUCKET_POLICY: [
            (MEMBER, ROLE_PREFIX + 'jemsDevUpdateBucketRead', condition('bucket',
                f"resource.type == 'storage.googleapis.com/Bucket' && resource.name == '{root}'")),
            (MEMBER, ROLE_PREFIX + 'jemsDevUpdateEvidenceRead', condition('read-evidence',
                "resource.type == 'storage.googleapis.com/Object' && (" + reads + ')')),
            (MEMBER, ROLE_PREFIX + 'jemsDevUpdateEvidenceAppend', condition('append-evidence',
                f"resource.type == 'storage.googleapis.com/Object' && resource.name.startsWith('{root}/objects/{update.RECEIPTS}')")),
        ],
    }


def github_gate(source, environment_id, fetch=None):
    fetch = fetch or (lambda path: update.image_ops.github(path.lstrip('/')))
    branch = fetch('/branches/main')
    workflow = fetch('/actions/workflows/' + update.ENVIRONMENT + '.yml')
    require(branch.get('protected') is True and branch.get('commit', {}).get('sha') == source
            and workflow.get('state') == 'active' and workflow.get('path') == update.WORKFLOW_PATH,
            'DEV_UPDATE_PROTECTED_SOURCE_REQUIRED')
    path = '/environments/' + update.ENVIRONMENT
    env = fetch(path)
    reviewers = [rule for rule in env.get('protection_rules', []) if rule.get('type') == 'required_reviewers']
    require(str(env.get('id')) == environment_id and env.get('can_admins_bypass') is False
            and env.get('deployment_branch_policy') == {'protected_branches': False, 'custom_branch_policies': True}
            and len(reviewers) == 1 and reviewers[0].get('prevent_self_review') is True
            and [(r.get('type'), r.get('reviewer', {}).get('id')) for r in reviewers[0]['reviewers']] == [('User', 356692244)],
            'DEV_UPDATE_EXACT_OWNER_GATE_REQUIRED')
    branches = fetch(path + '/deployment-branch-policies')
    require(branches.get('total_count') == 1
            and [(value.get('type'), value.get('name')) for value in branches['branch_policies']] == [('branch', 'main')]
            and fetch('/actions/oidc/customization/sub').get('use_default') is True,
            'DEV_UPDATE_GITHUB_SCOPE_CHANGED')
    condition = bootstrap.verify_bot(admin.BOT, admin.BOT_ID).replace('jems-dev-foundation-plan', update.ENVIRONMENT)
    return condition + " && assertion.ref_protected == 'true' && assertion.run_attempt == '1' && assertion.workflow_sha == assertion.sha"


def inspect_provider(cloud, condition):
    endpoint = 'https://iam.googleapis.com/v1/' + bootstrap.POOL
    pool = cloud.iam_request(endpoint, 'GET')
    require(pool.get('name') == bootstrap.POOL and pool.get('state') == 'ACTIVE' and not pool.get('disabled'),
            'DEV_UPDATE_POOL_MISMATCH')
    result = cloud.iam_request(endpoint + '/providers?pageSize=100&showDeleted=true', 'GET')
    require(not result.get('nextPageToken'), 'DEV_UPDATE_PROVIDER_LIST_INCOMPLETE')
    # IAM subjects belong to the pool, not to one provider. Every installed
    # sibling must retain its reviewed, different exact environment condition;
    # a broad sibling could otherwise mint this update principal.
    old = {'github-dev-foundation-plan': 'jems-dev-foundation-plan', 'github-dev-api-enablement': 'jems-dev-api-enablement',
           'github-dev-foundation-apply': 'jems-dev-foundation-apply',
           update.image_ops.PROVIDER: update.image_ops.ENVIRONMENT}
    previous = bootstrap.bot_condition(admin.BOT, admin.BOT_ID)
    wanted = {bootstrap.POOL + '/providers/' + name: re.escape(previous.replace('jems-dev-foundation-plan', environment))
              for name, environment in old.items()}
    # First-runtime readback used a source-pinned provider. The exact old SHA
    # can vary with its reviewed install, but both pins must be the same SHA.
    wanted[first_runtime.PROVIDER] = re.escape(previous.replace('jems-dev-foundation-plan', first_runtime.runtime.ENVIRONMENT)) + (
        r" && assertion\.sha == '([a-f0-9]{40})' && assertion\.workflow_sha == '\1'")
    required = set(wanted)
    wanted[PROVIDER] = re.escape(condition)
    seen = set()
    for value in result.get('workloadIdentityPoolProviders', []):
        name = value.get('name')
        if value.get('state') == 'DELETED' and name not in wanted:
            continue
        oidc = value.get('oidc', {})
        require(name not in seen and name in wanted and value.get('state') == 'ACTIVE' and not value.get('disabled')
                and value.get('attributeMapping') == {'google.subject': 'assertion.sub'}
                and re.fullmatch(wanted[name], value.get('attributeCondition', ''))
                and oidc.get('issuerUri') == 'https://token.actions.githubusercontent.com'
                and not oidc.get('allowedAudiences') and not oidc.get('jwksJson'), 'DEV_UPDATE_PROVIDER_CONFLICT')
        seen.add(name)
    require(required <= seen, 'DEV_UPDATE_EXISTING_PROVIDER_MISSING')
    return PROVIDER in seen


def check_grants(policy, key, expected):
    policies.exact_policy(policy)
    relevant = [(member, binding['role'], binding.get('condition')) for binding in policy.get('bindings', [])
                for member in binding.get('members', []) if (key == ACCOUNT_POLICY and binding['role'] in
                    {'roles/iam.workloadIdentityUser', 'roles/iam.serviceAccountTokenCreator'}) or member == MEMBER]
    require(all(value in expected for value in relevant), 'DEV_UPDATE_UNEXPECTED_EXISTING_TRUST')
    return [value for value in expected if value not in relevant]


def verify_release_access(cloud, previous):
    metadata = cloud.gcloud('iam', 'service-accounts', 'describe', update.ACCOUNT)
    require(metadata.get('email') == update.ACCOUNT and metadata.get('projectId') == PROJECT and not metadata.get('disabled')
            and cloud.gcloud('iam', 'service-accounts', 'keys', 'list', '--iam-account', update.ACCOUNT, '--managed-by=user') == [],
            'DEV_UPDATE_EXISTING_KEYLESS_RELEASE_ACCOUNT_REQUIRED')
    role = cloud.gcloud('iam', 'roles', 'describe', planner.foundation.RELEASE_ROLE)
    require(role.get('name') == planner.foundation.release_role(TARGET) and role.get('stage') == 'GA'
            and not role.get('deleted') and set(role.get('includedPermissions', [])) == planner.foundation.RELEASE_PERMISSIONS,
            'DEV_UPDATE_EXISTING_RELEASE_ROLE_CHANGED')
    expected = {
        (('projects',), PROJECT, ()): {planner.foundation.release_role(TARGET)},
        **{(('iam', 'service-accounts'), account(TARGET, component), ()): {'roles/iam.serviceAccountUser'}
           for component in update.release.ORDER},
        **{(('artifacts', 'repositories'), name, ('--location', TARGET['region'])): {'roles/artifactregistry.reader'}
           for name in ('jems-dev-images', 'jems-dev-sandbox')},
        **{(('secrets',), 'jems-dev-' + suffix, ()): {'roles/secretmanager.viewer'} for suffix in required_secrets(previous)},
    }
    for key, roles in expected.items():
        policy = cloud.get_policy(key)
        granted = {binding['role'] for binding in policy.get('bindings', []) if MEMBER in binding.get('members', [])
                   and not binding.get('condition')}
        require(granted == roles and not any(MEMBER in binding.get('members', []) and binding.get('condition')
                for binding in policy.get('bindings', [])), 'DEV_UPDATE_EXISTING_RELEASE_GRANTS_CHANGED')


def read_setup(cloud, baseline, condition):
    cloud.verify_target()
    previous = update.load_previous(cloud, TARGET, baseline)
    verify_release_access(cloud, previous)
    update.verify_baseline(previous, cloud)
    role_rows = cloud.gcloud('iam', 'roles', 'list', '--show-deleted')
    roles = {value['name'] for value in role_rows}
    missing = []
    for name, permissions in ROLES.items():
        if ROLE_PREFIX + name not in roles:
            missing.append(name)
        else:
            role = cloud.gcloud('iam', 'roles', 'describe', name)
            require(role.get('name') == ROLE_PREFIX + name and role.get('stage') == 'GA' and not role.get('deleted')
                    and set(role.get('includedPermissions', [])) == permissions, 'DEV_UPDATE_EVIDENCE_ROLE_CONFLICT')
    additions = {key: check_grants(cloud.get_policy(key), key, values) for key, values in scope().items()}
    return missing, not inspect_provider(cloud, condition), additions


def install(cloud, source, environment_id, baseline, condition, approved_sha=None):
    missing, new_provider, additions = read_setup(cloud, baseline, condition)
    plan = {'version': 1, 'target': TARGET, 'operatorSource': source, 'environmentId': environment_id,
            'executor': update.ACCOUNT, 'baseline': baseline, 'persistentTrust': True,
            'provider': PROVIDER, 'providerCondition': condition, 'createProvider': new_provider,
            'rolesToCreate': {name: sorted(ROLES[name]) for name in missing},
            'grantsToAdd': [{'resource': key[1], 'resourceType': '/'.join(key[0]), 'grants': values}
                            for key, values in additions.items() if values],
            'existingReleaseRoleUnchanged': True, 'runtimeMutations': 0,
            'limitation': 'Existing release role permits DEV project revision/traffic updates; workflow restricts four named services. Live effective permissions and update acceptance remain separate.'}
    digest = planner.digest(plan)
    if approved_sha is None:
        return {'status': 'DEV_UPDATE_SETUP_PLAN', 'planSha256': digest, **plan}
    require(approved_sha == digest, 'DEV_UPDATE_SETUP_PLAN_CHANGED')
    for name in missing:
        cloud.gcloud('iam', 'roles', 'create', name, '--title=' + name, '--stage=GA',
                     '--permissions=' + ','.join(sorted(ROLES[name])))
    if new_provider:
        cloud.gcloud('iam', 'workload-identity-pools', 'providers', 'create-oidc', PROVIDER,
                     '--issuer-uri=https://token.actions.githubusercontent.com', '--attribute-mapping=google.subject=assertion.sub',
                     '--attribute-condition=' + condition)
    for key, values in additions.items():
        if not values:
            continue
        current = cloud.get_policy(key)
        check_grants(current, key, scope()[key])
        updated = current
        for member, role, guard in values:
            updated, _ = bootstrap.add_binding(updated, member, role, guard)
        expected = policies.exact_policy(updated)
        if expected != policies.exact_policy(current):
            cloud.set_policy(key, updated)
        require(policies.exact_policy(cloud.get_policy(key)) == expected, 'DEV_UPDATE_SETUP_POLICY_READBACK_FAILED')
    remaining_roles, provider_missing, remaining = read_setup(cloud, baseline, condition)
    require(not (remaining_roles or provider_missing or any(remaining.values())), 'DEV_UPDATE_SETUP_READBACK_FAILED')
    return {'status': 'DEV_UPDATE_SETUP_VERIFIED', 'planSha256': digest, 'target': TARGET,
            'runtimeMutations': 0, 'effectiveWorkflowAccessVerified': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True)
    parser.add_argument('--environment-id', required=True)
    parser.add_argument('--baseline-source', required=True)
    parser.add_argument('--baseline-kind', choices=('initial', 'update'), required=True)
    parser.add_argument('--baseline-generation', required=True)
    parser.add_argument('--baseline-sha256', required=True)
    parser.add_argument('--approve-plan-sha256')
    args = parser.parse_args()
    try:
        require(os.environ.get('GITHUB_ACTIONS') != 'true'
                and not any(key.startswith(('CLOUDSDK_API_ENDPOINT_OVERRIDES_', 'GOOGLE_ENDPOINT', 'GOOGLE_IMPERSONATE_'))
                            or key in {'GOOGLE_OAUTH_ACCESS_TOKEN', 'GOOGLE_CREDENTIALS', 'CLOUDSDK_AUTH_ACCESS_TOKEN',
                                       'CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE', 'CLOUDSDK_AUTH_IMPERSONATE_SERVICE_ACCOUNT'}
                            for key in os.environ), 'DEV_UPDATE_TRUSTED_ADMIN_SESSION_REQUIRED')
        require(all(re.fullmatch(update.SHA, value) for value in (args.source, args.baseline_source))
                and all(re.fullmatch(update.GENERATION, value) for value in (args.environment_id, args.baseline_generation))
                and re.fullmatch(update.DIGEST, args.baseline_sha256)
                and (args.approve_plan_sha256 is None or re.fullmatch(update.DIGEST, args.approve_plan_sha256)),
                'DEV_UPDATE_SETUP_INPUTS_INVALID')
        require(planner.command(['git', 'rev-parse', 'HEAD']).decode().strip() == args.source
                and not planner.command(['git', 'status', '--porcelain', '--untracked-files=no']),
                'DEV_UPDATE_SETUP_CHECKOUT_MISMATCH')
        condition = github_gate(args.source, args.environment_id)
        baseline = {'previousCandidate': args.baseline_source, 'previousManifestKind': args.baseline_kind,
                    'previousManifestGeneration': args.baseline_generation, 'previousManifestSha256': args.baseline_sha256}
        token = planner.command(['gcloud', 'auth', 'print-access-token', '--quiet']).decode().strip()
        require(bool(token) and len(token.split()) == 1, 'DEV_UPDATE_ADMIN_LOGIN_REQUIRED')
        print(json.dumps(install(AdminCloud(token), args.source, args.environment_id, baseline, condition,
                                 args.approve_plan_sha256), sort_keys=True))
        return 0
    except (planner.DevError, bootstrap.Stop, KeyError, ValueError, OSError, TypeError) as error:
        check = str(error)
        print(json.dumps({'status': 'DEV_UPDATE_SETUP_STOPPED',
                          'check': check if re.fullmatch(r'[A-Z_0-9]{5,100}', check) else type(error).__name__}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
