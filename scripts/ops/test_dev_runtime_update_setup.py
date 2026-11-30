"""Persistent runtime trust planning tests, with no cloud mutation."""
import copy
import unittest
from unittest.mock import MagicMock, patch

import dev_runtime_update_setup as setup


SOURCE = 'a' * 40
BASELINE = {'previousCandidate': 'b' * 40, 'previousManifestKind': 'initial',
            'previousManifestGeneration': '17', 'previousManifestSha256': 'c' * 64}
CONDITION = setup.bootstrap.bot_condition(setup.admin.BOT, setup.admin.BOT_ID).replace(
    'jems-dev-foundation-plan', setup.update.ENVIRONMENT) + (
    " && assertion.ref_protected == 'true' && assertion.run_attempt == '1' && assertion.workflow_sha == assertion.sha")


def providers(include_update=False):
    previous = setup.bootstrap.bot_condition(setup.admin.BOT, setup.admin.BOT_ID)
    values = {'github-dev-foundation-plan': 'jems-dev-foundation-plan',
              'github-dev-api-enablement': 'jems-dev-api-enablement',
              'github-dev-foundation-apply': 'jems-dev-foundation-apply',
              setup.update.image_ops.PROVIDER: setup.update.image_ops.ENVIRONMENT,
              setup.first_runtime.runtime.PROVIDER: setup.first_runtime.runtime.ENVIRONMENT}
    result = []
    for name, environment in values.items():
        guard = previous.replace('jems-dev-foundation-plan', environment)
        if name == setup.first_runtime.runtime.PROVIDER:
            guard += f" && assertion.sha == '{SOURCE}' && assertion.workflow_sha == '{SOURCE}'"
        result.append({'name': setup.bootstrap.POOL + '/providers/' + name, 'state': 'ACTIVE',
                       'attributeMapping': {'google.subject': 'assertion.sub'}, 'attributeCondition': guard,
                       'oidc': {'issuerUri': 'https://token.actions.githubusercontent.com'}})
    if include_update:
        result.append({**copy.deepcopy(result[0]), 'name': setup.PROVIDER, 'attributeCondition': CONDITION})
    return result


