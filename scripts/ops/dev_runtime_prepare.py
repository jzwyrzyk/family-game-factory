#!/usr/bin/env python3
"""Prepare the first private DEV config and seal its exact release manifest."""

from __future__ import annotations

import argparse
import base64
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import urllib.request

import dev_foundation_plan as planner
import dev_api_enablement as protected
import dev_runtime_create as runtime
import dev_runtime_images as image_ops
import release_initiator as github
from dev_config import read_private, render, write_new
from dev_contract import SECRETS, DevError, account, record, required_secrets, validate, valid_image
from dev_images import validate_receipt
from dev_secrets import add_version, inputs


TARGET = planner.target(planner.PROJECT_NUMBER)
PRIVATE_FIELDS = {'allowedAdults', 'worker', 'budget', 'iap'}
GROUP_GENERATIONS = {'app': 'appImageGeneration', 'services': 'serviceImageGeneration'}
INTENT = 'initial-config-intent.json'
CONFIG_READERS = {'app-config': 'app', 'gateway-config': 'gateway', 'preview-config': 'preview', 'github-app-key': 'gateway'}
WORKER_APP_PERMISSIONS = {'actions': 'write', 'contents': 'read', 'metadata': 'read'}
WORKER_SCOPE_READ = {'metadata': 'read'}
require = planner.require


def numeric(value):
    return isinstance(value, str) and bool(re.fullmatch(r'[1-9][0-9]{0,19}', value))


def private_file(path):
    mode = Path(path).lstat().st_mode
    require(stat.S_ISREG(mode) and mode & 0o077 == 0, 'DEV_PREPARE_PRIVATE_FILE_REQUIRED')
    return path


