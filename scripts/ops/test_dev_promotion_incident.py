"""Original GitHub and generation-pinned evidence required for a forward completion."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

import dev_promotion_incident as incident
import dev_runtime_update as update
import test_dev_synthetic_stage_recovery as fixtures


def request():
    return {**incident.stage.BASE, 'source': 'a' * 40, 'operation': 'promote', 'run': '99999999999',
            'actor': 'jems-dev-plan-initiator[bot]', 'actorId': '362406375',
            'manifestGeneration': incident.OBJECTS['manifest']['generation'], 'manifestSha256': incident.OBJECTS['manifest']['sha256'],
            'stageRunId': incident.STAGE_RUN, 'stageGeneration': incident.OBJECTS['stage-verified']['generation'],
            'stageSha256': incident.OBJECTS['stage-verified']['sha256']}


class OriginalExecutionTests(unittest.TestCase):
    def setUp(self):
        self.records = {}
        self.logs = {}
        self.reviews = self.enterContext(patch.object(incident.protected, 'verify_owner_review'))
        old = {c: {'revision': 'old-' + c, 'traffic': {'old-' + c: 100}, 'image': 'old-image-' + c,
                   'runtimeSha256': 'e' * 64} for c in incident.stage.release.ORDER}
        services = {}
        for c, before in old.items():
            name = incident.stage.name(c)
            serving = before['revision'] if c == 'app' else name
            services[c] = {'configurationAndAccessVerified': True, 'latestIdentity': 'candidate', 'latestRevision': name,
                           'resourceVersion': {'uid': 'uid-' + c, 'generation': '14', 'resourceVersion': 'first'},
                           'latestImage': 'new-image-' + c, 'traffic': {serving: {'percent': 100, 'revision': serving,
                            'image': before['image'] if c == 'app' else 'new-image-' + c, 'runtimeSha256': 'e' * 64,
                            'identity': 'baseline' if c == 'app' else 'candidate'}}}
        staged = incident.OBJECTS['stage-verified']
        self.reports = {
            'stage': {'status': 'DEV_UPDATE_STAGED', 'candidate': incident.stage.CANDIDATE, 'stageRunId': incident.STAGE_RUN,
                      'stageGeneration': staged['generation'], 'stageSha256': staged['sha256'], 'rollbackAfterPromotionAllowed': False},
            'promote': {'status': 'DEV_UPDATE_STOPPED', 'stage': 'image_only_update', 'check': 'GitHubHTTPError', 'retryAuthorized': False},
            'inspect': {'status': 'DEV_UPDATE_OBSERVED', 'candidate': incident.stage.CANDIDATE, 'retryAuthorized': False,
                        'objects': deepcopy(incident.OBJECTS), 'savedBaseline': old, 'services': services}}
        self.reports['failed-forward'] = {**self.reports['promote'], 'check': 'COMMAND_FAILED'}
        self.reports['forward-inspect'] = deepcopy(self.reports['inspect'])
        self.reports['forward-inspect']['services']['app']['resourceVersion']['resourceVersion'] = 'fresh'
        self.enterContext(patch.object(incident, 'FORWARD_INSPECT_DIGEST', incident.planner.digest(self.reports['forward-inspect'])))
        records = {name: (name, incident.CONTROLLER, run, job, conclusion)
                   for name, (run, job, conclusion, _) in incident.RUNS.items()}
        records.update({
            'failed-forward': ('promote', incident.FORWARD_CONTROLLER, incident.FAILED_FORWARD_RUN, incident.FAILED_FORWARD_JOB, 'failure'),
            'forward-inspect': ('inspect', incident.FORWARD_CONTROLLER, incident.FORWARD_INSPECT_RUN, incident.FORWARD_INSPECT_JOB, 'success')})
        self.runs = {}
        for name, (phase, controller, run, job, conclusion) in records.items():
            if name in incident.RUNS:
                self.runs[name] = (run, job, conclusion, incident.planner.digest(self.reports[name]))
            actor = {'id': 362406375, 'login': 'jems-dev-plan-initiator[bot]'}
            repo = {'id': 1458033181, 'full_name': incident.planner.REPOSITORY}
            self.records['actions/runs/' + run] = {
                'id': int(run), 'workflow_id': incident.history.WORKFLOW_ID, 'path': update.WORKFLOW_PATH,
                'display_title': f'DEV update {phase} {incident.stage.CANDIDATE} on {controller}',
                'head_sha': controller, 'head_branch': 'main', 'event': 'workflow_dispatch', 'run_attempt': 1,
                'status': 'completed', 'conclusion': conclusion, 'repository': repo, 'head_repository': repo,
                'actor': dict(actor), 'triggering_actor': dict(actor)}
            self.records[f'actions/jobs/{job}'] = {
                'id': job, 'run_id': int(run), 'run_attempt': 1, 'head_sha': controller, 'name': 'update',
                'html_url': f'https://github.com/{incident.planner.REPOSITORY}/actions/runs/{run}/job/{job}',
                'status': 'completed', 'conclusion': conclusion,
                'steps': [{'name': incident.history.PREFLIGHT_STEP, 'status': 'completed', 'conclusion': 'success'},
                          {'name': incident.history.EXECUTE_STEP, 'status': 'completed', 'conclusion': conclusion,
                           'started_at': '2026-12-08T21:52:25Z', 'completed_at': '2026-12-08T22:03:47Z'}]}
            self.logs[job] = ('2026-12-08T21:52:25.3799003Z ##[group]Run python3 scripts/ops/dev_runtime_update.py\n'
                              + '2026-12-08T22:03:46.9876199Z ' + json.dumps(self.reports[name])).encode()
        self.enterContext(patch.object(incident, 'RUNS', self.runs))

    def attest(self):
        return incident.attest(request(), fetch=self.records.__getitem__, log_reader=self.logs.__getitem__)

    def test_requires_original_stage_failed_promotion_and_independent_inspection(self):
        self.assertEqual(self.attest(), self.reports['inspect'])
        self.assertEqual([c.args[0] for c in self.reviews.call_args_list],
                         [incident.STAGE_RUN, incident.PROMOTE_RUN, incident.INSPECT_RUN,
                          incident.FAILED_FORWARD_RUN, incident.FORWARD_INSPECT_RUN])

    def test_rejects_substituted_source_actor_attempt_or_step(self):
        jobs = self.records
        for row, field, invalid in (('actions/runs/' + incident.INSPECT_RUN, 'triggering_actor', {'id': 356692244, 'login': 'owner'}),
                                    ('actions/runs/' + incident.PROMOTE_RUN, 'head_sha', 'f' * 40),
                                    ('actions/runs/' + incident.PROMOTE_RUN, 'conclusion', 'success'),
                                    (f'actions/jobs/{incident.INSPECT_JOB}', 'run_attempt', 2),
                                    (f'actions/jobs/{incident.INSPECT_JOB}', 'steps', []),
                                    ('actions/runs/' + incident.FAILED_FORWARD_RUN, 'head_sha', incident.CONTROLLER),
                                    (f'actions/jobs/{incident.FORWARD_INSPECT_JOB}', 'run_id', int(incident.INSPECT_RUN))):
            with self.subTest(row=row, field=field), patch.dict(jobs[row], {field: invalid}), self.assertRaises(incident.planner.DevError):
                self.attest()

    def test_forged_reordered_duplicated_and_out_of_step_log_lines_rejected(self):
        job = self.runs['promote'][1]
        good = self.logs[job]
        command, line = good.splitlines()
        for bad in (good.replace(b'GitHubHTTPError', b'PlanStageFailure'), line + b'\n' + command, good + b'\n' + line,
                    good.replace(b'22:03:46.', b'22:05:46.'), good + b'\n' + command):
            with self.subTest(bad=bad), patch.dict(self.logs, {job: bad}), self.assertRaisesRegex(incident.planner.DevError, 'TERMINAL_CHANGED'):
                self.attest()

    def test_read_gate_does_not_authorize_changed_inputs_or_the_prior_controller(self):
        for field, value in (('stageSha256', '0' * 64), ('manifestGeneration', '1'), ('actor', 'owner'),
                             ('source', incident.CONTROLLER), ('source', incident.FORWARD_CONTROLLER),
                             ('operation', 'rollback'), ('run', incident.FORWARD_INSPECT_RUN)):
            with self.subTest(field=field), self.assertRaisesRegex(incident.planner.DevError, 'REQUEST_CHANGED'):
                incident.exact_request({**request(), field: value})

    def test_unenrolled_inspection_blocks_before_any_native_reads(self):
        with patch.object(incident, 'FORWARD_INSPECT_DIGEST', None), self.assertRaisesRegex(incident.planner.DevError, 'OBSERVATION_CHANGED'):
            self.attest()
        self.reviews.assert_not_called()

    def test_reclassified_forward_inspection_cannot_change_service_or_latch(self):
        job = incident.FORWARD_INSPECT_JOB
        original = self.reports['forward-inspect']
        for path, value in ((('services', 'app', 'resourceVersion', 'uid'), 'another-app'),
                            (('services', 'gateway', 'resourceVersion', 'generation'), '15'),
                            (('services', 'app', 'traffic'), {}),
                            (('services', 'app', 'latestRevision'), 'unknown-revision'),
                            (('objects', incident.MARKER), {'generation': '2', 'sha256': 'a' * 64})):
            changed = deepcopy(original)
            target = changed
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            line = self.logs[job].splitlines()[0] + b'\n2026-12-08T22:03:46.2000000Z ' + json.dumps(changed).encode()
            with self.subTest(path=path), patch.dict(self.logs, {job: line}), patch.object(
                    incident, 'FORWARD_INSPECT_DIGEST', incident.planner.digest(changed)), self.assertRaisesRegex(
                    incident.planner.DevError, 'OBSERVATION_CHANGED'):
                self.attest()

    def test_even_a_reclassified_fixture_cannot_change_the_original_prefix(self):
        phase = 'inspect'
        run, job, conclusion, _ = self.runs[phase]
        changed = deepcopy(self.reports[phase])
        del changed['services']['app']['traffic']['old-app']
        self.runs[phase] = (run, job, conclusion, incident.planner.digest(changed))
        self.logs[job] = self.logs[job].splitlines()[0] + b'\n2026-12-08T22:03:46.2000000Z ' + json.dumps(changed).encode()
        with self.assertRaisesRegex(incident.planner.DevError, 'TRAFFIC_CHANGED'):
            self.attest()


class PinnedIncidentRecords(unittest.TestCase):
    def setUp(self):
        # Reuse the real prepare and recovered-stage engines from the #324 regression fixture.
        f = fixtures.SyntheticIncident('test_stage_promote_and_read_back_all_four_despite_old_ready_pointer')
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.f = f
        staged = update.execute(f.cloud, fixtures.TARGET, f.stage, f.proof)
        run = f.cloud.run

        def interrupt_app(*args):
            if args[:4] == ('run', 'services', 'update-traffic', 'jems-dev-app'):
                raise incident.planner.DevError('FIXTURE_BEFORE_APP_WRITE')
            return run(*args)

        with patch.object(f.cloud, 'run', side_effect=interrupt_app), self.assertRaisesRegex(incident.planner.DevError, 'BEFORE_APP_WRITE'):
            f.promote(staged)
        report = update.execute(f.cloud, fixtures.TARGET, f.inspect_request)
        self.enterContext(patch.object(incident, 'OBJECTS', report['objects']))
        self.enterContext(patch.object(incident, 'STAGE_RUN', f.stage_id))
        self.enterContext(patch.object(incident, 'PROMOTE_RUN', '50000000002'))
        self.enterContext(patch.object(incident, 'CONTROLLER', f.operator))
        self.req = request()

    def verify(self):
        f = self.f
        return incident.records(f.cloud, self.req, f.manifest, f.previous, f.proof, read_json=update.read_json)

    def test_verifies_exact_raw_generations_and_original_nested_stage_recovery_proof(self):
        records = self.verify()
        self.assertEqual(records['stage-verified']['source'], self.f.operator)
        self.assertEqual(records['promote-intent']['stageSha256'], self.req['stageSha256'])
        path = incident.stage.key('promote-intent')
        generation = self.f.cloud.receipt_generation(path)
        changed = {**records['promote-intent'], 'source': self.req['source']}
        self.f.cloud.put('runtime-updates/' + path, generation, changed)
        with self.assertRaisesRegex(incident.planner.DevError, 'DIGEST_MISMATCH'):
            self.verify()
        with patch.dict(incident.OBJECTS, {'promote-intent': {'generation': generation, 'sha256': incident.planner.digest(changed)}}):
            with self.assertRaisesRegex(incident.planner.DevError, 'INTENT_CHANGED'):
                self.verify()

    def test_reservation_final_seal_and_retirement_block_new_reservation(self):
        for marker in (incident.MARKER, 'promote-verified', 'rollback-intent', 'rollback-verified'):
            generation = self.f.cloud.receipt_generation
            def existing(path):
                return '121' if path == incident.stage.key(marker) else generation(path)
            with self.subTest(marker=marker), patch.object(self.f.cloud, 'receipt_generation', side_effect=existing):
                with self.assertRaisesRegex(incident.planner.DevError, 'LATCH_CHANGED'):
                    self.verify()
                if marker == incident.MARKER:
                    incident.latches(self.f.cloud, reservation_generation='121')
