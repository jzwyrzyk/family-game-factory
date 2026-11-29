#!/usr/bin/env python3
"""One-time owner-approved GitHub setup; run with an existing administrator gh login.

Creates only the private DEV dispatcher and public protected planning environment.
Never registers an App, reads/uploads a private key, enables Actions or merges source.
"""
import argparse
import base64
import hashlib
import json
import re
import subprocess
import sys
import urllib.request
import urllib.error
import urllib.parse

REPO = 'family-game-factory-lab/jems-release-dispatch-dev'
TARGET = 'jzwyrzyk/family-game-factory'
ENVIRONMENT = 'jems-dev-foundation-plan'
SOURCE = '71da796e872d3048188b06142d4ee239d9f3f27c'
SCRIPT_HASH = '11076930b0255ff9aabd24797703b22e0cca3d8268ab633eeb5241dcc075d17e'
TEMPLATE_HASH = '06a07c2b6820d2295a44f9815037babd34e612761cb3dafa3fd9f6fdf962d518'
POLICY = {'wait_timer': 0, 'prevent_self_review': True, 'reviewers': [{'type': 'User', 'id': 356692244}],
          'can_admins_bypass': False, 'deployment_branch_policy': {'protected_branches': False, 'custom_branch_policies': True}}
README = '''# DEV release dispatcher

Private App credential custody and fixed DEV workflow initiation. Actions remain disabled until source review, App identity/key setup, cloud trust and acceptance prerequisites are complete.

Store the new App key only as repository secret `RELEASE_APP_PRIVATE_KEY`. Do not put it in source, logs, workflow inputs or chat. No application code or generated code belongs here. Existing production Apps and runners are not used.

Operational contract: https://github.com/jzwyrzyk/family-game-factory/blob/71da796e872d3048188b06142d4ee239d9f3f27c/docs/operations/RELEASE-INITIATION.md
'''


class Stop(RuntimeError): pass


def require(value, message):
    if not value: raise Stop(message)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args): return None


class GitHub:
    def __init__(self, apply):
        self.apply, self.writes = apply, []
        self.token = None
        self.observed = {}
        self.opener = urllib.request.build_opener(NoRedirect())

    def request(self, path, method='GET', body=None, missing=False):
        require(path.startswith('/') and not path.startswith('//'), 'invalid_path')
        mutation = method != 'GET'
        if mutation:
            require(self.apply, 'apply_required')
            require(allowed_write(method, path), 'outside_approved_setup')
        if self.token is None:
            try:
                result = subprocess.run(['gh', 'auth', 'token', '--hostname', 'github.com'], capture_output=True, text=True, timeout=20)
            except Exception: raise Stop('existing_gh_administrator_login_unavailable') from None
            require(result.returncode == 0 and result.stdout.strip() and '\n' not in result.stdout.strip(), 'existing_gh_administrator_login_unavailable')
            self.token = result.stdout.strip()
        # Same existing administrator CLI login, used only in this local process.
        # Read HTTP status directly; never print a token, response headers or raw errors.
        request = urllib.request.Request('https://api.github.com' + path, method=method,
            headers={'Authorization': 'Bearer ' + self.token, 'Accept': 'application/vnd.github+json',
                     'Content-Type': 'application/json', 'X-GitHub-Api-Version': '2022-11-28'},
            data=json.dumps(body).encode() if body is not None else None)
        if mutation: self.writes.append({'method': method, 'path': path, 'outcome': 'submitted_unverified'})
        try:
            with self.opener.open(request, timeout=45) as response:
                raw = response.read()
        except urllib.error.HTTPError as error:
            if method == 'GET' and missing and error.code == 404: return None
            if mutation:
                self.writes[-1]['outcome'] = 'http_' + str(error.code)
                self.writes[-1]['validation'] = sanitized_validation(error)
            raise Stop('github_' + str(error.code) + '; endpoint=' + method + ' ' + path.split('?')[0] + '; no_automatic_retry') from None
        except Exception:
            raise Stop('github_transport_uncertain; endpoint=' + method + ' ' + path.split('?')[0] + '; read_back_before_retry') from None
        if mutation: self.writes[-1]['outcome'] = 'response_received'
        try: return json.loads(raw) if raw.strip() else {}
        except Exception: raise Stop('invalid_github_response; read_back_before_retry') from None


