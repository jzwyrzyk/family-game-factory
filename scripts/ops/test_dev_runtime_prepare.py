import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import dev_runtime_prepare as prepare
from test_dev_stack import fixture_manifest


CANDIDATE = 'e' * 40
GENERATIONS = {'appImageGeneration': '18', 'serviceImageGeneration': '19'}


class FakeCloud:
    def __init__(self):
        self.objects = {}
        self.writes = []
        self.secrets = {}
        self.lose_secret = False
        self.lose_manifest = False
        for group, components in prepare.image_ops.GROUPS.items():
            receipt = {**prepare.TARGET, 'version': 1, 'environment': 'development', 'sourceSha': CANDIDATE,
                       'verified': True, 'status': 'build-verified', 'components': components, 'sourceArchiveSha256': '1' * 64,
                       'operationId': '00000000-0000-0000-0000-000000000001', 'buildId': '00000000-0000-0000-0000-000000000002',
                       'images': {c: prepare.image_ops.images.image_tag({**prepare.TARGET, 'sourceSha': CANDIDATE}, c,
                                  '00000000-0000-0000-0000-000000000001').rsplit(':', 1)[0] + '@sha256:' + 'a' * 64 for c in components}}
            key = f'runtime-images/{CANDIDATE}/{group}/verified.json'
            self.objects[key, GENERATIONS[prepare.GROUP_GENERATIONS[group]]] = prepare.planner.canonical(receipt)

    def verify_target(self):
        pass

    def read(self, key, generation, _limit):
        return self.objects[key, generation]

    def append(self, key, value):
        self.writes.append(key)
        generation = {'initial-config-intent.json': '81', f'{CANDIDATE}/manifest.json': '82'}[key]
        full = prepare.runtime.RECEIPTS + key
        if (full, generation) in self.objects:
            raise AssertionError('Repeated immutable object write')
        self.objects[full, generation] = prepare.planner.canonical(value)
        if self.lose_manifest and generation == '82':
            raise OSError('Fixture lost manifest append response')
        return generation

    def run(self, _, _versions, operation, secret, _data_flag, path):
        self.writes.append(operation + ':' + secret)
        if secret in self.secrets:
            raise AssertionError('Repeated secret write')
        self.secrets[secret] = Path(path).read_bytes()
        if self.lose_secret and secret == 'jems-dev-gateway-config':
            raise OSError('Fixture lost secret append response')
        return self.gcloud('secrets', 'versions', 'describe', '1', '--secret', secret)

    def gcloud(self, service, first, *args):
        self.assert_service(service)
        if first == 'get-iam-policy':
            reader = prepare.CONFIG_READERS[args[0].removeprefix('jems-dev-')]
            return {'bindings': [{'role': 'roles/secretmanager.secretAccessor',
                                  'members': ['serviceAccount:' + prepare.account(prepare.TARGET, reader)]}]}
        if args[0] == 'list':
            return [1] if args[1] in self.secrets else []
        operation, version, _, secret = args
        if operation != 'describe' or version != '1' or secret not in self.secrets:
            raise AssertionError('Unexpected secret metadata request')
        return {'name': prepare.secret_resource(secret.removeprefix('jems-dev-'), version), 'state': 'ENABLED'}

    @staticmethod
    def assert_service(service):
        if service != 'secrets':
            raise AssertionError('Unexpected admin operation')

    def recover_digest(self, name, version):
        if version != '1':
            raise AssertionError('Unexpected recovery version')
        return hashlib.sha256(self.secrets['jems-dev-' + name]).hexdigest()


