import copy
import base64
from io import BytesIO
import subprocess
import tempfile
import json
import pathlib
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
import release_initiator as r


def env():
    return {'GITHUB_ACTIONS': 'true', 'GITHUB_REPOSITORY': r.DISPATCH_REPOSITORY, 'GITHUB_REPOSITORY_VISIBILITY': 'private',
            'DISPATCH_REPOSITORY_ID': '900000002', 'GITHUB_REPOSITORY_ID': '900000002', 'GITHUB_REF': 'refs/heads/main',
            'GITHUB_EVENT_NAME': 'workflow_dispatch', 'GITHUB_RUN_ATTEMPT': '1', 'GITHUB_ACTOR_ID': str(r.OWNER_ID),
            'GITHUB_TRIGGERING_ACTOR': 'jzwyrzyk', 'GITHUB_SHA': 'a' * 40, 'DISPATCHER_APPROVED_SHA': 'a' * 40,
            'GITHUB_WORKFLOW_SHA': 'a' * 40, 'GITHUB_WORKFLOW_REF': r.DISPATCH_REPOSITORY + '/.github/workflows/initiate.yml@refs/heads/main',
            'RELEASE_SOURCE': 'b' * 40, 'RELEASE_APP_ID': '100', 'RELEASE_INSTALLATION_ID': '200', 'RELEASE_BOT_ID': '300',
            'RELEASE_BOT_LOGIN': 'fixture[bot]', 'RELEASE_APP_PRIVATE_KEY': 'private-fixture-key'}


class FakeGitHub:
    def __init__(self):
        self.calls = []
        self.environment = {'can_admins_bypass': False, 'deployment_branch_policy': {'protected_branches': False, 'custom_branch_policies': True},
                            'protection_rules': [{'type': 'required_reviewers', 'prevent_self_review': True, 'reviewers': [{'type': 'User', 'reviewer': {'id': r.OWNER_ID}}]}]}
        self.dispatch_error = None
        self.token_permissions = r.PERMISSIONS
        self.installations = [{'id': 200, 'account': {'id': r.OWNER_ID}, 'repository_selection': 'selected', 'permissions': r.PERMISSIONS}]
        self.repositories = {'total_count': 1, 'repositories': [{'id': r.REPOSITORY_ID}]}
        self.bot = {'type': 'Bot', 'login': 'fixture[bot]', 'id': 300}
        self.branch = {'protected': True, 'commit': {'sha': 'b' * 40}}

    def request(self, path, token=None, method='GET', body=None):
        self.calls.append((path, token, method, body))
        if path.endswith('/dispatches'):
            if self.dispatch_error: raise self.dispatch_error
            return {'workflow_run_id': 400}
        if path.endswith('/deployment-branch-policies'): return {'total_count': 1, 'branch_policies': [{'name': 'main', 'type': 'branch'}]}
        if '/environments/' in path: return copy.deepcopy(self.environment)
        if path == '/repos/' + r.REPOSITORY: return {'id': r.REPOSITORY_ID, 'owner': {'id': r.OWNER_ID}, 'private': False}
        if path.endswith('/branches/main'): return self.branch
        if '/actions/workflows/' in path: return {'state': 'active', 'path': '.github/workflows/' + path.rsplit('/', 1)[-1]}
        if path.startswith('/users/'): return self.bot
        if path == '/app': return {'id': 100, 'slug': 'fixture', 'permissions': r.PERMISSIONS, 'events': []}
        if path.startswith('/app/installations?'): return self.installations
        if path.endswith('/access_tokens'): return {'token': 'private-fixture-token', 'permissions': self.token_permissions}
        if path.startswith('/installation/repositories'): return self.repositories
        if path == '/installation/token': return {}
        raise AssertionError(path)


