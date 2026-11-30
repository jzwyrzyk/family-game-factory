#!/usr/bin/env python3
"""One-time, owner-authorized Cloud Shell B1 metadata inventory. No cloud writes.

Only GET requests and IAM/Resource Manager read-only :getIamPolicy POSTs are
permitted. Tokens and raw responses stay in memory. Output is an allowlisted
summary, never application data, private keys, billing IDs or human principals.
"""
import datetime
import hashlib
import json
import re
import subprocess
import urllib.error
import urllib.parse
import urllib.request

DEV = 'jems-jzw-dev'
NUMBER = '300049441641'
TEST = 'jems-jzw-nonprod'
TEST_NUMBER = '1092405124984'
SA = f'jems-dev-infra-plan@{DEV}.iam.gserviceaccount.com'
MEMBER = 'serviceAccount:' + SA
BUCKET = DEV + '-infrastructure-plans'
POOL = f'projects/{NUMBER}/locations/global/workloadIdentityPools/jems-dev-operations'
SUBJECT = f'principal://iam.googleapis.com/{POOL}/subject/repo:jzwyrzyk@356692244/family-game-factory@1458033181:environment:jems-dev-foundation-plan'
PREFIX_CONDITION = f"resource.name.startsWith('projects/_/buckets/{BUCKET}/objects/foundation/')"
APIS = ['cloudresourcemanager', 'iam', 'iamcredentials', 'sts', 'storage', 'serviceusage']
HOSTS = {'cloudresourcemanager', 'serviceusage', 'iam', 'storage', 'cloudbilling', 'billingbudgets', 'dns'}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Reader:
    def __init__(self, token):
        self.token = token
        self.opener = urllib.request.build_opener(NoRedirect())

    def get(self, host, path, query=None, policy=False):
        if host not in HOSTS or not path.startswith('/') or '?' in path or '#' in path:
            raise ValueError('Invalid read target')
        policy_allowed = (host == 'cloudresourcemanager' and re.fullmatch(r'/v3/(projects|folders|organizations)/[0-9]+:getIamPolicy', path)) or (host == 'iam' and path == f'/v1/projects/{DEV}/serviceAccounts/{SA}:getIamPolicy')
        if policy and not policy_allowed:
            raise ValueError('Only read-only getIamPolicy POST permitted')
        url = 'https://' + host + '.googleapis.com' + path
        if query:
            url += '?' + urllib.parse.urlencode(query)
        body = json.dumps({'options': {'requestedPolicyVersion': 3}} if host == 'cloudresourcemanager' else {}).encode() if policy else None
        req = urllib.request.Request(url, data=body, method='POST' if policy else 'GET', headers={
            'Authorization': 'Bearer ' + self.token, 'Content-Type': 'application/json'})
        try:
            with self.opener.open(req, timeout=30) as response:
                return {'status': 'read', 'data': json.load(response)}
        except urllib.error.HTTPError as error:
            # Never print error bodies, request headers, URLs or help tokens.
            return {'status': 'not_found' if error.code == 404 else 'unreadable', 'http': error.code}
        except Exception:
            return {'status': 'unreadable', 'reason': 'transport_or_response_error'}

    def listing(self, host, path, field, query=None):
        values, seen = [], set()
        query = dict(query or {})
        for _ in range(100):
            result = self.get(host, path, query)
            if result['status'] != 'read':
                return {**result, 'complete': False}
            data = result['data']
            values.extend(data.get(field, []))
            token = data.get('nextPageToken')
            if not token:
                return {'status': 'read', 'complete': True, 'data': values}
            if token in seen:
                break
            seen.add(token)
            query['pageToken'] = token
        return {'status': 'unreadable', 'complete': False, 'reason': 'pagination_incomplete'}


def summarize(result, transform):
    if result['status'] != 'read':
        return result
    return {'status': 'read', 'evidence_sha256': digest(result['data']), **transform(result['data'])}


def policy_summary(data):
    bindings = data.get('bindings', [])
    relevant = []
    for binding in bindings:
        members = binding.get('members', [])
        selected = [m for m in members if m in (MEMBER, SUBJECT, 'allUsers', 'allAuthenticatedUsers')]
        # Include all grants on the planner account as redacted counts too.
        relevant.append({'role': binding.get('role'), 'known_members': selected,
                         'other_member_count': len(members) - len(selected),
                         'group_member_count': sum(m.startswith('group:') for m in members),
                         'condition_present': 'condition' in binding,
                         'condition_sha256': digest(binding.get('condition', {})),
                         'matches_foundation_prefix': binding.get('condition', {}).get('expression') == PREFIX_CONDITION})
    return {'version': data.get('version', 1), 'etag_sha256': digest(data.get('etag')),
            'bindings': relevant,
            'effective_permissions': 'not_proven_by_policy_metadata; group membership, deny policies and boundaries are not evaluated'}


