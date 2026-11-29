from datetime import datetime, timedelta, timezone
from pathlib import Path
import unittest
from unittest.mock import patch

import dev_runtime_images as runtime


NOW = datetime(2026, 11, 29, 17, tzinfo=timezone.utc)
SOURCE, CANDIDATE = 'a' * 40, 'b' * 40
TARGET = runtime.planner.target(runtime.planner.PROJECT_NUMBER)
REQUEST = {'source': SOURCE, 'candidate': CANDIDATE, 'run': '101', 'planRun': '100'}
BUILD_ID = 'a' * 8 + '-aabb-ccdd-eeff-' + 'b' * 12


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


if __name__ == '__main__':
    unittest.main()