class InitiatorTests(unittest.TestCase):
    def test_runtime_update_route_needs_its_own_pin_exact_envelope_and_no_mixed_operations(self):
        values = {'candidate': 'c' * 40, 'previousCandidate': 'd' * 40, 'previousManifestKind': 'initial',
                  'previousManifestGeneration': '17', 'previousManifestSha256': 'e' * 64,
                  'appImageGeneration': '18', 'serviceImageGeneration': '19'}
        settings = {**env(), 'RELEASE_OPERATION': 'update-dev-runtime',
                    'RELEASE_RUNTIME_UPDATE': json.dumps({'operation': 'prepare', 'request': values})}
        with self.assertRaisesRegex(r.Stop, 'not_installed'):
            r.intent(settings, 'b' * 40)
        settings['DEV_UPDATE_DISPATCH_APPROVED_SHA'] = settings['GITHUB_SHA']
        route, gate, inputs = r.intent(settings, 'b' * 40)
        self.assertEqual((route, gate), (r.UPDATE_WORKFLOW, r.UPDATE_ENVIRONMENT))
        self.assertEqual(json.loads(inputs['request']), values)
        self.assertEqual(inputs['operation'], 'prepare')
        for change in ({'RELEASE_PLAN_RUN_ID': '99'}, {'RELEASE_IMAGE_CANDIDATE': 'c' * 40},
                       {'RELEASE_RUNTIME_UPDATE': json.dumps({'operation': 'stage', 'request': values})},
                       {'RELEASE_RUNTIME_UPDATE': json.dumps({'operation': 'prepare', 'request': {**values, 'profile': '/tmp/a'}})}):
            with self.subTest(change=change), self.assertRaises(r.Stop):
                r.intent({**settings, **change}, 'b' * 40)

    def test_provider_fixed_dispatch_through_real_app_transport(self):
        state = env()
        packet = {"generation": "67", "sha256": "c" * 64}
        request = {"phase": "plan", "previous": None, "packet": packet, "controller": state["RELEASE_SOURCE"],
                   "operator": state["GITHUB_SHA"], "application": "e" * 40}
        state.update(RELEASE_OPERATION="activate-dev-provider", GITHUB_REPOSITORY_ID="1475811670", DISPATCH_REPOSITORY_ID="1475811670",
                     GITHUB_REPOSITORY_OWNER_ID="357047835", DEV_PROVIDER_DISPATCH_APPROVED_SHA=state["GITHUB_SHA"],
                     DEV_PROVIDER_CONTROLLER_SHA=state["RELEASE_SOURCE"], DEV_PROVIDER_PACKET_PIN="e"*40+":67:"+packet["sha256"])
        for phase in ("plan", "stage", "promote", "fund", "readback"):
            request.update(phase=phase, previous=None if phase == "plan" else {"generation": "4", "sha256": "e" * 64})
            raw=json.dumps(request, separators=(",", ":"), sort_keys=True)
            state["RELEASE_RUNTIME_UPDATE"]=raw
            api=FakeGitHub()
            result=r.initiate(api, state, signer=lambda *_: "fixture-jwt")
            dispatches=[row for row in api.calls if row[0].endswith("/dispatches")]
            self.assertEqual(len(dispatches), 1)
            self.assertEqual(dispatches[0][0], "/repos/"+r.REPOSITORY+"/actions/workflows/"+r.UPDATE_WORKFLOW+"/dispatches")
            self.assertEqual(dispatches[0][3], {"ref":"main","return_run_details":True,"inputs":{"operation":"provider-"+phase,
                "request":raw,"source":state["RELEASE_SOURCE"],"provider_request_sha256":r.hashlib.sha256(raw.encode()).hexdigest()}})
            self.assertEqual(result["installation_token"], "revoked")
            self.assertEqual(api.calls[-1][0], "/installation/token")
        for edits in ({"DEV_PROVIDER_CONTROLLER_SHA":""},{"DEV_PROVIDER_DISPATCH_APPROVED_SHA":""},{"DEV_PROVIDER_PACKET_PIN":""},
                      {"GITHUB_REPOSITORY_OWNER_ID":"9"},{"RELEASE_IMAGE_CANDIDATE":"b"*40},{"GITHUB_RUN_ATTEMPT":"2"},{"GITHUB_ACTOR_ID":"5"},
                      {"RELEASE_RUNTIME_UPDATE":json.dumps({**request,"phase":"rollback"},sort_keys=True,separators=(",",":"))},
                      {"RELEASE_RUNTIME_UPDATE":json.dumps({**request,"operator":"0"*40},sort_keys=True,separators=(",",":"))},
                      {"RELEASE_RUNTIME_UPDATE":json.dumps({**request,"command":"ignored"},sort_keys=True,separators=(",",":"))},
                      {"RELEASE_RUNTIME_UPDATE":json.dumps({**request,"phase":"plan"},sort_keys=True,separators=(",",":"))}):
            api=FakeGitHub()
            signer=Mock()
            with self.subTest(edits=edits), self.assertRaises(r.Stop):
                r.initiate(api,{**state,**edits},signer=signer)
            signer.assert_not_called()
            self.assertEqual(api.calls, [])

    @staticmethod
    def http_error(status, headers):
        return HTTPError('https://example.invalid/private-raw-url', status, 'private detail', headers,
                         BytesIO(b'private response body'))

    def test_forbidden_get_reports_fixed_endpoint_and_distinguishes_app_auth(self):
        api = r.GitHub()
        for path, token, expected in (('/repos/' + r.REPOSITORY, 'private-installation-token',
                                       ('repository', 'installation_token', 'application_access_forbidden')),
                                      ('/app', 'private-app-jwt',
                                       ('app_metadata', 'app_jwt', 'application_access_forbidden'))):
            with self.subTest(endpoint=expected[0]), patch.object(api.opener, 'open', side_effect=self.http_error(403, {
                    'X-RateLimit-Remaining': '321', 'Retry-After': 'private invalid value'})) as call:
                with self.assertRaises(r.RequestStop) as failure:
                    api.request(path, token)
                call.assert_called_once()
                detail = failure.exception.details
                self.assertEqual((detail['endpoint'], detail['auth'], detail['kind']), expected)
                self.assertEqual((detail['method'], detail['phase'], detail['status']), ('GET', 'read', 403))
                self.assertEqual(detail['rateLimit'], {'remaining': 321})
                self.assertNotIn('private', json.dumps(detail))

    def test_anonymous_request_cannot_reach_the_network(self):
        api = r.GitHub()
        with patch.object(api.opener, 'open') as opener:
            with self.assertRaisesRegex(r.Stop, 'authenticated_github_request_required'):
                api.request('/repos/' + r.REPOSITORY)
        opener.assert_not_called()

    def test_authenticated_get_reports_rate_limit_without_retry(self):
        api = r.GitHub()
        for status, headers, expected in (
            (429, {'Retry-After': '2'}, {'retryAfterSeconds': 2}),
            (403, {'X-RateLimit-Remaining': '0', 'X-RateLimit-Reset': '1003'}, {'remaining': 0, 'resetEpochSeconds': 1003}),
        ):
            with self.subTest(status=status), patch.object(api.opener, 'open', side_effect=self.http_error(status, headers)) as call:
                with self.assertRaises(r.RequestStop) as failure:
                    api.request('/repos/' + r.REPOSITORY, 'private-installation-token')
                self.assertEqual(failure.exception.details['kind'], 'rate_limit')
                self.assertEqual(failure.exception.details['rateLimit'], expected)
                self.assertEqual(failure.exception.details['status'], status)
                call.assert_called_once()

    def test_no_dispatch_or_token_request_retry_even_under_short_rate_limit(self):
        cases = [(f'/repos/{r.REPOSITORY}/actions/workflows/{r.IMAGE_WORKFLOW}/dispatches', 'POST', 'dispatch'),
                 (f'/repos/{r.REPOSITORY}/actions/workflows/{r.CREATE_WORKFLOW}/dispatches', 'POST', 'dispatch'),
                 ('/app/installations/123/access_tokens', 'POST', 'token_create'),
                 ('/installation/token', 'DELETE', 'token_revoke')]
        api = r.GitHub()
        for path, method, phase in cases:
            with self.subTest(phase=phase), patch.object(api.opener, 'open', side_effect=self.http_error(429, {'Retry-After': '1'})) as call, \
                 patch.object(r.time, 'sleep') as sleep:
                with self.assertRaises(r.RequestStop) as failure:
                    api.request(path, 'private-token', method)
                self.assertEqual((failure.exception.details['method'], failure.exception.details['phase']), (method, phase))
                call.assert_called_once()
                sleep.assert_not_called()

    def test_runtime_gate_reads_have_the_same_fixed_categories(self):
        target = '/repos/' + r.REPOSITORY
        for route, category in ((f'{target}/actions/workflows/{r.CREATE_WORKFLOW}', 'target_workflow'),
                                (f'{target}/environments/{r.CREATE_ENVIRONMENT}', 'target_environment'),
                                (f'{target}/environments/{r.CREATE_ENVIRONMENT}/deployment-branch-policies',
                                 'environment_branch_policies')):
            with self.subTest(category=category):
                self.assertEqual(r.request_details(route, 'GET'),
                                 {'endpoint': category, 'method': 'GET', 'phase': 'read', 'auth': 'installation_token'})

    def test_single_exact_dispatch_scoped_token_and_revoke(self):
        api = FakeGitHub()
        report = r.initiate(api, env(), signer=lambda *_: 'private-fixture-jwt')
        writes = [x for x in api.calls if x[2] != 'GET']
        self.assertEqual(len(writes), 3)
        self.assertEqual(writes[0][3], {'repository_ids': [r.REPOSITORY_ID], 'permissions': {'actions': 'write'}})
        self.assertEqual(writes[1][3], {'ref': 'main', 'inputs': {'source': 'b' * 40}, 'return_run_details': True})
        self.assertEqual(writes[2][0:3:2], ('/installation/token', 'DELETE'))
        self.assertNotIn('private-fixture', json.dumps(report))
        self.assertEqual(report['run_url'], f'https://github.com/{r.REPOSITORY}/actions/runs/400')
        self.assertEqual(report['execution'], 'not_claimed')

    def test_scope_and_live_gates_precede_dispatch_and_every_http_read_is_authenticated(self):
        api = FakeGitHub()
        r.initiate(api, env(), signer=lambda *_: 'private-fixture-jwt')
        prefix = f'/repos/{r.REPOSITORY}'
        self.assertEqual(api.calls[:3], [
            ('/app', 'private-fixture-jwt', 'GET', None),
            ('/app/installations?per_page=100', 'private-fixture-jwt', 'GET', None),
            ('/app/installations/200/access_tokens', 'private-fixture-jwt', 'POST',
             {'repository_ids': [r.REPOSITORY_ID], 'permissions': {'actions': 'write'}}),
        ])
        self.assertEqual([c[0] for c in api.calls[3:]], [
            '/installation/repositories?per_page=100', '/users/fixture%5Bbot%5D',
            prefix, prefix + '/branches/main', f'{prefix}/actions/workflows/{r.WORKFLOW}',
            f'{prefix}/environments/{r.ENVIRONMENT}', f'{prefix}/environments/{r.ENVIRONMENT}/deployment-branch-policies',
            f'{prefix}/actions/workflows/{r.WORKFLOW}/dispatches', '/installation/token',
        ])
        self.assertTrue(all(c[1] == 'private-fixture-token' for c in api.calls[3:]))

    def test_preflight_validates_local_context_and_operation_without_api_or_key(self):
        settings = env()
        del settings['RELEASE_APP_PRIVATE_KEY']
        for update, status, expected in (({}, 0, 'preflight_passed'),
                                         ({'GITHUB_RUN_ATTEMPT': '2'}, 1, 'first_attempt'),
                                         ({'RELEASE_OPERATION': 'prod'}, 1, 'unknown_dev_operation')):
            with self.subTest(update=update), patch.dict(r.os.environ, {**settings, **update}, clear=True), \
                 patch.object(r.sys, 'argv', ['release_initiator.py', '--preflight']), \
                 patch.object(r, 'GitHub') as client, patch('builtins.print') as report:
                self.assertEqual(r.main(), status)
                client.assert_not_called()
                self.assertIn(expected, report.call_args.args[0])

    def test_unapproved_context_stops_before_key_or_network(self):
        cases = [('GITHUB_EVENT_NAME', 'pull_request'), ('GITHUB_REF', 'refs/heads/other'), ('GITHUB_RUN_ATTEMPT', '2'),
                 ('GITHUB_REPOSITORY_VISIBILITY', 'public'), ('GITHUB_REPOSITORY_ID', '123'), ('GITHUB_ACTOR_ID', '123'),
                 ('DISPATCHER_APPROVED_SHA', 'c' * 40), ('RELEASE_SOURCE', 'main'), ('RELEASE_BOT_ID', str(r.OWNER_ID))]
        for key, value in cases:
            api, signer = FakeGitHub(), Mock()
            with self.subTest(key=key), self.assertRaises(r.Stop): r.initiate(api, {**env(), key: value}, signer)
            self.assertFalse(api.calls); signer.assert_not_called()

    def test_api_dispatch_is_explicit_source_pinned_and_checks_its_own_environment(self):
        settings = {**env(), 'RELEASE_OPERATION':'enable-dev-apis', 'DEV_API_DISPATCH_APPROVED_SHA':'a' * 40,
                    'RELEASE_PLAN_RUN_ID':'712', 'RELEASE_PLAN_GENERATION':'31415', 'RELEASE_PLAN_SHA256':'d' * 64}
        api = FakeGitHub()
        report = r.initiate(api, settings, signer=lambda *_: 'jwt')
        dispatch = [x for x in api.calls if x[0].endswith('/dispatches')]
        self.assertEqual(len(dispatch), 1)
        self.assertTrue(dispatch[0][0].endswith('/' + r.API_WORKFLOW + '/dispatches'))
        self.assertEqual(dispatch[0][3], {'ref':'main', 'return_run_details':True,
                         'inputs':{'source':'b' * 40, 'plan_run_id':'712', 'plan_generation':'31415', 'plan_sha256':'d' * 64}})
        self.assertEqual(report['workflow'], r.API_WORKFLOW)
        self.assertEqual([x[0].rsplit('/',1)[-1] for x in api.calls
                          if '/environments/' in x[0] and not x[0].endswith('/deployment-branch-policies')],
                         [r.API_ENVIRONMENT])
        for change in ({'DEV_API_DISPATCH_APPROVED_SHA':''}, {'RELEASE_OPERATION':'prod'},
                       {'RELEASE_PLAN_GENERATION':'latest'}, {'RELEASE_PLAN_SHA256':'prefix'},
                       {'RELEASE_OPERATION':'plan'}):
            rejected, signer = FakeGitHub(), Mock()
            with self.subTest(change=change), self.assertRaises(r.Stop):
                r.initiate(rejected, {**settings,**change}, signer)
            self.assertFalse(rejected.calls)
            signer.assert_not_called()

    def test_dev_image_dispatch_requires_an_installed_pin_and_exact_plan(self):
        settings = {**env(), 'RELEASE_OPERATION': 'build-dev-images', 'DEV_IMAGE_DISPATCH_APPROVED_SHA': 'a' * 40,
                    'RELEASE_IMAGE_CANDIDATE': 'e' * 40, 'RELEASE_PLAN_RUN_ID': '712', 'RELEASE_PLAN_SHA256': 'd' * 64}
        api = FakeGitHub()
        r.initiate(api, settings, signer=lambda *_: 'jwt')
        dispatch, = [entry for entry in api.calls if entry[0].endswith('/dispatches')]
        self.assertTrue(dispatch[0].endswith('/' + r.IMAGE_WORKFLOW + '/dispatches'))
        self.assertEqual(dispatch[3]['inputs'], {'source': 'b' * 40, 'operation': 'build', 'candidate': 'e' * 40,
                                                 'plan_run_id': '712', 'plan_sha256': 'd' * 64})
        for change in ({'DEV_IMAGE_DISPATCH_APPROVED_SHA': ''}, {'RELEASE_IMAGE_CANDIDATE': 'main'},
                       {'RELEASE_PLAN_GENERATION': '3'}, {'RELEASE_OPERATION': 'plan'}):
            rejected = FakeGitHub()
            with self.subTest(change=change), self.assertRaises(r.Stop):
                r.initiate(rejected, {**settings, **change})
            self.assertFalse(rejected.calls)

    def test_initial_runtime_dispatch_requires_an_exact_manifest_and_both_image_receipts(self):
        settings = {**env(), 'RELEASE_OPERATION': 'create-dev-runtime', 'DEV_CREATE_DISPATCH_APPROVED_SHA': 'a' * 40,
                    'RELEASE_IMAGE_CANDIDATE': 'e' * 40, 'RELEASE_PLAN_GENERATION': '24', 'RELEASE_PLAN_SHA256': 'd' * 64,
                    'RELEASE_APP_IMAGE_GENERATION': '25', 'RELEASE_SERVICE_IMAGE_GENERATION': '26'}
        api = FakeGitHub()
        r.initiate(api, settings, signer=lambda *_: 'jwt')
        dispatch, = [entry for entry in api.calls if entry[0].endswith('/dispatches')]
        self.assertTrue(dispatch[0].endswith('/' + r.CREATE_WORKFLOW + '/dispatches'))
        self.assertEqual(dispatch[3]['inputs'], {'source': 'b' * 40, 'candidate': 'e' * 40,
            'manifest_generation': '24', 'manifest_sha256': 'd' * 64, 'app_image_generation': '25',
            'service_image_generation': '26'})
        environment_path = f'/repos/{r.REPOSITORY}/environments/{r.CREATE_ENVIRONMENT}'
        for path in (environment_path, environment_path + '/deployment-branch-policies'):
            self.assertLess(api.calls.index((path, 'private-fixture-token', 'GET', None)), api.calls.index(dispatch))
        self.assertEqual(api.calls[-1][:3], ('/installation/token', 'private-fixture-token', 'DELETE'))
        for change in ({'DEV_CREATE_DISPATCH_APPROVED_SHA': ''}, {'RELEASE_APP_IMAGE_GENERATION': 'latest'},
                       {'RELEASE_PLAN_RUN_ID': '123'}, {'RELEASE_OPERATION': 'plan'},
                       {'RELEASE_IMAGE_SERVICES_RETRY': '{}'}):
            rejected = FakeGitHub()
            with self.subTest(change=change), self.assertRaises(r.Stop):
                r.initiate(rejected, {**settings, **change})
            self.assertFalse(rejected.calls)

    def test_services_retry_uses_the_same_protected_dispatch_route(self):
        settings = {**env(), 'RELEASE_OPERATION': 'build-dev-images', 'DEV_IMAGE_DISPATCH_APPROVED_SHA': 'a' * 40,
                    'RELEASE_IMAGE_CANDIDATE': 'e' * 40, 'RELEASE_PLAN_RUN_ID': '712', 'RELEASE_PLAN_SHA256': 'd' * 64}
        retry = {'runId': '95', 'planRunId': '94', 'operatorSource': 'c' * 40, 'planSha256': 'c' * 64,
                 'appSubmittedGeneration': '9888', 'servicesSubmittedGeneration': '9889',
                 'servicesBuildId': 'aaaaaaaa-aabb-ccdd-eeff-bbbbbbbbbbbb'}
        route, gate, inputs = r.intent({**settings, 'RELEASE_IMAGE_SERVICES_RETRY': json.dumps(retry)}, 'b' * 40)
        self.assertEqual((route, gate), (r.IMAGE_WORKFLOW, r.IMAGE_ENVIRONMENT))
        self.assertEqual(json.loads(inputs['services_retry']), retry)
        for invalid in ({**retry, 'planRunId': '712'}, {**retry, 'extra': 'fixture'},
                        {**retry, 'servicesSubmittedGeneration': 'latest'}):
            with self.subTest(invalid=invalid), self.assertRaises(r.Stop):
                r.intent({**settings, 'RELEASE_IMAGE_SERVICES_RETRY': json.dumps(invalid)}, 'b' * 40)

    def test_approval_safeguard_changes_block_dispatch_and_revoke_token(self):
        for change in ('bypass', 'self_review', 'reviewer'):
            api, signer = FakeGitHub(), Mock(return_value='private-fixture-jwt')
            if change == 'bypass': api.environment['can_admins_bypass'] = True
            if change == 'self_review': api.environment['protection_rules'][0]['prevent_self_review'] = False
            if change == 'reviewer': api.environment['protection_rules'][0]['reviewers'][0]['reviewer']['id'] = 300
            with self.assertRaises(r.Stop): r.initiate(api, env(), signer)
            self.assertFalse(any(path.endswith('/dispatches') for path, *_ in api.calls))
            self.assertEqual(api.calls[-1][:3], ('/installation/token', 'private-fixture-token', 'DELETE'))

    def test_wrong_scope_bot_or_live_source_revoke_token_without_dispatch(self):
        changes = (
            ('repositories', {'total_count': 1, 'repositories': [{'id': 123}]}, 'repository_mismatch'),
            ('bot', {'type': 'Bot', 'login': 'other[bot]', 'id': 300}, 'bot_identity'),
            ('branch', {'protected': True, 'commit': {'sha': 'c' * 40}}, 'current_protected_main'),
        )
        for property_name, value, expected in changes:
            api = FakeGitHub()
            setattr(api, property_name, value)
            with self.subTest(property=property_name), self.assertRaisesRegex(r.Stop, expected):
                r.initiate(api, env(), signer=lambda *_: 'private-fixture-jwt')
            self.assertFalse(any(path.endswith('/dispatches') for path, *_ in api.calls))
            self.assertEqual(api.calls[-1][:3], ('/installation/token', 'private-fixture-token', 'DELETE'))
            if property_name == 'repositories':
                self.assertFalse(any(path.startswith('/users/') for path, *_ in api.calls))

    def test_foundation_dispatch_requires_its_own_installation_pin_and_gate(self):
        settings = {**env(), 'RELEASE_OPERATION':'apply-dev-foundation', 'DEV_API_DISPATCH_APPROVED_SHA':'a' * 40,
                    'RELEASE_PLAN_RUN_ID':'712', 'RELEASE_PLAN_GENERATION':'31415', 'RELEASE_PLAN_SHA256':'d' * 64}
        api, signer = FakeGitHub(), Mock(return_value='jwt')
        with self.assertRaisesRegex(r.Stop, 'dev_foundation_dispatch_not_installed'):
            r.initiate(api, settings, signer)
        self.assertFalse(api.calls)
        signer.assert_not_called()
        report = r.initiate(api, {**settings, 'DEV_FOUNDATION_DISPATCH_APPROVED_SHA':'a' * 40}, signer)
        self.assertEqual(report['workflow'], r.FOUNDATION_WORKFLOW)
        self.assertEqual([x[0].rsplit('/',1)[-1] for x in api.calls
                          if '/environments/' in x[0] and not x[0].endswith('/deployment-branch-policies')],
                         [r.FOUNDATION_ENVIRONMENT])

    def test_uncertain_dispatch_is_not_retried_and_token_revoked(self):
        api = FakeGitHub(); api.dispatch_error = r.Stop('response_uncertain')
        with self.assertRaisesRegex(r.Stop, 'response_uncertain'): r.initiate(api, env(), lambda *_: 'jwt')
        self.assertEqual(sum(path.endswith('/dispatches') for path, *_ in api.calls), 1)
        self.assertEqual(api.calls[-1][0], '/installation/token')

    def test_excess_token_permissions_revoke_without_dispatch(self):
        api = FakeGitHub(); api.token_permissions = {**r.PERMISSIONS, 'contents': 'write'}
        with self.assertRaisesRegex(r.Stop, 'permission_mismatch'): r.initiate(api, env(), lambda *_: 'jwt')
        self.assertFalse(any(path.endswith('/dispatches') for path, *_ in api.calls))
        self.assertEqual(api.calls[-1][0], '/installation/token')

    def test_extra_installation_refused_before_token(self):
        api = FakeGitHub(); api.installations *= 2
        with self.assertRaisesRegex(r.Stop, 'single_installation'): r.initiate(api, env(), lambda *_: 'jwt')
        self.assertFalse(any(method == 'POST' for _, _, method, _ in api.calls))

    def test_transport_cannot_approve_or_modify_repository(self):
        api = r.GitHub(); api.opener.open = Mock()
        for path, method in [('/repos/x/y/environments/prod', 'PUT'), ('/repos/x/y/actions/runs/1/pending_deployments', 'POST'), ('/repos/x/y', 'DELETE')]:
            with self.assertRaises(r.Stop): api.request(path, 'token', method, {})
        api.opener.open.assert_not_called()
        self.assertIsNone(r.NoRedirect().redirect_request())

    def test_jwt_signature_and_short_lifetime_with_synthetic_key(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            key, public, signature = root / 'fixture.pem', root / 'public.pem', root / 'signature'
            subprocess.run(['openssl', 'genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048', '-out', str(key)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            token = r.jwt('100', key.read_text())
            header, payload, encoded_signature = token.split('.')
            decode = lambda value: base64.urlsafe_b64decode(value + '=' * (-len(value) % 4))
            self.assertEqual(json.loads(decode(header))['alg'], 'RS256')
            claims = json.loads(decode(payload))
            self.assertEqual(claims['iss'], '100')
            self.assertLessEqual(claims['exp'] - claims['iat'], 360)
            signature.write_bytes(decode(encoded_signature))
            subprocess.run(['openssl', 'pkey', '-in', str(key), '-pubout', '-out', str(public)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            result = subprocess.run(['openssl', 'dgst', '-sha256', '-verify', str(public), '-signature', str(signature)], input=(header + '.' + payload).encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.assertEqual(result.returncode, 0)

    def test_template_has_no_checkout_schedule_artifacts_or_cloud_permission(self):
        path = pathlib.Path(__file__).resolve().parents[2] / 'ops/release-initiation/dev-initiate.yml.template'
        s = path.read_text()
        for forbidden in ('uses:', 'pull_request:', 'schedule:', 'id-token:', 'contents: write', 'upload-artifact', 'actions/cache'):
            self.assertNotIn(forbidden, s)
        self.assertIn('permissions: {}', s)
        self.assertIn('timeout-minutes: 3', s)
        self.assertEqual(s.count('secrets.RELEASE_APP_PRIVATE_KEY'), 1)
        self.assertIn('hashlib.sha256(data).hexdigest() != expected', s)


if __name__ == '__main__': unittest.main()
