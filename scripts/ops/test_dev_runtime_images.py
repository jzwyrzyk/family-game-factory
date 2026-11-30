from datetime import datetime, timedelta, timezone
import base64
import contextlib
import io
import sys
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from uuid import NAMESPACE_URL, uuid5

import dev_runtime_images as runtime


NOW = datetime(2026, 11, 29, 17, tzinfo=timezone.utc)
SOURCE, CANDIDATE = 'a' * 40, 'b' * 40
TARGET = runtime.planner.target(runtime.planner.PROJECT_NUMBER)
REQUEST = {'source': SOURCE, 'candidate': CANDIDATE, 'run': '101', 'planRun': '100'}
BUILD_ID = 'a' * 8 + '-aabb-ccdd-eeff-' + 'b' * 12
APP_BUILD_ID = 'c' * 8 + '-aabb-ccdd-eeff-' + 'b' * 12
RETRY = {'runId': '95', 'planRunId': '94', 'operatorSource': 'c' * 40, 'planSha256': 'c' * 64,
         'appSubmittedGeneration': '9888', 'servicesSubmittedGeneration': '9889', 'servicesBuildId': BUILD_ID}


def context_variables():
    return {'GITHUB_ACTIONS': 'true', 'GITHUB_REPOSITORY': runtime.planner.REPOSITORY,
            'GITHUB_REPOSITORY_ID': '1458033181', 'GITHUB_REPOSITORY_OWNER_ID': '356692244',
            'GITHUB_REF': 'refs/heads/main', 'GITHUB_REF_PROTECTED': 'true',
            'GITHUB_EVENT_NAME': 'workflow_dispatch', 'GITHUB_RUN_ATTEMPT': '1', 'GITHUB_WORKFLOW_REF': runtime.WORKFLOW,
            'GITHUB_SHA': SOURCE, 'GITHUB_WORKFLOW_SHA': SOURCE, 'DEV_IMAGE_SOURCE': SOURCE,
            'DEV_IMAGE_CANDIDATE': CANDIDATE, 'GITHUB_RUN_ID': '101'}


def proposal(request=REQUEST):
    with patch.object(runtime.images, 'reviewed_archive', return_value=(Path('source.tgz'), 'd' * 64)):
        return runtime.plan(TARGET, request, NOW)


