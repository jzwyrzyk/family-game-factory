import base64
import copy
import io
import json
import urllib.error
import unittest
from unittest.mock import Mock, patch
import b1_github_admin_setup as s


class Fake:
    def __init__(self, apply=True):
        self.apply = apply; self.writes = []
        self.repo = None; self.environment = None; self.files = {}; self.variables = {}; self.branches = []
        self.sha = 'a' * 40; self.permissions = {'enabled': False}
        self.workflow_count = 0; self.run_count = 0
        self.workflow_permissions = {'default_workflow_permissions': 'read', 'can_approve_pull_request_reviews': False}
    def request(self, path, method='GET', body=None, missing=False):
        repo = '/repos/' + s.REPO; env = '/repos/' + s.TARGET + '/environments/' + s.ENVIRONMENT
        if method == 'GET':
            if path == repo: return copy.deepcopy(self.repo)
            if path == env: return copy.deepcopy(self.environment)
            if path == repo + '/actions/permissions': return self.permissions
            if path == repo + '/actions/permissions/workflow': return self.workflow_permissions
            if path == repo + '/actions/workflows?per_page=1': return {'total_count': self.workflow_count, 'workflows': []}
            if path == repo + '/actions/runs?per_page=1': return {'total_count': self.run_count, 'workflow_runs': []}
            if path == repo + '/git/ref/heads/main': return {'object': {'sha': self.sha}}
            if path.startswith(repo + '/contents/'):
                key = path.split('?')[0]
                return {'encoding': 'base64', 'content': base64.b64encode(self.files[key].encode()).decode()} if key in self.files else None
            if '/variables/' in path: return {'value': self.variables[path]} if path in self.variables else None
            if 'deployment-branch-policies' in path: return {'total_count': len(self.branches), 'branch_policies': copy.deepcopy(self.branches)}
            raise AssertionError(path)
        assert self.apply and s.allowed_write(method, path)
        self.writes.append((method, path, copy.deepcopy(body)))
        if path.startswith('/orgs/'):
            self.repo = {'id': 900001, 'full_name': s.REPO, 'private': True, 'default_branch': 'main', 'allow_forking': False}
            return copy.deepcopy(self.repo)
        if path == repo: self.repo.update(body)
        elif path == repo + '/actions/permissions': self.permissions = body
        elif path.endswith('/actions/permissions/workflow'): self.workflow_permissions = body
        elif '/contents/' in path:
            self.files[path] = base64.b64decode(body['content']).decode()
            self.sha = 'b' * 40
        elif path.endswith('/variables'): self.variables[path + '/' + body['name']] = body['value']
        elif path == env:
            self.environment = {'can_admins_bypass': False, 'deployment_branch_policy': s.POLICY['deployment_branch_policy'],
                                'protection_rules': [{'type': 'required_reviewers', 'prevent_self_review': True, 'reviewers': [{'type': 'User', 'reviewer': {'id': 356692244}}]}]}
        elif path.endswith('/deployment-branch-policies'): self.branches.append(body)
        else: raise AssertionError(path)
        return {}


