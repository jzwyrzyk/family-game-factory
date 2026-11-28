import contextlib
import copy
import io
import json
import pathlib
import unittest
from unittest.mock import Mock, call, patch
import urllib.error
import b1_admin_bootstrap as b


class FakeCloud:
    def __init__(self, apply=True):
        self.apply, self.changes = apply, []
        self.project = {'projectId': b.PROJECT, 'name': 'projects/' + b.NUMBER, 'state': 'ACTIVE', 'etag': 'project-etag', 'labels': {'keep': 'original'}}
        self.services = {api: 'DISABLED' for api in b.APIS}
        self.objects = {}
        self.project_policy = {'etag': 'iam-etag', 'version': 1, 'bindings': [{'role': 'roles/owner', 'members': ['user:existing@example.invalid']}]}
        self.bucket_policy = {'etag': 'bucket-etag', 'version': 1, 'bindings': []}
        self.account_policy = {'etag': 'account-etag', 'bindings': []}

    def operation(self, *args):
        pass

    def request(self, host, path, method='GET', body=None, query=None, missing=False, read_policy=False):
        if method == 'GET':
            if path == '/v3/projects/' + b.NUMBER: return copy.deepcopy(self.project)
            if path.startswith('/v1/projects/' + b.NUMBER + '/services/'):
                return {'state': self.services[path.split('/')[-1]]}
            if path.endswith('/keys'): return {'keys': []}
            if path.endswith('/providers'):
                return {'workloadIdentityPoolProviders': [v for k, v in self.objects.items() if '/providers/' in k]}
            if path.endswith('/iam'): return copy.deepcopy(self.bucket_policy)
            if path in self.objects: return copy.deepcopy(self.objects[path])
            if missing: return None
            raise AssertionError(path)
        if read_policy:
            return copy.deepcopy(self.project_policy if host == 'cloudresourcemanager' else self.account_policy)
        assert self.apply and (host, method, path) in b.write_targets()
        self.changes.append((host, method, path, copy.deepcopy(body)))
        if path.endswith(':enable'):
            self.services[path.split('/')[-1].split(':')[0]] = 'ENABLED'
        elif method == 'PATCH': self.project['labels'] = body['labels']
        elif path.endswith('/roles'): self.objects['/v1/' + b.ROLE] = body['role']
        elif path.endswith('/serviceAccounts'): self.objects[f'/v1/projects/{b.PROJECT}/serviceAccounts/{b.EMAIL}'] = {'email': b.EMAIL}
        elif path.endswith(':setIamPolicy'):
            if host == 'cloudresourcemanager': self.project_policy = body['policy']
            else: self.account_policy = body['policy']
        elif path == '/storage/v1/b': self.objects['/storage/v1/b/' + b.BUCKET] = {**body, 'projectNumber': b.NUMBER}
        elif path.endswith('/iam'): self.bucket_policy = body
        elif path.endswith('/workloadIdentityPools'): self.objects['/v1/' + b.POOL] = {'state': 'ACTIVE'}
        elif path.endswith('/providers'): self.objects['/v1/' + b.PROVIDER] = {**body, 'name': b.PROVIDER, 'state': 'ACTIVE'}
        else: raise AssertionError(path)
        return {}