def sanitized_validation(error):
    """Return only known API schema fields/codes; never arbitrary server messages."""
    try:
        payload = json.loads(error.read(16384))
        result = []
        for item in payload.get('errors', []):
            if not isinstance(item, dict): continue
            safe = {}
            if item.get('field') in {'allow_forking', 'default_branch', 'name', 'private', 'visibility',
                                     'default_workflow_permissions', 'can_approve_pull_request_reviews',
                                     'reviewers', 'prevent_self_review', 'can_admins_bypass', 'sha', 'content'}:
                safe['field'] = item['field']
            if item.get('code') in {'missing', 'missing_field', 'invalid', 'already_exists', 'unprocessable', 'custom'}:
                safe['code'] = item['code']
            if safe: result.append(safe)
        return result
    except Exception: return []


def ensure_repository_controls(api):
    endpoint = '/repos/' + REPO
    repo = api.request(endpoint)
    api.observed = {'repository_id': repo.get('id'), 'private': repo.get('private'),
                    'allow_forking': repo.get('allow_forking') if isinstance(repo.get('allow_forking'), bool) else 'unknown'}
    require(isinstance(repo.get('allow_forking'), bool), 'forking_state_unreadable; no_forking_update_attempted')
    if repo['allow_forking']:
        api.request(endpoint, 'PATCH', {'allow_forking': False})
    require(api.request(endpoint).get('allow_forking') is False, 'forking_disable_readback_failed')
    policy_path = endpoint + '/actions/permissions/workflow'
    desired = {'default_workflow_permissions': 'read', 'can_approve_pull_request_reviews': False}
    current = api.request(policy_path)
    if any(current.get(key) != value for key, value in desired.items()):
        api.request(policy_path, 'PUT', desired)
    verified = api.request(policy_path)
    require(all(verified.get(key) == value for key, value in desired.items()), 'workflow_permissions_readback_failed')


def allowed_write(method, path):
    exact = {('POST', '/orgs/family-game-factory-lab/repos'), ('PATCH', '/repos/' + REPO),
             ('POST', '/repos/' + REPO + '/git/refs'),
             ('PUT', '/repos/' + REPO + '/actions/permissions'),
             ('PUT', '/repos/' + REPO + '/actions/permissions/workflow'),
             ('PUT', '/repos/' + TARGET + '/environments/' + ENVIRONMENT),
             ('POST', '/repos/' + TARGET + '/environments/' + ENVIRONMENT + '/deployment-branch-policies')}
    if (method, path) in exact: return True
    if method == 'PUT' and path in {'/repos/' + REPO + '/contents/.github/workflows/initiate.yml', '/repos/' + REPO + '/contents/OPERATIONS.md'}: return True
    for root in ('/repos/' + REPO + '/actions/variables', '/repos/' + TARGET + '/environments/' + ENVIRONMENT + '/variables'):
        if method == 'POST' and path == root: return True
    return False


def verify_environment(data):
    require(data.get('can_admins_bypass') is False and data.get('deployment_branch_policy') == POLICY['deployment_branch_policy'], 'conflicting_environment_protection')
    rules = [r for r in data.get('protection_rules', []) if r.get('type') == 'required_reviewers']
    require(len(rules) == 1 and rules[0].get('prevent_self_review') is True and rules[0].get('reviewers') and all(r.get('type') == 'User' and r.get('reviewer', {}).get('id') == 356692244 for r in rules[0]['reviewers']), 'conflicting_environment_reviewer')


def load_template():
    url = f'https://raw.githubusercontent.com/{TARGET}/{SOURCE}/ops/release-initiation/dev-initiate.yml.template'
    try:
        with urllib.request.urlopen(url, timeout=20) as response: data = response.read()
    except Exception: raise Stop('pinned_template_unavailable') from None
    require(hashlib.sha256(data).hexdigest() == TEMPLATE_HASH, 'template_checksum_mismatch')
    return data.decode().replace('__PUBLIC_SOURCE_SHA__', SOURCE).replace('__INITIATOR_SHA256__', SCRIPT_HASH)


def ensure_file(api, path, content):
    endpoint = '/repos/' + REPO + '/contents/' + path
    current = api.request(endpoint + '?ref=main', missing=True)
    if current is not None:
        require(current.get('encoding') == 'base64' and base64.b64decode(current.get('content', '')).decode() == content, 'conflicting_existing_dispatcher_source')
        return
    api.request(endpoint, 'PUT', {'message': 'Install reviewed disabled DEV release initiator', 'branch': 'main', 'content': base64.b64encode(content.encode()).decode()})


def ensure_var(api, root, name, value):
    current = api.request(root + '/' + name, missing=True)
    if current is not None:
        require(current.get('value') == value, 'conflicting_existing_variable:' + name)
        return
    api.request(root, 'POST', {'name': name, 'value': value})


