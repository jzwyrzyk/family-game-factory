"""The paid DEV source must be a separately registered child of the recovered release."""
import base64
from copy import deepcopy
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import dev_runtime_images as images
import dev_runtime_update as update
import dev_promoted_design_baseline as baseline
from test_dev_feedback_qualification import Repository, file, ident
from test_dev_repair_hold import git_blob

g = images.environment_github
f = g.dev_feedback
candidate = f.SYNTHETIC_STAGE_RECOVERY_BASE


class RegisteredProviderLogs(unittest.TestCase):
    def test_provider_stop_reader_only_admits_the_two_pinned_jobs(self):
        import dev_incident_native_logs as logs
        enrolled = (f.SYNTHETIC_PROVIDER_FORWARD_CONTROLLER, ident('head'), ident('tree'),
                    f.SYNTHETIC_PROVIDER_ORIGINAL_STAGE, ('50000000000', 30, 'a' * 64),
                    ('50000000001', 31, 'b' * 64), f.SYNTHETIC_PROVIDER_STAGE_CONTROLLER)
        with patch.object(logs.urllib.request, 'build_opener') as opener, patch.dict(logs.os.environ, GH_TOKEN=''):
            for wrong in (None, enrolled[:6], (ident('wrong'), *enrolled[1:])):
                with patch.object(f, 'SYNTHETIC_PROVIDER_ENROLLMENT', wrong), self.assertRaisesRegex(
                        images.planner.PlanCommandFailure, 'UNENROLLED'):
                    logs.read_provider_stop_log(153892774781)
            with patch.object(f, 'SYNTHETIC_PROVIDER_ENROLLMENT', enrolled):
                for job in (153892774781, 153899778426):
                    with self.assertRaisesRegex(images.planner.PlanCommandFailure, 'TOKEN_INVALID'):
                        logs.read_provider_stop_log(job)
                    for read in (logs.read_provider_job_log, logs.read_job_log):
                        with self.assertRaisesRegex(images.planner.PlanCommandFailure, 'UNENROLLED'):
                            read(job)
                for job in (30, 31, True, '153892774781', 148543151061):
                    with self.assertRaisesRegex(images.planner.PlanCommandFailure, 'UNENROLLED'):
                        logs.read_provider_stop_log(job)
            opener.assert_not_called()

    def test_recovery_stop_is_owner_reviewed_and_rejects_skipped_authentication(self):
        import dev_promotion_incident as incident
        import json
        controller = f.SYNTHETIC_PROVIDER_FORWARD_CONTROLLER
        record = f.SYNTHETIC_PROVIDER_STOP
        self.assertEqual(record[:3], ('49930582913', 153892774781, 'failure'))
        self.assertEqual(f.SYNTHETIC_PROVIDER_POST_STOP[:3], ('49932589212', 153899778426, 'success'))
        self.assertEqual(f.SYNTHETIC_PROVIDER_POST_STOP[3], update.reserved_completion.reserved.INSPECT[3])
        actor = {'id': 362406375, 'login': 'jems-dev-plan-initiator[bot]'}
        repository = {'id': 1458033181, 'full_name': update.planner.REPOSITORY}
        common = dict(run_attempt=1, head_sha=controller, status='completed', conclusion='failure')
        run = dict(common, id=int(record[0]), workflow_id=incident.history.WORKFLOW_ID, path=update.WORKFLOW_PATH,
                   display_title=f'DEV update promote {candidate} on {controller}', head_branch='main',
                   event='workflow_dispatch', actor=actor, triggering_actor=actor,
                   repository=repository, head_repository=repository)
        auth = dict(name='Run google-github-actions/auth@c200f3691d83b41bf9bbd8638997a462592937ed',
                    status='completed', conclusion='success')
        job = dict(common, id=record[1], run_id=run['id'], name='update',
                   html_url=f'https://github.com/{update.planner.REPOSITORY}/actions/runs/{record[0]}/job/{record[1]}',
                   steps=[dict(name=incident.history.PREFLIGHT_STEP, status='completed', conclusion='success'), auth,
                          dict(name=incident.history.EXECUTE_STEP, status='completed', conclusion='failure',
                               started_at='2026-12-16T23:26:21Z', completed_at='2026-12-16T23:31:29Z')])
        records = {f'actions/runs/{record[0]}': run, f'actions/jobs/{record[1]}': job}
        report = dict(status='DEV_UPDATE_STOPPED', stage='image_only_update', check='GitHubError', retryAuthorized=False)
        raw = ('2026-12-16T23:26:21.001Z ##[group]Run python3 scripts/ops/dev_runtime_update.py\n'
               '2026-12-16T23:31:29.410Z ' + json.dumps(report)).encode()
        def verify():
            return incident.terminal('promote', records.__getitem__, {record[1]: raw}.__getitem__,
                                     controller=controller, record=record)
        with patch.object(incident.protected, 'verify_owner_review') as owner:
            self.assertEqual(verify(), report)
            owner.assert_called_once_with(record[0], environment=incident.history.ENVIRONMENT)
            for row, delta in ((auth, {'conclusion': 'skipped'}), (run, {'run_attempt': 2}),
                               (job, {'run_id': 49924227893}), (job, {'conclusion': 'success'})):
                with self.subTest(delta=delta), patch.dict(row, delta), self.assertRaises(images.planner.DevError):
                    verify()
            owner.side_effect = images.planner.DevError('missing approval')
            with self.assertRaisesRegex(images.planner.DevError, 'missing approval'):
                verify()

    def test_only_the_three_registered_phase_jobs_can_use_the_native_reader(self):
        import dev_incident_native_logs as logs
        enrollment = (ident('release'), ident('checkpoint'), ident('tree'), f.SYNTHETIC_PROVIDER_ORIGINAL_STAGE,
                      ('50000000000', 30, 'a' * 64), ('50000000001', 31, 'b' * 64), f.SYNTHETIC_PROVIDER_STAGE_CONTROLLER)
        with patch.object(logs.urllib.request, 'build_opener') as opener:
            for value in (None, enrollment[:6], (*enrollment[:4], ('1', True, 'a' * 64), *enrollment[5:])):
                with self.subTest(enrollment=value), patch.object(f, 'SYNTHETIC_PROVIDER_ENROLLMENT', value), \
                        self.assertRaisesRegex(images.planner.PlanCommandFailure, 'UNENROLLED'):
                    logs.read_provider_job_log(30)
            with patch.object(f, 'SYNTHETIC_PROVIDER_ENROLLMENT', enrollment):
                for job in (True, '30', 35):
                    with self.subTest(job=job), self.assertRaisesRegex(images.planner.PlanCommandFailure, 'UNENROLLED'):
                        logs.read_provider_job_log(job)
                with patch.dict(logs.os.environ, GH_TOKEN=''):
                    for job in (f.SYNTHETIC_PROVIDER_ORIGINAL_STAGE[1], 30, 31):
                        with self.assertRaisesRegex(images.planner.PlanCommandFailure, 'TOKEN_INVALID'):
                            logs.read_provider_job_log(job)
            opener.assert_not_called()


