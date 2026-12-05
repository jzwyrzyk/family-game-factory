"""Fixture-only checks of the protected image-only release boundaries."""
import copy
from contextlib import chdir, redirect_stderr
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import dev_runtime_update as update
from dev_contract import account, fingerprint, service
from test_dev_stack import FakeCloud, fixture_manifest


SOURCE, CANDIDATE = 'b' * 40, 'd' * 40
PREVIOUS = fixture_manifest()
TARGET = {key: PREVIOUS[key] for key in ('projectId', 'projectNumber', 'region')}
BASE = {'candidate': CANDIDATE, 'previousCandidate': PREVIOUS['sourceSha'], 'previousManifestKind': 'initial',
        'previousManifestGeneration': '17', 'previousManifestSha256': fingerprint(PREVIOUS),
        'appImageGeneration': '18', 'serviceImageGeneration': '19'}


def request(phase='prepare', **extra):
    return {**BASE, 'operation': phase, 'source': SOURCE, 'run': '1234',
            'actor': 'fixture[bot]', 'actorId': '300', **extra}


def environment():
    return {'GITHUB_ACTIONS': 'true', 'GITHUB_REPOSITORY': update.planner.REPOSITORY,
            'GITHUB_REPOSITORY_ID': '1458033181', 'GITHUB_REPOSITORY_OWNER_ID': '356692244',
            'GITHUB_REF': 'refs/heads/main', 'GITHUB_REF_PROTECTED': 'true', 'GITHUB_EVENT_NAME': 'workflow_dispatch',
            'GITHUB_RUN_ATTEMPT': '1', 'GITHUB_WORKFLOW_REF': update.WORKFLOW, 'GITHUB_SHA': SOURCE,
            'GITHUB_WORKFLOW_SHA': SOURCE, 'GITHUB_RUN_ID': '1234', 'GITHUB_ACTOR': 'fixture[bot]',
            'GITHUB_TRIGGERING_ACTOR': 'fixture[bot]', 'GITHUB_ACTOR_ID': '300',
            'DEV_UPDATE_DISPATCHER_LOGIN': 'fixture[bot]', 'DEV_UPDATE_DISPATCHER_ID': '300',
            'DEV_UPDATE_SOURCE': SOURCE, 'DEV_UPDATE_OPERATION': 'prepare', 'DEV_UPDATE_REQUEST': json.dumps(BASE)}


class EvidenceCloud(FakeCloud):
    def __init__(self):
        super().__init__(copy.deepcopy(PREVIOUS))
        self.identity = account(PREVIOUS, 'release')
        self.objects, self.current, self.records = {}, {}, []
        self.fail_after = None
        self.put(f"runtime-release/{PREVIOUS['sourceSha']}/manifest.json", '17', PREVIOUS)
        self.new_images(CANDIDATE, ('18', '19'), 'e')

    def new_images(self, candidate, generations, digest):
        for (group, components), generation in zip(update.image_ops.GROUPS.items(), generations):
            self.put(f'runtime-images/{candidate}/{group}/verified.json', generation,
                     {'status': 'build-verified', 'verified': True, 'sourceSha': candidate, 'components': components,
                      'images': {component: PREVIOUS['images'][component].split('@')[0] + '@sha256:' + digest * 64
                                 for component in components}})

    def put(self, path, generation, value):
        self.objects[path, generation] = update.planner.canonical(value)
        self.current[path] = generation

    def verify_target(self):
        pass

    def read(self, path, generation, _limit):
        return self.objects[path, generation]

    def append(self, path, value):
        key = update.RECEIPTS + path
        if key in self.current:
            raise update.planner.PlanCommandFailure('STORAGE_HTTP_412')
        generation = str(100 + len(self.records))
        self.put(key, generation, value)
        self.records.append((path, copy.deepcopy(value)))
        return generation

    def receipt_generation(self, path):
        return self.current.get(update.RECEIPTS + path)

    def run(self, *args):
        if args[:3] in (('run', 'services', 'update'), ('run', 'services', 'update-traffic')):
            phase = 'stage' if args[2] == 'update' else 'promote'
            # Every accepted external mutation must have durable recovery data.
            assert any(path.endswith('/' + phase + '-intent.json') for path, _ in self.records)
            result = super().run(*args)
            if self.fail_after is not None and len(self.writes()) >= self.fail_after:
                raise update.planner.PlanCommandFailure('FIXTURE_RESPONSE_LOST')
            return result
        return super().run(*args)


