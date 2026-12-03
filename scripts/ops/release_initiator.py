#!/usr/bin/env python3
"""Initiate the protected DEV planner or a separately installed DEV executor.

Runs in a dedicated private Actions repository. No cloud credentials, checkout,
application execution or approval API. TEST/PROD require separately reviewed lanes.
"""
import argparse
import base64
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

REPOSITORY = 'jzwyrzyk/family-game-factory'
REPOSITORY_ID = 1458033181
OWNER_ID = 356692244
DISPATCH_REPOSITORY = 'family-game-factory-lab/jems-release-dispatch-dev'
WORKFLOW = 'jems-dev-foundation-plan.yml'
ENVIRONMENT = 'jems-dev-foundation-plan'
API_WORKFLOW = 'jems-dev-api-enablement.yml'
API_ENVIRONMENT = 'jems-dev-api-enablement'
FOUNDATION_WORKFLOW = 'jems-dev-foundation-apply.yml'
FOUNDATION_ENVIRONMENT = 'jems-dev-foundation-apply'
IMAGE_WORKFLOW = 'jems-dev-runtime-images.yml'
IMAGE_ENVIRONMENT = 'jems-dev-runtime-images'
CREATE_WORKFLOW = 'jems-dev-runtime-create.yml'
CREATE_ENVIRONMENT = 'jems-dev-runtime-create'
UPDATE_WORKFLOW = 'jems-dev-runtime-update.yml'
UPDATE_ENVIRONMENT = 'jems-dev-runtime-update'
PERMISSIONS = {'actions': 'write', 'metadata': 'read'}


class Stop(RuntimeError):
    pass


class RequestStop(Stop):
    def __init__(self, reason, details):
        super().__init__(reason)
        self.details = details


def require(value, message):
    if not value: raise Stop(message)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args): return None


def request_details(path, method):
    target = '/repos/' + REPOSITORY
    workflows = {f'{target}/actions/workflows/{name}' for name in
                 (WORKFLOW, API_WORKFLOW, FOUNDATION_WORKFLOW, IMAGE_WORKFLOW, CREATE_WORKFLOW, UPDATE_WORKFLOW)}
    environments = {f'{target}/environments/{name}' for name in
                    (ENVIRONMENT, API_ENVIRONMENT, FOUNDATION_ENVIRONMENT, IMAGE_ENVIRONMENT, CREATE_ENVIRONMENT, UPDATE_ENVIRONMENT)}
    endpoints = {target: 'repository', target + '/branches/main': 'protected_branch',
                 '/app': 'app_metadata', '/app/installations?per_page=100': 'app_installations',
                 '/installation/repositories?per_page=100': 'installation_repositories',
                 '/installation/token': 'installation_token_revoke'}
    endpoints.update({p: 'target_workflow' for p in workflows})
    endpoints.update({p + '/dispatches': 'workflow_dispatch' for p in workflows})
    endpoints.update({p: 'target_environment' for p in environments})
    endpoints.update({p + '/deployment-branch-policies': 'environment_branch_policies' for p in environments})
    endpoint = endpoints.get(path, 'unclassified')
    if re.fullmatch(r'/app/installations/[1-9][0-9]*/access_tokens', path):
        endpoint = 'installation_token_create'
    elif re.fullmatch(r'/users/[a-z0-9-]+%5Bbot%5D', path):
        endpoint = 'bot_metadata'
    phase = 'read' if method == 'GET' else {'workflow_dispatch': 'dispatch',
        'installation_token_create': 'token_create', 'installation_token_revoke': 'token_revoke'}.get(endpoint, 'mutation')
    auth = 'app_jwt' if endpoint in {
        'app_metadata', 'app_installations', 'installation_token_create'} else 'installation_token'
    return {'endpoint': endpoint, 'method': method, 'phase': phase, 'auth': auth}


def rate_limit_headers(headers):
    values = {}
    for name, field, max_digits in (('X-RateLimit-Remaining', 'remaining', 8),
                                    ('X-RateLimit-Reset', 'resetEpochSeconds', 10),
                                    ('Retry-After', 'retryAfterSeconds', 8)):
        value = headers.get(name, '') if headers else ''
        if isinstance(value, str) and re.fullmatch(rf'[0-9]{{1,{max_digits}}}', value):
            values[field] = int(value)
    return values