def setup(api, template, app=None, expected_repository_id=None):
    repo = api.request('/repos/' + REPO, missing=True)
    environment_path = '/repos/' + TARGET + '/environments/' + ENVIRONMENT
    environment = api.request(environment_path, missing=True)
    if expected_repository_id is not None:
        require(repo is not None and str(repo.get('id')) == str(expected_repository_id), 'expected_dispatch_repository_unreadable_or_mismatched; no_creation_attempted')
    if repo is not None: require(repo.get('private') is True and repo.get('full_name') == REPO and not repo.get('fork'), 'conflicting_dispatch_repository')
    if environment is not None: verify_environment(environment)
    if not api.apply:
        return {'repository': 'missing' if repo is None else 'present_private', 'environment': 'missing' if environment is None else 'matching', 'status': 'read_only_check'}
    newly_created = repo is None
    if newly_created:
        repo = api.request('/orgs/family-game-factory-lab/repos', 'POST', {'name': 'jems-release-dispatch-dev', 'private': True, 'auto_init': True, 'description': 'Private DEV release initiation and isolated App custody', 'has_issues': False, 'has_wiki': False, 'has_projects': False})
        require(repo.get('private') is True and repo.get('full_name') == REPO, 'repository_readback_mismatch')
    # Reconcile the uncertain Actions update using a fresh GET, never replay it blindly.
    permissions = api.request('/repos/' + REPO + '/actions/permissions')
    require(isinstance(permissions.get('enabled'), bool), 'unknown_actions_state')
    if permissions['enabled']:
        require(newly_created or expected_repository_id is not None, 'existing_dispatcher_actions_enabled; verified_recovery_repository_id_required')
        workflows = api.request('/repos/' + REPO + '/actions/workflows?per_page=1')
        runs = api.request('/repos/' + REPO + '/actions/runs?per_page=1')
        require(workflows.get('total_count') == 0 and not workflows.get('workflows') and runs.get('total_count') == 0 and not runs.get('workflow_runs'), 'existing_dispatcher_not_empty; stop_without_disabling_live_work')
        # Only the enable switch belongs in the disable request. Action filters are
        # configured with the later separately gated activation, never by enabling now.
        api.request('/repos/' + REPO + '/actions/permissions', 'PUT', {'enabled': False})
    require(api.request('/repos/' + REPO + '/actions/permissions').get('enabled') is False, 'actions_disable_readback_failed')
    ensure_repository_controls(api)
    branch = repo.get('default_branch')
    if branch != 'main':
        require(isinstance(branch, str) and re.fullmatch(r'[A-Za-z0-9_./-]+', branch), 'unknown_default_branch')
        head = api.request('/repos/' + REPO + '/git/ref/heads/' + branch)
        main = api.request('/repos/' + REPO + '/git/ref/heads/main', missing=True)
        if main is None: api.request('/repos/' + REPO + '/git/refs', 'POST', {'ref': 'refs/heads/main', 'sha': head['object']['sha']})
        else: require(main['object']['sha'] == head['object']['sha'], 'conflicting_main_branch')
        api.request('/repos/' + REPO, 'PATCH', {'default_branch': 'main'})
    ensure_file(api, 'OPERATIONS.md', README)
    ensure_file(api, '.github/workflows/initiate.yml', template)
    head = api.request('/repos/' + REPO + '/git/ref/heads/main')['object']['sha']
    require(re.fullmatch(r'[a-f0-9]{40}', head), 'invalid_dispatcher_commit')
    root = '/repos/' + REPO + '/actions/variables'
    ensure_var(api, root, 'DISPATCH_REPOSITORY_ID', str(repo['id']))
    ensure_var(api, root, 'DISPATCHER_APPROVED_SHA', head)
    if environment is None:
        api.request(environment_path, 'PUT', POLICY)
        verify_environment(api.request(environment_path))
    branches = api.request(environment_path + '/deployment-branch-policies?per_page=100')
    require(branches.get('total_count') == len(branches.get('branch_policies', [])), 'incomplete_branch_policy_read')
    if not branches.get('branch_policies'):
        api.request(environment_path + '/deployment-branch-policies', 'POST', {'name': 'main', 'type': 'branch'})
    else:
        require(branches.get('total_count') == 1 and branches['branch_policies'][0].get('name') == 'main' and branches['branch_policies'][0].get('type') == 'branch', 'conflicting_environment_branch_policy')
    ensure_var(api, environment_path + '/variables', 'DEV_PROJECT_NUMBER', '300049441641')
    if app:
        for name, value in app.items(): ensure_var(api, root, name, value)
        ensure_var(api, environment_path + '/variables', 'DEV_PLAN_DISPATCHER_LOGIN', app['RELEASE_BOT_LOGIN'])
        ensure_var(api, environment_path + '/variables', 'DEV_PLAN_DISPATCHER_ID', app['RELEASE_BOT_ID'])
    verified = api.request('/repos/' + REPO)
    require(verified.get('private') is True and verified.get('allow_forking') is False and verified.get('default_branch') == 'main', 'repository_final_readback_failed')
    require(api.request('/repos/' + REPO + '/actions/permissions').get('enabled') is False, 'actions_must_remain_disabled')
    verify_environment(api.request(environment_path))
    return {'status': 'staged_not_activated', 'repository': REPO, 'repository_id': repo['id'], 'private_entrypoint_sha': head, 'source': SOURCE,
            'app_key': 'not_read_or_uploaded', 'private_app_registration': 'administrator_console_evidence; JWT_verification_required_before_dispatch', 'app_pins': 'set' if app else 'pending_actual_app_allocation', 'app_identity': app, 'cloud': 'not_changed', 'actions': 'disabled'}


