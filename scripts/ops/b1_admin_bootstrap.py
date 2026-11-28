#!/usr/bin/env python3
"""One-time administrator execution of the owner-approved November 28 B1 delta.

Default: read-only check. --apply installs only the exact DEV bootstrap scope.
No runtime, AI, billing, TEST, production, GitHub App or credential-store writes.
Uses the administrator's existing gcloud login; never impersonates a service account.
"""
import argparse
import copy
import datetime
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PROJECT = 'jems-jzw-dev'
NUMBER = '300049441641'
ACCOUNT = 'jems-dev-infra-plan'
EMAIL = f'{ACCOUNT}@{PROJECT}.iam.gserviceaccount.com'
ACCOUNT_PATH = f'/v1/projects/{PROJECT}/serviceAccounts/{EMAIL}'
MEMBER = 'serviceAccount:' + EMAIL
ROLE = f'projects/{PROJECT}/roles/jemsDevFoundationPlanner'
BUCKET = PROJECT + '-infrastructure-plans'
POOL = f'projects/{NUMBER}/locations/global/workloadIdentityPools/jems-dev-operations'
PROVIDER = POOL + '/providers/github-dev-foundation-plan'
LEGACY_SUBJECT = f'principal://iam.googleapis.com/{POOL}/subject/repo:jzwyrzyk/family-game-factory:environment:jems-dev-foundation-plan'
SUBJECT = f'principal://iam.googleapis.com/{POOL}/subject/repo:jzwyrzyk@356692244/family-game-factory@1458033181:environment:jems-dev-foundation-plan'
FEDERATION_ROLE = 'roles/iam.workloadIdentityUser'
CONDITION = f"resource.name.startsWith('projects/_/buckets/{BUCKET}/objects/foundation/')"
APIS = ('cloudresourcemanager.googleapis.com', 'iam.googleapis.com', 'iamcredentials.googleapis.com', 'sts.googleapis.com')
RECEIPT = '030b279fcf7fa3f810b5357e74a14ccbfb9040913d71ddfe50f2211133c21774'
PERMISSIONS = (
    'resourcemanager.projects.get', 'resourcemanager.projects.getIamPolicy',
    'serviceusage.services.get', 'serviceusage.services.list', 'serviceusage.services.use',
    'iam.serviceAccounts.get', 'iam.serviceAccounts.list', 'iam.serviceAccountKeys.list',
    'iam.roles.get', 'iam.roles.list', 'iam.workloadIdentityPools.list',
    'datastore.databases.getMetadata', 'datastore.databases.list',
    'storage.buckets.get', 'storage.buckets.list', 'storage.buckets.getIamPolicy',
    'artifactregistry.repositories.get', 'artifactregistry.repositories.list',
    'artifactregistry.repositories.getIamPolicy', 'secretmanager.secrets.list',
    'secretmanager.secrets.getIamPolicy')
