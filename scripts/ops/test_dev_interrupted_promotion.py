"""Exercise generic promotion readback through the protected inspect entry point."""
import copy
import unittest
from unittest.mock import patch

import dev_runtime_update as update
from test_dev_runtime_update import CANDIDATE, PREVIOUS, TARGET, EvidenceCloud, request


class InterruptedPromotionTests(unittest.TestCase):
    def setUp(self):
        self.proof = {'fixture': 'full-CI'}
        self.inspect = request('inspect', source=CANDIDATE, run='1237')
        patch.object(update.release, 'verify_build_receipts').start()
        patch.object(update.image_ops, 'verify_update_candidate', return_value='dev').start()
        patch.object(update.protected, 'verify_owner_review').start()
        self.addCleanup(patch.stopall)

    def interrupt(self, promoted, unchanged=()):
        c = self.cloud = EvidenceCloud()
        for group in ('app', 'services'):
            path = f'runtime-images/{CANDIDATE}/{group}/verified.json'
            generation = c.current[path]
            value = update.read_json(c, path, generation)
            for component in set(unchanged) & set(value['images']):
                value['images'][component] = PREVIOUS['images'][component]
            c.put(path, generation, value)
        arguments = request(source=CANDIDATE)
        prepared = update.execute(c, TARGET, arguments, self.proof)
        stage = {**arguments, 'operation': 'stage', 'run': '1235', **{k: prepared[k] for k in update.MANIFEST_FIELDS}}
        staged = update.execute(c, TARGET, stage, self.proof)
        promote = {**stage, 'operation': 'promote', 'run': '1236', **{k: staged[k] for k in update.STAGE_FIELDS}}
        successful = {'id': 1235, 'path': update.WORKFLOW_PATH, 'head_sha': CANDIDATE, 'head_branch': 'main',
                      'event': 'workflow_dispatch', 'run_attempt': 1, 'status': 'completed', 'conclusion': 'success',
                      'repository': {'id': 1458033181}, 'head_repository': {'id': 1458033181},
                      'actor': {'id': 300, 'login': 'fixture[bot]'}, 'display_title': f'DEV update stage {CANDIDATE} on {CANDIDATE}'}
        base = len(c.writes())
        run, append = c.run, c.append
        def run_before(*args):
            if args[:3] == ('run', 'services', 'update-traffic') and len(c.writes()) == base + promoted:
                raise update.planner.PlanCommandFailure('FIXTURE_INTERRUPTED')
            return run(*args)
        def append_before(key, data):
            if key.endswith('/promote-verified.json'):
                raise update.planner.PlanCommandFailure('FIXTURE_INTERRUPTED')
            return append(key, data)
        with patch.object(update.image_ops, 'github', return_value=successful), patch.object(c, 'run', side_effect=run_before), \
             patch.object(c, 'append', side_effect=append_before), self.assertRaisesRegex(update.planner.DevError, 'FIXTURE_INTERRUPTED'):
            update.execute(c, TARGET, promote, self.proof)

    def inspect_result(self):
        c = self.cloud
        writes, records = copy.deepcopy(c.writes()), copy.deepcopy(c.records)
        result = update.execute(c, TARGET, self.inspect)
        self.assertEqual((c.writes(), c.records), (writes, records))
        return result.get('ordinaryInterruptedPromotion')

    def test_every_prefix_including_full_traffic_without_seal_is_read_only(self):
        for unchanged in ((), ('preview',), tuple(update.release.ORDER)):
            changed = [c for c in update.release.ORDER if c not in unchanged]
            for n in range(len(changed) + 1):
                with self.subTest(unchanged=unchanged, promoted=n):
                    self.interrupt(n, unchanged)
                    report = self.inspect_result()
                    self.assertEqual(report['status'], 'DEV_INTERRUPTED_PROMOTION_INSPECTED', report)
                    self.assertFalse(report['retryAuthorized'])
                    self.assertEqual(report['runtimeMutations'], 0)
                    self.assertEqual(report['promoteRunId'], '1236')
                    services = report['services']
                    for k in unchanged:
                        self.assertEqual(services[k]['classification'], 'unchanged')
                        self.assertEqual(services[k]['servingRevision'], services[k]['namedRevision'])
                    for i, k in enumerate(changed):
                        row = services[k]
                        self.assertEqual(row['classification'], 'promoted' if i < n else 'remaining')
                        self.assertEqual(row['traffic'], {row['servingRevision']['revision']: 100})
                        self.assertEqual(row['servingRevision'] == row['namedRevision'], i < n)

    def test_changed_latches_stage_binding_or_inspection_bytes_hold(self):
        self.interrupt(1)
        c = self.cloud
        prefix = f'runtime-updates/{CANDIDATE}/'
        for name in ('stage-recovery-intent', 'stage-app-completion-intent'):
            with self.subTest(name=name):
                c.put(prefix+name+'.json', '999', {})
                self.assertEqual(self.inspect_result()['status'], 'DEV_INTERRUPTED_PROMOTION_UNRESOLVED')
                del c.current[prefix+name+'.json']
        key = prefix + 'promote-intent.json'
        ref = key, c.current[key]
        original = update.read_json(c, *ref)
        for replacement in (c.objects[ref] + b' ', update.planner.canonical({**original, 'stageSha256':'0'*64}),
                            update.planner.canonical({**original, 'run': '1237'})):
            with patch.dict(c.objects, {ref: replacement}):
                self.assertEqual(self.inspect_result()['status'], 'DEV_INTERRUPTED_PROMOTION_UNRESOLVED')
        for name in ('promote-verified', 'rollback-intent'):
            c.put(prefix+name+'.json', '999', {})
            self.assertIsNone(self.inspect_result())
            del c.current[prefix+name+'.json']

    def test_wrong_revision_generation_traffic_order_and_read_races_hold(self):
        self.interrupt(2)
        c = self.cloud
        raw = c.services['jems-dev-coach']
        target = raw['status']['latestCreatedRevisionName']
        baseline = 'jems-dev-coach-old'
        for obj, changes in ((raw['metadata'], {'uid': 'foreign'}), (raw['status'], {'latestCreatedRevisionName': 'foreign'}),
                             (raw['spec']['template']['metadata'], {'labels': {'new': 'value'}}),
                             (c.revisions[target]['status'], {'imageDigest': 'sha256:' + '8'*64}),
                             (c.revisions[baseline]['status'], {'imageDigest': 'sha256:' + '7'*64}),
                             (raw['status'], {'traffic': [{'revisionName': target, 'percent': 50}, {'revisionName': baseline, 'percent': 50}]})):
            with self.subTest(changes=changes), patch.dict(obj, changes):
                self.assertEqual(self.inspect_result()['status'], 'DEV_INTERRUPTED_PROMOTION_UNRESOLVED')
        with patch.dict(raw['metadata'], {'generation': 2}), patch.dict(raw['status'], {'observedGeneration': 2, 'traffic': [{'revisionName': baseline, 'percent': 100}]}):
            self.assertEqual(self.inspect_result()['status'], 'DEV_INTERRUPTED_PROMOTION_UNRESOLVED')
        original = update.interrupted_promotion.service_state
        count = 0
        def changing(*args):
            nonlocal count
            count += 1
            row = original(*args)
            if count == 8:
                row['resourceVersion']['resourceVersion'] += 'x'
            return row
        with patch.object(update.interrupted_promotion, 'service_state', side_effect=changing):
            self.assertEqual(self.inspect_result()['status'], 'DEV_INTERRUPTED_PROMOTION_UNRESOLVED')