class ProviderSource(unittest.TestCase):
    def setUp(self):
        self.api = api = Repository()
        self.base, self.prepared, self.head, self.merge = (ident(name) for name in (
            'protected recovery', 'unregistered renderer', 'registered renderer', 'merged renderer'))
        parents = {self.base: [g.DEV_ONLY_MERGED_SOURCE], self.prepared: [self.base],
                   self.head: [self.prepared], self.merge: [self.base, self.head]}
        api.parents.update(parents)
        api.tree_ids.update({sha: ident('tree ' + sha) for sha in parents})
        api.tree_ids[self.merge] = api.tree_ids[self.head]
        self.enrolled = (self.base, self.prepared, api.tree_ids[self.prepared],
                         ('10', 20, 'a' * 64), ('11', 21, 'b' * 64), ('12', 22, 'c' * 64))
        self.enterContext(patch.object(f, 'SYNTHETIC_PROVIDER_ENROLLMENT', self.enrolled))
        before = {f.REGISTRY: file(api.blob(api.registry)), f.MODULE: file(ident('original'))}
        prepared = {**before, **{p: file(ident(p)) for p in f.SYNTHETIC_PROVIDER_PATHS - {f.REGISTRY}}}
        old = b'\nSYNTHETIC_PROVIDER_ENROLLMENT = None\n'
        record = b'\nSYNTHETIC_PROVIDER_ENROLLMENT = ' + repr(self.enrolled).encode() + b'\n'
        for raw in (old, record):
            api.blobs[git_blob(raw)] = {'sha': git_blob(raw), 'encoding': 'base64', 'content': base64.b64encode(raw).decode()}
        prepared[f.MODULE] = file(git_blob(old))
        sealed = {**prepared, f.MODULE: file(git_blob(record))}
        for sha, entries in ((self.base, before), (self.prepared, prepared), (self.head, sealed)):
            api.trees[api.tree_ids[sha]] = entries
        self.pr = api.prs[322] = {**api.pr(322, f.SYNTHETIC_PROVIDER_BRANCH, self.base, self.head, self.merge),
                                  'merged_by': {'id': 356692244}}
        self.enterContext(patch.object(api, 'pages', return_value=[self.pr]))
        api.main = self.merge
        self.predecessor = self.enterContext(patch.object(f, 'synthetic_stage_recovery_controller', return_value=True))
        self.arcade = self.enterContext(patch.object(f, 'original_readback_ci'))
        self.docs = self.enterContext(patch.object(f, 'protected_documentation_passed', return_value=True))
        self.current = self.enterContext(patch.object(images.protected, 'current_main'))

    def admit(self, operation='provider-plan', **kwargs):
        return images.verify_update_candidate({'candidate': candidate, 'source': self.merge, 'operation': operation},
                                               self.api, provider_preflight=True, **kwargs)

    def test_static_test_hold_and_qualified_private_preflight(self):
        with self.assertRaises(g.StaticTestHeld):
            g._current_target(self.api, self.merge)
        self.arcade.assert_not_called()
        self.assertEqual(self.admit(), 'release')
        self.predecessor.assert_called_with(g, self.api, candidate, self.base, verify_ci=True)
        self.arcade.assert_called_once()
        self.docs.assert_called_with(g, self.api, self.merge)
        self.current.assert_called_with(self.merge)

    def test_provider_preflight_requires_serving_evidence_for_the_original_application(self):
        request = {'candidate': candidate, 'source': self.merge, 'operation': 'provider-stage'}
        proof = {'syntheticPrivacyRelease': candidate, 'testedSha': candidate}
        with patch.object(images, 'repaired_ci', return_value=proof) as ci, \
                patch.object(update, 'check_provider_release_reports') as serving:
            self.assertEqual(update.qualify_source(request, self.api), proof)
            self.assertEqual(ci.call_args.args, (request, self.api))
            self.assertIs(ci.call_args.kwargs['recheck'].keywords['provider_preflight'], True)
            release, controller, runs, objects = serving.call_args.args
            self.assertEqual((release, controller), (candidate, self.base))
            self.assertEqual(tuple(runs.values()), self.enrolled[3:])
            self.assertIn(update.synthetic_recovery.INTENT, objects)
            serving.side_effect = images.planner.DevError('missing report')
            with self.assertRaisesRegex(images.planner.DevError, 'missing report'):
                update.qualify_source(request, self.api)
            ci.return_value = {'testedSha': candidate}
            with self.assertRaisesRegex(images.planner.DevError, 'PROVIDER_CONTROLLER_REQUIRED'):
                update.qualify_source(request, self.api)

    def test_forward_provider_requires_the_separately_qualified_successor_and_original_stage(self):
        forward = (self.base, *self.enrolled[1:3], f.SYNTHETIC_PROVIDER_ORIGINAL_STAGE,
                   ('50000000000', 30, 'a' * 64), ('50000000001', 31, 'b' * 64), f.SYNTHETIC_PROVIDER_STAGE_CONTROLLER)
        self.api.parents[self.base] = [f.REVIEW_REPAIR_BASE, f.SYNTHETIC_PROVIDER_FORWARD_HEAD]
        prior = b'\nSYNTHETIC_PROVIDER_ENROLLMENT = None\n'
        sealed = prior.replace(b'None', repr(forward).encode())
        self.api.blobs[git_blob(sealed)] = {'sha': git_blob(sealed), 'encoding': 'base64',
                                             'content': base64.b64encode(sealed).decode()}
        self.api.tree(self.head)[f.MODULE] = file(git_blob(sealed))
        with patch.object(f, 'SYNTHETIC_PROVIDER_ENROLLMENT', forward), \
                patch.object(f, 'SYNTHETIC_PROVIDER_FORWARD_CONTROLLER', self.base):
            with patch.object(f, 'SYNTHETIC_PROVIDER_FORWARD_CONTROLLER', ident('unregistered merge')), \
                    self.assertRaisesRegex(g.GitHubError, 'FORWARD_CONTROLLER'):
                self.admit()
            for parents in ([f.RESERVED_BASE, f.SYNTHETIC_PROVIDER_FORWARD_HEAD],
                            [f.REVIEW_REPAIR_BASE, ident('unreviewed successor')],
                            [f.REVIEW_REPAIR_BASE], [f.REVIEW_REPAIR_BASE, f.SYNTHETIC_PROVIDER_FORWARD_HEAD, self.head]):
                with self.subTest(parents=parents), patch.dict(self.api.parents, {self.base: parents}), \
                        self.assertRaisesRegex(g.GitHubError, 'FORWARD_CONTROLLER'):
                    self.admit()
            for run in ('48371066342', '49924227893', '49927947916', '49930582913', '49932589212'):
                old = (*forward[:4], (run, 30, 'a' * 64), *forward[5:])
                with patch.object(f, 'SYNTHETIC_PROVIDER_ENROLLMENT', old), \
                        self.assertRaisesRegex(g.GitHubError, 'FORWARD_CONTROLLER'):
                    self.admit()
            with patch.object(f, 'interrupted_promotion_controller', return_value=True) as gate:
                self.assertEqual(self.admit(), 'release')
                gate.assert_called_once_with(g, self.api, candidate, self.base, verify_ci=True)
                self.predecessor.assert_not_called()
                gate.return_value = False
                with self.assertRaisesRegex(g.GitHubError, 'PROTECTED_MERGES'):
                    self.admit()
                with patch.object(f, 'SYNTHETIC_PROVIDER_ENROLLMENT', (*forward[:-1], ident('spoof'))), self.assertRaisesRegex(g.GitHubError, 'FORWARD_CONTROLLER'):
                    self.admit()

    def test_frozen_paths_missing_ci_and_other_authorities_stop(self):
        with patch.dict(self.api.tree(self.prepared), {'server/gateway.ts': file(ident('changed'))}), \
                self.assertRaisesRegex(g.GitHubError, 'SCOPE_CHANGED'):
            self.admit()
        with patch.dict(self.pr, merged_by={'id': 0}), self.assertRaisesRegex(g.GitHubError, 'PROTECTED_MERGES'):
            self.admit()
        for operation in ('stage', 'promote', 'prepare'):
            with self.subTest(operation=operation), self.assertRaises(images.planner.DevError):
                self.admit(operation)
        with self.assertRaises(images.planner.DevError):
            self.admit(fixed_controller=ident('builder'))
        self.docs.return_value = False
        with self.assertRaisesRegex(g.GitHubError, 'PUSH_REQUIRED'):
            self.admit()
        with patch.object(f, 'SYNTHETIC_PROVIDER_ENROLLMENT', None), self.assertRaises(images.planner.DevError):
            self.admit()


