"""Constrain transport to an enrolled native job and a credential-free redirect."""
import http.client
import io
import os
import unittest
import urllib.error
from unittest.mock import MagicMock, patch

import dev_incident_native_logs as logs


JOB = 147781291732
STORAGE = 'https://productionresultssa1.blob.core.windows.net/signed?sig=private'


class Response(io.BytesIO):
    def __init__(self, status, body=b'', location=None):
        super().__init__(body)
        self.status = status
        self.headers = {} if location is None else {'Location': location}


class NativeLogTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, GH_TOKEN='unit-test-token'))
        self.opener = self.enterContext(patch.object(logs.urllib.request, 'build_opener')).return_value

    def failure(self, code, job=JOB):
        with self.assertRaises(logs.planner.PlanCommandFailure) as failure:
            logs.read_job_log(job)
        self.assertEqual(str(failure.exception), 'DEV_INCIDENT_LOG_' + code)

    def test_redirect_handler_returns_response_without_following(self):
        handler = logs.NativeRedirect()
        for status in (301, 302, 303, 307, 308):
            with self.subTest(status=status):
                response = Response(status, location=STORAGE)
                self.assertIs(getattr(handler, 'http_error_' + str(status))(None, response, status, '', response.headers),
                              response)

    def test_each_enrolled_job_uses_exact_native_route(self):
        self.assertEqual(logs.ENROLLED_JOBS, {147781291732, 147839921119, 147853452915, 147964217893, 148348473656, 148440328468, 148543151061})
        for job in logs.ENROLLED_JOBS:
            with self.subTest(job=job):
                self.opener.open.side_effect = [Response(302, location=STORAGE), Response(200, b'report')]
                self.assertEqual(logs.read_job_log(job), b'report')
                api, storage = self.opener.open.call_args_list[-2:]
                self.assertEqual(api.args[0].full_url,
                                 f'https://api.github.com/repos/jzwyrzyk/family-game-factory/actions/jobs/{job}/logs')
                self.assertEqual(api.args[0].get_method(), 'GET')
                self.assertEqual(api.args[0].get_header('Authorization'), 'Bearer unit-test-token')
                self.assertEqual(storage.args[0].full_url, STORAGE)
                self.assertEqual(storage.args[0].header_items(), [('User-agent', 'jems-dev-incident-readback')])
                self.assertEqual(api.kwargs, storage.kwargs)
                self.assertEqual(api.kwargs, {'timeout': 15})

    def test_admission_rejects_unknown_job_or_token_before_network(self):
        for job in (None, True, str(JOB), 1, '/some/other/path'):
            self.failure('JOB_UNENROLLED', job)
        for token in ('', 'secret\nuntrusted: injected'):
            with patch.dict(os.environ, GH_TOKEN=token):
                self.failure('TOKEN_INVALID')
        self.opener.open.assert_not_called()

    def test_rejects_untrusted_redirects_before_next_request(self):
        for location in ('', '/relative', 'http://objects.githubusercontent.com/x',
                         'https://api.github.com/repos/private', 'https://x.actions.githubusercontent.com.test/x',
                         'https://user@x.blob.core.windows.net/x', 'https://x.blob.core.windows.net:443/x',
                         'https://x.blob.core.windows.net/x#fragment', 'https://[z/s', STORAGE + '\r\n',
                         'https://local/', STORAGE + 'x' * 16384):
            with self.subTest(location_type=location[:5]):
                self.opener.reset_mock()
                self.opener.open.side_effect = [Response(302, location=location)]
                self.failure('REDIRECT_INVALID')
                self.assertEqual(self.opener.open.call_count, 1)

    def test_all_further_redirects_stay_uncredentialed_and_limited(self):
        self.opener.open.side_effect = [Response(302, location=STORAGE) for _ in range(4)]
        self.failure('REDIRECT_LIMIT')
        self.assertEqual(self.opener.open.call_count, 4)
        for call in self.opener.open.call_args_list[1:]:
            self.assertFalse(call.args[0].has_header('Authorization'))

    def test_status_codes_safe_without_error_body(self):
        for status, family in ((403, 'API'), (404, 'API'), (410, 'STORAGE'), (503, 'STORAGE')):
            with self.subTest(status=status):
                private_body = MagicMock()
                private_body.closed = False
                error = urllib.error.HTTPError(STORAGE, status, 'private message', {}, private_body)
                self.opener.open.side_effect = [Response(302, location=STORAGE), error] if family == 'STORAGE' else [error]
                self.failure(f'{family}_HTTP_{status}')
                private_body.read.assert_not_called()

    def test_transport_failure_redacts_both_urls_and_exception_content(self):
        self.opener.open.side_effect = [urllib.error.URLError('private-source')]
        self.failure('API_TRANSPORT')
        self.opener.open.side_effect = [Response(302, location=STORAGE), TimeoutError(STORAGE)]
        self.failure('STORAGE_TRANSPORT')
        response = MagicMock()
        response.status = 200
        response.read.side_effect = http.client.IncompleteRead(b'private-content')
        self.opener.open.side_effect = [response]
        self.failure('API_TRANSPORT')
        response.read.assert_called_once_with(2_000_001)

    def test_size_limit_is_inclusive_and_closed_above_limit(self):
        content = b'x' * 2_000_000
        self.opener.open.side_effect = [Response(200, content)]
        self.assertEqual(logs.read_job_log(JOB), content)
        too_large = Response(200, content + b'x')
        self.opener.open.side_effect = [too_large]
        self.failure('TOO_LARGE')
        self.assertTrue(too_large.closed)
