"""Fresh drawing rollout with actual zero-traffic pointer behavior and content-identical service images."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

import dev_runtime_update as update
from dev_contract import fingerprint, service
from test_dev_stage_recovery import BOT, BOT_ID, OPERATOR, TARGET, RetiredRevisionCloud, synthetic_manifests

DRAWING = 'd' * 40
STAGE_RUN = '90000000001'
PROOF = {'drawingSaveRelease': DRAWING, 'sourceHeadSha': DRAWING, 'testedSha': DRAWING, 'runAttempt': 1}


class FreshDrawingStage(TestCase):
    def setUp(self):
        _, self.previous = synthetic_manifests()
        self.manifest = deepcopy(self.previous)
        self.manifest['sourceSha'] = DRAWING
        for c in ('app', 'coach', 'sandbox'):
            self.manifest['images'][c] = self.previous['images'][c][:-64] + 'a' * 64
        self.cloud = RetiredRevisionCloud(self.previous, self.manifest['images'])
        self.cloud.original_generations = {}
        self.mock(update.dev_stage_revision, 'MANIFEST_SHA', new=fingerprint(self.previous))
        for c in update.release.ORDER:
            raw = self.cloud.services[service(c)]
            name = update.drawing.revision_name(self.previous, c)
            raw['status'].update(latestCreatedRevisionName=name, latestReadyRevisionName=name,
                                 traffic=[{'revisionName': name, 'percent': 100}])
            self.cloud.remember_revision(raw)
        self.baseline_path = f"runtime-updates/{self.previous['sourceSha']}/manifest.json"
        self.cloud.put(self.baseline_path, update.drawing.BASE_GENERATION, self.previous)
        self.base = {'source': OPERATOR, 'candidate': DRAWING, 'previousManifestKind': 'update',
                     'previousCandidate': self.previous['sourceSha'], 'previousManifestSha256': fingerprint(self.previous),
                     'previousManifestGeneration': update.drawing.BASE_GENERATION,
                     'appImageGeneration': '10', 'serviceImageGeneration': '11', 'actor': BOT, 'actorId': BOT_ID}
        for (group, components), gen in zip(update.image_ops.GROUPS.items(), ('10', '11')):
            self.cloud.put(f'runtime-images/{DRAWING}/{group}/verified.json', gen, {
                'status': 'build-verified', 'verified': True, 'sourceSha': DRAWING, 'components': components,
                'images': {c: self.manifest['images'][c] for c in components}})
        self.mock(update.release, 'verify_build_receipts')
        self.qualify = self.mock(update.image_ops, 'verify_update_candidate', return_value='release')
        self.main = self.mock(update.protected, 'current_main')
        repo = {'id': 1458033181, 'full_name': update.planner.REPOSITORY}
        run = {'id': int(STAGE_RUN), 'path': update.WORKFLOW_PATH, 'head_sha': OPERATOR, 'head_branch': 'main',
               'event': 'workflow_dispatch', 'run_attempt': 1, 'status': 'completed', 'conclusion': 'success',
               'repository': repo, 'head_repository': repo, 'actor': {'id': int(BOT_ID), 'login': BOT},
               'display_title': f'DEV update stage {DRAWING} on {OPERATOR}'}
        self.mock(update.image_ops, 'github', side_effect={'actions/runs/' + STAGE_RUN: run}.__getitem__)
        self.owner = self.mock(update.protected, 'verify_owner_review')
        self.identity = self.mock(update.environment_github, 'is_drawing_save_merge', return_value=True)
        self.auth = self.mock(update.environment_github, 'reviewed_dev_repair', return_value=True)
        prepared = self.execute('prepare', run='90000000000')
        self.base.update({k: prepared[k] for k in update.MANIFEST_FIELDS})

    def mock(self, owner, name, **options):
        context = patch.object(owner, name, **options)
        self.addCleanup(context.stop)
        return context.start()

    def execute(self, phase, *, run=STAGE_RUN, proof=PROOF, **extra):
        return update.execute(self.cloud, TARGET, {**self.base, 'operation': phase, 'run': run, **extra}, proof)

    def stage(self):
        result = self.execute('stage')
        return {k: result[k] for k in update.STAGE_FIELDS}

    def generation(self, name):
        return self.cloud.receipt_generation(DRAWING + '/' + name + '.json')

    def mutate_after(self, command, mutate):
        original = self.cloud.run
        def guarded(*args):
            result = original(*args)
            if args[:4] == command:
                mutate()
            return result
        self.mock(self.cloud, 'run', side_effect=guarded)

    def test_changed_and_unchanged_images_stage_and_promote(self):
        self.assertEqual([], self.cloud.writes())
        fields = self.stage()
        writes = self.cloud.writes()
        self.assertEqual([service('coach'), service('app')], [w[3] for w in writes])
        self.assertTrue(all('--no-traffic' in w for w in writes))
        for c in update.release.ORDER:
            state = self.cloud.services[service(c)]['status']
            self.assertEqual(state['traffic'], [{'revisionName': state['latestReadyRevisionName'], 'percent': 100}])
            self.assertEqual(state['latestReadyRevisionName'] != state['latestCreatedRevisionName'], c in ('coach', 'app'))
        result = self.execute('promote', run='90000000002', **fields)
        self.assertEqual(result['status'], 'DEV_UPDATE_PROMOTED')
        self.owner.assert_called_once_with(STAGE_RUN, environment=update.ENVIRONMENT)
        self.assertEqual([service('coach'), service('app')],
                         [w[3] for w in self.cloud.writes() if w[2] == 'update-traffic'])
        for raw in self.cloud.services.values():
            status = raw['status']
            self.assertEqual(status['traffic'], [{'revisionName': status['latestCreatedRevisionName'], 'percent': 100}])
        with self.assertRaisesRegex(update.planner.DevError, 'POST_PROMOTION'):
            self.execute('rollback', proof=None, **fields)

    def test_retirement_reauthenticates_and_preserves_baseline(self):
        fields = self.stage()
        self.identity.return_value = False
        with self.assertRaisesRegex(update.planner.DevError, 'STAGE_SOURCE_CHANGED'):
            self.execute('rollback', proof=None, **fields)
        self.identity.return_value = True
        self.auth.return_value = False
        with self.assertRaisesRegex(update.planner.DevError, 'RETIREMENT_UNVERIFIED'):
            self.execute('rollback', proof=None, **fields)
        self.auth.return_value = True
        writes = self.cloud.writes()
        self.assertEqual(self.execute('rollback', proof=None, **fields)['status'], 'DEV_UPDATE_STAGE_RETIRED')
        self.assertEqual(writes, self.cloud.writes())
        with self.assertRaisesRegex(update.planner.DevError, 'STAGE_ALREADY_RETIRED'):
            self.execute('promote', **fields)

    def test_wrong_predecessor_generation_or_existing_revision(self):
        self.cloud.put(self.baseline_path, '123', self.previous)
        with self.assertRaisesRegex(update.planner.DevError, 'PREVIOUS_MANIFEST_CHANGED'):
            self.execute('stage', previousManifestGeneration='123')
        self.cloud.services[service('app')]['status']['latestCreatedRevisionName'] = service('app') + '-unknown'
        with self.assertRaisesRegex(update.planner.DevError, 'SERVING_BASELINE_CHANGED'):
            self.stage()
        self.assertIsNone(self.generation('stage-intent'))
        self.assertEqual([], self.cloud.writes())

    def test_bound_proof_required_to_promote(self):
        fields = self.stage()
        with self.assertRaisesRegex(update.planner.DevError, 'RELEASE_EVIDENCE_CHANGED'):
            self.execute('promote', proof={**PROOF, 'sourceHeadSha': OPERATOR}, **fields)
        with self.assertRaisesRegex(update.planner.DevError, 'RELEASE_EVIDENCE_REQUIRED'):
            self.execute('promote', proof={'testedSha': DRAWING}, **fields)
        self.assertIsNone(self.generation('promote-intent'))

    def test_lost_response_leaves_intent_and_blocks_new_stage(self):
        self.cloud.fail_after = 1
        with self.assertRaisesRegex(update.planner.PlanCommandFailure, 'FIXTURE_RESPONSE_LOST'):
            self.stage()
        self.cloud.fail_after = None
        writes = self.cloud.writes()
        with self.assertRaisesRegex(update.planner.DevError, 'STAGE_LATCH_CHANGED'):
            self.stage()
        self.assertEqual(writes, self.cloud.writes())
        self.assertIsNone(self.generation('stage-verified'))

    def test_direct_image_digest_mismatch_stops_stage(self):
        def drift():
            name = self.cloud.services[service('coach')]['status']['latestCreatedRevisionName']
            self.cloud.revisions[name]['status']['imageDigest'] = self.previous['images']['coach']
        self.mutate_after(('run', 'services', 'update', service('coach')), drift)
        with self.assertRaisesRegex(update.planner.DevError, 'RESOLVED_IMAGE_CHANGED'):
            self.stage()
        self.assertEqual(len(self.cloud.writes()), 1)
        self.assertIsNone(self.generation('stage-verified'))

    def test_final_stage_reread_rejects_replaced_service(self):
        def drift():
            self.cloud.services[service('coach')]['metadata']['uid'] = 'replaced-after-stage'
        self.mutate_after(('run', 'services', 'update', service('app')), drift)
        with self.assertRaisesRegex(update.planner.DevError, 'SERVICE_IDENTITY_CHANGED'):
            self.stage()
        self.assertIsNone(self.generation('stage-verified'))

    def test_stage_intent_binds_saved_baseline(self):
        fields = self.stage()
        key = 'runtime-updates/' + DRAWING + '/stage-intent.json'
        gen = self.generation('stage-intent')
        intent = update.read_json(self.cloud, key, gen)
        intent['before']['gateway']['traffic'] = {}
        self.cloud.put(key, gen, intent)
        with self.assertRaisesRegex(update.planner.DevError, 'STAGE_INTENT_CHANGED'):
            self.execute('promote', **fields)
        self.assertIsNone(self.generation('promote-intent'))

    def test_late_promotion_drift_blocks_final_success(self):
        fields = self.stage()
        def drift():
            raw = self.cloud.services[service('coach')]
            raw['metadata']['generation'] += 1
            raw['status']['observedGeneration'] = raw['metadata']['generation']
        self.mutate_after(('run', 'services', 'update-traffic', service('app')), drift)
        with self.assertRaisesRegex(update.planner.DevError, 'FINAL_SPEC_GENERATION_CHANGED'):
            self.execute('promote', **fields)
        self.assertIsNone(self.generation('promote-verified'))
        self.assertIsNotNone(self.generation('promote-intent'))

    def test_drift_before_promotion_never_claims_traffic_intent(self):
        fields = self.stage()
        raw = self.cloud.services[service('app')]
        raw['status']['latestCreatedRevisionName'] = service('app') + '-foreign'
        writes = self.cloud.writes()
        with self.assertRaisesRegex(update.planner.DevError, 'CANDIDATE_SUPERSEDED'):
            self.execute('promote', **fields)
        self.assertEqual(self.cloud.writes(), writes)
        self.assertIsNone(self.generation('promote-intent'))

    def test_operator_drift_after_traffic_writes_preserves_intent_without_sealing_success(self):
        fields = self.stage()
        self.qualify.side_effect = ['release', update.planner.DevError('OPERATOR_CHANGED')]
        with self.assertRaisesRegex(update.planner.DevError, 'OPERATOR_CHANGED'):
            self.execute('promote', **fields)
        self.assertIsNotNone(self.generation('promote-intent'))
        self.assertIsNone(self.generation('promote-verified'))

    def test_retirement_checks_current_main_after_readback(self):
        fields = self.stage()
        self.main.side_effect = update.planner.DevError('OPERATOR_CHANGED')
        writes = self.cloud.writes()
        with self.assertRaisesRegex(update.planner.DevError, 'OPERATOR_CHANGED'):
            self.execute('rollback', proof=None, **fields)
        self.assertEqual(self.cloud.writes(), writes)
        self.assertIsNotNone(self.generation('rollback-intent'))
        self.assertIsNone(self.generation('rollback-verified'))

    def test_missing_positive_proof_cannot_fall_back_to_ordinary_stage(self):
        for phase in ('prepare', 'stage'):
            with self.subTest(phase=phase), self.assertRaisesRegex(update.planner.DevError, 'RELEASE_EVIDENCE_REQUIRED'):
                self.execute(phase, proof={'testedSha': DRAWING})
        self.assertIsNone(self.generation('stage-intent'))
        self.assertEqual([], self.cloud.writes())

    def test_prepare_requires_the_named_promoted_baseline_before_writing(self):
        raw = self.cloud.services[service('app')]
        other = service('app') + '-different-ready'
        raw['status'].update(latestCreatedRevisionName=other, latestReadyRevisionName=other,
                             traffic=[{'revisionName': other, 'percent': 100}])
        self.cloud.remember_revision(raw)
        records = list(self.cloud.records)
        with self.assertRaisesRegex(update.planner.DevError, 'SERVING_BASELINE_CHANGED'):
            self.execute('prepare')
        self.assertEqual(self.cloud.records, records)
        self.assertEqual([], self.cloud.writes())

    def test_spec_generation_gaps_are_allowed_after_effective_writes(self):
        def advance():
            raw = self.cloud.services[service('coach')]
            raw['metadata']['generation'] += 3
            raw['status']['observedGeneration'] = raw['metadata']['generation']
        self.mutate_after(('run', 'services', 'update', service('coach')), advance)
        fields = self.stage()
        self.mutate_after(('run', 'services', 'update-traffic', service('coach')), advance)
        self.assertEqual(self.execute('promote', **fields)['status'], 'DEV_UPDATE_PROMOTED')

    def test_effective_traffic_write_must_advance_staged_desired_state(self):
        fields = self.stage()
        def hold_generation():
            raw = self.cloud.services[service('coach')]
            raw['metadata']['generation'] -= 1
            raw['status']['observedGeneration'] = raw['metadata']['generation']
        self.mutate_after(('run', 'services', 'update-traffic', service('coach')), hold_generation)
        with self.assertRaisesRegex(update.planner.DevError, 'TRAFFIC_GENERATION_UNVERIFIED'):
            self.execute('promote', **fields)
        self.assertIsNone(self.generation('promote-verified'))
        self.assertEqual([service('coach')], [cmd[3] for cmd in self.cloud.writes() if cmd[2] == 'update-traffic'])

    def test_unchanged_generation_stays_bound_during_traffic_readback(self):
        fields = self.stage()
        def drift():
            raw = self.cloud.services[service('gateway')]
            raw['metadata']['generation'] += 1
            raw['status']['observedGeneration'] = raw['metadata']['generation']
        self.mutate_after(('run', 'services', 'update-traffic', service('app')), drift)
        with self.assertRaisesRegex(update.planner.DevError, 'UNVERIFIED_SPEC_GENERATION'):
            self.execute('promote', **fields)
        self.assertIsNone(self.generation('promote-verified'))