HOSTS = {'cloudresourcemanager', 'serviceusage', 'iam', 'storage'}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class Stop(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise Stop(message)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Cloud:
    def __init__(self, token, apply):
        self.token, self.apply = token, apply
        self.opener = urllib.request.build_opener(NoRedirect())
        self.changes = []
        self.evidence = {}

    def request(self, host, path, method='GET', body=None, query=None, missing=False, read_policy=False):
        require(host in HOSTS and path.startswith('/') and '?' not in path and '#' not in path, 'invalid_endpoint')
        if method != 'GET':
            if read_policy:
                require(method == 'POST' and (host, path) in {
                    ('cloudresourcemanager', f'/v3/projects/{NUMBER}:getIamPolicy'),
                    ('iam', ACCOUNT_PATH + ':getIamPolicy')}, 'invalid_policy_read')
            else:
                require(self.apply, 'writes_require_apply')
                require((host, method, path) in write_targets(), 'write_outside_approved_targets')
        url = f'https://{host}.googleapis.com{path}'
        if query:
            url += '?' + urllib.parse.urlencode(query)
        req = urllib.request.Request(url, method=method, headers={
            'Authorization': 'Bearer ' + self.token, 'Content-Type': 'application/json'},
            data=None if body is None else json.dumps(body).encode())
        mutation = method != 'GET' and not read_policy
        if mutation:
            # Record before sending; an uncertain write is never automatically replayed.
            self.changes.append({'host': host, 'method': method, 'path': path, 'request_sha256': digest(body), 'outcome': 'submitted_unverified'})
        try:
            with self.opener.open(req, timeout=45) as response:
                data = response.read()
                result = json.loads(data) if data else {}
        except urllib.error.HTTPError as error:
            if error.code == 404 and missing and not mutation:
                return None
            if mutation:
                self.changes[-1]['outcome'] = 'http_' + str(error.code)
            self.evidence['last_http_error'] = {'host': host, 'method': method, 'path': path,
                                                'status': error.code, **sanitized_error(error)}
            raise Stop('http_' + str(error.code) + '; endpoint=' + host + ' ' + method + ' ' + path + '; no automatic mutation retry') from None
        except Exception:
            raise Stop('transport_or_response_error; stop and read back before another apply') from None
        if mutation:
            self.changes[-1]['outcome'] = 'response_received'
        return result

    def operation(self, host, data):
        if not data.get('name') or not (data['name'].startswith('operations/') or '/operations/' in data['name']):
            return
        name = data['name']
        require(re.fullmatch(r'[A-Za-z0-9_./-]+', name) is not None, 'invalid_operation_name')
        path = ('/v3/' if host == 'cloudresourcemanager' else '/v1/') + name
        for _ in range(90):
            if data.get('done'):
                require(not data.get('error'), 'operation_failed; inspect private admin console')
                return
            time.sleep(2)
            data = self.request(host, path)
        raise Stop('operation_pending; no automatic mutation retry')


def sanitized_error(error):
    """Classify Google API validation errors without returning server text or values."""
    try:
        payload = json.loads(error.read(32768)).get('error', {})
        messages = [payload.get('message', '')]
        messages.extend(x.get('message', '') for x in payload.get('errors', []) if isinstance(x, dict))
        text = ' '.join(x for x in messages if isinstance(x, str)).lower()
        categories = []
        checks = {
            'service_account_not_visible': 'service account' in text and any(x in text for x in ('does not exist', 'not found', 'unknown')),
            'policy_version_rejected': 'version' in text and ('policy' in text or 'condition' in text),
            'condition_rejected': any(x in text for x in ('invalid condition', 'condition expression', 'condition is invalid', 'conditional binding')),
            'uniform_access_required': 'uniform' in text and ('enable' in text or 'required' in text),
            'policy_conflict': any(x in text for x in ('etag', 'concurrent', 'precondition')),
            'organization_policy_restriction': any(x in text for x in ('organization policy', 'org policy', 'constraint', 'permitted customer')),
            'principal_rejected': any(x in text for x in ('invalid member', 'invalid principal')),
        }
        categories.extend(key for key, matched in checks.items() if matched)
        known_reasons = {'invalid', 'invalidArgument', 'badRequest', 'conditionNotMet', 'forbidden', 'notFound', 'conflict', 'failedPrecondition'}
        reasons = sorted({x.get('reason') for x in payload.get('errors', []) if isinstance(x, dict) and x.get('reason') in known_reasons})
        status = payload.get('status')
        return {'categories': categories or ['unclassified'], 'reasons': reasons,
                'api_status': status if status in {'INVALID_ARGUMENT', 'FAILED_PRECONDITION', 'PERMISSION_DENIED', 'NOT_FOUND', 'ABORTED', 'UNAVAILABLE'} else 'unclassified'}
    except Exception:
        return {'categories': ['unreadable_error_body']}


def write_targets():
    targets = {
        ('cloudresourcemanager', 'PATCH', f'/v3/projects/{NUMBER}'),
        ('cloudresourcemanager', 'POST', f'/v3/projects/{NUMBER}:setIamPolicy'),
        ('iam', 'POST', f'/v1/projects/{PROJECT}/serviceAccounts'),
        ('iam', 'POST', f'/v1/projects/{PROJECT}/roles'),
        ('iam', 'POST', f'/v1/projects/{NUMBER}/locations/global/workloadIdentityPools'),
        ('iam', 'POST', '/v1/' + POOL + '/providers'),
        ('iam', 'POST', ACCOUNT_PATH + ':setIamPolicy'),
        ('storage', 'POST', '/storage/v1/b'),
        ('storage', 'PUT', '/storage/v1/b/' + BUCKET + '/iam'),
    }
    return targets | {('serviceusage', 'POST', f'/v1/projects/{NUMBER}/services/{api}:enable') for api in APIS}


def add_binding(policy, member, role, condition=None):
    result = copy.deepcopy(policy)
    for binding in result.get('bindings', []):
        if binding.get('role') == role and binding.get('condition') == condition:
            if member in binding.get('members', []):
                return result, False
            binding.setdefault('members', []).append(member)
            return result, True
    binding = {'role': role, 'members': [member]}
    if condition:
        binding['condition'] = condition
        result['version'] = 3
    result.setdefault('bindings', []).append(binding)
    return result, True


def read_planner_policy(cloud):
    return cloud.request('iam', ACCOUNT_PATH + ':getIamPolicy', 'POST', None,
                         {'options.requestedPolicyVersion': 3}, read_policy=True)


def comparable_policy(policy):
    # IAM can rotate the etag and reorder bindings and member lists on write.
    result = copy.deepcopy(policy)
    require(result.pop('etag', None), 'missing_account_policy_etag')
    for binding in result['bindings']:
        binding['members'].sort()
    result['bindings'].sort(key=digest)
    return result


def replace_planner_subject(cloud):
    policy = read_planner_policy(cloud)
    require(policy.get('etag'), 'missing_account_policy_etag')
    matches = [(binding, index) for binding in policy.get('bindings', [])
               if binding.get('role') == FEDERATION_ROLE and 'condition' not in binding
               for index, member in enumerate(binding['members'])
               if member in (LEGACY_SUBJECT, SUBJECT)]
    require(len(matches) == 1, 'expected_one_unconditional_planner_subject')
    binding, index = matches[0]
    if binding['members'][index] == SUBJECT:
        return {'status': 'correct_subject_already_present', 'policy_sha256': digest(policy)}

    before = digest(policy)
    binding['members'][index] = SUBJECT
    report = {'status': 'replacement_prepared', 'before_sha256': before,
              'request_policy_sha256': digest(policy)}
    if cloud.apply:
        cloud.request('iam', ACCOUNT_PATH + ':setIamPolicy', 'POST', {'policy': policy})
        observed = read_planner_policy(cloud)
        require(comparable_policy(observed) == comparable_policy(policy), 'planner_policy_readback_mismatch')
        report.update(status='replacement_verified', readback_sha256=digest(observed))
    return report


def bot_condition(bot_login, bot_id):
    require(re.fullmatch(r'[a-z0-9][a-z0-9-]*\[bot\]', bot_login or '') is not None, 'actual_app_bot_login_required')
    require(re.fullmatch(r'[1-9][0-9]*', bot_id or '') is not None and bot_id not in {'356692244', '41898282'} and bot_login != 'github-actions[bot]', 'actual_distinct_app_bot_id_required')
    fields = {'repository': 'jzwyrzyk/family-game-factory', 'repository_id': '1458033181',
              'repository_owner_id': '356692244', 'repository_visibility': 'public',
              'ref': 'refs/heads/main', 'event_name': 'workflow_dispatch',
              'environment': 'jems-dev-foundation-plan',
              'workflow_ref': 'jzwyrzyk/family-game-factory/.github/workflows/jems-dev-foundation-plan.yml@refs/heads/main',
              'actor_id': bot_id}
    return ' && '.join(f"assertion.{k} == '{v}'" for k, v in fields.items())


def verify_bot(login, identifier):
    condition = bot_condition(login, identifier)
    req = urllib.request.Request('https://api.github.com/users/' + urllib.parse.quote(login, safe=''), headers={'Accept': 'application/vnd.github+json'})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=30) as response:
            data = json.load(response)
    except Exception:
        raise Stop('app_bot_public_readback_failed') from None
    require(data.get('type') == 'Bot' and data.get('login') == login and str(data.get('id')) == identifier, 'app_bot_identity_mismatch')
    return condition


