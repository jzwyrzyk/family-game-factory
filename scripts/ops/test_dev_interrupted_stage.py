"""Exercise generic observation through the protected runtime update's normal inspect operation."""
import copy
import unittest
from unittest.mock import patch

import dev_runtime_update as update
from test_dev_runtime_update import CANDIDATE, PREVIOUS, TARGET, EvidenceCloud, request


class InterruptedStageTests(unittest.TestCase):
    def setUp(self):
        self.cloud = EvidenceCloud()
        self.proof = {'fixture': 'full-CI'}
        self.inspect = request('inspect', source=CANDIDATE, run='1236')
        patch.object(update.release, 'verify_build_receipts').start()
        patch.object(update.image_ops, 'verify_update_candidate', return_value='dev').start()
        patch.object(update.access.Cloud, 'iam_request', side_effect=self.lookup).start()
        self.addCleanup(patch.stopall)
        self.denied = False

    def lookup(self, cloud, path, method):
        self.assertEqual(method, 'GET')
        name = path.split('/revisions/')[1].split('?')[0]
        if self.denied:
            raise update.planner.PlanCommandFailure('DEV_IAM_HTTP_403')
        if name not in self.cloud.revisions:
            raise update.planner.PlanCommandFailure('DEV_IAM_HTTP_404')
        return {'name': name}

    def interrupt(self, after, unchanged=()):
        c = self.cloud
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
        native_append, native_run = c.append, c.run
        def run(*args):
            if after == 0 and args[:3] == ('run', 'services', 'update'):
                raise update.planner.PlanCommandFailure('FIXTURE_INTERRUPTED')
            return native_run(*args)
        def append(key, value):
            if key.endswith('/stage-verified.json'):
                raise update.planner.PlanCommandFailure('FIXTURE_INTERRUPTED')
            return native_append(key, value)
        c.fail_after = after if after else None
        with patch.object(c, 'append', side_effect=append), patch.object(c, 'run', side_effect=run), self.assertRaises(update.planner.DevError):
            update.execute(c, TARGET, stage, self.proof)

    def observe(self):
        c = self.cloud
        writes, records = copy.deepcopy(c.writes()), copy.deepcopy(c.records)
        outcome = update.execute(c, TARGET, self.inspect)['ordinaryInterruptedStage']
        self.assertEqual((c.writes(), c.records), (writes, records))
        self.assertFalse(outcome['retryAuthorized'])
        return outcome

    def test_every_prefix_and_unchanged_images_remain_read_only(self):
        for after in range(4):
            with self.subTest(after=after):
                self.cloud = EvidenceCloud()
                self.interrupt(after, unchanged=('preview',))
                report = self.observe()
                self.assertEqual(report['status'], 'DEV_INTERRUPTED_STAGE_INSPECTED', report)
                rows = report['services']
                self.assertEqual(rows['preview']['classification'], 'unchanged')
                for i, member in enumerate(('coach', 'gateway', 'app')):
                    self.assertEqual(rows[member]['classification'], 'staged' if i < after else 'remaining')
                self.assertEqual(report['runtimeMutations'], 0)

    def test_denied_absence_or_conflicting_reservation_is_unresolved(self):
        self.interrupt(2)
        self.denied = True
        self.assertEqual(self.observe()['status'], 'DEV_INTERRUPTED_STAGE_UNRESOLVED')
        self.denied = False
        for name in ('stage-recovery-intent', 'stage-app-completion-intent'):
            key = f'runtime-updates/{CANDIDATE}/{name}.json'
            self.cloud.put(key, '9999', {})
            self.assertEqual(self.observe()['status'], 'DEV_INTERRUPTED_STAGE_UNRESOLVED')
            del self.cloud.current[key]

    def test_out_of_order_partial_or_changed_second_read_is_unresolved(self):
        self.interrupt(2)
        c = self.cloud
        raw = c.services['jems-dev-coach']
        raw['metadata']['generation'] = raw['status']['observedGeneration'] = 1
        baseline = next(t['revisionName'] for t in raw['status']['traffic'])
        raw['status']['latestCreatedRevisionName'] = raw['status']['latestReadyRevisionName'] = baseline
        raw['spec']['template']['spec']['containers'][0]['image'] = PREVIOUS['images']['coach']
        candidate = next(name for name in c.revisions if name.startswith('jems-dev-coach-d'))
        del c.revisions[candidate]
        self.assertEqual(self.observe()['status'], 'DEV_INTERRUPTED_STAGE_UNRESOLVED')
        self.cloud = EvidenceCloud()
        self.interrupt(1)
        original = update.interrupted.service_state
        calls = 0
        def changing(*args):
            nonlocal calls
            calls += 1
            value = original(*args)
            if calls == 8:
                value['resourceVersion']['resourceVersion'] += 'x'
            return value
        with patch.object(update.interrupted, 'service_state', side_effect=changing):
            self.assertEqual(self.observe()['status'], 'DEV_INTERRUPTED_STAGE_UNRESOLVED')

    def test_substituted_uid_runtime_digest_traffic_generation_or_original_bytes_hold(self):
        self.interrupt(2)
        c = self.cloud
        service = c.services['jems-dev-coach']
        target = service['status']['latestCreatedRevisionName']
        for row, key, value in ((service['metadata'], 'uid', 'substituted'),
                                (service['spec']['template']['metadata'], 'labels', {'extra': 'changed'}),
                                (c.revisions[target]['status'], 'imageDigest', 'sha256:' + '0' * 64),
                                (service['status'], 'traffic', [{'revisionName': target, 'percent': 100}]),
                                (service['metadata'], 'generation', 7),
                                (service['status'], 'latestCreatedRevisionName', 'jems-dev-coach-other')):
            with self.subTest(key=key), patch.dict(row, {key: value}):
                self.assertEqual(self.observe()['status'], 'DEV_INTERRUPTED_STAGE_UNRESOLVED')
        key = f'runtime-updates/{CANDIDATE}/stage-intent.json'
        obj = (key, c.current[key])
        with patch.dict(c.objects, {obj: c.objects[obj] + b' '}):
            self.assertEqual(self.observe()['status'], 'DEV_INTERRUPTED_STAGE_UNRESOLVED')
