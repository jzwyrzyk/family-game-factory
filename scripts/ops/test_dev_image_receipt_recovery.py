import unittest
from unittest.mock import patch

import dev_image_receipt_recovery as recovery


REQUEST = {'candidate': 'a' * 40, 'source': 'b' * 40, 'planSha256': 'c' * 64, 'planRun': '18', 'run': '19'}
GROUP = 'services'
BUILD_ID = '10000000-0000-0000-0000-000000000002'
OPERATION = '00000000-0000-0000-0000-000000000001'
COMPONENTS = recovery.runtime.GROUPS[GROUP]
MANIFEST = {**recovery.TARGET, 'sourceSha': REQUEST['candidate']}
PROPOSAL = {'createdAt': '2026-11-29T18:41:28+00:00', 'reviewBy': '2026-11-29T19:41:28+00:00',
            'target': recovery.TARGET, 'candidate': REQUEST['candidate'],
            'builds': {GROUP: {'components': COMPONENTS, 'operationId': OPERATION, 'sourceArchiveSha256': 'd' * 64,
                              'recipe': recovery.images.recipe(MANIFEST, COMPONENTS, OPERATION, sandbox_buildkit=False)}}}
KEY = f"{recovery.runtime.RECEIPTS}{REQUEST['candidate']}/{GROUP}/"


class Cloud:
    def __init__(self):
        self.build = {'id': BUILD_ID, 'projectId': recovery.TARGET['projectId'], 'status': 'SUCCESS',
                      'createTime': '2026-11-29T19:25:45.10Z'}
        self.submitted = {**MANIFEST, 'environment': 'development', 'version': 1, 'operationId': OPERATION,
                          'buildId': BUILD_ID, 'status': 'submitted-awaiting-verification', 'images': {},
                          'manifestSha256': recovery.fingerprint(MANIFEST), 'sourceArchiveSha256': 'd' * 64,
                          'components': COMPONENTS, 'verified': False, 'deployed': False,
                          'planRunId': REQUEST['planRun'], 'planSha256': REQUEST['planSha256'], 'submitRunId': REQUEST['run']}
        self.intent = {**self.submitted, 'status': 'submission-uncertain', 'buildId': None}
        self.written = []
        self.verified = None

    def verify_target(self):
        pass

    def generation(self, key, *, missing=False):
        if key == KEY + 'verified.json':
            assert missing
            return '103' if self.verified else None
        return {KEY + 'intent.json': '101', KEY + 'submitted.json': '102'}[key]

    def read(self, key, generation, _limit):
        result = {(KEY + 'intent.json', '101'): self.intent, (KEY + 'submitted.json', '102'): self.submitted,
                  (KEY + 'verified.json', '103'): self.verified}[key, generation]
        return recovery.planner.canonical(result)

    def run(self, *args):
        assert args == ('builds', 'describe', BUILD_ID, '--region', recovery.TARGET['region'])
        return self.build

    def append(self, name, value):
        assert name == KEY.removeprefix(recovery.runtime.RECEIPTS) + 'verified.json'
        assert self.verified is None
        self.verified = value
        self.written.append(name)
        return '103'


def existing(manifest, cloud, submitted, *, verify_operator):
    assert manifest == MANIFEST and submitted == cloud.submitted and verify_operator
    digests = {name: recovery.images.image_tag(manifest, name, OPERATION).rsplit(':', 1)[0] + '@sha256:' + 'e' * 64
               for name in COMPONENTS}
    return {**submitted, 'verified': True, 'status': 'build-verified', 'images': digests}


def execute(cloud, approved=None):
    return recovery.recover(cloud, REQUEST, PROPOSAL, GROUP, approved)