class PreflightSourceTests(unittest.TestCase):
    def run_phase(self, phase, candidate, proof, *, preflight=True):
        argv = ['dev_runtime_update.py'] + (['--preflight'] if preflight else [])
        values = request(phase, candidate=candidate, previousCandidate=update.approved.APPLICATION)
        with patch.object(update.sys, 'argv', argv), patch.object(update, 'context', return_value=values), \
                patch.object(update.planner, 'target', return_value=TARGET), \
                patch.object(update.protected, 'verify_owner_review'), patch.object(update, 'qualify_source', return_value=proof):
            return update.main()

    def test_approved_predecessor_is_fetched_before_cloud_access_from_depth_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repository, checkout = root / 'origin', root / 'runner'
            subprocess.run(['git', 'init', '-q', '-b', 'main', repository], check=True)
            source_file = repository / 'src/main.ts'
            source_file.parent.mkdir()

            def commit(contents):
                source_file.write_text(contents)
                subprocess.run(['git', 'add', 'src/main.ts'], cwd=repository, check=True)
                subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                                '-c', 'commit.gpgSign=false', 'commit', '-qm', contents], cwd=repository, check=True)
                return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repository, text=True).strip()

            predecessor = commit('original')
            candidate = commit('candidate')
            subprocess.run(['git', 'clone', '-q', '--depth=1', repository.as_uri(), checkout], check=True)
            proof = {update.drawing.APPROVED_PROOF: candidate}
            with chdir(checkout), patch.object(update.planner, 'credentials') as credentials:
                self.assertNotEqual(subprocess.run(['git', 'cat-file', '-e', predecessor], capture_output=True).returncode, 0)
                with patch.object(update.approved, 'APPLICATION', '0' * 40), redirect_stderr(io.StringIO()) as errors:
                    self.assertEqual(self.run_phase('prepare', candidate, proof, preflight=False), 2)
                self.assertEqual(json.loads(errors.getvalue())['stage'], 'protected_update_source')
                credentials.assert_not_called()
                with patch.object(update.approved, 'APPLICATION', predecessor):
                    self.assertEqual(self.run_phase('prepare', candidate, proof), 0)
                # The same reader that reconstructs build archives now sees the historical blobs.
                update.image_ops.images.stage_sources(checkout, root / 'staged', predecessor, ['src'], services=True)
                self.assertEqual((root / 'staged/src/main.ts').read_text(), 'original')
                self.assertEqual((checkout / 'src/main.ts').read_text(), 'candidate')
                self.assertEqual(subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(), candidate)

    def test_predecessor_fetch_is_limited_to_phases_that_rebuild_its_receipts(self):
        for phase, marker, expected in (
            ('stage', update.drawing.APPROVED_PROOF, [CANDIDATE, update.approved.APPLICATION]),
            ('promote', update.drawing.APPROVED_PROOF, [CANDIDATE]),
            ('prepare', update.drawing.DESIGN_PROOF, [CANDIDATE]),
            ('rollback', None, []), ('inspect', None, []),
        ):
            proof = {marker: CANDIDATE} if marker else None
            with self.subTest(phase=phase, marker=marker), patch.object(update.image_ops, 'fetch_candidate') as fetch:
                self.assertEqual(self.run_phase(phase, CANDIDATE, proof), 0)
                self.assertEqual([args.args[0] for args in fetch.call_args_list], expected)