class RuntimeImagePlanTests(unittest.TestCase):
    def test_only_owner_plans_and_only_installed_app_submits(self):
        owner = {**context_variables(), 'GITHUB_ACTOR_ID': '356692244',
                 'GITHUB_ACTOR': 'jzwyrzyk', 'GITHUB_TRIGGERING_ACTOR': 'jzwyrzyk'}
        self.assertEqual(runtime.context(owner, 'plan')['planRun'], '101')
        with self.assertRaisesRegex(runtime.planner.DevError, 'PINNED_'):
            runtime.context(owner, 'build')
        build = {**context_variables(), 'GITHUB_ACTOR_ID': '123', 'GITHUB_ACTOR': 'jems-fixture[bot]',
                 'GITHUB_TRIGGERING_ACTOR': 'jems-fixture[bot]', 'DEV_IMAGE_DISPATCHER_ID': '123',
                 'DEV_IMAGE_DISPATCHER_LOGIN': 'jems-fixture[bot]', 'DEV_IMAGE_PLAN_RUN_ID': '100',
                 'DEV_IMAGE_PLAN_SHA256': 'c' * 64}
        self.assertEqual(runtime.context(build, 'preflight')['planRun'], '100')
        for setting in ({'GITHUB_WORKFLOW_SHA': 'c' * 40}, {'GITHUB_RUN_ATTEMPT': '2'},
                        {'DEV_IMAGE_PLAN_RUN_ID': '101'}, {'GITHUB_TRIGGERING_ACTOR': 'jzwyrzyk'}):
            with self.subTest(setting=setting), self.assertRaises(runtime.planner.DevError):
                runtime.context({**build, **setting}, 'build')

    def test_exact_plan_is_reproducible_and_binds_source_group_and_approval(self):
        first = proposal()
        self.assertEqual(runtime.planner.digest(first), runtime.planner.digest(proposal({**REQUEST, 'run': '333'})))
        self.assertNotEqual(runtime.planner.digest(first), runtime.planner.digest(proposal({**REQUEST, 'planRun': '102'})))
        self.assertEqual(first['builds']['app']['components'], ['app'])
        self.assertEqual(set(first['builds']['services']['components']), {'gateway', 'preview', 'coach', 'sandbox'})
        self.assertNotEqual(first['builds']['app']['operationId'], first['builds']['services']['operationId'])
        runtime.require_fresh(first, NOW + timedelta(minutes=59))
        with self.assertRaisesRegex(runtime.planner.DevError, 'EXPIRED'):
            runtime.require_fresh(first, NOW + timedelta(hours=1))

    def test_services_retry_plan_binds_original_evidence_without_an_app_recipe(self):
        request = {**REQUEST, 'servicesRetry': RETRY}
        plan = proposal(request)
        self.assertEqual(set(plan['builds']), {'services'})
        self.assertEqual(plan['servicesRetry'], RETRY)
        changed = proposal({**request, 'servicesRetry': {**RETRY, 'servicesSubmittedGeneration': '9890'}})
        self.assertNotEqual(runtime.planner.digest(plan), runtime.planner.digest(changed))
        owner = {**context_variables(), 'GITHUB_ACTOR_ID': '356692244', 'GITHUB_ACTOR': 'jzwyrzyk',
                 'GITHUB_TRIGGERING_ACTOR': 'jzwyrzyk', 'DEV_IMAGE_SERVICES_RETRY': json.dumps(RETRY)}
        self.assertEqual(runtime.context(owner, 'plan')['servicesRetry'], RETRY)
        for invalid in ({**RETRY, 'servicesSubmittedGeneration': 9889}, {**RETRY, 'runId': '101'},
                        {**RETRY, 'servicesBuildId': 'invalid'}):
            with self.subTest(invalid=invalid), self.assertRaises(runtime.planner.DevError):
                runtime.context({**owner, 'DEV_IMAGE_SERVICES_RETRY': json.dumps(invalid)}, 'plan')

    def test_completed_plan_run_must_correspond_to_exact_candidate_and_operator(self):
        record = {'id': 100, 'path': runtime.WORKFLOW_PATH, 'head_sha': SOURCE, 'head_branch': 'main',
                  'event': 'workflow_dispatch', 'run_attempt': 1, 'repository': {'id': 1458033181},
                  'head_repository': {'id': 1458033181}, 'actor': {'id': 356692244, 'login': 'jzwyrzyk'},
                  'created_at': '2026-11-29T17:00:00Z', 'status': 'completed', 'conclusion': 'success',
                  'display_title': f'DEV images plan {CANDIDATE} on {SOURCE}'}
        with patch.object(runtime, 'github', return_value=record):
            self.assertEqual(runtime.plan_creation_time(REQUEST, 'build'), NOW)
        for changed in ({'display_title': 'unrelated'}, {'head_sha': CANDIDATE}, {'conclusion': 'failure'}):
            with self.subTest(changed=changed), patch.object(runtime, 'github', return_value={**record, **changed}):
                with self.assertRaises(runtime.planner.DevError):
                    runtime.plan_creation_time(REQUEST, 'build')


