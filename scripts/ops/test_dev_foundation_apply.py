import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import dev_foundation_apply as executor
import dev_foundation_plan as planner
import test_dev_api_enablement as api_fixtures


TARGET = planner.target(planner.PROJECT_NUMBER)
NOW = datetime(2026, 11, 29, 22, tzinfo=timezone.utc)
SOURCE = '7' * 40
ROLE = {'name': executor.foundation.release_role(TARGET), 'stage': 'GA',
        'includedPermissions': sorted(executor.foundation.RELEASE_PERMISSIONS)}


def inventory():
    return {'missingApis': [], 'roles': [ROLE], 'projectPolicy': {}, 'accounts': [], 'databases': [],
            'buckets': [], 'registries': [], 'secrets': [], 'pools': []}


def proposal(observed):
    with (patch.object(executor.foundation, 'inventory', return_value=observed),
          patch.object(executor.foundation, 'validate_resource_policies')):
        return planner.build_plan(TARGET, SOURCE, '81', Mock(), NOW)


def approval(plan):
    return {'source': SOURCE, 'planRunId': '81', 'applyRunId': '82', 'objectGeneration': '120',
            'planSha256': planner.digest(plan)}


class FoundationApplyTests(unittest.TestCase):
    def test_private_plan_must_match_current_stage_scope_and_approved_release_role(self):
        plan = proposal(inventory())
        commands, expiry = executor.verify_plan(planner.canonical(plan), TARGET, approval(plan), NOW)
        creates, policies = executor.reviewed_changes(commands, TARGET)
        self.assertEqual(expiry, NOW + timedelta(hours=1))
        self.assertEqual(len(creates), 17)
        self.assertEqual(sum(map(len, policies.values())), 32)
        self.assertIn(('firestore', 'databases', 'create', '--database', '(default)', '--location', 'us-east5',
                       '--type', 'firestore-native', '--delete-protection'), creates)
        for case, check in (
            (proposal({**inventory(), 'roles': []}), 'RELEASE_ROLE_ADMIN_SETUP_REQUIRED'),
            ({**plan, 'stage': 'api-enablement'}, 'ONLY_PLAN_REQUIRED'),
            ({**plan, 'pendingCommands': [['gcloud', 'run', 'deploy']]}, 'PLAN_COMMAND_MISMATCH'),
        ):
            with self.subTest(check=check), self.assertRaisesRegex(planner.DevError, check):
                executor.verify_plan(planner.canonical(case), TARGET, approval(case), NOW)
        with self.assertRaisesRegex(planner.DevError, 'DIGEST_MISMATCH'):
            executor.verify_plan(planner.canonical(plan), TARGET, {**approval(plan), 'planSha256': '0' * 64}, NOW)
        with self.assertRaisesRegex(planner.DevError, 'PLAN_EXPIRED_OR_INVALID'):
            executor.verify_plan(planner.canonical(plan), TARGET, approval(plan), expiry)

    def test_workflow_uses_a_distinct_exact_source_operator_context(self):
        env = {k.replace('DEV_API_', 'DEV_FOUNDATION_'): v for k, v in api_fixtures.environment().items()}
        env['GITHUB_WORKFLOW_REF'] = executor.WORKFLOW
        executor.protected.inputs(env, workflow=executor.WORKFLOW, prefix=executor.PREFIX)
        for key, value in (('GITHUB_WORKFLOW_REF', executor.protected.WORKFLOW),
                           ('GITHUB_RUN_ATTEMPT', '2'), ('GITHUB_ACTOR', 'jzwyrzyk')):
            with self.subTest(key=key), self.assertRaises(planner.DevError):
                executor.protected.inputs({**env, key: value}, workflow=executor.WORKFLOW, prefix=executor.PREFIX)
        workflow = Path('.github/workflows/jems-dev-foundation-apply.yml').read_text()
        self.assertIn('    environment: ' + executor.ENVIRONMENT, workflow)
        self.assertIn('providers/' + executor.PROVIDER, workflow)
        self.assertIn('service_account: ' + executor.ACCOUNT, workflow)
        self.assertLess(workflow.index('--preflight'), workflow.index('google-github-actions/auth'))

    def test_stale_inventory_and_unverified_marker_stop_before_resource_changes(self):
        observed = inventory()
        plan = proposal(observed)
        cloud = Mock(spec=executor.Cloud)
        cloud.read.return_value = planner.canonical(plan)
        cloud.append.side_effect = planner.PlanCommandFailure('STORAGE_HTTP_412')
        role_binding = {'role': 'roles/datastore.user', 'members': [
            'serviceAccount:jems-dev-gateway@jems-jzw-dev.iam.gserviceaccount.com']}
        drift = {**observed, 'projectPolicy': {'bindings': [role_binding]}}
        for snapshot, stage in ((drift, 'foundation_plan_verification'), (observed, 'foundation_write_ahead')):
            with (self.subTest(stage=stage), patch.object(executor.foundation, 'inventory', return_value=snapshot),
                  patch.object(executor.foundation, 'validate_resource_policies')):
                with self.assertRaises(planner.PlanStageFailure) as failure:
                    executor.apply(cloud, TARGET, approval(plan), clock=lambda: NOW, check_source=Mock())
                self.assertEqual(failure.exception.stage, stage)
                cloud.create.assert_not_called()
                cloud.set_policy.assert_not_called()

    def test_end_to_end_receipt_preserves_policy_and_requires_resource_readback(self):
        observed = inventory()
        account_create = ('iam', 'service-accounts', 'create', 'jems-dev-gateway')
        policy_change = ('projects', 'add-iam-policy-binding', TARGET['projectId'],
                         '--member', 'serviceAccount:jems-dev-gateway@jems-jzw-dev.iam.gserviceaccount.com',
                         '--role', 'roles/datastore.user', '--condition=None')
        old = {'version': 3, 'etag': 'old-version',
               'bindings': [{'role': 'roles/viewer', 'members': ['user:fixture@example.invalid'],
                             'condition': {'title': 'existing', 'expression': 'true'}}]}
        state = copy.deepcopy(old)
        cloud = Mock(spec=executor.Cloud)
        cloud.append.side_effect = ['101', '102']
        cloud.get_policy.side_effect = lambda key: copy.deepcopy(state)
        cloud.run.return_value = []

        def replace(key, policy):
            self.assertEqual(policy['etag'], 'old-version')
            state.update(copy.deepcopy(policy))
            state['etag'] = 'new-version'

        cloud.set_policy.side_effect = replace
        plan = proposal(observed)
        marker = approval(plan)
        with (patch.object(executor, 'verify_plan', return_value=((account_create, policy_change), NOW + timedelta(hours=1))),
              patch.object(executor, 'operations', side_effect=((account_create, policy_change), ())),
              patch.object(executor.foundation, 'inventory', return_value=observed),
              patch.object(executor.foundation, 'validate_resource_policies') as verify):
            result = executor.apply(cloud, TARGET, marker, clock=lambda: NOW, check_source=Mock())
        self.assertEqual(result['status'], 'DEV_FOUNDATION_VERIFIED')
        self.assertEqual(result['receiptGeneration'], '102')
        self.assertEqual(result['addedGrantCount'], 1)
        self.assertEqual(state['bindings'][0], old['bindings'][0])
        self.assertTrue(verify.call_args.kwargs['complete'])
        self.assertLess([c[0] for c in cloud.mock_calls].index('append'), [c[0] for c in cloud.mock_calls].index('create'))
        self.assertEqual([c.args[0] for c in cloud.append.call_args_list], ['started.json', 'verified.json'])

    def test_configured_secret_stops_before_the_write_ahead_record(self):
        observed = {**inventory(), 'secrets': [{'name': 'projects/300049441641/secrets/jems-dev-coach-key',
                                                   'labels': {'environment': 'development'}}]}
        plan = proposal(observed)
        cloud = Mock(spec=executor.Cloud)
        cloud.read.return_value = planner.canonical(plan)
        cloud.run.return_value = [{'name': 'projects/300049441641/secrets/jems-dev-coach-key/versions/1'}]
        with (patch.object(executor.foundation, 'inventory', return_value=observed),
              patch.object(executor.foundation, 'validate_resource_policies')):
            with self.assertRaisesRegex(planner.PlanStageFailure, 'DEV_FOUNDATION_SECRET_CONTAINER_NOT_EMPTY'):
                executor.apply(cloud, TARGET, approval(plan), clock=lambda: NOW, check_source=Mock())
        cloud.append.assert_not_called()
        cloud.set_policy.assert_not_called()

    def test_policy_guard_refuses_to_write_without_concurrency_metadata(self):
        for policy, check in (({'bindings': []}, 'POLICY_ETAG_REQUIRED'),
                              ({'etag': 'older', 'bindings': [{'role': 'roles/viewer_withcond_23'}]},
                               'POLICY_VERSION_REQUIRED'),
                              ({'etag': 'older', 'version': 3, 'bindings': [{'role': 'roles/viewer_withcond_23'}]},
                               'POLICY_VERSION_REQUIRED')):
            with self.subTest(check=check), self.assertRaisesRegex(planner.DevError, check):
                executor.exact_policy(policy)

    def test_policy_reads_request_version_three_and_writes_keep_etag(self):
        policy = {'etag': 'entry-version', 'version': 3,
                  'bindings': [{'role': 'roles/viewer', 'members': ['user:fixture@example.invalid'],
                                'condition': {'title': 'existing', 'expression': 'true'}}]}
        cloud = executor.Cloud(TARGET, 'fixture-token')
        cloud.policy_request = Mock(return_value=policy)
        bucket = (('storage', 'buckets'), 'gs://' + planner.BUCKET, ())
        endpoint = 'https://storage.googleapis.com/storage/v1/b/' + planner.BUCKET + '/iam'
        self.assertEqual(cloud.get_policy(bucket), policy)
        cloud.policy_request.assert_called_once_with(endpoint + '?optionsRequestedPolicyVersion=3', 'GET')
        cloud.set_policy(bucket, policy)
        cloud.policy_request.assert_called_with(endpoint, 'PUT', policy)
        project = (('projects',), TARGET['projectId'], ())
        endpoint = 'https://cloudresourcemanager.googleapis.com/v3/projects/' + TARGET['projectNumber']
        self.assertEqual(cloud.run('projects', 'get-iam-policy', TARGET['projectId']), policy)
        cloud.policy_request.assert_called_with(endpoint + ':getIamPolicy', 'POST',
                                                {'options': {'requestedPolicyVersion': 3}})
        cloud.set_policy(project, policy)
        cloud.policy_request.assert_called_with(endpoint + ':setIamPolicy', 'POST', {'policy': policy})
        with self.assertRaisesRegex(planner.DevError, 'POLICY_TARGET_INVALID'):
            cloud.get_policy((('storage', 'buckets'), 'gs://unreviewed-production-bucket', ()))

    def test_version_zero_one_and_three_for_unconditional_policy_are_equivalent(self):
        self.assertEqual(executor.exact_policy({'etag': 'before', 'version': 3}),
                         executor.exact_policy({'etag': 'after', 'version': 1, 'bindings': []}))


if __name__ == '__main__':
    unittest.main()
