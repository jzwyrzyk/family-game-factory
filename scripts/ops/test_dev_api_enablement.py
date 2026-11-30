import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import dev_api_enablement as api
import dev_foundation_plan as planner


NOW = datetime(2026, 11, 29, 2, 45, tzinfo=timezone.utc)
SOURCE = 'a' * 40
TARGET = planner.target(planner.PROJECT_NUMBER)
SERVICES = ['artifactregistry.googleapis.com', 'run.googleapis.com']
ACTOR = 'fixture[bot]'
ACTOR_ID = '319001'


def proposed():
    with patch.object(planner.foundation, 'inventory', return_value={'missingApis': SERVICES}):
        return planner.build_plan(TARGET, SOURCE, '712', Mock(), NOW)


def approval(plan=None):
    return {'source': SOURCE, 'planRunId': '712', 'applyRunId': '713', 'objectGeneration': '31415',
            'planSha256': planner.digest(plan if plan is not None else proposed())}


def environment():
    return {'GITHUB_ACTIONS': 'true', 'GITHUB_REPOSITORY': planner.REPOSITORY, 'GITHUB_REPOSITORY_ID': '1458033181',
            'GITHUB_REPOSITORY_OWNER_ID': '356692244', 'GITHUB_REF': 'refs/heads/main', 'GITHUB_REF_PROTECTED': 'true',
            'GITHUB_EVENT_NAME': 'workflow_dispatch', 'GITHUB_RUN_ATTEMPT': '1', 'GITHUB_WORKFLOW_REF': api.WORKFLOW,
            'DEV_API_DISPATCHER_LOGIN': ACTOR, 'DEV_API_DISPATCHER_ID': ACTOR_ID, 'GITHUB_ACTOR': ACTOR,
            'GITHUB_TRIGGERING_ACTOR': ACTOR, 'GITHUB_ACTOR_ID': ACTOR_ID, 'GITHUB_SHA': SOURCE, 'GITHUB_WORKFLOW_SHA': SOURCE,
            'DEV_API_SOURCE': SOURCE, 'DEV_API_PLAN_RUN_ID': '712', 'DEV_API_PLAN_GENERATION': '31415',
            'DEV_API_PLAN_SHA256': approval()['planSha256'], 'DEV_PROJECT_NUMBER': planner.PROJECT_NUMBER, 'GITHUB_RUN_ID': '713'}


