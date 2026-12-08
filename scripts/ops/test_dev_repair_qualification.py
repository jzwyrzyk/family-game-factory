"""The fixed repair needs push evidence before paid builds, renewal and runtime updates."""
import copy
import unittest
from unittest.mock import MagicMock, patch

import dev_runtime_images as images
import dev_runtime_update as update
import dev_image_access_renewal as renewal

SOURCE = 'b' * 40
REPAIR = 'a' * 40
LEGACY = images.environment_github.DEV_ONLY_MERGED_SOURCE
REQUEST = {'source':SOURCE, 'candidate':REPAIR}
PREFIX = images.environment_github.PREFIX
POLICY = {**images.environment_github.CHECK_WORKFLOWS, 'auth-contract':images.NATIVE_WORKFLOW}
REPO = {'id':1458033181, 'full_name':images.planner.REPOSITORY}


def original_pr():
    return {'number':226, 'state':'closed', 'draft':False, 'merged':True, 'merge_commit_sha':LEGACY,
            'base':{'ref':'main','repo':dict(REPO),'sha':'c'*40},
            'head':{'ref':'execution/coordinated-activation','repo':dict(REPO),'sha':'d'*40}}


class RepairQualificationTests(unittest.TestCase):
    def setUp(self):
        self.api = MagicMock()
        patch.object(images.environment_github, 'DEV_ARTWORK_BASE', REPAIR).start()
        self.hashes = {'sourceHeadSha':REPAIR, 'testedSha':REPAIR, 'runAttempt':1, 'runId':200}
        self.full = patch.object(images.ci_evidence, 'verify_full_ci', return_value=self.hashes).start()
        self.current = patch.object(images.protected, 'current_main').start()
        self.legacy = patch.object(images, 'github', return_value=original_pr()).start()
        self.identity = patch.object(images.environment_github, 'reviewed_dev_repair', return_value=True, create=True).start()
        self.files = patch.object(images.environment_github, '_files', return_value={}).start()
        self.addCleanup(patch.stopall)
        runs = {images.ci_evidence.WORKFLOW:200,'.github/workflows/documentation.yml':201,
                '.github/workflows/jems-operations-contracts.yml':202,images.NATIVE_WORKFLOW:203}
        self.records = {f'{PREFIX}/compare/{REPAIR}...{SOURCE}': {'status':'ahead','merge_base_commit':{'sha':REPAIR}}}
        # Historical repair is not a child of the new synthetic DEV enrollment base.
        # The verifier reads its actual commit metadata before selecting the old path.
        self.records[f'{PREFIX}/git/commits/{REPAIR}'] = {'sha':REPAIR,'parents':[]}
        self.rows = []
        for job_id, (name, workflow) in enumerate(POLICY.items(), 500):
            run_id = runs[workflow]
            self.records[f'{PREFIX}/actions/runs/{run_id}'] = {
                'id':run_id,'head_branch':'main','event':'push','path':workflow,'run_attempt':1,'head_sha':REPAIR,
                'status':'completed','conclusion':'success','repository':dict(REPO),'head_repository':dict(REPO)}
            job = {'id':job_id,'name':name,'run_id':run_id,'run_attempt':1,'head_sha':REPAIR,
                   'status':'completed','conclusion':'success','check_run_url':f'https://api.github.com/{PREFIX}/check-runs/{job_id}'}
            run_url = f'https://api.github.com/{PREFIX}/actions/runs/{run_id}'
            run_page = f'https://github.com/{REPO["full_name"]}/actions/runs/{run_id}'
            job_page = f'{run_page}/job/{job_id}'
            if name == 'auth-contract':
                self.records[f'{PREFIX}/actions/runs/{run_id}'].update(
                    workflow_id=images.NATIVE_WORKFLOW_ID,url=run_url,html_url=run_page)
                job.update(run_url=run_url,url=f'https://api.github.com/{PREFIX}/actions/jobs/{job_id}',html_url=job_page,
                           started_at='2026-11-30T20:00:00Z',completed_at='2026-11-30T20:10:00Z',
                           steps=[{'name':images.NATIVE_STORAGE_STEP,'number':20,'status':'completed','conclusion':'success',
                                   'started_at':'2026-11-30T20:05:00Z','completed_at':'2026-11-30T20:09:00Z'}])
            self.records[f'{PREFIX}/actions/jobs/{job_id}'] = job
            self.rows.append({'id':job_id, 'name':name,'app':{'id':15368},'head_sha':REPAIR,
                              'status':'completed','conclusion':'success',
                              'url':f'https://api.github.com/{PREFIX}/check-runs/{job_id}', 'html_url':job_page,
                              'details_url':job_page})
        self.api.request.side_effect = lambda path: copy.deepcopy(self.records[path])
        self.api.pages.return_value = self.rows

    def test_merged_repair_and_later_ops_use_exact_held_identity(self):
        self.assertEqual(images.qualify_image_source(REQUEST,self.api),'release')
        self.assertEqual(self.current.call_count,4)
        self.assertEqual(self.identity.call_count,2)
        self.assertEqual(self.files.call_count,4)
        self.full.assert_called_once_with(self.api,REPAIR,'release',None,review_profile_path=images.ci_evidence.RUNTIME_REVIEW_PROFILE)
        evidence=update.qualify_source({**REQUEST,'operation':'prepare'},self.api)
        self.assertEqual(evidence.pop('nativeWebKitStorage'),{'workflowId':images.NATIVE_WORKFLOW_ID,'runId':203,
                         'jobId':506,'stepNumber':20,'stepName':images.NATIVE_STORAGE_STEP})
        self.assertEqual(evidence,self.hashes)
        self.files.side_effect=AssertionError('unexpected descendant check for the repair itself')
        self.assertEqual(images.qualify_image_source({**REQUEST,'source':REPAIR},self.api),'release')

    def test_creator_keeps_original_contract_and_unreviewed_merge_is_rejected(self):
        with self.assertRaisesRegex(images.planner.DevError,'REVIEW_CANDIDATE_CHANGED'):
            images.verify_current(REQUEST)
        self.identity.assert_not_called()
        self.identity.return_value=False
        with self.assertRaisesRegex(images.planner.DevError,'REVIEWED_REPAIR_REQUIRED'):
            images.qualify_image_source(REQUEST,self.api)
        self.full.assert_not_called()

    def test_later_main_must_be_held_and_descend_from_the_repair(self):
        endpoint=f'{PREFIX}/compare/{REPAIR}...{SOURCE}'
        self.records[endpoint]={'status':'diverged','merge_base_commit':{'sha':LEGACY}}
        with self.assertRaisesRegex(images.planner.DevError,'NOT_IN_HELD_MAIN'):
            images.qualify_image_source(REQUEST,self.api)
        self.full.assert_not_called()

    def test_original_release_preserves_its_installed_checks(self):
        with patch.object(images,'verify_current',return_value='release') as original:
            self.assertEqual(images.qualify_image_source({**REQUEST,'candidate':LEGACY},self.api),'release')
        original.assert_called_once()
        self.identity.assert_not_called()
        self.full.assert_not_called()

    def test_candidate_and_push_receipt_must_stay_bound(self):
        for field,bad in [('sourceHeadSha',SOURCE),('testedSha',SOURCE),('runAttempt',2),('runId',201)]:
            with self.subTest(field=field), patch.dict(self.hashes,{field:bad}), self.assertRaises(images.planner.DevError):
                images.qualify_image_source(REQUEST,self.api)
        self.identity.side_effect=[True,False]
        with self.assertRaisesRegex(images.planner.DevError,'REVIEWED_REPAIR_REQUIRED'):
            images.qualify_image_source(REQUEST,self.api)

    def test_latest_documentation_check_and_each_parent_job_and_run_require_exact_first_push(self):
        row=next(r for r in self.rows if r['name']=='Documentation references')
        job=self.records[f'{PREFIX}/actions/jobs/{row["id"]}']
        run=self.records[f'{PREFIX}/actions/runs/{job["run_id"]}']
        for target, mutations in [(row,{'details_url':'https://example.invalid/','conclusion':'failure','status':'waiting'}),
                (job,{'run_attempt':2,'name':'forged','head_sha':SOURCE}),
                (run,{'event':'schedule','head_branch':'other','run_attempt':2,'head_repository':{'id':1},
                      'path':images.ci_evidence.WORKFLOW,'head_sha':SOURCE})]:
            for field,bad in mutations.items():
                with self.subTest(field=field,bad=bad), patch.dict(target,{field:bad}), self.assertRaises(images.planner.DevError):
                    images.qualify_image_source(REQUEST,self.api)
        self.rows.append({**row,'id':999,'conclusion':'failure'})
        with self.assertRaisesRegex(images.planner.DevError,'CHECK_UNVERIFIED'):
            images.qualify_image_source(REQUEST,self.api)
        self.rows[:]=[r for r in self.rows if r['name']!='Documentation references']
        with self.assertRaisesRegex(images.planner.DevError,'CHECK_MISSING'):
            images.qualify_image_source(REQUEST,self.api)

    def test_artwork_successor_requires_whole_job_and_all_three_real_webkit_steps(self):
        row = next(r for r in self.rows if r['name'] == 'auth-contract')
        job = self.records[f'{PREFIX}/actions/jobs/{row["id"]}']
        storage = job['steps'][0]
        private = {**storage, 'name': images.PRIVATE_ENTRY_STEP, 'number': 19}
        continuity = {**storage, 'name': images.ARTWORK_STEP, 'number': 17}
        self.records[f'{PREFIX}/git/commits/{SOURCE}'] = {'sha':SOURCE, 'parents':[{'sha':REPAIR}]}
        with patch.multiple(images.environment_github, DEV_ARTWORK_BASE=LEGACY, DEV_OFFLINE_CANDIDATE=REPAIR):
            with patch.dict(job, steps=[continuity, private, storage]):
                proof = update.qualify_source({**REQUEST, 'operation': 'prepare'}, self.api)
                self.assertNotIn('drawingSaveRelease', proof)
                self.assertEqual(proof['privateEntryWebKit'], {**proof['nativeWebKitStorage'],
                                 'stepName': images.PRIVATE_ENTRY_STEP, 'stepNumber': 19})
                self.assertEqual(proof['artworkContinuityWebKit'], {**proof['nativeWebKitStorage'],
                                 'stepName': images.ARTWORK_STEP, 'stepNumber': 17})
                with patch.dict(job, conclusion='failure'), self.assertRaises(images.planner.DevError):
                    images.qualify_image_source(REQUEST, self.api)
            for steps in ([continuity, storage], [private, storage], [continuity, private, private, storage],
                          [continuity, private], [continuity, {**private, 'conclusion': 'skipped'}, storage],
                          [{**continuity, 'conclusion': 'skipped'}, private, storage],
                          [continuity, {**private, 'conclusion': 'failure'}, storage]):
                with self.subTest(steps=steps), patch.dict(job, steps=steps), self.assertRaises(images.planner.DevError):
                    images.qualify_image_source(REQUEST, self.api)

    def test_drawing_source_reads_cache_only_full_git_objects(self):
        reader = images.DrawingSourceReads()
        with patch.object(images.environment_github.GitHub, 'request', side_effect=lambda *args: {'live': []}) as read:
            for path in ('git/commits/' + REPAIR, 'git/blobs/' + REPAIR, 'git/trees/' + REPAIR + '?recursive=1'):
                endpoint = PREFIX + '/' + path
                reader.request(endpoint)['live'].append('caller mutation')
                self.assertEqual(reader.request(endpoint), {'live': []})
                self.assertEqual(read.call_count, 1)
                read.reset_mock()
            for path in ('git/ref/heads/main', 'git/commits/main', 'pulls/276', 'commits/' + REPAIR + '/pulls',
                         'rules/branches/main', 'compare/' + REPAIR + '...' + SOURCE, 'actions/runs/200',
                         'actions/artifacts/100', 'commits/' + REPAIR + '/check-runs?filter=all'):
                reader.request(PREFIX + '/' + path)
                reader.request(PREFIX + '/' + path)
                self.assertEqual(read.call_count, 2)
                read.reset_mock()

    def test_only_the_verified_drawing_merge_receives_the_stage_marker(self):
        row = next(row for row in self.rows if row['name'] == 'auth-contract')
        job = self.records[f'{PREFIX}/actions/jobs/{row["id"]}']
        storage = job['steps'][0]
        continuity = {**storage, 'name':images.ARTWORK_STEP, 'number':17}
        private = {**storage, 'name':images.PRIVATE_ENTRY_STEP, 'number':19}
        parent = {**storage, 'name':images.PARENT_RECOVERY_STEP, 'number':21}
        with patch.object(images.environment_github, 'DEV_ARTWORK_BASE', LEGACY), patch.object(
                images.environment_github, 'is_drawing_save_merge', return_value=False) as bound:
            with patch.dict(job, steps=[continuity, private, storage, parent]):
                with self.assertRaisesRegex(images.planner.DevError, 'DRAWING_MERGE_UNVERIFIED'):
                    update.qualify_source({**REQUEST, 'operation':'stage'}, self.api)
                bound.assert_called_once_with(self.api, REPAIR)
                bound.reset_mock()
                bound.return_value = True
                proof = update.qualify_source({**REQUEST, 'operation':'stage'}, self.api)
                self.assertEqual(proof['drawingSaveRelease'], REPAIR)
                self.assertEqual(proof['drawingParentJourneys'], {**proof['nativeWebKitStorage'],
                                 'stepName':images.PARENT_RECOVERY_STEP, 'stepNumber':21})
                bound.assert_called_once_with(self.api, REPAIR)
            bound.reset_mock()
            for steps in ([private, storage, parent], [continuity, private, storage],
                          [continuity, private, storage, {**parent, 'conclusion':'skipped'}]):
                with self.subTest(steps=[s['name'] for s in steps]), patch.dict(job, steps=steps), self.assertRaises(
                        images.planner.DevError):
                    update.qualify_source({**REQUEST, 'operation':'stage'}, self.api)
                bound.assert_not_called()

    def test_native_storage_step_must_run_exactly_once_and_succeed_on_the_exact_push(self):
        row=next(r for r in self.rows if r['name']=='auth-contract')
        job=self.records[f'{PREFIX}/actions/jobs/{row["id"]}']
        run=self.records[f'{PREFIX}/actions/runs/{job["run_id"]}']
        step=job['steps'][0]
        for steps in ([], [step,dict(step)], [{**step,'name':step['name']+' changed'}],
                      [{**step,'conclusion':'skipped'}], [{**step,'conclusion':'failure'}],
                      [{**step,'status':'in_progress'}], [{**step,'started_at':'2026-11-30T20:10:01Z'}]):
            with self.subTest(steps=steps), patch.dict(job,steps=steps), self.assertRaises(images.planner.DevError):
                images.qualify_image_source(REQUEST,self.api)
        for target,mods in [(run,{'path':images.ci_evidence.WORKFLOW,'workflow_id':1,'event':'pull_request',
                                  'head_sha':SOURCE,'head_branch':'other','run_attempt':2,'repository':{'id':1},
                                  'head_repository':{'id':1},'html_url':'wrong','url':'wrong'}),
                            (job,{'run_attempt':2,'check_run_url':'wrong','html_url':'wrong','run_url':'wrong','url':'wrong',
                                  'head_sha':SOURCE}),
                            (row,{'app':{'id':1},'details_url':'wrong','html_url':'wrong','url':'wrong','head_sha':SOURCE})]:
            for field,bad in mods.items():
                with self.subTest(field=field,bad=bad), patch.dict(target,{field:bad}), self.assertRaises(images.planner.DevError):
                    images.qualify_image_source(REQUEST,self.api)
        self.rows.append({**row,'id':999,'conclusion':'failure'})
        with self.assertRaisesRegex(images.planner.DevError,'CHECK_UNVERIFIED'):
            images.qualify_image_source(REQUEST,self.api)
        self.rows[:]=[r for r in self.rows if r['name']!='auth-contract']
        with self.assertRaisesRegex(images.planner.DevError,'CHECK_MISSING'):
            images.qualify_image_source(REQUEST,self.api)

    def test_newer_manual_arcade_receipt_cannot_stand_in_for_the_push(self):
        self.hashes['runId']=310
        with self.assertRaisesRegex(images.planner.DevError,'CI_PUSH_MISMATCH'):
            images.qualify_image_source(REQUEST,self.api)

    def test_paid_image_group_rechecks_ci_before_its_create_only_intent(self):
        from test_dev_runtime_images import NOW, TARGET
        req={**REQUEST,'planRun':'105','run':'106','planSha256':'a'*64}
        proposal={'target':TARGET,'candidate':REPAIR,'planRunId':'105',
                  'builds':{'app':{'components':['app'],'operationId':'op','sourceArchiveSha256':'b'*64}}}
        cloud=MagicMock()
        def reach_intent(_manifest,_cloud,_root,_components,_operation,reserve,_record):
            reserve({'sourceArchiveSha256':'b'*64})
        with patch.object(images.images,'submit_build',side_effect=reach_intent), \
             patch.object(images.environment_github,'GitHub',return_value=self.api):
            self.full.side_effect=images.ci_evidence.EvidenceError('CI_FULL_RUN_NOT_SUCCESSFUL')
            with self.assertRaisesRegex(images.planner.DevError,'CI_FULL_RUN_NOT_SUCCESSFUL'):
                images.submit(cloud,proposal,req,clock=lambda:NOW)
        cloud.append.assert_not_called()
        cloud.run.assert_not_called()

    def test_renewal_reproves_the_repair_before_any_policy_write(self):
        from test_dev_image_access_renewal import Cloud, CONDITION, NEW, NOW, installed
        cloud=Cloud()
        with patch.object(renewal.setup,'read_setup',side_effect=installed), \
             patch.object(renewal.setup,'github_gate',return_value=CONDITION), \
             patch.object(images,'qualify_image_source',side_effect=images.planner.DevError('REPAIR_NOT_VERIFIED')) as verify:
            plan=renewal.renew(cloud,SOURCE,REPAIR,NEW,CONDITION,now=NOW)
            with self.assertRaisesRegex(images.planner.DevError,'REPAIR_NOT_VERIFIED'):
                renewal.renew(cloud,SOURCE,REPAIR,NEW,CONDITION,plan['planSha256'],now=NOW)
        verify.assert_called_once_with(REQUEST)
        self.assertEqual(cloud.writes,[])

class RepairOperatorTests(unittest.TestCase):
    def test_descendant_that_restores_old_app_stays_held_but_cannot_release_repair(self):
        from test_dev_repair_hold import RepairRepository, MERGE, LATER
        api=RepairRepository()
        request={'candidate':MERGE,'source':LATER}
        g=images.environment_github
        with patch.object(g,'DEV_REPAIR_REGISTRY',api.app_registry), patch.object(g,'DEV_NATIVE_REGISTRY',api.native_registry), \
             patch.object(images,'github',return_value=original_pr()), patch.object(images.protected,'current_main'):
            self.assertEqual(images.verify_update_candidate(request,api),'release')
            for path in g._final_application_delta():
                api.tree(LATER)[path]=api.tree(LEGACY)[path]
            self.assertTrue(g._dev_only_followup(api,LATER))
            with self.assertRaisesRegex(images.planner.DevError,'OPERATOR_CHANGED_APPLICATION'):
                images.verify_update_candidate(request,api)


if __name__=='__main__': unittest.main()
