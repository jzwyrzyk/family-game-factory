"""Check the protected route and command boundaries for the reviewed promotion successor."""
import ast
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import Mock, patch

import dev_runtime_update as update
from test_dev_stage_recovery import TARGET, synthetic_manifests

images = update.image_ops
lane = update.synthetic_recovery
feedback = images.environment_github.dev_feedback
SUCCESSOR = 'a' * 40


def request(phase='promote'):
    return {**lane.BASE, 'source': SUCCESSOR, 'operation': phase, 'run': '50000000000',
            'manifestGeneration': lane.MANIFEST_GENERATION, 'manifestSha256': lane.MANIFEST_SHA,
            'stageGeneration': '1796766122621431',
            'stageSha256': 'eedfeda77e5c805bd8ea181f89454c8fd50893091a973da86feb6869d1b15b3a',
            'stageRunId': '48152004042'}


class ForwardRuntimeTests(unittest.TestCase):
    def test_only_reviewed_promotion_passes_source_gate(self):
        api = Mock()
        with patch.object(feedback, 'interrupted_promotion_controller', return_value=True) as gate, \
             patch.object(images.protected, 'current_main') as main:
            self.assertEqual(images.verify_update_candidate(request(), api), 'release')
            gate.assert_called_once_with(images.environment_github, api, lane.CANDIDATE, SUCCESSOR, verify_ci=True)
            main.assert_called_once_with(SUCCESSOR)
            for override, flags in (({'operation': 'stage'}, {}), ({'operation': 'rollback'}, {}),
                                    ({'operation': 'prepare'}, {}), ({'operation': 'provider-plan'}, {}),
                                    ({'operation': 'build'}, {}), ({'servicesRetry': True}, {}),
                                    ({}, {'provider_preflight': True}), ({}, {'fixed_controller': SUCCESSOR})):
                with self.subTest(override=override, flags=flags), self.assertRaises(update.planner.DevError):
                    images.verify_update_candidate({**request(), **override}, api, **flags)
            gate.assert_called_once()
            gate.return_value = False
            with self.assertRaisesRegex(update.planner.DevError, 'CONTROLLER_REQUIRED'):
                images.verify_update_candidate(request(), api)

    def test_execute_selects_only_forward_completion(self):
        before, manifest = synthetic_manifests()
        before['budget'] = dict.fromkeys(before['budget'], 1)
        source = {**request(), 'previousManifestSha256': update.fingerprint(before)}
        proof = {'syntheticPrivacyRelease': lane.CANDIDATE}
        cloud = Mock()
        with patch.object(update, 'load_inputs', return_value=(before, manifest, [])), \
             patch.object(lane, 'PREVIOUS_SHA', update.fingerprint(before)), \
             patch.object(update.forward_promotion, 'complete', return_value={'receiptGeneration': '9'}) as complete, \
             patch.object(update, 'bind_stage', side_effect=AssertionError('ordinary promotion entered')):
            for phase in ('stage', 'rollback', 'prepare', 'provider-plan'):
                with self.subTest(phase=phase), self.assertRaisesRegex(update.planner.DevError, 'PHASE_FORBIDDEN'):
                    update.execute(cloud, TARGET, {**source, 'operation': phase}, proof)
            self.assertEqual(update.execute(cloud, TARGET, source, proof), {'receiptGeneration': '9'})
            args = complete.call_args
            self.assertEqual(args.args[:5], (cloud, source, manifest, before, []))
            self.assertEqual(args.args[5]['ciEvidence'], proof)
            self.assertIs(args.kwargs['read_json'], update.read_json)
            complete.assert_called_once()
            cloud.append.assert_not_called()

    def test_inspection_reads_forward_marker_and_stays_read_only(self):
        req = request('inspect')
        cloud = Mock()
        path = lane.key(update.forward_promotion.INTENT)
        cloud.receipt_generation.side_effect = lambda p: '100' if p == path else None
        marker = {'run': '123', 'status': 'fixture'}
        with patch.object(update, 'observe_services', return_value={}), \
             patch.object(update, 'read_json', return_value=marker) as read, \
             patch.object(update.protected, 'current_main') as main:
            self.assertIsNone(update.qualify_source(req))
            main.assert_called_once_with(SUCCESSOR)
            result = update.execute(cloud, TARGET, req)
        read.assert_called_once_with(cloud, update.RECEIPTS + path, '100', None)
        self.assertEqual(result['objects'][update.forward_promotion.INTENT],
                         {'generation': '100', 'sha256': update.planner.digest(marker)})
        self.assertIs(result['retryAuthorized'], False)
        cloud.append.assert_not_called()
        cloud.run.assert_not_called()

    def test_app_only_traffic_and_create_only_receipt_targets(self):
        cloud = object.__new__(update.Cloud)
        cloud.request, cloud.target = request(), TARGET
        command = ('run', 'services', 'update-traffic', 'jems-dev-app', '--region', TARGET['region'],
                   '--to-revisions', lane.name('app') + '=100')
        with patch.object(images, 'verify_update_candidate') as qualify, patch.object(images.Cloud, 'run') as run:
            events = []
            qualify.side_effect = lambda *args: events.append('source')
            run.side_effect = lambda *args: events.append('write')
            cloud.run(*command, before_forward_write=lambda: events.append('latches-and-app'))
            self.assertEqual(events, ['source', 'latches-and-app', 'write'])
            qualify.assert_called_once_with(cloud.request)
            run.assert_called_once_with(*command)
            for changed in (command[:3] + ('jems-dev-gateway',) + command[4:],
                            command[:-1] + ('LATEST=100',), command[:-1] + (lane.name('app') + '=50',),
                            command + ('--quiet',), command[:2] + ('update',) + command[3:]):
                with self.subTest(changed=changed), self.assertRaisesRegex(update.planner.DevError, 'MUTATION_FORBIDDEN'):
                    cloud.run(*changed, before_forward_write=Mock())
            with self.assertRaisesRegex(update.planner.DevError, 'MUTATION_FORBIDDEN'):
                cloud.run(*command)
            with self.assertRaisesRegex(update.planner.DevError, 'stale'):
                cloud.run(*command, before_forward_write=Mock(side_effect=update.planner.DevError('stale')))
            cloud.request = request('inspect')
            with self.assertRaisesRegex(update.planner.DevError, 'MUTATION_FORBIDDEN'):
                cloud.run(*command, before_forward_write=Mock())
            run.assert_called_once()
        with patch.object(images.Cloud, 'append') as append:
            cloud.request = request()
            for allowed in (lane.key(update.forward_promotion.INTENT), lane.key('promote-verified')):
                cloud.append(allowed, {})
            for path in (lane.key('promote-intent'), lane.key('stage-verified'), 'other/promote-verified.json'):
                with self.assertRaisesRegex(update.planner.DevError, 'RECEIPT_FORBIDDEN'):
                    cloud.append(path, {})
            cloud.request = request('inspect')
            with self.assertRaisesRegex(update.planner.DevError, 'RECEIPT_FORBIDDEN'):
                cloud.append(lane.key('promote-verified'), {})
            self.assertEqual(append.call_count, 2)

    def test_github_source_error_reports_only_sanitized_details(self):
        response = subprocess.CompletedProcess([], 1,
            'HTTP/2.0 403 private message\nAuthorization: secret\nX-RateLimit-Remaining: 0\n'
            'X-RateLimit-Reset: 1796347201\nRetry-After: 11\n\nprivate body', 'private stderr')
        with patch('subprocess.run', return_value=response) as called, self.assertRaises(update.planner.PlanStageFailure) as held:
            with update.planner.plan_stage('image_only_update'):
                images.DrawingSourceReads().request(images.environment_github.PREFIX + '/actions/runs/123?private=true')
        called.assert_called_once()
        self.assertEqual(update.failure_report(held.exception)['check'],
                         'GITHUB_API_HTTP_403_RATE_LIMIT_RESET_1796347201_RETRY_AFTER_11_READ_ACTIONS_RUNS')
        private = images.environment_github.GitHubHTTPError('GITHUB_API_HTTP_403_READ_PRIVATE')
        self.assertEqual(update.failure_report(private)['check'], 'GitHubHTTPError')

    def test_concrete_forward_errors_survive_planner_redaction(self):
        codes = set()
        for module in (update.forward_promotion, update.forward_promotion.incident, feedback):
            root = ast.parse(Path(module.__file__).read_text())
            for node in ast.walk(root):
                if (isinstance(node, ast.Call) and len(node.args) >= 2
                        and isinstance(node.func, ast.Name) and node.func.id == 'require'):
                    error = node.args[-1]
                    if isinstance(error, ast.Constant) and isinstance(error.value, str) and error.value.startswith(
                            ('DEV_FORWARD_', 'DEV_PROMOTION_INCIDENT_', 'INTERRUPTED_PROMOTION_')):
                        codes.add(error.value)
        self.assertTrue({'DEV_FORWARD_LIVE_STATE_CHANGED', 'DEV_PROMOTION_INCIDENT_LATCH_CHANGED',
                         'DEV_PROMOTION_INCIDENT_TERMINAL_CHANGED'} <= codes)
        for code in codes:
            with self.subTest(code=code), self.assertRaises(update.planner.PlanStageFailure) as held:
                with update.planner.plan_stage('image_only_update'):
                    raise update.planner.DevError(code)
            self.assertEqual(update.failure_report(held.exception)['check'], code)
        err = update.planner.DevError('DEV_PROMOTION_INCIDENT_PRIVATE_DATA')
        self.assertEqual(update.failure_report(err)['check'], 'DevError')


