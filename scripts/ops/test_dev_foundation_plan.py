from contextlib import redirect_stderr
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from unittest.mock import Mock, patch
import dev_foundation_plan as p


def env():
    return {'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':p.REPOSITORY,'GITHUB_REPOSITORY_ID':'1458033181',
            'GITHUB_REPOSITORY_OWNER_ID':'356692244','GITHUB_REF':'refs/heads/main','GITHUB_REF_PROTECTED':'true',
            'GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_RUN_ATTEMPT':'1','GITHUB_WORKFLOW_REF':p.WORKFLOW,
            'GITHUB_WORKFLOW_SHA':'a'*40,'GITHUB_SHA':'a'*40,'DEV_PLAN_SOURCE':'a'*40,
            'GITHUB_ACTOR':'fixture-dev-plan[bot]','GITHUB_ACTOR_ID':'900000001',
            'GITHUB_TRIGGERING_ACTOR':'fixture-dev-plan[bot]',
            'DEV_PLAN_DISPATCHER_LOGIN':'fixture-dev-plan[bot]','DEV_PLAN_DISPATCHER_ID':'900000001',
            'DEV_PLAN_ENVIRONMENT':'jems-dev-foundation-plan','GITHUB_RUN_ID':'1234','DEV_PROJECT_NUMBER':'300049441641'}