def discover_app(api, slug, installation_id, app_id):
    require(re.fullmatch(r'[a-z0-9][a-z0-9-]*', slug or ''), 'invalid_app_slug')
    require(re.fullmatch(r'[1-9][0-9]*', installation_id or ''), 'installation_id_from_completed_installation_url_required')
    require(re.fullmatch(r'[1-9][0-9]*', app_id or ''), 'private_app_id_from_administrator_console_required')
    # GET /apps/{slug} exposes public Apps; it returns 404 for this private App.
    # Its App ID/owner/permission evidence comes from the administrator console.
    # The initiator independently verifies it using the App JWT before dispatch.
    login = slug + '[bot]'
    bot = api.request('/users/' + urllib.parse.quote(login, safe=''))
    require(bot.get('type') == 'Bot' and bot.get('id') not in (356692244, 41898282) and isinstance(bot.get('id'), int), 'invalid_new_app_bot')
    # Installation ID comes from the administrator's just-completed install URL.
    # Authoritative App-JWT installation verification happens in the initiator,
    # before any dispatch; this setup never reads its private key or enables Actions.
    return {'RELEASE_APP_ID': app_id, 'RELEASE_INSTALLATION_ID': installation_id, 'RELEASE_BOT_LOGIN': login, 'RELEASE_BOT_ID': str(bot['id'])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--app-slug')
    parser.add_argument('--expected-repository-id')
    for flag in ('app-id', 'installation-id', 'bot-login', 'bot-id'): parser.add_argument('--' + flag)
    args = parser.parse_args(); api = GitHub(args.apply)
    try:
        values = [args.app_id, args.installation_id, args.bot_login, args.bot_id]
        require(not (args.app_slug and any((args.bot_login, args.bot_id))), 'use_app_slug_app_id_and_installation_id_or_four_identifiers')
        require(bool(args.app_slug) or not any(values) or all(values), 'provide_all_four_public_app_identifiers_or_none')
        app = discover_app(api, args.app_slug, args.installation_id, args.app_id) if args.app_slug else None
        if all(values) and not args.app_slug:
            require(all(re.fullmatch(r'[1-9][0-9]*', x) for x in (args.app_id, args.installation_id, args.bot_id)) and args.bot_id not in {'356692244', '41898282'}, 'invalid_app_ids')
            require(re.fullmatch(r'[a-z0-9][a-z0-9-]*\[bot\]', args.bot_login) and args.bot_login != 'github-actions[bot]', 'invalid_bot_login')
            bot = api.request('/users/' + urllib.parse.quote(args.bot_login, safe=''))
            require(bot.get('type') == 'Bot' and str(bot.get('id')) == args.bot_id, 'bot_public_readback_failed')
            app = dict(zip(('RELEASE_APP_ID', 'RELEASE_INSTALLATION_ID', 'RELEASE_BOT_LOGIN', 'RELEASE_BOT_ID'), values))
        require(args.expected_repository_id is None or re.fullmatch(r'[1-9][0-9]*', args.expected_repository_id), 'invalid_expected_repository_id')
        result = setup(api, load_template(), app, args.expected_repository_id)
        result['writes'] = api.writes
        print(json.dumps(result, indent=2, sort_keys=True)); return 0
    except Stop as error:
        print(json.dumps({'status': 'stopped', 'reason': str(error), 'writes': api.writes, 'observed': api.observed})); return 1
    except Exception:
        print(json.dumps({'status': 'stopped', 'reason': 'unexpected_response; raw_error_suppressed', 'writes': api.writes, 'observed': api.observed})); return 1


if __name__ == '__main__': sys.exit(main())
