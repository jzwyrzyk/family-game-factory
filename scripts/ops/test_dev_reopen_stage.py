"""The second drawing repair must stage only from the named, promoted #276 manifest."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import dev_runtime_update as update
from dev_contract import fingerprint, service
from test_dev_stage_recovery import BOT, BOT_ID, OPERATOR, TARGET, RetiredRevisionCloud, synthetic_manifests


drawing = update.drawing
CANDIDATE = 'e' * 40
STAGE_RUN = '91000000001'
ARCHIVE = 'sha256:' + '1' * 64
PROOF = {
    drawing.REOPEN_PROOF: CANDIDATE, 'sourceHeadSha': CANDIDATE, 'testedSha': CANDIDATE, 'runAttempt': 1,
    'runId': 120, 'receiptArtifactId': 456, 'receiptArchiveSha256': ARCHIVE,
    'drawingReopenRegressions': {'suiteId': 'creation-art', 'runId': 120, 'receiptArtifactId': 456,
                                'receiptArchiveSha256': ARCHIVE,
                                'commands': [['node', 'tests/sketch-recovery.cjs'], ['node', 'tests/crayon-revision-browser.cjs']]},
}


class ExactPredecessor(unittest.TestCase):
    def test_production_pin(self):
        self.assertEqual(drawing.REOPEN_PREVIOUS, 'da181678b59aaa522bf20342a326743db97de724')
        self.assertEqual(drawing.REOPEN_PREVIOUS_GENERATION, '1796140435626022')
        self.assertEqual(drawing.REOPEN_PREVIOUS_MANIFEST, '074e67d24d8be06b02a6301e631cbde6d506d419deccd9cf82fab656e838cf4a')
        for component in update.release.ORDER:
            self.assertEqual(service(component) + '-d' + drawing.REOPEN_PREVIOUS[:8] + drawing.REOPEN_PREVIOUS_MANIFEST[:8],
                             service(component) + '-dda181678074e67d2')


class ReopenUpdate(unittest.TestCase):
    def setUp(self):
        _, self.previous = synthetic_manifests()
        self.previous['sourceSha'] = drawing.REOPEN_PREVIOUS
        self.manifest = deepcopy(self.previous)
        self.manifest['sourceSha'] = CANDIDATE
        for c in ('app', 'coach', 'sandbox'):
            self.manifest['images'][c] = self.previous['images'][c][:-64] + '8' * 64
        self.cloud = RetiredRevisionCloud(self.previous, self.manifest['images'])
        self.cloud.original_generations = {}
        self.start(patch.object(drawing, 'REOPEN_PREVIOUS_MANIFEST', fingerprint(self.previous)))
        for c in update.release.ORDER:
            raw = self.cloud.services[service(c)]
            name = drawing.revision_name(self.previous, c)
            raw['status'].update(latestCreatedRevisionName=name, latestReadyRevisionName=name,
                                 traffic=[{'revisionName': name, 'percent': 100}])
            self.cloud.remember_revision(raw)
        self.previous_path = 'runtime-updates/' + drawing.REOPEN_PREVIOUS + '/manifest.json'
        self.cloud.put(self.previous_path, drawing.REOPEN_PREVIOUS_GENERATION, self.previous)
        self.req = {'candidate': CANDIDATE, 'previousCandidate': drawing.REOPEN_PREVIOUS, 'previousManifestKind': 'update',
                    'previousManifestGeneration': drawing.REOPEN_PREVIOUS_GENERATION,
                    'previousManifestSha256': fingerprint(self.previous), 'appImageGeneration': '10', 'serviceImageGeneration': '11',
                    'source': OPERATOR, 'actor': BOT, 'actorId': BOT_ID}
        for (group, components), gen in zip(update.image_ops.GROUPS.items(), ('10', '11')):
            self.cloud.put(f'runtime-images/{CANDIDATE}/{group}/verified.json', gen, {
                'status': 'build-verified', 'verified': True, 'sourceSha': CANDIDATE, 'components': components,
                'images': {c: self.manifest['images'][c] for c in components}})
        repo = {'id': 1458033181, 'full_name': update.planner.REPOSITORY}
        run = {'id': int(STAGE_RUN), 'path': update.WORKFLOW_PATH, 'head_sha': OPERATOR, 'head_branch': 'main',
               'event': 'workflow_dispatch', 'run_attempt': 1, 'status': 'completed', 'conclusion': 'success',
               'repository': repo, 'head_repository': repo, 'actor': {'id': int(BOT_ID), 'login': BOT},
               'display_title': f'DEV update stage {CANDIDATE} on {OPERATOR}'}
        self.start(patch.object(update.image_ops, 'github', side_effect={'actions/runs/' + STAGE_RUN: run}.__getitem__))
        self.identity = self.start(patch.object(update.environment_github, 'is_drawing_reopen_merge', return_value=True))
        self.reviewed = self.start(patch.object(update.environment_github, 'reviewed_dev_repair', return_value=True))
        self.owner = self.start(patch.object(update.protected, 'verify_owner_review'))
        self.start(patch.object(update.image_ops, 'verify_update_candidate', return_value='release'))
        self.start(patch.object(update.release, 'verify_build_receipts'))
        self.start(patch.object(update.protected, 'current_main'))

    def start(self, ctx):
        self.addCleanup(ctx.stop)
        return ctx.start()

    def execute(self, phase, *, proof=PROOF, run=STAGE_RUN, **extra):
        return update.execute(self.cloud, TARGET, {**self.req, 'operation': phase, 'run': run, **extra}, proof)

    def prepare(self):
        result = self.execute('prepare', run='91000000000')
        self.req.update({k: result[k] for k in update.MANIFEST_FIELDS})

    def stage(self):
        self.prepare()
        result = self.execute('stage')
        return {k: result[k] for k in update.STAGE_FIELDS}

    def test_prepare_stage_inspect_promote(self):
        fields = self.stage()
        self.assertEqual([w[3] for w in self.cloud.writes()], [service('coach'), service('app')])
        self.assertTrue(all('--no-traffic' in w for w in self.cloud.writes()))
        result = self.execute('inspect', proof=None)
        self.assertFalse(result['retryAuthorized'])
        self.assertEqual(set(result['services']), set(update.release.ORDER))
        for c, row in result['services'].items():
            original = drawing.revision_name(self.previous, c)
            self.assertTrue(row['configurationAndAccessVerified'])
            self.assertEqual(row['traffic'][original]['percent'], 100)
            self.assertEqual(row['latestIdentity'], 'candidate' if c in ('coach', 'app') else 'baseline')
        result = self.execute('promote', run='91000000002', **fields)
        self.assertEqual(result['status'], 'DEV_UPDATE_PROMOTED')
        self.owner.assert_called_once_with(STAGE_RUN, environment=update.ENVIRONMENT)
        after = self.execute('inspect', proof=None)
        for c, row in after['services'].items():
            name = drawing.revision_name(self.manifest if c in ('coach', 'app') else self.previous, c)
            self.assertEqual(set(row['traffic']), {name})
            self.assertEqual(row['traffic'][name]['percent'], 100)
        with self.assertRaisesRegex(update.planner.DevError, 'POST_PROMOTION'):
            self.execute('rollback', proof=None, **fields)

    def test_wrong_reopen_proof_cannot_select_historical_stage(self):
        for bad in (None, {**PROOF, drawing.PROOF: CANDIDATE}, {drawing.PROOF: CANDIDATE,
                    'sourceHeadSha': CANDIDATE, 'testedSha': CANDIDATE, 'runAttempt': 1},
                    {**PROOF, drawing.REOPEN_PROOF: drawing.REOPEN_PREVIOUS}, {**PROOF, 'testedSha': drawing.REOPEN_PREVIOUS},
                    {**PROOF, 'drawingReopenRegressions': {}}, {**PROOF, 'runAttempt': True}):
            with self.subTest(proof=bad), self.assertRaises(update.planner.DevError):
                self.execute('prepare', proof=bad)
        self.identity.return_value = False
        with self.assertRaisesRegex(update.planner.DevError, 'REOPEN_MERGE_REQUIRED'):
            self.execute('prepare')
        self.assertEqual(self.cloud.records, [])
        self.assertEqual(self.cloud.writes(), [])

    def test_different_previous_manifest_and_different_ready_revision_are_rejected(self):
        self.cloud.put(self.previous_path, '111', self.previous)
        for changes in ({'previousManifestGeneration': '111'}, {'previousManifestSha256': '1' * 64}):
            with self.assertRaises(update.planner.DevError):
                self.execute('prepare', **changes)
        foreign = deepcopy(self.previous)
        foreign['sourceSha'] = update.dev_stage_revision.CANDIDATE
        self.cloud.put('runtime-updates/' + foreign['sourceSha'] + '/manifest.json', '210', foreign)
        with self.assertRaisesRegex(update.planner.DevError, 'PREVIOUS_MANIFEST_CHANGED'):
            self.execute('prepare', previousCandidate=foreign['sourceSha'], previousManifestSha256=fingerprint(foreign),
                         previousManifestGeneration='210')
        self.cloud.services[service('gateway')]['status']['latestCreatedRevisionName'] = service('gateway') + '-foreign'
        with self.assertRaisesRegex(update.planner.DevError, 'SERVING_BASELINE_CHANGED'):
            self.execute('prepare')
        self.assertEqual(self.cloud.records, [])

    def test_sealed_prepare_required_before_stage(self):
        self.prepare()
        self.cloud.current.pop('runtime-updates/' + CANDIDATE + '/prepared.json')
        with self.assertRaisesRegex(update.planner.DevError, 'PREPARE_EVIDENCE_REQUIRED'):
            self.execute('stage')
        self.assertEqual(self.cloud.writes(), [])

    def test_cross_candidate_promotion_or_substituted_ci_is_rejected(self):
        fields = self.stage()
        original = list(self.cloud.writes())
        for bad in ({**PROOF, drawing.PROOF: CANDIDATE}, {**PROOF, drawing.REOPEN_PROOF: drawing.REOPEN_PREVIOUS},
                    {**PROOF, 'receiptArtifactId': 999, 'drawingReopenRegressions': {**PROOF['drawingReopenRegressions'], 'receiptArtifactId': 999}}):
            with self.subTest(proof=bad), self.assertRaises(update.planner.DevError):
                self.execute('promote', proof=bad, **fields)
        self.assertEqual(self.cloud.writes(), original)
        self.assertIsNone(self.cloud.receipt_generation(CANDIDATE + '/promote-intent.json'))

    def test_lost_stage_response_stays_closed_and_inspection_is_read_only(self):
        self.prepare()
        self.cloud.fail_after = 1
        with self.assertRaises(update.planner.PlanCommandFailure):
            self.execute('stage')
        self.cloud.fail_after = None
        writes = list(self.cloud.writes())
        with self.assertRaisesRegex(update.planner.DevError, 'STAGE_LATCH_CHANGED'):
            self.execute('stage')
        observed = self.execute('inspect', proof=None)
        self.assertFalse(observed['retryAuthorized'])
        self.assertFalse(observed['services']['coach']['configurationAndAccessVerified'])
        self.assertEqual(observed['services']['app']['latestIdentity'], 'baseline')
        self.assertNotIn('stage-verified', observed['objects'])
        self.assertEqual(self.cloud.writes(), writes)

    def test_ready_or_identity_drift_blocks_promotion_and_marks_failed_inspection(self):
        fields = self.stage()
        coach = self.cloud.services[service('coach')]
        revision = self.cloud.revisions[coach['status']['latestCreatedRevisionName']]
        revision['status']['conditions'] = [{'type': 'Ready', 'status': 'False'}]
        writes = list(self.cloud.writes())
        self.assertFalse(self.execute('inspect', proof=None)['services']['coach']['configurationAndAccessVerified'])
        with self.assertRaisesRegex(update.planner.DevError, 'NOT_READY'):
            self.execute('promote', **fields)
        revision['status']['conditions'][0]['status'] = 'True'
        coach['metadata']['uid'] = 'replacement'
        with self.assertRaisesRegex(update.planner.DevError, 'IDENTITY_CHANGED'):
            self.execute('promote', **fields)
        self.assertEqual(self.cloud.writes(), writes)
        self.assertIsNone(self.cloud.receipt_generation(CANDIDATE + '/promote-intent.json'))

    def test_inspect_rejects_early_traffic_without_promotion_intent(self):
        self.stage()
        coach = self.cloud.services[service('coach')]
        coach['status']['traffic'] = [{'revisionName': coach['status']['latestCreatedRevisionName'], 'percent': 100}]
        writes = list(self.cloud.writes())
        observed = self.execute('inspect', proof=None)
        self.assertFalse(observed['retryAuthorized'])
        self.assertFalse(observed['services']['coach']['configurationAndAccessVerified'])
        self.assertTrue(observed['services']['app']['configurationAndAccessVerified'])
        self.assertEqual(self.cloud.writes(), writes)

    def test_retire_requires_actual_reviewed_merge_and_preserves_traffic(self):
        fields = self.stage()
        writes = list(self.cloud.writes())
        self.identity.return_value = False
        with self.assertRaisesRegex(update.planner.DevError, 'STAGE_SOURCE_CHANGED'):
            self.execute('rollback', proof=None, **fields)
        self.identity.return_value = True
        self.reviewed.return_value = False
        with self.assertRaisesRegex(update.planner.DevError, 'RETIREMENT_UNVERIFIED'):
            self.execute('rollback', proof=None, **fields)
        self.reviewed.return_value = True
        self.assertEqual(self.execute('rollback', proof=None, **fields)['status'], 'DEV_UPDATE_STAGE_RETIRED')
        self.assertEqual(self.cloud.writes(), writes)