def bucket_summary(data):
    iam = data.get('iamConfiguration', {})
    return {'projectNumber': data.get('projectNumber'), 'location': data.get('location'),
            'storageClass': data.get('storageClass'),
            'uniformBucketLevelAccess': iam.get('uniformBucketLevelAccess'),
            'publicAccessPrevention': iam.get('publicAccessPrevention'),
            'retentionPolicy': data.get('retentionPolicy'),
            'lifecycle_rule_count': len(data.get('lifecycle', {}).get('rule', [])),
            'lifecycle_sha256': digest(data.get('lifecycle', {})),
            'versioning': data.get('versioning'), 'softDeletePolicy': data.get('softDeletePolicy'),
            'default_kms_key_present': bool(data.get('encryption', {}).get('defaultKmsKeyName')),
            'etag_sha256': digest(data.get('etag'))}


def provider_summary(data):
    condition = data.get('attributeCondition', '')
    expected = {
        'repository': 'jzwyrzyk/family-game-factory', 'repository_id': '1458033181',
        'repository_owner_id': '356692244', 'repository_visibility': 'public',
        'ref': 'refs/heads/main', 'event_name': 'workflow_dispatch',
        'environment': 'jems-dev-foundation-plan',
        'workflow_ref': 'jzwyrzyk/family-game-factory/.github/workflows/jems-dev-foundation-plan.yml@refs/heads/main'}
    # Only exact conjunctions can count as matching; OR/additional syntax stays unresolved.
    terms = [x.strip() for x in condition.split('&&')]
    parsed = {}
    for term in terms:
        match = re.fullmatch(r"assertion\.([a-z_]+)\s*==\s*['\"]([^'\"]+)['\"]", term)
        if not match or match[1] in parsed:
            parsed = {}
            break
        parsed[match[1]] = match[2]
    actor = parsed.get('actor_id', '')
    return {'state': data.get('state'), 'disabled': data.get('disabled', False),
            'issuer_is_github': data.get('oidc', {}).get('issuerUri') == 'https://token.actions.githubusercontent.com',
            'allowed_audiences_count': len(data.get('oidc', {}).get('allowedAudiences', [])),
            'mapping_is_exact': data.get('attributeMapping') == {'google.subject': 'assertion.sub'},
            'condition_sha256': digest(condition),
            'condition_exact_except_allocated_bot': all(parsed.get(k) == v for k, v in expected.items()) and set(parsed) == set(expected) | {'actor_id'},
            'actor_id': actor if actor.isdigit() else None,
            'actor_is_known_disallowed': actor in ('356692244', '41898282')}


def budget_summary(budgets):
    selected = []
    for data in budgets:
        scope = data.get('budgetFilter', {})
        projects = scope.get('projects', [])
        named = data.get('displayName') == 'jems-dev-monthly-40'
        if not named and f'projects/{NUMBER}' not in projects and projects:
            continue
        rules = data.get('allUpdatesRule', {})
        selected.append({'is_named_target': named, 'budget_ref_sha256': digest(data.get('name')),
                         'covers_dev_or_all_projects': not projects or f'projects/{NUMBER}' in projects,
                         'only_dev_project': projects == [f'projects/{NUMBER}'],
                         'other_filter_fields': sorted(k for k in scope if k != 'projects'),
                         'filter_sha256': digest(scope),
                         'calendarPeriod': scope.get('calendarPeriod'),
                         'amount': data.get('amount'), 'thresholdRules': data.get('thresholdRules'),
                         'notification_channel_count': len(rules.get('monitoringNotificationChannels', [])),
                         'pubsub_topic_present': bool(rules.get('pubsubTopic')),
                         'disableDefaultIamRecipients': rules.get('disableDefaultIamRecipients', False),
                         'etag_sha256': digest(data.get('etag'))})
    return {'complete': True, 'matching_or_overlapping_budgets': selected}