class DocumentationPairTests(unittest.TestCase):
    def setUp(self):
        self.api = MagicMock()
        self.source = update.environment_github.DEV_ONLY_MERGED_SOURCE
        self.rows = []
        self.records = {}
        prefix = update.environment_github.PREFIX
        repo = {'id': 1458033181, 'full_name': update.planner.REPOSITORY}
        for run_id, job_id, event in update.DOCUMENTATION_RUNS:
            identity = {'name': 'Documentation references', 'head_sha': self.source,
                        'status': 'completed', 'conclusion': 'success'}
            self.rows.append({**identity, 'id': job_id, 'app': {'id': 15368},
                              'details_url': f'https://github.com/{repo["full_name"]}/actions/runs/{run_id}/job/{job_id}'})
            self.records[f'{prefix}/actions/jobs/{job_id}'] = {
                **identity, 'id': job_id, 'run_id': run_id, 'run_attempt': 1,
                'check_run_url': f'https://api.github.com/{prefix}/check-runs/{job_id}'}
            self.records[f'{prefix}/actions/runs/{run_id}'] = {
                **identity, 'id': run_id, 'run_attempt': 1, 'head_branch': 'main', 'event': event,
                'path': '.github/workflows/documentation.yml', 'repository': repo, 'head_repository': repo}
        self.api.pages.return_value = self.rows
        self.api.request.side_effect = self.records.__getitem__

    def passes(self):
        return update.merged_documentation_checks_pass(self.api, self.source)

    def test_both_exact_checks_required_and_unknown_or_missing_history_stops(self):
        self.assertTrue(self.passes())
        for rows in ([], self.rows[:1], self.rows[1:], [self.rows[0]] * 2,
                     self.rows + [{**self.rows[-1], 'id': 999, 'status': 'in_progress'}]):
            with self.subTest(ids=[row['id'] for row in rows]):
                self.api.pages.return_value = rows
                self.assertFalse(self.passes())

    def test_each_check_job_and_workflow_must_independently_authenticate(self):
        for row, (run_id, job_id, _) in zip(self.rows, update.DOCUMENTATION_RUNS):
            prefix = update.environment_github.PREFIX
            job = self.records[f'{prefix}/actions/jobs/{job_id}']
            run = self.records[f'{prefix}/actions/runs/{run_id}']
            for record, changes in (
                    (row, {'app': {'id': 1}, 'name': 'another', 'head_sha': SOURCE, 'details_url': 'other',
                           'status': 'in_progress', 'conclusion': 'failure'}),
                    (job, {'id': 1, 'run_id': 1, 'run_attempt': 2, 'check_run_url': 'other', 'name': 'another',
                           'head_sha': SOURCE, 'conclusion': 'skipped'}),
                    (run, {'id': 1, 'event': 'workflow_dispatch', 'head_branch': 'other', 'run_attempt': 2,
                           'repository': {}, 'head_repository': {}, 'path': '.github/workflows/test.yml',
                           'head_sha': SOURCE, 'status': 'in_progress', 'conclusion': 'failure'})):
                for field, invalid in changes.items():
                    with self.subTest(run=run_id, field=field), patch.dict(record, {field: invalid}):
                        self.assertFalse(self.passes())

    def test_merged_candidate_still_requires_every_other_check_and_full_ci(self):
        with patch.object(update.protected, 'current_main'), \
             patch.object(update.image_ops, 'verify_update_candidate', return_value='release'), \
             patch.object(update.environment_github, 'required_checks_pass', return_value=True) as others, \
             patch.object(update.ci_evidence, 'verify_full_ci', return_value={'full': True}) as full:
            r = request(candidate=self.source)
            self.assertEqual(update.qualify_source(r, self.api), {'full': True})
            rules = json.loads((update.image_ops.ROOT / 'ops/github-main-ruleset.json').read_text())
            remaining = [p for p in update.environment_github.required_checks(rules) if p != update.DOCUMENTATION_CHECK]
            others.assert_called_once_with(self.api, self.source, remaining)
            full.assert_called_once_with(self.api, self.source, 'release', None,
                                         review_profile_path=update.ci_evidence.RUNTIME_REVIEW_PROFILE)
            others.return_value = False
            with self.assertRaisesRegex(update.planner.DevError, 'REQUIRED_CHECKS_NOT_VERIFIED'):
                update.qualify_source(r, self.api)
            self.api.pages.return_value = self.rows[:1]
            with self.assertRaisesRegex(update.planner.DevError, 'DOCUMENTATION_PAIR_NOT_VERIFIED'):
                update.qualify_source(r, self.api)
            self.assertEqual(full.call_count, 1)


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.cloud = EvidenceCloud()
        self.provenance = patch.object(update.release, 'verify_build_receipts').start()
        self.current = patch.object(update.image_ops, 'verify_update_candidate', return_value='dev').start()
        self.review = patch.object(update.protected, 'verify_owner_review').start()
        self.addCleanup(patch.stopall)

    def prepare(self, values=None):
        values = values or request()
        result = update.execute(self.cloud, TARGET, values, {'fixture': 'full-CI'})
        return {**values, 'operation': 'stage', 'run': '1235',
                **{key: result[key] for key in update.MANIFEST_FIELDS}}

    def stage(self):
        values = self.prepare()
        result = update.execute(self.cloud, TARGET, values, {'fixture': 'full-CI'})
        return {**values, 'operation': 'promote', 'run': '1236',
                **{key: result[key] for key in update.STAGE_FIELDS}}

    def run_record(self, values):
        return {'id': int(values['stageRunId']), 'path': update.WORKFLOW_PATH, 'head_sha': SOURCE,
                'head_branch': 'main', 'event': 'workflow_dispatch', 'run_attempt': 1,
                'status': 'completed', 'conclusion': 'success', 'repository': {'id': 1458033181},
                'head_repository': {'id': 1458033181}, 'actor': {'id': 300, 'login': 'fixture[bot]'},
                'display_title': f'DEV update stage {CANDIDATE} on {SOURCE}'}

    def test_current_source_distinct_bot_first_attempt_and_exact_inputs_fail_closed(self):
        env = environment()
        self.assertEqual(update.context(env)['candidate'], CANDIDATE)
        for field, bad in (('GITHUB_RUN_ATTEMPT', '2'), ('GITHUB_REF_PROTECTED', 'false'),
                           ('GITHUB_TRIGGERING_ACTOR', 'jzwyrzyk'), ('GITHUB_WORKFLOW_SHA', 'c' * 40),
                           ('GITHUB_REPOSITORY_ID', '1'), ('DEV_UPDATE_DISPATCHER_ID', '356692244')):
            with self.subTest(field=field), self.assertRaises(update.planner.DevError):
                update.context({**env, field: bad})
        for invalid in ({**BASE, 'profilePath': '/tmp/untrusted'}, {**BASE, 'candidate': 'main'},
                        {**BASE, 'appImageGeneration': 18}, {**BASE, 'candidate': BASE['previousCandidate']}):
            with self.subTest(value=invalid), self.assertRaises(update.planner.DevError):
                update.parse_request(json.dumps(invalid), 'prepare')

    def test_full_ci_uses_only_installed_runtime_profile_and_required_checks(self):
        api = object()
        with patch.object(update.protected, 'current_main'), \
             patch.object(update.environment_github, 'required_checks_pass', return_value=True), \
             patch.object(update.ci_evidence, 'verify_full_ci', return_value={'full': True}) as verify:
            self.assertEqual(update.qualify_source(request(), api), {'full': True})
            verify.assert_called_once_with(api, CANDIDATE, 'dev', 226,
                                          review_profile_path=update.ci_evidence.RUNTIME_REVIEW_PROFILE)
        with patch.object(update.protected, 'current_main'), \
             patch.object(update.environment_github, 'required_checks_pass', return_value=False), \
             patch.object(update.ci_evidence, 'verify_full_ci') as verify, self.assertRaises(update.planner.DevError):
            update.qualify_source(request(), api)
        verify.assert_not_called()

    def test_merged_release_uses_complete_exact_source_ci_and_rechecks_identity(self):
        api = object()
        candidate = update.environment_github.DEV_ONLY_MERGED_SOURCE
        self.addCleanup(patch.stopall)
        patch.object(update, 'merged_documentation_checks_pass', return_value=True).start()
        self.current.return_value = 'release'
        with patch.object(update.protected, 'current_main'), \
             patch.object(update.environment_github, 'required_checks_pass', return_value=True), \
             patch.object(update.ci_evidence, 'verify_full_ci', return_value={'full': True}) as verify:
            self.assertEqual(update.qualify_source(request(candidate=candidate), api), {'full': True})
            verify.assert_called_once_with(api, candidate, 'release', None,
                                          review_profile_path=update.ci_evidence.RUNTIME_REVIEW_PROFILE)
            self.assertEqual(self.current.call_count, 2)
            self.current.side_effect = ['release', 'dev']
            with self.assertRaisesRegex(update.planner.DevError, 'SOURCE_CHANGED_DURING_CI'):
                update.qualify_source(request(candidate=candidate), api)
        self.current.side_effect = None
        self.current.return_value = 'release'
        with patch.object(update.protected, 'current_main'), \
             patch.object(update.environment_github, 'required_checks_pass', return_value=False), \
             patch.object(update.ci_evidence, 'verify_full_ci') as verify, self.assertRaises(update.planner.DevError):
            update.qualify_source(request(candidate=candidate), api)
        verify.assert_not_called()

    def test_config_provider_or_exact_receipt_changes_stop_before_writes(self):
        with self.assertRaisesRegex(update.planner.DevError, 'DIGEST_MISMATCH'):
            update.execute(self.cloud, TARGET, request(previousManifestSha256='0' * 64))
        altered = copy.deepcopy(PREVIOUS)
        altered['coachEnvironment']['FACTORY_NARRATION_APPROVED'] = 'true'
        self.cloud.put(f"runtime-release/{PREVIOUS['sourceSha']}/manifest.json", '17', altered)
        with self.assertRaisesRegex(update.planner.DevError, 'PAID_CAPABILITIES'):
            update.execute(self.cloud, TARGET, request(previousManifestSha256=fingerprint(altered)))
        self.assertEqual(self.cloud.records, [])
        self.assertEqual(self.cloud.writes(), [])

    def test_prepare_stage_promote_then_next_baseline_are_image_only_and_receipted(self):
        values = self.stage()
        self.assertEqual(len(self.cloud.writes()), 4)
        intent = next(payload for path, payload in self.cloud.records if path.endswith('/stage-intent.json'))
        self.assertEqual(set(intent['before']), set(update.release.ORDER))
        for component in update.release.ORDER:
            self.assertEqual(intent['before'][component]['traffic'], {service(component) + '-old': 100})
            self.assertEqual(self.cloud.services[service(component)]['status']['traffic'],
                             [{'revisionName': service(component) + '-old', 'percent': 100}])
        with patch.object(update.image_ops, 'github', return_value=self.run_record(values)):
            result = update.execute(self.cloud, TARGET, values)
        self.assertEqual(result['status'], 'DEV_UPDATE_PROMOTED')
        self.assertFalse(result['authenticatedJourneysVerified'])
        self.assertFalse(result['rollbackAfterPromotionAllowed'])
        self.assertEqual(len(self.cloud.writes()), 8)
        self.cloud.new_images('f' * 40, ('21', '22'), '9')
        following = request(candidate='f' * 40, previousCandidate=CANDIDATE, previousManifestKind='update',
                            previousManifestGeneration=values['manifestGeneration'], previousManifestSha256=values['manifestSha256'],
                            appImageGeneration='21', serviceImageGeneration='22', run='1237')
        result = update.execute(self.cloud, TARGET, following)
        self.assertEqual(result['status'], 'DEV_UPDATE_PREPARED')
        self.assertEqual(len(self.cloud.writes()), 8)

    def test_lost_stage_response_retains_full_baseline_and_cannot_retry(self):
        values = self.prepare()
        self.cloud.fail_after = 1
        with self.assertRaisesRegex(update.planner.PlanCommandFailure, 'RESPONSE_LOST'):
            update.execute(self.cloud, TARGET, values)
        self.assertIsNotNone(self.cloud.receipt_generation(CANDIDATE + '/stage-intent.json'))
        self.assertIsNone(self.cloud.receipt_generation(CANDIDATE + '/stage-verified.json'))
        count = len(self.cloud.writes())
        with self.assertRaises(update.planner.DevError):
            update.execute(self.cloud, TARGET, {**values, 'run': '9999'})
        self.assertEqual(len(self.cloud.writes()), count)
        observed = update.execute(self.cloud, TARGET, request('inspect'))
        self.assertFalse(observed['retryAuthorized'])
        self.assertEqual(set(observed['savedBaseline']), set(update.release.ORDER))
        self.assertEqual(observed['services'][update.release.ORDER[0]]['latestIdentity'], 'candidate')
        self.assertEqual({v['identity'] for row in observed['services'].values() for v in row['traffic'].values()}, {'baseline'})

    def test_any_promotion_intent_blocks_unsafe_old_reader_and_parent_session_rollback(self):
        values = self.stage()
        self.cloud.fail_after = 5
        with patch.object(update.image_ops, 'github', return_value=self.run_record(values)):
            with self.assertRaisesRegex(update.planner.PlanCommandFailure, 'RESPONSE_LOST'):
                update.execute(self.cloud, TARGET, values)
            count = len(self.cloud.writes())
            for phase in ('promote', 'rollback'):
                with self.subTest(phase=phase), self.assertRaises((update.planner.DevError, update.planner.PlanCommandFailure)):
                    update.execute(self.cloud, TARGET, {**values, 'operation': phase, 'run': '9999'})
            self.assertEqual(len(self.cloud.writes()), count)
        observed = update.execute(self.cloud, TARGET, request('inspect'))
        self.assertEqual({v['identity'] for row in observed['services'].values() for v in row['traffic'].values()},
                         {'baseline', 'candidate'})
        self.assertIn('separately reviewed', observed['recovery'])

    def test_pre_promotion_retirement_has_no_runtime_write_and_is_not_a_new_baseline(self):
        values = self.stage()
        count = len(self.cloud.writes())
        with patch.object(update.image_ops, 'github', return_value=self.run_record(values)):
            result = update.execute(self.cloud, TARGET, {**values, 'operation': 'rollback'})
            self.assertEqual(result['status'], 'DEV_UPDATE_STAGE_RETIRED')
            with self.assertRaisesRegex(update.planner.DevError, 'ALREADY_RETIRED'):
                update.execute(self.cloud, TARGET, {**values, 'run': '9999'})
        self.assertEqual(len(self.cloud.writes()), count)
        with self.assertRaises(update.planner.DevError):
            update.verify_baseline(PREVIOUS, self.cloud)
        self.assertIn('Retirement', result['recoveryPolicy'])

    def test_stage_receipt_must_bind_immutable_object_successful_run_and_owner_approval(self):
        values = self.stage()
        previous, manifest, _ = update.load_inputs(self.cloud, TARGET, values)
        for changed in ({'run_attempt': 2}, {'conclusion': 'failure'}, {'head_sha': 'f' * 40},
                        {'path': '.github/workflows/other.yml'}, {'actor': {'id': 1, 'login': 'fixture[bot]'}}):
            with self.subTest(changed=changed), self.assertRaisesRegex(update.planner.DevError, 'SUCCESSFUL_STAGE'):
                update.bind_stage(self.cloud, values, manifest, previous,
                                  fetch=lambda _: {**self.run_record(values), **changed})
        with self.assertRaisesRegex(update.planner.DevError, 'DIGEST_MISMATCH'):
            update.bind_stage(self.cloud, {**values, 'stageSha256': '0' * 64}, manifest, previous)


