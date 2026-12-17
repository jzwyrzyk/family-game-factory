"""Read-only qualification of an existing, unsealed recovery reservation."""
from copy import deepcopy
import unittest
from unittest.mock import Mock, patch

import dev_reserved_promotion as reserved
import dev_promotion_incident as incident
import dev_runtime_update as update
import dev_synthetic_stage_recovery as stage


class ReservedPromotionTests(unittest.TestCase):
    def setUp(self):
        self.original = {'status': 'DEV_UPDATE_OBSERVED', 'candidate': stage.CANDIDATE,
                         'objects': deepcopy(incident.OBJECTS), 'retryAuthorized': False,
                         'savedBaseline': {}, 'services': {}}
        for c in stage.release.ORDER:
            revision = 'old-app' if c == 'app' else stage.name(c)
            self.original['services'][c] = {
                'configurationAndAccessVerified': True, 'latestIdentity': 'candidate',
                'latestRevision': stage.name(c), 'latestImage': 'image-' + c,
                'traffic': {revision: {'percent': 100}},
                'resourceVersion': {'uid': 'uid-' + c, 'generation': '14' if c == 'app' else '15',
                                    'resourceVersion': 'old-' + c}}
        self.fresh = deepcopy(self.original)
        self.fresh['objects'][incident.MARKER] = deepcopy(reserved.RESERVATION)
        for s in self.fresh['services'].values():
            s['resourceVersion']['resourceVersion'] = 'new-status'
        self.record = {
            'status': 'DEV_FORWARD_PROMOTION_STARTED', 'source': reserved.CONTROLLER,
            'run': reserved.FAILED[0], 'inputs': stage.BASE,
            'manifestGeneration': stage.MANIFEST_GENERATION, 'manifestSha256': stage.MANIFEST_SHA,
            'rollbackAfterPromotionAllowed': False, 'paidAIVerified': False, 'ciEvidence': {},
            'originalPromotion': {'originalController': incident.CONTROLLER,
                                  'failedPromoteRunId': incident.PROMOTE_RUN,
                                  'inspectRunId': incident.INSPECT_RUN,
                                  'inspectionSha256': update.planner.digest(self.original),
                                  'objects': deepcopy(incident.OBJECTS)},
            'expectedTraffic': {c: {k: v['percent'] for k, v in s['traffic'].items()}
                                for c, s in self.original['services'].items()},
            'versions': {c: deepcopy(s['resourceVersion']) for c, s in self.original['services'].items()},
            'remaining': ['app']}
        self.failed = {'status': 'DEV_UPDATE_STOPPED', 'stage': 'image_only_update',
                       'check': 'GITHUB_API_HTTP_503_RETRY_AFTER_3_READ_PULLS', 'retryAuthorized': False}
        self.request = {**stage.BASE, 'operation': 'promote', 'source': 'a' * 40,
                        'run': str(int(reserved.INSPECT[0]) + 1),
                        'actor': 'jems-dev-plan-initiator[bot]', 'actorId': '362406375',
                        'manifestGeneration': stage.MANIFEST_GENERATION, 'manifestSha256': stage.MANIFEST_SHA,
                        'stageRunId': incident.STAGE_RUN,
                        'stageGeneration': incident.OBJECTS['stage-verified']['generation'],
                        'stageSha256': incident.OBJECTS['stage-verified']['sha256']}
        self.cloud = Mock()
        self.gens = {stage.key(k): v['generation'] for k, v in incident.OBJECTS.items()}
        self.gens[stage.key(incident.MARKER)] = reserved.RESERVATION['generation']
        self.cloud.receipt_generation.side_effect = self.gens.get
        self.read = Mock(return_value=self.record)
        self.fetch = Mock()
        self.log = Mock()

    def attest(self):
        with patch.object(incident, 'attest', return_value=self.original), \
             patch.object(incident, 'terminal', side_effect=[self.failed, self.fresh]) as terminal:
            result = reserved.attest(self.cloud, self.request, read_json=self.read,
                                     fetch=self.fetch, log_reader=self.log)
            self.assertEqual(terminal.call_count, 2)
            self.assertEqual(terminal.call_args_list[0].kwargs['record'], reserved.FAILED)
            self.assertEqual(terminal.call_args_list[1].kwargs['record'], reserved.INSPECT)
            return result

    def assert_no_mutation(self):
        self.cloud.run.assert_not_called()
        self.cloud.append.assert_not_called()

    def test_authenticates_existing_reservation_without_authorizing_retry(self):
        result = self.attest()
        self.assertEqual(result['status'], 'DEV_RESERVED_PROMOTION_EVIDENCE_VERIFIED')
        self.assertEqual(result['reservation'], reserved.RESERVATION)
        self.assertFalse(result['retryAuthorized'])
        self.assertEqual(result['runtimeMutations'], 0)
        self.read.assert_called_once_with(self.cloud, 'runtime-updates/' + stage.key(incident.MARKER),
                                          reserved.RESERVATION['generation'], reserved.RESERVATION['sha256'])
        self.assert_no_mutation()

    def test_missing_changed_or_sealed_reservation_stops_before_read(self):
        for name, value in ((incident.MARKER, None), (incident.MARKER, '999'),
                            ('promote-verified', '999'), ('rollback-intent', '999')):
            with self.subTest(name=name, value=value), patch.dict(self.gens, {stage.key(name): value}):
                with self.assertRaisesRegex(update.planner.DevError, 'LATCH_CHANGED'):
                    self.attest()
        self.read.assert_not_called()
        self.assert_no_mutation()

    def test_changed_traffic_generation_uid_or_object_inventory_stops(self):
        app = self.fresh['services']['app']
        for target, change in ((app, {'traffic': {stage.name('app'): {'percent': 100}}}),
                               (app['resourceVersion'], {'uid': 'foreign'}),
                               (app['resourceVersion'], {'generation': '15'}),
                               (self.fresh['objects'], {'promote-verified': reserved.RESERVATION})):
            with self.subTest(change=change), patch.dict(target, change):
                with self.assertRaisesRegex(update.planner.DevError, 'INSPECTION_.*_CHANGED'):
                    self.attest()
        self.read.assert_not_called()
        self.assert_no_mutation()

    def test_foreign_reservation_and_changed_traffic_contract_stop(self):
        for change in ({'source': 'b' * 40}, {'run': '1'}, {'remaining': ['app', 'coach']},
                       {'paidAIVerified': True}, {'expectedTraffic': {}},
                       {'originalPromotion': {}}, {'versions': {}}):
            with self.subTest(change=change), patch.dict(self.record, change):
                with self.assertRaisesRegex(update.planner.DevError, 'DEV_RESERVED_.*_CHANGED'):
                    self.attest()
        self.assert_no_mutation()

    def test_reservation_digest_is_checked_by_real_reader(self):
        self.cloud.read.return_value = b'{}'
        self.read.side_effect = update.read_json
        with self.assertRaisesRegex(update.planner.DevError, 'OBJECT_DIGEST_MISMATCH'):
            self.attest()
        self.assert_no_mutation()

    def test_latch_race_and_nonmatching_failed_run_hold(self):
        def changed(*args):
            self.gens[stage.key('promote-verified')] = '999'
            return self.record
        self.read.side_effect = changed
        with self.assertRaisesRegex(update.planner.DevError, 'LATCH_CHANGED'):
            self.attest()
        self.gens.pop(stage.key('promote-verified'))
        self.failed['check'] = 'COMMAND_FAILED'
        with self.assertRaisesRegex(update.planner.DevError, 'FAILED_RUN_CHANGED'):
            self.attest()
        self.assert_no_mutation()
