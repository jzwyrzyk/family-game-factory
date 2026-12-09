"""Exercise the protected #324 merge, registration and TEST classifier together."""
import base64
import unittest
from unittest.mock import patch

import dev_runtime_images as images
from test_dev_feedback_qualification import Repository, file, ident
from test_dev_repair_hold import git_blob

g = images.environment_github
f = g.dev_feedback


class RecoveryEnrollment(unittest.TestCase):
    def setUp(self):
        self.api = api = Repository()
        self.base = base = f.SYNTHETIC_STAGE_RECOVERY_BASE
        self.checkpoint, registered, self.head = (ident(name) for name in ('recovery checkpoint', 'registration', 'docs review'))
        self.merge = f.INTERRUPTED_PROMOTION_BASE
        parents = {base: [g.DEV_ONLY_MERGED_SOURCE], self.checkpoint: [base], registered: [self.checkpoint],
                   self.head: [registered], self.merge: [base, self.head]}
        api.parents.update(parents)
        api.tree_ids.update({sha: ident('tree ' + sha) for sha in parents})
        api.tree_ids[self.merge] = api.tree_ids[self.head]
        pin = (self.checkpoint, api.tree_ids[self.checkpoint], '12345', 'a' * 64)
        self.enterContext(patch.object(f, 'SYNTHETIC_STAGE_RECOVERY_CHECKPOINT', pin))
        before = {f.REGISTRY: file(api.blob(api.registry)), f.MODULE: file(ident('old module')),
                  f.FORWARD_NATIVE: file(f.FORWARD_NATIVE_BLOB)}
        core = {**before, **{p: file(ident(p)) for p in f.SYNTHETIC_STAGE_RECOVERY_PATHS}}
        unregistered = b'# tested controller\nSYNTHETIC_STAGE_RECOVERY_CHECKPOINT = None\n'
        raw = unregistered.replace(b'None', repr(pin).encode())
        core[f.MODULE] = file(git_blob(unregistered))
        api.blobs[git_blob(unregistered)] = {'sha': git_blob(unregistered), 'encoding': 'base64',
                                             'content': base64.b64encode(unregistered).decode()}
        seal = {**core, f.MODULE: file(git_blob(raw))}
        review = g.ci_evidence.policy_json(api, before, f.REGISTRY)[0]
        next(row for row in review['areas'] if row['id'] == 'delivery')['sourceDigest'] = 'd' * 64
        final = {**seal, f.REGISTRY: file(api.blob(review))}
        for sha, contents in ((base, before), (self.checkpoint, core), (registered, seal), (self.head, final)):
            api.trees[api.tree_ids[sha]] = contents
        self.registration = seal
        self.pr = api.prs[324] = {**api.pr(324, f.SYNTHETIC_STAGE_RECOVERY_BRANCH, base, self.head, self.merge),
                                  'merged_by': {'id': 356692244}}
        self.enterContext(patch.object(api, 'pages', return_value=[self.pr]))
        self.application = self.enterContext(patch.object(f, 'synthetic_dev_release', return_value=True))
        self.arcade = self.enterContext(patch.object(f, 'original_readback_ci'))
        self.documentation = self.enterContext(patch.object(f, 'protected_documentation_passed', return_value=True))
        self.current = self.enterContext(patch.object(images.protected, 'current_main'))
        api.main = self.merge

    def qualify(self, operation='stage'):
        return images.verify_update_candidate({'candidate': self.base, 'source': self.merge,
                                               'operation': operation}, self.api)

    def test_static_test_hold_and_exact_pr_evidence_for_both_operations(self):
        with self.assertRaises(g.StaticTestHeld):
            g._current_target(self.api, self.merge)
        self.arcade.assert_not_called()
        for operation in ('stage', 'promote'):
            self.assertEqual(self.qualify(operation), 'release')
            self.application.assert_called_with(g, self.api, self.base, verify_ci=True)
            self.assertEqual(self.arcade.call_args.args[2:5],
                             (self.pr, self.head, self.api.tree_ids[self.merge]))
            self.documentation.assert_called_with(g, self.api, self.merge)
            self.current.assert_called_with(self.merge)

    def test_rejects_wrong_checkpoint_pin_extra_files_or_merge_actor(self):
        for tree, delta in ((self.registration, {f.MODULE: file(ident('other pin'))}),
                            (self.api.tree(self.checkpoint), {'src/game.ts': file(ident('new game'))}),
                            (self.api.tree(self.head), {'scripts/ops/unreviewed.py': file(ident('late change'))})):
            with self.subTest(delta=delta), patch.dict(tree, delta), self.assertRaises(g.GitHubError):
                self.qualify()
        with patch.dict(self.pr, merged_by={'id': 42}), self.assertRaisesRegex(g.GitHubError, 'OWNER_MERGE'):
            self.qualify()

    def test_missing_application_or_protected_push_fails_closed(self):
        with patch.object(f, 'synthetic_dev_release', return_value=False), self.assertRaises(g.GitHubError):
            self.qualify()
        self.documentation.return_value = False
        with self.assertRaisesRegex(g.GitHubError, 'PROTECTED_CHECK_REQUIRED'):
            self.qualify('promote')
        self.current.assert_not_called()
