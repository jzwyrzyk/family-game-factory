import hashlib
import json
import unittest
from unittest.mock import patch

import dev_runtime_create as runtime
from test_dev_stack import fixture_manifest


MANIFEST = fixture_manifest()
TARGET = {k: MANIFEST[k] for k in ('projectId', 'projectNumber', 'region')}
CANDIDATE = MANIFEST['sourceSha']
REQUEST = {'source': 'b' * 40, 'candidate': CANDIDATE, 'run': '1234', 'manifestGeneration': '17',
           'appImageGeneration': '18', 'serviceImageGeneration': '19'}


class Cloud:
    def __init__(self, manifest):
        self.objects = {(f'runtime-release/{CANDIDATE}/manifest.json', '17'): json.dumps(manifest).encode()}
        for name, generation in (('app', '18'), ('services', '19')):
            read_path = f'runtime-images/{CANDIDATE}/{name}/verified.json'
            self.objects[read_path, generation] = json.dumps({'status': 'build-verified', 'verified': True,
                'sourceSha': CANDIDATE, 'components': runtime.image_ops.GROUPS[name]}).encode()
        self.writes = []

    def verify_target(self):
        pass

    def read(self, path, generation, _limit):
        return self.objects[path, generation]

    def append(self, path, value):
        self.writes.append((path, value))
        return str(len(self.writes))

    def request(self):
        return {**REQUEST, 'manifestSha256': hashlib.sha256(self.objects[f'runtime-release/{CANDIDATE}/manifest.json', '17']).hexdigest()}


class FirstRuntimeTests(unittest.TestCase):
    def test_wrong_manifest_digest_or_image_group_fails_before_any_deployment(self):
        cloud = Cloud(MANIFEST)
        request = cloud.request()
        with patch.object(runtime, 'create') as create, self.assertRaisesRegex(runtime.planner.DevError, 'DIGEST_MISMATCH'):
            runtime.install(cloud, TARGET, {**request, 'manifestSha256': '0' * 64})
        create.assert_not_called()
        with patch.object(runtime, 'create') as create, self.assertRaisesRegex(runtime.planner.DevError, 'RECEIPT_MISMATCH'):
            path = f'runtime-images/{CANDIDATE}/app/verified.json'
            cloud.objects[path, '18'] = cloud.objects[f'runtime-images/{CANDIDATE}/services/verified.json', '19']
            runtime.install(cloud, TARGET, request)
        create.assert_not_called()
        self.assertEqual(cloud.writes, [])

    def test_private_result_is_saved_before_emitting_redacted_summary(self):
        cloud = Cloud(MANIFEST)

        def create(manifest, active, receipts, *, reserve):
            self.assertEqual(manifest, MANIFEST)
            self.assertEqual(len(receipts), 2)
            self.assertIs(active, cloud)
            reserve()
            self.assertEqual(cloud.writes[-1][1]['status'], 'DEV_CREATE_STARTED')
            return {'services': {'app': {'internal': 'fixture-only-value'}}}

        with patch.object(runtime.image_ops, 'verify_current'), patch.object(runtime, 'create', side_effect=create):
            result = runtime.install(cloud, TARGET, cloud.request())
        self.assertEqual(result['receiptGeneration'], '2')
        self.assertEqual(result['readyServices'], ['app'])
        self.assertNotIn('fixture-only-value', json.dumps(result))
        self.assertEqual([payload['status'] for _, payload in cloud.writes], ['DEV_CREATE_STARTED', 'DEV_CREATE_VERIFIED'])

    def test_initial_install_rejects_active_generation_even_with_exact_private_bytes(self):
        cloud = Cloud({**MANIFEST, 'generationEnabled': True})
        with patch.object(runtime, 'create') as create, self.assertRaisesRegex(runtime.planner.DevError, 'PAID_CAPABILITIES_DISABLED'):
            runtime.install(cloud, TARGET, cloud.request())
        create.assert_not_called()
        self.assertEqual(cloud.writes, [])

    def test_protected_readback_never_calls_create_and_appends_only_verified_evidence(self):
        cloud = Cloud(MANIFEST)
        with patch.object(runtime.image_ops, 'verify_current'), patch.object(runtime, 'create') as create, \
             patch.object(runtime, 'verify_installed', return_value={'app': {'internal': 'fixture-only'}}):
            result = runtime.readback(cloud, TARGET, cloud.request())
        create.assert_not_called()
        self.assertEqual([path for path, _ in cloud.writes], [CANDIDATE + '/protected-verified.json'])
        self.assertEqual(result['status'], 'DEV_CREATE_READBACK_VERIFIED')
        self.assertNotIn('fixture-only', json.dumps(result))


if __name__ == '__main__':
    unittest.main()