class ServingPredecessorPreparationTests(unittest.TestCase):
    def setUp(self):
        self.previous = {**PREVIOUS, 'sourceSha': update.approved_recovery.CANDIDATE}
        self.cloud = EvidenceCloud()
        prefix = self.previous['sourceSha'] + '/'
        names = {*update.approved_recovery.OBJECTS, update.approved_recovery.INTENT,
                 update.approved_recovery.APP_INTENT, 'stage-verified', 'promote-intent', 'promote-verified'}
        self.journal = {}
        for index, name in enumerate(sorted(names), 1):
            record = self.previous if name == 'manifest' else {'object': name}
            generation = str(index)
            self.cloud.put(update.RECEIPTS + prefix + name + '.json', generation, record)
            self.journal[name] = {'generation': generation, 'sha256': update.planner.digest(record)}
        manifest = self.journal['manifest']
        self.request = {'previousCandidate': self.previous['sourceSha'], 'previousManifestKind': 'update',
                        'previousManifestGeneration': manifest['generation'], 'previousManifestSha256': manifest['sha256']}
        self.services = {}
        self.fresh = {}
        for component in update.release.ORDER:
            rev = service(component) + '-reviewed'
            version = {'uid': 'trusted-' + component, 'generation': '13'}
            image = self.previous['images'][component]
            runtime = update.planner.digest({'runtime': component})
            self.services[component] = {'latestRevision': rev, 'latestImage': image, 'resourceVersion': version,
                                        'traffic': {rev: {'runtimeSha256': runtime}}}
            self.fresh[component] = {'revision': rev, 'image': image, 'traffic': {rev: 100}, 'runtimeSha256': runtime,
                                     'resourceVersion': {**version, 'resourceVersion': 'fresh-read-token'}}
        self.enterContext(patch.object(update, 'original_serving_311', return_value={'objects': self.journal, 'services': self.services}))
        self.enterContext(patch.object(update.release, 'preflight', return_value={service(c) for c in update.release.ORDER}))
        self.before = self.enterContext(patch.object(update.drawing, 'before_stage', side_effect=lambda _c, _p, name: self.fresh[name]))

    def check(self):
        update.verify_baseline(self.previous, self.cloud, request=self.request)

    def test_sealed_history_and_all_four_serving_services_required(self):
        self.check()
        self.assertEqual([call.args[2] for call in self.before.call_args_list], list(update.release.ORDER))
        for key, value in [('previousCandidate', CANDIDATE), ('previousManifestKind', 'initial'),
                           ('previousManifestGeneration', '777'), ('previousManifestSha256', '0' * 64)]:
            with self.subTest(field=key), patch.dict(self.request, {key: value}), self.assertRaisesRegex(update.planner.DevError, 'MANIFEST_CHANGED'):
                self.check()
        prefix = update.RECEIPTS + self.previous['sourceSha'] + '/'
        for name in ['rollback-intent', 'rollback-verified']:
            with self.subTest(name=name), patch.dict(self.cloud.current, {prefix + name + '.json': '99'}), self.assertRaisesRegex(update.planner.DevError, 'RETIRED'):
                self.check()
        for name, ref in self.journal.items():
            full = prefix + name + '.json'
            with self.subTest(object=name), patch.dict(self.cloud.current, {full: '777'}), self.assertRaisesRegex(update.planner.DevError, 'GENERATION_CHANGED'):
                self.check()
            with self.subTest(bytes=name), patch.dict(self.cloud.objects, {(full, ref['generation']): b'{}'}), self.assertRaisesRegex(update.planner.DevError, 'OBJECT_DIGEST_MISMATCH'):
                self.check()
        self.assertEqual(self.cloud.records, [])

    def test_successor_prepare_cannot_append_an_intent_with_the_wrong_journal(self):
        req = {**BASE, **self.request, 'previousManifestGeneration': '777', 'source': SOURCE,
               'run': '51', 'operation': 'prepare'}
        with patch.object(update, 'load_inputs', return_value=(self.previous, {}, [])), self.assertRaisesRegex(update.planner.DevError, 'MANIFEST_CHANGED'):
            update.execute(self.cloud, TARGET, req)
        self.assertEqual(self.cloud.records, [])

    def test_live_configuration_replacement_or_partial_traffic_holds_preparation(self):
        for name, state in self.fresh.items():
            for key, value in [('revision', 'other'), ('image', 'different'), ('traffic', {state['revision']: 99}),
                               ('runtimeSha256', '0' * 64), ('resourceVersion', {**state['resourceVersion'], 'uid': 'new'}),
                               ('resourceVersion', {**state['resourceVersion'], 'generation': '14'})]:
                with self.subTest(component=name, field=key), patch.dict(state, {key: value}), self.assertRaisesRegex(update.planner.DevError, 'SERVING_PREDECESSOR_CHANGED'):
                    self.check()
        self.assertEqual(self.cloud.records, [])


