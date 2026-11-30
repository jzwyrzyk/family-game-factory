import io
import json
import unittest
import urllib.error
from unittest.mock import Mock, patch

import b1_readonly_inventory as p


class InventoryTests(unittest.TestCase):
    def test_transport_methods_and_targets(self):
        reader = p.Reader('private-token')
        seen = []
        def open_request(req, timeout):
            seen.append(req)
            return io.BytesIO(b'{}')
        reader.opener.open = open_request
        result = p.inventory(reader)
        self.assertGreater(len(seen), 18)
        for req in seen:
            self.assertIn(req.type, ('https',))
            if req.method == 'POST':
                self.assertIn(':getIamPolicy', req.full_url)
                self.assertEqual(json.loads(req.data), {'options': {'requestedPolicyVersion': 3}} if 'cloudresourcemanager.googleapis.com' in req.full_url else {})
            else:
                self.assertEqual(req.method, 'GET')
                self.assertIsNone(req.data)
        self.assertNotIn('private-token', json.dumps(result))
        for host, path, policy in [('attacker', '/v1/x', False), ('iam', '/v1/foo', True),
                                   ('cloudresourcemanager', '/v3/projects/300049441641:setIamPolicy', True)]:
            with self.assertRaises(ValueError):
                reader.get(host, path, policy=policy)
        self.assertIsNone(p.NoRedirect().redirect_request(None, None, 302, '', {}, 'https://evil.invalid'))

    def test_errors_do_not_disclose_body_or_equate_denial_to_absence(self):
        reader = p.Reader('private-token')
        for status in (403, 404, 429, 500):
            reader.opener.open = Mock(side_effect=urllib.error.HTTPError('https://private.invalid', status, 'private-error', {}, io.BytesIO(b'secret-body')))
            result = reader.get('iam', '/v1/read')
            self.assertEqual(result['status'], 'not_found' if status == 404 else 'unreadable')
            self.assertNotIn('private', json.dumps(result))
            self.assertNotIn('secret', json.dumps(result))

    def test_pagination_completion_and_failure(self):
        reader = p.Reader('token')
        reader.get = Mock(side_effect=[{'status': 'read', 'data': {'items': [1], 'nextPageToken': 'private-page'}},
                                       {'status': 'read', 'data': {'items': [2]}}])
        self.assertEqual(reader.listing('iam', '/v1/read', 'items')['data'], [1, 2])
        reader.get = Mock(side_effect=[{'status': 'read', 'data': {'items': [1], 'nextPageToken': 'private-page'}},
                                       {'status': 'unreadable', 'http': 403}])
        self.assertEqual(reader.listing('iam', '/v1/read', 'items'), {'status': 'unreadable', 'http': 403, 'complete': False})

    def test_sensitive_metadata_is_redacted(self):
        reader = p.Reader('token')
        def get(host, path, query=None, policy=False):
            if path.endswith('/billingInfo'):
                return {'status': 'read', 'data': {'billingAccountName': 'billingAccounts/ABCDEF-123456-ABCDEF'}}
            if path.endswith(':getIamPolicy') or path.endswith('/iam'):
                return {'status': 'read', 'data': {'bindings': [{'role': 'roles/viewer', 'members': ['user:private@example.invalid', p.MEMBER], 'condition': {'expression': 'private-condition'}}]}}
            return {'status': 'read', 'data': {'description': 'private-description', 'labels': {'personal': 'private-label'}}}
        reader.get = get
        def listing(host, path, field, query=None):
            if field == 'budgets':
                return {'status': 'read', 'data': [{'name': 'billingAccounts/ABCDEF-123456-ABCDEF/budgets/private-id', 'displayName': 'private-name', 'allUpdatesRule': {'monitoringNotificationChannels': ['private-channel'], 'pubsubTopic': 'private-topic'}}]}
            return {'status': 'read', 'data': []}
        reader.listing = listing
        result = json.dumps(p.inventory(reader))
        for secret in ['ABCDEF', 'private@example', 'private-condition', 'private-description', 'private-label', 'private-id', 'private-name', 'private-channel', 'private-topic']:
            self.assertNotIn(secret, result)
        self.assertIn(p.MEMBER, result)

    def test_loose_provider_condition_is_not_accepted(self):
        good = {'repository': 'jzwyrzyk/family-game-factory', 'repository_id': '1458033181', 'repository_owner_id': '356692244', 'repository_visibility': 'public', 'ref': 'refs/heads/main', 'event_name': 'workflow_dispatch', 'environment': 'jems-dev-foundation-plan', 'workflow_ref': 'jzwyrzyk/family-game-factory/.github/workflows/jems-dev-foundation-plan.yml@refs/heads/main', 'actor_id': '900000001'}
        expression = ' && '.join(f"assertion.{k} == '{v}'" for k, v in good.items())
        self.assertTrue(p.provider_summary({'attributeCondition': expression})['condition_exact_except_allocated_bot'])
        for bad in [expression + ' || true', expression.replace(' && ', ' || '), expression + " && assertion.actor_id == '1'"]:
            self.assertFalse(p.provider_summary({'attributeCondition': bad})['condition_exact_except_allocated_bot'])

    def test_auth_failure_suppresses_sensitive_stderr(self):
        with patch.object(p.subprocess, 'run', side_effect=RuntimeError('private-token')), patch('sys.stdout', new_callable=io.StringIO) as output:
            p.main()
        self.assertEqual(json.loads(output.getvalue())['status'], 'authentication_unavailable')
        self.assertNotIn('private-token', output.getvalue())


if __name__ == '__main__':
    unittest.main()