class ImageExecutionTests(unittest.TestCase):
    def test_saved_build_receipt_uses_a_fresh_token(self):
        tokens = ['fixture-initial', 'fixture-receipt']
        with patch.object(runtime.planner, 'account_token', side_effect=tokens) as mint, \
                patch.object(runtime.protected.Cloud, 'append', autospec=True, return_value='1') as save:
            cloud = runtime.Cloud(TARGET)
            self.assertEqual(cloud.append('candidate/app/verified.json', {'fixture': True}), '1')
        self.assertEqual([call.args for call in mint.call_args_list], [(runtime.ACCOUNT,), (runtime.ACCOUNT,)])
        self.assertEqual(save.call_args.args[0].headers['Authorization'], 'Bearer ' + tokens[-1])

    class Evidence:
        def __init__(self):
            self.records = {}
            self.submissions = []

        def verify_target(self):
            pass

        def append(self, key, value):
            if key in self.records:
                raise runtime.planner.DevError('EXISTING_OPERATION')
            self.records[key] = value
            return str(len(self.records))

        def run(self, *args):
            if args[:2] == ('builds', 'describe'):
                return {'id': args[2], 'status': 'SUCCESS'}
            raise AssertionError(args)

    class RetryEvidence(Evidence):
        def __init__(self, manifest):
            super().__init__()
            self.manifest = manifest
            self.generations = {}
            self.original = {}
            for group, build in (('app', APP_BUILD_ID), ('services', BUILD_ID)):
                operation = str(uuid5(NAMESPACE_URL, f"{runtime.planner.REPOSITORY}/{RETRY['operatorSource']}/{CANDIDATE}/{RETRY['planRunId']}/{group}"))
                self.original[group] = {'version': 1, 'environment': 'development', **manifest,
                    'components': runtime.GROUPS[group], 'buildId': build, 'operationId': operation,
                    'verified': False, 'status': 'submitted-awaiting-verification', 'images': {},
                    'sourceArchiveSha256': 'd' * 64, 'submitRunId': RETRY['runId'],
                    'planRunId': RETRY['planRunId'], 'planSha256': RETRY['planSha256']}
            recipe = runtime.images.recipe(manifest, runtime.GROUPS['services'], self.original['services']['operationId'],
                                           sandbox_buildkit=False)
            self.failed_build = {**recipe, 'id': BUILD_ID, 'projectId': manifest['projectId'], 'status': 'FAILURE'}
            for step, status in zip(self.failed_build['steps'], ['SUCCESS', 'SUCCESS', 'SUCCESS', 'FAILURE']):
                step['status'] = status
            source = {'bucket': manifest['projectId'] + '-build-source', 'object': 'source/prior.tgz', 'generation': '111'}
            self.failed_build['source'] = {'storageSource': source}
            self.failed_build['sourceProvenance'] = {'resolvedStorageSource': source, 'fileHashes': {'archive':
                {'fileHash': [{'type': 'SHA256', 'value': base64.b64encode(bytes.fromhex('d' * 64)).decode()}]}}}

        def receipt_generation(self, key):
            return self.generations.get(key)

        def append(self, key, value):
            self.generations[key] = super().append(key, value)
            return self.generations[key]

        def read(self, path, generation, limit):
            key = path.removeprefix(runtime.RECEIPTS)
            for group in self.original:
                if key == f'{CANDIDATE}/{group}/submitted.json' and generation == RETRY[group + 'SubmittedGeneration']:
                    return json.dumps(self.original[group]).encode()
            if generation == self.generations.get(key):
                return json.dumps(self.records[key]).encode()
            raise AssertionError(path)

        def run(self, *args):
            if args[:3] == ('builds', 'describe', BUILD_ID):
                return self.failed_build
            return super().run(*args)

    def test_services_retry_recovers_app_receipt_and_never_submits_app(self):
        manifest = {**TARGET, 'sourceSha': CANDIDATE}
        request = {**REQUEST, 'servicesRetry': RETRY, 'planSha256': 'e' * 64}
        cloud = self.RetryEvidence(manifest)
        approved = proposal(request)
        replacement = 'e' * 8 + '-aabb-ccdd-eeff-' + 'b' * 12

        def verify_image(_manifest, _cloud, receipt, _root):
            return {**receipt, 'images': {'fixture': receipt['buildId']}, 'verified': True, 'status': 'build-verified'}

        def image_submit(_m, active, _root, selected, operation, reserve, record_response):
            reserve({'sourceArchiveSha256': 'd' * 64, 'operationId': operation})
            active.submissions.append(selected)
            result = {'buildId': replacement, 'operationId': operation}
            record_response(result)
            return result

        with patch.object(runtime.images, 'reviewed_archive', return_value=(Path('source.tgz'), 'd' * 64)), \
             patch.object(runtime.images, 'verify_existing_build', side_effect=verify_image), \
             patch.object(runtime.images, 'submit_build', side_effect=image_submit):
            app = runtime.verify_retry_predecessor(cloud, manifest, RETRY, runtime.ROOT)
            self.assertEqual(app['buildId'], APP_BUILD_ID)
            self.assertEqual(runtime.verify_retry_predecessor(cloud, manifest, RETRY, runtime.ROOT), app)
            produced, pending = runtime.submit(cloud, approved, request, verify_source=lambda req: None, clock=lambda: NOW)
            result = runtime.verify(cloud, produced, pending, timer=lambda: 1)
            with self.assertRaisesRegex(runtime.planner.DevError, 'ALREADY_VERIFIED_OR_RETRY_RESERVED'):
                runtime.verify_retry_predecessor(cloud, manifest, RETRY, runtime.ROOT)
        self.assertEqual(cloud.submissions, [runtime.GROUPS['services']])
        self.assertEqual(result['services']['buildId'], replacement)
        self.assertEqual(set(cloud.records), {f'{CANDIDATE}/{name}' for name in
            ('app/verified.json', 'services/retry-1/intent.json', 'services/retry-1/submitted.json', 'services/verified.json')})
        self.assertEqual(cloud.records[f'{CANDIDATE}/services/verified.json']['originalSubmitRunId'], RETRY['runId'])

    def test_services_retry_stops_on_non_sandbox_or_nonterminal_failure(self):
        manifest = {**TARGET, 'sourceSha': CANDIDATE}
        for change in (('status', 'WORKING'), ('failed_component', 'coach'), ('status', 'SUCCESS')):
            cloud = self.RetryEvidence(manifest)
            if change[0] == 'status':
                cloud.failed_build['status'] = change[1]
            else:
                cloud.failed_build['steps'][2]['status'] = 'FAILURE'
            with self.subTest(change=change), patch.object(runtime.images, 'verify_existing_build') as verifier:
                with self.assertRaisesRegex(runtime.planner.DevError, 'ORIGINAL_SANDBOX_STEP_FAILURE_REQUIRED'):
                    runtime.verify_retry_predecessor(cloud, manifest, RETRY, runtime.ROOT)
                verifier.assert_not_called()
                self.assertEqual(cloud.records, {})

    def test_services_retry_requires_original_archive_provenance(self):
        manifest = {**TARGET, 'sourceSha': CANDIDATE}
        cloud = self.RetryEvidence(manifest)
        cloud.failed_build['sourceProvenance']['fileHashes'] = {}
        with patch.object(runtime.images, 'reviewed_archive', return_value=(Path('source.tgz'), 'd' * 64)), \
             patch.object(runtime.images, 'verify_existing_build') as verifier:
            with self.assertRaisesRegex(runtime.planner.DevError, 'ORIGINAL_SERVICES_SOURCE_PROVENANCE_REQUIRED'):
                runtime.verify_retry_predecessor(cloud, manifest, RETRY, runtime.ROOT)
            verifier.assert_not_called()
            self.assertEqual(cloud.records, {})

    def test_services_retry_accepts_urlsafe_original_archive_sha256_only_when_bytes_match(self):
        manifest = {**TARGET, 'sourceSha': CANDIDATE}
        digest = 'c5426d18d3126c03d062505b03be4ed56be65f2fa70dfa3f9a4c02588d5aad1f'
        cloud = self.RetryEvidence(manifest)
        cloud.original['services']['sourceArchiveSha256'] = digest
        entry = next(iter(cloud.failed_build['sourceProvenance']['fileHashes'].values()))['fileHash'][0]
        entry['value'] = base64.urlsafe_b64encode(bytes.fromhex(digest)).decode('ascii')
        app = {**cloud.original['app'], 'verified': True, 'images': {'fixture': 'app'}}
        with patch.object(runtime.images, 'reviewed_archive', return_value=(Path('source.tgz'), digest)), \
             patch.object(runtime.images, 'verify_existing_build', return_value=app) as verifier:
            result = runtime.verify_retry_predecessor(cloud, manifest, RETRY, runtime.ROOT)
            self.assertEqual(result['buildId'], APP_BUILD_ID)
            verifier.assert_called_once()
            entry['value'] = base64.urlsafe_b64encode(bytes.fromhex('1' * 64)).decode('ascii')
            with self.assertRaisesRegex(runtime.planner.DevError, 'ORIGINAL_SERVICES_SOURCE_PROVENANCE_REQUIRED'):
                runtime.verify_retry_predecessor(cloud, manifest, RETRY, runtime.ROOT)
            verifier.assert_called_once()

    def test_intent_create_precedes_submission_and_stops_repeat_dispatch(self):
        approved = proposal()
        cloud = self.Evidence()
        request = {**REQUEST, 'planSha256': runtime.planner.digest(approved)}

        def image_submit(_m, active, _root, _selected, operation, reserve, record_response):
            reserve({'sourceArchiveSha256': 'd' * 64, 'operationId': operation})
            active.submissions.append(operation)
            result = {'buildId': BUILD_ID, 'operationId': operation}
            record_response(result)
            return result

        with patch.object(runtime.images, 'submit_build', side_effect=image_submit):
            manifest, pending = runtime.submit(cloud, approved, request, verify_source=lambda req: None, clock=lambda: NOW)
            self.assertEqual(len(cloud.submissions), 2)
            self.assertEqual(set(pending), {'app', 'services'})
            with self.assertRaisesRegex(runtime.planner.DevError, 'EXISTING_OPERATION'):
                runtime.submit(cloud, approved, {**request, 'run': '103'}, verify_source=lambda req: None, clock=lambda: NOW)
            self.assertEqual(len(cloud.submissions), 2)
        with patch.object(runtime.images, 'verify_existing_build',
                          side_effect=lambda _m, _cloud, result, _root: {**result, 'images': {'synthetic': 'image'}}):
            verified = runtime.verify(cloud, manifest, pending, timer=lambda: 1)
        self.assertEqual(set(verified), {'app', 'services'})
        self.assertEqual(len(cloud.records), 6)

    def test_shared_verifier_reports_only_static_failure_labels(self):
        for stage in ('verify_services_retry_predecessor', 'verify_services'):
            for message, check in (
                    ('DEV registry digest mismatch', 'DEV_IMAGE_REGISTRY_DIGEST'),
                    ('DEV registry fully qualified digest mismatch', 'DEV_IMAGE_REGISTRY_REFERENCE'),
                    ('unreviewed private workflow value', None)):
                failure = runtime.planner.PlanStageFailure(stage, runtime.planner.DevError(message))
                stderr = io.StringIO()
                with self.subTest(stage=stage, check=check), patch.object(sys, 'argv', ['images', 'build']), \
                     patch.object(runtime, 'context', side_effect=failure), contextlib.redirect_stderr(stderr):
                    self.assertEqual(runtime.main(), 2)
                public = json.loads(stderr.getvalue())
                self.assertEqual(public.get('check'), check)
                self.assertEqual(public['stage'], stage)
                self.assertNotIn(message, stderr.getvalue())

    def test_terminal_build_failures_report_only_allowlisted_status_and_category(self):
        cloud = self.Evidence()
        pending = {'services': ('candidate/services/', {'buildId': BUILD_ID}, {})}
        cases = [
            ('FAILURE', 'USER_BUILD_STEP', 'FAILURE_USER_BUILD_STEP'),
            ('TIMEOUT', 'PRIVATE_FAILURE_TEXT', 'TIMEOUT'),
            ('UNREVIEWED_PRIVATE_STATUS', 'USER_BUILD_STEP', 'STATUS_UNKNOWN'),
            (['malformed'], 'USER_BUILD_STEP', 'STATUS_UNKNOWN'),
        ]
        for status, kind, expected in cases:
            build = {'id': BUILD_ID, 'status': status,
                     'statusDetail': 'private status detail',
                     'failureInfo': {'type': kind, 'detail': 'private failure detail'}}
            with self.subTest(status=status, category=kind), patch.object(cloud, 'run', return_value=build), \
                 patch.object(runtime.images, 'verify_existing_build') as verify:
                with self.assertRaisesRegex(runtime.planner.PlanStageFailure,
                                            '^DEV_IMAGE_CLOUD_BUILD_' + expected + '$') as error:
                    runtime.verify(cloud, TARGET, pending, timer=lambda: 1)
                self.assertEqual(error.exception.stage, 'verify_services')
                verify.assert_not_called()
        self.assertEqual(cloud.records, {})


if __name__ == '__main__':
    unittest.main()
