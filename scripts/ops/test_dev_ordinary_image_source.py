"""Local native-record fixtures for the installed fixed DEV image route."""
from copy import deepcopy
from datetime import timedelta
import tempfile
import unittest
from unittest.mock import Mock, patch

import dev_fixed_build as build
import dev_fixed_build_package as package
import dev_fixed_build_witness as signer
import dev_ordinary_image_source as ordinary
import dev_runtime_images as images
import test_dev_design_qualification as design
import test_dev_feedback_qualification as git
import test_dev_fixed_build as fixed
import test_dev_repair_qualification as repair

g, f = images.environment_github, images.environment_github.dev_feedback
INSTALL, BASE, HEAD, MERGE, PIN = [git.ident('local ordinary fixture ' + v) for v in ('install', 'base', 'head', 'merge', 'pin')]
GAME = 'src/games/mind-your-jems.css'
GAME2 = 'src/creation/motion-editor.ts'
PLAN = '501'
PR = 999
REQUEST = {'candidate': MERGE, 'source': MERGE, 'planRun': PLAN, 'run': '502', 'planSha256': 'f' * 64}


class Repository(git.Repository):
    def __init__(self):
        super().__init__()
        self.parents.update({INSTALL: [git.MERGED], BASE: [INSTALL], HEAD: [BASE], MERGE: [BASE, HEAD]})
        self.tree_ids.update({sha: git.ident('ordinary tree ' + sha) for sha in (INSTALL, BASE, HEAD)})
        self.tree_ids[MERGE] = self.tree_ids[HEAD]
        self.trees[self.tree_ids[INSTALL]] = deepcopy(self.tree(f.BASE))
        self.trees[self.tree_ids[BASE]] = {**self.tree(INSTALL), GAME2: git.file(git.ident('approved editor'))}
        self.trees[self.tree_ids[MERGE]] = {**self.tree(BASE), GAME: git.file(git.ident('approved game'))}
        self.prs[306] = self.pr(306, f.FIXED_BRANCH, git.MERGED, git.HEAD, INSTALL)
        self.prs[PR] = self.pr(PR, 'feature/ordinary-game', BASE, HEAD, MERGE)
        self.plan = {'id': int(PLAN), 'actor': dict(ordinary.OWNER), 'triggering_actor': dict(ordinary.OWNER),
                     'event': 'workflow_dispatch', 'path': images.WORKFLOW_PATH, 'head_sha': MERGE,
                     'head_branch': 'main', 'repository': dict(repair.REPO), 'head_repository': dict(repair.REPO),
                     'run_attempt': 1, 'status': 'completed', 'conclusion': 'success',
                     'display_title': f'DEV images plan {MERGE} on {MERGE}',
                     'created_at': (fixed.NOW - timedelta(minutes=5)).isoformat()}

    def request(self, endpoint):
        if endpoint == f'{g.PREFIX}/actions/runs/{PLAN}':
            return deepcopy(self.plan)
        return super().request(endpoint)

    def pages(self, endpoint, key=None):
        if endpoint == f'{g.PREFIX}/commits/{MERGE}/pulls':
            return [deepcopy(self.prs[PR])]
        return super().pages(endpoint, key)


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.api = Repository()
        self.current = self.enterContext(patch.object(ordinary.protected, 'current_main'))
        self.enterContext(patch.object(f, 'FIXED_CHECKPOINT', (git.MERGED, git.ident('fixed-checkpoint'))))
        # The original 305/306 closed-record/byte verification has independent fixed-controller tests.
        self.installed = self.enterContext(patch.object(f, 'fixed_build_controller', return_value=PIN))

    def decision(self, request=REQUEST, controller=PIN):
        return ordinary.decision(g, self.api, request, controller, plan_creation_time=images.plan_creation_time, now=fixed.NOW)

    def test_exact_owner_plan_binds_closed_merge_tree_and_cumulative_installation(self):
        result = self.decision()
        self.assertEqual((result['installedMerge'], result['installedTree'], result['controllerSource']),
                         (INSTALL, self.api.tree_ids[INSTALL], PIN))
        self.assertEqual((result['candidate'], result['candidateTree'], result['protectedBase'], result['reviewedHead']),
                         (MERGE, self.api.tree_ids[HEAD], BASE, HEAD))
        self.assertEqual((result['ownerId'], result['planRunId'], result['pullRequest'], result['scope']),
                         (ordinary.OWNER['id'], PLAN, PR, 'ordinary-dev-image-only'))
        self.assertNotEqual(result['reviewedDeltaSha256'], result['installationDeltaSha256'])
        self.installed.assert_called_once_with(g, self.api, f.FORWARD_PROVIDER_CHECKPOINT[0], INSTALL)
        self.assertEqual([call.args for call in self.current.call_args_list], [(MERGE,), (MERGE,)])
        with patch.dict(self.api.plan, status='in_progress', conclusion=None):
            self.assertEqual(self.decision({**REQUEST, 'run': PLAN, 'planSha256': ''}), result)

    def test_newly_reviewed_restoration_can_return_to_installed_application_bytes(self):
        with patch.dict(self.api.tree(MERGE), self.api.tree(INSTALL), clear=True):
            result = self.decision()
        self.assertNotEqual(result['reviewedDeltaSha256'], f.blob_digest({}))
        self.assertEqual(result['installationDeltaSha256'], f.blob_digest({}))

    def test_disabled_substituted_or_stale_authority_never_enrolls(self):
        with patch.object(f, 'FIXED_CHECKPOINT', None), self.assertRaisesRegex(images.planner.DevError, 'FIXED_ROUTE_REQUIRED'):
            self.decision()
        self.installed.assert_not_called()
        for request in ({'source': BASE}, {'candidate': INSTALL}, {'servicesRetry': {'runId': PLAN}}):
            with self.subTest(request=request), self.assertRaises(images.planner.DevError):
                self.decision({**REQUEST, **request})
        with self.assertRaisesRegex(images.planner.DevError, 'INSTALLATION_REQUIRED'):
            self.decision(controller=git.ident('uninstalled'))
        self.current.side_effect = [None, images.planner.DevError('CURRENT_MAIN_CHANGED')]
        with self.assertRaisesRegex(images.planner.DevError, 'CURRENT_MAIN_CHANGED'):
            self.decision()

    def test_only_original_current_owner_selected_workflow_is_admissible(self):
        for change in ({'actor': {'id': 1, 'login': 'jzwyrzyk'}}, {'triggering_actor': {'id': -1, 'login': 'someone'}},
                       {'head_repository': {**repair.REPO, 'full_name': 'another/repo'}}, {'event': 'push'},
                       {'path': 'another.yml'}, {'display_title': 'wrong candidate'}, {'head_sha': BASE},
                       {'id': 81}, {'run_attempt': 2}, {'conclusion': 'cancelled'}, {'status': 'in_progress'},
                       {'created_at': (fixed.NOW - timedelta(hours=1)).isoformat()},
                       {'created_at': (fixed.NOW + timedelta(seconds=1)).isoformat()}):
            with self.subTest(change=change), patch.dict(self.api.plan, change), self.assertRaises(images.planner.DevError):
                self.decision()
        for change in ({'planRun': '01'}, {'run': PLAN}, {'planSha256': None}, {'planSha256': ''},
                       {'run': '0'}, {'run': PLAN, 'planSha256': ''}):
            with self.subTest(change=change), self.assertRaises(images.planner.DevError):
                self.decision({**REQUEST, **change})

    def test_only_one_authentic_ordinary_merged_review_tree_is_accepted(self):
        pr = self.api.prs[PR]
        for change in ({'draft': True}, {'state': 'open'}, {'merged': False}, {'merge_commit_sha': HEAD},
                       {'head': {**pr['head'], 'repo': {**repair.REPO, 'id': 123}}},
                       {'base': {**pr['base'], 'ref': 'test'}}):
            with self.subTest(change=change), patch.dict(pr, change), self.assertRaises((images.planner.DevError, g.GitHubError)):
                self.decision()
        for parents in ([HEAD, BASE], [BASE], [BASE, HEAD, INSTALL]):
            with self.subTest(parents=parents), patch.dict(self.api.parents, {MERGE: parents}), self.assertRaisesRegex(
                    images.planner.DevError, 'MERGE_CHANGED'):
                self.decision()
        with patch.dict(self.api.parents, {HEAD: [git.FOREIGN]}), self.assertRaisesRegex(images.planner.DevError, 'MERGE_CHANGED'):
            self.decision()
        with patch.dict(self.api.tree_ids, {HEAD: self.api.tree_ids[BASE]}), self.assertRaisesRegex(
                images.planner.DevError, 'REVIEW_TREE_CHANGED'):
            self.decision()
        for rows in ([], [pr, pr]):
            with patch.object(self.api, 'pages', return_value=rows), self.assertRaisesRegex(images.planner.DevError, 'UNIQUE_PR'):
                self.decision()

    def test_policy_and_product_scope_are_frozen_across_intermediate_merges(self):
        for path in ('.github/workflows/test.yml', 'tests/coverage.cjs', 'scripts/ci/suites.json', 'package.json',
                     'scripts/ops/dev_ordinary_image_source.py', 'server/app.js', 'src/storage/state.ts',
                     'infra/config.yaml', 'src/games/.npmrc', 'src/games/game.ts/../../scripts/app.js'):
            with self.subTest(path=path), patch.dict(self.api.tree(MERGE), {path: git.file(git.ident(path))}), \
                    self.assertRaisesRegex(g.ci_evidence.EvidenceError, 'FROZEN_POLICY'):
                self.decision()
        for mode, kind in (('100755', 'blob'), ('120000', 'blob'), ('160000', 'commit')):
            with patch.dict(self.api.tree(MERGE), {GAME: (mode, kind, git.ident('mode change'))}), \
                    self.assertRaisesRegex(g.ci_evidence.EvidenceError, 'FROZEN_POLICY'):
                self.decision()
        drift = {'scripts/ci/suites.json': git.file(git.ident('earlier policy change'))}
        with patch.dict(self.api.tree(BASE), drift), patch.dict(self.api.tree(MERGE), drift), \
                self.assertRaisesRegex(g.ci_evidence.EvidenceError, 'FROZEN_POLICY'):
            self.decision()
        with patch.dict(self.api.tree(MERGE), self.api.tree(BASE), clear=True), self.assertRaisesRegex(
                g.ci_evidence.EvidenceError, 'PRODUCT_CHANGE_REQUIRED'):
            self.decision()
        self.api.truncated = True
        with self.assertRaisesRegex(g.GitHubError, 'TREE_UNVERIFIED'):
            self.decision()

    def test_shared_service_sources_and_new_service_directory_membership_are_ineligible(self):
        for path in ordinary.recipes.DEV_SERVICE_SCOPE:
            with self.subTest(path=path):
                self.assertFalse(ordinary.product(path))
                self.assertFalse(ordinary.product(path + '/game.ts'))
        for path in ('src/creation/illustrated-art.ts', 'src/drawing/animation-path.ts',
                     'src/drawing/picture-transform.ts', 'src/drawing/pointer-input.ts'):
            self.assertIn(path, ordinary.recipes.DEV_SERVICE_SCOPE)
            self.assertNotIn(path, ordinary.EDITOR_SOURCE)
        with patch.object(ordinary.recipes, 'DEV_SERVICE_SCOPE', [*ordinary.recipes.DEV_SERVICE_SCOPE, 'src/games']), \
                self.assertRaisesRegex(g.ci_evidence.EvidenceError, 'PRODUCT_CHANGE_REQUIRED'):
            self.decision()

    def test_registry_review_can_change_but_governance_and_review_history_cannot(self):
        updated = deepcopy(self.api.registry)
        updated['areas'][0].update(sourceDigest='d'*64, reviewReason='Reviewed the changed client gameplay and editor contracts.')
        for bad, code in (({}, None), ({'version': True}, 'REGISTRY_POLICY_CHANGED'),
                          ({'areas': []}, 'REGISTRY_POLICY_CHANGED'),
                          ({'areas': [{**updated['areas'][0], 'sourceDigest': 'bad'}]}, 'REGISTRY_INVALID'),
                          ({'areas': [{**updated['areas'][0], 'reviewHistory': []}] + updated['areas'][1:]}, 'REGISTRY_POLICY_CHANGED')):
            change = {ordinary.REGISTRY: git.file(self.api.blob({**updated, **bad}))}
            with self.subTest(bad=bad), patch.dict(self.api.tree(MERGE), change):
                if code:
                    with self.assertRaisesRegex(g.ci_evidence.EvidenceError, code):
                        self.decision()
                else:
                    self.assertEqual(self.decision()['candidate'], MERGE)


