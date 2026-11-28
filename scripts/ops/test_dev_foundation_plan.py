from contextlib import redirect_stderr
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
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

    def test_private_storage_and_readback(self):
        m=p.target('300049441641');plan={'runId':'1234','operatorSource':'a'*40,'kind':'dev-foundation-proposal',
         'stage':'foundation','pendingCommands':[['private-command','adult@example.invalid']], 'reviewBy':'later'}
        calls=[];raw=None
        def run(args):
            nonlocal raw
            calls.append(args)
            if args[2:4]==['buckets','describe']:
                self.assertIn('--raw', args)
                return json.dumps({
                    'projectNumber': m['projectNumber'],
                    'location': 'US-EAST5',
                    'iamConfiguration': {
                        'uniformBucketLevelAccess': {'enabled': True},
                        'publicAccessPrevention': 'enforced',
                    },
                }).encode()
            if args[2]=='cp':
                self.assertIn('--if-generation-match=0', args)
                self.assertEqual(args[4], f'gs://{p.BUCKET}/foundation/1234/')
                self.assertEqual(Path(args[3]).name, 'plan.json')
                raw = Path(args[3]).read_bytes()
                return b''
            if args[2]=='cat':
                self.assertEqual(args[3], f'gs://{p.BUCKET}/foundation/1234/plan.json')
                return raw
            raise AssertionError(args)
        with tempfile.TemporaryDirectory() as tmp,patch.object(p,'command',side_effect=run):
            receipt=p.store_plan(m,plan,{'RUNNER_TEMP':tmp})
        self.assertNotIn('adult@example.invalid',json.dumps(receipt))
        self.assertEqual(receipt['planSha256'],p.digest(plan))
        self.assertEqual(len(calls),3)

    def test_foreign_or_public_bucket_cannot_receive_plan(self):
        for extra in [{'project_number':'1092405124984'},{'public_access_prevention':'inherited'},
                      {'uniform_bucket_level_access':False},{'location':'EU'}]:
            metadata={'project_number':'300049441641','location':'US-EAST5',
                      'uniform_bucket_level_access':True,'public_access_prevention':'enforced',**extra}
            with patch.object(p,'command',return_value=json.dumps(metadata).encode()) as command:
                with self.assertRaises(p.DevError):p.store_plan(p.target('300049441641'),{}, {})
                self.assertEqual(command.call_count,1)

    def test_upload_failure_does_not_replay(self):
        metadata={'project_number':'300049441641','location':'US-EAST5',
                  'uniform_bucket_level_access':True,'public_access_prevention':'enforced'}
        with patch.object(p,'command',side_effect=[json.dumps(metadata).encode(),p.DevError('uncertain')]) as command:
            with self.assertRaises(p.PlanStageFailure) as failure:
                p.store_plan(p.target('300049441641'), {'runId': '1234'}, {})
            self.assertEqual(failure.exception.stage, 'private_plan_upload')
            self.assertEqual(command.call_count,2)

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
             redirect_stderr(output):
            self.assertEqual(p.cli(), 2)
        self.assertEqual(run.call_args.args[0][:3], ['gcloud', 'projects', 'describe'])
        self.assertEqual(json.loads(output.getvalue()), {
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