class GitHub:
    def __init__(self):
        self.opener = urllib.request.build_opener(NoRedirect())

    def request(self, path, token=None, method='GET', body=None):
        require(path.startswith('/') and not path.startswith('//'), 'invalid_api_path')
        require(isinstance(token, str) and token, 'authenticated_github_request_required')
        if method != 'GET':
            dispatch_paths = {f'/repos/{REPOSITORY}/actions/workflows/{name}/dispatches'
                              for name in (WORKFLOW, API_WORKFLOW, FOUNDATION_WORKFLOW, IMAGE_WORKFLOW, CREATE_WORKFLOW, UPDATE_WORKFLOW)}
            require((method == 'POST' and (re.fullmatch(r'/app/installations/[1-9][0-9]*/access_tokens', path)
                                          or path in dispatch_paths))
                    or (method == 'DELETE' and path == '/installation/token'), 'forbidden_mutation')
        headers = {'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28'}
        headers['Authorization'] = 'Bearer ' + token
        request = urllib.request.Request('https://api.github.com' + path, method=method, headers=headers, data=json.dumps(body).encode() if body is not None else None)
        details = request_details(path, method)
        try:
            with self.opener.open(request, timeout=20) as response:
                raw = response.read()
                # No list truncation can silently establish exact scope.
                if 'rel="next"' in response.headers.get('Link', ''):
                    raise RequestStop('incomplete_api_listing', details)
                return json.loads(raw) if raw else {}
        except Stop:
            raise
        except urllib.error.HTTPError as error:
            status = error.code
            rate = rate_limit_headers(error.headers)
            error.close()
            limited = status in (403, 429) and ('retryAfterSeconds' in rate or rate.get('remaining') == 0)
            kind = 'rate_limit' if limited else 'application_access_forbidden' if status == 403 else 'http_error'
            raise RequestStop(f'github_http_{status}', {**details, 'status': status,
                              'kind': kind, 'rateLimit': rate}) from None
        except Exception:
            raise RequestStop('github_response_uncertain', details) from None


