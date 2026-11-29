#!/usr/bin/env python3
"""Install the one-time, owner-reviewed DEV foundation prerequisites."""

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
import sys
import urllib.request

import b1_admin_bootstrap as bootstrap
import dev_foundation_apply as executor
import dev_foundation_plan as planner


TARGET = planner.target(planner.PROJECT_NUMBER)
PROJECT, NUMBER, REGION = (TARGET[k] for k in ('projectId', 'projectNumber', 'region'))
SOURCE = '2397813526c17f680503da1a1e238eff0d2fad3c'
PLAN_SOURCE = '5e3e2443ba8e9af2699ea230578197689dd2cf10'
PLAN_RUN = '46226981631'
PLAN_GENERATION = '1795928363128672'
PLAN_SHA = '458953b833ad218f2ad7a7b777b4e289580a54b1da19f72388672a44f5f5581f'
ENV_ID = 28903911146
BOT, BOT_ID = 'jems-dev-plan-initiator[bot]', '362406375'
PROVIDER = executor.PROVIDER
POOL_URL = 'https://iam.googleapis.com/v1/' + bootstrap.POOL
PROVIDER_RESOURCE = bootstrap.POOL + '/providers/' + PROVIDER
ACCOUNT = executor.ACCOUNT
MEMBER = 'serviceAccount:' + ACCOUNT
SUBJECT = bootstrap.SUBJECT.replace('environment:jems-dev-foundation-plan', 'environment:' + executor.ENVIRONMENT)
ROLE_PREFIX = f'projects/{PROJECT}/roles/'
BUCKET_RESOURCE = f'projects/_/buckets/{planner.BUCKET}'
PROJECT_POLICY = (('projects',), PROJECT, ())
ACCOUNT_POLICY = (('iam', 'service-accounts'), ACCOUNT, ())
EVIDENCE_POLICY = (('storage', 'buckets'), 'gs://' + planner.BUCKET, ())
RESOURCE_POLICY = {'iam', 'artifacts'}
PREP_ACCOUNTS = {'jems-dev-' + name for name in (*planner.foundation.COMPONENTS, 'build', 'release')}
CREATE_CAPABILITY = 'jemsDevFoundationCreate'
PROJECT_CAPABILITY = 'jemsDevFoundationGrant'
BUCKET_CAPABILITY = 'jemsDevFoundationBucketGrant'
SECRET_CAPABILITY = 'jemsDevFoundationSecretGrant'
EVIDENCE_READ = 'jemsDevFoundationEvidenceRead'
EVIDENCE_APPEND = 'jemsDevFoundationEvidenceAppend'
CREATION_PERMISSIONS = set(bootstrap.PERMISSIONS) | {
    'iam.serviceAccounts.create', 'iam.serviceAccounts.getIamPolicy', 'datastore.databases.create',
    'datastore.operations.get', 'storage.buckets.create', 'secretmanager.secrets.create',
}
ROLES = {
    'jemsDevRelease': planner.foundation.RELEASE_PERMISSIONS,
    CREATE_CAPABILITY: CREATION_PERMISSIONS,
    PROJECT_CAPABILITY: {'resourcemanager.projects.setIamPolicy'},
    BUCKET_CAPABILITY: {'storage.buckets.setIamPolicy'},
    SECRET_CAPABILITY: {'secretmanager.secrets.setIamPolicy', 'secretmanager.versions.list'},
    EVIDENCE_READ: {'storage.buckets.get', 'storage.objects.get'},
    EVIDENCE_APPEND: {'storage.objects.create'},
}
require = planner.require


class AdminCloud(executor.Cloud):
    def __init__(self, token):
        super().__init__(TARGET, token)
        # The inventory checks that the existing planner identity is keyless.
        # The CLI calls below use the administrator who runs this Cloud Shell.
        self.identity = planner.ACCOUNT
        self.apply_phase_reached = False

    def raw(self, *args, timeout=90):
        group_length = 3 if args[0] in {'iam', 'artifacts', 'firestore'} or args[:2] == (
            'storage', 'buckets') else 2
        if args[:3] == ('iam', 'workload-identity-pools', 'providers'):
            group_length = 4
        action = '_'.join(args[:group_length]).replace('-', '_')
        with planner.plan_stage('gcloud_' + action):
            return planner.command(['gcloud', *args, '--project', PROJECT, '--billing-project', PROJECT, '--quiet'],
                                   timeout=timeout)

    def gcloud(self, *args, timeout=90):
        return json.loads(self.raw(*args, '--format=json', timeout=timeout) or b'null')

