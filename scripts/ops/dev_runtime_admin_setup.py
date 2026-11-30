#!/usr/bin/env python3
"""Prepare the one-time DEV administrator create and scoped GitHub readback."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
import re
import sys
import urllib.request

import b1_admin_bootstrap as bootstrap
import dev_foundation_admin_setup as admin
import dev_foundation_apply as policies
import dev_foundation_plan as planner
import dev_runtime_create as runtime
import dev_runtime_images as images
from dev_contract import account, required_secrets, service
from dev_release import ORDER, describe, verify_access, verify_inputs, verify_installed, verify_service


TARGET = planner.target(planner.PROJECT_NUMBER)
PROJECT, NUMBER, REGION = (TARGET[key] for key in ('projectId', 'projectNumber', 'region'))
WORKFLOW_PATH = f'.github/workflows/{runtime.ENVIRONMENT}.yml'
MEMBER = 'serviceAccount:' + runtime.ACCOUNT
SUBJECT = bootstrap.SUBJECT.replace('jems-dev-foundation-plan', runtime.ENVIRONMENT)
PROVIDER = bootstrap.POOL + '/providers/' + runtime.PROVIDER
ACCOUNT_POLICY = (('iam', 'service-accounts'), runtime.ACCOUNT, ())
ROLE_PREFIX = f'projects/{PROJECT}/roles/'
ROLES = {
    'jemsDevRuntimeSourceRead': {'resourcemanager.projects.get', 'serviceusage.services.use', 'cloudbuild.builds.get'},
    'jemsDevRuntimeIdentityRead': {'iam.serviceAccounts.get', 'iam.serviceAccountKeys.list'},
    'jemsDevRuntimeBucketRead': {'storage.buckets.get'},
    'jemsDevRuntimeEvidenceRead': {'storage.objects.get'},
    'jemsDevRuntimeEvidenceAppend': {'storage.objects.create'},
    'jemsDevRuntimeSecretMetadata': {'secretmanager.versions.get'},
    'jemsDevRuntimeServiceRead': {'run.services.get', 'run.services.getIamPolicy'},
    'jemsDevRuntimeIapRead': {'iap.webServices.getIamPolicy'},
}
require = planner.require


class AdminCloud(admin.AdminCloud):
    def __init__(self, token):
        super().__init__(token)
        self.receipts = runtime.RECEIPTS

    def run(self, *args):
        return self.gcloud(*args, timeout=160)

    def special_policy_url(self, key):
        group, name, flags = key
        if key == ACCOUNT_POLICY:
            return f'https://iam.googleapis.com/v1/projects/{PROJECT}/serviceAccounts/{runtime.ACCOUNT}'
        if group == ('run', 'services') and not flags and name in {service(c) for c in ORDER}:
            return f'https://run.googleapis.com/v1/projects/{PROJECT}/locations/{REGION}/services/{name}'
        if group == ('iap', 'web') and not flags and name in {service('app'), service('preview')}:
            return f'https://iap.googleapis.com/v1/projects/{NUMBER}/iap_web/cloud_run-{REGION}/services/{name}'
        return None

    def get_policy(self, key):
        url = self.special_policy_url(key)
        if url is None:
            return super().get_policy(key)
        if key[0] == ('run', 'services'):
            result = self.iam_request(url + ':getIamPolicy?options.requestedPolicyVersion=3', 'GET')
        else:
            result = self.iam_request(url + ':getIamPolicy', 'POST', {'options': {'requestedPolicyVersion': 3}})
        policies.exact_policy(result)
        return result

    def set_policy(self, key, policy):
        url = self.special_policy_url(key)
        if url is None:
            return super().set_policy(key, policy)
        policies.exact_policy(policy)
        self.iam_request(url + ':setIamPolicy', 'POST', {'policy': policy})


def scope(candidate, expiry):
    guard = admin.time_condition(expiry)

    def grant(role, label, condition=guard, member=MEMBER):
        return (member, ROLE_PREFIX + role if role in ROLES else role,
                {'title': 'dev-runtime-' + label, 'expression': condition} if condition else None)

    def objects(*paths):
        root = f'projects/_/buckets/{planner.BUCKET}/objects/'
        return guard + ' && resource.name in ' + repr([root + path for path in paths])

    root = runtime.RECEIPTS + candidate + '/'
    result = {
        (('projects',), PROJECT, ()): [grant('jemsDevRuntimeSourceRead', 'source')],
        (('storage', 'buckets'), 'gs://' + planner.BUCKET, ()): [
            grant('jemsDevRuntimeBucketRead', 'bucket'),
            grant('jemsDevRuntimeEvidenceRead', 'input-and-receipt', objects(
                root + 'manifest.json', root + 'protected-verified.json',
                *(f'{images.RECEIPTS}{candidate}/{group}/verified.json' for group in images.GROUPS))),
            grant('jemsDevRuntimeEvidenceAppend', 'verified-receipt', objects(root + 'protected-verified.json'))],
        ACCOUNT_POLICY: [grant('jemsDevRuntimeIdentityRead', 'keyless-read'),
                         grant(bootstrap.FEDERATION_ROLE, 'federation', member=SUBJECT)],
    }
    for component in ORDER:
        result[(('run', 'services'), service(component), ())] = [grant('jemsDevRuntimeServiceRead', 'service')]
    for component in ('app', 'preview'):
        result[(('iap', 'web'), service(component), ())] = [grant('jemsDevRuntimeIapRead', 'iap')]
    for name in ('app-config', 'gateway-config', 'preview-config', 'github-app-key'):
        result[(('secrets',), 'jems-dev-' + name, ())] = [grant('jemsDevRuntimeSecretMetadata', 'secret-metadata')]
    for name in ('jems-dev-images', 'jems-dev-sandbox'):
        # Artifact Registry repository policies lack conditional bindings.
        # Only the source-pinned, expiring federation grant can mint credentials.
        result[(('artifacts', 'repositories'), name, ('--location', REGION))] = [grant('roles/artifactregistry.reader', '', None)]
    return result


def github(path):
    url = 'https://api.github.com/repos/' + planner.REPOSITORY + path
    with urllib.request.build_opener(bootstrap.NoRedirect()).open(url, timeout=20) as response:
        return json.load(response)


def github_gate(source, environment_id, fetch=github):
    branch = fetch('/branches/main')
    workflow = fetch(f'/actions/workflows/{runtime.ENVIRONMENT}.yml')
    require(branch.get('protected') is True and branch.get('commit', {}).get('sha') == source
            and workflow.get('state') == 'active' and workflow.get('path') == WORKFLOW_PATH,
            'DEV_RUNTIME_PROTECTED_SOURCE_REQUIRED')
    path = '/environments/' + runtime.ENVIRONMENT
    env = fetch(path)
    reviewers = [rule for rule in env.get('protection_rules', []) if rule.get('type') == 'required_reviewers']
    require(str(env.get('id')) == environment_id and env.get('can_admins_bypass') is False
            and env.get('deployment_branch_policy') == {'protected_branches': False, 'custom_branch_policies': True}
            and len(reviewers) == 1 and reviewers[0].get('prevent_self_review') is True
            and [(r.get('type'), r.get('reviewer', {}).get('id')) for r in reviewers[0]['reviewers']] == [('User', 356692244)],
            'DEV_RUNTIME_EXACT_OWNER_GATE_REQUIRED')
    branch_policy = fetch(path + '/deployment-branch-policies')
    require(branch_policy.get('total_count') == 1
            and [(b.get('type'), b.get('name')) for b in branch_policy['branch_policies']] == [('branch', 'main')]
            and fetch('/actions/oidc/customization/sub').get('use_default') is True,
            'DEV_RUNTIME_GITHUB_SCOPE_CHANGED')
    condition = bootstrap.verify_bot(admin.BOT, admin.BOT_ID).replace('jems-dev-foundation-plan', runtime.ENVIRONMENT)
    return condition + f" && assertion.sha == '{source}' && assertion.workflow_sha == '{source}'"


def require_admin_target(_manifest, cloud):
    # This phase uses the existing administrator. The protected job independently
    # verifies its own keyless account and exact WIF configuration.
    cloud.verify_target()


def create_admin(cloud, request, approved_sha):
    cloud.verify_target()
    manifest, receipts = runtime.load_inputs(cloud, TARGET, request)
    require(request['run'] == receipts[1].get('submitRunId'), 'DEV_RUNTIME_ADMIN_IMAGE_RUN_MISMATCH')
    verify_inputs(manifest, cloud, receipts, verify_operator=require_admin_target)
    observed = cloud.gcloud('run', 'services', 'list', '--region', REGION)
    require(isinstance(observed, list), 'DEV_RUNTIME_SERVICE_INVENTORY_REQUIRED')
    existing = {row['metadata']['name'] for row in observed}
    services = {}
    for component in ORDER:
        if service(component) in existing:
            services[component] = verify_service(manifest, component, describe(manifest, cloud, component))
            verify_access(manifest, cloud, component, allow_missing=True)
    plan = {'target': TARGET, 'inputs': request, 'preexistingServices': services,
            'servicesInScope': [service(c) for c in ORDER], 'providerCapabilitiesEnabled': False}
    digest = planner.digest(plan)
    if approved_sha is None:
        return {'status': 'DEV_RUNTIME_ADMIN_CREATE_PLAN', 'planSha256': digest, **plan}
    require(digest == approved_sha, 'DEV_RUNTIME_ADMIN_CREATE_PLAN_CHANGED')
    return runtime.install(cloud, TARGET, request, verify_operator=require_admin_target)


def missing_provider(cloud, condition):
    url = 'https://iam.googleapis.com/v1/' + bootstrap.POOL
    pool = cloud.iam_request(url, 'GET')
    require(pool.get('name') == bootstrap.POOL and pool.get('state') == 'ACTIVE' and not pool.get('disabled'),
            'DEV_RUNTIME_POOL_MISMATCH')
    response = cloud.iam_request(url + '/providers?pageSize=100&showDeleted=true', 'GET')
    require(not response.get('nextPageToken'), 'DEV_RUNTIME_PROVIDER_LIST_INCOMPLETE')
    old = {'github-dev-foundation-plan': 'jems-dev-foundation-plan', 'github-dev-api-enablement': 'jems-dev-api-enablement',
           'github-dev-foundation-apply': 'jems-dev-foundation-apply', images.PROVIDER: images.ENVIRONMENT}
    previous = bootstrap.bot_condition(admin.BOT, admin.BOT_ID)
    wanted = {bootstrap.POOL + '/providers/' + provider: previous.replace('jems-dev-foundation-plan', env)
              for provider, env in old.items()}
    required = set(wanted)
    wanted[PROVIDER] = condition
    seen = set()
    for provider in response.get('workloadIdentityPoolProviders', []):
        name = provider['name']
        if provider.get('state') == 'DELETED' and name not in wanted:
            continue
        oidc = provider.get('oidc', {})
        require(name not in seen and name in wanted and provider.get('state') == 'ACTIVE' and not provider.get('disabled')
                and provider.get('attributeMapping') == {'google.subject': 'assertion.sub'}
                and provider.get('attributeCondition') == wanted[name] and oidc.get('issuerUri') == 'https://token.actions.githubusercontent.com'
                and not oidc.get('allowedAudiences') and not oidc.get('jwksJson'), 'DEV_RUNTIME_PROVIDER_CONFLICT')
        seen.add(name)
    require(required <= seen, 'DEV_RUNTIME_EXISTING_PROVIDER_MISSING')
    return PROVIDER not in seen


def check_grants(policy, key, expected):
    seen = [(member, binding['role'], binding.get('condition')) for binding in policy.get('bindings', [])
            for member in binding['members'] if key == ACCOUNT_POLICY or member in (MEMBER, SUBJECT)]
    require(all(item in expected for item in seen), 'DEV_RUNTIME_UNEXPECTED_EXISTING_GRANT')
    return [item for item in expected if item not in seen]


def read_setup(cloud, request, expiry, condition):
    cloud.verify_target()
    manifest, receipts = runtime.load_inputs(cloud, TARGET, request)
    require(request['run'] == receipts[1].get('submitRunId'), 'DEV_RUNTIME_ADMIN_IMAGE_RUN_MISMATCH')
    require(set(required_secrets(manifest)) == {'app-config', 'gateway-config', 'preview-config', 'github-app-key'},
            'DEV_RUNTIME_INITIAL_SECRETS_CHANGED')
    verify_installed(manifest, cloud, receipts, verify_operator=require_admin_target)
    identities = {row['email']: row for row in cloud.gcloud('iam', 'service-accounts', 'list')}
    account_exists = runtime.ACCOUNT in identities
    for email in {account(TARGET, c) for c in ORDER} | ({runtime.ACCOUNT} if account_exists else set()):
        require(identities[email].get('projectId') == PROJECT and not identities[email].get('disabled')
                and cloud.gcloud('iam', 'service-accounts', 'keys', 'list', '--iam-account', email, '--managed-by=user') == [],
                'DEV_RUNTIME_KEYLESS_ACCOUNTS_REQUIRED')
    roles = {row['name'] for row in cloud.gcloud('iam', 'roles', 'list', '--show-deleted')}
    missing = []
    for role, permissions in ROLES.items():
        if ROLE_PREFIX + role not in roles:
            missing.append(role)
            continue
        actual = cloud.gcloud('iam', 'roles', 'describe', role)
        require(actual.get('name') == ROLE_PREFIX + role and actual.get('stage') == 'GA' and not actual.get('deleted')
                and set(actual.get('includedPermissions', [])) == permissions, 'DEV_RUNTIME_CUSTOM_ROLE_MISMATCH')
    grants = {key: check_grants(cloud.get_policy(key) if key != ACCOUNT_POLICY or account_exists else {}, key, expected)
              for key, expected in scope(request['candidate'], expiry).items()}
    return missing, not account_exists, missing_provider(cloud, condition), grants


def setup_readback(cloud, request, expiry, condition, environment_id, approved_sha):
    roles, create_account, create_provider, grants = read_setup(cloud, request, expiry, condition)
    plan = {'target': TARGET, 'inputs': request, 'expiresAt': expiry, 'environmentId': environment_id,
            'executor': runtime.ACCOUNT, 'federationCondition': condition,
            'rolesToCreate': {role: sorted(ROLES[role]) for role in roles},
            'createAccount': create_account, 'createProvider': create_provider,
            'grantsToAdd': [{'resource': key[1], 'resourceType': '/'.join(key[0]), 'grants': entries}
                            for key, entries in grants.items() if entries]}
    digest = planner.digest(plan)
    if approved_sha is None:
        return {'status': 'DEV_RUNTIME_READBACK_SETUP_PLAN', 'planSha256': digest, **plan}
    require(digest == approved_sha, 'DEV_RUNTIME_READBACK_SETUP_PLAN_CHANGED')
    for role in roles:
        cloud.gcloud('iam', 'roles', 'create', role, '--title=' + role, '--stage=GA',
                     '--permissions=' + ','.join(sorted(ROLES[role])))
    if create_account:
        cloud.gcloud('iam', 'service-accounts', 'create', 'jems-dev-runtime-create', '--display-name=Jems DEV runtime readback')
    if create_provider:
        cloud.gcloud('iam', 'workload-identity-pools', 'providers', 'create-oidc', PROVIDER,
                     '--issuer-uri=https://token.actions.githubusercontent.com', '--attribute-mapping=google.subject=assertion.sub',
                     '--attribute-condition=' + condition)
    permitted = scope(request['candidate'], expiry)
    for key, additions in grants.items():
        if not additions:
            continue
        current = cloud.get_policy(key)
        check_grants(current, key, permitted[key])
        updated = current
        for member, role, guard in additions:
            updated, _ = bootstrap.add_binding(updated, member, role, guard)
        expected = policies.exact_policy(updated)
        if expected != policies.exact_policy(current):
            cloud.set_policy(key, updated)
        require(policies.exact_policy(cloud.get_policy(key)) == expected, 'DEV_RUNTIME_POLICY_READBACK_MISMATCH')
    roles, account_missing, provider_missing, remaining = read_setup(cloud, request, expiry, condition)
    require(not (roles or account_missing or provider_missing or any(remaining.values())), 'DEV_RUNTIME_SETUP_READBACK_FAILED')
    return {'status': 'DEV_RUNTIME_READBACK_SETUP_VERIFIED', 'target': TARGET, 'planSha256': digest, 'expiresAt': expiry,
            'candidate': request['candidate'], 'account': runtime.ACCOUNT, 'environmentId': environment_id}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--operation', choices=('initial-create', 'readback-access'), required=True)
    for name in ('source', 'candidate', 'run', 'manifest-generation', 'manifest-sha256', 'app-image-generation', 'service-image-generation'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--expires-at')
    parser.add_argument('--environment-id')
    parser.add_argument('--approve-plan-sha256')
    args = parser.parse_args()
    try:
        require(os.environ.get('GITHUB_ACTIONS') != 'true'
                and not any(key.startswith(('CLOUDSDK_API_ENDPOINT_OVERRIDES_', 'GOOGLE_ENDPOINT', 'GOOGLE_IMPERSONATE_'))
                            or key in {'GOOGLE_OAUTH_ACCESS_TOKEN', 'GOOGLE_CREDENTIALS', 'CLOUDSDK_AUTH_ACCESS_TOKEN',
                                       'CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE', 'CLOUDSDK_AUTH_IMPERSONATE_SERVICE_ACCOUNT'}
                            for key in os.environ), 'DEV_RUNTIME_TRUSTED_ADMIN_SESSION_REQUIRED')
        request = {'source': args.source, 'candidate': args.candidate, 'run': args.run,
                   'manifestGeneration': args.manifest_generation, 'manifestSha256': args.manifest_sha256,
                   'appImageGeneration': args.app_image_generation, 'serviceImageGeneration': args.service_image_generation}
        require(all(re.fullmatch(r'[a-f0-9]{40}', request[key]) for key in ('source', 'candidate'))
                and re.fullmatch(r'[a-f0-9]{64}', args.manifest_sha256)
                and all(re.fullmatch(r'[1-9][0-9]{0,19}', request[key]) for key in ('run', 'manifestGeneration', 'appImageGeneration', 'serviceImageGeneration'))
                and (args.approve_plan_sha256 is None or re.fullmatch(r'[a-f0-9]{64}', args.approve_plan_sha256)),
                'DEV_RUNTIME_ADMIN_EXACT_INPUTS_REQUIRED')
        require(planner.command(['git', 'rev-parse', 'HEAD']).decode().strip() == args.source
                and not planner.command(['git', 'status', '--porcelain', '--untracked-files=no']),
                'DEV_RUNTIME_ADMIN_CHECKOUT_MISMATCH')
        images.verify_current(request)
        images.fetch_candidate(args.candidate)
        condition = None
        if args.operation == 'readback-access':
            require(re.fullmatch(r'[1-9][0-9]{0,19}', args.environment_id or '')
                    and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', args.expires_at or ''),
                    'DEV_RUNTIME_EXACT_GATE_AND_EXPIRY_REQUIRED')
            now = datetime.now(timezone.utc)
            require(now + timedelta(hours=1) < datetime.fromisoformat(args.expires_at) <= now + timedelta(hours=4),
                    'DEV_RUNTIME_SETUP_EXPIRY_OUT_OF_RANGE')
            condition = github_gate(args.source, args.environment_id)
        token = planner.command(['gcloud', 'auth', 'print-access-token', '--quiet']).decode().strip()
        require(bool(token) and len(token.split()) == 1, 'DEV_RUNTIME_ADMIN_LOGIN_REQUIRED')
        cloud = AdminCloud(token)
        if args.operation == 'initial-create':
            result = create_admin(cloud, request, args.approve_plan_sha256)
        else:
            result = setup_readback(cloud, request, args.expires_at, condition, args.environment_id, args.approve_plan_sha256)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (planner.DevError, bootstrap.Stop, KeyError, ValueError, OSError, TypeError) as error:
        check = str(error)
        print(json.dumps({'status': 'DEV_RUNTIME_ADMIN_STOPPED',
                          'check': check if re.fullmatch(r'[A-Z_0-9]{5,95}', check) else type(error).__name__,
                          'stage': getattr(error, 'stage', None)}, sort_keys=True))
        return 2


if __name__ == '__main__':
    sys.exit(main())
