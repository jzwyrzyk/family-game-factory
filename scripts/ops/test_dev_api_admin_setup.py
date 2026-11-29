import copy
import unittest

import dev_api_admin_setup as setup
import b1_admin_bootstrap as bootstrap


PLANNER_CONDITION = bootstrap.bot_condition(setup.BOT, setup.BOT_ID)


class MemoryCloud:
    def __init__(self):
        self.apply = False
        self.writes = []
        self.resources = {
            ('cloudresourcemanager', setup.PROJECT_PATH): {
                'name': f'projects/{setup.NUMBER}', 'projectId': setup.PROJECT, 'state': 'ACTIVE',
                'labels': {'environment': 'development', 'application': 'jems'},
            },
            ('iam', f'/v1/{setup.POOL}'): {'state': 'ACTIVE'},
            ('iam', f'/v1/{setup.POOL}/providers'): {
                'workloadIdentityPoolProviders': [{'name': bootstrap.PROVIDER}],
            },
            ('iam', f'/v1/{bootstrap.PROVIDER}'): {
                'state': 'ACTIVE', 'attributeMapping': {'google.subject': 'assertion.sub'},
                'attributeCondition': PLANNER_CONDITION,
                'oidc': {'issuerUri': 'https://token.actions.githubusercontent.com'},
            },
            ('storage', f'/storage/v1/b/{setup.BUCKET}'): {
                'projectNumber': setup.NUMBER, 'location': 'US-EAST5',
                'iamConfiguration': {
                    'publicAccessPrevention': 'enforced', 'uniformBucketLevelAccess': {'enabled': True},
                },
            },
        }
        self.policies = {
            ('cloudresourcemanager', setup.PROJECT_PATH): {
                'etag': 'project-policy', 'version': 1, 'bindings': [
                    {'role': 'roles/owner', 'members': ['user:fixture@example.com']},
                ],
            },
            ('storage', setup.BUCKET_IAM): {
                'etag': 'bucket-policy', 'version': 3, 'bindings': [
                    {'role': 'roles/storage.objectViewer', 'members': [bootstrap.MEMBER],
                     'condition': {'title': 'foundation-prefix-only', 'expression': bootstrap.CONDITION}},
                ],
            },
        }

    def request(self, host, path, method='GET', body=None, query=None, missing=False, read_policy=False):
        if read_policy:
            return copy.deepcopy(self.policies[host, path.removesuffix(':getIamPolicy')])
        if method == 'GET':
            if (host, path) == ('storage', setup.BUCKET_IAM):
                return copy.deepcopy(self.policies[host, path])
            if missing:
                return copy.deepcopy(self.resources.get((host, path)))
            return copy.deepcopy(self.resources[host, path])
        assert self.apply and (host, method, path) in setup.Cloud.allowed_writes()
        self.writes.append((host, path, copy.deepcopy(body)))
        if 'roleId' in body:
            self.resources[host, path + '/' + body['roleId']] = body['role']
        elif 'accountId' in body:
            self.resources[host, setup.ACCOUNT_PATH] = {'email': setup.EMAIL}
            self.resources[host, setup.ACCOUNT_PATH + '/keys'] = {'keys': []}
            self.policies[host, setup.ACCOUNT_PATH] = {'etag': 'account-policy', 'version': 1, 'bindings': []}
        elif path.endswith('/providers'):
            assert query == {'workloadIdentityPoolProviderId': setup.PROVIDER_ID}
            self.resources[host, f'/v1/{setup.PROVIDER}'] = {'state': 'ACTIVE', **body}
            self.resources[host, path]['workloadIdentityPoolProviders'].append({'name': setup.PROVIDER})
        else:
            key = (host, path.removesuffix(':setIamPolicy'))
            policy = body if host == 'storage' else body['policy']
            assert policy['etag'] == self.policies[key]['etag']
            self.policies[key] = copy.deepcopy({**policy, 'etag': 'new-' + policy['etag']})
        return {}

    def operation(self, host, result):
        assert not result


class DevApiAdminSetup(unittest.TestCase):
    def test_missing_only_install_preserves_admin_and_planner_and_is_idempotent(self):
        cloud = MemoryCloud()
        expected = setup.execute(cloud, PLANNER_CONDITION)
        self.assertEqual(len(expected), 8)
        self.assertEqual(cloud.writes, [])
        before = copy.deepcopy(cloud.policies)
        cloud.apply = True
        self.assertEqual(setup.execute(cloud, PLANNER_CONDITION), expected)
        self.assertEqual(cloud.writes[-1][:2], ('iam', setup.ACCOUNT_PATH + ':setIamPolicy'))
        for key in before:
            for binding in before[key]['bindings']:
                self.assertIn(binding, cloud.policies[key]['bindings'])
        self.assertIn(
            "assertion.workflow_ref == 'jzwyrzyk/family-game-factory/.github/workflows/"
            "jems-dev-api-enablement.yml@refs/heads/main'",
            cloud.resources['iam', f'/v1/{setup.PROVIDER}']['attributeCondition'],
        )
        self.assertEqual(cloud.policies['iam', setup.ACCOUNT_PATH]['bindings'], [
            {'role': 'roles/iam.workloadIdentityUser', 'members': [setup.SUBJECT]},
        ])
        self.assertEqual(setup.execute(cloud, PLANNER_CONDITION), [])
        self.assertEqual(len(cloud.writes), 8)

    def test_existing_broader_grant_stops_before_any_write(self):
        cloud = MemoryCloud()
        cloud.apply = True
        cloud.policies['storage', setup.BUCKET_IAM]['bindings'].append({
            'role': 'roles/storage.admin', 'members': [setup.MEMBER],
        })
        with self.assertRaisesRegex(bootstrap.Stop, 'unexpected_executor_iam_binding'):
            setup.execute(cloud, PLANNER_CONDITION)
        self.assertEqual(cloud.writes, [])

    def test_installer_transport_cannot_write_service_usage_or_planner_iam(self):
        cloud = setup.Cloud('fixture-token', True)
        for host, path, reason in (
            ('serviceusage', f'/v1/projects/{setup.NUMBER}/services/run.googleapis.com:enable', 'invalid_endpoint'),
            ('iam', bootstrap.ACCOUNT_PATH + ':setIamPolicy', 'write_outside_approved_targets'),
        ):
            with self.assertRaisesRegex(bootstrap.Stop, reason):
                cloud.request(host, path, 'POST', {})


if __name__ == '__main__':
    unittest.main()
