"""The paid DEV source must be a separately registered child of the recovered release."""
import base64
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
    def test_only_the_three_registered_phase_jobs_can_use_the_native_reader(self):
        import dev_incident_native_logs as logs
        enrollment = (ident('release'), ident('checkpoint'), ident('tree'), f.SYNTHETIC_PROVIDER_ORIGINAL_STAGE,
                      ('49000000000', 30, 'a' * 64), ('49000000001', 31, 'b' * 64), f.SYNTHETIC_PROVIDER_STAGE_CONTROLLER)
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
                   ('49000000000', 30, 'a' * 64), ('49000000001', 31, 'b' * 64), f.SYNTHETIC_PROVIDER_STAGE_CONTROLLER)
        self.api.parents[self.base] = [f.FORWARD_READER_BASE, ident('registered reader head')]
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
            with patch.dict(self.api.parents, {self.base: [f.SYNTHETIC_PROVIDER_STAGE_CONTROLLER, ident('old forward head')]}), \
                    self.assertRaisesRegex(g.GitHubError, 'FORWARD_CONTROLLER'):
                self.admit()
            predates_inspection = (*forward[:4], ('48316852906', 30, 'a' * 64), *forward[5:])
            with patch.object(f, 'SYNTHETIC_PROVIDER_ENROLLMENT', predates_inspection), \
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
        reserve = {'generation': '207', 'sha256': 'd' * 64}
        partial = {'status': 'DEV_UPDATE_OBSERVED', 'candidate': candidate, 'retryAuthorized': False, 'objects': refs.copy(),
                   'savedBaseline': {c: {'revision': 'original-' + c} for c in update.release.ORDER}}
        incident = SimpleNamespace(CONTROLLER=stage_controller, FORWARD_CONTROLLER=f.FORWARD_READER_BASE,
                                   RUNS={'stage': f.SYNTHETIC_PROVIDER_ORIGINAL_STAGE}, MARKER=marker,
                                   OBJECTS=refs, INSPECT_RUN='48172382152', FORWARD_INSPECT_RUN='48316852906',
                                   verified_history=Mock(return_value=partial))
        partial['services'] = {}
        for name, service in self.reports['inspect']['services'].items():
            partial['services'][name] = {'latestImage': service['latestImage'],
                                         'resourceVersion': {'uid': 'uid-' + name, 'generation': '10'}}
            service['resourceVersion'] = {'uid': 'uid-' + name, 'generation': '11' if name == 'app' else '10'}
        self.reports['inspect'].update(savedBaseline=partial['savedBaseline'])
        self.reports['inspect']['objects'][marker] = reserve
        self.reports['promote'].update(rollbackAfterPromotionAllowed=False, receiptSha256=original['promote-verified']['sha256'],
                                       promotionRecovery={'reservation': dict(reserve), 'inspectRunId': incident.INSPECT_RUN})
        self.reports['stage']['stageRunId'] = incident.RUNS['stage'][0]
        runs = {phase: (str(i), i, update.planner.digest(report)) for i, (phase, report) in
                enumerate(self.reports.items(), 49000000000)}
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