class EvidenceTests(unittest.TestCase):
    job = design.DesignImageEvidence.job

    def setUp(self):
        design.DesignImageEvidence.setUp(self)
        self.request = {**repair.REQUEST, 'source': repair.REPAIR}
        self.identity.return_value = False
        self.selected = {'candidate': repair.REPAIR, 'candidateTree': self.hashes['sourceTree'], 'planRunId': PLAN}
        self.nominate = self.enterContext(patch.object(images, 'ordinary_source_decision', return_value=self.selected))
        self.files.return_value[images.NATIVE_WORKFLOW] = git.file(f.FORWARD_NATIVE_BLOB)

    def verify(self):
        return images.fixed_release_evidence(self.request, self.api, PIN)

    def test_only_fixed_witness_receives_image_specific_authentic_full_ci(self):
        record = self.verify()
        self.assertEqual(record['ownerImageDecision'], self.selected)
        self.assertEqual(record[ordinary.MARKER], repair.REPAIR)
        self.assertNotIn(images.APPROVED_PROOF, record)
        self.assertEqual(record['sourceTree'], self.selected['candidateTree'])
        self.assertEqual(record['designTwoDeviceWebKit']['selectedInputs'][images.NATIVE_WORKFLOW], f.FORWARD_NATIVE_BLOB)
        for name in ('drawingReopenRegressions', 'designConnectedArt'):
            self.assertEqual(record[name]['receiptArtifactId'], self.artifact['id'])
        self.assertEqual(self.nominate.call_count, 2)
        self.assertIn('scripts/ops/dev_ordinary_image_source.py', package.FILES)
        with self.assertRaisesRegex(images.planner.DevError, 'REVIEWED_REPAIR_REQUIRED'):
            images.qualify_image_source(self.request, self.api)
        self.assertEqual(self.nominate.call_count, 2)

    def test_source_nomination_ci_and_artwork_cannot_be_substituted(self):
        with patch.dict(self.selected, candidateTree='0' * 40), self.assertRaisesRegex(images.planner.DevError, 'SOURCE_CHANGED'):
            self.verify()
        with patch.object(images, 'ordinary_source_decision', side_effect=[self.selected, {**self.selected, 'planRunId':'999'}]), \
                self.assertRaisesRegex(images.planner.DevError, 'SOURCE_CHANGED'):
            self.verify()
        for step in self.job('auth-contract')['steps']:
            with self.subTest(step=step['name']), patch.dict(step, conclusion='skipped'), self.assertRaises(images.planner.DevError):
                self.verify()
        with patch.dict(self.hashes, runAttempt=2), self.assertRaisesRegex(images.planner.DevError, 'FULL_CI_NOT_VERIFIED'):
            self.verify()
        with patch.dict(self.art, commands=[]), self.assertRaisesRegex(images.planner.DevError, 'DESIGN_ART_COMMAND_UNVERIFIED'):
            self.verify()
        with patch.dict(self.files.return_value, {images.NATIVE_WORKFLOW: git.file(git.ident('different policy'))}), \
                self.assertRaisesRegex(images.planner.DevError, 'STORAGE_SELECTION_CHANGED'):
            self.verify()

    def test_immutable_executor_uses_installed_policy_for_current_main_application(self):
        api = Mock()
        value = {**fixed.VALUE, 'controllerSource': PIN, 'operatorSource': MERGE, 'candidate': MERGE}
        receipt = fixed.zipbytes([('validation-evidence.json', b'{}')])
        installed, altered = {images.ci_evidence.WORKFLOW: git.file(git.ident('installed workflow'))}, {}
        ref = lambda _, sha: {'sha': sha, 'tree': {'sha': sha}}
        with patch.object(images.ci_evidence, 'commit', side_effect=ref), patch.object(
                images.ci_evidence, 'tree', side_effect=lambda _, row: installed if row['sha'] == PIN else altered), \
                self.assertRaisesRegex(g.ci_evidence.EvidenceError, 'CI_POLICY_CHANGED'):
            build.validate_ci(api, value, {'ciTree': MERGE}, receipt)



