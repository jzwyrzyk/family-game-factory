"""Exact Git objects from the protected checkout and sanitized transport failures."""
from hashlib import sha1
from pathlib import Path
from subprocess import check_output
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import dev_runtime_images as images


def oid(kind, value):
    return sha1(kind + b' ' + str(len(value)).encode() + b'\0' + value).hexdigest()


class LocalSourceTest(TestCase):
    def test_real_commit_parents_recursive_modes_and_policy_blob(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)

            def git(*args, data=None):
                return check_output(['git', '-C', str(root), *args], input=data).strip()

            git('init', '-q')
            git('config', 'user.name', 'Test')
            git('config', 'user.email', 'test@example.invalid')
            (root / 'dir').mkdir()
            policy = root / 'dir' / 'policy with\ttab'
            policy.write_bytes(b'{"enabled":true}')
            policy.chmod(0o755)
            (root / 'link').symlink_to('dir')
            git('add', '.')
            git('commit', '-qm', 'Original')
            parent = git('rev-parse', 'HEAD').decode()
            git('commit', '--allow-empty', '-qm', 'Child')
            source = git('rev-parse', 'HEAD').decode()
            tree = git('rev-parse', 'HEAD^{tree}').decode()
            # Shallow boundaries affect log traversal, never the serialized parents.
            (root / '.git' / 'shallow').write_text(source + '\n')
            reader = images.DrawingSourceReads(root)
            with patch.object(images.environment_github.GitHub, 'request', side_effect=AssertionError('unexpected API use')):
                commit = images.ci_evidence.commit(reader, source)
                self.assertEqual([p['sha'] for p in commit['parents']], [parent])
                self.assertEqual(commit['tree']['sha'], tree)
                rows = images.ci_evidence.tree(reader, commit)
                self.assertEqual(rows['dir'][:2], ('040000', 'tree'))
                self.assertEqual(rows['link'][:2], ('120000', 'blob'))
                name = 'dir/policy with\ttab'
                self.assertEqual(rows[name][:2], ('100755', 'blob'))
                blob = reader.request(f'{images.environment_github.PREFIX}/git/blobs/{rows[name][2]}')
                self.assertEqual(blob['content'], 'eyJlbmFibGVkIjp0cnVlfQ==')
            # A symlink mode or stale subtree hash cannot be accepted under the same root.
            listing = check_output(['git', '-C', str(root), 'ls-tree', '-rtz', tree])
            for modified in (listing.replace(b'120000', b'100644'), listing.replace(b'policy with', b'other name')):
                with self.assertRaisesRegex(images.environment_github.GitHubError, 'OBJECT_HASH_MISMATCH'):
                    images.dev_source_objects.verified_tree(modified, tree)
            with self.assertRaisesRegex(images.environment_github.GitHubError, 'INCOMPLETE'):
                images.dev_source_objects.verified_tree(listing[:-1], tree)

    def test_raw_commit_and_blob_hashes_are_checked(self):
        with self.assertRaisesRegex(images.environment_github.GitHubError, 'OBJECT_HASH_MISMATCH'):
            images.dev_source_objects.verify_oid(b'commit', b'changed parents', oid(b'commit', b'original parents'))
        with self.assertRaisesRegex(images.environment_github.GitHubError, 'OBJECT_HASH_MISMATCH'):
            images.dev_source_objects.verify_oid(b'blob', b'different bytes', oid(b'blob', b'policy bytes'))

    def test_failed_http_responses_expose_only_status_and_numeric_quota_headers(self):
        response = images.environment_github.GitHub._response
        for status, headers, check in (
                (403, 'X-RateLimit-Remaining: 0\nX-RateLimit-Reset: 1796347201', 'GITHUB_API_HTTP_403_RATE_LIMIT_RESET_1796347201'),
                (403, 'X-RateLimit-Remaining: 124', 'GITHUB_API_HTTP_403'),
                (429, 'Retry-After: 33\nX-RateLimit-Reset: private-value', 'GITHUB_API_HTTP_429_RATE_LIMIT_RETRY_AFTER_33'),
                (503, 'X-RateLimit-Reset: 1', 'GITHUB_API_HTTP_503')):
            raw = f'HTTP/2.0 {status} secret\nAuthorization: secret\n{headers}\n\n{{"message":"secret"}}'
            with self.subTest(status=status, headers=headers):
                with self.assertRaises(images.planner.PlanStageFailure) as error:
                    with images.planner.plan_stage('protected_update_source'):
                        response(raw, False)
                self.assertEqual(str(error.exception), check)
        self.assertEqual(response('HTTP/2.0 200 OK\nX-Request: private\n\n{"actual":true}', True), {'actual': True})

    def test_terminal_dev_read_reports_only_its_endpoint_family(self):
        from subprocess import CompletedProcess
        source = images.DrawingSourceReads()
        response = CompletedProcess([], 1, 'HTTP/2.0 404 private message\nX-Trace: private\n\nprivate body', 'private error')
        for path, category in (('git/trees/' + 'a' * 40 + '?recursive=1', 'GIT_TREES'),
                               ('actions/runs/123/artifacts?per_page=100', 'ACTIONS_RUNS'),
                               ('commits/opaque/pulls?private=yes', 'COMMITS'), ('unknown/private', 'REPOSITORY')):
            with self.subTest(path=path), patch.object(images.dev_source_objects, 'read', return_value=None), \
                    patch('subprocess.run', return_value=response) as run, self.assertRaises(images.planner.PlanStageFailure) as held:
                with images.planner.plan_stage('image_only_update'):
                    source.request(images.environment_github.PREFIX + '/' + path)
            self.assertEqual(str(held.exception), 'GITHUB_API_HTTP_404_READ_' + category)
            run.assert_called_once()

    def test_only_dev_read_uses_one_bounded_retry_on_safe_http_failure(self):
        from subprocess import CompletedProcess, TimeoutExpired
        route = images.environment_github.PREFIX + '/branches/main'
        ok = CompletedProcess([], 0, 'HTTP/2.0 200 OK\n\n{"fresh":true}', '')
        def fail(status, headers=''):
            return CompletedProcess([], 1, f'HTTP/2.0 {status} Error\n{headers}\n\nprivate body', 'private error')
        api = images.DrawingSourceReads()
        for method, payload, status, headers, expected in (
                ('GET', None, 503, '', 2), ('GET', None, 502, 'Retry-After: 0', 2),
                ('GET', None, 504, 'Retry-After: 2', 2), ('GET', None, 503, 'Retry-After: 3', 2),
                ('GET', None, 503, 'Retry-After: 4', 1), ('POST', None, 503, 'Retry-After: 3', 1),
                ('GET', None, 503, 'Retry-After: tomorrow', 1), ('GET', None, 503, 'X-RateLimit-Remaining: 0', 1),
                ('GET', None, 403, '', 1), ('GET', None, 429, 'Retry-After: 1', 1),
                ('POST', {'x': 1}, 503, '', 1), ('GET', {'x': 1}, 503, '', 1)):
            with self.subTest(method=method, status=status, headers=headers), patch('subprocess.run', side_effect=[fail(status, headers), ok]) as run, patch('time.sleep') as wait:
                if expected == 2:
                    self.assertEqual(api.request(route, method, payload), {'fresh': True})
                    wait.assert_called_once()
                    if headers == 'Retry-After: 3':
                        wait.assert_called_once_with(3)
                else:
                    with self.assertRaisesRegex(images.environment_github.GitHubHTTPError, f'GITHUB_API_HTTP_{status}'):
                        api.request(route, method, payload)
                    wait.assert_not_called()
                self.assertEqual(run.call_count, expected)
        for api, result, check, count in (
                (images.DrawingSourceReads(), fail(503), 'HTTP_503', 2),
                (images.environment_github.GitHub(), fail(503), 'HTTP_503', 1),
                (images.DrawingSourceReads(), TimeoutExpired('gh', 90), 'TIMEOUT', 1)):
            effects = [result] * count
            with patch('subprocess.run', side_effect=effects) as run, patch('time.sleep'), self.assertRaisesRegex(images.environment_github.GitHubError, check):
                api.request(route)
            self.assertEqual(run.call_count, count)