def context(env):
    require(env.get('GITHUB_ACTIONS') == 'true' and env.get('GITHUB_REPOSITORY') == DISPATCH_REPOSITORY and env.get('GITHUB_REPOSITORY_VISIBILITY') == 'private', 'private_dispatch_repository_required')
    require(re.fullmatch(r'[1-9][0-9]*', env.get('DISPATCH_REPOSITORY_ID', '')) and env.get('GITHUB_REPOSITORY_ID') == env['DISPATCH_REPOSITORY_ID'], 'allocated_dispatch_repository_id_required')
    require(env.get('GITHUB_REF') == 'refs/heads/main' and env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch' and env.get('GITHUB_RUN_ATTEMPT') == '1', 'first_attempt_main_dispatch_required')
    require(env.get('GITHUB_ACTOR_ID') == str(OWNER_ID) and env.get('GITHUB_TRIGGERING_ACTOR') == 'jzwyrzyk', 'authorized_operator_required')
    sha = env.get('GITHUB_SHA', '')
    require(re.fullmatch(r'[a-f0-9]{40}', sha) and sha == env.get('DISPATCHER_APPROVED_SHA') and sha == env.get('GITHUB_WORKFLOW_SHA'), 'reviewed_private_entrypoint_required')
    require(env.get('GITHUB_WORKFLOW_REF') == DISPATCH_REPOSITORY + '/.github/workflows/initiate.yml@refs/heads/main', 'exact_private_workflow_required')
    source = env.get('RELEASE_SOURCE', '')
    require(re.fullmatch(r'[a-f0-9]{40}', source), 'exact_public_source_required')
    for key in ('RELEASE_APP_ID', 'RELEASE_INSTALLATION_ID', 'RELEASE_BOT_ID'):
        require(re.fullmatch(r'[1-9][0-9]*', env.get(key, '')), 'allocated_app_identity_required')
    require(env['RELEASE_BOT_ID'] not in {str(OWNER_ID), '41898282'} and re.fullmatch(r'[a-z0-9][a-z0-9-]*\[bot\]', env.get('RELEASE_BOT_LOGIN', '')) and env.get('RELEASE_BOT_LOGIN') != 'github-actions[bot]', 'distinct_app_bot_required')
    return source


def provider_intent(env, source):
    # The installed App can initiate this fixed operation only after the private
    # owner has installed this exact caller, controller and one reviewed packet.
    require(env.get('DEV_PROVIDER_DISPATCH_APPROVED_SHA') == env['GITHUB_SHA'] and
            env.get('DEV_PROVIDER_CONTROLLER_SHA') == source and
            env.get('GITHUB_REPOSITORY_ID') == '1475811670' and env.get('GITHUB_REPOSITORY_OWNER_ID') == '357047835',
            'dev_provider_dispatch_not_installed')
    require(not any(env.get(k) for k in ('RELEASE_PLAN_RUN_ID', 'RELEASE_PLAN_GENERATION', 'RELEASE_PLAN_SHA256',
            'RELEASE_IMAGE_CANDIDATE', 'RELEASE_APP_IMAGE_GENERATION', 'RELEASE_SERVICE_IMAGE_GENERATION',
            'RELEASE_IMAGE_SERVICES_RETRY')), 'mixed_provider_inputs')
    raw = env.get('RELEASE_RUNTIME_UPDATE', '')
    require(isinstance(raw, str) and 0 < len(raw) <= 1500, 'exact_dev_provider_request_required')
    try:
        req = json.loads(raw)
    except ValueError:
        raise Stop('exact_dev_provider_request_required') from None
    require(isinstance(req, dict) and set(req) == {'phase', 'packet', 'previous', 'application', 'operator', 'controller'}
            and json.dumps(req, sort_keys=True, separators=(',', ':')) == raw and
            req['phase'] in ('plan', 'stage', 'promote', 'fund', 'readback') and isinstance(req['application'], str)
            and re.fullmatch(r'[a-f0-9]{40}', req['application']) and req['operator'] == env['GITHUB_SHA'] and
            req['controller'] == source, 'exact_dev_provider_request_required')
    def immutable(value):
        return (isinstance(value, dict) and set(value) == {'generation', 'sha256'}
                and isinstance(value['generation'], str) and re.fullmatch(r'[1-9][0-9]{0,19}', value['generation'])
                and isinstance(value['sha256'], str) and re.fullmatch(r'[a-f0-9]{64}', value['sha256']))
    require(immutable(req['packet']) and (req['previous'] is None if req['phase'] == 'plan' else immutable(req['previous'])),
            'exact_dev_provider_receipts_required')
    pin = ':'.join((req['application'], req['packet']['generation'], req['packet']['sha256']))
    require(env.get('DEV_PROVIDER_PACKET_PIN') == pin, 'dev_provider_packet_not_installed')
    return UPDATE_WORKFLOW, UPDATE_ENVIRONMENT, {'source': source, 'operation': 'provider-' + req['phase'], 'request': raw,
                                                'provider_request_sha256': hashlib.sha256(raw.encode()).hexdigest()}


def intent(env, source):
    operation = env.get('RELEASE_OPERATION', 'plan')
    if operation == 'activate-dev-provider':
        return provider_intent(env, source)
    inputs = {'source': source}
    runtime_update = env.get('RELEASE_RUNTIME_UPDATE', '')
    if operation == 'update-dev-runtime':
        require(env.get('DEV_UPDATE_DISPATCH_APPROVED_SHA') == env.get('GITHUB_SHA'), 'dev_update_dispatch_not_installed')
        require(isinstance(runtime_update, str) and len(runtime_update) <= 4096
                and not any(env.get(name) for name in ('RELEASE_IMAGE_CANDIDATE', 'RELEASE_IMAGE_SERVICES_RETRY',
                    'RELEASE_APP_IMAGE_GENERATION', 'RELEASE_SERVICE_IMAGE_GENERATION', 'RELEASE_PLAN_RUN_ID',
                    'RELEASE_PLAN_GENERATION', 'RELEASE_PLAN_SHA256')), 'exact_dev_update_inputs_required')
        try:
            update = json.loads(runtime_update)
        except ValueError:
            raise Stop('exact_dev_update_inputs_required') from None
        require(isinstance(update, dict) and set(update) == {'operation', 'request'}
                and update['operation'] in ('prepare', 'stage', 'promote', 'rollback', 'inspect'), 'exact_dev_update_inputs_required')
        fields = {'candidate': r'[a-f0-9]{40}', 'previousCandidate': r'[a-f0-9]{40}',
                  'previousManifestKind': r'(?:initial|update)', 'previousManifestGeneration': r'[1-9][0-9]{0,19}',
                  'previousManifestSha256': r'[a-f0-9]{64}', 'appImageGeneration': r'[1-9][0-9]{0,19}',
                  'serviceImageGeneration': r'[1-9][0-9]{0,19}'}
        if update['operation'] not in ('prepare', 'inspect'):
            fields.update(manifestGeneration=r'[1-9][0-9]{0,19}', manifestSha256=r'[a-f0-9]{64}')
        if update['operation'] in ('promote', 'rollback'):
            fields.update(stageRunId=r'[1-9][0-9]{0,19}', stageGeneration=r'[1-9][0-9]{0,19}', stageSha256=r'[a-f0-9]{64}')
        values = update['request']
        require(isinstance(values, dict) and set(values) == set(fields)
                and all(isinstance(values[key], str) and re.fullmatch(pattern, values[key]) for key, pattern in fields.items())
                and values['candidate'] != values['previousCandidate'], 'exact_dev_update_inputs_required')
        inputs.update(operation=update['operation'], request=json.dumps(values, sort_keys=True, separators=(',', ':')))
        return UPDATE_WORKFLOW, UPDATE_ENVIRONMENT, inputs
    require(not runtime_update, 'unexpected_dev_update_input')
    candidate = env.get('RELEASE_IMAGE_CANDIDATE', '')
    services_retry = env.get('RELEASE_IMAGE_SERVICES_RETRY', '')
    app_generation, service_generation = (env.get(name, '') for name in
                                          ('RELEASE_APP_IMAGE_GENERATION', 'RELEASE_SERVICE_IMAGE_GENERATION'))
    if operation == 'create-dev-runtime':
        require(env.get('DEV_CREATE_DISPATCH_APPROVED_SHA') == env.get('GITHUB_SHA'), 'dev_runtime_dispatch_not_installed')
        inputs.update(candidate=candidate, manifest_generation=env.get('RELEASE_PLAN_GENERATION', ''),
                      manifest_sha256=env.get('RELEASE_PLAN_SHA256', ''), app_image_generation=app_generation,
                      service_image_generation=service_generation)
        require(re.fullmatch(r'[a-f0-9]{40}', candidate) and re.fullmatch(r'[a-f0-9]{64}', inputs['manifest_sha256'])
                and all(re.fullmatch(r'[1-9][0-9]{0,19}', inputs[k]) for k in
                        ('manifest_generation', 'app_image_generation', 'service_image_generation'))
                and not env.get('RELEASE_PLAN_RUN_ID') and not services_retry, 'exact_dev_runtime_inputs_required')
        return CREATE_WORKFLOW, CREATE_ENVIRONMENT, inputs
    require(not app_generation and not service_generation, 'unexpected_dev_runtime_image_receipt')
    if operation == 'build-dev-images':
        require(env.get('DEV_IMAGE_DISPATCH_APPROVED_SHA') == env.get('GITHUB_SHA'),
                'dev_image_dispatch_not_installed')
        inputs.update(operation='build', candidate=candidate,
                      plan_run_id=env.get('RELEASE_PLAN_RUN_ID', ''), plan_sha256=env.get('RELEASE_PLAN_SHA256', ''))
        require(re.fullmatch(r'[a-f0-9]{40}', candidate) and re.fullmatch(r'[1-9][0-9]{0,19}', inputs['plan_run_id'])
                and re.fullmatch(r'[a-f0-9]{64}', inputs['plan_sha256']) and not env.get('RELEASE_PLAN_GENERATION'),
                'exact_dev_image_plan_required')
        if services_retry:
            require(len(services_retry) <= 1024, 'exact_dev_image_retry_inputs_required')
            try:
                retry = json.loads(services_retry)
            except ValueError:
                raise Stop('exact_dev_image_retry_inputs_required') from None
            patterns = {'runId': r'[1-9][0-9]{0,19}', 'planRunId': r'[1-9][0-9]{0,19}',
                        'operatorSource': r'[a-f0-9]{40}', 'planSha256': r'[a-f0-9]{64}',
                        'appSubmittedGeneration': r'[1-9][0-9]{0,19}', 'servicesSubmittedGeneration': r'[1-9][0-9]{0,19}',
                        'servicesBuildId': r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}'}
            require(isinstance(retry, dict) and set(retry) == set(patterns)
                    and all(isinstance(retry[key], str) and re.fullmatch(pattern, retry[key])
                            for key, pattern in patterns.items()) and retry['runId'] != retry['planRunId']
                    and inputs['plan_run_id'] not in (retry['runId'], retry['planRunId']), 'exact_dev_image_retry_inputs_required')
            inputs['services_retry'] = json.dumps(retry, sort_keys=True, separators=(',', ':'))
        return IMAGE_WORKFLOW, IMAGE_ENVIRONMENT, inputs
    require(not candidate and not services_retry, 'unexpected_dev_image_candidate')
    if operation == 'plan':
        require(not any(env.get(name) for name in ('RELEASE_PLAN_RUN_ID', 'RELEASE_PLAN_GENERATION',
                                                  'RELEASE_PLAN_SHA256')), 'unexpected_plan_inputs')
        return WORKFLOW, ENVIRONMENT, inputs
    if operation == 'enable-dev-apis':
        require(env.get('DEV_API_DISPATCH_APPROVED_SHA') == env.get('GITHUB_SHA'), 'dev_api_dispatch_not_installed')
        workflow, environment = API_WORKFLOW, API_ENVIRONMENT
    elif operation == 'apply-dev-foundation':
        require(env.get('DEV_FOUNDATION_DISPATCH_APPROVED_SHA') == env.get('GITHUB_SHA'),
                'dev_foundation_dispatch_not_installed')
        workflow, environment = FOUNDATION_WORKFLOW, FOUNDATION_ENVIRONMENT
    else:
        raise Stop('unknown_dev_operation')
    inputs.update(plan_run_id=env.get('RELEASE_PLAN_RUN_ID', ''),
                  plan_generation=env.get('RELEASE_PLAN_GENERATION', ''),
                  plan_sha256=env.get('RELEASE_PLAN_SHA256', ''))
    require(all(re.fullmatch(r'[1-9][0-9]{0,19}', inputs[k]) for k in ('plan_run_id', 'plan_generation'))
            and re.fullmatch(r'[a-f0-9]{64}', inputs['plan_sha256']), 'exact_dev_api_plan_required')
    return workflow, environment, inputs


def gate(api, source, token, *, workflow=WORKFLOW, environment=ENVIRONMENT):
    repo = api.request('/repos/' + REPOSITORY, token)
    require(repo.get('id') == REPOSITORY_ID and repo.get('owner', {}).get('id') == OWNER_ID and repo.get('private') is False, 'exact_public_target_required')
    branch = api.request('/repos/' + REPOSITORY + '/branches/main', token)
    require(branch.get('protected') is True and branch.get('commit', {}).get('sha') == source, 'current_protected_main_required')
    record = api.request('/repos/' + REPOSITORY + '/actions/workflows/' + workflow, token)
    require(record.get('state') == 'active' and record.get('path') == '.github/workflows/' + workflow, 'exact_active_workflow_required')
    env = api.request('/repos/' + REPOSITORY + '/environments/' + environment, token)
    require(env.get('can_admins_bypass') is False and env.get('deployment_branch_policy') == {'protected_branches': False, 'custom_branch_policies': True}, 'approval_or_branch_protection_missing')
    reviewers = [r for r in env.get('protection_rules', []) if r.get('type') == 'required_reviewers']
    require(len(reviewers) == 1 and reviewers[0].get('prevent_self_review') is True and reviewers[0].get('reviewers') and all(r.get('type') == 'User' and r.get('reviewer', {}).get('id') == OWNER_ID for r in reviewers[0]['reviewers']), 'owner_approval_with_self_review_prevention_required')
    branches = api.request('/repos/' + REPOSITORY + '/environments/' + environment + '/deployment-branch-policies', token)
    require(branches.get('total_count') == 1 and len(branches.get('branch_policies', [])) == 1 and branches['branch_policies'][0].get('name') == 'main' and branches['branch_policies'][0].get('type') == 'branch', 'main_only_environment_required')


def encoded(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=')


def jwt(app_id, key):
    require(isinstance(key, str) and key.startswith('-----BEGIN ') and 'PRIVATE KEY-----' in key and len(key) < 32768, 'app_private_key_required')
    now = int(time.time())
    unsigned = encoded(b'{"alg":"RS256","typ":"JWT"}') + b'.' + encoded(json.dumps({'iat': now - 60, 'exp': now + 300, 'iss': app_id}, separators=(',', ':')).encode())
    with tempfile.TemporaryDirectory(prefix='jems-app-') as directory:
        path = pathlib.Path(directory) / 'key.pem'
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as stream: stream.write(key)
        try:
            result = subprocess.run(['openssl', 'dgst', '-sha256', '-sign', str(path)], input=unsigned, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=10)
        except Exception: raise Stop('app_jwt_signing_failed') from None
    return (unsigned + b'.' + encoded(result.stdout)).decode()


def initiate(api, env, signer=jwt):
    source = context(env)
    workflow, environment, inputs = intent(env, source)
    signed = signer(env['RELEASE_APP_ID'], env.get('RELEASE_APP_PRIVATE_KEY', ''))
    app = api.request('/app', signed)
    require(str(app.get('id')) == env['RELEASE_APP_ID'] and app.get('slug', '') + '[bot]' == env['RELEASE_BOT_LOGIN'] and app.get('permissions') == PERMISSIONS and not app.get('events'), 'unexpected_app_permissions_or_webhooks')
    installations = api.request('/app/installations?per_page=100', signed)
    require(isinstance(installations, list) and len(installations) == 1, 'single_installation_required')
    installation = installations[0]
    require(str(installation.get('id')) == env['RELEASE_INSTALLATION_ID'] and installation.get('account', {}).get('id') == OWNER_ID and installation.get('repository_selection') == 'selected' and installation.get('permissions') == PERMISSIONS and not installation.get('suspended_at'), 'installation_scope_mismatch')
    token = None
    report = {'source': source, 'target_repository': REPOSITORY, 'workflow': workflow, 'approval': 'human_gate_required', 'execution': 'not_claimed'}
    try:
        response = api.request('/app/installations/' + env['RELEASE_INSTALLATION_ID'] + '/access_tokens', signed, 'POST', {'repository_ids': [REPOSITORY_ID], 'permissions': {'actions': 'write'}})
        token = response.get('token')
        require(isinstance(token, str) and token, 'installation_token_unavailable')
        require(response.get('permissions') == PERMISSIONS, 'installation_token_permission_mismatch')
        repos = api.request('/installation/repositories?per_page=100', token)
        require(repos.get('total_count') == 1 and len(repos.get('repositories', [])) == 1 and repos['repositories'][0].get('id') == REPOSITORY_ID, 'installation_token_repository_mismatch')
        bot = api.request('/users/' + urllib.parse.quote(env['RELEASE_BOT_LOGIN'], safe=''), token)
        require(bot.get('type') == 'Bot' and bot.get('login') == env['RELEASE_BOT_LOGIN']
                and str(bot.get('id')) == env['RELEASE_BOT_ID'], 'bot_identity_readback_failed')
        gate(api, source, token, workflow=workflow, environment=environment)
        # One POST only. A timeout is an unknown outcome, never permission to retry.
        result = api.request('/repos/' + REPOSITORY + '/actions/workflows/' + workflow + '/dispatches', token,
                             'POST', {'ref': 'main', 'inputs': inputs, 'return_run_details': True})
        report['dispatch'] = 'accepted'
        run_id = result.get('workflow_run_id')
        if isinstance(run_id, int) and run_id > 0:
            report['run_url'] = f'https://github.com/{REPOSITORY}/actions/runs/{run_id}'
        else:
            report['run_lookup'] = 'correlate_actor_and_source_before_requesting_approval; do_not_redispatch'
    finally:
        if token:
            api.request('/installation/token', token, 'DELETE')
    report['installation_token'] = 'revoked'
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preflight', action='store_true')
    args = parser.parse_args()
    try:
        if args.preflight:
            source = context(os.environ)
            intent(os.environ, source)
            report = {'status': 'preflight_passed', 'source': source, 'dispatch': 'not_started'}
        else:
            report = initiate(GitHub(), os.environ)
        print(json.dumps(report, sort_keys=True))
        return 0
    except Stop as error:
        report = {'status': 'stopped', 'reason': str(error),
                  'instruction': 'Do not rerun an uncertain dispatch; inspect target run history.'}
        if isinstance(error, RequestStop):
            report['githubRequest'] = error.details
        print(json.dumps(report, sort_keys=True))
        return 1
    except Exception:
        print(json.dumps({'status': 'stopped', 'reason': 'unexpected_response; raw error suppressed', 'instruction': 'Inspect target run history before any new dispatch.'}))
        return 1


if __name__ == '__main__': sys.exit(main())