class SignerTests(unittest.TestCase):
    def test_protected_reviewer_and_live_ordinary_enrollment_are_required_before_signature(self):
        api = Mock()
        env = {'DEV_IMAGE_CANDIDATE': MERGE, 'GITHUB_SHA': MERGE, 'GITHUB_RUN_ID': REQUEST['run'],
               'DEV_IMAGE_PLAN_RUN_ID': PLAN, 'DEV_IMAGE_PLAN_SHA256': REQUEST['planSha256'], 'DEV_IMAGE_SOURCE': MERGE,
               'GITHUB_ACTOR': build.BOT['login'], 'GITHUB_TRIGGERING_ACTOR': build.BOT['login'],
               'GITHUB_ACTOR_ID': str(build.BOT['id']), 'GITHUB_RUN_ATTEMPT': '1', 'GITHUB_REF': 'refs/heads/main',
               'GITHUB_EVENT_NAME': 'workflow_dispatch', build.SOURCE: PIN}
        approvals = [{'state': 'approved', 'user': {'id': ordinary.OWNER['id']}, 'environments': [{'name': build.ENV}]}]
        records = {f"{g.PREFIX}/actions/runs/{REQUEST['run']}": {'status': 'in_progress'},
                   f"{g.PREFIX}/actions/runs/{REQUEST['run']}/approvals": approvals,
                   f'{g.PREFIX}/actions/runs/200': {'run_started_at': fixed.NOW.isoformat(), 'updated_at': fixed.NOW.isoformat()}}
        api.request.side_effect = records.__getitem__
        api.pages.return_value = [{'name':'build', 'run_id':int(REQUEST['run']), 'run_attempt':1, 'head_sha':MERGE,
                                   'status':'in_progress', 'steps':[{'name':'Prepare reviewed inputs for fixed DEV build',
                                                                   'conclusion':'success'}]}]
        decision = {'candidate': MERGE, 'planRunId': PLAN, 'candidateTree': HEAD}
        native = {'ownerImageDecision': decision, 'sourceTree': HEAD}
        envelope = {'artifacts': {'ci': {'runId':'200'}}}
        self.enterContext(patch.object(images, 'source_api', return_value=api))
        self.enterContext(patch.object(images, 'plan_creation_time', return_value=fixed.NOW))
        self.enterContext(patch.object(build, 'utc', return_value=fixed.NOW))
        self.enterContext(patch.object(build, 'verify_run'))
        self.enterContext(patch.object(images.protected, 'current_main'))
        source = self.enterContext(patch.object(images, 'fixed_release_evidence', return_value=native))
        self.enterContext(patch.object(build, 'caller_envelope', return_value=(envelope, {})))
        approve = self.enterContext(patch.object(images.protected, 'verify_owner_review'))
        self.enterContext(patch.object(images, 'ordinary_source_decision', return_value={**decision, 'planRunId': '999'}))
        issue = self.enterContext(patch.object(signer.proof, 'request_oidc'))
        with tempfile.TemporaryDirectory() as work:
            env['RUNNER_TEMP'] = work
            with patch.dict(approvals[0], user={'id': build.BOT['id']}), self.assertRaisesRegex(
                    images.planner.DevError, 'EXACT_DEV_API_OWNER_REVIEW_REQUIRED'):
                signer.witness(env)
            source.assert_not_called()
            with self.assertRaisesRegex(images.planner.DevError, 'ORDINARY_ENROLLMENT_CHANGED'):
                signer.witness(env)
        approve.assert_called_once_with(REQUEST['run'], environment=build.ENV)
        issue.assert_not_called()
