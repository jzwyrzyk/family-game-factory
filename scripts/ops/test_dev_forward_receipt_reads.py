"""A repeated reserved-controller check may reuse ZIP bytes only."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

import dev_runtime_images as images
import dev_runtime_update as update

g = images.environment_github
ci = images.ci_evidence


def digest(payload):
    return 'sha256:' + sha256(payload).hexdigest()


class ReceiptReads(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, GH_TOKEN='first-fixture', GITHUB_TOKEN=''))
        self.api = images._ForwardReads()
        self.source = 'a' * 40
        self.commit = {'sha': self.source, 'tree': {'sha': 'b' * 40}}
        self.suites = {'demo': ['check demo']}
        self.manifest = digest(b'manifest')
        repo = {'id': ci.REPOSITORY_ID, 'full_name': ci.REPOSITORY}
        self.run = dict(id=15, head_sha=self.source, head_branch='main', path=ci.WORKFLOW, event='push',
                        repository=repo, head_repository=repo, run_attempt=1, status='completed',
                        conclusion='success', run_started_at='2026-12-16T12:00:00Z', updated_at='2026-12-16T12:10:00Z')
        names = ['prepare', 'image-isolation', 'validation-evidence', *ci.STABLE, 'shard (demo)']
        self.jobs = [dict(name=name, run_id=15, run_attempt=1, head_sha=self.source, status='completed',
                          conclusion='success', runner_group_name='GitHub Actions', labels=['ubuntu-24.04'])
                     for name in names]
        build = digest(b'build')
        receipt = dict(schemaVersion=1, scope='ci-fixtures-full-regression', repository=ci.REPOSITORY,
                       workflow=ci.WORKFLOW, sourceSha=self.source, runId=15, runAttempt=1,
                       identity=dict(sourceSha=self.source, sourceTree=self.commit['tree']['sha']),
                       manifestSha256=self.manifest, configurationSha256=ci.CONFIGURATION, buildSha256=build,
                       generatedAt='2026-12-16T12:08:00Z',
                       suites=[dict(id='demo', status='success', sourceSha=self.source, buildSha256=build,
                                    commands=[dict(command='check demo', exitCode=0)])])
        raw = BytesIO()
        with ZipFile(raw, 'w') as archive:
            archive.writestr('validation-evidence.json', json.dumps(receipt))
        self.data = raw.getvalue()
        self.artifact = dict(id=31, name=f'arcade-validation-{self.source}-1', size_in_bytes=len(self.data),
                             expired=False, workflow_run=dict(id=15, head_sha=self.source,
                                                              repository_id=ci.REPOSITORY_ID,
                                                              head_repository_id=ci.REPOSITORY_ID),
                             digest=digest(self.data), created_at='2026-12-16T12:09:00Z',
                             expires_at='2027-01-15T12:09:00Z')
        self.fresh = deepcopy(self.artifact)
        self.now = ci.timestamp('2026-12-16T13:00:00Z')
        self.api.pages = Mock(side_effect=lambda path, kind: {'artifacts': [self.artifact], 'jobs': self.jobs}[kind])
        self.api.request = Mock(side_effect=lambda path: self.fresh)
        self.fetch = self.enterContext(patch.object(g.GitHub, 'download',
                                      side_effect=lambda artifact, dest: dest.write_bytes(self.data)))
        self.pins = {31: digest(self.data)}
        self.enterContext(patch.object(images, '_FORWARD_RECEIPTS', self.pins))

    def verify(self, api=None):
        return ci.verify_run(api or self.api, self.run, self.source, self.commit, None,
                             self.suites, self.manifest, self.now)

    def test_same_bytes_and_fresh_verification_even_through_review_wrapper(self):
        original = self.verify()
        self.assertEqual(self.verify(g.dev_feedback._ReservedArchive(self.api)), original)
        self.assertEqual(1, self.fetch.call_count)
        self.assertEqual([call.args[1] for call in self.api.pages.call_args_list],
                         ['jobs', 'artifacts', 'jobs', 'artifacts'])
        self.assertEqual(self.api.request.call_count, 2)
        self.assertEqual({31: self.data}, self.api.conditional_reads.archives)
        with patch.dict(self.suites, demo=['changed']), self.assertRaisesRegex(ci.EvidenceError, 'COMMAND_FAILURE'):
            self.verify()
        with patch.dict(self.jobs[0], conclusion='failure'), self.assertRaisesRegex(ci.EvidenceError, 'JOB_NOT_SUCCESSFUL'):
            self.verify()
        with patch.dict(self.run, run_attempt=2), self.assertRaisesRegex(ci.EvidenceError, 'NOT_SUCCESSFUL'):
            self.verify()
        self.assertEqual(1, self.fetch.call_count)

    def test_archive_eligibility_and_metadata_are_never_cached(self):
        self.verify()
        for delta in ({'expired': True}, {'expires_at': '2026-12-16T12:59:59Z'},
                      {'workflow_run': {}}, {'size_in_bytes': 0}, {'digest': digest(b'other')},
                      {'name': 'wrong receipt'}):
            with self.subTest(delta=delta), patch.dict(self.artifact, delta), self.assertRaises(ci.EvidenceError):
                self.verify()
        for delta in ({'expired': True}, {'id': 32}, {'digest': digest(b'other')}, {'size_in_bytes': 1}):
            with self.subTest(delta=delta), patch.dict(self.fresh, delta), \
                    self.assertRaisesRegex(ci.EvidenceError, 'ARTIFACT_CHANGED'):
                self.verify()
        self.assertEqual(1, self.fetch.call_count)

    def test_first_digest_and_cached_digest_must_match_before_use(self):
        data = self.data
        self.data = b'partial or invalid response'
        with self.assertRaisesRegex(g.GitHubError, 'ARCHIVE_PIN_MISMATCH'):
            self.verify()
        self.assertFalse(self.api.conditional_reads.archives)
        self.data = data
        self.verify()
        self.api.conditional_reads.archives[31] = b'wrong bytes'
        with self.assertRaisesRegex(g.GitHubError, 'ARCHIVE_PIN_MISMATCH'):
            self.verify()
        self.assertFalse(self.api.conditional_reads.archives)
        self.assertEqual(self.fetch.call_count, 2)

    def test_missing_identity_rotation_and_new_instance_never_reuse_old_bytes(self):
        self.verify()
        with patch.dict(os.environ, GH_TOKEN='other-fixture'):
            self.verify()
            self.verify()
        with patch.dict(os.environ, GH_TOKEN='', GITHUB_TOKEN=''):
            self.verify()
            self.verify()
            self.assertFalse(self.api.conditional_reads.archives)
        self.verify()
        self.verify()
        other = images._ForwardReads()
        other.pages, other.request = self.api.pages, self.api.request
        self.verify(other)
        self.assertEqual(6, self.fetch.call_count)

    def test_new_receipt_and_unrelated_routes_always_use_normal_downloader(self):
        other = images.DrawingSourceReads()
        other.pages, other.request = self.api.pages, self.api.request
        self.verify(other)
        self.verify(other)
        with patch.dict(self.artifact, id=32), patch.dict(self.fresh, id=32):
            self.verify()
            self.verify()
        self.assertEqual(4, self.fetch.call_count)
        self.assertFalse(self.api.conditional_reads.archives)

    def test_bounds_and_exclusive_destination(self):
        with patch.object(self.api, 'MAX_ARCHIVE_BYTES', len(self.data) - 1), \
                self.assertRaisesRegex(g.GitHubError, 'ARCHIVE_PIN_MISMATCH'):
            self.verify()
        self.assertFalse(self.api.conditional_reads.archives)
        self.verify()
        with TemporaryDirectory() as tmp:
            destination = Path(tmp) / 'other'
            destination.write_bytes(b'untouched')
            with self.assertRaises(FileExistsError):
                self.api.download(31, destination)
            self.assertEqual(destination.read_bytes(), b'untouched')
        with patch.object(self.api, 'MAX_ARCHIVES', 1), patch.dict(self.pins, {32: digest(self.data)}), \
                patch.dict(self.artifact, id=32), patch.dict(self.fresh, id=32):
            self.verify()
            self.verify()
        self.assertEqual({31: self.data}, self.api.conditional_reads.archives)
        self.assertEqual(4, self.fetch.call_count)

    def test_transport_failure_leaves_no_cached_data(self):
        self.fetch.side_effect = g.GitHubError('ARTIFACT_DOWNLOAD_FAILED')
        with self.assertRaisesRegex(g.GitHubError, 'ARTIFACT_DOWNLOAD_FAILED'):
            self.verify()
        self.assertFalse(self.api.conditional_reads.archives)
        self.fetch.assert_called_once()


class Diagnostics(unittest.TestCase):
    def test_registry_preserves_http_category_and_rejects_malformed_data(self):
        error = g.GitHubHTTPError('GITHUB_API_HTTP_503_RETRY_AFTER_3_READ_GIT_BLOBS')
        with patch.object(ci, 'policy_json', side_effect=error), self.assertRaises(g.GitHubHTTPError) as raised:
            g.dev_feedback.registry_matches(g, Mock(), {}, {})
        self.assertIs(error, raised.exception)
        with patch.object(ci, 'policy_json', side_effect=ValueError('private')), \
                self.assertRaisesRegex(g.GitHubError, 'DEV_FEEDBACK_REGISTRY_UNVERIFIED'):
            g.dev_feedback.registry_matches(g, Mock(), {}, {})

    def test_wrapped_and_direct_categories_are_exact_no_text_disclosure(self):
        for value in ('ARTIFACT_DOWNLOAD_FAILED', 'DEV_FEEDBACK_INTERRUPTED_PROMOTION_PR_CHANGED',
                      'DEV_FEEDBACK_REGISTRY_UNVERIFIED', 'DEV_FORWARD_ARCHIVE_PIN_MISMATCH',
                      'DEV_FEEDBACK_READBACK_ORIGINAL_CI_CHANGED'):
            with self.subTest(value=value):
                err = g.GitHubError(value)
                for error in (err, update.planner.PlanStageFailure('image_only_update', err)):
                    report = update.failure_report(error)
                    self.assertEqual(value, report['check'])
                    self.assertIs(report['retryAuthorized'], False)
                self.assertEqual('ValueError', update.failure_report(ValueError(value))['check'])
                self.assertEqual('GitHubError', update.failure_report(g.GitHubError(value + '_PRIVATE'))['check'])
