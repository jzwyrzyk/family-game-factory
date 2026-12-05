"""Exercise the #294 runtime successor using #292's independent synthetic promotion and inspection."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import dev_approved_runtime_baseline as installed
import dev_promoted_design_baseline as verifier
import test_dev_promoted_design_baseline as first_release

update = verifier.update
NEW = 'a' * 40


class ApprovedRuntimeBaseline(unittest.TestCase):
    def setUp(self):
        prior = first_release.PromotedDesignBaseline()
        self.addCleanup(prior.doCleanups)
        prior.setUp()
        self.enterContext(patch.object(update.environment_github.dev_feedback, "FORWARD_BASE", NEW))
        witnesses, logs = prior.github_reports()
        self.report = verifier.export_github(witnesses, object(), prior.gh.__getitem__, logs.__getitem__)
        self.cloud = prior.cloud
        self.captured = self.report['baseline']
        entry = prior.fixture.entry
        self.previous = entry.manifest
        self.new = deepcopy(self.previous)
        self.new['sourceSha'] = NEW
        self.new['images'] = {c: uri[:-64] + '7' * 64 for c, uri in self.new['images'].items()}
        for (group, components), gen in zip(update.image_ops.GROUPS.items(), ('21', '22')):
            self.cloud.put(f'runtime-images/{NEW}/{group}/verified.json', gen,
                           {'status': 'build-verified', 'verified': True, 'sourceSha': NEW, 'components': components,
                            'images': {c: self.new['images'][c] for c in components}})
        self.proof = {**prior.fixture.proof, 'sourceHeadSha': NEW, 'testedSha': NEW, update.drawing.APPROVED_PROOF: NEW}
        del self.proof[update.drawing.DESIGN_PROOF]
        entry.release_marker.return_value = update.drawing.APPROVED_PROOF
        self.file = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'baseline.json'
        self.file.write_text(json.dumps(self.report))
        self.enterContext(patch.multiple(installed, APPLICATION=verifier.APPLICATION, CONTROLLER=verifier.CONTROLLER,
                                         RECORD=self.file, REVIEWED_SHA256=self.report['sha256']))
        manifest = self.captured['objects']['manifest']
        self.inputs = {'candidate': NEW, 'previousCandidate': verifier.APPLICATION, 'previousManifestKind': 'update',
                       'previousManifestGeneration': manifest['generation'], 'previousManifestSha256': manifest['sha256'],
                       'appImageGeneration': '21', 'serviceImageGeneration': '22', 'source': verifier.CONTROLLER,
                       'actor': verifier.ACTOR, 'actorId': verifier.ACTOR_ID}
        self.stage_run = '96000000001'
        prior.gh['actions/runs/' + self.stage_run] = {
            **entry.stage_run, 'id': int(self.stage_run), 'display_title': f'DEV update stage {NEW} on {verifier.CONTROLLER}'}
        original = entry.github.side_effect
        entry.github.side_effect = lambda path: prior.gh[path] if path in prior.gh else original(path)

    def execute(self, phase, **extra):
        return update.execute(self.cloud, self.new_target(), {**self.inputs, 'operation': phase, 'run': self.stage_run, **extra},
                              self.proof if phase not in ('inspect', 'rollback') else None)

    def new_target(self):
        return update.planner.target(update.planner.PROJECT_NUMBER)

    def stage(self):
        prepared = self.execute('prepare')
        self.inputs.update({k: prepared[k] for k in update.MANIFEST_FIELDS})
        staged = self.execute('stage')
        return {k: staged[k] for k in update.STAGE_FIELDS}

    def test_all_four_images_stage_at_zero_then_promote_from_captured_serving_revisions(self):
        fields = self.stage()
        inspected = self.execute('inspect')
        for c, state in inspected['services'].items():
            self.assertTrue(state['configurationAndAccessVerified'])
            self.assertEqual(set(state['traffic']), set(self.captured['services'][c]['traffic']))
        result = self.execute('promote', **fields)
        self.assertEqual(result['status'], 'DEV_UPDATE_PROMOTED')
        records = self.cloud.read(f'{update.RECEIPTS}{NEW}/promote-verified.json', result['receiptGeneration'], 100_000)
        self.assertEqual(json.loads(records)['designBaselineSha256'], self.report['sha256'])
        with self.assertRaisesRegex(update.planner.DevError, 'POST_PROMOTION'):
            self.execute('rollback', **fields)

    def test_absent_or_modified_review_and_current_drift_leave_no_new_intent(self):
        with patch.object(installed, 'REVIEWED_SHA256', None), self.assertRaisesRegex(update.planner.DevError, installed.HOLD):
            self.execute('prepare')
        self.file.write_text(json.dumps({**self.report, 'sha256': '0' * 64}))
        with self.assertRaisesRegex(update.planner.DevError, installed.HOLD):
            self.execute('prepare')
        self.file.write_text(json.dumps(self.report))
        raw = self.cloud.services[update.service('app')]
        with patch.dict(raw['metadata'], uid='foreign-service'), self.assertRaises(update.planner.DevError):
            self.execute('prepare')
        self.assertIsNone(self.cloud.receipt_generation(NEW + '/prepare-intent.json'))

    def test_runtime_and_provider_inputs_cannot_supply_or_activate_a_pin(self):
        with patch.object(installed, 'REVIEWED_SHA256', None):
            request = {k: self.inputs[k] for k in update.BASE_FIELDS}
            with self.assertRaisesRegex(update.planner.DevError, 'EXACT_INPUTS_REQUIRED'):
                update.parse_request(json.dumps({**request, 'designBaselineSha256': self.report['sha256']}), 'prepare')
            with patch.object(update.image_ops, 'repaired_ci', return_value=self.proof), self.assertRaisesRegex(
                    update.planner.DevError, installed.HOLD):
                update.qualify_source({**self.inputs, 'operation': 'provider-fund'}, api=object())
        with patch.object(update.image_ops, 'repaired_ci', return_value=self.proof), self.assertRaisesRegex(
                update.planner.DevError, 'PROVIDER_RELEASE_STATE_REQUIRED'):
            update.qualify_source({**self.inputs, 'operation': 'provider-fund'}, api=object())

    def test_prepromotion_retirement_retains_the_captured_serving_revisions(self):
        fields = self.stage()
        result = self.execute('rollback', **fields)
        self.assertEqual(result['status'], 'DEV_UPDATE_STAGE_RETIRED')
        for c, saved in self.captured['services'].items():
            raw = self.cloud.services[update.service(c)]
            self.assertEqual(raw['status']['traffic'], [{'revisionName': saved['revision'], 'percent': 100}])
        with self.assertRaisesRegex(update.planner.DevError, 'ALREADY_RETIRED'):
            self.execute('promote', **fields)

    def test_interrupted_stage_remains_observable_without_authorizing_another_mutation(self):
        prepared = self.execute('prepare')
        self.inputs.update({k: prepared[k] for k in update.MANIFEST_FIELDS})
        self.cloud.fail_after = len(self.cloud.writes()) + 1
        with self.assertRaises(update.planner.PlanCommandFailure):
            self.execute('stage')
        writes = list(self.cloud.writes())
        inspected = self.execute('inspect')
        self.assertFalse(inspected['retryAuthorized'])
        self.assertIn('stage-intent', inspected['objects'])
        self.assertNotIn('stage-verified', inspected['objects'])
        with self.assertRaises(update.planner.DevError):
            self.execute('stage')
        self.assertEqual(writes, self.cloud.writes())

    def test_all_new_stage_and_prepare_records_must_bind_the_independent_baseline(self):
        fields = self.stage()
        key = update.RECEIPTS + NEW + '/stage-verified.json'
        gen = self.cloud.current[key]
        row = json.loads(self.cloud.objects[key, gen])
        row['designBaselineSha256'] = '0' * 64
        # Even a consistent substituted stage object and caller-supplied reference cannot replace the baseline.
        raw = update.planner.canonical(row)
        substituted = {**fields, 'stageSha256': update.planner.digest(row)}
        with patch.dict(self.cloud.objects, {(key, gen): raw}), self.assertRaisesRegex(update.planner.DevError, 'PREDECESSOR_RECEIPT'):
            self.execute('promote', **substituted)
        self.assertIsNone(self.cloud.receipt_generation(NEW + '/promote-intent.json'))


if __name__ == '__main__':
    unittest.main()