class ServingReports(unittest.TestCase):
    def setUp(self):
        self.original = {'manifest', 'prepare-intent', 'prepared', 'stage-intent', update.synthetic_recovery.INTENT}
        objects = {name: {'generation': '101', 'sha256': 'f' * 64} for name in self.original | {'stage-verified', 'promote-intent', 'promote-verified'}}
        objects['manifest'] = {'generation': update.synthetic_recovery.MANIFEST_GENERATION, 'sha256': update.synthetic_recovery.MANIFEST_SHA}
        objects['stage-intent'] = update.synthetic_recovery_pin()
        services = {}
        for component in update.release.ORDER:
            revision = update.synthetic_recovery.name(component)
            image = 'example/' + component + '@sha256:' + 'c' * 64
            services[component] = {'configurationAndAccessVerified': True, 'latestRevision': revision,
                                   'latestIdentity': 'candidate', 'latestImage': image,
                                   'traffic': {revision: {'identity': 'candidate', 'percent': 100, 'image': image}}}
        self.reports = {'stage': {'status': 'DEV_UPDATE_STAGED', 'stageRunId': '10', 'stageGeneration': '101', 'stageSha256': 'f' * 64},
                        'promote': {'status': 'DEV_UPDATE_PROMOTED', 'authenticatedJourneysVerified': False, 'receiptGeneration': '101'},
                        'inspect': {'status': 'DEV_UPDATE_OBSERVED', 'retryAuthorized': False, 'objects': objects, 'services': services}}
        self.controller = ident('recovery')
        def report(phase, run, *args, release_source):
            self.assertEqual(release_source, (candidate, self.controller))
            return (self.reports[phase], {'run': run, 'job': run},
                    {'id': int(run), 'steps': [{'name': update.recovery.PREFLIGHT_STEP, 'status': 'completed', 'conclusion': 'success'}]})
        self.enterContext(patch.object(baseline, 'github_report', side_effect=report))

    def pins(self):
        return {phase: (str(i), i, update.planner.digest(report)) for i, (phase, report) in enumerate(self.reports.items(), 10)}

    def verify(self, pins=None):
        update.check_provider_release_reports(candidate, self.controller, pins or self.pins(), self.original)

    def test_exact_serving_state_and_original_pins(self):
        self.verify()
        pins = self.pins()
        self.reports['inspect']['services']['app']['latestIdentity'] = 'baseline'
        with self.assertRaisesRegex(images.planner.DevError, 'ORIGINAL_RELEASE_CHANGED'):
            self.verify(pins)
        with self.assertRaisesRegex(images.planner.DevError, 'SERVING_RELEASE_CHANGED'):
            self.verify()
        objects = self.reports['inspect']['objects']
        objects['stage-intent'] = {'generation': '102', 'sha256': 'e' * 64}
        with self.assertRaisesRegex(images.planner.DevError, 'ORIGINAL_GENERATION_CHANGED'):
            self.verify()

    def test_forward_serving_reports_keep_original_stage_on_first_controller(self):
        stage_controller = f.SYNTHETIC_PROVIDER_STAGE_CONTROLLER
        original = self.reports['inspect']['objects']
        marker = 'promote-recovery-intent'
        refs = {k: ref for k, ref in original.items() if k != 'promote-verified'}
        reserved = update.reserved_completion.reserved
        reserve = dict(reserved.RESERVATION)
        self.controller = f.SYNTHETIC_PROVIDER_FORWARD_CONTROLLER
        partial = {'status': 'DEV_UPDATE_OBSERVED', 'candidate': candidate, 'retryAuthorized': False, 'objects': refs.copy(),
                   'savedBaseline': {c: {'revision': 'original-' + c} for c in update.release.ORDER}}
        incident = SimpleNamespace(CONTROLLER=stage_controller, FORWARD_CONTROLLER=f.FORWARD_READER_BASE,
                                   RUNS={'stage': f.SYNTHETIC_PROVIDER_ORIGINAL_STAGE}, MARKER=marker,
                                   OBJECTS=refs, INSPECT_RUN='48172382152', FORWARD_INSPECT_RUN='48316852906',
                                   verified_history=Mock(return_value=partial), terminal=Mock(), read_job_log=Mock())
        partial['services'] = {}
        for name, service in self.reports['inspect']['services'].items():
            partial['services'][name] = {'latestImage': service['latestImage'],
                                         'resourceVersion': {'uid': 'uid-' + name, 'generation': '10',
                                                             'resourceVersion': 'status'}}
            service['resourceVersion'] = {'uid': 'uid-' + name, 'generation': '11' if name == 'app' else '10'}
        self.enterContext(patch.object(reserved.incident, 'OBJECTS', refs))
        reserved_read = deepcopy(partial)
        reserved_read['objects'][marker] = dict(reserve)
        failed = {'status': 'DEV_UPDATE_STOPPED', 'stage': 'image_only_update',
                  'check': 'GITHUB_API_HTTP_503_RETRY_AFTER_3_READ_PULLS', 'retryAuthorized': False}
        stopped = dict(failed, check='GitHubError')
        unchanged = deepcopy(reserved_read)
        def terminal(phase, fetch, log, *, controller, record):
            if controller == self.controller:
                from dev_incident_native_logs import read_provider_stop_log
                self.assertIs(log, read_provider_stop_log)
                expected = f.SYNTHETIC_PROVIDER_STOP if phase == 'promote' else f.SYNTHETIC_PROVIDER_POST_STOP
                self.assertEqual(record, expected)
                return stopped if phase == 'promote' else unchanged
            self.assertEqual(controller, reserved.CONTROLLER)
            self.assertEqual(record, reserved.FAILED if phase == 'promote' else reserved.INSPECT)
            return failed if phase == 'promote' else reserved_read
        incident.terminal.side_effect = terminal
        self.reports['inspect'].update(savedBaseline=partial['savedBaseline'])
        self.reports['inspect']['objects'][marker] = reserve
        self.reports['promote'].update(rollbackAfterPromotionAllowed=False, receiptSha256=original['promote-verified']['sha256'],
                                       promotionRecovery={'reservation': dict(reserve), 'inspectRunId': reserved.INSPECT[0],
                                                          'appCommandIssued': True})
        self.reports['stage']['stageRunId'] = incident.RUNS['stage'][0]
        runs = {phase: (str(i), i, update.planner.digest(report)) for i, (phase, report) in
                enumerate(self.reports.items(), 50000000000)}
        runs['stage'] = (*incident.RUNS['stage'][:2], update.planner.digest(self.reports['stage']))
        def native(phase, run, *args, release_source):
            self.assertEqual(release_source, (candidate, stage_controller if phase == 'stage' else self.controller))
            jid = runs[phase][1]
            return (self.reports[phase], {'run': run, 'job': str(jid)},
                    {'id': jid, 'steps': [{'name': update.recovery.PREFLIGHT_STEP, 'status': 'completed', 'conclusion': 'success'}]})
        def verify():
            pins = {phase: (*runs[phase][:2], update.planner.digest(r)) for phase, r in self.reports.items()}
            with patch.object(baseline, 'github_report', side_effect=native), patch.object(f, 'SYNTHETIC_PROVIDER_ORIGINAL_STAGE', runs['stage']):
                update.check_provider_release_reports(candidate, self.controller, pins, self.original | {marker}, forward_incident=incident)
        verify()
        incident.verified_history.assert_called_once_with()
        self.assertEqual([call.kwargs['record'] for call in incident.terminal.call_args_list],
                         [reserved.FAILED, reserved.INSPECT, f.SYNTHETIC_PROVIDER_STOP, f.SYNTHETIC_PROVIDER_POST_STOP])
        for delta in ({'check': 'GitHubHTTPError'}, {'retryAuthorized': True}, {'stage': 'protected_update_source'}):
            with patch.dict(stopped, delta), self.assertRaisesRegex(images.planner.DevError, 'RECOVERY_FAILURE_CHANGED'):
                verify()
        with patch.dict(unchanged['services']['app']['resourceVersion'], generation='11'), self.assertRaisesRegex(
                images.planner.DevError, 'RECOVERY_OBSERVATION_CHANGED'):
            verify()
        with patch.dict(runs, promote=('49932589212', *runs['promote'][1:])), self.assertRaisesRegex(
                images.planner.DevError, 'FORWARD_CONTROLLERS_REQUIRED'):
            verify()
        outcome = self.reports['promote']['promotionRecovery']
        with patch.dict(outcome, appCommandIssued=False):
            verify()
        for delta in ({'inspectRunId': incident.INSPECT_RUN}, {'appCommandIssued': 1},
                      {'reservation': {'generation': '555', 'sha256': 'f' * 64}}):
            with self.subTest(delta=delta), patch.dict(outcome, delta), self.assertRaises(images.planner.DevError):
                verify()
        with patch.dict(reserved_read['objects'][marker], generation='555'), self.assertRaises(images.planner.DevError):
            verify()
        with patch.dict(failed, check='COMMAND_FAILED'), self.assertRaisesRegex(images.planner.DevError, 'FAILURE_CHANGED'):
            verify()
        with patch.dict(original, {marker: {'generation': '999', 'sha256': 'd' * 64}}), \
                patch.dict(outcome, reservation=original[marker]), self.assertRaises(images.planner.DevError):
            verify()
        for component, changed in (('app', {'generation': '10'}), ('coach', {'generation': '11'}), ('app', {'uid': 'replaced'})):
            service = self.reports['inspect']['services'][component]
            with self.subTest(component=component, changed=changed), patch.dict(service['resourceVersion'], changed), \
                    self.assertRaisesRegex(images.planner.DevError, 'SERVING_GENERATION_CHANGED'):
                verify()

        with patch.object(incident, 'verified_history', side_effect=images.planner.DevError('original inspection missing')), \
                self.assertRaisesRegex(images.planner.DevError, 'original inspection missing'):
            verify()
        for obj, delta in ((partial, {'retryAuthorized': True}), (self.reports['promote'], {'receiptSha256': '0' * 64}),
                           (original, {'promote-intent': {'generation': '999', 'sha256': 'c'*64}}), (reserve, {'generation': '123'})):
            with self.subTest(delta=delta), patch.dict(obj, delta), self.assertRaises(images.planner.DevError):
                verify()