class SetupTests(unittest.TestCase):
    def test_stages_only_exact_new_scope_and_leaves_actions_disabled(self):
        api = Fake()
        result = s.setup(api, 'reviewed fixture workflow')
        self.assertEqual(result['status'], 'staged_not_activated')
        self.assertFalse(api.permissions['enabled'])
        self.assertFalse(api.repo['allow_forking'])
        self.assertEqual(api.branches, [{'name': 'main', 'type': 'branch'}])
        self.assertTrue(api.environment['protection_rules'][0]['prevent_self_review'])
        self.assertFalse(api.environment['can_admins_bypass'])
        self.assertFalse(any('/secrets' in path for _, path, _ in api.writes))
        self.assertFalse(any('/dispatches' in path for _, path, _ in api.writes))
        self.assertEqual(api.variables['/repos/' + s.REPO + '/actions/variables/DISPATCHER_APPROVED_SHA'], result['private_entrypoint_sha'])
        previous = dict(api.files)
        s.setup(api, 'reviewed fixture workflow')
        self.assertEqual(api.files, previous)

    def test_already_safe_repository_controls_make_no_writes(self):
        api = Fake(); s.setup(api, 'fixture')
        api.writes.clear()
        s.setup(api, 'fixture')
        self.assertEqual(api.writes, [])

    def test_forking_and_workflow_controls_are_changed_only_when_needed(self):
        api = Fake(); s.setup(api, 'fixture'); api.writes.clear()
        api.repo['allow_forking'] = True
        api.workflow_permissions = {'default_workflow_permissions': 'write', 'can_approve_pull_request_reviews': True}
        s.ensure_repository_controls(api)
        self.assertEqual(len(api.writes), 2)
        self.assertFalse(api.repo['allow_forking'])
        self.assertFalse(api.workflow_permissions['can_approve_pull_request_reviews'])
        api.writes.clear(); del api.repo['allow_forking']
        with self.assertRaisesRegex(s.Stop, 'forking_state_unreadable'): s.ensure_repository_controls(api)
        self.assertEqual(api.writes, [])

    def test_rejected_forking_update_stops_without_weakening_safeguard(self):
        api = Fake(); s.setup(api, 'fixture'); api.repo['allow_forking'] = True
        original = api.request
        def reject(path, method='GET', body=None, missing=False):
            if method == 'PATCH': raise s.Stop('github_422')
            return original(path, method, body, missing)
        api.request = reject
        with self.assertRaisesRegex(s.Stop, 'github_422'): s.ensure_repository_controls(api)
        self.assertTrue(api.observed['allow_forking'])

    def test_validation_details_never_return_messages_values_or_unknown_fields(self):
        payload = {'message': 'private-token', 'errors': [
            {'field': 'allow_forking', 'code': 'invalid', 'message': 'private-token', 'value': 'private-token'},
            {'field': 'private-token', 'code': 'private-token'}, 'private-token']}
        self.assertEqual(s.sanitized_validation(io.BytesIO(json.dumps(payload).encode())),
                         [{'field': 'allow_forking', 'code': 'invalid'}])


    def test_read_only_check_and_conflicting_or_live_repo(self):
        api = Fake(False)
        self.assertEqual(s.setup(api, 'fixture')['status'], 'read_only_check')
        self.assertFalse(api.writes)
        api = Fake(); s.setup(api, 'fixture'); api.permissions['enabled'] = True
        before = len(api.writes)
        with self.assertRaisesRegex(s.Stop, 'existing_dispatcher_actions_enabled'): s.setup(api, 'fixture')
        self.assertEqual(len(api.writes), before)
        api = Fake(); api.repo = {'full_name': s.REPO, 'private': False}
        with self.assertRaisesRegex(s.Stop, 'conflicting_dispatch_repository'): s.setup(api, 'fixture')
        self.assertFalse(api.writes)

    def test_cannot_approve_merge_dispatch_touch_other_repo_or_read_key(self):
        for method, path in [('POST', '/repos/' + s.TARGET + '/actions/workflows/x/dispatches'),
                             ('PUT', '/repos/' + s.TARGET + '/pulls/235/merge'),
                             ('DELETE', '/repos/' + s.REPO),
                             ('PUT', '/repos/' + s.REPO + '/actions/secrets/RELEASE_APP_PRIVATE_KEY'),
                             ('PATCH', '/repos/family-game-factory-lab/family-game-factory-worker')]:
            self.assertFalse(s.allowed_write(method, path))

    def test_private_app_uses_console_app_id_and_public_bot_readback(self):
        api = Mock()
        api.request.return_value = {'type': 'Bot', 'id': 300}
        result = s.discover_app(api, 'private-dev-fixture', '200', '100')
        self.assertEqual(result['RELEASE_BOT_LOGIN'], 'private-dev-fixture[bot]')
        self.assertEqual(result['RELEASE_APP_ID'], '100')
        self.assertEqual(result['RELEASE_INSTALLATION_ID'], '200')
        self.assertEqual(result['RELEASE_BOT_ID'], '300')
        api.request.assert_called_once_with('/users/private-dev-fixture%5Bbot%5D')
        # No inaccessible /apps/{slug} endpoint, App JWT or key is used in setup.
        with self.assertRaisesRegex(s.Stop, 'installation_id'): s.discover_app(api, 'fixture-dev', '', '100')
        with self.assertRaisesRegex(s.Stop, 'private_app_id'): s.discover_app(api, 'fixture-dev', '200', '')
        with self.assertRaisesRegex(s.Stop, 'private_app_id'): s.discover_app(api, 'fixture-dev', '200', 'not-an-id')
        api.request.return_value = {'type': 'User', 'id': 356692244}
        with self.assertRaisesRegex(s.Stop, 'invalid_new_app_bot'): s.discover_app(api, 'fixture-dev', '200', '100')

    def test_http_denial_is_sanitized_and_never_retried(self):
        api = s.GitHub(True); api.token = 'private-token'
        api.opener.open = Mock(side_effect=urllib.error.HTTPError('https://api.github.com/private', 403, 'private-error', {}, io.BytesIO(b'private-body')))
        with self.assertRaisesRegex(s.Stop, 'github_403') as error:
            api.request('/orgs/family-game-factory-lab/repos', 'POST', {})
        self.assertNotIn('private', str(error.exception))
        self.assertIn('endpoint=POST /orgs/family-game-factory-lab/repos', str(error.exception))
        self.assertEqual(api.opener.open.call_count, 1)
        self.assertEqual(api.writes[-1]['outcome'], 'http_403')

    def test_http_204_disable_is_accepted_with_minimum_body(self):
        api = s.GitHub(True); api.token = 'private-token'
        api.opener.open = Mock(return_value=io.BytesIO(b''))
        self.assertEqual(api.request('/repos/' + s.REPO + '/actions/permissions', 'PUT', {'enabled': False}), {})
        request = api.opener.open.call_args.args[0]
        self.assertEqual(request.method, 'PUT')
        self.assertEqual(json.loads(request.data), {'enabled': False})
        self.assertEqual(api.writes[-1]['outcome'], 'response_received')
        self.assertNotIn('private-token', json.dumps(api.writes))
        self.assertIsNone(s.NoRedirect().redirect_request())

    def test_transport_failure_does_not_retry_or_claim_completion(self):
        api = s.GitHub(True); api.token = 'private-token'
        api.opener.open = Mock(side_effect=TimeoutError('private-token'))
        with self.assertRaisesRegex(s.Stop, 'github_transport_uncertain'):
            api.request('/repos/' + s.REPO + '/actions/permissions', 'PUT', {'enabled': False})
        self.assertEqual(api.opener.open.call_count, 1)
        self.assertEqual(api.writes[-1]['outcome'], 'submitted_unverified')

    def test_recovery_reads_exact_empty_repo_and_never_recreates_it(self):
        api = Fake()
        api.repo = {'id': 900001, 'full_name': s.REPO, 'private': True, 'default_branch': 'main', 'allow_forking': False}
        api.permissions = {'enabled': True, 'allowed_actions': 'all'}
        result = s.setup(api, 'fixture', expected_repository_id='900001')
        self.assertEqual(result['repository_id'], 900001)
        self.assertFalse(any(path.startswith('/orgs/') for _, path, _ in api.writes))
        disables = [body for method, path, body in api.writes if path.endswith('/actions/permissions')]
        self.assertEqual(disables, [{'enabled': False}])
        before = len(disables)
        s.setup(api, 'fixture', expected_repository_id='900001')
        self.assertEqual(sum(path.endswith('/actions/permissions') for _, path, _ in api.writes), before)

    def test_recovery_refuses_workflows_history_missing_or_different_repo(self):
        for change in ('workflows', 'runs', 'different', 'missing'):
            api = Fake()
            api.repo = {'id': 900001, 'full_name': s.REPO, 'private': True, 'default_branch': 'main', 'allow_forking': False}
            api.permissions = {'enabled': True}
            if change == 'workflows': api.workflow_count = 1
            if change == 'runs': api.run_count = 1
            if change == 'different': api.repo['id'] = 900002
            if change == 'missing': api.repo = None
            with self.subTest(change=change), self.assertRaises(s.Stop): s.setup(api, 'fixture', expected_repository_id='900001')
            self.assertFalse(api.writes)


if __name__ == '__main__': unittest.main()