def execute(cloud, condition=None):
    pending = []
    def mutation(label, host, path, method, body, query=None):
        pending.append(label)
        if cloud.apply:
            result = cloud.request(host, path, method, body, query)
            cloud.operation(host, result)
        return cloud.apply

    # Exact target guard, not repeated administrator/ownership verification.
    project = cloud.request('cloudresourcemanager', f'/v3/projects/{NUMBER}')
    require(project.get('projectId') == PROJECT and project.get('name') == f'projects/{NUMBER}' and project.get('state') == 'ACTIVE', 'wrong_dev_target')
    for api in APIS:
        path = f'/v1/projects/{NUMBER}/services/{api}'
        service = cloud.request('serviceusage', path)
        require(service.get('state') in {'ENABLED', 'DISABLED'}, 'unknown_api_state')
        if service['state'] == 'DISABLED':
            if mutation('enable:' + api, 'serviceusage', path + ':enable', 'POST', {}):
                require(cloud.request('serviceusage', path).get('state') == 'ENABLED', 'api_readback_failed')
    labels = project.get('labels', {})
    for key, value in {'environment': 'development', 'application': 'jems'}.items():
        require(key not in labels or labels[key] == value, 'conflicting_project_label')
    if labels.get('environment') != 'development' or labels.get('application') != 'jems':
        require(project.get('etag'), 'missing_project_etag')
        mutation('add_dev_labels', 'cloudresourcemanager', f'/v3/projects/{NUMBER}', 'PATCH',
                 {'name': f'projects/{NUMBER}', 'etag': project['etag'], 'labels': {**labels, 'environment': 'development', 'application': 'jems'}}, {'updateMask': 'labels'})

    role_path = '/v1/' + ROLE
    role = cloud.request('iam', role_path, missing=True)
    if role is None:
        mutation('create_metadata_role', 'iam', f'/v1/projects/{PROJECT}/roles', 'POST', {'roleId': 'jemsDevFoundationPlanner', 'role': {
            'title': 'Jems DEV foundation metadata planner', 'description': 'Read-only DEV foundation metadata; no application data or secret payload access.',
            'stage': 'GA', 'includedPermissions': list(PERMISSIONS)}})
    else:
        require(not role.get('deleted') and role.get('stage') == 'GA' and set(role.get('includedPermissions', [])) == set(PERMISSIONS), 'conflicting_planner_role')
    account = cloud.request('iam', ACCOUNT_PATH, missing=True)
    if account is None:
        mutation('create_keyless_planner', 'iam', f'/v1/projects/{PROJECT}/serviceAccounts', 'POST', {'accountId': ACCOUNT, 'serviceAccount': {'displayName': 'Jems DEV foundation planner'}})
    else:
        require(account.get('email') == EMAIL and not account.get('disabled'), 'conflicting_planner_account')
    if account is not None or cloud.apply:
        require(not cloud.request('iam', ACCOUNT_PATH + '/keys', query={'keyTypes': 'USER_MANAGED'}).get('keys'), 'planner_has_user_managed_keys')
    project_policy = cloud.request('cloudresourcemanager', f'/v3/projects/{NUMBER}:getIamPolicy', 'POST', {'options': {'requestedPolicyVersion': 3}}, read_policy=True)
    for binding in project_policy.get('bindings', []):
        if MEMBER in binding.get('members', []):
            require(binding.get('role') == ROLE and not binding.get('condition'), 'unexpected_planner_project_grant')
    updated, changed = add_binding(project_policy, MEMBER, ROLE)
    if changed:
        require(project_policy.get('etag'), 'missing_project_policy_etag')
        mutation('bind_metadata_role', 'cloudresourcemanager', f'/v3/projects/{NUMBER}:setIamPolicy', 'POST', {'policy': updated})

    bucket_path = '/storage/v1/b/' + BUCKET
    bucket = cloud.request('storage', bucket_path, missing=True)
    if bucket is None:
        if mutation('create_private_plan_bucket', 'storage', '/storage/v1/b', 'POST', {
            'name': BUCKET, 'location': 'us-east5', 'storageClass': 'STANDARD',
            'iamConfiguration': {'uniformBucketLevelAccess': {'enabled': True}, 'publicAccessPrevention': 'enforced'}}, {'project': PROJECT}):
            bucket = cloud.request('storage', bucket_path)
    if bucket is not None:
        iam = bucket.get('iamConfiguration', {})
        require(str(bucket.get('projectNumber')) == NUMBER and bucket.get('location', '').lower() == 'us-east5' and iam.get('uniformBucketLevelAccess', {}).get('enabled') is True and iam.get('publicAccessPrevention') == 'enforced', 'conflicting_plan_bucket')
        policy = cloud.request('storage', bucket_path + '/iam', query={'optionsRequestedPolicyVersion': 3})
        for binding in policy.get('bindings', []):
            require(not set(binding.get('members', [])) & {'allUsers', 'allAuthenticatedUsers'}, 'public_plan_bucket_grant')
            if MEMBER in binding.get('members', []):
                require(binding.get('role') in {'roles/storage.objectCreator', 'roles/storage.objectViewer'} and binding.get('condition', {}).get('expression') == CONDITION, 'unexpected_planner_bucket_grant')
        require(policy.get('etag'), 'missing_bucket_policy_etag')
        changed = False
        for role_name in ('roles/storage.objectCreator', 'roles/storage.objectViewer'):
            # Preserve equivalent conditions with administrator-supplied titles.
            found = any(MEMBER in b.get('members', []) and b.get('role') == role_name and b.get('condition', {}).get('expression') == CONDITION for b in policy.get('bindings', []))
            if not found:
                policy, added = add_binding(policy, MEMBER, role_name, {'title': 'foundation-prefix-only', 'expression': CONDITION})
                changed = changed or added
        if changed:
            cloud.evidence = getattr(cloud, 'evidence', {})
            cloud.evidence['bucket_policy_request'] = {
                'version': policy.get('version'), 'etag_present': bool(policy.get('etag')),
                'uniform_access': True, 'public_access_prevention': 'enforced',
                'planner_bindings': sum(MEMBER in item.get('members', []) for item in policy.get('bindings', [])),
                'all_planner_bindings_use_exact_prefix': all(item.get('condition', {}).get('expression') == CONDITION for item in policy.get('bindings', []) if MEMBER in item.get('members', []))}
            require(policy.get('version') == 3, 'conditional_bucket_policy_requires_version_3')
            mutation('bind_foundation_prefix_access', 'storage', bucket_path + '/iam', 'PUT', policy)
    else:
        pending.append('bind_foundation_prefix_access_after_bucket_creation')

    pool = cloud.request('iam', '/v1/' + POOL, missing=True)
    if pool is None:
        mutation('create_dev_pool', 'iam', f'/v1/projects/{NUMBER}/locations/global/workloadIdentityPools', 'POST', {'displayName': 'Jems DEV operations'}, {'workloadIdentityPoolId': 'jems-dev-operations'})
    else:
        require(pool.get('state') == 'ACTIVE' and not pool.get('disabled') and pool.get('mode') in (None, 'MODE_UNSPECIFIED', 'FEDERATION_ONLY') and not pool.get('inlineCertificateIssuanceConfig') and not pool.get('inlineTrustConfig'), 'conflicting_dev_pool')
    if pool is not None or cloud.apply:
        providers = cloud.request('iam', '/v1/' + POOL + '/providers', query={'pageSize': 100})
        require(not providers.get('nextPageToken') and all(p.get('name') == PROVIDER for p in providers.get('workloadIdentityPoolProviders', [])), 'unexpected_pool_provider_or_incomplete_list')
    if condition:
        expected = {'attributeMapping': {'google.subject': 'assertion.sub'}, 'attributeCondition': condition, 'oidc': {'issuerUri': 'https://token.actions.githubusercontent.com'}}
        provider = cloud.request('iam', '/v1/' + PROVIDER, missing=True) if pool is not None or cloud.apply else None
        if provider is None:
            mutation('create_bot_pinned_provider', 'iam', '/v1/' + POOL + '/providers', 'POST', expected, {'workloadIdentityPoolProviderId': 'github-dev-foundation-plan'})
        else:
            require(provider.get('state') == 'ACTIVE' and not provider.get('disabled') and all(provider.get(k) == v for k, v in expected.items()) and not any(provider.get(k) for k in ('aws', 'saml', 'x509')), 'conflicting_dev_provider')
        if account is not None or cloud.apply:
            policy = read_planner_policy(cloud)
            for binding in policy.get('bindings', []):
                require(binding.get('role') == FEDERATION_ROLE and set(binding.get('members', [])) == {SUBJECT} and not binding.get('condition'), 'unexpected_planner_impersonation_grant')
            updated, changed = add_binding(policy, SUBJECT, FEDERATION_ROLE)
            if changed:
                require(policy.get('etag'), 'missing_account_policy_etag')
                mutation('bind_exact_environment_subject', 'iam', ACCOUNT_PATH + ':setIamPolicy', 'POST', {'policy': updated})
        else:
            pending.append('bind_exact_environment_subject_after_account_creation')
    return {'pending_or_applied': pending, 'federation': 'included' if condition else 'deferred_until_actual_app_bot_identity',
            'live_dispatch_and_effective_permission_acceptance': 'not_performed'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--replace-planner-subject', action='store_true',
                        help='Only replace the legacy member on the DEV planner account policy.')
    parser.add_argument('--bot-login')
    parser.add_argument('--bot-id')
    args = parser.parse_args(argv)
    cloud = None
    try:
        require(not (args.replace_planner_subject and (args.bot_id or args.bot_login)),
                'subject_replacement_does_not_configure_federation')
        require(bool(args.bot_login) == bool(args.bot_id), 'supply_both_public_bot_identifiers_or_neither')
        condition = verify_bot(args.bot_login, args.bot_id) if args.bot_id else None
        try:
            result = subprocess.run(['gcloud', 'auth', 'print-access-token', '--quiet'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, text=True, timeout=60)
            token = result.stdout.strip()
            require(token and '\n' not in token, 'invalid_authentication')
        except Exception:
            raise Stop('administrator_cloud_shell_authentication_required') from None
        cloud = Cloud(token, args.apply)
        if args.replace_planner_subject:
            report = replace_planner_subject(cloud)
        else:
            report = execute(cloud, condition)
            if args.apply:
                cloud.apply = False
                verification = execute(cloud, condition)
                require(not verification['pending_or_applied'], 'readback_incomplete')
            report.update(status='approved_scope_readback_verified' if args.apply else 'read_only_check',
                          approved_inventory_digest=RECEIPT)
        report.update({'project': PROJECT,
                       'observed_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                       'writes': cloud.changes, 'evidence': cloud.evidence, 'runtime_and_ai': 'not_activated'})
        report['evidence_sha256'] = digest(report)
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0
    except Stop as error:
        print(json.dumps({'status': 'stopped', 'reason': str(error), 'writes': cloud.changes if cloud else [], 'evidence': cloud.evidence if cloud else {},
                          'instruction': 'Preserve completed changes. Read back any uncertain write before another apply; do not broaden scope.'}, indent=2))
        return 1
    except Exception:
        print(json.dumps({'status': 'stopped', 'reason': 'unexpected_response; no raw error printed', 'writes': cloud.changes if cloud else []}))
        return 1


if __name__ == '__main__':
    sys.exit(main())