class PlanTests(unittest.TestCase):
    def test_ref_target_and_source_boundaries(self):
        self.assertEqual(p.context(env())[0]['projectId'],p.PROJECT)
        for key,value in [('GITHUB_EVENT_NAME','pull_request'),('GITHUB_REF','refs/heads/feature'),
                          ('GITHUB_RUN_ATTEMPT','2'),('GITHUB_REF_PROTECTED','false'),
                          ('GITHUB_REPOSITORY_ID','123'),('GITHUB_WORKFLOW_SHA','b'*40),
                          ('DEV_PROJECT_NUMBER','1234567890123'),('DEV_PROJECT_NUMBER','1092405124984'),('DEV_PROJECT_NUMBER','1054529152893'),
                          ('DEV_PLAN_SOURCE','b'*40),('DEV_PLAN_ENVIRONMENT','jems-nonproduction'),
                          ('GITHUB_WORKFLOW_REF',p.WORKFLOW.replace('plan.yml','apply.yml'))]:
            with self.subTest(key=key), self.assertRaises(p.DevError): p.context({**env(),key:value})

    def test_preflight_checks_current_main_without_cloud(self):
        for current in ['a'*40,'b'*40]:
            with patch.dict(os.environ,env(),clear=True),patch.object(sys,'argv',['plan','--preflight']), \
                 patch.object(p,'command',return_value=json.dumps({'protected':True,'commit':{'sha':current}}).encode()) as run, \
                 patch.object(p,'credentials') as auth:
                if current=='a'*40:self.assertEqual(p.main(),0)
                else:
                    with self.assertRaises(p.DevError):p.main()
                auth.assert_not_called()
                self.assertEqual(run.call_count,1)
                self.assertEqual(run.call_args.args[0][0],'gh')

    def test_unapproved_dispatchers_stop_before_github_or_cloud_access(self):
        cases = [
            {'DEV_PLAN_DISPATCHER_ID': ''}, {'DEV_PLAN_DISPATCHER_LOGIN': ''},
            {'GITHUB_ACTOR': 'jzwyrzyk', 'GITHUB_ACTOR_ID': '356692244'},
            {'GITHUB_ACTOR': 'other-app[bot]'}, {'GITHUB_ACTOR_ID': '900000002'},
            {'GITHUB_TRIGGERING_ACTOR': 'jzwyrzyk'},
            {'DEV_PLAN_DISPATCHER_ID': '356692244', 'GITHUB_ACTOR_ID': '356692244'},
            {'DEV_PLAN_DISPATCHER_ID': '41898282', 'GITHUB_ACTOR_ID': '41898282'},
            {'DEV_PLAN_DISPATCHER_LOGIN': 'github-actions[bot]',
             'GITHUB_ACTOR': 'github-actions[bot]', 'GITHUB_TRIGGERING_ACTOR': 'github-actions[bot]'},
            {'DEV_PLAN_DISPATCHER_LOGIN': 'jzwyrzyk'},
            {'GITHUB_RUN_ATTEMPT': '2'},
        ]
        for changes in cases:
            with self.subTest(changes=changes), patch.dict(os.environ,{**env(),**changes},clear=True), \
                 patch.object(sys,'argv',['plan','--preflight']), patch.object(p,'command') as run, \
                 patch.object(p,'credentials') as auth:
                with self.assertRaises(p.DevError): p.main()
                run.assert_not_called()
                auth.assert_not_called()

    def test_inventory_adapter_rejects_mutating_commands(self):
        cloud=p.ReadOnlyCloud(p.target('300049441641'))
        for args in [('services','enable','run.googleapis.com'),('secrets','versions','access','1'),
                     ('projects','add-iam-policy-binding',p.PROJECT),('storage','cp','x','y'),
                     ('run','deploy','jems-dev-app'),('compute','instances','create','x')]:
            with self.subTest(args=args),self.assertRaises(p.DevError): cloud.command(args)
        for prefix in p.READ_PREFIXES:
            self.assertNotIn('--impersonate-service-account',cloud.command(prefix))
        self.assertIn('--raw', cloud.command(('storage', 'buckets', 'list')))

    def test_missing_api_plan_stops_before_resource_inventory(self):
        class Fake(p.ReadOnlyCloud):
            def __init__(self,m): super().__init__(m);self.calls=[]
            def run(self,*args):
                self.command(args);self.calls.append(args)
                if args[:2]==('projects','describe'):return {**self.manifest,'lifecycleState':'ACTIVE','labels':{'environment':'development','application':'jems'}}
                if args[:3]==('iam','service-accounts','describe'):return {'email':p.ACCOUNT,'projectId':p.PROJECT}
                if args[:4]==('iam','service-accounts','keys','list'):return []
                if args[:2]==('services','list'):return []
                raise AssertionError('Unexpected inventory or mutation: '+str(args))
        m=p.target('300049441641');cloud=Fake(m)
        proposal=p.build_plan(m,'a'*40,'1234',cloud)
        self.assertEqual(len(proposal['pendingCommands']),1)
        self.assertEqual(proposal['stage'],'api-enablement')
        self.assertFalse(proposal['applySupported'])
        self.assertIn('--impersonate-service-account',proposal['pendingCommands'][0])
        self.assertNotIn('allowedAdults',proposal['target'])
        self.assertEqual(len(cloud.calls),4)

    def test_existing_sandbox_requires_image_approval_for_public_access(self):
        target = p.target(p.PROJECT_NUMBER)
        inventory = {
            "missingApis": [],
            "registries": [{
                "name": f"projects/{p.PROJECT}/locations/{target['region']}/repositories/jems-dev-sandbox",
                "format": "DOCKER",
                "dockerConfig": {"immutableTags": True},
            }],
        }
        cloud = Mock()
        cloud.run.return_value = {"bindings": []}
        with patch.object(p.foundation, "inventory", return_value=inventory):
            proposal = p.build_plan(target, "a" * 40, "1234", cloud)
            self.assertEqual(proposal["stage"], "foundation")
            self.assertFalse(proposal["applySupported"])
            self.assertFalse(any(command[1:5] == ["artifacts", "repositories", "create", "jems-dev-sandbox"]
                                 for command in proposal["pendingCommands"]))

            cloud.run.return_value = {
                "bindings": [{"role": "roles/artifactregistry.reader", "members": ["allUsers"]}],
            }
            with self.assertRaisesRegex(p.DevError, "Public DEV data access forbidden"):
                p.build_plan(target, "a" * 40, "1234", cloud)

    def setUp(self):
        self.plan = {'runId': '1234', 'operatorSource': 'a' * 40, 'kind': 'dev-foundation-proposal',
                     'stage': 'foundation', 'pendingCommands': [['private-command']], 'reviewBy': 'later'}
        self.metadata = {'projectNumber': p.PROJECT_NUMBER, 'location': 'US-EAST5',
                         'iamConfiguration': {'uniformBucketLevelAccess': {'enabled': True},
                                              'publicAccessPrevention': 'enforced'}}
        self.created = {'bucket': p.BUCKET, 'name': 'foundation/1234/plan.json', 'generation': '7123'}

    def test_private_storage_and_readback(self):
        raw = p.canonical(self.plan)
        opener = Mock()
        opener.open.side_effect = [io.BytesIO(p.canonical(self.created)), io.BytesIO(raw)]
        with patch.object(p, 'command', side_effect=[p.canonical(self.metadata), b'fixture-token']) as cmd, \
             patch.object(p.urllib.request, 'build_opener', return_value=opener) as build:
            receipt = p.store_plan(p.target(p.PROJECT_NUMBER), self.plan)
        self.assertEqual([c.args[0] for c in cmd.call_args_list], [
            ['gcloud', 'storage', 'buckets', 'describe', 'gs://' + p.BUCKET, '--raw', '--format=json'],
            ['gcloud', 'auth', 'print-access-token', '--account=' + p.ACCOUNT, '--project=' + p.PROJECT, '--quiet']])
        self.assertIsInstance(build.call_args.args[0], p.NoRedirect)
        upload, download = [c.args[0] for c in opener.open.call_args_list]
        base, query = upload.full_url.split('?')
        self.assertEqual(base, f'https://storage.googleapis.com/upload/storage/v1/b/{p.BUCKET}/o')
        self.assertEqual(urllib.parse.parse_qs(query), {
            'uploadType': ['media'], 'name': ['foundation/1234/plan.json'],
            'ifGenerationMatch': ['0'], 'fields': ['bucket,name,generation']})
        self.assertEqual((upload.get_method(), upload.data), ('POST', raw))
        self.assertEqual(download.full_url, f'https://storage.googleapis.com/storage/v1/b/{p.BUCKET}/'
                         'o/foundation%2F1234%2Fplan.json?alt=media&generation=7123')
        self.assertEqual((download.get_method(), download.data), ('GET', None))
        for request in (upload, download):
            self.assertEqual(request.get_header('Authorization'), 'Bearer fixture-token')
        self.assertEqual(receipt['objectGeneration'], '7123')
        self.assertEqual(receipt['planSha256'], p.digest(self.plan))
        self.assertNotIn('private-command', json.dumps(receipt))
        self.assertNotIn('fixture-token', json.dumps(receipt))

    def test_foreign_or_public_bucket_cannot_receive_plan(self):
        for extra in [{'project_number':'1092405124984'},{'public_access_prevention':'inherited'},
                      {'uniform_bucket_level_access':False},{'location':'EU'}]:
            metadata={'project_number':'300049441641','location':'US-EAST5',
                      'uniform_bucket_level_access':True,'public_access_prevention':'enforced',**extra}
            with patch.object(p,'command',return_value=json.dumps(metadata).encode()) as command:
                with self.assertRaises(p.DevError): p.store_plan(p.target(p.PROJECT_NUMBER), {})
                self.assertEqual(command.call_count,1)

    def test_failed_or_uncertain_upload_never_replays_or_emits_receipt(self):
        for error in [urllib.error.HTTPError('private-url', n, 'private-error', {}, io.BytesIO(b'private-body'))
                      for n in (302, 403, 412)] + [TimeoutError('private-error')]:
            with self.subTest(error=type(error).__name__):
                opener = Mock()
                opener.open.side_effect = error
                with patch.object(p, 'command', side_effect=[p.canonical(self.metadata), b'fixture-token']), \
                     patch.object(p.urllib.request, 'build_opener', return_value=opener), \
                     self.assertRaises(p.PlanStageFailure) as failure:
                    p.store_plan(p.target(p.PROJECT_NUMBER), self.plan)
                self.assertEqual(failure.exception.stage, 'private_plan_upload')
                self.assertNotIn('private-', str(failure.exception))
                self.assertEqual(opener.open.call_count, 1)

    def test_mismatched_object_generation_or_readback_never_returns_receipt(self):
        for change, readback, stage in [
            ({'name': 'other'}, None, 'private_plan_upload'),
            ({'bucket': 'other'}, None, 'private_plan_upload'),
            ({'generation': '1&alt=media'}, None, 'private_plan_upload'),
            ({}, b'different', 'private_plan_readback'),
            ({}, p.canonical(self.plan) + b'x', 'private_plan_readback')]:
            with self.subTest(change=change, stage=stage):
                responses = [io.BytesIO(p.canonical({**self.created, **change}))]
                if readback is not None:
                    responses.append(io.BytesIO(readback))
                opener = Mock()
                opener.open.side_effect = responses
                with patch.object(p, 'command', side_effect=[p.canonical(self.metadata), b'fixture-token']), \
                     patch.object(p.urllib.request, 'build_opener', return_value=opener), \
                     self.assertRaises(p.PlanStageFailure) as failure:
                    p.store_plan(p.target(p.PROJECT_NUMBER), self.plan)
                self.assertEqual(failure.exception.stage, stage)
                self.assertEqual(opener.open.call_count, len(responses))

    def test_public_failure_reports_only_the_stage_and_error_type(self):
        output = io.StringIO()
        with patch.dict(os.environ, env(), clear=True), patch.object(sys, 'argv', ['plan']), \
             patch.object(p, 'command', return_value=json.dumps({'protected': True, 'commit': {'sha': 'a' * 40}}).encode()), \
             patch.object(p, 'credentials', side_effect=ValueError('private-plan-contents')), redirect_stderr(output):
            self.assertEqual(p.cli(), 2)
        self.assertEqual(json.loads(output.getvalue()), {
            'status': 'DEV_PLAN_FAILED', 'stage': 'planner_credentials', 'errorType': 'ValueError',
        })

    def test_inventory_command_failure_names_only_the_allowlisted_operation_and_category(self):
        main = json.dumps({'protected': True, 'commit': {'sha': 'a' * 40}}).encode()
        responses = [
            subprocess.CompletedProcess(['gh'], 0, main, b''),
            subprocess.CompletedProcess(['gcloud'], 1, b'private stdout',
                                        b'PERMISSION_DENIED: private-cloud-inventory-detail'),
        ]
        output = io.StringIO()
        with patch.dict(os.environ, env(), clear=True), patch.object(sys, 'argv', ['plan']), \
             patch.object(p, 'credentials'), patch.object(p.subprocess, 'run', side_effect=responses) as run, \
             patch.object(p, 'planner_access_diagnostic', return_value={'status': 'probe'}) as probe, \
             redirect_stderr(output):
            self.assertEqual(p.cli(), 2)
        self.assertEqual(run.call_args.args[0][:3], ['gcloud', 'projects', 'describe'])
        self.assertEqual(json.loads(output.getvalue().splitlines()[0]), {'status': 'probe'})
        probe.assert_called_once_with()
        self.assertEqual(json.loads(output.getvalue().splitlines()[1]), {
            'status': 'DEV_PLAN_FAILED', 'stage': 'gcloud_projects_describe',
            'errorType': 'PlanCommandFailure', 'check': 'PERMISSION_DENIED',
        })

    def test_inventory_guard_failure_names_the_check_without_observed_values(self):
        target = p.target(p.PROJECT_NUMBER)
        cloud = Mock()
        cloud.run.return_value = {'projectId': 'unexpected-private-project', 'lifecycleState': 'ACTIVE'}
        with self.assertRaises(p.PlanStageFailure) as failure:
            p.build_plan(target, 'a' * 40, '1234', cloud)
        self.assertEqual(failure.exception.stage, 'dev_inventory')
        self.assertEqual(failure.exception.check, 'DEV_PROJECT_IDENTITY_MISMATCH')
        self.assertEqual(cloud.run.call_count, 1)

    def test_access_probe_checks_same_planner_and_only_exact_two_permissions(self):
        opener = Mock()
        opener.open.side_effect = [io.BytesIO(json.dumps({'projectId': p.PROJECT, 'projectNumber': p.PROJECT_NUMBER}).encode()),
                                  io.BytesIO(json.dumps({'permissions': ['resourcemanager.projects.get', 'private-unrequested-permission']}).encode())]
        with patch.object(p, 'command', return_value=b'private-token') as command, \
             patch.object(p.urllib.request, 'build_opener', return_value=opener):
            result = p.planner_access_diagnostic()
        self.assertIn('--account=' + p.ACCOUNT, command.call_args.args[0])
        self.assertIn('--project=' + p.PROJECT, command.call_args.args[0])
        self.assertEqual(result['tokenExchange'], 'SUCCEEDED')
        self.assertEqual(result['projectGet'], 'SUCCEEDED')
        self.assertEqual(result['permissions'], {'resourcemanager.projects.get': 'GRANTED', 'serviceusage.services.use': 'NOT_RETURNED'})
        requests = [call.args[0] for call in opener.open.call_args_list]
        self.assertEqual([r.method for r in requests], ['GET', 'POST'])
        root = 'https://cloudresourcemanager.googleapis.com/v1/projects/' + p.PROJECT
        self.assertEqual([r.full_url for r in requests], [root, root + ':testIamPermissions'])
        self.assertEqual(json.loads(requests[1].data), {'permissions': ['resourcemanager.projects.get', 'serviceusage.services.use']})
        self.assertNotIn('private', json.dumps(result))
        self.assertIsNone(p.NoRedirect().redirect_request())

    def test_access_probe_diagnostic_denial_is_unknown_not_denied_and_never_retried(self):
        payload = {'error': {'message': 'private-token', 'details': [
            {'reason': 'USER_PROJECT_DENIED', 'metadata': {'private': 'private-token'}}, {'reason': 'private-token'}]}}
        opener = Mock()
        opener.open.side_effect = [urllib.error.HTTPError('private-url', 403, 'private-message', {}, io.BytesIO(json.dumps(payload).encode())),
                                  urllib.error.HTTPError('private-url', 403, 'private-message', {}, io.BytesIO(b'private-body'))]
        with patch.object(p, 'command', return_value=b'private-token'), \
             patch.object(p.urllib.request, 'build_opener', return_value=opener):
            result = p.planner_access_diagnostic()
        self.assertEqual(opener.open.call_count, 2)
        self.assertEqual(result['projectGetReasons'], ['USER_PROJECT_DENIED'])
        self.assertEqual(result['permissionTest'], 'HTTP_403')
        self.assertTrue(all(v == 'NOT_VERIFIED' for v in result['permissions'].values()))
        self.assertNotIn('private', json.dumps(result))

    def test_access_probe_token_failure_makes_no_resource_request(self):
        with patch.object(p, 'command', side_effect=p.PlanCommandFailure('IMPERSONATION_DENIED')), \
             patch.object(p.urllib.request, 'build_opener') as opener:
            result = p.planner_access_diagnostic()
        opener.assert_not_called()
        self.assertEqual(result['tokenExchange'], 'IMPERSONATION_DENIED')
        self.assertEqual(result['projectGet'], 'NOT_VERIFIED')

    def test_token_exchange_error_classification_never_prints_sdk_error(self):
        result = subprocess.CompletedProcess(['gcloud'], 1, b'',
            b'PERMISSION_DENIED iam.serviceAccounts.getAccessToken private-principal private-token')
        with patch.object(p.subprocess, 'run', return_value=result), \
             patch.object(p.urllib.request, 'build_opener') as opener:
            diagnostic = p.planner_access_diagnostic()
        self.assertEqual(diagnostic['tokenExchange'], 'IMPERSONATION_DENIED')
        self.assertNotIn('private', json.dumps(diagnostic))
        opener.assert_not_called()


    def test_access_probe_malformed_responses_do_not_expose_raw_values(self):
        opener = Mock()
        opener.open.side_effect = [io.BytesIO(b'private-response'), io.BytesIO(b'{"permissions": "private-value"}')]
        with patch.object(p, 'command', return_value=b'private-token'), \
             patch.object(p.urllib.request, 'build_opener', return_value=opener):
            result = p.planner_access_diagnostic()
        self.assertEqual(result['projectGet'], 'NOT_VERIFIED')
        self.assertEqual(result['permissionTest'], 'NOT_VERIFIED')
        self.assertNotIn('private', json.dumps(result))


    def test_credentials_reject_wrong_project_account_and_user_adc(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'gha-creds-abc123.json'
            m=p.target('300049441641');settings={**env(),'GITHUB_WORKSPACE':tmp,
                'GOOGLE_APPLICATION_CREDENTIALS':str(path),'CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE':str(path)}
            good={'type':'external_account','audience':'//iam.googleapis.com/projects/300049441641/locations/global/workloadIdentityPools/jems-dev-operations/providers/github-dev-foundation-plan',
                  'service_account_impersonation_url':'https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/'+p.ACCOUNT+':generateAccessToken',
                  'token_url':'https://sts.googleapis.com/v1/token','subject_token_type':'urn:ietf:params:oauth:token-type:jwt'}
            path.write_text(json.dumps(good))
            with patch.object(p,'command',return_value=(p.ACCOUNT+'\n').encode()):p.credentials(settings,m)
            for change in [{'type':'authorized_user'},{'audience':'//iam.googleapis.com/production'},
                           {'service_account_impersonation_url':'https://example.invalid/token'}]:
                path.write_text(json.dumps({**good,**change}))
                with self.assertRaises(p.DevError):p.credentials(settings,m)
            path.write_text(json.dumps(good))
            with self.assertRaises(p.DevError):p.credentials({**settings,'CLOUDSDK_AUTH_ACCESS_TOKEN':'invalid'},m)


if __name__=='__main__':unittest.main()
