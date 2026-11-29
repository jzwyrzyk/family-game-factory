import copy
import unittest
from unittest.mock import MagicMock, patch

import dev_runtime_admin_setup as setup


CANDIDATE = 'a' * 40
EXPIRY = '2026-11-29T21:00:00Z'
REQUEST = {'candidate': CANDIDATE, 'run': '1234'}


class RuntimeAdminTests(unittest.TestCase):
    def test_readback_permissions_never_grant_deploy_act_as_or_secret_payload_access(self):
        scope = setup.scope(CANDIDATE, EXPIRY)
        permissions = set().union(*setup.ROLES.values())
        self.assertFalse(permissions & {'run.services.create', 'run.services.update', 'run.services.list',
            'run.services.setIamPolicy', 'run.operations.get', 'iap.webServices.setIamPolicy',
            'iam.serviceAccounts.actAs', 'secretmanager.versions.access', 'storage.objects.delete'})
        self.assertEqual({key[1] for key in scope if key[0] == ('run', 'services')},
                         {'jems-dev-app', 'jems-dev-gateway', 'jems-dev-preview', 'jems-dev-coach'})
        self.assertEqual({key[1] for key in scope if key[0] == ('iap', 'web')}, {'jems-dev-app', 'jems-dev-preview'})
        policy = scope[(('storage', 'buckets'), 'gs://' + setup.planner.BUCKET, ())]
        self.assertIn(f'runtime-release/{CANDIDATE}/manifest.json', policy[1][2]['expression'])
        self.assertIn(f'runtime-images/{CANDIDATE}/app/verified.json', policy[1][2]['expression'])
        self.assertIn(f'runtime-images/{CANDIDATE}/services/verified.json', policy[1][2]['expression'])
        self.assertIn(f'runtime-release/{CANDIDATE}/protected-verified.json', policy[2][2]['expression'])
        self.assertNotIn('manifest.json', policy[2][2]['expression'])
        self.assertEqual({key[1] for key, entries in scope.items() if entries[0][2] is None},
                         {'jems-dev-images', 'jems-dev-sandbox'})
        own = scope[setup.ACCOUNT_POLICY]
        self.assertEqual(own[1][0], setup.SUBJECT)
        self.assertIn(EXPIRY, own[1][2]['expression'])

    def test_named_cloud_run_and_iap_policy_use_different_rest_methods(self):
        cloud = setup.AdminCloud('fixture-only-token')
        with patch.object(cloud, 'iam_request', return_value={'etag': 'fixture'}) as request:
            cloud.get_policy((('run', 'services'), 'jems-dev-app', ()))
            url, method = request.call_args.args
            self.assertTrue(url.endswith('/services/jems-dev-app:getIamPolicy?options.requestedPolicyVersion=3'))
            self.assertEqual(method, 'GET')
            cloud.get_policy((('iap', 'web'), 'jems-dev-preview', ()))
            url, method, body = request.call_args.args
            self.assertTrue(url.endswith(f'/iap_web/cloud_run-{setup.REGION}/services/jems-dev-preview:getIamPolicy'))
            self.assertEqual(method, 'POST')
            self.assertEqual(body, {'options': {'requestedPolicyVersion': 3}})
            with self.assertRaises(setup.planner.DevError):
                cloud.get_policy((('run', 'services'), 'other-service', ()))

    def test_owner_digest_precedes_any_create_and_uses_only_verified_image_run(self):
        cloud = MagicMock()
        cloud.gcloud.return_value = []
        with patch.object(setup.runtime, 'load_inputs', return_value=({}, [{}, {'submitRunId': '1234'}])), \
             patch.object(setup, 'verify_inputs'), patch.object(setup.runtime, 'install') as install:
            plan = setup.create_admin(cloud, REQUEST, None)
            install.assert_not_called()
            with self.assertRaisesRegex(setup.planner.DevError, 'PLAN_CHANGED'):
                setup.create_admin(cloud, REQUEST, '0' * 64)
            with self.assertRaisesRegex(setup.planner.DevError, 'IMAGE_RUN_MISMATCH'):
                setup.create_admin(cloud, {**REQUEST, 'run': '22'}, None)
            install.assert_not_called()
            setup.create_admin(cloud, REQUEST, plan['planSha256'])
            install.assert_called_once_with(cloud, setup.TARGET, REQUEST, verify_operator=setup.require_admin_target)

    def test_scoped_readback_install_preserves_unrelated_grants_and_uses_current_etag(self):
        cloud = MagicMock()
        key = (('run', 'services'), 'jems-dev-app', ())
        expected = setup.scope(CANDIDATE, EXPIRY)[key]
        initial = {'version': 1, 'etag': 'fixture', 'bindings': [{'role': 'roles/run.invoker', 'members': ['user:fixture@example.invalid']}]}
        stored = copy.deepcopy(initial)
        cloud.get_policy.side_effect = lambda *_: copy.deepcopy(stored)

        def set_policy(observed_key, value):
            self.assertEqual(observed_key, key)
            self.assertEqual(value['etag'], 'fixture')
            stored.update(copy.deepcopy(value))
            stored['etag'] = 'updated'

        cloud.set_policy.side_effect = set_policy
        before = ([], False, False, {key: expected})
        after = ([], False, False, {key: []})
        with patch.object(setup, 'read_setup', side_effect=[before, before, after]):
            plan = setup.setup_readback(cloud, REQUEST, EXPIRY, 'fixture-condition', '42', None)
            cloud.set_policy.assert_not_called()
            result = setup.setup_readback(cloud, REQUEST, EXPIRY, 'fixture-condition', '42', plan['planSha256'])
        self.assertEqual(result['status'], 'DEV_RUNTIME_READBACK_SETUP_VERIFIED')
        self.assertIn(initial['bindings'][0], stored['bindings'])
        self.assertEqual(stored['version'], 3)


if __name__ == '__main__':
    unittest.main()