class AuthorityTests(unittest.TestCase):
    def cloud(self, phase='stage'):
        with patch.object(update.planner, 'account_token', return_value='fixture-token'):
            return update.Cloud(TARGET, request(phase))

    def test_command_transport_blocks_config_iam_secret_payload_and_wrong_phase(self):
        cloud = self.cloud()
        allowed = ('run', 'services', 'update', 'jems-dev-app', '--region', TARGET['region'], '--image',
                   PREVIOUS['images']['app'], '--no-traffic', '--revision-suffix', 'fixture')
        with patch.object(update.image_ops.Cloud, 'run') as run, patch.object(update.image_ops, 'verify_update_candidate') as current:
            for args in (('secrets', 'versions', 'access', '1'), ('run', 'deploy', 'jems-dev-app'),
                         (*allowed, '--set-env-vars', 'DANGEROUS=true'),
                         (*allowed[:3], 'other-service', *allowed[4:]),
                         ('run', 'services', 'update-traffic', 'jems-dev-app', '--region', TARGET['region'], '--to-revisions', 'old=100')):
                with self.subTest(args=args), self.assertRaises(update.planner.DevError):
                    cloud.run(*args)
            run.assert_not_called()
            current.assert_not_called()
            cloud.run(*allowed)
            run.assert_called_once_with(*allowed)
            current.assert_called_once_with(cloud.request)
        with patch.object(update.image_ops.Cloud, 'run') as run, self.assertRaises(update.planner.DevError):
            self.cloud('rollback').run(*allowed)
        run.assert_not_called()

    def test_effective_probes_reject_inherited_secret_or_deletion_authority_without_payload_read(self):
        cloud = self.cloud()
        def probe(_cloud, endpoint, method, body=None):
            if 'run.googleapis.com' in endpoint:
                granted = ['run.services.get', 'run.services.getIamPolicy', 'run.services.update']
            elif 'iam.googleapis.com' in endpoint:
                granted = ['iam.serviceAccounts.actAs']
            elif 'secretmanager.googleapis.com' in endpoint:
                granted = ['secretmanager.versions.get']
            elif 'cloudresourcemanager' in endpoint:
                granted = ['resourcemanager.projects.get']
            else:
                granted = ['storage.buckets.get']
            return {'permissions': granted}
        with patch.object(update, 'load_previous', return_value=PREVIOUS), \
             patch.object(update.access.Cloud, 'iam_request', side_effect=probe) as checks:
            cloud.verify_effective_access()
            self.assertEqual(checks.call_count, 14)
            self.assertTrue(all(':testIamPermissions' in call.args[1] or '/iam/testPermissions?' in call.args[1]
                                for call in checks.call_args_list))
        for forbidden in ('secretmanager.versions.access', 'storage.objects.delete'):
            def broad(*args):
                result = probe(*args)
                if (forbidden.startswith('secretmanager') and 'secretmanager.googleapis.com' in args[1]) or (
                        forbidden.startswith('storage') and 'storage.googleapis.com' in args[1]):
                    result['permissions'].append(forbidden)
                return result
            with self.subTest(permission=forbidden), patch.object(update, 'load_previous', return_value=PREVIOUS), \
                 patch.object(update.access.Cloud, 'iam_request', side_effect=broad), self.assertRaises(update.planner.DevError):
                cloud.verify_effective_access()


if __name__ == '__main__':
    unittest.main()