class FakeWorkerApp:
    def __init__(self, worker, public_key):
        self.worker = worker
        self.public_key = public_key
        self.calls = []
        self.allowed_repo = {'id': int(worker['repositoryId']), 'full_name': worker['repository'], 'private': True}
        self.allowed_installation = {'id': int(worker['githubInstallationId']), 'app_id': int(worker['githubAppId']),
                                     'account': {'login': worker['repository'].split('/')[0], 'id': int(worker['ownerId'])},
                                     'suspended_at': None, 'repository_selection': 'selected',
                                     'permissions': prepare.WORKER_APP_PERMISSIONS}

    def request(self, path, token, method='GET', body=None):
        self.calls.append((method, path, body))
        if path == '/app':
            header, payload, signature = token.split('.')
            check = """
const {key, message, signature} = JSON.parse(require('node:fs').readFileSync(0));
const verify = require('node:crypto').verify('RSA-SHA256', Buffer.from(message), key, Buffer.from(signature, 'base64url'));
process.exit(verify ? 0 : 1);
"""
            result = subprocess.run(['node', '-e', check], input=json.dumps({
                'key': self.public_key, 'message': header + '.' + payload, 'signature': signature,
            }).encode(), capture_output=True, check=False)
            if result.returncode:
                raise prepare.github.RequestStop('github_http_401', {'endpoint': 'app_metadata', 'status': 401})
            return {'id': int(self.worker['githubAppId']), 'permissions': prepare.WORKER_APP_PERMISSIONS}
        if (method, path) == ('GET', '/app/installations?per_page=100'):
            return [self.allowed_installation]
        if (method, path) == ('POST', f"/app/installations/{self.worker['githubInstallationId']}/access_tokens"):
            assert body == {'permissions': {'metadata': 'read'}}
            return {'token': 'test-metadata-token', 'permissions': {'metadata': 'read'}}
        assert token == 'test-metadata-token'
        if (method, path) == ('GET', '/installation/repositories?per_page=100'):
            return {'total_count': 1, 'repositories': [self.allowed_repo]}
        if (method, path) == ('DELETE', '/installation/token'):
            return {}
        raise AssertionError('Unexpected GitHub request')


class ConfigPreparationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pem = subprocess.run(['openssl', 'genrsa', '2048'], capture_output=True, check=True).stdout
        cls.public_key = subprocess.run(['openssl', 'pkey', '-pubout'], input=cls.pem,
                                        capture_output=True, check=True).stdout.decode('ascii')

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.work = root / 'work'
        self.private = root / 'inputs.json'
        values = {key: value for key, value in fixture_manifest().items() if key in prepare.PRIVATE_FIELDS}
        for component in ('app', 'preview'):
            values['iap'][component + 'Audience'] = (f"/projects/{prepare.TARGET['projectNumber']}/locations/"
                                                      f"{prepare.TARGET['region']}/services/jems-dev-{component}")
        prepare.write_record(self.private, values)
        self.github = root / 'github.pem'
        self.github.write_bytes(self.pem)
        self.github.chmod(0o600)
        self.cloud = FakeCloud()
        self.worker_api = FakeWorkerApp(values['worker'], self.public_key)

    def plan(self):
        return prepare.prepare(self.cloud, self.work, self.private, CANDIDATE, GENERATIONS)['planSha256']

    def apply(self, plan, **kwargs):
        return prepare.apply(self.cloud, self.work, self.github, plan, worker_api=self.worker_api, **kwargs)

    def test_plan_uses_exact_image_evidence_and_does_not_overwrite_keys(self):
        path = f'runtime-images/{CANDIDATE}/app/verified.json'
        wrong = json.loads(self.cloud.read(path, '18', 100_000))
        self.cloud.objects[path, '18'] = prepare.planner.canonical({**wrong, 'verified': False})
        with self.assertRaisesRegex(prepare.DevError, 'VERIFIED_IMAGE_RECEIPT_REQUIRED'):
            self.plan()
        self.assertFalse(self.work.exists())
        self.cloud.objects[path, '18'] = prepare.planner.canonical(wrong)
        self.plan()
        gateway = self.work / 'configs' / 'gateway-config.json'
        original = gateway.read_bytes()
        self.assertEqual(gateway.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError):
            self.plan()
        self.assertEqual(gateway.read_bytes(), original)
        self.assertEqual(self.cloud.writes, [])

    def test_exact_manifest_is_consumable_by_first_runtime_workflow(self):
        plan = self.plan()
        result = self.apply(plan)
        manifest, images = prepare.runtime.load_inputs(self.cloud, prepare.TARGET, result)
        self.assertEqual(manifest['secretVersions'], {**dict.fromkeys(prepare.CONFIG_READERS, '1'), 'coach-key': None})
        self.assertFalse(manifest['generationEnabled'])
        self.assertEqual(len(images), 2)
        self.assertNotIn('allowedAdults', result)
        self.assertNotIn('worker', result)
        writes = list(self.cloud.writes)
        self.assertEqual(self.apply(plan), result)
        self.assertEqual(self.cloud.writes, writes)

    def test_input_manifest_digest_and_secret_readers_checked_before_mutations(self):
        plan = self.plan()
        with self.assertRaisesRegex(prepare.DevError, 'PLAN_DIGEST_MISMATCH'):
            self.apply('0' * 64)
        with patch.object(self.cloud, 'gcloud', return_value={'bindings': [
            {'role': 'roles/secretmanager.secretAccessor', 'members': ['allUsers']},
        ]}), self.assertRaisesRegex(prepare.DevError, 'PUBLIC_SECRET_POLICY'):
            self.apply(plan)
        self.assertEqual(self.cloud.writes, [])

    def test_non_runtime_keys_cannot_reach_the_cloud_or_github(self):
        plan = self.plan()
        fake = b'-----BEGIN PRIVATE KEY-----\n' + b'C' * 600 + b'\n-----END PRIVATE KEY-----\n'
        pss = subprocess.run(['openssl', 'genpkey', '-algorithm', 'RSA-PSS', '-pkeyopt', 'rsa_keygen_bits:2048'],
                             capture_output=True, check=True).stdout
        for kind, key in (('malformed', fake), ('rsa-pss', pss)):
            with self.subTest(kind=kind), self.assertRaisesRegex(prepare.DevError, 'WORKER_RSA_KEY_REQUIRED'):
                self.github.write_bytes(key)
                self.apply(plan)
        self.assertEqual(self.worker_api.calls, [])
        self.assertEqual(self.cloud.writes, [])

    def test_valid_rsa_key_for_the_wrong_app_cannot_reach_secret_writes(self):
        plan = self.plan()
        self.github.write_bytes(subprocess.run(['openssl', 'genrsa', '2048'], capture_output=True, check=True).stdout)
        with self.assertRaisesRegex(prepare.DevError, 'WORKER_APP_KEY_REJECTED'):
            self.apply(plan)
        self.assertEqual(self.worker_api.calls, [('GET', '/app', None)])
        self.assertEqual(self.cloud.writes, [])

    def test_installation_is_exact_and_wrong_repository_revokes_before_stopping(self):
        plan = self.plan()
        self.worker_api.allowed_installation['repository_selection'] = 'all'
        with self.assertRaisesRegex(prepare.DevError, 'WORKER_INSTALLATION_SCOPE_MISMATCH'):
            self.apply(plan)
        self.assertEqual([method for method, _, _ in self.worker_api.calls], ['GET', 'GET'])
        self.worker_api.calls.clear()
        self.worker_api.allowed_installation['repository_selection'] = 'selected'
        self.worker_api.allowed_repo['id'] += 1
        with self.assertRaisesRegex(prepare.DevError, 'WORKER_REPOSITORY_SCOPE_MISMATCH'):
            self.apply(plan)
        self.assertEqual(self.worker_api.calls[-1], ('DELETE', '/installation/token', None))
        self.assertEqual(self.cloud.writes, [])

    def test_uncertain_secret_requires_matching_explicit_version_without_replay(self):
        plan = self.plan()
        self.cloud.lose_secret = True
        with self.assertRaises(OSError):
            self.apply(plan)
        original = self.cloud.secrets['jems-dev-gateway-config']
        writes = list(self.cloud.writes)
        with self.assertRaisesRegex(prepare.DevError, 'SECRET_WRITE_UNCERTAIN'):
            self.apply(plan)
        self.cloud.secrets['jems-dev-gateway-config'] = b'wrong'
        with self.assertRaisesRegex(prepare.DevError, 'SECRET_RECOVERY_PAYLOAD_MISMATCH'):
            self.apply(plan, recover_secret=('gateway-config', '1'))
        self.assertEqual(self.cloud.writes, writes)
        self.cloud.secrets['jems-dev-gateway-config'] = original
        result = self.apply(plan, recover_secret=('gateway-config', '1'))
        self.assertEqual(result['manifestGeneration'], '82')
        self.assertEqual(self.cloud.writes.count('add:jems-dev-gateway-config'), 1)

    def test_lost_manifest_receipt_recovers_exact_and_never_replays(self):
        plan = self.plan()
        self.cloud.lose_manifest = True
        with self.assertRaises(OSError):
            self.apply(plan)
        writes = list(self.cloud.writes)
        with self.assertRaisesRegex(prepare.DevError, 'OBJECT_UNCERTAIN'):
            self.apply(plan)
        result = self.apply(plan, recover_manifest='82')
        self.assertEqual(result['manifestGeneration'], '82')
        self.assertEqual(self.cloud.writes, writes)


if __name__ == '__main__':
    unittest.main()
