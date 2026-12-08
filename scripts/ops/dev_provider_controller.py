#!/usr/bin/env python3
"""Protected public caller for the finite synthetic DEV provider decision."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import dev_api_enablement as protected
import dev_runtime_update as image_updates
import release_initiator as github

PUBLIC = 'jzwyrzyk/family-game-factory'
OPS = 'family-game-factory-lab/jems-release-dispatch-dev'
WORKER = 'family-game-factory-lab/family-game-factory-worker-dev'
REPOSITORIES = {OPS: 1475811670, WORKER: 1476797549}
OWNER_ID = 357047835
ENVIRONMENT = 'jems-dev-runtime-update'
WORKFLOW = f'.github/workflows/{ENVIRONMENT}.yml'
PHASES = ('plan', 'stage', 'promote', 'fund', 'readback')
PERMISSIONS = {'contents': 'read', 'actions_variables': 'read', 'metadata': 'read'}
PRIVATE_FILES = {
    'scripts/provider_activation.py': 'ee0b812ec55922a565d2bf925276ed6df361a4d395093ff8adeb314e9a7fc989',
    'scripts/provider_finance.py': 'fcc1922f0bf6312ac8741ac01607748f5d5056329473722e83835254ad56cafe',
    'scripts/provider_finance_job.cjs': '0314cfd255d79edc2a0caf401da6a90c51cd48d0d6e6673443e3d03478be6bf7',
    'approvals/2026-12-03-adult-synthetic-dev.json': '129c2971e3c1fac49a5c142f8e257e2647af2af332c47ae935f9eac5c7222af6',
}


def need(condition, code):
    if not condition:
        raise ValueError(code)


def exact(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def reference(value):
    return (isinstance(value, dict) and set(value) == {'generation', 'sha256'}
            and exact(r'[1-9][0-9]{0,19}', value['generation']) and exact(r'[a-f0-9]{64}', value['sha256']))


def request(env):
    raw = env.get('DEV_UPDATE_REQUEST', '')
    need(0 < len(raw) <= 1500, 'EXACT_PROVIDER_REQUEST_REQUIRED')
    data = json.loads(raw)
    need(isinstance(data, dict) and set(data) == {'phase', 'application', 'controller', 'operator', 'packet', 'previous'}
         and json.dumps(data, sort_keys=True, separators=(',', ':')) == raw
         and data['phase'] in PHASES and env.get('DEV_UPDATE_OPERATION') == 'provider-' + data['phase']
         and all(exact('[a-f0-9]{40}', data[k]) for k in ('application', 'controller', 'operator'))
         and reference(data['packet'])
         and (data['previous'] is None if data['phase'] == 'plan' else reference(data['previous'])),
         'EXACT_PROVIDER_REQUEST_REQUIRED')
    need(hashlib.sha256(raw.encode()).hexdigest() == env.get('DEV_PROVIDER_REQUEST_SHA256')
         and env.get('DEV_UPDATE_SOURCE') == env.get('GITHUB_SHA') == env.get('GITHUB_WORKFLOW_SHA') == data['controller'],
         'EXACT_PROVIDER_REQUEST_DIGEST_REQUIRED')
    install = json.loads(env.get('DEV_PROVIDER_REVIEWED_INPUTS', 'null'))
    need(isinstance(install, dict) and set(install) == {'application', 'applicationTree', 'operator', 'packet', 'appId', 'installationId'}
         and all(install[k] == data[k] for k in ('application', 'operator', 'packet'))
         and exact('[a-f0-9]{40}', install['applicationTree'])
         and all(exact('[1-9][0-9]{0,15}', install[k]) for k in ('appId', 'installationId')),
         'REVIEWED_PROVIDER_INSTALLATION_REQUIRED')
    return data, install


def public_preflight(env, api):
    protected.require_protected_workflow(env, PUBLIC + '/' + WORKFLOW + '@refs/heads/main', 'DEV_UPDATE')
    actor, actor_id = protected.dispatcher_actor(env, 'DEV_UPDATE')
    data, install = request(env)
    rid = env.get('GITHUB_RUN_ID')
    need(exact(r'[1-9][0-9]{0,19}', rid), 'PROVIDER_RUN_REQUIRED')
    protected.current_main(data['controller'])
    def get(tail):
        return api.request('/repos/' + PUBLIC + tail, env['GH_TOKEN'])
    run = get('/actions/runs/' + rid)
    need(run.get('id') == int(rid) and run.get('event') == 'workflow_dispatch' and run.get('run_attempt') == 1
         and run.get('status') == 'in_progress' and run.get('head_branch') == 'main' and run.get('head_sha') == data['controller']
         and run.get('path') == WORKFLOW and run.get('repository', {}).get('id') == 1458033181
         and run.get('head_repository', {}).get('id') == 1458033181
         and run.get('actor', {}).get('login') == actor and str(run.get('actor', {}).get('id')) == actor_id
         and run.get('display_title') == 'DEV provider ' + data['phase'] + ' ' + env['DEV_PROVIDER_REQUEST_SHA256'],
         'CURRENT_REVIEWED_PROVIDER_RUN_REQUIRED')
    protected.verify_owner_review(rid, environment=ENVIRONMENT)
    source = get('/git/commits/' + data['application'])
    need(source.get('sha') == data['application'] and source.get('tree', {}).get('sha') == install['applicationTree'],
         'REVIEWED_PROVIDER_APPLICATION_TREE_REQUIRED')
    if data['application'] != data['controller']:
        lineage = get('/compare/' + data['application'] + '...' + data['controller'])
        need(lineage.get('status') == 'ahead' and lineage.get('merge_base_commit', {}).get('sha') == data['application'],
             'INTEGRATED_PROVIDER_APPLICATION_REQUIRED')
    return data, install


def output(env, key, value):
    need(isinstance(value, str) and value and not any(c in value for c in '\r\n'), 'INVALID_LITERAL_OUTPUT')
    with open(env['GITHUB_OUTPUT'], 'a', encoding='utf-8') as out:
        out.write(key + '=' + value + '\n')


def issue_reader(env, api, install):
    auth = github.jwt(install['appId'], env.get('DEV_PROVIDER_READER_PRIVATE_KEY'))
    app = api.request('/app', auth)
    records = api.request('/app/installations?per_page=100', auth)
    need(app.get('id') == int(install['appId']) and app.get('owner', {}).get('id') == OWNER_ID
         and not app.get('events') and app.get('permissions') == PERMISSIONS and isinstance(records, list) and len(records) == 1,
         'EXACT_READ_ONLY_PROVIDER_APP_REQUIRED')
    selected = records[0]
    need(selected.get('id') == int(install['installationId']) and selected.get('app_id') == app['id']
         and selected.get('account', {}).get('id') == OWNER_ID and selected.get('repository_selection') == 'selected'
         and selected.get('suspended_at') is None and selected.get('permissions') == PERMISSIONS,
         'EXACT_PROVIDER_READ_INSTALLATION_REQUIRED')
    # The App and installation were just verified to have exactly the three
    # read-only grants. Inherit those grants (REST's Variables key is
    # actions_variables) and constrain the token to both numeric repository IDs.
    # Recheck the returned token permissions before exposing it to the workflow.
    result = api.request('/app/installations/' + install['installationId'] + '/access_tokens', auth, 'POST',
                         {'repository_ids': sorted(REPOSITORIES.values())})
    token = result.get('token')
    need(isinstance(token, str) and re.fullmatch(r'[A-Za-z0-9_.-]+', token), 'PROVIDER_READ_TOKEN_REQUIRED')
    try:
        repos = api.request('/installation/repositories?per_page=100', token)
        rows = repos.get('repositories', [])
        need(result.get('permissions') == PERMISSIONS and repos.get('total_count') == len(rows) == 2
             and all(r.get('private') is True and r.get('owner', {}).get('id') == OWNER_ID for r in rows)
             and {r.get('full_name'): r.get('id') for r in rows} == REPOSITORIES, 'PROVIDER_READER_SCOPE_CHANGED')
        print('::add-mask::' + token)
        output(env, 'token', token)
    except Exception:
        api.request('/installation/token', token, 'DELETE')
        raise


def verify_checkouts(env, data, install, api):
    root = Path(env['GITHUB_WORKSPACE']).resolve()
    app, operator = root / 'application', root / 'private-operator'
    git_env = {k: os.environ[k] for k in ('HOME', 'PATH', 'LANG') if k in os.environ}
    def git(path, *args):
        return subprocess.check_output(['git', '-C', str(path), *args], env=git_env,
                                       stderr=subprocess.DEVNULL).decode().strip()
    for path, sha in ((app, data['application']), (operator, data['operator'])):
        need(path.is_dir() and not path.is_symlink() and git(path, 'rev-parse', 'HEAD') == sha
             and not git(path, 'status', '--porcelain', '--untracked-files=all'), 'CLEAN_PINNED_PROVIDER_CHECKOUT_REQUIRED')
    need(git(app, 'rev-parse', 'HEAD^{tree}') == install['applicationTree'], 'PROVIDER_CHECKOUT_TREE_CHANGED')
    for name, expected in PRIVATE_FILES.items():
        path = operator / name
        need(path.is_file() and path.resolve() == path and hashlib.sha256(path.read_bytes()).hexdigest() == expected,
             'PRIVATE_PROVIDER_EXECUTABLE_DIGEST_CHANGED')
    repository = '/repos/' + OPS
    token = env['JEMS_DEV_PROVIDER_PRIVATE_READ_TOKEN']
    branch = api.request(repository + '/branches/main', token)
    setting = api.request(repository + '/actions/variables/DISPATCHER_APPROVED_SHA', token)
    need(branch.get('name') == 'main' and branch.get('commit', {}).get('sha') == data['operator']
         and setting.get('name') == 'DISPATCHER_APPROVED_SHA' and setting.get('value') == data['operator'],
         'PRIVATE_PROVIDER_INSTALLATION_MOVED')
    return app, operator / 'scripts/provider_activation.py'


def execute(env, data, app, operator):
    args = [sys.executable, '-I', '-B', str(operator), data['phase'], '--application', str(app),
            '--controller-source', data['controller'],
            '--protected-controller', str(Path(__file__).resolve().parents[2]),
            '--packet-generation', data['packet']['generation'],
            '--packet-sha256', data['packet']['sha256']]
    if data['previous']:
        args += ['--previous-generation', data['previous']['generation'], '--previous-sha256', data['previous']['sha256']]
    # Public logs carry no private configuration, operation stdout or traceback.
    child_env = dict(os.environ, JEMS_DEV_PROVIDER_PRIVATE_READ_TOKEN=env['JEMS_DEV_PROVIDER_PRIVATE_READ_TOKEN'],
                     JEMS_DEV_PROVIDER_FINANCE_TOKEN=env['JEMS_DEV_PROVIDER_FINANCE_TOKEN'])
    if data['phase'] == 'fund':
        for key in ('ACTIONS_ID_TOKEN_REQUEST_URL', 'ACTIONS_ID_TOKEN_REQUEST_TOKEN'):
            child_env[key] = env[key]
    result = subprocess.run(args, env=child_env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=1800)
    need(result.returncode == 0 and len(result.stdout) <= 4096, 'PRIVATE_PROVIDER_PHASE_UNCONFIRMED')
    receipt = json.loads(result.stdout)
    need(reference(receipt), 'PRIVATE_PROVIDER_RECEIPT_UNCONFIRMED')
    print(json.dumps(receipt, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preflight', 'reader', 'verify', 'execute', 'revoke'))
    action = parser.parse_args().action
    env, api = dict(os.environ), github.GitHub()
    # The public status checks and local git/openssl subprocesses have no use
    # for the private GitHub credentials. Pass only the scoped token to the operator.
    os.environ.pop('DEV_PROVIDER_READER_PRIVATE_KEY', None)
    for key in ('JEMS_DEV_PROVIDER_PRIVATE_READ_TOKEN', 'JEMS_DEV_PROVIDER_FINANCE_TOKEN',
                'ACTIONS_ID_TOKEN_REQUEST_URL', 'ACTIONS_ID_TOKEN_REQUEST_TOKEN'):
        os.environ.pop(key, None)
    if action == 'revoke':
        api.request('/installation/token', env['JEMS_DEV_PROVIDER_PRIVATE_READ_TOKEN'], 'DELETE')
        return
    data, install = public_preflight(env, api)
    if action == 'preflight':
        proof = image_updates.qualify_source({'candidate': data['application'], 'source': data['controller'],
                                               'operation': env['DEV_UPDATE_OPERATION']})
        need(isinstance(proof, dict) and proof.get('testedSha') == proof.get('sourceHeadSha') == data['application']
             and proof.get('runAttempt') == 1, 'QUALIFIED_PROVIDER_APPLICATION_REQUIRED')
        output(env, 'application', data['application'])
        output(env, 'operator', data['operator'])
    elif action == 'reader':
        issue_reader(env, api, install)
    else:
        app, operator = verify_checkouts(env, data, install, api)
        if action == 'execute':
            execute(env, data, app, operator)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(str(error) if isinstance(error, ValueError) and exact(r'[A-Z0-9_]{1,90}', str(error))
              else 'DEV_PROVIDER_CONTROLLER_STOPPED', file=sys.stderr)
        sys.exit(1)
