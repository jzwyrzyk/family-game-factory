import copy
import unittest
from unittest.mock import Mock, patch

import dev_foundation_admin_setup as setup
import dev_foundation_plan as planner


EXPIRY = '2026-11-29T17:00:00Z'


class AdminSetupTests(unittest.TestCase):
    def test_historical_plan_checksum_and_exact_administrator_split(self):
        inventory = {'missingApis': []}
        commands = planner.foundation.mutations(setup.TARGET, inventory)
        plan = {'target': setup.TARGET, 'operatorSource': setup.PLAN_SOURCE, 'runId': setup.PLAN_RUN,
                'stage': 'foundation', 'infrastructureMutations': 0, 'inventory': inventory,
                'pendingCommands': [planner.foundation.Cloud(setup.TARGET).command(c) for c in commands]}
        raw = planner.canonical(plan)
        with patch.object(setup, 'PLAN_SHA', planner.digest(plan)):
            creates, policies = setup.accepted_split(raw)
            self.assertEqual(len(creates), 9)
            self.assertEqual(sum(map(len, policies.values())), 13)
            self.assertNotIn('jems-dev-worker-provisioner', {c[3] for c in creates})
            self.assertTrue(all(k[0][0] in {'artifacts', 'iam'} for k in policies))
            self.assertIn('jemsDevRelease', {c[3] for c in creates})
            with self.assertRaisesRegex(planner.DevError, 'CHECKSUM_MISMATCH'):
                setup.accepted_split(raw + b' ')

    def test_temporary_roles_exclude_cross_resource_iam_writes_and_secret_payloads(self):
        all_permissions = set().union(*(p for k, p in setup.ROLES.items() if k != 'jemsDevRelease'))
        for forbidden in ('iam.serviceAccounts.setIamPolicy', 'artifactregistry.repositories.setIamPolicy',
                          'iam.roles.create', 'iam.roles.update', 'iam.serviceAccountKeys.create',
                          'secretmanager.versions.access', 'secretmanager.versions.add',
                          'storage.objects.delete', 'run.services.create'):
            self.assertNotIn(forbidden, all_permissions)
        bindings = setup.install_bindings(EXPIRY)
        self.assertEqual(sum(map(len, bindings.values())), 7)
        for additions in bindings.values():
            for _, _, condition in additions:
                self.assertIn(setup.time_condition(EXPIRY), condition['expression'])
        project = {r: c['expression'] for _, r, c in bindings[setup.PROJECT_POLICY]}
        limited = project[setup.ROLE_PREFIX + setup.PROJECT_CAPABILITY]
        self.assertIn('modifiedGrantsByRole', limited)
        for role in set().union(*planner.foundation.wanted_project_roles(setup.TARGET).values()):
            self.assertIn("'" + role + "'", limited)
        self.assertNotIn('roles/owner', limited)
        for _, _, condition in bindings[setup.EVIDENCE_POLICY]:
            self.assertIn('foundation-apply/', condition['expression'])
            self.assertNotIn('api-enablement/', condition['expression'])
        self.assertEqual(bindings[setup.ACCOUNT_POLICY][0][0], setup.SUBJECT)

    def test_policy_update_keeps_other_grants_and_etag_and_stops_on_broader_binding(self):
        bindings = setup.install_bindings(EXPIRY)[setup.PROJECT_POLICY]
        old = {'etag': 'abc', 'version': 1,
               'bindings': [{'role': 'roles/viewer', 'members': ['user:safe@example.invalid']}]}
        state = copy.deepcopy(old)
        cloud = Mock()
        cloud.get_policy.side_effect = lambda key: copy.deepcopy(state)

        def replace(key, value):
            self.assertEqual(value['etag'], 'abc')
            state.update(copy.deepcopy(value))
            state['etag'] = 'changed'

        cloud.set_policy.side_effect = replace
        self.assertEqual(setup.update_policy(cloud, setup.PROJECT_POLICY, bindings), 4)
        self.assertEqual(state['bindings'][0], old['bindings'][0])
        self.assertEqual(setup.update_policy(cloud, setup.PROJECT_POLICY, bindings), 0)
        cloud.set_policy.assert_called_once()
        state['bindings'].append({'role': 'roles/editor', 'members': [setup.MEMBER]})
        with self.assertRaisesRegex(planner.DevError, 'UNEXPECTED_EXISTING_GRANT'):
            setup.update_policy(cloud, setup.PROJECT_POLICY, bindings)
        cloud.set_policy.assert_called_once()


if __name__ == '__main__':
    unittest.main()
