"""Original stage, interrupted promotion, protected inspection and app-only completion."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import dev_interrupted_promotion_completion as forward
import dev_runtime_update as update
import test_dev_synthetic_stage_recovery as synthetic


class ForwardCompletionTests(unittest.TestCase):
    def setUp(self):
        # Exercise the same stage, named revision and journal implementation as the original run.
        setup = synthetic.SyntheticIncident()
        self.addCleanup(setup.doCleanups)
        setup.setUp()
        self.setup = setup
        self.cloud = setup.cloud
        staged = update.execute(self.cloud, synthetic.TARGET, setup.stage, setup.proof)
        self.cloud_run = self.cloud.run

        def fail_before_app(*args):
            if args[:4] == ('run', 'services', 'update-traffic', 'jems-dev-app'):
                raise update.planner.DevError('FIXTURE_SOURCE_READ_FAILED')
            return self.cloud_run(*args)

        with patch.object(self.cloud, 'run', side_effect=fail_before_app), self.assertRaisesRegex(
                update.planner.DevError, 'SOURCE_READ_FAILED'):
            setup.promote(staged)
        self.inspection = update.execute(self.cloud, synthetic.TARGET, setup.inspect_request)
        self.initial_writes = deepcopy(self.cloud.writes())
        self.request = {**setup.stage, 'operation': 'promote', 'source': 'd' * 40, 'run': '50000000004',
                        **{k: staged[k] for k in update.STAGE_FIELDS}}
        self.enterContext(patch.multiple(forward.incident, STAGE_RUN=setup.stage_id, CONTROLLER=setup.operator,
                            PROMOTE_RUN='50000000002', INSPECT_RUN=setup.inspect_request['run'],
                            OBJECTS=deepcopy(self.inspection['objects'])))
        self.enterContext(patch.object(forward.incident, 'attest', return_value=self.inspection))
        self.request.update(actor='jems-dev-plan-initiator[bot]', actorId='362406375')
        self.before_write = None
        self.after_write = None

        def run(*args, before_forward_write=None):
            if args[:3] == ('run', 'services', 'update-traffic'):
                self.assertEqual(args[3], 'jems-dev-app')
                self.assertIsNotNone(before_forward_write)
                if self.before_write is not None:
                    self.before_write()
                before_forward_write()
            result = self.cloud_run(*args)
            if args[:3] == ('run', 'services', 'update-traffic') and self.after_write is not None:
                self.after_write()
            return result

        self.enterContext(patch.object(self.cloud, 'run', side_effect=run))

    def read(self, name, ref):
        return update.read_json(self.cloud, 'runtime-updates/' + forward.stage.key(name), ref['generation'], ref['sha256'])

    def complete(self):
        return update.execute(self.cloud, synthetic.TARGET, self.request, self.setup.proof)

    def gen(self, name):
        return self.cloud.receipt_generation(forward.stage.key(name))

    def test_completes_only_app_and_binds_seal_to_originals_and_new_controller(self):
        # A status-only update changes the opaque revision of the resource in the API.
        self.before_write = lambda: self.cloud.services['jems-dev-app']['metadata'].update(resourceVersion='new-status')
        result = self.complete()
        self.assertEqual(result['status'], 'DEV_UPDATE_PROMOTED')
        self.assertEqual(self.cloud.writes()[len(self.initial_writes):], [
            ('run', 'services', 'update-traffic', 'jems-dev-app', '--region', 'us-east5',
             '--to-revisions', forward.stage.name('app') + '=100')])
        record = self.read('promote-verified', {'generation': result['receiptGeneration'], 'sha256': result['receiptSha256']})
        ref = record['promotionRecovery']['reservation']
        self.assertEqual(result['promotionRecovery']['reservation'], ref)
        reservation = self.read(forward.INTENT, ref)
        self.assertEqual(reservation['run'], self.request['run'])
        self.assertEqual(reservation['originalPromotion']['objects'], self.inspection['objects'])
        self.assertEqual(reservation['originalPromotion']['originalController'], self.setup.operator)
        self.assertEqual(reservation['source'], record['source'])
        self.assertEqual(reservation['remaining'], ['app'])
        self.assertEqual(record['result']['traffic'], {c: {forward.stage.name(c): 100} for c in update.release.ORDER})
        self.assertFalse(record['paidAIVerified'])
        self.assertFalse(result['authenticatedJourneysVerified'])
        self.assertEqual(self.gen('promote-intent'), self.inspection['objects']['promote-intent']['generation'])
        with self.assertRaises(update.planner.DevError):
            self.complete()
        self.assertEqual(len(self.cloud.writes()) - len(self.initial_writes), 1)

    def test_rejects_preexisting_writes_or_changed_inspection_before_reserving(self):
        app = 'jems-dev-app'
        current = self.cloud.services[app]['status']['traffic']
        self.cloud.services[app]['status']['traffic'] = [{'revisionName': forward.stage.name('app'), 'percent': 100}]
        with self.assertRaisesRegex(update.planner.DevError, 'LIVE_STATE_CHANGED'):
            self.complete()
        self.cloud.services[app]['status']['traffic'] = current
        self.inspection['services']['app']['latestImage'] = self.inspection['services']['gateway']['latestImage']
        with self.assertRaisesRegex(update.planner.DevError, 'INSPECTED_REVISION_CHANGED'):
            self.complete()
        self.assertIsNone(self.gen(forward.INTENT))
        self.assertEqual(self.cloud.writes(), self.initial_writes)

    def test_lost_app_acknowledgement_requires_new_reconciliation(self):
        def lost():
            raise update.planner.PlanCommandFailure('FIXTURE_ACK_LOST')
        self.after_write = lost
        with self.assertRaisesRegex(update.planner.PlanCommandFailure, 'ACK_LOST'):
            self.complete()
        self.assertIsNotNone(self.gen(forward.INTENT))
        self.assertIsNone(self.gen('promote-verified'))
        with self.assertRaises(update.planner.DevError):
            self.complete()
        self.assertEqual(len(self.cloud.writes()) - len(self.initial_writes), 1)

    def assert_stopped_before_app(self, callback):
        self.before_write = callback
        with self.assertRaises(update.planner.DevError):
            self.complete()
        self.assertEqual(self.cloud.writes(), self.initial_writes)
        self.assertIsNotNone(self.gen(forward.INTENT))
        self.assertIsNone(self.gen('promote-verified'))

    def test_replaced_service_immediately_before_write_stops(self):
        self.assert_stopped_before_app(lambda: self.cloud.services['jems-dev-app']['metadata'].update(uid='replacement'))

    def test_new_latch_immediately_before_write_stops(self):
        self.assert_stopped_before_app(lambda: self.cloud.put(
            update.RECEIPTS + forward.stage.key('rollback-intent'), '999', {}))

    def test_final_qualifier_failure_prevents_seal_and_cannot_replay(self):
        def reject_final_gate(*args):
            if len(self.cloud.writes()) > len(self.initial_writes):
                raise update.planner.DevError('FIXTURE_FINAL_GATE_FAILED')
            return 'release'
        with patch.object(forward.images, 'verify_update_candidate', side_effect=reject_final_gate), self.assertRaisesRegex(
                update.planner.DevError, 'FINAL_GATE_FAILED'):
            self.complete()
        self.assertIsNotNone(self.gen(forward.INTENT))
        self.assertIsNone(self.gen('promote-verified'))
        with self.assertRaises(update.planner.DevError):
            self.complete()
        self.assertEqual(len(self.cloud.writes()) - len(self.initial_writes), 1)

    def test_original_promotion_object_bytes_rechecked_before_reserving(self):
        path = forward.stage.key('promote-intent')
        gen = self.gen('promote-intent')
        actual = update.read_json(self.cloud, update.RECEIPTS + path, gen)
        self.cloud.put(update.RECEIPTS + path, gen, {**actual, 'run': self.request['run']})
        with self.assertRaisesRegex(update.planner.DevError, 'OBJECT_DIGEST_MISMATCH'):
            self.complete()
        self.assertIsNone(self.gen(forward.INTENT))
        self.assertEqual(self.cloud.writes(), self.initial_writes)

    def test_prefix_classification_excludes_unchanged_images_and_rejects_split_or_reordering(self):
        order = ('first', 'same', 'last')
        targets = dict(zip(order, ('a2', 'b', 'c2')))
        baselines = dict(zip(order, ('a', 'b', 'c')))
        for rows, remaining in ((('a', 'b', 'c'), ('first', 'last')), (('a2', 'b', 'c'), ('last',)),
                                (('a2', 'b', 'c2'), ())):
            traffic = {c: {name: 100} for c, name in zip(order, rows)}
            self.assertEqual(forward.ordered_remaining(order, targets, baselines, traffic), remaining)
        for changed in ({'a': 100}, {'a2': 50, 'a': 50}):
            with self.assertRaises(update.planner.DevError):
                forward.ordered_remaining(order, targets, baselines, {'first': changed, 'same': {'b': 100}, 'last': {'c2': 100}})
