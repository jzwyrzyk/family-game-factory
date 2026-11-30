from copy import deepcopy
from datetime import datetime, timedelta
import unittest
from unittest.mock import patch

import dev_image_admin_renew as renewal


SOURCE, CONDITION, EXPIRY = 'a' * 40, 'existing exact provider condition', '2026-11-30T02:19:49Z'
OTHER = 'serviceAccount:other@jems-jzw-dev.iam.gserviceaccount.com'
OLD = renewal.setup.scope(renewal.PREVIOUS_EXPIRY)
NEW = renewal.setup.scope(EXPIRY)


class Cloud:
    def __init__(self):
        self.writes = []
        self.fail = None
        self.policies = {key: {'etag': 'old-etag', 'version': 3, 'bindings': [
            {'role': role, 'members': [member], **({'condition': guard} if guard else {})}
            for member, role, guard in grants]} for key, grants in OLD.items()}

    def get_policy(self, key):
        return deepcopy(self.policies[key])

    def set_policy(self, key, policy):
        if self.fail == key:
            raise renewal.planner.PlanCommandFailure('DEV_IAM_HTTP_409')
        assert self.policies[key]['etag'] == policy['etag']
        self.policies[key] = {**deepcopy(policy), 'etag': 'new-etag'}
        self.writes.append(key)


def check_installed(cloud, condition, expiry):
    assert condition == CONDITION
    scope = renewal.setup.scope(expiry)
    missing = {}
    for key, wanted in scope.items():
        grants = [(member, binding['role'], binding.get('condition')) for binding in cloud.get_policy(key)['bindings']
                  for member in binding['members']]
        missing[key] = [grant for grant in wanted if grant not in grants]
    return [], False, False, missing


def execute(cloud, approved=None, gate=lambda _: CONDITION):
    with patch.object(renewal.setup, 'read_setup', side_effect=check_installed):
        return renewal.renew(cloud, SOURCE, CONDITION, EXPIRY, approved, verify_gate=gate)


class DevImageRenewalTests(unittest.TestCase):
    def test_only_the_reviewed_90_minute_extension_can_be_applied_after_prior_expiry(self):
        old = datetime.fromisoformat(renewal.PREVIOUS_EXPIRY)
        end = datetime.fromisoformat(EXPIRY)
        self.assertEqual(end - old, timedelta(minutes=90))
        for now in (old, old + timedelta(seconds=1), end - timedelta(hours=1, seconds=1)):
            renewal.require_window(EXPIRY, now)
        for expiry, now in ((renewal.PREVIOUS_EXPIRY, old), ('2026-11-30T02:19:50Z', old),
                            (EXPIRY, old - timedelta(seconds=1)), (EXPIRY, end - timedelta(hours=1)),
                            (EXPIRY, end), (EXPIRY, end - timedelta(hours=5))):
            with self.assertRaisesRegex(renewal.planner.DevError, 'EXPIRY_OUT_OF_RANGE'):
                renewal.require_window(expiry, now)

    def test_five_exact_policies_and_unrelated_shared_entry(self):
        cloud = Cloud()
        first = next(iter(OLD))
        cloud.policies[first]['bindings'][0]['members'].append(OTHER)
        plan = execute(cloud)
        self.assertEqual(len(plan['policiesToUpdate']), 5)
        self.assertEqual(cloud.writes, [])
        result = execute(cloud, plan['planSha256'])
        self.assertEqual(result['policiesUpdated'], 5)
        self.assertEqual(cloud.writes[-1], renewal.setup.ACCOUNT_POLICY)
        self.assertTrue(all(key[0] != ('artifacts', 'repositories') for key in cloud.writes))
        entries = cloud.policies[first]['bindings']
        self.assertIn({'role': OLD[first][0][1], 'members': [OTHER], 'condition': OLD[first][0][2]}, entries)
        self.assertIn({'role': NEW[first][0][1], 'members': [renewal.setup.MEMBER], 'condition': NEW[first][0][2]}, entries)
        self.assertEqual(execute(cloud)['policiesToUpdate'], [])

    def test_retry_after_partial_write_does_not_extend_twice(self):
        cloud = Cloud()
        cloud.fail = [key for key in OLD if key[0][0] == 'storage'][0]
        plan = execute(cloud)
        with self.assertRaisesRegex(renewal.planner.DevError, 'DEV_IAM_HTTP_409'):
            execute(cloud, plan['planSha256'])
        self.assertEqual(len(cloud.writes), 2)
        cloud.fail = None
        next_plan = execute(cloud)
        self.assertEqual(len(next_plan['policiesToUpdate']), 3)
        self.assertEqual(execute(cloud, next_plan['planSha256'])['policiesUpdated'], 3)
        self.assertEqual(len(set(cloud.writes)), 5)

    def test_missing_shadow_or_stale_grants_stop_before_writing(self):
        cloud = Cloud()
        key = renewal.setup.ACCOUNT_POLICY
        bindings = cloud.policies[key]['bindings']
        bindings.append(deepcopy(bindings[-1]))
        with self.assertRaisesRegex(renewal.planner.DevError, 'EXISTING_GRANT_MISMATCH'):
            execute(cloud)
        cloud = Cloud()
        plan = execute(cloud)
        cloud.policies[key]['etag'] = 'external-etag'
        with self.assertRaisesRegex(renewal.planner.DevError, 'PLAN_CHANGED'):
            execute(cloud, plan['planSha256'])
        plan = execute(cloud)
        with self.assertRaisesRegex(renewal.planner.DevError, 'GATE_CHANGED'):
            execute(cloud, plan['planSha256'], gate=lambda _: 'unexpected')
        self.assertEqual(cloud.writes, [])


if __name__ == '__main__':
    unittest.main()
