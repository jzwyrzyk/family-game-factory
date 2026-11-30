from copy import deepcopy
import json
import unittest

import dev_image_reader_cleanup as cleanup
from dev_images import image_tag


CANDIDATE = 'a' * 40
RUN = '46299810201'
PLAN_SHA = 'b' * 64
GENERATIONS = {'app': '101', 'services': '102'}
MEMBER = cleanup.setup.MEMBER
OTHER = 'serviceAccount:other@jems-jzw-dev.iam.gserviceaccount.com'


class Cloud:
    def __init__(self):
        self.data = {}
        self.policies = {}
        self.writes = []
        self.fail_write = None
        self.drift_readback = None
        manifest = {**cleanup.TARGET, 'sourceSha': CANDIDATE}
        for i, (group, components) in enumerate(cleanup.runtime.GROUPS.items(), 1):
            operation = f'00000000-0000-0000-0000-00000000000{i}'
            self.data[group] = {**manifest, 'version': 1, 'environment': 'development', 'operationId': operation,
                                'buildId': f'10000000-0000-0000-0000-00000000000{i}', 'status': 'build-verified', 'verified': True,
                                'sourceArchiveSha256': 'c' * 64, 'components': components, 'submitRunId': RUN,
                                'planSha256': PLAN_SHA, 'planRunId': '46296661523',
                                'images': {name: image_tag(manifest, name, operation).rsplit(':', 1)[0] + '@sha256:' + 'd' * 64
                                           for name in components}}
        for name in cleanup.REPOSITORIES:
            self.policies[name] = {'etag': f'initial-{name}', 'bindings': [
                {'role': cleanup.READ_ROLE, 'members': [MEMBER, OTHER]},
                {'role': 'roles/artifactregistry.writer', 'members': [MEMBER, OTHER]},
            ]}

    def verify_target(self):
        pass

    def read(self, name, generation, _limit):
        group = name.split('/')[2]
        assert name == f'runtime-images/{CANDIDATE}/{group}/verified.json'
        assert generation == GENERATIONS[group]
        return json.dumps(self.data[group]).encode()

    def get_policy(self, key):
        name = key[1]
        assert key == cleanup.REPOSITORIES[name]
        policy = deepcopy(self.policies[name])
        if name == self.drift_readback and name in self.writes:
            policy['bindings'].clear()
        return policy

    def set_policy(self, key, policy):
        name = key[1]
        assert key == cleanup.REPOSITORIES[name]
        assert policy['etag'] == self.policies[name]['etag']
        if name == self.fail_write:
            raise cleanup.planner.PlanCommandFailure('DEV_IAM_HTTP_409')
        self.policies[name] = {**deepcopy(policy), 'etag': f'updated-{name}'}
        self.writes.append(name)


def execute(cloud, approved=None):
    return cleanup.cleanup(cloud, CANDIDATE, RUN, PLAN_SHA, GENERATIONS, approved)


class DevImageReaderCleanupTests(unittest.TestCase):
    def test_exact_grants_removed_and_unrelated_members_and_roles_preserved(self):
        cloud = Cloud()
        cloud.policies['jems-dev-sandbox']['bindings'][0]['members'].remove(OTHER)
        plan = execute(cloud)
        self.assertEqual(plan['bindingsToRemove'], list(cleanup.REPOSITORIES))
        self.assertEqual(cloud.writes, [])
        result = execute(cloud, plan['planSha256'])
        self.assertEqual(result['status'], 'DEV_IMAGE_READER_CLEANUP_VERIFIED')
        self.assertEqual(result['bindingsRemoved'], 2)
        self.assertEqual(cloud.policies['jems-dev-images']['bindings'], [
            {'role': cleanup.READ_ROLE, 'members': [OTHER]},
            {'role': 'roles/artifactregistry.writer', 'members': [MEMBER, OTHER]},
        ])
        self.assertEqual(cloud.policies['jems-dev-sandbox']['bindings'], [
            {'role': 'roles/artifactregistry.writer', 'members': [MEMBER, OTHER]},
        ])

    def test_wrong_build_run_or_plan_generation_fails_before_writes(self):
        for key, wrong in (('planSha256', 'wrong'), ('submitRunId', '123'), ('planRunId', '456'),
                           ('images', {}), ('verified', False)):
            with self.subTest(key=key):
                cloud = Cloud()
                cloud.data['services'][key] = wrong
                with self.assertRaises(cleanup.planner.DevError):
                    execute(cloud)
                self.assertEqual(cloud.writes, [])

    def test_stale_plan_stops_and_retry_after_partial_removal_is_missing_only(self):
        cloud = Cloud()
        plan = execute(cloud)
        cloud.policies['jems-dev-images']['etag'] = 'new-etag'
        with self.assertRaisesRegex(cleanup.planner.DevError, 'DEV_IMAGE_CLEANUP_PLAN_CHANGED'):
            execute(cloud, plan['planSha256'])
        self.assertEqual(cloud.writes, [])
        cloud.fail_write = 'jems-dev-sandbox'
        plan = execute(cloud)
        with self.assertRaisesRegex(cleanup.planner.PlanCommandFailure, 'DEV_IAM_HTTP_409'):
            execute(cloud, plan['planSha256'])
        self.assertEqual(cloud.writes, ['jems-dev-images'])
        cloud.fail_write = None
        plan = execute(cloud)
        self.assertEqual(plan['bindingsToRemove'], ['jems-dev-sandbox'])
        self.assertEqual(execute(cloud, plan['planSha256'])['bindingsRemoved'], 1)
        self.assertEqual(execute(cloud)['bindingsToRemove'], [])

    def test_readback_drift_never_yields_success(self):
        cloud = Cloud()
        cloud.drift_readback = 'jems-dev-images'
        plan = execute(cloud)
        with self.assertRaisesRegex(cleanup.planner.DevError, 'DEV_IMAGE_CLEANUP_POLICY_READBACK_MISMATCH'):
            execute(cloud, plan['planSha256'])

    def test_repaired_services_need_an_explicit_exact_separate_run_and_plan(self):
        cloud = Cloud()
        services_run = '47300000001'
        services_plan = 'e' * 64
        cloud.data['services'].update(submitRunId=services_run, planSha256=services_plan, planRunId='47300000000')
        with self.assertRaisesRegex(cleanup.planner.DevError, 'DEV_IMAGE_CLEANUP_VERIFIED_BUILD_REQUIRED'):
            execute(cloud)
        with self.assertRaisesRegex(cleanup.planner.DevError, 'DEV_IMAGE_CLEANUP_EXACT_REPAIRED_BUILD_REQUIRED'):
            cleanup.cleanup(cloud, CANDIDATE, RUN, PLAN_SHA, GENERATIONS, None, services_run=services_run)
        plan = cleanup.cleanup(cloud, CANDIDATE, RUN, PLAN_SHA, GENERATIONS, None,
                               services_run=services_run, services_plan_sha=services_plan)
        self.assertEqual(plan['imageBuilds']['services'], {'submitRunId': services_run, 'buildPlanSha256': services_plan})
        self.assertEqual(plan['bindingsToRemove'], list(cleanup.REPOSITORIES))
        self.assertEqual(cloud.writes, [])


if __name__ == '__main__':
    unittest.main()