def sync_directory(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_record(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as output:
        output.write(planner.canonical(value))
        output.flush()
        os.fsync(output.fileno())
    sync_directory(path.parent)


def image_evidence(cloud, candidate, generations):
    require(bool(re.fullmatch(r'[a-f0-9]{40}', candidate))
            and all(numeric(generations.get(key)) for key in GROUP_GENERATIONS.values()),
            'DEV_PREPARE_EXACT_IMAGE_GENERATIONS_REQUIRED')
    images, checksums = {}, {}
    target = {**TARGET, 'sourceSha': candidate}
    for group, generation_key in GROUP_GENERATIONS.items():
        raw = cloud.read(f'{image_ops.RECEIPTS}{candidate}/{group}/verified.json', generations[generation_key], 100_000)
        receipt = json.loads(raw)
        selected = validate_receipt(target, receipt)
        require(selected == image_ops.GROUPS[group] and receipt.get('status') == 'build-verified'
                and receipt.get('verified') is True, 'DEV_PREPARE_VERIFIED_IMAGE_RECEIPT_REQUIRED')
        group_images = record(receipt.get('images'), set(selected), 'verified images')
        require(all(valid_image(target, name, group_images[name]) for name in selected), 'DEV_PREPARE_IMAGE_DIGEST_REQUIRED')
        images.update(group_images)
        checksums[group] = hashlib.sha256(raw).hexdigest()
    return images, checksums


def validate_initial(manifest):
    validate(manifest)
    require(all(manifest[key] == value for key, value in TARGET.items())
            and manifest['generationEnabled'] is False and manifest['coachEnvironment'] == dict.fromkeys(runtime.FLAGS, 'false')
            and not any(manifest['secretVersions'].values()), 'DEV_PREPARE_INITIAL_CONFIG_REQUIRED')
    # Check IAP and every other release field before any secret value is written.
    validate({**manifest, 'secretVersions': {**manifest['secretVersions'], **dict.fromkeys(required_secrets(manifest), '1')}}, release=True)
    return manifest


def prepare(cloud, directory, private_input, candidate, generations):
    private = record(read_private(private_file(private_input)), PRIVATE_FIELDS, 'first DEV private inputs')
    cloud.verify_target()
    images, checksums = image_evidence(cloud, candidate, generations)
    manifest = validate_initial({**TARGET, **private, 'version': 1, 'environment': 'development', 'sourceSha': candidate,
                                 'images': images, 'secretVersions': dict.fromkeys(SECRETS), 'generationEnabled': False,
                                 'coachEnvironment': dict.fromkeys(runtime.FLAGS, 'false')})
    directory.mkdir(mode=0o700)
    payloads = render(manifest, initialize=True)
    # Keep the signing key file first and retain the directory even if a later local write fails.
    paths = write_new(str(directory / 'configs'), {'gateway-config': payloads.pop('gateway-config'), **payloads})
    for path in paths:
        with open(path, 'rb') as saved:
            os.fsync(saved.fileno())
    sync_directory(directory / 'configs')
    plan = {'manifest': manifest, 'generations': generations, 'imageEvidenceSha256': checksums}
    write_record(directory / 'plan.json', plan)
    sync_directory(directory.parent)
    return {'status': 'DEV_CONFIG_PREPARED', 'candidate': candidate, 'planSha256': planner.digest(plan), **generations}


def record_object(cloud, directory, key, value, recovered_generation=None):
    path = directory / (Path(key).stem + '.receipt')
    pending = path.with_suffix('.pending')
    checksum = planner.digest(value)
    if path.exists():
        saved = read_private(private_file(path))
        require(saved.get('sha256') == checksum and numeric(saved.get('generation'))
                and recovered_generation is None, 'DEV_PREPARE_OBJECT_RECEIPT_MISMATCH')
        generation = saved['generation']
    elif recovered_generation is not None:
        require(pending.exists() and read_private(private_file(pending)) == {'sha256': checksum}
                and numeric(recovered_generation), 'DEV_PREPARE_OBJECT_RECOVERY_MISMATCH')
        generation = recovered_generation
    else:
        require(not pending.exists(), 'DEV_PREPARE_OBJECT_UNCERTAIN_USE_EXACT_GENERATION')
        write_record(pending, {'sha256': checksum})
        generation = cloud.append(key, value)
    require(numeric(generation) and cloud.read(runtime.RECEIPTS + key, generation, 100_000) == planner.canonical(value),
            'DEV_PREPARE_OBJECT_READBACK_MISMATCH')
    if not path.exists():
        write_record(path, {'sha256': checksum, 'generation': generation})
    return generation


def secret_metadata(cloud, name, version):
    result = cloud.gcloud('secrets', 'versions', 'describe', version, '--secret', 'jems-dev-' + name)
    require(isinstance(result, dict) and result.get('state') == 'ENABLED' and result.get('name') == secret_resource(name, version),
            'DEV_PREPARE_SECRET_METADATA_MISMATCH')


def secret_resource(name, version):
    require(name in CONFIG_READERS and numeric(version), 'DEV_PREPARE_EXACT_SECRET_VERSION_REQUIRED')
    return f"projects/{TARGET['projectNumber']}/secrets/jems-dev-{name}/versions/{version}"


def verify_secret_policy(cloud, name):
    policy = cloud.gcloud('secrets', 'get-iam-policy', 'jems-dev-' + name)
    expected = [{'role': 'roles/secretmanager.secretAccessor', 'members': ['serviceAccount:' + account(TARGET, CONFIG_READERS[name])]}]
    require(isinstance(policy, dict) and isinstance(policy.get('bindings'), list), 'DEV_PREPARE_SECRET_POLICY_UNAVAILABLE')
    require(not any({'allUsers', 'allAuthenticatedUsers'} & set(binding.get('members', [])) for binding in policy['bindings']),
            'DEV_PREPARE_PUBLIC_SECRET_POLICY')
    payload_bindings = [binding for binding in policy['bindings'] if binding.get('role') != 'roles/secretmanager.viewer']
    require(payload_bindings == expected, 'DEV_PREPARE_SECRET_ACCESSOR_MISMATCH')


def verify_worker_app(worker, pem, api):
    # Match the gateway's loader exactly, including its rejection of RSA-PSS keys.
    parse = "process.exit(require('node:crypto').createPrivateKey(require('node:fs').readFileSync(0)).asymmetricKeyType === 'rsa' ? 0 : 1)"
    env = {key: value for key, value in os.environ.items() if key not in {'NODE_OPTIONS', 'NODE_PATH'}}
    try:
        result = subprocess.run(['node', '-e', parse], input=pem, env=env, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise DevError('DEV_PREPARE_WORKER_KEY_VALIDATION_UNAVAILABLE') from None
    require(result.returncode == 0, 'DEV_PREPARE_WORKER_RSA_KEY_REQUIRED')
    try:
        signed = github.jwt(worker['githubAppId'], pem.decode('ascii'))
    except (UnicodeError, github.Stop):
        raise DevError('DEV_PREPARE_WORKER_APP_SIGNING_FAILED') from None
    try:
        app = api.request('/app', signed)
        require(isinstance(app, dict) and app.get('id') == int(worker['githubAppId'])
                and app.get('permissions') == WORKER_APP_PERMISSIONS, 'DEV_PREPARE_WORKER_APP_SCOPE_MISMATCH')
        installs = api.request('/app/installations?per_page=100', signed)
        require(isinstance(installs, list) and len(installs) == 1 and isinstance(installs[0], dict),
                'DEV_PREPARE_WORKER_INSTALLATION_SCOPE_MISMATCH')
        install = installs[0]
        owner = worker['repository'].split('/', 1)[0]
        target = install.get('account')
        require(install.get('id') == int(worker['githubInstallationId']) and install.get('app_id') == app['id']
                and install.get('repository_selection') == 'selected' and install.get('suspended_at') is None
                and install.get('permissions') == WORKER_APP_PERMISSIONS and isinstance(target, dict)
                and (target.get('login'), target.get('id')) == (owner, int(worker['ownerId'])),
                'DEV_PREPARE_WORKER_INSTALLATION_SCOPE_MISMATCH')
        # Omitting a repository filter is necessary to see the installation's full selection.
        issued = api.request(f"/app/installations/{int(worker['githubInstallationId'])}/access_tokens", signed,
                             'POST', {'permissions': WORKER_SCOPE_READ})
        token = issued.get('token') if isinstance(issued, dict) else None
        require(isinstance(token, str) and bool(token), 'DEV_PREPARE_WORKER_SCOPE_TOKEN_UNAVAILABLE')
        try:
            require(issued.get('permissions') == WORKER_SCOPE_READ, 'DEV_PREPARE_WORKER_SCOPE_TOKEN_MISMATCH')
            selected = api.request('/installation/repositories?per_page=100', token)
            repos = selected.get('repositories') if isinstance(selected, dict) else None
            require(isinstance(repos, list) and len(repos) == selected.get('total_count') == 1
                    and isinstance(repos[0], dict) and repos[0].get('id') == int(worker['repositoryId'])
                    and repos[0].get('full_name') == worker['repository'] and repos[0].get('private') is True,
                    'DEV_PREPARE_WORKER_REPOSITORY_SCOPE_MISMATCH')
        finally:
            try:
                api.request('/installation/token', token, 'DELETE')
            except github.Stop:
                raise DevError('DEV_PREPARE_WORKER_SCOPE_TOKEN_REVOCATION_UNVERIFIED') from None
    except github.RequestStop as error:
        if error.details.get('endpoint') == 'app_metadata' and error.details.get('status') == 401:
            raise DevError('DEV_PREPARE_WORKER_APP_KEY_REJECTED') from None
        raise DevError('DEV_PREPARE_WORKER_APP_API_UNAVAILABLE') from None
    except github.Stop:
        raise DevError('DEV_PREPARE_WORKER_APP_API_UNAVAILABLE') from None


def apply(cloud, directory, github_key, approved_plan, recover_intent=None, recover_manifest=None, recover_secret=None,
          *, worker_api=None):
    plan = read_private(private_file(directory / 'plan.json'))
    require(planner.digest(plan) == approved_plan, 'DEV_PREPARE_PLAN_DIGEST_MISMATCH')
    initial = validate_initial(plan['manifest'])
    candidate = initial['sourceSha']
    cloud.verify_target()
    images, evidence = image_evidence(cloud, candidate, plan['generations'])
    require((images, evidence) == (initial['images'], plan['imageEvidenceSha256']), 'DEV_PREPARE_IMAGE_EVIDENCE_CHANGED')
    paths = inputs(initial, str(directory / 'configs'), str(private_file(github_key)))
    worker_key = Path(paths['github-app-key']).read_bytes()
    checksums = {name: hashlib.sha256(worker_key if name == 'github-app-key' else Path(path).read_bytes()).hexdigest()
                 for name, path in paths.items()}
    verify_worker_app(initial['worker'], worker_key, worker_api if worker_api is not None else github.GitHub())
    intent = {'candidate': candidate, 'planSha256': approved_plan, 'inputSha256': checksums}
    versions = dict(initial['secretVersions'])
    require(recover_manifest is None or (numeric(recover_manifest) and (directory / 'manifest.pending').exists()),
            'DEV_PREPARE_OBJECT_RECOVERY_MISMATCH')
    for name in paths:
        verify_secret_policy(cloud, name)
    if recover_secret:
        name, version = recover_secret
        path = directory / f'{name}.receipt'
        pending = directory / f'{name}.pending'
        require(name in paths and numeric(version) and not path.exists() and pending.exists()
                and read_private(private_file(pending)) == {'sha256': checksums[name]}, 'DEV_PREPARE_SECRET_RECOVERY_MISMATCH')
        secret_metadata(cloud, name, version)
        require(cloud.recover_digest(name, version) == checksums[name], 'DEV_PREPARE_SECRET_RECOVERY_PAYLOAD_MISMATCH')
        write_record(path, {'sha256': checksums[name], 'version': version})
    for name in paths:
        pending, receipt = directory / f'{name}.pending', directory / f'{name}.receipt'
        if receipt.exists() or pending.exists():
            require(receipt.exists(), 'DEV_PREPARE_SECRET_WRITE_UNCERTAIN_KEEP_WORK_DIR')
            saved = read_private(private_file(receipt))
            require(read_private(private_file(pending)) == {'sha256': checksums[name]}
                    and saved.get('sha256') == checksums[name] and numeric(saved.get('version')),
                    'DEV_PREPARE_SECRET_RECEIPT_MISMATCH')
            versions[name] = saved['version']
            secret_metadata(cloud, name, versions[name])
    if not (directory / 'initial-config-intent.pending').exists():
        for name in paths:
            require(cloud.gcloud('secrets', 'versions', 'list', 'jems-dev-' + name) == [],
                    'DEV_PREPARE_EXISTING_SECRET_VERSIONS')
    record_object(cloud, directory, INTENT, intent, recover_intent)
    for name, path in paths.items():
        if versions[name] is None:
            require(hashlib.sha256(Path(path).read_bytes()).hexdigest() == checksums[name], 'DEV_PREPARE_SECRET_INPUT_CHANGED')
            write_record(directory / f'{name}.pending', {'sha256': checksums[name]})
            versions[name] = add_version(initial, cloud, name, path)
            write_record(directory / f'{name}.receipt', {'sha256': checksums[name], 'version': versions[name]})
            secret_metadata(cloud, name, versions[name])
    manifest = validate({**initial, 'secretVersions': versions}, release=True)
    generation = record_object(cloud, directory, candidate + '/manifest.json', manifest, recover_manifest)
    return {'status': 'DEV_CONFIG_MANIFEST_VERIFIED', 'candidate': candidate, 'manifestGeneration': generation,
            'manifestSha256': planner.digest(manifest), **plan['generations']}


class AdminCloud(protected.Cloud):
    def __init__(self, email):
        require(bool(re.fullmatch(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}', email))
                and not email.endswith('.gserviceaccount.com'), 'DEV_PREPARE_ADMIN_LOGIN_REQUIRED')
        super().__init__(TARGET, planner.account_token(email), account=email, receipts=runtime.RECEIPTS)

    def secret_request(self, resource, action, body=None):
        request = urllib.request.Request('https://secretmanager.googleapis.com/v1/' + resource + ':' + action,
                                         headers={**self.headers, 'Content-Type': 'application/json'},
                                         data=planner.canonical(body) if body is not None else None)
        try:
            return json.loads(planner.storage_response(self.opener, request, 100_000))
        except planner.PlanCommandFailure as error:
            raise planner.PlanCommandFailure(str(error).replace('STORAGE_', 'SECRET_')) from None

    def run(self, service, resource, operation, secret, data_flag, path):
        name = secret.removeprefix('jems-dev-')
        require((service, resource, operation, data_flag) == ('secrets', 'versions', 'add', '--data-file')
                and name in CONFIG_READERS and secret == 'jems-dev-' + name, 'DEV_PREPARE_SECRET_WRITE_OUT_OF_SCOPE')
        data = base64.b64encode(Path(private_file(path)).read_bytes()).decode('ascii')
        return self.secret_request(f"projects/{TARGET['projectNumber']}/secrets/{secret}", 'addVersion', {'payload': {'data': data}})

    def recover_digest(self, name, version):
        resource = secret_resource(name, version)
        result = self.secret_request(resource, 'access')
        require(result.get('name') == resource, 'DEV_PREPARE_SECRET_RECOVERY_MISMATCH')
        return hashlib.sha256(base64.b64decode(result['payload']['data'], validate=True)).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--account', required=True, help='Existing administrator gcloud user login')
    parser.add_argument('--work-dir', required=True, type=Path, help='Durable private directory outside the checkout')
    commands = parser.add_subparsers(dest='phase', required=True)
    plan = commands.add_parser('prepare')
    plan.add_argument('--private-input', required=True, type=Path)
    plan.add_argument('--candidate', required=True)
    plan.add_argument('--app-image-generation', required=True)
    plan.add_argument('--service-image-generation', required=True)
    execute = commands.add_parser('apply')
    execute.add_argument('--github-key-file', required=True, type=Path)
    execute.add_argument('--plan-sha256', required=True)
    execute.add_argument('--recover-intent-generation')
    execute.add_argument('--recover-manifest-generation')
    execute.add_argument('--recover-secret-version', metavar=('NAME', 'VERSION'), nargs=2)
    args = parser.parse_args()
    try:
        directory = args.work_dir.absolute()
        require(not directory.resolve().is_relative_to(image_ops.ROOT), 'DEV_PREPARE_DIRECTORY_OUTSIDE_REPO_REQUIRED')
        cloud = AdminCloud(args.account)
        if args.phase == 'prepare':
            result = prepare(cloud, directory, args.private_input, args.candidate,
                             {'appImageGeneration': args.app_image_generation, 'serviceImageGeneration': args.service_image_generation})
        else:
            fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                require(os.fstat(fd).st_mode & 0o077 == 0, 'DEV_PREPARE_PRIVATE_DIRECTORY_REQUIRED')
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                result = apply(cloud, directory, args.github_key_file, args.plan_sha256,
                               args.recover_intent_generation, args.recover_manifest_generation, args.recover_secret_version)
            finally:
                os.close(fd)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (AttributeError, OSError, ValueError, KeyError, TypeError, DevError) as error:
        safe = r'(?:DEV_PREPARE_[A-Z_]+|(?:STORAGE|SECRET)_(?:HTTP_[0-9]{3}|TRANSPORT_ERROR)|PERMISSION_DENIED|UNAUTHENTICATED|NOT_FOUND|IAP_OAUTH_SETUP_REQUIRED)'
        code = str(error).split(':', 1)[0] if isinstance(error, DevError) else ''
        code = code if re.fullmatch(safe, code) else 'DEV_PREPARE_CHECK_FAILED'
        print(json.dumps({'status': 'DEV_CONFIG_PREPARATION_STOPPED', 'phase': args.phase, 'check': code}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