def github_gate():
    opener = urllib.request.build_opener(bootstrap.NoRedirect())

    def get(path):
        with opener.open('https://api.github.com/repos/' + planner.REPOSITORY + path, timeout=20) as response:
            return json.load(response)

    main = get('/branches/main')
    require(main.get('protected') is True and main.get('commit', {}).get('sha') == SOURCE,
            'DEV_SETUP_EXPECTED_PROTECTED_MAIN')
    path = '/environments/' + executor.ENVIRONMENT
    env = get(path)
    rules = [rule for rule in env.get('protection_rules', []) if rule.get('type') == 'required_reviewers']
    require(env.get('id') == ENV_ID and env.get('can_admins_bypass') is False
            and env.get('deployment_branch_policy') == {'protected_branches': False, 'custom_branch_policies': True}
            and len(rules) == 1 and rules[0].get('prevent_self_review') is True
            and [(r.get('type'), r.get('reviewer', {}).get('id')) for r in rules[0]['reviewers']] == [('User', 356692244)],
            'DEV_SETUP_EXACT_APPROVAL_GATE_REQUIRED')
    branches = get(path + '/deployment-branch-policies')
    require(branches.get('total_count') == 1 and
            [(b.get('type'), b.get('name')) for b in branches['branch_policies']] == [('branch', 'main')]
            and get('/actions/oidc/customization/sub').get('use_default') is True, 'DEV_SETUP_GITHUB_SCOPE_CHANGED')
    return bootstrap.verify_bot(BOT, BOT_ID).replace('jems-dev-foundation-plan', executor.ENVIRONMENT)


def accepted_split(raw):
    require(hashlib.sha256(raw).hexdigest() == PLAN_SHA, 'DEV_SETUP_PLAN_CHECKSUM_MISMATCH')
    plan = json.loads(raw)
    require(plan.get('target') == TARGET and plan.get('operatorSource') == PLAN_SOURCE
            and plan.get('runId') == PLAN_RUN and plan.get('stage') == 'foundation'
            and plan.get('infrastructureMutations') == 0, 'DEV_SETUP_HISTORICAL_PLAN_MISMATCH')
    ops = planner.foundation.mutations(TARGET, plan['inventory'])
    commands = [planner.foundation.Cloud(TARGET).command(op) for op in ops]
    require(len(ops) == 50 and commands == plan['pendingCommands'], 'DEV_SETUP_HISTORICAL_PLAN_COMMANDS_CHANGED')
    creates, policies = executor.reviewed_changes(tuple(map(tuple, ops)), TARGET)
    creates = tuple(c for c in creates if
                    (c[:3] == ('iam', 'service-accounts', 'create') and c[3] in PREP_ACCOUNTS)
                    or c[:3] in (('artifacts', 'repositories', 'create'), ('iam', 'roles', 'create')))
    policies = {key: grants for key, grants in policies.items() if key[0][0] in RESOURCE_POLICY}
    require(len(creates) == 9 and sum(map(len, policies.values())) == 13, 'DEV_SETUP_SPLIT_SCOPE_CHANGED')
    return creates, policies


def time_condition(expiry):
    return f"request.time < timestamp('{expiry}')"


def grant_condition(roles):
    return "api.getAttribute('iam.googleapis.com/modifiedGrantsByRole', []).hasOnly(" + repr(sorted(roles)) + ')'


def timed_binding(role, expiry, *limits):
    return ROLE_PREFIX + role, {'title': role, 'expression': ' && '.join((time_condition(expiry), *limits))}