class ProviderEvidenceWindow(unittest.TestCase):
    def setUp(self):
        self.enrollment = (f.SYNTHETIC_PROVIDER_FORWARD_CONTROLLER, ident('prepared'), ident('tree'),
                           f.SYNTHETIC_PROVIDER_ORIGINAL_STAGE, ('50000000001', 71, 'e' * 64),
                           ('50000000002', 72, 'f' * 64), f.SYNTHETIC_PROVIDER_STAGE_CONTROLLER)
        self.enterContext(patch.object(f, 'SYNTHETIC_PROVIDER_ENROLLMENT', self.enrollment))
        self.request = {'candidate': candidate, 'operation': 'provider-plan', 'source': ident('renderer')}
        self.stage = {'id': self.enrollment[3][1], 'run_id': int(self.enrollment[3][0]), 'run_attempt': 1,
                      'head_sha': f.SYNTHETIC_PROVIDER_STAGE_CONTROLLER, 'conclusion': 'success',
                      'status': 'completed', 'name': 'update', 'started_at': '2026-12-08T21:22:20Z'}
        self.artifact = {'id': images.PROVIDER_APPLICATION_ARCHIVE, 'expired': False,
                         'digest': images.PROVIDER_APPLICATION_DIGEST, 'expires_at': '2027-01-06T23:23:04Z'}
        repo = {'id': g.REPOSITORY_ID, 'full_name': g.REPOSITORY}
        self.push = {'id': images.PROVIDER_RECOVERY_RUN, 'event': 'push', 'head_branch': 'main', 'run_attempt': 1,
                     'head_sha': self.enrollment[0], 'path': images.ci_evidence.WORKFLOW,
                     'status': 'completed', 'conclusion': 'success', 'repository': repo, 'head_repository': repo}
        self.api = Mock()
        self.api.request.side_effect = lambda url: {
            f"{g.PREFIX}/actions/runs/{images.PROVIDER_RECOVERY_RUN}": self.push,
            f"{g.PREFIX}/actions/jobs/{self.stage['id']}": self.stage,
            f"{g.PREFIX}/actions/artifacts/{images.PROVIDER_APPLICATION_ARCHIVE}": self.artifact}[url]
        self.current = {'testedSha': self.request['source'], 'sourceHeadSha': self.request['source'],
                        'runAttempt': 1, 'runId': 999}
        self.recovery = {'testedSha': self.enrollment[0], 'sourceHeadSha': self.enrollment[0],
                         'sourceTree': images.PROVIDER_RECOVERY_TREE,
                         'runAttempt': 1, 'runId': images.PROVIDER_RECOVERY_RUN,
                         'receiptArtifactId': 19, 'receiptArchiveSha256': 'sha256:' + 'd' * 64}
        self.historical = {'testedSha': candidate, 'sourceHeadSha': candidate, 'runAttempt': 1,
                           'runId': images.PROVIDER_APPLICATION_RUN,
                           'receiptArtifactId': images.PROVIDER_APPLICATION_ARCHIVE,
                           'receiptArchiveSha256': images.PROVIDER_APPLICATION_DIGEST}
        proofs = {self.enrollment[0]: self.recovery, candidate: self.historical, self.request['source']: self.current}
        self.verify = self.enterContext(patch.object(images.ci_evidence, 'verify_full_ci',
                                        side_effect=lambda api, sha, *a, **kw: proofs[sha]))
        self.enterContext(patch.object(images.time, 'time', return_value=images.ci_evidence.timestamp('2026-12-16T12:00:00Z')))

    def test_final_check_reopens_registered_history_for_each_provider_phase(self):
        # Calling synthetic_dev_release here with the raw reader would reopen
        # archived #300 as a fresh submission and reject its original CI.
        with patch.object(f, 'synthetic_dev_release', side_effect=AssertionError('raw history')), \
                patch.object(f, 'synthetic_provider_controller', return_value=True) as verify:
            for phase in sorted(images.PROVIDER_READ_OPERATIONS):
                with self.subTest(phase=phase):
                    request = {**self.request, 'operation': phase}
                    self.assertTrue(images.synthetic_source_matches(request, self.api, provider_history=True))
                    verify.assert_called_with(g, self.api, candidate, request['source'])
            self.assertEqual(verify.call_count, len(images.PROVIDER_READ_OPERATIONS))
            verify.return_value = False
            self.assertFalse(images.synthetic_source_matches(self.request, self.api, provider_history=True))
            verify.side_effect = g.GitHubError('RESERVED_ARCHIVE_CHANGED')
            with self.assertRaisesRegex(g.GitHubError, 'RESERVED_ARCHIVE_CHANGED'):
                images.synthetic_source_matches(self.request, self.api, provider_history=True)

    def test_archived_provider_route_never_qualifies_images_or_another_application(self):
        with patch.object(f, 'synthetic_dev_release', return_value=False) as ordinary, \
                patch.object(f, 'synthetic_provider_controller', side_effect=AssertionError('wrong route')):
            for change in ({'operation': 'promote'}, {'operation': 'inspect'}, {'source': candidate},
                           {'candidate': ident('different')}, {'operation': 'unknown'}):
                with self.subTest(change=change):
                    self.assertFalse(images.synthetic_source_matches(
                        {**self.request, **change}, self.api, provider_history=True))
            ordinary.assert_not_called()
            self.assertFalse(images.synthetic_source_matches(self.request, self.api, provider_history=False))
            ordinary.assert_called_once_with(g, self.api, candidate)

    def test_provider_reads_never_enter_the_image_executor(self):
        for enrollment in (None, self.enrollment):
            with patch.object(f, 'SYNTHETIC_PROVIDER_ENROLLMENT', enrollment), \
                    patch.object(update, 'load_inputs') as inputs:
                for phase in sorted(images.PROVIDER_READ_OPERATIONS):
                    cloud = Mock()
                    request = {**self.request, 'operation': phase}
                    with self.subTest(registered=bool(enrollment), phase=phase), self.assertRaisesRegex(
                            images.planner.DevError, '^DEV_INTERRUPTED_PROMOTION_PHASE_FORBIDDEN$'):
                        update.execute(cloud, {}, request, {'syntheticPrivacyRelease': candidate})
                    self.assertEqual(cloud.mock_calls, [])
                inputs.assert_not_called()

    def test_current_controller_and_stage_bound_archive(self):
        value = images.provider_application_ci(self.request, self.api)
        self.assertEqual(value['providerControllerCI'], self.current)
        self.assertEqual(value['testedSha'], candidate)
        self.assertEqual(value['applicationVerifiedAtStage'], self.enrollment[3][0])
        self.assertEqual(value['recoveryControllerCI'], self.recovery)
        fresh, recovery, original = self.verify.call_args_list
        self.assertNotIn('now', fresh.kwargs)
        self.assertNotIn('now', recovery.kwargs)
        self.assertEqual(recovery.args, (self.api, self.enrollment[0], 'release', None))
        self.assertEqual(original.kwargs['now'], images.ci_evidence.timestamp(self.stage['started_at']))

    def test_recovery_must_match_the_protected_first_push(self):
        for change in ({'runAttempt': 2}, {'runId': 49924227893}, {'sourceTree': ident('other')},
                       {'sourceHeadSha': f.REVIEW_REPAIR_BASE}, {'testedSha': f.REVIEW_REPAIR_BASE},
                       {'receiptArtifactId': None}, {'receiptArchiveSha256': 'invalid'}):
            with self.subTest(change=change), patch.dict(self.recovery, change), \
                    self.assertRaisesRegex(images.planner.DevError, 'RECOVERY_PUSH_CHANGED'):
                images.provider_application_ci(self.request, self.api)

    def test_rerun_dispatch_wrong_controller_or_incomplete_push_is_rejected(self):
        for change in ({'id': 49925537566}, {'run_attempt': 2}, {'event': 'workflow_dispatch'},
                       {'head_branch': 'other'}, {'head_sha': f.REVIEW_REPAIR_BASE}, {'status': 'queued'},
                       {'conclusion': 'failure'}, {'path': 'different'}, {'head_repository': {}}):
            with self.subTest(change=change), patch.dict(self.push, change), \
                    self.assertRaisesRegex(images.planner.DevError, 'RECOVERY_PUSH_CHANGED'):
                images.provider_application_ci(self.request, self.api)

    def test_stop_is_checked_against_enrolled_promotion_before_serving_reports(self):
        proof = {'syntheticPrivacyRelease': candidate}
        with patch.object(update.protected, 'current_main'), \
                patch.object(images, 'verify_update_candidate', return_value='release'), \
                patch.object(images, 'repaired_ci', return_value=proof), \
                patch.object(update, 'verify_reserved_stop') as stopped, \
                patch.object(update, 'check_provider_release_reports') as reports:
            self.assertEqual(update.qualify_source(self.request, self.api), proof)
            stopped.assert_called_once_with(self.api, {'run': self.enrollment[4][0]})
            reports.assert_called_once()
            self.assertEqual(reports.call_args.args[1], self.enrollment[0])
            reports.reset_mock()
            stopped.side_effect = images.planner.DevError('DEV_RESERVED_PREFLIGHT_STEP_CHANGED')
            with self.assertRaisesRegex(images.planner.DevError, 'PREFLIGHT_STEP_CHANGED'):
                update.qualify_source(self.request, self.api)
            reports.assert_not_called()

    def test_invalid_current_proof_changed_archive_expiry_wrong_stage_and_non_provider_rejected(self):
        for obj, delta in ((self.current, {'runAttempt': 2}), (self.historical, {'runId': 1}),
                           (self.historical, {'receiptArchiveSha256': 'sha256:' + '0' * 64}),
                           (self.stage, {'head_sha': ident('other')}), (self.artifact, {'expired': True}),
                           (self.artifact, {'expires_at': '2026-12-12T00:00:00Z'}), (self.request, {'operation': 'promote'})):
            with self.subTest(delta=delta), patch.dict(obj, delta), self.assertRaises(images.planner.DevError):
                images.provider_application_ci(self.request, self.api)
