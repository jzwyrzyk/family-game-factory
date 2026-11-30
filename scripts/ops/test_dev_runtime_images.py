from datetime import datetime, timedelta, timezone
import base64
import copy
import contextlib
import io
import sys
import json
from pathlib import Path
import unittest
from unittest.mock import call, patch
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


class CandidateSourceTests(unittest.TestCase):
    def setUp(self):
        repo = {'id': 1458033181, 'full_name': runtime.planner.REPOSITORY}
        self.pr = {'number': 226, 'state': 'open', 'draft': True, 'merged': False, 'merge_commit_sha': None,
                   'head': {'sha': CANDIDATE, 'ref': 'execution/coordinated-activation', 'repo': copy.deepcopy(repo)},
                   'base': {'sha': 'c' * 40, 'ref': 'main', 'repo': copy.deepcopy(repo)}}
        self.values = dict(REQUEST)
        self.records = {}
        self.final_pr = None
        self.pr_reads = 0
        self.main = patch.object(runtime.protected, 'current_main').start()
        self.api = patch.object(runtime, 'github', side_effect=self.read).start()
        self.addCleanup(patch.stopall)

    def read(self, endpoint):
        if endpoint == 'pulls/226':
            self.pr_reads += 1
            return copy.deepcopy(self.final_pr if self.pr_reads > 1 and self.final_pr is not None else self.pr)
        return copy.deepcopy(self.records[endpoint])

    def merged(self):
        candidate, tree = 'd' * 40, 'e' * 40
        self.values['candidate'] = candidate
        self.pr.update(state='closed', draft=False, merged=True, merge_commit_sha=candidate)
        self.records = {
            f'git/commits/{candidate}': {'sha': candidate, 'parents': [{'sha': self.pr['base']['sha']}, {'sha': CANDIDATE}], 'tree': {'sha': tree}},
            f'git/commits/{CANDIDATE}': {'sha': CANDIDATE, 'parents': [], 'tree': {'sha': tree}},
            f'compare/{candidate}...{SOURCE}': {'status': 'ahead', 'merge_base_commit': {'sha': candidate}},
        }

    def next_merge(self):
        self.merged()
        candidate = self.values['candidate']
        self.values['source'] = candidate
        self.pr.update(number=310)
        self.pr['head']['ref'] = 'feature/new-application'
        self.records.update({
            f'commits/{candidate}/pulls?per_page=2': [{'number': 310, 'merge_commit_sha': candidate}],
            'pulls/310': self.pr,
            f'compare/{candidate}...{candidate}': {'status': 'identical', 'merge_base_commit': {'sha': candidate}},
        })
        prior = runtime.environment_github.DEV_ONLY_MERGED_SOURCE
        self.records[f'compare/{prior}...{candidate}'] = {'status': 'ahead', 'merge_base_commit': {'sha': prior}}
        return candidate, prior

    def test_future_merged_application_and_legacy_creation_are_separate(self):
        self.next_merge()
        self.assertEqual(runtime.verify_update_candidate(self.values), 'release')
        self.assertEqual(self.main.call_count, 2)
        with self.assertRaises(runtime.planner.DevError):
            runtime.verify_current(self.values)

    def test_future_merge_rejects_wrong_association_identity_tree_or_baseline(self):
        candidate, prior = self.next_merge()
        association = f'commits/{candidate}/pulls?per_page=2'
        different_prior = '8' * 40
        cases = [
            (association, []),
            (association, self.records[association] * 2),
            (association, [{'number': 226, 'merge_commit_sha': candidate}]),
            (association, [{'number': 310, 'merge_commit_sha': prior}]),
            ('pulls/310', {**self.pr, 'base': {**self.pr['base'], 'ref': 'other'}}),
            ('pulls/310', {**self.pr, 'head': {**self.pr['head'], 'repo': {'id': 1}}}),
            ('pulls/310', {**self.pr, 'merged': False}),
            (f'git/commits/{candidate}', {**self.records[f'git/commits/{candidate}'], 'parents': []}),
            (f'git/commits/{candidate}', {**self.records[f'git/commits/{candidate}'], 'tree': {'sha': prior}}),
            (f'compare/{prior}...{candidate}', {'status': 'behind', 'merge_base_commit': {'sha': candidate}}),
        ]
        for endpoint, value in cases:
            with self.subTest(endpoint=endpoint), patch.dict(self.records, {endpoint: value}), self.assertRaises(runtime.planner.DevError):
                runtime.verify_update_candidate(self.values)
        self.records[f'compare/{different_prior}...{candidate}'] = {'status': 'diverged', 'merge_base_commit': {'sha': prior}}
        with self.assertRaisesRegex(runtime.planner.DevError, 'FORWARD_MERGE_REQUIRED'):
            runtime.verify_update_candidate({**self.values, 'previousCandidate': different_prior})

    def test_future_build_requires_checks_full_release_ci_and_final_source_readback(self):
        candidate, _ = self.next_merge()
        with patch.object(runtime.environment_github, 'required_checks_pass', return_value=False) as checks, \
             patch.object(runtime.ci_evidence, 'verify_full_ci', return_value={'full': True}) as ci:
            with self.assertRaisesRegex(runtime.planner.DevError, 'REQUIRED_CHECKS_NOT_VERIFIED'):
                runtime.qualify_image_source(self.values)
            ci.assert_not_called()
            checks.return_value = True
            runtime.qualify_image_source(self.values)
            ci.assert_called_once_with(checks.call_args.args[0], candidate, 'release')
            ci.return_value = None
            with self.assertRaisesRegex(runtime.planner.DevError, 'FULL_CI_NOT_VERIFIED'):
                runtime.qualify_image_source(self.values)
            ci.return_value = {'full': True}
            self.main.side_effect = [None, None, runtime.planner.DevError('CURRENT_PROTECTED_MAIN_REQUIRED')]
            with self.assertRaisesRegex(runtime.planner.DevError, 'CURRENT_PROTECTED_MAIN_REQUIRED'):
                runtime.qualify_image_source(self.values)

    def test_current_draft_remains_exact_and_rechecked(self):
        self.assertEqual(runtime.verify_current(self.values), 'dev')
        self.assertEqual(self.api.call_args_list, [call('pulls/226'), call('pulls/226')])
        self.assertEqual(self.main.call_args_list, [call(SOURCE), call(SOURCE)])

    def test_exact_merged_candidate_can_be_current_main_or_its_ancestor(self):
        self.merged()
        self.assertEqual(runtime.verify_current(self.values), 'release')
        candidate = self.values['candidate']
        self.values['source'] = candidate
        self.records[f'compare/{candidate}...{candidate}'] = {'status': 'identical', 'merge_base_commit': {'sha': candidate}}
        self.assertEqual(runtime.verify_current(self.values), 'release')

    def test_closed_unmerged_old_head_fork_and_changed_pr_identity_fail(self):
        self.merged()
        original = copy.deepcopy(self.pr)
        mutations = [lambda p: p.update(merged=False), lambda p: p.update(draft=True), lambda p: p.update(number=226.0),
                     lambda p: p.update(merge_commit_sha=CANDIDATE), lambda p: p['head'].update(ref='other'),
                     lambda p: p['base'].update(ref='release'), lambda p: p['head']['repo'].update(id=1),
                     lambda p: p['base']['repo'].update(full_name='fork/repo')]
        for index, mutate in enumerate(mutations):
            self.pr = copy.deepcopy(original)
            mutate(self.pr)
            with self.subTest(mutation=index), self.assertRaises(runtime.planner.DevError):
                runtime.verify_current(self.values)
        self.pr = original
        with self.assertRaisesRegex(runtime.planner.DevError, 'REVIEW_CANDIDATE_CHANGED'):
            runtime.verify_current({**self.values, 'candidate': CANDIDATE})

    def test_merge_parent_tree_and_ancestry_evidence_must_all_match(self):
        self.merged()
        original = copy.deepcopy(self.records)
        candidate = self.values['candidate']
        mutations = [lambda r: r[f'git/commits/{candidate}']['parents'].reverse(),
            lambda r: r[f'git/commits/{candidate}'].update(sha=SOURCE),
            lambda r: r[f'git/commits/{candidate}'].update(tree={'sha': SOURCE}),
            lambda r: r[f'git/commits/{CANDIDATE}'].update(tree=None),
            lambda r: r[f'git/commits/{candidate}'].update(parents=[None]),
            lambda r: r[f'compare/{candidate}...{SOURCE}'].update(status='diverged'),
            lambda r: r[f'compare/{candidate}...{SOURCE}'].update(merge_base_commit={'sha': CANDIDATE})]
        for index, mutate in enumerate(mutations):
            self.records = copy.deepcopy(original)
            mutate(self.records)
            with self.subTest(mutation=index), self.assertRaises(runtime.planner.DevError):
                runtime.verify_current(self.values)

    def test_pr_and_current_main_changes_abort_the_final_source_readback(self):
        self.merged()
        for field, value in (('merged', False), ('merge_commit_sha', SOURCE), ('draft', True)):
            self.pr_reads = 0
            self.final_pr = {**self.pr, field: value}
            with self.subTest(field=field), self.assertRaises(runtime.planner.DevError):
                runtime.verify_current(self.values)
        self.final_pr = None
        self.main.side_effect = [None, runtime.planner.DevError('CURRENT_PROTECTED_MAIN_REQUIRED')]
        with self.assertRaisesRegex(runtime.planner.DevError, 'CURRENT_PROTECTED_MAIN_REQUIRED'):
            runtime.verify_current(self.values)

    def test_fetches_only_the_validated_immutable_sha_and_rejects_wrong_readback(self):
        with patch.object(runtime.planner, 'command', side_effect=[b'', (CANDIDATE + '\n').encode()]) as command:
            runtime.fetch_candidate(CANDIDATE)
        self.assertEqual(command.call_args_list, [
            call(['git', 'fetch', '--no-tags', '--depth=1', 'origin', CANDIDATE], timeout=180),
            call(['git', 'rev-parse', 'FETCH_HEAD'])])
        with patch.object(runtime.planner, 'command', side_effect=[b'', SOURCE.encode()]), self.assertRaises(runtime.planner.DevError):
            runtime.fetch_candidate(CANDIDATE)
        with patch.object(runtime.planner, 'command') as command, self.assertRaises(runtime.planner.DevError):
            runtime.fetch_candidate('refs/heads/main')
        command.assert_not_called()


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