def install_bindings(expiry):
    project_grants = set().union(*planner.foundation.wanted_project_roles(TARGET).values())
    bucket_names = [f'projects/_/buckets/{PROJECT}{suffix}' for suffix in ('-artifacts', '-build-source')]
    secret_names = [f'projects/{NUMBER}/secrets/{name}' for name in sorted(executor.SECRET_NAMES)]
    object_type = "resource.type == 'storage.googleapis.com/Object'"
    plan = f"resource.name.startsWith('{BUCKET_RESOURCE}/objects/foundation/')"
    evidence = f"resource.name.startsWith('{BUCKET_RESOURCE}/objects/foundation-apply/')"
    metadata = f"resource.type == 'storage.googleapis.com/Bucket' && resource.name == '{BUCKET_RESOURCE}'"
    return {
        PROJECT_POLICY: [(MEMBER, *timed_binding(CREATE_CAPABILITY, expiry)),
                         (MEMBER, *timed_binding(PROJECT_CAPABILITY, expiry, grant_condition(project_grants))),
                         (MEMBER, *timed_binding(BUCKET_CAPABILITY, expiry,
                                                 f"resource.type == 'storage.googleapis.com/Bucket' && resource.name in {bucket_names!r}",
                                                 grant_condition({'roles/storage.objectCreator', 'roles/storage.objectViewer'}))),
                         (MEMBER, *timed_binding(SECRET_CAPABILITY, expiry,
                                                 f"resource.type == 'secretmanager.googleapis.com/Secret' && resource.name in {secret_names!r}",
                                                 grant_condition({'roles/secretmanager.secretAccessor', 'roles/secretmanager.viewer'})))],
        EVIDENCE_POLICY: [(MEMBER, *timed_binding(EVIDENCE_READ, expiry,
                                                  f'(({metadata}) || ({object_type} && ({plan} || {evidence})))')),
                          (MEMBER, *timed_binding(EVIDENCE_APPEND, expiry, object_type, evidence))],
        ACCOUNT_POLICY: [(SUBJECT, bootstrap.FEDERATION_ROLE,
                          {'title': 'dev-foundation-expiry', 'expression': time_condition(expiry)})],
    }


def check_bindings(policy, additions, *, exclusive=False):
    executor.exact_policy(policy)
    for binding in policy.get('bindings', []):
        for member in binding['members']:
            if exclusive or member in {MEMBER, 'allUsers', 'allAuthenticatedUsers'}:
                require((member, binding['role'], binding.get('condition')) in additions,
                        'DEV_SETUP_UNEXPECTED_EXISTING_GRANT')


def update_policy(cloud, key, additions, *, exclusive=False):
    policy = cloud.get_policy(key)
    check_bindings(policy, additions, exclusive=exclusive)
    updated = policy
    count = 0
    for member, role, condition in additions:
        updated, changed = bootstrap.add_binding(updated, member, role, condition)
        count += int(changed)
    expected = executor.exact_policy(updated)
    if count:
        cloud.set_policy(key, updated)
    require(executor.exact_policy(cloud.get_policy(key)) == expected, 'DEV_SETUP_POLICY_READBACK_MISMATCH')
    return count


def inspect_providers(cloud, condition):
    pool = cloud.iam_request(POOL_URL, 'GET')
    require(pool.get('name') == bootstrap.POOL and pool.get('state') == 'ACTIVE' and not pool.get('disabled'),
            'DEV_SETUP_EXACT_POOL_REQUIRED')
    # IAM list returns full provider objects from the numeric project path.
    response = cloud.iam_request(POOL_URL + '/providers?pageSize=100&showDeleted=true', 'GET')
    require(not response.get('nextPageToken'), 'DEV_SETUP_PROVIDER_LIST_INCOMPLETE')
    providers = response.get('workloadIdentityPoolProviders', [])
    require(not any(p.get('name') == PROVIDER_RESOURCE and p.get('state') == 'DELETED' for p in providers),
            'DEV_SETUP_APPLY_PROVIDER_SOFT_DELETED')
    active = [p for p in providers if p.get('state') != 'DELETED']
    expected = {
        'github-dev-foundation-plan': condition.replace(executor.ENVIRONMENT, 'jems-dev-foundation-plan'),
        'github-dev-api-enablement': condition.replace(executor.ENVIRONMENT, 'jems-dev-api-enablement'),
        PROVIDER: condition,
    }
    expected = {bootstrap.POOL + '/providers/' + name: value for name, value in expected.items()}
    names = {p['name'] for p in active}
    require(len(names) == len(active), 'DEV_SETUP_PROVIDER_LIST_DUPLICATE')
    require(names == set(expected) or names == set(expected) - {PROVIDER_RESOURCE}, 'DEV_SETUP_OTHER_POOL_PROVIDER')
    for p in active:
        oidc = p.get('oidc', {})
        require(p.get('state') == 'ACTIVE' and not p.get('disabled')
                and p.get('attributeMapping') == {'google.subject': 'assertion.sub'}
                and p.get('attributeCondition') == expected[p['name']]
                and oidc.get('issuerUri') == 'https://token.actions.githubusercontent.com'
                and not oidc.get('allowedAudiences') and not oidc.get('jwksJson')
                and not any(p.get(kind) for kind in ('aws', 'saml', 'x509')),
                'DEV_SETUP_PROVIDER_CONFLICT')
    return PROVIDER_RESOURCE in names