class BootstrapTests(unittest.TestCase):
    def test_apply_then_readback_and_second_apply_write_nothing(self):
        c = FakeCloud()
        condition = b.bot_condition('fixture-dev[bot]', '900000001')
        b.execute(c, condition)
        writes = len(c.changes)
        self.assertGreater(writes, 10)
        self.assertFalse(b.execute(c, condition)['pending_or_applied'])
        self.assertEqual(len(c.changes), writes)
        self.assertEqual(c.project['labels']['keep'], 'original')
        self.assertEqual(c.project_policy['bindings'][0]['members'], ['user:existing@example.invalid'])
        self.assertTrue(all(x['condition']['expression'] == b.CONDITION for x in c.bucket_policy['bindings']))

    def test_bootstrap_installs_only_the_repository_id_qualified_subject(self):
        expected = ('principal://iam.googleapis.com/projects/300049441641/locations/global/'
                    'workloadIdentityPools/jems-dev-operations/subject/'
                    'repo:jzwyrzyk@356692244/family-game-factory@1458033181:environment:jems-dev-foundation-plan')
        c = FakeCloud()
        condition = b.bot_condition('fixture-dev[bot]', '900000001')
        b.execute(c, condition)
        self.assertEqual(c.account_policy['bindings'], [{'role': 'roles/iam.workloadIdentityUser', 'members': [expected]}])
        c.account_policy['bindings'][0]['members'] = [b.LEGACY_SUBJECT]
        c.changes.clear()
        with self.assertRaisesRegex(b.Stop, 'unexpected_planner_impersonation_grant'):
            b.execute(c, condition)
        self.assertFalse(c.changes)

    def test_subject_only_cli_preserves_policy_and_verifies_the_result(self):
        old = ('principal://iam.googleapis.com/projects/300049441641/locations/global/'
               'workloadIdentityPools/jems-dev-operations/subject/'
               'repo:jzwyrzyk/family-game-factory:environment:jems-dev-foundation-plan')
        keep = 'user:existing@example.invalid'
        prior = {'version': 3, 'etag': 'original', 'auditConfigs': [{'service': 'allServices'}], 'bindings': [
            {'role': b.FEDERATION_ROLE, 'members': [old, keep]},
            {'role': b.FEDERATION_ROLE, 'members': [old], 'condition': {'expression': 'false', 'title': 'other'}},
            {'role': 'roles/viewer', 'members': [keep]}]}
        expected = copy.deepcopy(prior)
        expected['bindings'][0]['members'][0] = b.SUBJECT
        observed = copy.deepcopy(expected)
        observed['etag'] = 'new'
        observed['bindings'][0]['members'].reverse()
        observed['bindings'].reverse()
        c = Mock(apply=True, changes=[], evidence={})
        c.request.side_effect = [copy.deepcopy(prior), {}, observed]
        with patch.object(b, 'Cloud', return_value=c), patch.object(b.subprocess, 'run', return_value=Mock(stdout='fixture')), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(b.main(['--replace-planner-subject', '--apply']), 0)
        read = call('iam', b.ACCOUNT_PATH + ':getIamPolicy', 'POST', None, {'options.requestedPolicyVersion': 3}, read_policy=True)
        self.assertEqual(c.request.call_args_list, [read, call('iam', b.ACCOUNT_PATH + ':setIamPolicy', 'POST', {'policy': expected}), read])
        self.assertEqual(json.loads(output.getvalue())['status'], 'replacement_verified')
        self.assertNotIn(keep, output.getvalue())

    def test_subject_only_preview_and_already_correct_policy_write_nothing(self):
        c = FakeCloud(False)
        c.account_policy['bindings'] = [{'role': b.FEDERATION_ROLE, 'members': [b.LEGACY_SUBJECT]}]
        self.assertEqual(b.replace_planner_subject(c)['status'], 'replacement_prepared')
        self.assertEqual(c.account_policy['bindings'][0]['members'], [b.LEGACY_SUBJECT])
        c.apply = True
        c.account_policy['bindings'][0]['members'] = [b.SUBJECT]
        self.assertEqual(b.replace_planner_subject(c)['status'], 'correct_subject_already_present')
        self.assertFalse(c.changes)

    def test_subject_only_refuses_missing_ambiguous_or_conditional_only_grants(self):
        legacy = {'role': b.FEDERATION_ROLE, 'members': [b.LEGACY_SUBJECT]}
        for etag, bindings in [
            ('', [legacy]), ('etag', []), ('etag', [legacy, legacy]),
            ('etag', [{**legacy, 'role': 'roles/viewer'}]),
            ('etag', [{**legacy, 'members': [b.LEGACY_SUBJECT, b.SUBJECT]}]),
            ('etag', [{**legacy, 'condition': {'title': 'keep', 'expression': 'false'}}])]:
            with self.subTest(etag=etag, bindings=bindings):
                c = FakeCloud()
                c.account_policy = {'etag': etag, 'bindings': bindings}
                with self.assertRaises(b.Stop):
                    b.replace_planner_subject(c)
                self.assertFalse(c.changes)

    def test_subject_only_stops_on_conflict_or_changed_readback(self):
        prior = {'etag': 'old', 'bindings': [{'role': b.FEDERATION_ROLE, 'members': [b.LEGACY_SUBJECT]}]}
        changed = {'etag': 'new', 'bindings': [{'role': b.FEDERATION_ROLE, 'members': [b.SUBJECT, 'user:other@example.invalid']}]}
        for responses, reason in [([b.Stop('http_409')], 'http_409'), ([{}, changed], 'readback_mismatch')]:
            with self.subTest(reason=reason):
                c = Mock(apply=True)
                c.request.side_effect = [copy.deepcopy(prior), *responses]
                with self.assertRaisesRegex(b.Stop, reason):
                    b.replace_planner_subject(c)
                self.assertEqual(c.request.call_count, 1 + len(responses))

    def test_bucket_rejection_resume_preserves_completed_setup_and_exact_policy(self):
        c = FakeCloud()
        c.bucket_policy = {'etag': 'fresh-bucket-etag', 'version': 1, 'kind': 'storage#policy',
                           'bindings': [{'role': 'roles/storage.legacyBucketOwner', 'members': ['projectOwner:' + b.PROJECT]}]}
        original = c.request
        def reject_bucket(host, path, method='GET', body=None, query=None, missing=False, read_policy=False):
            if host == 'storage' and method == 'PUT': raise b.Stop('http_400')
            return original(host, path, method, body, query, missing, read_policy)
        condition = b.bot_condition('fixture-dev[bot]', '900000001')
        c.request = reject_bucket
        with self.assertRaisesRegex(b.Stop, 'http_400'): b.execute(c, condition)
        self.assertNotIn('/v1/' + b.POOL, c.objects)
        before = len(c.changes)
        c.request = original
        b.execute(c, condition)
        remaining = c.changes[before:]
        self.assertEqual(len(remaining), 4)
        self.assertEqual(remaining[0][:3], ('storage', 'PUT', '/storage/v1/b/' + b.BUCKET + '/iam'))
        policy = remaining[0][3]
        self.assertEqual(policy['version'], 3)
        self.assertEqual(policy['etag'], 'fresh-bucket-etag')
        self.assertEqual(policy['bindings'][0]['members'], ['projectOwner:' + b.PROJECT])
        for binding in policy['bindings'][1:]:
            self.assertEqual(binding['members'], [b.MEMBER])
            self.assertEqual(binding['condition']['expression'], b.CONDITION)
        self.assertEqual(c.evidence['bucket_policy_request']['planner_bindings'], 2)
        self.assertFalse(b.execute(c, condition)['pending_or_applied'])

    def test_http_error_keeps_only_sanitized_diagnostic_categories(self):
        c = b.Cloud('secret-token', True)
        payload = {'error': {'status': 'INVALID_ARGUMENT', 'message': 'Service account private@example.invalid does not exist. secret-token',
                            'errors': [{'reason': 'badRequest', 'message': 'private-message', 'location': 'private-location'}]}}
        c.opener.open = Mock(side_effect=urllib.error.HTTPError('private-url', 400, 'private-status', {}, io.BytesIO(json.dumps(payload).encode())))
        with self.assertRaisesRegex(b.Stop, 'http_400'):
            c.request('storage', '/storage/v1/b/' + b.BUCKET + '/iam', 'PUT', {'version': 3})
        diagnostic = c.evidence['last_http_error']
        self.assertEqual(diagnostic['categories'], ['service_account_not_visible'])
        self.assertEqual(diagnostic['api_status'], 'INVALID_ARGUMENT')
        self.assertEqual(diagnostic['reasons'], ['badRequest'])
        self.assertEqual(c.opener.open.call_count, 1)
        self.assertNotIn('private', json.dumps(c.evidence))
        self.assertNotIn('secret-token', json.dumps(c.evidence))


    def test_no_bot_means_no_provider_or_impersonation(self):
        c = FakeCloud()
        result = b.execute(c)
        self.assertEqual(result['federation'], 'deferred_until_actual_app_bot_identity')
        self.assertNotIn('/v1/' + b.PROVIDER, c.objects)
        self.assertFalse(c.account_policy['bindings'])
        self.assertFalse(b.execute(c)['pending_or_applied'])

    def test_read_only_never_mutates(self):
        c = FakeCloud(False)
        b.execute(c, b.bot_condition('fixture-dev[bot]', '900000001'))
        self.assertFalse(c.changes)

    def test_conflicting_state_stops_without_repair(self):
        c = FakeCloud()
        c.project['labels']['environment'] = 'production'
        with self.assertRaisesRegex(b.Stop, 'conflicting_project_label'): b.execute(c)
        self.assertFalse(any(method == 'PATCH' for host, method, path, body in c.changes))
        c = FakeCloud()
        c.objects['/v1/' + b.ROLE] = {'stage': 'GA', 'includedPermissions': ['secretmanager.versions.access']}
        with self.assertRaisesRegex(b.Stop, 'conflicting_planner_role'): b.execute(c)
        self.assertFalse(any(path.endswith('/roles') for host, method, path, body in c.changes))

    def test_wrong_project_and_bad_bot_stop(self):
        c = FakeCloud(); c.project['projectId'] = 'production'
        with self.assertRaisesRegex(b.Stop, 'wrong_dev_target'): b.execute(c)
        self.assertFalse(c.changes)
        for login, identifier in [('jzwyrzyk', '356692244'), ('github-actions[bot]', '41898282'), ('x[bot]', "1' || true")]:
            with self.assertRaises(b.Stop): b.bot_condition(login, identifier)

    def test_manifest_matches_approved_permissions(self):
        path = pathlib.Path(__file__).resolve().parents[2] / 'ops/dev-foundation-planner-role.json'
        self.assertEqual(set(b.PERMISSIONS), set(json.loads(path.read_text())['includedPermissions']))
        self.assertEqual(len(b.PERMISSIONS), 21)

    def test_transport_refuses_other_writes_and_never_retries_timeout(self):
        c = b.Cloud('secret-token', True)
        c.opener.open = Mock(side_effect=TimeoutError('secret-token'))
        with self.assertRaisesRegex(b.Stop, 'write_outside_approved_targets'):
            c.request('storage', '/storage/v1/b/production', 'DELETE')
        c.opener.open.assert_not_called()
        with self.assertRaisesRegex(b.Stop, 'transport_or_response_error'):
            c.request('serviceusage', f'/v1/projects/{b.NUMBER}/services/{b.APIS[0]}:enable', 'POST', {})
        self.assertEqual(c.opener.open.call_count, 1)
        self.assertEqual(c.changes[-1]['outcome'], 'submitted_unverified')
        self.assertNotIn('secret-token', json.dumps(c.changes))


if __name__ == '__main__': unittest.main()
