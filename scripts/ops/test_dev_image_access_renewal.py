"""Read-only fixture proof of bounded renewal and exact expired-member removal."""
from copy import deepcopy
from datetime import datetime, timezone
import unittest
from unittest.mock import patch

import dev_image_access_renewal as renewal
import test_dev_runtime_update_setup as runtime_fixture


setup = renewal.setup
NOW = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
OLD = '2026-11-29T20:00:00Z'
NEW = '2026-11-30T14:00:00Z'
SOURCE, CANDIDATE = 'a' * 40, 'b' * 40
CONDITION = setup.bootstrap.bot_condition(setup.foundation_admin.BOT, setup.foundation_admin.BOT_ID).replace(
    'jems-dev-foundation-plan', setup.runtime.ENVIRONMENT)


class Cloud:
    def __init__(self):
        self.policies = {}
        self.writes = []
        for key, entries in setup.scope(OLD).items():
            bindings = [{'role': role, 'members': [member], **({'condition': condition} if condition else {})}
                        for member, role, condition in entries if key[0] != ('artifacts', 'repositories')]
            self.policies[key] = {'etag': 'observed-' + key[1], 'version': 3, 'bindings': bindings,
                                  'auditConfigs': [{'service': 'allServices', 'auditLogConfigs': [{'logType': 'ADMIN_READ'}]}]}
        bucket = (('storage', 'buckets'), 'gs://' + setup.SOURCE_BUCKET, ())
        self.policies[bucket]['bindings'][0]['members'].append('user:unrelated@example.invalid')
        self.drift = None

    def get_policy(self, key):
        result = deepcopy(self.policies[key])
        if key == self.drift:
            result['etag'] += '-concurrent'
        return result

    def set_policy(self, key, value):
        assert value['etag'] == self.policies[key]['etag']
        self.policies[key] = {**deepcopy(value), 'etag': 'after-' + key[1]}
        self.writes.append(key)


def installed(cloud, _condition, expires_at):
    additions = {}
    for key, expected in setup.scope(expires_at).items():
        policy = cloud.get_policy(key)
        present = [(member, row['role'], row.get('condition')) for row in policy['bindings'] for member in row['members']
                   if key == setup.ACCOUNT_POLICY or member in {setup.MEMBER, setup.SUBJECT}]
        assert all(row in expected for row in present)
        additions[key] = [row for row in expected if row not in present]
    return [], False, False, additions


class RenewalTests(unittest.TestCase):
    def setUp(self):
        self.cloud = Cloud()
        patch.object(setup, 'read_setup', side_effect=installed).start()
        patch.object(setup, 'github_gate', return_value=CONDITION).start()
        patch.object(setup.runtime, 'qualify_image_source').start()
        self.addCleanup(patch.stopall)

    def execute(self, digest=None):
        return renewal.renew(self.cloud, SOURCE, CANDIDATE, NEW, CONDITION, digest, now=NOW)

    def test_read_only_plan_then_exact_expired_membership_renewal_preserves_other_access(self):
        plan = self.execute()
        self.assertEqual(plan['status'], 'DEV_IMAGE_RENEWAL_PLAN')
        self.assertFalse(plan['newPersistentAuthority'])
        self.assertFalse(self.cloud.writes)
        self.assertEqual(sum(len(row['expiredMembershipsToRemove']) for row in plan['policies']), 9)
        self.assertEqual(sum(len(row['grantsToAdd']) for row in plan['policies']), 11)
        result = self.execute(plan['planSha256'])
        self.assertEqual(result['status'], 'DEV_IMAGE_RENEWAL_VERIFIED')
        self.assertFalse(result['buildSubmitted'])
        self.assertFalse(result['effectiveBuildAccessVerified'])
        key = (('storage', 'buckets'), 'gs://' + setup.SOURCE_BUCKET, ())
        old = next(row for row in self.cloud.policies[key]['bindings'] if row.get('condition', {}).get('expression') ==
                   setup.foundation_admin.time_condition(OLD))
        self.assertEqual(old['members'], ['user:unrelated@example.invalid'])
        self.assertEqual(self.cloud.policies[key]['auditConfigs'][0]['service'], 'allServices')
        self.assertFalse(any(row['expiredMembershipsToRemove'] or row['grantsToAdd'] for row in self.execute()['policies']))

    def test_live_predecessor_or_broadened_expired_condition_never_writes(self):
        key = setup.ACCOUNT_POLICY
        original = deepcopy(self.cloud.policies[key])
        for change in ('future', 'scope', 'role', 'title'):
            self.cloud.policies[key] = deepcopy(original)
            row = self.cloud.policies[key]['bindings'][0]
            if change == 'future':
                row['condition']['expression'] = row['condition']['expression'].replace(OLD, '2026-11-30T13:00:00Z')
            elif change == 'scope':
                row['condition']['expression'] += ' || true'
            elif change == 'role':
                row['role'] = 'roles/owner'
            else:
                row['condition']['title'] = 'unreviewed'
            with self.subTest(change=change), self.assertRaises(setup.planner.DevError):
                self.execute()
        self.assertFalse(self.cloud.writes)

    def test_stale_policy_etag_or_unrelated_membership_invalidates_approved_delta(self):
        plan = self.execute()
        self.cloud.policies[setup.ACCOUNT_POLICY]['etag'] += '-changed'
        with self.assertRaisesRegex(setup.planner.DevError, 'PLAN_CHANGED'):
            self.execute(plan['planSha256'])
        self.assertFalse(self.cloud.writes)

    def test_exact_expiry_window_and_existing_resources_are_required(self):
        for expiry in ('2026-11-30T12:59:00Z', '2026-11-30T17:00:00Z', 'tomorrow'):
            with self.subTest(expiry=expiry), self.assertRaises(setup.planner.DevError):
                renewal.renew(self.cloud, SOURCE, CANDIDATE, expiry, CONDITION, now=NOW)
        for delta in ((['new-role'], False, False, {}), ([], True, False, {}), ([], False, True, {})):
            with self.subTest(delta=delta), patch.object(setup, 'read_setup', return_value=delta), \
                 self.assertRaisesRegex(setup.planner.DevError, 'EXISTING_SETUP_REQUIRED'):
                self.execute()
        self.assertFalse(self.cloud.writes)

    def test_changed_policy_between_plan_and_specific_write_stops_without_retry(self):
        plan = self.execute()
        original = renewal.read_delta
        def observe(*args):
            result = original(*args)
            self.cloud.drift = next(iter(self.cloud.policies))
            return result
        with patch.object(renewal, 'read_delta', side_effect=observe), self.assertRaisesRegex(setup.planner.DevError, 'POLICY_CHANGED'):
            self.execute(plan['planSha256'])
        self.assertFalse(self.cloud.writes)

    def test_image_provider_accepts_exact_runtime_siblings_and_rejects_subject_collision(self):
        class ProviderCloud:
            def __init__(self, values):
                self.values = values
            def iam_request(self, endpoint, _method):
                return ({'workloadIdentityPoolProviders': self.values} if '/providers?' in endpoint else
                        {'name': setup.bootstrap.POOL, 'state': 'ACTIVE'})
        values = runtime_fixture.providers(True)
        self.assertTrue(setup.inspect_provider(ProviderCloud(values), CONDITION))
        values[-1]['attributeCondition'] = CONDITION
        with self.assertRaisesRegex(setup.planner.DevError, 'PROVIDER_CONFLICT'):
            setup.inspect_provider(ProviderCloud(values), CONDITION)


if __name__ == '__main__':
    unittest.main()