class DevImageReceiptRecoveryTests(unittest.TestCase):
    def test_original_plan_digest_selects_exact_legacy_or_buildkit_recipe(self):
        current = {**PROPOSAL, 'builds': {GROUP: {**PROPOSAL['builds'][GROUP],
                  'recipe': recovery.images.recipe(MANIFEST, COMPONENTS, OPERATION)}}}
        for approved in (PROPOSAL, current):
            digest = recovery.planner.digest(approved)
            self.assertEqual(recovery.matching_plan(current, digest), approved)
        with self.assertRaisesRegex(recovery.planner.DevError, 'PLAN_MISMATCH'):
            recovery.matching_plan(current, '0' * 64)

    def test_status_only_for_failed_or_pending_accepted_build(self):
        for status in ('FAILURE', 'QUEUED'):
            with self.subTest(status=status), patch.object(recovery.images, 'verify_existing_build') as verifier:
                cloud = Cloud()
                cloud.build['status'] = status
                cloud.build['failureInfo'] = {'type': 'BUILD_STEP_FAILURE', 'detail': 'raw log detail withheld'}
                cloud.build['steps'] = [{'status': 'SUCCESS'}, {'status': 'FAILURE'}]
                result = execute(cloud)
                self.assertEqual(result['cloudBuildStatus'], status)
                self.assertEqual(result['status'], 'DEV_IMAGE_RECOVERY_BUILD_STATUS')
                self.assertEqual(result['cloudBuildFailureType'], 'BUILD_STEP_FAILURE')
                self.assertEqual(result['failedStepIndexes'], [1])
                self.assertNotIn('raw log detail withheld', str(result))
                verifier.assert_not_called()
                with self.assertRaisesRegex(recovery.planner.DevError, 'SUCCESS_REQUIRED'):
                    execute(cloud, 'f' * 64)
                self.assertEqual(cloud.written, [])

    def test_success_requires_same_verified_digest_and_reuses_existing_object(self):
        cloud = Cloud()
        with patch.object(recovery.images, 'verify_existing_build', side_effect=existing):
            plan = execute(cloud)
            self.assertEqual(plan['status'], 'DEV_IMAGE_RECEIPT_RECOVERY_PLAN')
            self.assertEqual(plan['intentGeneration'], '101')
            with self.assertRaisesRegex(recovery.planner.DevError, 'APPROVED_DIGEST_CHANGED'):
                execute(cloud, 'f' * 64)
            self.assertEqual(cloud.written, [])
            applied = execute(cloud, plan['planSha256'])
            self.assertEqual(applied['receiptGeneration'], '103')
            self.assertEqual(applied['status'], 'DEV_IMAGE_RECEIPT_RECOVERY_VERIFIED')
            self.assertEqual(execute(cloud)['status'], 'DEV_IMAGE_RECEIPT_ALREADY_VERIFIED')
            self.assertEqual(len(cloud.written), 1)
            cloud.verified['images'] = {}
            with self.assertRaisesRegex(recovery.planner.DevError, 'EXISTING_RECEIPT_MISMATCH'):
                execute(cloud)

    def test_mismatching_submission_or_cloud_build_time_stops(self):
        cloud = Cloud()
        cloud.submitted['planSha256'] = '0' * 64
        cloud.intent['planSha256'] = '0' * 64
        with self.assertRaisesRegex(recovery.planner.DevError, 'SUBMISSION_MISMATCH'):
            execute(cloud)
        cloud = Cloud()
        cloud.submitted['sandboxBuildKit'] = cloud.intent['sandboxBuildKit'] = True
        with self.assertRaisesRegex(recovery.planner.DevError, 'SUBMISSION_MISMATCH'):
            execute(cloud)
        cloud = Cloud()
        cloud.build['createTime'] = '2026-11-29T19:42:00Z'
        with self.assertRaisesRegex(recovery.planner.DevError, 'BUILD_OUTSIDE_REVIEW_WINDOW'):
            execute(cloud)
        self.assertEqual(cloud.written, [])

    def test_recovery_cloud_rejects_build_creation_and_unreviewed_artifact(self):
        with patch.object(recovery.planner, 'account_token', return_value='test-only'):
            cloud = recovery.RecoveryCloud('operator@example.com', REQUEST['candidate'])
        for args in (('builds', 'submit', '/tmp/source.tgz'), ('artifacts', 'docker', 'images', 'describe', 'other/image')):
            with self.subTest(args=args), self.assertRaisesRegex(recovery.planner.DevError, 'OUT_OF_SCOPE'):
                cloud.run(*args)


if __name__ == '__main__':
    unittest.main()
