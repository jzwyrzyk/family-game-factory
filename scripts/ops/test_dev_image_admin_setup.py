import copy
import unittest
from unittest.mock import patch

import dev_image_admin_setup as setup


EXPIRY = '2026-11-29T20:00:00Z'
SOURCE = 'd' * 40
CONDITION = setup.bootstrap.bot_condition(setup.foundation_admin.BOT, setup.foundation_admin.BOT_ID).replace(
    'jems-dev-foundation-plan', setup.runtime.ENVIRONMENT)


class ImageAdminTests(unittest.TestCase):
    def test_scope_has_expiring_grants_for_exact_builder_registries_and_object_prefixes(self):
        bindings = setup.scope(EXPIRY)
        self.assertEqual(sum(map(len, bindings.values())), 11)
        for key, entries in bindings.items():
            if key[0] == ('artifacts', 'repositories'):
                self.assertIn(key[1], {'jems-dev-images', 'jems-dev-sandbox'})
                self.assertEqual(entries, [(setup.MEMBER, 'roles/artifactregistry.reader', None)])
            else:
                self.assertTrue(all(EXPIRY in condition['expression'] for _, _, condition in entries))
        self.assertEqual(set(setup.ROLES['jemsDevImageSubmitter']),
                         {'cloudbuild.builds.create', 'cloudbuild.builds.get', 'resourcemanager.projects.get', 'serviceusage.services.use'})
        for key, entries in bindings.items():
            for _, role, condition in entries:
                if role.startswith('roles/storage.object'):
                    self.assertIn('/objects/source/' if key[1].endswith('-build-source') else '/objects/runtime-images/',
                                  condition['expression'])
        self.assertIn((setup.SUBJECT, setup.bootstrap.FEDERATION_ROLE),
                      {(member, role) for member, role, _ in bindings[setup.ACCOUNT_POLICY]})

    def test_dry_run_and_stale_proposal_stop_before_mutations(self):
        delta = (sorted(setup.ROLES), True, True, setup.scope(EXPIRY))
        with patch.object(setup, 'read_setup', return_value=delta):
            planned = setup.install(object(), SOURCE, EXPIRY, CONDITION, None)
            self.assertEqual(planned['status'], 'DEV_IMAGE_SETUP_PLAN')
            self.assertEqual(len(planned['planSha256']), 64)
            with self.assertRaisesRegex(setup.planner.DevError, 'PLAN_CHANGED'):
                setup.install(object(), SOURCE, EXPIRY, CONDITION, '0' * 64)

    def test_apply_preserves_other_access_and_reads_back_current_policies(self):
        grants = setup.scope(EXPIRY)
        project = (('projects',), setup.PROJECT, ())
        original = {'role': 'roles/viewer', 'members': ['user:existing@example.test']}

        class Cloud:
            def __init__(self):
                self.policies = {key: {'version': 3, 'etag': 'fresh-before-write', 'bindings': []} for key in grants}
                self.policies[project]['bindings'].append(original)
                self.operations = []

            def gcloud(self, *args):
                self.operations.append(args)

            def get_policy(self, key):
                return copy.deepcopy(self.policies[key])

            def set_policy(self, key, policy):
                assert policy['etag'] == self.policies[key]['etag']
                self.policies[key] = {**copy.deepcopy(policy), 'etag': 'different-readback'}

        delta = (sorted(setup.ROLES), True, True, grants)
        expected = setup.planner.digest(setup.proposal(SOURCE, EXPIRY, CONDITION, delta))
        cloud = Cloud()
        with patch.object(setup, 'read_setup', side_effect=[delta, ([], False, False, {k: [] for k in grants})]):
            result = setup.install(cloud, SOURCE, EXPIRY, CONDITION, expected)
        self.assertEqual(result['status'], 'DEV_IMAGE_SETUP_VERIFIED')
        self.assertIn(original, cloud.policies[project]['bindings'])
        self.assertEqual(set(cloud.policies), set(grants))
        self.assertEqual(len(cloud.operations), 5)
        self.assertFalse(result['buildSubmitted'])

    def test_partial_install_applies_only_missing_registry_readers_and_identity_policy(self):
        delta = ([], False, False, {key: entries if key == setup.ACCOUNT_POLICY or key[0] == ('artifacts', 'repositories') else []
                                   for key, entries in setup.scope(EXPIRY).items()})
        result = setup.proposal(SOURCE, EXPIRY, CONDITION, delta)
        self.assertEqual({item['resource'] for item in result['grantsToAdd']},
                         {'jems-dev-images', 'jems-dev-sandbox', setup.runtime.ACCOUNT})
        self.assertFalse(result['createAccount'])
        self.assertFalse(result['createProvider'])
        self.assertEqual(result['rolesToCreate'], {})


if __name__ == '__main__':
    unittest.main()
