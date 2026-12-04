"""Exercise baseline capture with the production prepare, stage and promotion records."""
from copy import deepcopy
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import unittest
from unittest.mock import patch

import dev_promoted_design_baseline as baseline
import test_dev_feedback_stage as stages
import test_dev_approved_qualification as qualification

update = baseline.update


class PromotedDesignBaseline(unittest.TestCase):
    def setUp(self):
        fixture = stages.DesignPredecessor()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.fixture = fixture
        self.cloud = fixture.entry.cloud
        self.enterContext(patch.multiple(baseline, APPLICATION=stages.CANDIDATE, CONTROLLER=stages.fixtures.OPERATOR))
        self.source = self.enterContext(patch.object(baseline, 'protected_release'))
        self.runs = {'prepare': '91000000001', 'stage': stages.STAGE_RUN, 'promote': '93000000001'}
        self.gh = {}
        for phase, run in self.runs.items():
            row = {**fixture.entry.stage_run, 'id': int(run), 'workflow_id': baseline.WORKFLOW_ID,
                   'display_title': f'DEV update {phase} {baseline.APPLICATION} on {baseline.CONTROLLER}'}
            row['triggering_actor'] = row['actor'].copy()
            self.gh['actions/runs/' + run] = row
        prepared = fixture.execute('prepare', run=self.runs['prepare'])
        fixture.entry.req.update({k: prepared[k] for k in update.MANIFEST_FIELDS})
        stage = fixture.execute('stage', run=self.runs['stage'])
        promoted = fixture.execute('promote', run=self.runs['promote'], **{k: stage[k] for k in update.STAGE_FIELDS})
        # Model Cloud Run after the serving revision has settled.
        for raw in self.cloud.services.values():
            raw['status']['latestReadyRevisionName'] = raw['status']['latestCreatedRevisionName']
        self.reports = {'prepare': prepared, 'stage': stage, 'promote': promoted, 'inspect': fixture.execute('inspect', proof=None)}

    def capture(self):
        return baseline.capture(self.cloud, stages.fixtures.TARGET, object(), fetch=self.gh.__getitem__)

    def test_capture_verifies_every_owner_phase_and_changed_and_retained_images_without_writes(self):
        records = deepcopy(self.cloud.records)
        writes = self.cloud.writes()
        evidence = self.capture()
        self.assertEqual(evidence['runs'], self.runs)
        self.assertEqual(set(evidence['objects']), set(baseline.OBJECTS))
        self.assertEqual(set(evidence['services']), set(update.release.ORDER))
        for component, state in evidence['services'].items():
            manifest = self.fixture.entry.manifest if component in ('app', 'coach') else self.fixture.entry.previous
            self.assertEqual(state['traffic'], {update.drawing.revision_name(manifest, component): 100})
        self.assertEqual(self.cloud.records, records)
        self.assertEqual(self.cloud.writes(), writes)
        self.assertEqual(self.source.call_count, 2)
        for run in self.runs.values():
            self.fixture.entry.owner.assert_any_call(run, environment=update.ENVIRONMENT)

    def test_run_attempt_source_actor_phase_and_missing_owner_approval_stop_capture(self):
        for phase, run in self.runs.items():
            for change in ({'head_sha': baseline.APPLICATION}, {'run_attempt': 2}, {'status': 'in_progress'},
                           {'display_title': 'Other operation'}, {'triggering_actor': {'id': 9}}):
                with self.subTest(phase=phase, change=change), patch.dict(self.gh['actions/runs/' + run], change), \
                        self.assertRaisesRegex(update.planner.DevError, 'ORIGINAL_RUN_CHANGED'):
                    self.capture()
        self.fixture.entry.owner.side_effect = update.planner.DevError('OWNER_REVIEW_REQUIRED')
        with self.assertRaisesRegex(update.planner.DevError, 'OWNER_REVIEW_REQUIRED'):
            self.capture()

    def test_missing_promotion_intent_or_sealed_final_reference_cannot_generate_a_baseline(self):
        for name in ('prepare-intent', 'stage-verified', 'promote-intent', 'promote-verified'):
            with self.subTest(name=name), patch.dict(self.cloud.current):
                del self.cloud.current[f'{update.RECEIPTS}{baseline.APPLICATION}/{name}.json']
                with self.assertRaisesRegex(update.planner.DevError, 'SEALED_OBJECT_REQUIRED'):
                    self.capture()

    def test_stale_service_readiness_or_split_traffic_cannot_supply_serving_evidence(self):
        component = 'app'
        raw = self.cloud.services[update.service(component)]
        name = raw['status']['latestCreatedRevisionName']
        old = update.drawing.revision_name(self.fixture.entry.previous, component)
        for change in ({'traffic': [{'revisionName': name, 'percent': 90}, {'revisionName': old, 'percent': 10}]},
                       {'latestReadyRevisionName': old}):
            with self.subTest(change=change), patch.dict(raw['status'], change), self.assertRaises(update.planner.DevError):
                self.capture()
        with patch.dict(raw['metadata'], uid='replaced-service'), self.assertRaisesRegex(update.planner.DevError, 'CURRENT_SERVICE'):
            self.capture()

    def github_reports(self):
        runs = {**self.runs, 'inspect': '94000000001'}
        self.gh['actions/runs/' + runs['inspect']] = {
            **self.gh['actions/runs/' + runs['prepare']], 'id': int(runs['inspect']),
            'display_title': f'DEV update inspect {baseline.APPLICATION} on {baseline.CONTROLLER}'}
        logs = {}
        for i, (phase, run) in enumerate(runs.items()):
            job = i + 1234
            window = {'started_at': f'2026-12-03T0{i}:00:00Z', 'completed_at': f'2026-12-03T0{i}:10:00Z'}
            step = {**window, 'name': baseline.EXEC_STEP, 'status': 'completed', 'conclusion': 'success'}
            row = {**window, 'name': 'update', 'id': job, 'run_id': int(run), 'run_attempt': 1, 'head_sha': baseline.CONTROLLER,
                   'status': 'completed', 'conclusion': 'success', 'steps': [step],
                   'html_url': f'https://github.com/{baseline.g.REPOSITORY}/actions/runs/{run}/job/{job}'}
            self.gh[f'actions/runs/{run}/attempts/1/jobs?per_page=100'] = {'total_count': 1, 'jobs': [row]}
            logs[job] = (f'2026-12-03T0{i}:00:02.5000000Z ##[group]Run python3 scripts/ops/dev_runtime_update.py\n'
                         f'2026-12-03T0{i}:10:00.9000000Z {json.dumps(self.reports[phase])}').encode()
        return runs, logs

    def test_github_export_matches_all_direct_observations_and_private_generations(self):
        runs, logs = self.github_reports()
        report = baseline.export_github(runs, object(), self.gh.__getitem__, logs.__getitem__)
        self.assertEqual(report['baseline'], self.capture())
        self.assertEqual(report['sha256'], update.planner.digest(report['baseline']))
        self.assertEqual({p: ref['run'] for p, ref in report['githubJobs'].items()}, runs)
        baseline.verify_reviewed_references(report, report['sha256'], self.gh.__getitem__)
        with self.assertRaisesRegex(update.planner.DevError, 'REVIEWED_BASELINE_CHANGED'):
            baseline.verify_reviewed_references(report, '0' * 64, self.gh.__getitem__)
        with patch.dict(report['githubJobs']['stage'], job='111'), self.assertRaisesRegex(update.planner.DevError, 'REVIEWED_BASELINE_CHANGED'):
            baseline.verify_reviewed_references(report, report['sha256'], self.gh.__getitem__)

    def test_export_waits_for_same_successful_job_and_uses_only_its_native_step_window(self):
        runs, logs = self.github_reports()
        path = f"actions/runs/{runs['inspect']}/attempts/1/jobs?per_page=100"
        page = self.gh[path]
        job = page['jobs'][0]
        step = job['steps'][0]
        summaries = iter([[], [{'name': 'Set up job', 'status': 'completed', 'conclusion': 'success'}],
                          [{**step, 'completed_at': None}], [step]])

        def fetch(endpoint):
            if endpoint == path:
                return {**page, 'jobs': [{**job, 'steps': next(summaries)}]}
            return self.gh[endpoint]

        log_reads, notices, result = [], io.StringIO(), io.StringIO()

        def read_log(job_id):
            log_reads.append(job_id)
            return logs[job_id]

        argv = ['capture', 'export']
        for phase, run in runs.items():
            argv.extend(['--' + phase, run])
        with patch.object(baseline.time, 'monotonic', side_effect=[0, 0, 30, 60]), \
                patch.object(baseline.time, 'sleep') as sleep, redirect_stderr(notices), redirect_stdout(result), \
                patch.object(baseline.sys, 'argv', argv), patch.object(update.image_ops, 'github', fetch), \
                patch.object(update.image_ops, 'source_api', return_value=object()), \
                patch.object(baseline, 'actions_log', side_effect=read_log):
            self.assertEqual(baseline.main(), 0)
        expected = baseline.export_github(runs, object(), self.gh.__getitem__, logs.__getitem__)
        self.assertEqual(json.loads(result.getvalue()), expected)
        self.assertEqual(log_reads, list(logs))
        self.assertEqual(sleep.call_count, 3)
        self.assertEqual(json.loads(notices.getvalue()), {'status': 'DEV_BASELINE_WAITING_FOR_NATIVE_STEP',
                         'phase': 'inspect', 'run': runs['inspect'], 'job': job['id']})

    def test_wait_expiry_never_reads_an_unqualified_log_or_emits_an_export(self):
        runs, logs = self.github_reports()
        run = runs['inspect']
        job = self.gh[f'actions/runs/{run}/attempts/1/jobs?per_page=100']['jobs'][0]
        with patch.dict(job, steps=[]), patch.object(baseline.time, 'monotonic', side_effect=[4, 5]), \
                patch.object(baseline.time, 'sleep') as sleep, redirect_stderr(io.StringIO()), \
                self.assertRaisesRegex(update.planner.DevError, 'DEV_BASELINE_NATIVE_STEP_INCOMPLETE'):
            baseline.github_report('inspect', run, self.gh.__getitem__, lambda _: self.fail('unqualified log'),
                                   step_deadline=5)
        sleep.assert_called_once_with(1)
        with patch.dict(job, steps=[]), self.assertRaisesRegex(update.planner.DevError, 'NATIVE_STEP_PENDING'):
            baseline.reviewed_job('inspect', run, self.gh.__getitem__)

    def test_refusals_and_job_identity_drift_do_not_turn_into_polls(self):
        runs, _ = self.github_reports()
        run = runs['inspect']
        job = self.gh[f'actions/runs/{run}/attempts/1/jobs?per_page=100']['jobs'][0]
        step = job['steps'][0]
        with patch.object(baseline.time, 'sleep') as sleep:
            for rows in ([step, step], [{**step, 'conclusion': 'skipped'}], [{**step, 'conclusion': 'failure'}]):
                with self.subTest(rows=rows), patch.dict(job, steps=rows), \
                        self.assertRaisesRegex(update.planner.DevError, 'DEV_BASELINE_STEP_CHANGED'):
                    baseline.reviewed_job('inspect', run, self.gh.__getitem__, step_deadline=1)
            with patch.dict(job, head_sha='0' * 40, steps=[]), \
                    self.assertRaisesRegex(update.planner.DevError, 'DEV_BASELINE_JOB_CHANGED'):
                baseline.reviewed_job('inspect', run, self.gh.__getitem__, step_deadline=1)
            sleep.assert_not_called()

        def replace_job(_):
            job.update(id=2000, html_url=f'https://github.com/{baseline.g.REPOSITORY}/actions/runs/{run}/job/2000',
                       steps=[step])

        with patch.dict(job, steps=[]), patch.object(baseline.time, 'monotonic', return_value=0), \
                patch.object(baseline.time, 'sleep', side_effect=replace_job), redirect_stderr(io.StringIO()), \
                self.assertRaisesRegex(update.planner.DevError, 'DEV_BASELINE_JOB_CHANGED'):
            baseline.reviewed_job('inspect', run, self.gh.__getitem__, step_deadline=1)

    def test_partial_duplicate_unrelated_or_unordered_job_reports_are_rejected(self):
        runs, logs = self.github_reports()
        stage = self.gh[f"actions/runs/{runs['stage']}/attempts/1/jobs?per_page=100"]['jobs'][0]
        read = lambda: baseline.export_github(runs, object(), self.gh.__getitem__, logs.__getitem__)
        for change in ({'run_id': int(runs['promote'])}, {'name': 'another'}, {'head_sha': '9'*40},
                       {'started_at': '2026-12-02T00:00:00Z'}):
            with self.subTest(change=change), patch.dict(stage, change), self.assertRaises(update.planner.DevError):
                read()
        data = logs[1234]
        for altered in (data.splitlines()[1], data + b'\n' + data.splitlines()[1],
                        data.replace(b'00:10:00.900', b'00:10:02.900')):
            with self.subTest(log=altered[:15]), patch.dict(logs, {1234: altered}), self.assertRaises(update.planner.DevError):
                read()
        with patch.dict(self.reports['inspect']['objects']['promote-verified'], generation='999'):
            runs, logs = self.github_reports()
            with self.assertRaisesRegex(update.planner.DevError, 'SEALED_PHASE_CHANGED'):
                read()

    def test_tampered_sealed_promotion_or_late_object_change_cannot_generate_evidence(self):
        key = f'{update.RECEIPTS}{baseline.APPLICATION}/promote-verified.json'
        generation = self.cloud.current[key]
        raw = self.cloud.objects[(key, generation)]
        changed = json.loads(raw)
        changed['stageRunId'] = self.runs['prepare']
        with patch.dict(self.cloud.objects, {(key, generation): update.planner.canonical(changed)}), \
                self.assertRaisesRegex(update.planner.DevError, 'PROMOTION_RECEIPT_CHANGED'):
            self.capture()
        original = baseline.generations(self.cloud)
        with patch.object(baseline, 'generations', side_effect=[original, {**original, 'manifest': '999'}]), \
                self.assertRaisesRegex(update.planner.DevError, 'CHANGED_DURING_CAPTURE'):
            self.capture()



class ProtectedBaselineSource(unittest.TestCase):
    def test_protected_graph_requires_real_closed_295_against_real_292(self):
        release = qualification.ApprovedQualification()
        self.addCleanup(release.doCleanups)
        release.setUp()
        with patch.multiple(baseline, APPLICATION=qualification.design.MERGED, CONTROLLER=qualification.INSTALLED):
            baseline.protected_release(release.api)
            with patch.dict(release.api.prs[qualification.CONTROL_PR], state='open'), self.assertRaises(baseline.g.GitHubError):
                baseline.protected_release(release.api)


if __name__ == '__main__':
    unittest.main()
