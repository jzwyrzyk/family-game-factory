"""Offline contracts for the fixed provider path in the existing public DEV workflow."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import dev_provider_controller as c

ROOT = Path(__file__).resolve().parents[2]
APP, CONTROL, OPERATOR, TREE = ('a' * 40, 'b' * 40, 'c' * 40, 'd' * 40)
PACKET = {'generation': '17', 'sha256': 'e' * 64}
PREVIOUS = {'generation': '20', 'sha256': 'f' * 64}


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'))


def set_request(env, data):
    raw = canonical(data)
    return {**env, 'DEV_UPDATE_REQUEST': raw, 'DEV_UPDATE_OPERATION': 'provider-' + data['phase'],
            'DEV_PROVIDER_REQUEST_SHA256': hashlib.sha256(raw.encode()).hexdigest()}


def fixture(phase='plan'):
    data = dict(application=APP, controller=CONTROL, operator=OPERATOR, phase=phase, packet=PACKET,
                previous=None if phase == 'plan' else PREVIOUS)
    install = dict(application=APP, applicationTree=TREE, operator=OPERATOR, packet=PACKET, appId='15', installationId='16')
    env = dict(GITHUB_ACTIONS='true', GITHUB_REPOSITORY=c.PUBLIC, GITHUB_REF='refs/heads/main', GITHUB_REF_PROTECTED='true',
               GITHUB_REPOSITORY_ID='1458033181', GITHUB_REPOSITORY_OWNER_ID='356692244', GITHUB_EVENT_NAME='workflow_dispatch',
               GITHUB_RUN_ID='42', GITHUB_RUN_ATTEMPT='1', GITHUB_ACTOR='release-bot[bot]', GITHUB_ACTOR_ID='22',
               GITHUB_TRIGGERING_ACTOR='release-bot[bot]', DEV_UPDATE_DISPATCHER_LOGIN='release-bot[bot]', DEV_UPDATE_DISPATCHER_ID='22',
               GITHUB_SHA=CONTROL, DEV_UPDATE_SOURCE=CONTROL, GITHUB_WORKFLOW_SHA=CONTROL,
               GITHUB_WORKFLOW_REF=c.PUBLIC + '/' + c.WORKFLOW + '@refs/heads/main',
               DEV_PROVIDER_REVIEWED_INPUTS=canonical(install), GH_TOKEN='public-fixture-token')
    return set_request(env, data), data, install


class InitialProviderBudgetTests(unittest.TestCase):
    def test_only_the_exact_disabled_bootstrap_gets_a_first_budget(self):
        import copy
        import dev_release as release
        from dev_contract import DevError, fingerprint
        self.assertEqual(release.INITIAL_PROVIDER_SOURCE, "ef53c4742bfd30b8f1dc0453ae9ff8cb6f10d58f")
        self.assertEqual(release.INITIAL_PROVIDER_BASELINE, "0d50c021d44679e4eedae6d9767cee189e7a3f6b7c2a1cc892157950af277cbc")
        old = {"version": 1, "environment": "development", "projectId": "jems-jzw-dev",
               "projectNumber": "300049441641", "region": "us-east5",
               "sourceSha": release.INITIAL_PROVIDER_SOURCE, "allowedAdults": [],
               "iap": {}, "images": {"sandbox": "fixture"}, "generationEnabled": False,
               "coachEnvironment": {}, "budget": dict(release.INITIAL_PROVIDER_BUDGET),
               "worker": {"sha": "a" * 40}, "secretVersions": {
                   "app-config": "1", "gateway-config": "1", "preview-config": "1",
                   "github-app-key": "1", "coach-key": None}}
        target = copy.deepcopy(old)
        target["generationEnabled"] = True
        target["budget"] = {"expiresAt": 1799000000000, "totalMicroUsd": 25_000_000,
                            "maxJobMicroUsd": 1, "maxCoachTurnMicroUsd": 100_000}
        target["coachEnvironment"] = {"FACTORY_PREMIUM_BUILDER_APPROVED": "true", "FACTORY_COACH_MODEL": "gpt-5.4-mini"}
        for key in ("app-config", "gateway-config", "preview-config"):
            target["secretVersions"][key] = "2"
        target["secretVersions"]["coach-key"] = "1"
        with patch.object(release, "INITIAL_PROVIDER_BASELINE", fingerprint(old)):
            release.initial_provider_budget(target, old, release.INITIAL_PROVIDER_DECISION)
            with self.assertRaisesRegex(DevError, "cannot be topped up"):
                release.transition(target, old)
            with patch.object(release, "environment", side_effect=lambda m, c: m["generationEnabled"]), \
                 patch.object(release, "mounts", return_value={}):
                self.assertTrue(release.transition(target, old, initial_provider_decision=release.INITIAL_PROVIDER_DECISION))
            for field, value in (("totalMicroUsd", 25_000_001), ("maxJobMicroUsd", 1_000_001),
                                 ("maxCoachTurnMicroUsd", 100_001), ("totalMicroUsd", True)):
                bad = copy.deepcopy(target)
                bad["budget"][field] = value
                with self.subTest(field=field), self.assertRaises(DevError):
                    release.initial_provider_budget(bad, old, release.INITIAL_PROVIDER_DECISION)
            for bad in ({**target, "images": {"sandbox": "other"}},
                        {**target, "sourceSha": "a" * 40},
                        {**target, "generationEnabled": False},
                        {**target, "coachEnvironment": {}},
                        {**target, "secretVersions": {**target["secretVersions"], "gateway-config": "1"}}):
                with self.assertRaises(DevError):
                    release.initial_provider_budget(bad, old, release.INITIAL_PROVIDER_DECISION)
            with self.assertRaises(DevError):
                release.initial_provider_budget(target, old, "f" * 64)
            with self.assertRaises(DevError):
                release.initial_provider_budget(target, {**old, "generationEnabled": True}, release.INITIAL_PROVIDER_DECISION)
        with self.assertRaises(DevError):
            release.initial_provider_budget(target, old, release.INITIAL_PROVIDER_DECISION)


class PremiumDevConfigTests(unittest.TestCase):
    def test_reviewed_high_reasoning_policy_has_separate_cap_and_no_legacy_funding(self):
        import copy
        from datetime import date
        import dev_config as config
        import dev_contract as contract
        from test_dev_stack import fixture_manifest
        today = date.today().isoformat()
        approval = {"version": config.PREMIUM_VERSION, "enabled": True,
                    "approvalId": "synthetic-test", "maxRepairAttempts": 1, "stages": {}}
        for stage, model in config.PREMIUM_MODELS.items():
            rate = config.PREMIUM_RATES[model]
            approval["stages"][stage] = {"model": model, "reasoningEffort": "high",
                "inputUsdPerMillion": rate[0], "outputUsdPerMillion": rate[1],
                "maxInputTokens": 64000, "maxOutputTokens": 24000 if "astra" in model else 6000,
                "priceReviewedOn": today, "providerAccessReviewedOn": today,
                "lowDetailImageTokens": 4096, "zdrApproved": True}
        m = fixture_manifest()
        m.update(projectId="jems-jzw-dev", projectNumber="300049441641", region="us-east5")
        m["budget"].update(totalMicroUsd=25_000_000, maxJobMicroUsd=1)
        m["generationEnabled"] = True
        m["coachEnvironment"] = {"FACTORY_PREMIUM_BUILDER_APPROVED": "true", "FACTORY_COACH_MODEL": "gpt-5.4-mini"}
        m["images"] = {name: value.replace("us-east4-docker.pkg.dev/fixture-jems-dev/", "us-east5-docker.pkg.dev/jems-jzw-dev/")
                       for name, value in m["images"].items()}
        for component in ("app", "preview"):
            m["iap"][component + "Audience"] = "/projects/300049441641/locations/us-east5/services/jems-dev-" + component
        contract.validate(m, release=True)
        self.assertEqual(config.premium_reservation(approval), 3_696_000)
        gateway = config.render(m, approval=approval)["gateway-config"]
        self.assertEqual(gateway["premiumApproval"], approval)
        self.assertEqual(gateway["premiumWorkerApprovedSha"], m["worker"]["sha"])
        self.assertEqual(gateway["premiumMaxJobMicroUsd"], 5_000_000)
        self.assertEqual(gateway["maxJobMicroUsd"], 1)
        self.assertEqual(gateway["approval"]["model"], "gpt-6.2-sol")
        for key, value in (("model", "gpt-5.4-mini"), ("reasoningEffort", "low"),
                           ("zdrApproved", False), ("outputUsdPerMillion", 1)):
            bad = copy.deepcopy(approval)
            bad["stages"]["construction"][key] = value
            with self.subTest(key=key), self.assertRaises(contract.DevError):
                config.render(m, approval=bad)
        bad = {**approval, "maxRepairAttempts": 2}
        with self.assertRaises(contract.DevError):
            config.render(m, approval=bad)
        with self.assertRaises(contract.DevError):
            config.render({**m, "coachEnvironment": {}}, approval=approval)
        with self.assertRaises(contract.DevError):
            config.render(m, approval=gateway["approval"])
        with self.assertRaises(contract.DevError):
            contract.validate({**m, "budget": {**m["budget"], "maxJobMicroUsd": 1000000}}, release=True)


class ProviderControllerTests(unittest.TestCase):
    def test_phase_identity_agrees_with_fixed_initiator(self):
        for phase in c.PHASES:
            env, data, install = fixture(phase)
            self.assertEqual(c.request(env), (data, install))
            release = dict(GITHUB_REPOSITORY_ID='1475811670', DISPATCH_REPOSITORY_ID='1475811670', GITHUB_REPOSITORY_OWNER_ID='357047835',
                           GITHUB_SHA=OPERATOR, RELEASE_OPERATION='activate-dev-provider', DEV_PROVIDER_DISPATCH_APPROVED_SHA=OPERATOR,
                           DEV_PROVIDER_CONTROLLER_SHA=CONTROL, DEV_PROVIDER_PACKET_PIN=f"{APP}:17:{PACKET['sha256']}",
                           RELEASE_RUNTIME_UPDATE=canonical(data))
            # The deployed private caller uses this exact canonical public initiator.
            workflow, environment, inputs = c.github.intent(release, CONTROL)
            self.assertEqual((workflow, environment), (c.ENVIRONMENT + '.yml', c.ENVIRONMENT))
            self.assertEqual(inputs, dict(operation=env['DEV_UPDATE_OPERATION'], source=CONTROL, request=env['DEV_UPDATE_REQUEST'],
                                          provider_request_sha256=env['DEV_PROVIDER_REQUEST_SHA256']))

    def test_malformed_cross_phase_old_request_and_identity_refused(self):
        env, data, install = fixture()
        bad = [dict(DEV_UPDATE_OPERATION='stage'), dict(DEV_UPDATE_SOURCE=APP), dict(GITHUB_WORKFLOW_SHA=APP),
               dict(DEV_PROVIDER_REQUEST_SHA256='0' * 64), dict(DEV_UPDATE_REQUEST=json.dumps(data)), dict(DEV_PROVIDER_REVIEWED_INPUTS='null')]
        for changed in (dict(operator=APP), dict(packet=PREVIOUS), dict(application=CONTROL), dict(phase='launch'),
                        dict(previous=PREVIOUS), dict(extra='bad'), dict(packet={'generation': '000', 'sha256': 'e' * 64})):
            bad.append(set_request(env, {**data, **changed}))
        bad.extend([dict(DEV_PROVIDER_REVIEWED_INPUTS=canonical({**install, n: v})) for n, v in
                    [('operator', APP), ('applicationTree', 'main'), ('appId', 15), ('installationId', '0')]])
        for change in bad:
            with self.subTest(change=change), self.assertRaises(ValueError):
                c.request({**env, **change})

    def test_real_protection_and_run_readback(self):
        env, data, install = fixture()
        run = dict(id=42, event='workflow_dispatch', run_attempt=1, status='in_progress', head_branch='main', head_sha=CONTROL,
                   path=c.WORKFLOW, repository={'id': 1458033181}, head_repository={'id': 1458033181},
                   actor={'id': 22, 'login': 'release-bot[bot]'}, display_title='DEV provider plan ' + env['DEV_PROVIDER_REQUEST_SHA256'])
        source = {'sha': APP, 'tree': {'sha': TREE}}
        lineage = {'status': 'ahead', 'merge_base_commit': {'sha': APP}}
        def api(run=run, source=source, lineage=lineage):
            obj = Mock()
            obj.request.side_effect = (run, source, lineage)
            return obj
        with patch.object(c.protected, 'current_main') as main, patch.object(c.protected, 'verify_owner_review') as owner:
            self.assertEqual(c.public_preflight(env, api()), (data, install))
            main.assert_called_once_with(CONTROL)
            owner.assert_called_once_with('42', environment=c.ENVIRONMENT)
            for changes in [dict(run_attempt=2), dict(head_sha=APP), dict(head_repository={'id': 9}), dict(display_title='DEV provider stage ' + 'e'*64)]:
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    c.public_preflight(env, api(run={**run, **changes}))
            for args in [dict(source={**source, 'tree': {'sha': CONTROL}}), dict(lineage={'status': 'diverged'}),
                         dict(lineage={**lineage, 'merge_base_commit': {'sha': OPERATOR}})]:
                with self.assertRaises(ValueError):
                    c.public_preflight(env, api(**args))
            for changes in [dict(GITHUB_ACTOR='owner'), dict(GITHUB_REF_PROTECTED='false'), dict(GITHUB_RUN_ATTEMPT='2')]:
                with self.assertRaises(Exception):
                    c.public_preflight({**env, **changes}, api())
            owner.side_effect = ValueError('OWNER_DECLINED')
            with self.assertRaisesRegex(ValueError, 'OWNER_DECLINED'):
                c.public_preflight(env, api())

    def test_application_requires_exact_prior_image_qualification(self):
        env, data, install = fixture()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, dict(env, GITHUB_OUTPUT=tmp+'/out')), \
                patch.object(sys, 'argv', ['controller', 'preflight']), patch.object(c, 'public_preflight', return_value=(data, install)), \
                patch.object(c.image_updates, 'qualify_source') as qualify:
            for bad in [None, {'runAttempt': 2, 'sourceHeadSha': APP, 'testedSha': APP},
                        {'runAttempt': 1, 'sourceHeadSha': APP, 'testedSha': CONTROL}]:
                qualify.return_value = bad
                with self.assertRaisesRegex(ValueError, 'QUALIFIED_PROVIDER_APPLICATION_REQUIRED'):
                    c.main()
                self.assertFalse(Path(tmp, 'out').exists())
            qualify.return_value = {'runAttempt': 1, 'sourceHeadSha': APP, 'testedSha': APP}
            c.main()
            qualify.assert_called_with({'candidate': APP, 'source': CONTROL, 'operation': 'provider-plan'})
            self.assertEqual(Path(tmp, 'out').read_text(), 'application='+APP+'\noperator='+OPERATOR+'\n')

    def test_issue_only_selected_read_authority_and_revoke_bad_token(self):
        env, _, install = fixture()
        observed = {'actions_variables': 'read', 'contents': 'read', 'metadata': 'read'}
        self.assertEqual(c.PERMISSIONS, observed)
        app = dict(id=15, owner={'id': c.OWNER_ID}, permissions=observed, events=[])
        row = dict(id=16, app_id=15, account={'id': c.OWNER_ID}, permissions=c.PERMISSIONS, repository_selection='selected', suspended_at=None)
        result = {'token': 'fake-local-token', 'permissions': c.PERMISSIONS}
        repos = {'total_count': 2, 'repositories': [dict(private=True, owner={'id': c.OWNER_ID}, full_name=repo, id=id_)
                                                   for repo, id_ in c.REPOSITORIES.items()]}
        with tempfile.TemporaryDirectory() as tmp, patch.object(c.github, 'jwt', return_value='fake-jwt'), contextlib.redirect_stdout(io.StringIO()):
            env['GITHUB_OUTPUT'] = tmp+'/out'
            for a, rows in [({**app, 'permissions': {**c.PERMISSIONS, 'actions': 'write'}}, [row]), (app, [row, row]),
                            (app, [{**row, 'repository_selection': 'all'}]), (app, [{**row, 'suspended_at': 'today'}])]:
                api = Mock()
                api.request.side_effect = [a, rows]
                with self.assertRaises(ValueError):
                    c.issue_reader(env, api, install)
                self.assertEqual(api.request.call_count, 2)
            api = Mock()
            api.request.side_effect = [app, [row], result, dict(repos, total_count=3), {}]
            with self.assertRaises(ValueError):
                c.issue_reader(env, api, install)
            api.request.assert_called_with('/installation/token', 'fake-local-token', 'DELETE')
            self.assertFalse(Path(tmp, 'out').exists())
            api.request.side_effect = [app, [row], {**result, 'permissions': {**observed, 'contents': 'write'}}, repos, {}]
            with self.assertRaises(ValueError):
                c.issue_reader(env, api, install)
            api.request.assert_called_with('/installation/token', 'fake-local-token', 'DELETE')
            self.assertFalse(Path(tmp, 'out').exists())
            api.request.side_effect = [app, [row], result, repos]
            c.issue_reader(env, api, install)
            self.assertEqual(api.request.call_args_list[-2].args, ('/app/installations/16/access_tokens', 'fake-jwt', 'POST',
                                 {'repository_ids': sorted(c.REPOSITORIES.values())}))
            self.assertEqual(Path(tmp, 'out').read_text(), 'token=fake-local-token\n')

    def test_clean_checkouts_pinned_bytes_and_private_readback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(path, *args):
                return subprocess.check_output(['git', '-C', str(path), *args], stderr=subprocess.DEVNULL).decode().strip()
            def repo(name, files):
                path = root/name
                path.mkdir()
                git(path, 'init', '-q')
                for n, content in files.items():
                    (path/n).parent.mkdir(parents=True, exist_ok=True)
                    (path/n).write_text(content)
                git(path, 'add', '.')
                git(path, '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'fixture')
                return path
            app = repo('application', {'app': 'approved'})
            files = {n: 'file '+n for n in c.PRIVATE_FILES}
            op = repo('private-operator', files)
            env = dict(GITHUB_WORKSPACE=tmp, JEMS_DEV_PROVIDER_PRIVATE_READ_TOKEN='reader')
            data = dict(application=git(app, 'rev-parse', 'HEAD'), operator=git(op, 'rev-parse', 'HEAD'))
            install = dict(applicationTree=git(app, 'rev-parse', 'HEAD^{tree}'))
            api = Mock()
            def valid(operator):
                return [{'name': 'main', 'commit': {'sha': data['operator']}}, {'name': 'DISPATCHER_APPROVED_SHA', 'value': operator}]
            with patch.dict(c.PRIVATE_FILES, {n: hashlib.sha256(v.encode()).hexdigest() for n,v in files.items()}):
                api.request.side_effect = valid(data['operator'])
                self.assertEqual(c.verify_checkouts(env, data, install, api), (app, op/'scripts/provider_activation.py'))
                api.request.side_effect = valid(APP)
                with self.assertRaisesRegex(ValueError, 'INSTALLATION_MOVED'):
                    c.verify_checkouts(env, data, install, api)
                with self.assertRaisesRegex(ValueError, 'TREE_CHANGED'):
                    c.verify_checkouts(env, data, {'applicationTree': TREE}, api)
                with patch.dict(c.PRIVATE_FILES, {'scripts/provider_activation.py': '0' * 64}), self.assertRaisesRegex(ValueError, 'DIGEST_CHANGED'):
                    c.verify_checkouts(env, data, install, api)
                (app/'app').write_text('unreviewed')
                with self.assertRaisesRegex(ValueError, 'CLEAN_PINNED'):
                    c.verify_checkouts(env, data, install, api)

    def test_only_receipt_reference_leaves_the_operator(self):
        env, data, _ = fixture('stage')
        env['JEMS_DEV_PROVIDER_PRIVATE_READ_TOKEN'] = 'reader'
        env['JEMS_DEV_PROVIDER_FINANCE_TOKEN'] = 'finite-job-token'
        with patch.object(c.subprocess, 'run') as run, contextlib.redirect_stdout(io.StringIO()) as log:
            run.return_value = Mock(returncode=0, stdout=canonical(PREVIOUS).encode())
            c.execute(env, data, Path('/app'), Path('/private/scripts/provider_activation.py'))
            self.assertEqual(json.loads(log.getvalue()), PREVIOUS)
            args = run.call_args.args[0]
            self.assertEqual(args[args.index('--protected-controller') + 1], str(ROOT))
            self.assertEqual(run.call_args.args[0][-4:], ['--previous-generation', '20', '--previous-sha256', 'f'*64])
            for rc, output in [(0, dict(PREVIOUS, account='PRIVATE')), (2, 'PRIVATE')]:
                run.return_value = Mock(returncode=rc, stdout=json.dumps(output).encode())
                with self.assertRaises(ValueError):
                    c.execute(env, data, Path('/app'), Path('/private/scripts/provider_activation.py'))
            self.assertNotIn('PRIVATE', log.getvalue())

    def test_fixed_isolated_jobs_run_in_one_protected_environment(self):
        text = (ROOT/c.WORKFLOW).read_text()
        common, jobs = text.split('jobs:\n', 1)
        image, provider = jobs.split('  provider:\n', 1)
        self.assertIn('cancel-in-progress: false', common)
        self.assertIn("format('DEV update {0} {1} on {2}'", common)
        self.assertIn("format('DEV provider {0} {1}'", common)
        self.assertIn("!startsWith(inputs.operation, 'provider-') && inputs.provider_request_sha256 == ''", image)
        self.assertNotIn('DEV_PROVIDER_READER_PRIVATE_KEY', image)
        self.assertIn("&& startsWith(inputs.operation, 'provider-')", provider)
        for job in (image, provider):
            self.assertIn('environment: jems-dev-runtime-update\n', job)
            self.assertIn('github.ref_protected && github.run_attempt == 1 && inputs.source == github.sha', job)
        for marker in ('py preflight', 'py reader', 'path: private-operator', 'path: application', 'py verify',
                       'npm ci --ignore-scripts', 'google-github-actions/auth@', 'py execute', 'py revoke'):
            self.assertIn(marker, provider)
        self.assertLess(provider.index('py verify'), provider.index('google-github-actions/auth@'))
        self.assertLess(provider.index('npm ci --ignore-scripts'), provider.index('google-github-actions/auth@'))
        self.assertEqual(provider.count('secrets.DEV_PROVIDER_READER_PRIVATE_KEY'), 1)
        self.assertEqual(provider.count('persist-credentials: false'), 3)
        self.assertIn("if: always() && steps.reader.outputs.token != ''", provider)
        self.assertEqual(provider.count('steps.finance.outputs.access_token'), 1)
        self.assertIn('create_credentials_file: false\n          export_environment_variables: false', provider)
        self.assertNotIn('finance-caller', image)
        self.assertNotIn('pull_request', text)
        self.assertNotIn('secrets: inherit', text)


if __name__ == '__main__':
    unittest.main()