class SetupTests(unittest.TestCase):
    def test_authority_delta_is_existing_release_federation_and_private_evidence_only(self):
        grants = setup.scope()
        self.assertEqual(set(grants), {setup.ACCOUNT_POLICY, setup.BUCKET_POLICY})
        self.assertEqual(grants[setup.ACCOUNT_POLICY], [(setup.SUBJECT, 'roles/iam.workloadIdentityUser', None)])
        self.assertEqual(set().union(*setup.ROLES.values()),
                         {'storage.buckets.get', 'storage.objects.get', 'storage.objects.create'})
        read = grants[setup.BUCKET_POLICY][1][2]['expression']
        append = grants[setup.BUCKET_POLICY][2][2]['expression']
        self.assertTrue(all(prefix in read for prefix in ('runtime-release/', 'runtime-images/', 'runtime-updates/')))
        self.assertIn('runtime-updates/', append)
        self.assertNotIn('runtime-images/', append)
        self.assertNotIn('runtime-release/', append)
        self.assertIn(':environment:jems-dev-runtime-update', setup.SUBJECT)

    def test_shared_pool_rejects_unknown_or_broadened_sibling_provider(self):
        cloud = MagicMock()
        def inspect(rows):
            cloud.iam_request.side_effect = [{'name': setup.bootstrap.POOL, 'state': 'ACTIVE'},
                                             {'workloadIdentityPoolProviders': rows}]
            return setup.inspect_provider(cloud, CONDITION)
        self.assertFalse(inspect(providers()))
        self.assertTrue(inspect(providers(True)))
        for rows in (providers() + [{**providers()[0], 'name': setup.bootstrap.POOL + '/providers/unknown'}],
                     [{**providers()[0], 'attributeCondition': 'true'}, *providers()[1:]],
                     [*providers()[:-1], {**providers()[-1], 'attributeMapping': {'google.subject': "'fixed-update-subject'"}}],
                     providers()[1:]):
            with self.subTest(rows=rows), self.assertRaises(setup.planner.DevError):
                inspect(rows)

    def test_reused_live_policy_requires_exact_trust_and_preserves_other_members(self):
        expected = setup.scope()[setup.ACCOUNT_POLICY]
        policy = {'etag': 'current', 'version': 1, 'bindings': []}
        self.assertEqual(setup.check_grants(policy, setup.ACCOUNT_POLICY, expected), expected)
        broad = {'etag': 'current', 'bindings': [{'role': 'roles/iam.workloadIdentityUser',
                                                 'members': ['principalSet://iam.googleapis.com/whole-pool']}]}
        with self.assertRaisesRegex(setup.planner.DevError, 'UNEXPECTED_EXISTING_TRUST'):
            setup.check_grants(broad, setup.ACCOUNT_POLICY, expected)
        bucket = {'etag': 'current', 'bindings': [{'role': 'roles/storage.objectViewer', 'members': ['user:other@example.invalid']}]}
        self.assertEqual(setup.check_grants(bucket, setup.BUCKET_POLICY, setup.scope()[setup.BUCKET_POLICY]),
                         setup.scope()[setup.BUCKET_POLICY])

    def test_dry_plan_and_changed_digest_never_install_new_authority(self):
        cloud = MagicMock()
        delta = (sorted(setup.ROLES), True, setup.scope())
        with patch.object(setup, 'read_setup', return_value=delta):
            plan = setup.install(cloud, SOURCE, '42', BASELINE, CONDITION)
            self.assertEqual(plan['status'], 'DEV_UPDATE_SETUP_PLAN')
            self.assertTrue(plan['persistentTrust'])
            self.assertTrue(plan['existingReleaseRoleUnchanged'])
            with self.assertRaisesRegex(setup.planner.DevError, 'PLAN_CHANGED'):
                setup.install(cloud, SOURCE, '42', BASELINE, CONDITION, '0' * 64)
        cloud.gcloud.assert_not_called()
        cloud.set_policy.assert_not_called()

    def test_additive_install_uses_fresh_etags_and_retains_unrelated_grants(self):
        cloud = MagicMock()
        scope = setup.scope()
        original = {'role': 'roles/storage.objectViewer', 'members': ['user:other@example.invalid']}
        stored = {key: {'version': 3, 'etag': 'current', 'bindings': []} for key in scope}
        stored[setup.BUCKET_POLICY]['bindings'].append(original)
        cloud.get_policy.side_effect = lambda key: copy.deepcopy(stored[key])
        def set_policy(key, value):
            self.assertEqual(value['etag'], stored[key]['etag'])
            stored[key] = {**copy.deepcopy(value), 'etag': 'readback'}
        cloud.set_policy.side_effect = set_policy
        before = (sorted(setup.ROLES), True, scope)
        after = ([], False, {key: [] for key in scope})
        with patch.object(setup, 'read_setup', side_effect=[before, before, after]):
            plan = setup.install(cloud, SOURCE, '42', BASELINE, CONDITION)
            result = setup.install(cloud, SOURCE, '42', BASELINE, CONDITION, plan['planSha256'])
        self.assertEqual(result['status'], 'DEV_UPDATE_SETUP_VERIFIED')
        self.assertFalse(result['effectiveWorkflowAccessVerified'])
        self.assertIn(original, stored[setup.BUCKET_POLICY]['bindings'])
        self.assertEqual(len(cloud.gcloud.call_args_list), 4)
        self.assertTrue(all(call.args[:3] == ('iam', 'roles', 'create') or
                            call.args[:4] == ('iam', 'workload-identity-pools', 'providers', 'create-oidc')
                            for call in cloud.gcloud.call_args_list))

    def test_github_setup_gate_requires_exact_environment_owner_and_main(self):
        responses = {
            '/branches/main': {'protected': True, 'commit': {'sha': SOURCE}},
            '/actions/workflows/' + setup.update.ENVIRONMENT + '.yml': {'state': 'active', 'path': setup.update.WORKFLOW_PATH},
            '/environments/' + setup.update.ENVIRONMENT: {'id': 42, 'can_admins_bypass': False,
                'deployment_branch_policy': {'protected_branches': False, 'custom_branch_policies': True},
                'protection_rules': [{'type': 'required_reviewers', 'prevent_self_review': True,
                                     'reviewers': [{'type': 'User', 'reviewer': {'id': 356692244}}]}]},
            '/environments/' + setup.update.ENVIRONMENT + '/deployment-branch-policies':
                {'total_count': 1, 'branch_policies': [{'type': 'branch', 'name': 'main'}]},
            '/actions/oidc/customization/sub': {'use_default': True},
        }
        with patch.object(setup.bootstrap, 'verify_bot', return_value=setup.bootstrap.bot_condition(setup.admin.BOT, setup.admin.BOT_ID)):
            self.assertEqual(setup.github_gate(SOURCE, '42', fetch=responses.__getitem__), CONDITION)
            responses['/environments/' + setup.update.ENVIRONMENT]['can_admins_bypass'] = True
            with self.assertRaisesRegex(setup.planner.DevError, 'EXACT_OWNER_GATE'):
                setup.github_gate(SOURCE, '42', fetch=responses.__getitem__)


if __name__ == '__main__':
    unittest.main()