class ConditionalReadTests(unittest.TestCase):
    endpoint = images.environment_github.PREFIX + '/pulls/324?per_page=1'
    tag = '"' + 'a' * 64 + '"'

    def setUp(self):
        self.api = images.DrawingSourceReads()
        self.api.conditional_reads = images.environment_github.ConditionalJSONReads()
        self.enterContext(patch.dict(os.environ, {'GH_TOKEN': 'fixture-only', 'GITHUB_TOKEN': ''}))
        self.transport = self.enterContext(patch('subprocess.run'))

    def response(self, code, tag, body, exit_code):
        line = 'ETag: ' + tag + '\n' if tag else ''
        return subprocess.CompletedProcess([], exit_code, f'HTTP/2.0 {code}\n{line}\n{body}', '')

    def test_revalidates_each_get_and_replaces_changed_representation(self):
        changed = '"' + 'b' * 64 + '"'
        self.transport.side_effect = [
            self.response(200, 'W/' + self.tag, '{"value":1}', 0),
            self.response(304, self.tag, '', 1),
            self.response(200, changed, '{"value":2}', 0),
            self.response(304, changed, '', 0)]
        for value in (1, 1, 2, 2):
            data = self.api.request(self.endpoint)
            self.assertEqual(data, {'value': value})
            data['value'] = 'caller-mutated'
        commands = [call.args[0] for call in self.transport.call_args_list]
        self.assertNotIn('--header', commands[0])
        self.assertEqual([cmd[-1] for cmd in commands[1:]],
                         ['If-None-Match: W/' + self.tag, 'If-None-Match: W/' + self.tag, 'If-None-Match: ' + changed])

    def test_mismatched_unconditional_denied_and_cross_identity_never_reuse_bytes(self):
        for mode in ('tag', 'unsolicited', 'body', 'missing', 'denied', 'failed', 'query', 'token', 'no-token', 'method'):
            with self.subTest(mode=mode):
                self.api.conditional_reads = images.environment_github.ConditionalJSONReads()
                self.transport.reset_mock()
                self.transport.return_value = self.response(200, self.tag, '{"ok":true}', 0)
                os.environ['GH_TOKEN'] = 'fixture-only'
                if mode != 'unsolicited':
                    self.api.request(self.endpoint)
                if mode in ('token', 'no-token'):
                    os.environ['GH_TOKEN'] = 'new-fixture' if mode == 'token' else ''
                response_tag = None if mode == 'missing' else ('"' + 'e'*64 + '"' if mode == 'tag' else self.tag)
                self.transport.return_value = self.response(403 if mode == 'denied' else 304, response_tag,
                                                           'unexpected' if mode == 'body' else '', 2 if mode == 'failed' else 1)
                route = self.endpoint + '&page=2' if mode == 'query' else self.endpoint
                with self.assertRaises(images.environment_github.GitHubHTTPError):
                    self.api.request(route, method='POST' if mode == 'method' else 'GET')
                if mode in ('unsolicited', 'query', 'token', 'no-token', 'method'):
                    self.assertNotIn('--header', self.transport.call_args.args[0])

    def test_only_forward_reader_has_a_conditional_cache_and_retention_is_bounded(self):
        self.assertIsInstance(images._forward_reads.conditional_reads, images.environment_github.ConditionalJSONReads)
        self.assertFalse(hasattr(images._drawing_reads, 'conditional_reads'))
        cache = self.api.conditional_reads
        cache.MAX_ENTRIES = 2
        cache.MAX_BYTES, cache.MAX_ENTRY = 20, 10
        for suffix in ('1', '2', '3'):
            cache.remember(self.endpoint + suffix, '200', self.tag, '{"ok":1}')
        self.assertEqual(list(cache.entries), [self.endpoint + '2', self.endpoint + '3'])
        cache.remember(self.endpoint + '2', '200', self.tag, 'x' * 11)
        self.assertEqual(list(cache.entries), [self.endpoint + '3'])


if __name__ == '__main__':
    unittest.main()