def inspect_roles(cloud):
    current = {role['name']: role for role in cloud.gcloud('iam', 'roles', 'list', '--show-deleted')}
    missing = []
    for name, permissions in ROLES.items():
        full = ROLE_PREFIX + name
        if full not in current:
            missing.append(name)
            continue
        require(not current[full].get('deleted'), 'DEV_SETUP_ROLE_CONFLICT')
        role = cloud.gcloud('iam', 'roles', 'describe', name)
        require(role.get('name') == full and role.get('stage') == 'GA'
                and set(role.get('includedPermissions', [])) == permissions, 'DEV_SETUP_ROLE_CONFLICT')
    return missing


def setup(cloud, raw, condition, expiry, apply):
    creates, policies = accepted_split(raw)
    cloud.verify_target()
    live = planner.foundation.inventory(TARGET, cloud)
    require(live.get('missingApis') == [], 'DEV_SETUP_APIS_REQUIRED')
    planner.foundation.validate_resource_policies(TARGET, cloud, live)
    present_secrets = {resource['name'].rsplit('/', 1)[-1] for resource in live['secrets']}
    executor.verify_empty_secret_containers(cloud, present_secrets & executor.SECRET_NAMES)
    current_ops = tuple(map(tuple, planner.foundation.mutations(TARGET, live)))
    missing = [op for op in creates if op in current_ops and op[:2] != ('iam', 'roles')]
    cloud_role_missing = inspect_roles(cloud)
    with planner.plan_stage('dev_setup_provider_preflight'):
        provider_present = inspect_providers(cloud, condition)
    accounts = {a['email']: a for a in live['accounts']}
    registries = {r['name'].rsplit('/', 1)[-1] for r in live['registries']}
    bindings = install_bindings(expiry)
    for key, additions in bindings.items():
        if key != ACCOUNT_POLICY or ACCOUNT in accounts:
            check_bindings(cloud.get_policy(key), additions, exclusive=key == ACCOUNT_POLICY)
    if ACCOUNT in accounts:
        require(accounts[ACCOUNT].get('projectId') == PROJECT and not accounts[ACCOUNT].get('disabled')
                and cloud.gcloud('iam', 'service-accounts', 'keys', 'list', '--iam-account', ACCOUNT,
                                 '--managed-by=user') == [], 'DEV_SETUP_BOOTSTRAP_ACCOUNT_CONFLICT')
    for key, grants in policies.items():
        if key[1] in accounts or key[1] in registries:
            check_bindings(cloud.get_policy(key), [(m, r, None) for m, r in grants], exclusive=True)
    result = {'project': PROJECT, 'source': SOURCE, 'reviewedInventoryRun': PLAN_RUN,
              'reviewedInventorySha256': PLAN_SHA, 'temporaryAccessExpiresAt': expiry,
              'preparedResourceScope': len(creates), 'preparedGrantScope': sum(map(len, policies.values())),
              'remainingProvisioningApplied': False}
    if not apply:
        return {**result, 'status': 'dev_foundation_setup_check', 'missingResources': len(missing),
                'missingRoles': cloud_role_missing, 'bootstrapPresent': ACCOUNT in accounts,
                'providerPresent': provider_present}
    cloud.apply_phase_reached = True
    for role in cloud_role_missing:
        cloud.gcloud('iam', 'roles', 'create', role, '--title=' + role, '--stage=GA',
                     '--permissions=' + ','.join(sorted(ROLES[role])))
    require(not inspect_roles(cloud), 'DEV_SETUP_ROLE_READBACK_FAILED')
    if ACCOUNT not in accounts:
        cloud.gcloud('iam', 'service-accounts', 'create', 'jems-dev-bootstrap', '--display-name=Jems DEV bootstrap')
    for cmd in missing:
        cloud.gcloud(*cmd, timeout=240)
    fresh = planner.foundation.inventory(TARGET, cloud)
    require(not fresh.get('missingApis'), 'DEV_SETUP_APIS_REQUIRED')
    require(any(a.get('email') == ACCOUNT and a.get('projectId') == PROJECT and not a.get('disabled')
                for a in fresh['accounts']), 'DEV_SETUP_BOOTSTRAP_ACCOUNT_READBACK_FAILED')
    planner.foundation.validate_resource_policies(TARGET, cloud, fresh)
    remaining = tuple(map(tuple, planner.foundation.mutations(TARGET, fresh)))
    require(not any(cmd in remaining for cmd in creates), 'DEV_SETUP_RESOURCE_READBACK_FAILED')
    for key, grants in policies.items():
        update_policy(cloud, key, [(member, role, None) for member, role in grants], exclusive=True)
    require(cloud.gcloud('iam', 'service-accounts', 'keys', 'list', '--iam-account', ACCOUNT,
                         '--managed-by=user') == [], 'DEV_SETUP_BOOTSTRAP_ACCOUNT_CONFLICT')
    if not provider_present:
        cloud.gcloud('iam', 'workload-identity-pools', 'providers', 'create-oidc', PROVIDER_RESOURCE,
                     '--issuer-uri=https://token.actions.githubusercontent.com',
                     '--attribute-mapping=google.subject=assertion.sub', '--attribute-condition=' + condition)
    with planner.plan_stage('dev_setup_provider_readback'):
        require(inspect_providers(cloud, condition), 'DEV_SETUP_PROVIDER_READBACK_FAILED')
    for key, additions in bindings.items():
        update_policy(cloud, key, additions, exclusive=key == ACCOUNT_POLICY)
    remaining_creates, remaining_policies = executor.reviewed_changes(remaining, TARGET)
    other_grants = sum(len(grants) for key, grants in remaining_policies.items() if key not in policies)
    return {**result, 'status': 'dev_foundation_setup_verified',
            'remainingPlannedCreates': len(remaining_creates), 'remainingGrantProposals': other_grants,
            'dispatcherPinReadyForReadback': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Run the approved one-time setup in DEV.')
    parser.add_argument('--expires-at', required=True, help='UTC date and time, within four hours.')
    args = parser.parse_args()
    stage = 'preflight'
    cloud = None
    try:
        require(re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', args.expires_at),
                'DEV_SETUP_USE_EXACT_UTC_EXPIRY')
        expiry = datetime.fromisoformat(args.expires_at)
        now = datetime.now(timezone.utc)
        require(now < expiry <= now + timedelta(hours=4), 'DEV_SETUP_EXPIRY_OUT_OF_RANGE')
        condition = github_gate()
        token = planner.command(['gcloud', 'auth', 'print-access-token', '--quiet']).decode().strip()
        require(bool(token) and len(token.split()) == 1, 'DEV_SETUP_CLOUD_LOGIN_REQUIRED')
        cloud = AdminCloud(token)
        raw = cloud.raw('storage', 'cat', f'gs://{planner.BUCKET}/foundation/{PLAN_RUN}/plan.json#{PLAN_GENERATION}')
        stage = 'setup' if args.apply else 'readback'
        result = setup(cloud, raw, condition, args.expires_at, args.apply)
        result['receiptSha256'] = planner.digest(result)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (planner.DevError, bootstrap.Stop, KeyError, ValueError, OSError, TypeError) as error:
        if isinstance(error, planner.PlanStageFailure):
            stage = error.stage
        check = str(error)
        if not re.fullmatch(r'[A-Z_0-9]{5,95}', check):
            check = type(error).__name__
        print(json.dumps({'status': 'dev_foundation_setup_stopped', 'stage': stage, 'check': check,
                          'applyPhaseReached': cloud is not None and cloud.apply_phase_reached,
                          'temporaryAccessExpiresAt': args.expires_at,
                          'instruction': 'Verify current state before trying the same approved expiry again.'}, sort_keys=True))
        return 2


if __name__ == '__main__':
    sys.exit(main())
