"""The collated feedback release stages only from the exact promoted df96 baseline."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import dev_runtime_update as update
from dev_contract import fingerprint, service
import test_dev_stage_recovery as fixtures


drawing = update.drawing
CANDIDATE = 'e' * 40
STAGE_RUN = '92000000001'
ARCHIVE = 'sha256:' + '1' * 64
PROOF = {
    drawing.FEEDBACK_PROOF: CANDIDATE, 'sourceHeadSha': CANDIDATE,
    'testedSha': CANDIDATE, 'runAttempt': 1, 'runId': 120,
    'receiptArtifactId': 456, 'receiptArchiveSha256': ARCHIVE,
    'drawingReopenRegressions': {
        'suiteId': 'creation-art', 'runId': 120, 'receiptArtifactId': 456,
        'receiptArchiveSha256': ARCHIVE,
        'commands': [['node', 'tests/sketch-recovery.cjs'],
                     ['node', 'tests/crayon-revision-browser.cjs']],
    },
}


class ExactFeedbackPredecessor(unittest.TestCase):
    def test_production_pins(self):
        self.assertEqual(drawing.FEEDBACK_PROOF, 'mobileFeedbackRelease')
        self.assertEqual(drawing.FEEDBACK_PREVIOUS, 'df96ff7c28aa23c39c3436b63ab71fe23daf0325')
        self.assertEqual(drawing.FEEDBACK_PREVIOUS_GENERATION, '1796164463981564')
        self.assertEqual(drawing.FEEDBACK_PREVIOUS_MANIFEST,
                         '60dd5b7f0198568efb287fbba4a63e1195dcbce085b909ef16c401c2633c8307')
        for component in update.release.ORDER:
            self.assertEqual(service(component) + '-d' + drawing.FEEDBACK_PREVIOUS[:8]
                             + drawing.FEEDBACK_PREVIOUS_MANIFEST[:8],
                             service(component) + '-ddf96ff7c60dd5b7f')


class FeedbackUpdate(unittest.TestCase):
    def setUp(self):
        _, self.previous = fixtures.synthetic_manifests()
        self.previous['sourceSha'] = drawing.FEEDBACK_PREVIOUS
        self.manifest = deepcopy(self.previous)
        self.manifest['sourceSha'] = CANDIDATE
        for component in ('app', 'coach', 'sandbox'):
            self.manifest['images'][component] = self.previous['images'][component][:-64] + '8' * 64
        self.cloud = fixtures.RetiredRevisionCloud(self.previous, self.manifest['images'])
        self.cloud.original_generations = {}
        self.start(patch.object(drawing, 'FEEDBACK_PREVIOUS_MANIFEST', fingerprint(self.previous)))
        for component in update.release.ORDER:
            raw = self.cloud.services[service(component)]
            name = drawing.revision_name(self.previous, component)
            raw['status'].update(latestCreatedRevisionName=name, latestReadyRevisionName=name,
                                 traffic=[{'revisionName': name, 'percent': 100}])
            self.cloud.remember_revision(raw)
        self.previous_path = 'runtime-updates/' + drawing.FEEDBACK_PREVIOUS + '/manifest.json'
        self.cloud.put(self.previous_path, drawing.FEEDBACK_PREVIOUS_GENERATION, self.previous)
        self.req = {
            'candidate': CANDIDATE, 'previousCandidate': drawing.FEEDBACK_PREVIOUS,
            'previousManifestKind': 'update',
            'previousManifestGeneration': drawing.FEEDBACK_PREVIOUS_GENERATION,
            'previousManifestSha256': fingerprint(self.previous),
            'appImageGeneration': '10', 'serviceImageGeneration': '11',
            'source': fixtures.OPERATOR, 'actor': fixtures.BOT, 'actorId': fixtures.BOT_ID,
        }
        for (group, components), generation in zip(update.image_ops.GROUPS.items(), ('10', '11')):
            self.cloud.put(f'runtime-images/{CANDIDATE}/{group}/verified.json', generation, {
                'status': 'build-verified', 'verified': True, 'sourceSha': CANDIDATE,
                'components': components,
                'images': {component: self.manifest['images'][component] for component in components},
            })
        repository = {'id': 1458033181, 'full_name': update.planner.REPOSITORY}
        self.stage_run = {
            'id': int(STAGE_RUN), 'path': update.WORKFLOW_PATH, 'head_sha': fixtures.OPERATOR,
            'head_branch': 'main', 'event': 'workflow_dispatch', 'run_attempt': 1,
            'status': 'completed', 'conclusion': 'success',
            'repository': repository, 'head_repository': repository,
            'actor': {'id': int(fixtures.BOT_ID), 'login': fixtures.BOT},
            'display_title': f'DEV update stage {CANDIDATE} on {fixtures.OPERATOR}',
        }
        self.start(patch.object(update.image_ops, 'github',
                               side_effect={'actions/runs/' + STAGE_RUN: self.stage_run}.__getitem__))
        self.identity = self.start(patch.object(update.environment_github, 'is_mobile_feedback_merge',
                                               return_value=True))
        self.reviewed = self.start(patch.object(update.environment_github, 'reviewed_dev_repair',
                                               return_value=True))
        self.owner = self.start(patch.object(update.protected, 'verify_owner_review'))
        self.start(patch.object(update.image_ops, 'verify_update_candidate', return_value='release'))
        self.start(patch.object(update.release, 'verify_build_receipts'))
        self.start(patch.object(update.protected, 'current_main'))

    def start(self, context):
        self.addCleanup(context.stop)
        return context.start()

    def execute(self, phase, *, proof=PROOF, run=STAGE_RUN, **extra):
        return update.execute(self.cloud, fixtures.TARGET,
                              {**self.req, 'operation': phase, 'run': run, **extra}, proof)

    def prepare(self):
        result = self.execute('prepare', run='92000000000')
        self.req.update({key: result[key] for key in update.MANIFEST_FIELDS})

    def stage(self):
        self.prepare()
        result = self.execute('stage')
        return {key: result[key] for key in update.STAGE_FIELDS}

    def assert_no_promotion(self, writes):
        self.assertEqual(self.cloud.writes(), writes)
        self.assertIsNone(self.cloud.receipt_generation(CANDIDATE + '/promote-intent.json'))

    def test_prepare_stage_read_only_inspect_and_owner_gated_promote(self):
        fields = self.stage()
        self.assertEqual([write[3] for write in self.cloud.writes()], [service('coach'), service('app')])
        self.assertTrue(all('--no-traffic' in write for write in self.cloud.writes()))
        before_inspect = {name: deepcopy(getattr(self.cloud, name))
                          for name in ('objects', 'current', 'records')}
        writes = list(self.cloud.writes())
        observed = self.execute('inspect', proof=None)
        self.assertFalse(observed['retryAuthorized'])
        self.assertEqual(set(observed['services']), set(update.release.ORDER))
        for component, row in observed['services'].items():
            original = drawing.revision_name(self.previous, component)
            self.assertTrue(row['configurationAndAccessVerified'])
            self.assertEqual(row['traffic'][original]['percent'], 100)
            self.assertEqual(row['latestIdentity'], 'candidate' if component in ('coach', 'app') else 'baseline')
        self.assertEqual(self.cloud.writes(), writes)
        for name, original in before_inspect.items():
            self.assertEqual(getattr(self.cloud, name), original)
        self.assertEqual(self.execute('promote', run='92000000002', **fields)['status'], 'DEV_UPDATE_PROMOTED')
        self.owner.assert_called_once_with(STAGE_RUN, environment=update.ENVIRONMENT)
        for component, row in self.execute('inspect', proof=None)['services'].items():
            manifest = self.manifest if component in ('coach', 'app') else self.previous
            name = drawing.revision_name(manifest, component)
            self.assertEqual(set(row['traffic']), {name})
            self.assertEqual(row['traffic'][name]['percent'], 100)
        with self.assertRaisesRegex(update.planner.DevError, 'POST_PROMOTION'):
            self.execute('rollback', proof=None, **fields)

    def test_missing_mixed_cross_candidate_or_incomplete_ci_proof_is_rejected(self):
        for bad in (
                None, {}, {drawing.PROOF: CANDIDATE}, {drawing.REOPEN_PROOF: CANDIDATE},
                {**PROOF, drawing.PROOF: CANDIDATE},
                {**PROOF, drawing.FEEDBACK_PROOF: drawing.FEEDBACK_PREVIOUS},
                {**PROOF, 'sourceHeadSha': drawing.FEEDBACK_PREVIOUS},
                {**PROOF, 'testedSha': drawing.FEEDBACK_PREVIOUS},
                {**PROOF, 'drawingReopenRegressions': {}},
                {**PROOF, 'runAttempt': True}, {**PROOF, 'runAttempt': 2},
                {**PROOF, 'receiptArtifactId': 999},
                {**PROOF, 'drawingReopenRegressions': {**PROOF['drawingReopenRegressions'], 'commands': []}}):
            with self.subTest(proof=bad), self.assertRaises(update.planner.DevError):
                self.execute('prepare', proof=bad)
        self.identity.return_value = False
        with self.assertRaisesRegex(update.planner.DevError, 'MERGE_REQUIRED'):
            self.execute('prepare')
        self.assertEqual(self.cloud.records, [])
        self.assertEqual(self.cloud.writes(), [])

    def test_changed_baseline_generation_hash_kind_source_or_ready_pointer_is_rejected(self):
        self.cloud.put(self.previous_path, '111', self.previous)
        self.cloud.put('runtime-release/' + drawing.FEEDBACK_PREVIOUS + '/manifest.json',
                       drawing.FEEDBACK_PREVIOUS_GENERATION, self.previous)
        for changes in ({'previousManifestGeneration': '111'}, {'previousManifestSha256': '1' * 64},
                        {'previousManifestKind': 'initial'}):
            with self.subTest(changes=changes), self.assertRaises(update.planner.DevError):
                self.execute('prepare', **changes)
        foreign = deepcopy(self.previous)
        foreign['sourceSha'] = drawing.REOPEN_PREVIOUS
        self.cloud.put('runtime-updates/' + foreign['sourceSha'] + '/manifest.json', '210', foreign)
        with self.assertRaisesRegex(update.planner.DevError, 'PREVIOUS_MANIFEST_CHANGED'):
            self.execute('prepare', previousCandidate=foreign['sourceSha'],
                         previousManifestSha256=fingerprint(foreign), previousManifestGeneration='210')
        self.cloud.services[service('gateway')]['status']['latestCreatedRevisionName'] = service('gateway') + '-foreign'
        with self.assertRaisesRegex(update.planner.DevError, 'SERVING_BASELINE_CHANGED'):
            self.execute('prepare')
        self.assertEqual(self.cloud.records, [])
        self.assertEqual(self.cloud.writes(), [])

    def test_sealed_prepare_is_required_before_stage(self):
        self.prepare()
        self.cloud.current.pop('runtime-updates/' + CANDIDATE + '/prepared.json')
        with self.assertRaisesRegex(update.planner.DevError, 'PREPARE_EVIDENCE_REQUIRED'):
            self.execute('stage')
        self.assertEqual(self.cloud.writes(), [])

    def test_substituted_ci_proof_cannot_replace_the_sealed_prepare(self):
        self.prepare()
        replaced = {**PROOF, 'receiptArtifactId': 999,
                    'drawingReopenRegressions': {**PROOF['drawingReopenRegressions'], 'receiptArtifactId': 999}}
        with self.assertRaisesRegex(update.planner.DevError, 'PREPARED_MANIFEST_CHANGED'):
            self.execute('stage', proof=replaced)
        self.assertEqual(self.cloud.writes(), [])

    def test_cross_candidate_substituted_ci_or_stage_source_cannot_promote(self):
        fields = self.stage()
        writes = list(self.cloud.writes())
        for bad in (
                None, {**PROOF, drawing.PROOF: CANDIDATE},
                {**PROOF, drawing.FEEDBACK_PROOF: drawing.FEEDBACK_PREVIOUS},
                {**PROOF, 'testedSha': drawing.FEEDBACK_PREVIOUS},
                {**PROOF, 'receiptArtifactId': 999,
                 'drawingReopenRegressions': {**PROOF['drawingReopenRegressions'], 'receiptArtifactId': 999}}):
            with self.subTest(proof=bad), self.assertRaises(update.planner.DevError):
                self.execute('promote', proof=bad, **fields)
        with patch.dict(self.stage_run, head_sha='f' * 40), self.assertRaisesRegex(
                update.planner.DevError, 'SUCCESSFUL_STAGE_RUN_REQUIRED'):
            self.execute('promote', **fields)
        self.assert_no_promotion(writes)

    def test_owner_review_denial_stops_before_traffic_intent(self):
        fields = self.stage()
        writes = list(self.cloud.writes())
        self.owner.side_effect = update.planner.DevError('OWNER_REVIEW_REQUIRED')
        with self.assertRaisesRegex(update.planner.DevError, 'OWNER_REVIEW_REQUIRED'):
            self.execute('promote', **fields)
        self.owner.assert_called_once_with(STAGE_RUN, environment=update.ENVIRONMENT)
        self.assert_no_promotion(writes)

    def test_lost_stage_response_cannot_retry_and_inspect_cannot_mutate(self):
        self.prepare()
        self.cloud.fail_after = 1
        with self.assertRaises(update.planner.PlanCommandFailure):
            self.execute('stage')
        self.cloud.fail_after = None
        writes = list(self.cloud.writes())
        with self.assertRaisesRegex(update.planner.DevError, 'STAGE_LATCH_CHANGED'):
            self.execute('stage')
        records = deepcopy(self.cloud.records)
        observed = self.execute('inspect', proof=None)
        self.assertFalse(observed['retryAuthorized'])
        self.assertFalse(observed['services']['coach']['configurationAndAccessVerified'])
        self.assertEqual(observed['services']['app']['latestIdentity'], 'baseline')
        self.assertNotIn('stage-verified', observed['objects'])
        self.assertEqual(self.cloud.writes(), writes)
        self.assertEqual(self.cloud.records, records)

    def test_revision_ready_and_service_uid_drift_block_promotion(self):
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
        self.assertFalse(self.execute('inspect', proof=None)['services']['coach']['configurationAndAccessVerified'])
        with self.assertRaisesRegex(update.planner.DevError, 'IDENTITY_CHANGED'):
            self.execute('promote', **fields)
        self.assert_no_promotion(writes)

    def test_premature_traffic_is_reported_and_cannot_promote(self):
        fields = self.stage()
        coach = self.cloud.services[service('coach')]
        coach['status']['traffic'] = [{'revisionName': coach['status']['latestCreatedRevisionName'], 'percent': 100}]
        writes = list(self.cloud.writes())
        observed = self.execute('inspect', proof=None)
        self.assertFalse(observed['retryAuthorized'])
        self.assertFalse(observed['services']['coach']['configurationAndAccessVerified'])
        self.assertTrue(observed['services']['app']['configurationAndAccessVerified'])
        with self.assertRaises(update.planner.DevError):
            self.execute('promote', **fields)
        self.assert_no_promotion(writes)

    def test_pre_promotion_retirement_requires_reviewed_merge_and_preserves_traffic(self):
        fields = self.stage()
        writes = list(self.cloud.writes())
        traffic = {name: deepcopy(raw['status']['traffic']) for name, raw in self.cloud.services.items()}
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
        self.assertEqual({name: raw['status']['traffic'] for name, raw in self.cloud.services.items()}, traffic)
        with self.assertRaisesRegex(update.planner.DevError, 'ALREADY_RETIRED'):
            self.execute('rollback', proof=None, **fields)


if __name__ == '__main__':
    unittest.main()
