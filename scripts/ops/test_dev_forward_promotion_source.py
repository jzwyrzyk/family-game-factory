"""Qualify the original recovery operator and the exact forward-only successor."""
import base64
import unittest
from unittest.mock import patch

import dev_runtime_images as images
from test_dev_feedback_qualification import Repository, file, ident
from test_dev_repair_hold import git_blob, REPO

g = images.environment_github
f = g.dev_feedback


class ForwardPromotionSource(unittest.TestCase):
    def setUp(self):
        self.api = api = Repository()
        self.base = f.INTERRUPTED_PROMOTION_BASE
        self.candidate = f.SYNTHETIC_STAGE_RECOVERY_BASE
        self.checkpoint, self.registered, self.head, self.merge = map(
            ident, ('forward prepared', 'forward registered', 'delivery reviewed', 'forward merge'))
        api.parents.update({self.candidate: [g.DEV_ONLY_MERGED_SOURCE], self.base: [self.candidate, ident('previous PR')],
                            ident('previous PR'): [self.candidate],
                            self.checkpoint: [self.base], self.registered: [self.checkpoint], self.head: [self.registered],
                            self.merge: [self.base, self.head]})
        for sha in (self.base, self.checkpoint, self.registered, self.head, self.merge):
            api.tree_ids[sha] = ident('tree ' + sha)
        api.tree_ids[self.merge] = api.tree_ids[self.head]
        self.enrollment = (self.checkpoint, api.tree_ids[self.checkpoint])
        self.enterContext(patch.object(f, 'INTERRUPTED_PROMOTION_CHECKPOINT', self.enrollment))
        base = {f.REGISTRY: file(api.blob(api.registry)), f.MODULE: file(ident('previous qualifier'))}
        core = {**base, **{p: file(ident('prepared ' + p)) for p in f.INTERRUPTED_PROMOTION_PATHS}}
        raw = b'# tested source\nINTERRUPTED_PROMOTION_CHECKPOINT = None\n'
        core[f.MODULE] = file(git_blob(raw))
        api.blobs[git_blob(raw)] = {'sha': git_blob(raw), 'encoding': 'base64',
                                    'content': base64.b64encode(raw).decode()}
        registered = {**core, f.MODULE: file(git_blob(raw.replace(b'None', repr(self.enrollment).encode())))}
        review = g.ci_evidence.policy_json(api, base, f.REGISTRY)[0]
        next(row for row in review['areas'] if row['id'] == 'delivery')['sourceDigest'] = 'b' * 64
        sealed = {**registered, f.REGISTRY: file(api.blob(review))}
        for sha, content in ((self.base, base), (self.checkpoint, core), (self.registered, registered),
                             (self.head, sealed)):
            api.trees[api.tree_ids[sha]] = content
        api.main = self.merge
        pr = api.pr(f.INTERRUPTED_PROMOTION_PR, f.INTERRUPTED_PROMOTION_BRANCH, self.base, self.head, self.merge)
        self.pr = api.prs[f.INTERRUPTED_PROMOTION_PR] = {**pr, 'user': {'id': 356692244}, 'merged_by': {'id': 356692244}}
        self.linked = self.enterContext(patch.object(api, 'pages', return_value=[self.pr]))
        self.original_stage = self.enterContext(patch.object(f, 'synthetic_stage_recovery_controller', return_value=True))
        self.pr_ci = self.enterContext(patch.object(f, 'original_readback_ci'))
        self.doc_ci = self.enterContext(patch.object(f, 'protected_documentation_passed', return_value=True))
        self.contracts = self.enterContext(patch.object(f, 'forward_contracts_passed', return_value=True))

    def verify(self, **kwargs):
        return f.interrupted_promotion_controller(g, self.api, self.candidate, self.merge, **kwargs)

    def test_genuine_merge_requires_both_original_ci_receipts_and_exact_protected_push(self):
        self.assertTrue(self.verify(verify_ci=True))
        self.original_stage.assert_called_once_with(g, self.api, self.candidate, self.base, self.api.tree(self.base),
                                                   verify_ci=True)
        self.pr_ci.assert_called_once_with(g, self.api, self.pr, self.head, self.api.tree_ids[self.head],
                                           self.api.tree(self.base), self.api.tree(self.head), (self.base,))
        self.doc_ci.assert_called_once_with(g, self.api, self.merge)
        self.contracts.assert_called_once_with(g, self.api, self.pr)
        self.assertEqual(self.api.reads[f.INTERRUPTED_PROMOTION_PR], 2)

    def test_static_hold_only_routes_exact_source_and_fails_closed_for_unenrolled_successor(self):
        with self.assertRaises(g.StaticTestHeld):
            g._current_target(self.api, self.merge)
        self.pr_ci.assert_not_called()
        self.doc_ci.assert_not_called()
        for enrollment in (None, (self.enrollment[0], ident('wrong tree'))):
            with self.subTest(enrollment=enrollment), patch.object(f, 'INTERRUPTED_PROMOTION_CHECKPOINT', enrollment):
                with self.assertRaises(g.GitHubError) as error:
                    g._current_target(self.api, self.merge)
                self.assertNotIsInstance(error.exception, g.StaticTestHeld)
        with patch.dict(self.api.parents, {self.merge: [self.base]}):
            with self.assertRaisesRegex(g.GitHubError, 'STATIC_HOLD_UNVERIFIED'):
                g._current_target(self.api, self.merge)

    def test_candidate_merge_association_and_owner_must_match(self):
        self.assertFalse(f.interrupted_promotion_controller(g, self.api, ident('other app'), self.merge))
        self.assertFalse(f.interrupted_promotion_controller(g, self.api, self.candidate, self.base))
        for key in ('user', 'merged_by'):
            with self.subTest(key=key), patch.dict(self.pr, {key: {'id': 99}}), self.assertRaisesRegex(g.GitHubError, 'OWNER_MERGE'):
                self.verify()
        self.linked.side_effect = [[self.pr], [self.pr, self.pr]]
        with self.assertRaisesRegex(g.GitHubError, 'UNIQUE_PR'):
            self.verify()

    def test_trust_fails_on_changed_application_registration_merge_or_historical_evidence(self):
        for sha, change in ((self.checkpoint, {'src/foreign.ts': file(ident('new app'))}),
                            (self.registered, {f.MODULE: file(ident('altered registration'))}),
                            (self.head, {'scripts/ops/injected.py': file(ident('unreviewed edit'))})):
            with self.subTest(sha=sha), patch.dict(self.api.tree(sha), change), self.assertRaises(g.GitHubError):
                self.verify()
        with patch.dict(self.api.parents, {self.checkpoint: [self.base, ident('other source')]}), self.assertRaisesRegex(
                g.GitHubError, 'CHECKPOINT_LINEAGE_CHANGED'):
            self.verify()
        with patch.dict(self.api.tree_ids, {self.merge: self.api.tree_ids[self.checkpoint]}), self.assertRaisesRegex(
                g.GitHubError, 'REVIEWED_TREE_REQUIRED'):
            self.verify()
        with patch.object(f, 'synthetic_stage_recovery_controller', return_value=False), self.assertRaisesRegex(
                g.GitHubError, 'STAGED_SOURCE_REQUIRED'):
            self.verify(verify_ci=True)
        self.contracts.return_value = False
        with self.assertRaisesRegex(g.GitHubError, 'CONTRACTS_REQUIRED'):
            self.verify(verify_ci=True)
        self.contracts.return_value = True
        self.doc_ci.return_value = False
        with self.assertRaisesRegex(g.GitHubError, 'PROTECTED_CHECK_REQUIRED'):
            self.verify(verify_ci=True)

    def test_reopens_owner_review_after_verifying_receipts(self):
        def changed(number, count, pr):
            if count == 2:
                pr['merged_at'] = '2026-12-03T04:00:00Z'
        self.api.on_read = changed
        with self.assertRaisesRegex(g.GitHubError, 'PR_CHANGED'):
            self.verify(verify_ci=True)

