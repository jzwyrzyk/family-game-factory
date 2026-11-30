import contextlib
import hashlib
import io
import json
import os
import pathlib
import unittest
from unittest.mock import Mock, patch
import b1_admin_session as s


class SessionTests(unittest.TestCase):
    def test_bundled_helpers_match_pins(self):
        root = pathlib.Path(__file__).parent
        for name, checksum in s.FILES.items():
            self.assertEqual(hashlib.sha256((root / name).read_bytes()).hexdigest(), checksum)

    def test_missing_installation_stops_before_authentication_or_mutation(self):
        with patch.dict(os.environ, {}, clear=True), patch('sys.argv', ['session', '--source', 'a' * 40]), patch.object(s.subprocess, 'run') as run, contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(s.main(), 1)
            run.assert_not_called()
        self.assertEqual(json.loads(output.getvalue())['status'], 'stopped')

    def test_github_failure_prevents_cloud_apply_and_suppresses_login_token(self):
        source = b'fixture source'
        fingerprint = hashlib.sha256(source).hexdigest()
        fakefiles = {name: fingerprint for name in s.FILES}
        responses = [Mock(returncode=0, stdout='jzwyrzyk\n'), Mock(returncode=0, stdout='private-token'),
                     Mock(returncode=1, stdout=json.dumps({'status': 'stopped', 'reason': 'github_403', 'writes': []}))]
        with patch.dict(os.environ, {'JEMS_DEV_INSTALLATION_ID': '200', 'JEMS_DEV_APP_ID': '100', 'JEMS_DEV_DISPATCH_REPOSITORY_ID': '900001'}, clear=True), patch('sys.argv', ['session', '--source', 'a' * 40]), patch.object(s.shutil, 'which', return_value='/fixture/bin'), patch.object(s.subprocess, 'run', side_effect=responses) as run, patch.object(s, 'FILES', fakefiles), patch.object(s.urllib.request, 'urlopen', side_effect=lambda *a, **k: io.BytesIO(source)), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(s.main(), 1)
        self.assertEqual(run.call_count, 3)
        command = run.call_args_list[-1].args[0]
        self.assertEqual(command[command.index('--app-id') + 1], '100')
        self.assertEqual(command[command.index('--installation-id') + 1], '200')
        self.assertEqual(command[command.index('--expected-repository-id') + 1], '900001')
        self.assertNotIn('private-token', output.getvalue())
        self.assertEqual(json.loads(output.getvalue())['completed_reports']['github']['reason'], 'github_403')


if __name__ == '__main__': unittest.main()