class ExecutorTests(unittest.TestCase):
    def fake_cloud(self, plan=None):
        cloud = Mock(spec=api.Cloud)
        cloud.read.return_value = planner.canonical(plan if plan is not None else proposed())
        cloud.missing_apis.side_effect = [SERVICES, []]
        cloud.append.side_effect = ['2112', '2113']
        return cloud

    def test_only_approved_source_and_actor_can_reach_preflight(self):
        self.assertEqual(api.inputs(environment()), (TARGET, approval(), ACTOR, ACTOR_ID))
        for key, value in {
            'GITHUB_RUN_ATTEMPT':'2', 'GITHUB_EVENT_NAME':'pull_request', 'GITHUB_REF_PROTECTED':'false',
            'GITHUB_REPOSITORY_ID':'11', 'GITHUB_REF':'refs/heads/feature', 'GITHUB_WORKFLOW_REF':planner.WORKFLOW,
            'GITHUB_TRIGGERING_ACTOR':'jzwyrzyk', 'GITHUB_ACTOR_ID':'11', 'DEV_API_SOURCE':'9' * 40,
            'DEV_API_PLAN_GENERATION':'latest', 'DEV_API_PLAN_RUN_ID':'713', 'DEV_API_PLAN_SHA256':'latest',
            'DEV_PROJECT_NUMBER':'1092405124984',
        }.items():
            with self.subTest(key=key), self.assertRaises(planner.DevError):
                api.inputs({**environment(), key:value})

    def test_run_and_review_readback_are_pinned(self):
        run = {'id':712, 'path':'.github/workflows/jems-dev-foundation-plan.yml',
               'head_sha':SOURCE, 'head_branch':'main', 'event':'workflow_dispatch', 'run_attempt':1,
               'status':'completed', 'conclusion':'success', 'repository':{'id':1458033181},
               'head_repository':{'id':1458033181}, 'actor':{'login':ACTOR, 'id':int(ACTOR_ID)}}
        with patch.object(planner, 'command', return_value=json.dumps(run).encode()) as cmd:
            api.verify_planner_run(approval(), ACTOR, ACTOR_ID)
            self.assertTrue(cmd.call_args.args[0][-1].endswith('/actions/runs/712'))
        for key, value in [('run_attempt',2), ('conclusion','failure'), ('head_sha','b' * 40), ('actor',{'id':1})]:
            with self.subTest(key=key), patch.object(planner, 'command', return_value=json.dumps({**run,key:value}).encode()):
                with self.assertRaises(planner.DevError):
                    api.verify_planner_run(approval(), ACTOR, ACTOR_ID)
        review = {'state':'approved', 'user':{'id':356692244}, 'environments':[{'name':api.ENVIRONMENT}]}
        with patch.object(planner, 'command', return_value=json.dumps([review]).encode()) as cmd:
            api.verify_owner_review('713')
            self.assertTrue(cmd.call_args.args[0][-1].endswith('/actions/runs/713/approvals'))
        for change in ({'state':'rejected'}, {'user':{'id':20}}, {'environments':[{'name':'jems-dev-foundation-plan'}]}):
            with patch.object(planner, 'command', return_value=json.dumps([{**review,**change}]).encode()):
                with self.assertRaises(planner.DevError):
                    api.verify_owner_review('713')

    def test_tampered_stale_or_out_of_scope_plan_cannot_enable_anything(self):
        plan = proposed()
        fresh = NOW + timedelta(minutes=1)
        self.assertEqual(api.verify_plan(planner.canonical(plan), TARGET, approval(plan), fresh),
                         (SERVICES, NOW + timedelta(hours=1)))
        with self.assertRaisesRegex(planner.DevError, 'DIGEST_MISMATCH'):
            api.verify_plan(planner.canonical(plan), TARGET, {**approval(plan), 'planSha256':'0' * 64}, fresh)
        with self.assertRaisesRegex(planner.DevError, 'EXPIRED_OR_INVALID'):
            api.verify_plan(planner.canonical(plan), TARGET, approval(plan), NOW + timedelta(hours=1))
        cases = [
            {'target':{**TARGET, 'projectId':'family-game-factory-jzw'}},
            {'stage':'foundation'},
            {'inventorySha256':'0' * 64},
            {'pendingCommands':[['gcloud', 'projects', 'delete', planner.PROJECT]]},
            {'reviewBy':(NOW + timedelta(hours=2)).isoformat()},
        ]
        for services in (['compute.googleapis.com'], SERVICES[::-1], SERVICES + SERVICES, []):
            inventory = {'missingApis':services}
            cases.append({'inventory':inventory, 'inventorySha256':planner.digest(inventory)})
        for change in cases:
            changed = {**copy.deepcopy(plan), **change}
            cloud = self.fake_cloud(changed)
            with self.subTest(change=list(change)), self.assertRaises(planner.PlanStageFailure):
                api.apply(cloud, TARGET, approval(changed), clock=lambda:fresh, check_source=Mock())
            cloud.append.assert_not_called()
            cloud.enable.assert_not_called()

    def test_apply_reads_private_generation_then_writes_before_one_mutation(self):
        cloud = self.fake_cloud()
        guard = Mock()
        result = api.apply(cloud, TARGET, approval(), clock=lambda:NOW, check_source=guard)
        self.assertEqual(result['status'], 'API_ENABLEMENT_VERIFIED')
        self.assertEqual(result['receiptGeneration'], '2113')
        self.assertEqual(result['enabledCount'], 2)
        self.assertNotIn('pendingCommands', result)
        self.assertEqual([call[0] for call in cloud.method_calls],
                         ['verify_target', 'read', 'missing_apis', 'append', 'enable', 'missing_apis', 'append'])
        cloud.read.assert_called_once_with('foundation/712/plan.json', '31415', 64 * 1024)
        cloud.enable.assert_called_once_with(SERVICES)
        self.assertEqual([c.args[0] for c in cloud.append.call_args_list], ['started.json', 'verified.json'])
        guard.assert_called_once_with(SOURCE)

    def test_drift_or_existing_write_ahead_blocks_the_batch(self):
        for failure in ('inventory', 'source', 'marker'):
            cloud, guard = self.fake_cloud(), Mock()
            if failure == 'inventory':
                cloud.missing_apis.side_effect = [SERVICES[:1]]
            elif failure == 'source':
                guard.side_effect = planner.DevError('CURRENT_PROTECTED_MAIN_REQUIRED')
            else:
                cloud.append.side_effect = planner.PlanCommandFailure('STORAGE_HTTP_412')
            with self.subTest(failure=failure), self.assertRaises(planner.PlanStageFailure):
                api.apply(cloud, TARGET, approval(), clock=lambda:NOW, check_source=guard)
            cloud.enable.assert_not_called()
            if failure != 'marker':
                cloud.append.assert_not_called()

    def test_uncertain_enablement_remains_recorded_without_retry(self):
        for uncertain in ('enable', 'readback'):
            cloud = self.fake_cloud()
            if uncertain == 'enable':
                cloud.enable.side_effect = planner.PlanCommandFailure('COMMAND_FAILED')
            else:
                cloud.missing_apis.side_effect = [SERVICES, SERVICES]
            with self.subTest(uncertain=uncertain), self.assertRaises(planner.PlanStageFailure):
                api.apply(cloud, TARGET, approval(), clock=lambda:NOW, check_source=Mock())
            cloud.enable.assert_called_once_with(SERVICES)
            self.assertEqual([c.args[0] for c in cloud.append.call_args_list], ['started.json'])

    def test_expiry_between_receipt_and_mutation_stops_write(self):
        cloud, clock = self.fake_cloud(), Mock(side_effect=[NOW, NOW, NOW + timedelta(hours=1)])
        with self.assertRaises(planner.PlanStageFailure):
            api.apply(cloud, TARGET, approval(), clock=clock, check_source=Mock())
        cloud.enable.assert_not_called()
        self.assertEqual([c.args[0] for c in cloud.append.call_args_list], ['started.json'])

    def test_append_requires_creation_precondition_and_verified_new_generation(self):
        cloud = api.Cloud(TARGET, 'test-token')
        receipt = {'status':'API_ENABLEMENT_STARTED'}
        upload_result = {'bucket':planner.BUCKET, 'name':'api-enablement/started.json', 'generation':'333'}
        with patch.object(planner, 'storage_response',
                          side_effect=[json.dumps(upload_result).encode(), planner.canonical(receipt)]) as response:
            self.assertEqual(cloud.append('started.json', receipt), '333')
        upload, read = [call.args[1] for call in response.call_args_list]
        self.assertEqual(upload.get_method(), 'POST')
        self.assertIn('ifGenerationMatch=0', upload.full_url)
        self.assertIn('generation=333', read.full_url)
        self.assertEqual(read.get_method(), 'GET')

    def test_workflow_has_separate_owner_gate_and_preflight_before_cloud_auth(self):
        path = Path(__file__).resolve().parents[2] / '.github/workflows/jems-dev-api-enablement.yml'
        workflow = path.read_text()
        self.assertIn('environment: jems-dev-api-enablement', workflow)
        self.assertIn('github.ref_protected', workflow)
        self.assertIn('github.run_attempt == 1', workflow)
        self.assertIn(api.ACCOUNT, workflow)
        self.assertNotIn(planner.ACCOUNT, workflow)
        self.assertNotIn('pull_request:', workflow)
        self.assertLess(workflow.index('dev_api_enablement.py --preflight'), workflow.index('google-github-actions/auth@'))


if __name__ == '__main__':
    unittest.main()