class NativeContractJobs(unittest.TestCase):
    def setUp(self):
        self.api = Repository()
        head = ident('review head')
        self.pr = {'head':{'sha':head,'ref':f.INTERRUPTED_PROMOTION_BRANCH},'merged_at':'2026-12-09T01:20:00Z'}
        self.routes = {}
        for i, (kind, workflow_id, name, pattern) in enumerate((
                ('operations', 425691400, 'Jems operations policy', "-s scripts/ops -p 'test_*.py' -v"),
                ('environment', 428584117, 'contracts', "-s tests -p 'test_environment_*.py'"))):
            run_id = 9900 + i
            filename = f'jems-{kind}-contracts.yml'
            run = {'id':run_id, 'workflow_id':workflow_id, 'path':'.github/workflows/' + filename,
                   'run_attempt':1, 'head_branch':self.pr['head']['ref'], 'head_sha':head,
                   'status':'completed', 'conclusion':'success', 'event':'pull_request',
                   'updated_at':'2026-12-09T01:00:00Z', 'head_repository':REPO, 'repository':REPO}
            job = {'run_id':run_id, 'run_attempt':1, 'head_sha':head, 'name':name, 'status':'completed',
                   'conclusion':'success', 'steps':[{'status':'completed', 'conclusion':'success',
                                                   'name':'Run python3 -m unittest discover ' + pattern}]}
            self.routes[f'{g.PREFIX}/actions/workflows/{filename}/runs?event=pull_request&head_sha={head}'] = [run]
            self.routes[f"{g.PREFIX}/actions/runs/{run_id}/attempts/1/jobs"] = [job]
        self.enterContext(patch.object(self.api, 'pages', side_effect=lambda endpoint, key: self.routes[endpoint]))

    def test_checks_each_native_first_attempt_and_discovery_step(self):
        self.assertTrue(f.forward_contracts_passed(g, self.api, self.pr))
        for route, rows in self.routes.items():
            item = rows[0]
            fields = ({'run_attempt':2,'head_sha':ident('other'),'conclusion':'failure'}
                      if 'steps' in item else {'run_attempt':2, 'updated_at':'2026-12-10T01:00:00Z',
                                               'workflow_id':99,'head_repository':{'id':1}})
            for key, value in fields.items():
                with self.subTest(route=route,key=key), patch.dict(item,{key:value}):
                    self.assertFalse(f.forward_contracts_passed(g, self.api, self.pr))
            if 'steps' in item:
                with patch.dict(item['steps'][0],{'conclusion':'skipped'}):
                    self.assertFalse(f.forward_contracts_passed(g, self.api, self.pr))