def inventory(reader):
    out = {'schema': 'jems-b1-readonly-inventory-v1',
           'observed_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
           'dev_project': DEV, 'test_project': TEST,
           'limits': ['404 means not found by this endpoint, not globally available',
                      'unreadable is never absent; disabled APIs are never enabled',
                      'policy metadata does not prove effective permissions',
                      'no GitHub or Wix configuration is read or changed']}
    project = reader.get('cloudresourcemanager', f'/v3/projects/{NUMBER}')
    out['project_labels'] = summarize(project, lambda d: {
        'expected_labels': {k: d.get('labels', {}).get(k) if d.get('labels', {}).get(k) in ('development', 'jems') else ('other' if k in d.get('labels', {}) else None) for k in ('environment', 'application')},
        'other_label_count': len(set(d.get('labels', {})) - {'environment', 'application'}),
        'etag_sha256': digest(d.get('etag'))})
    out['enabled_services'] = summarize(reader.listing('serviceusage', f'/v1/projects/{NUMBER}/services', 'services', {'filter': 'state:ENABLED', 'pageSize': 200}),
        lambda ds: {'complete': True, 'names': sorted(d.get('config', {}).get('name', '') for d in ds)})
    out['b1_api_states'] = {}
    for api in APIS:
        name = api + '.googleapis.com'
        out['b1_api_states'][name] = summarize(reader.get('serviceusage', f'/v1/projects/{NUMBER}/services/{name}'), lambda d: {'state': d.get('state')})
    path = f'/v1/projects/{DEV}/serviceAccounts/{SA}'
    out['planner_account'] = summarize(reader.get('iam', path), lambda d: {'disabled': d.get('disabled', False)})
    out['planner_user_managed_keys'] = summarize(reader.get('iam', path + '/keys', {'keyTypes': 'USER_MANAGED'}), lambda d: {'count': len(d.get('keys', [])), 'disabled_count': sum(k.get('disabled', False) for k in d.get('keys', []))})
    out['planner_account_iam'] = summarize(reader.get('iam', path + ':getIamPolicy', {'options.requestedPolicyVersion': 3}, policy=True), policy_summary)
    out['planner_custom_role'] = summarize(reader.get('iam', f'/v1/projects/{DEV}/roles/jemsDevFoundationPlanner'), lambda d: {'stage': d.get('stage'), 'deleted': d.get('deleted', False), 'includedPermissions': sorted(d.get('includedPermissions', [])), 'etag_sha256': digest(d.get('etag'))})
    out['project_iam'] = summarize(reader.get('cloudresourcemanager', f'/v3/projects/{NUMBER}:getIamPolicy', policy=True), policy_summary)
    out['ancestor_iam'] = []
    parent = project.get('data', {}).get('parent')
    seen = set()
    while parent and parent not in seen and len(seen) < 20 and re.fullmatch(r'(folders|organizations)/[0-9]+', parent):
        seen.add(parent)
        policy = reader.get('cloudresourcemanager', '/v3/' + parent + ':getIamPolicy', policy=True)
        resource = reader.get('cloudresourcemanager', '/v3/' + parent)
        out['ancestor_iam'].append({'kind': parent.split('/')[0], 'ref_sha256': digest(parent), 'policy': summarize(policy, policy_summary), 'metadata_status': resource['status']})
        parent = resource.get('data', {}).get('parent')
        if resource['status'] != 'read':
            break
    out['ancestor_chain_complete'] = project['status'] == 'read' and not parent
    out['planning_bucket'] = summarize(reader.get('storage', '/storage/v1/b/' + BUCKET), bucket_summary)
    out['planning_bucket_iam'] = summarize(reader.get('storage', '/storage/v1/b/' + BUCKET + '/iam', {'optionsRequestedPolicyVersion': 3}), policy_summary)
    out['pool'] = summarize(reader.get('iam', '/v1/' + POOL), lambda d: {'state': d.get('state'), 'disabled': d.get('disabled', False)})
    out['provider'] = summarize(reader.get('iam', '/v1/' + POOL + '/providers/github-dev-foundation-plan'), provider_summary)
    # Billing linkage is already verified. Read only to locate budget API internally.
    billing = reader.get('cloudbilling', f'/v1/projects/{DEV}/billingInfo')
    account = billing.get('data', {}).get('billingAccountName', '')
    if re.fullmatch(r'billingAccounts/[A-Z0-9-]+', account):
        out['budgets'] = summarize(reader.listing('billingbudgets', '/v1/' + account + '/budgets', 'budgets', {'pageSize': 100}), budget_summary)
    else:
        out['budgets'] = {'status': 'unreadable', 'reason': 'budget_parent_unavailable', 'lookup_status': billing['status']}
    out['test_dns_api'] = summarize(reader.get('serviceusage', f'/v1/projects/{TEST_NUMBER}/services/dns.googleapis.com'), lambda d: {'state': d.get('state')})
    out['test_dns_zone'] = summarize(reader.get('dns', f'/dns/v1/projects/{TEST}/managedZones/jems-test-myjems-com'), lambda d: {
        'dnsName_is_expected': d.get('dnsName') == 'test.myjems.com.', 'visibility': d.get('visibility'),
        'nameServers': d.get('nameServers', []), 'dnssec_state': d.get('dnssecConfig', {}).get('state', 'off'),
        'logging_enabled': d.get('cloudLoggingConfig', {}).get('enableLogging', False),
        'expected_labels_match': all(d.get('labels', {}).get(k) == v for k, v in {'environment': 'test', 'application': 'jems'}.items()),
        'private_attachment_present': bool(d.get('privateVisibilityConfig'))})
    out['evidence_sha256'] = digest(out)
    return out


def main():
    try:
        result = subprocess.run(['gcloud', 'auth', 'print-access-token', '--quiet'], check=True,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=60)
        token = result.stdout.strip()
        if not token or '\n' in token:
            raise ValueError('Invalid token')
    except Exception:
        print(json.dumps({'status': 'authentication_unavailable', 'action': 'Authorize Cloud Shell using its Google sign-in prompt; do not paste credentials into chat.'}))
        return
    try:
        output = inventory(Reader(token))
    except Exception:
        output = {'status': 'inventory_incomplete', 'reason': 'unexpected_response_shape; no raw response printed'}
    print(json.dumps(output, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
