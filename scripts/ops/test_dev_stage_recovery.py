"""Exercise the one protected zero-traffic recovery against synthetic Cloud Run resources."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

import dev_runtime_update as update
from dev_contract import fingerprint, service
from test_dev_runtime_update import EvidenceCloud
from test_dev_stack import FakeCloud, fixture_manifest


CANDIDATE = '05ca43500795fb185ecda9a401574a11deb96ace'
PREVIOUS = '799b5ac031d8f5a19ffd881d8662ea8052e7e348'
OPERATOR = 'b' * 40
ORIGINAL_STAGE = '46576239416'
PREPARE = '46575190475'
INSPECT = '46577271853'
RECOVER = '50000000001'
PROMOTE = '50000000002'
BOT = 'jems-dev-plan-initiator[bot]'
BOT_ID = '362406375'
TARGET = {'projectId':'jems-jzw-dev', 'projectNumber':'300049441641', 'region':'us-east5'}


class RetiredRevisionCloud(EvidenceCloud):
    """A healthy revision at 0% can be Retired while latestReady still names the serving revision."""
    original_generations = {'prepare-intent':'1796099212350431','manifest':'1796099212986783',
                            'prepared':'1796099213640621','stage-intent':'1796099808797009'}

    def __init__(self, previous, new_images):
        FakeCloud.__init__(self, previous)
        self.identity = update.account(previous, 'release')
        self.objects, self.current, self.records = {}, {}, []
        self.fail_after = None
        self.put('runtime-release/'+PREVIOUS+'/manifest.json','1796018854836929',previous)
        for name, raw in self.services.items():
            raw['metadata'].update(uid=name+'-uid',resourceVersion='1')
            raw['status']['latestCreatedRevisionName'] = raw['status']['latestReadyRevisionName']
        for group, generation in [('app','1796093221235443'),('services','1796093374928706')]:
            members = update.image_ops.GROUPS[group]
            self.put(f'runtime-images/{CANDIDATE}/{group}/verified.json',generation,
                     {'status':'build-verified','verified':True,'sourceSha':CANDIDATE,'components':members,
                      'images':{c:new_images[c] for c in members}})

    def remember_revision(self, raw):
        super().remember_revision(raw)
        name = raw['status']['latestReadyRevisionName']
        rev = self.revisions[name]
        rev['metadata'].update(uid=name+'-uid',generation=1,resourceVersion='1')
        rev['status']['imageDigest'] = rev['spec']['containers'][0]['image']

    def append(self, path, value):
        generation = super().append(path,value)
        name = path.split('/')[-1].removesuffix('.json')
        if name not in self.original_generations:
            return generation
        key = update.RECEIPTS+path
        self.objects.pop((key,generation))
        generation = self.original_generations[name]
        self.put(key,generation,value)
        return generation

    def run(self, *args):
        if args[:3] != ('run','services','update'):
            return super().run(*args)
        raw = self.services[args[3]]
        previous_ready = raw['status']['latestReadyRevisionName']
        previous_created = raw['status']['latestCreatedRevisionName']
        try:
            result = super().run(*args)
        except update.planner.PlanCommandFailure:
            # Lost response fixture: the service still exposes the last reconciled
            # created pointer while the accepted template write is uncertain.
            raw['status']['latestCreatedRevisionName'] = previous_created
            raise
        candidate = raw['status']['latestReadyRevisionName']
        raw['status'].update(latestCreatedRevisionName=candidate,latestReadyRevisionName=previous_ready)
        raw['metadata']['resourceVersion'] = str(raw['metadata']['generation'])
        self.revisions[candidate]['status']['conditions'] = [
            {'type':'Ready','status':'True','reason':'Retired'},
            {'type':'Active','status':'False','reason':'NoTraffic'},
            {'type':'ResourcesAvailable','status':'True'},
            {'type':'ContainerHealthy','status':'True'}]
        return result


def synthetic_manifests():
    previous = fixture_manifest()
    previous.update(TARGET,sourceSha=PREVIOUS)
    for c in ('app','preview'):
        previous['iap'][c+'Audience'] = f"/projects/{TARGET['projectNumber']}/locations/{TARGET['region']}/services/{service(c)}"
    for c in previous['images']:
        registry = 'jems-dev-sandbox' if c=='sandbox' else 'jems-dev-images'
        previous['images'][c] = f"{TARGET['region']}-docker.pkg.dev/{TARGET['projectId']}/{registry}/{c}@sha256:"+'c'*64
    candidate = deepcopy(previous)
    candidate.update(sourceSha=CANDIDATE,images={c:path[:-64]+'e'*64 for c,path in previous['images'].items()})
    return previous,candidate


# Reproduce the original controller's lookup of latestReady after its
# successful coach write. The current controller directly reads the name.
def historical_latest_ready_read(manifest, cloud, component, name, before):
    observed = update.release.verify_service(manifest, component, update.release.describe(manifest, cloud, component))
    direct = update.release.inspect_revision(manifest, cloud, component, observed['revision'], exact_image=True)
    return {**observed, 'candidateRevision': direct}


class ObservedIncident(TestCase):
    def setUp(self):
        self.previous,self.manifest = synthetic_manifests()
        self.patch(update.dev_stage_revision,'MANIFEST_SHA',new=fingerprint(self.manifest))
        self.patch(update.dev_stage_revision,'PREVIOUS_MANIFEST_SHA',new=fingerprint(self.previous))
        self.cloud = RetiredRevisionCloud(self.previous,self.manifest['images'])
        self.base = {'candidate':CANDIDATE,'previousCandidate':PREVIOUS,'previousManifestKind':'initial',
                     'previousManifestGeneration':'1796018854836929','previousManifestSha256':fingerprint(self.previous),
                     'appImageGeneration':'1796093221235443','serviceImageGeneration':'1796093374928706'}
        self.patch(update.image_ops,'verify_update_candidate',return_value='release')
        self.provenance = self.patch(update.release,'verify_build_receipts')
        prepared = update.execute(self.cloud,TARGET,self.req('prepare',PREPARE),{'fixture':'synthetic CI'})
        self.stage_fields = {k:prepared[k] for k in update.MANIFEST_FIELDS}
        with patch.object(update.recovery,'CANDIDATE','f'*40), patch.object(update.release, 'read_candidate', historical_latest_ready_read), self.assertRaises(update.planner.DevError):
            update.execute(self.cloud,TARGET,{**self.req('stage',ORIGINAL_STAGE),**self.stage_fields})
        self.assertEqual([(x[2],x[3]) for x in self.cloud.writes()],[('update','jems-dev-coach')])
        self.assertIsNone(self.cloud.receipt_generation(CANDIDATE+'/stage-verified.json'))
        self.original = deepcopy(self.cloud.records[-1][1])
        self.assertEqual(self.original['status'],'DEV_UPDATE_STAGE_STARTED')
        self.before = self.original['before']
        self.snapshot = {name:deepcopy(getattr(self.cloud,name)) for name in
                         ('services','revisions','access','iap','records','objects','current','calls')}
        self.history = {}
        for phase,rid,status in [('prepare',PREPARE,'success'),('stage',ORIGINAL_STAGE,'failure'),
                                 ('inspect',INSPECT,'success'),('stage',RECOVER,'success')]:
            repo = {'id':1458033181,'full_name':'jzwyrzyk/family-game-factory'}
            actor = {'id':int(BOT_ID),'login':BOT}
            source = OPERATOR if rid==RECOVER else CANDIDATE
            self.history['actions/runs/'+rid] = {'id':int(rid),'workflow_id':435399373,'path':update.WORKFLOW_PATH,'head_sha':source,
                'head_branch':'main','event':'workflow_dispatch','run_attempt':1,'status':'completed',
                'conclusion':status,'repository':repo,'head_repository':repo,'actor':actor,'triggering_actor':actor,
                'display_title':f'DEV update {phase} {CANDIDATE} on {source}'}
            if rid in (PREPARE, ORIGINAL_STAGE, INSPECT):
                job_id = {'prepare': 142395808810, 'stage': 142399328135, 'inspect': 142402804291}[phase]
                self.history[f'actions/jobs/{job_id}'] = {
                    'id': job_id, 'run_id': int(rid), 'run_attempt': 1, 'head_sha': CANDIDATE,
                    'name': 'update', 'status': 'completed', 'conclusion': status, 'steps': [
                        {'name': 'Verify protected source, owner approval and full candidate CI before authentication',
                         'status': 'completed', 'conclusion': 'success'},
                        {'name': 'Execute one reviewed phase and preserve private write-ahead evidence',
                         'status': 'completed', 'conclusion': status}]}
        self.patch(update.image_ops,'github',side_effect=self.history.__getitem__)
        self.review = self.patch(update.protected,'verify_owner_review')
        self.patch(update.recovery,'REQUEST',new={**self.base,**self.stage_fields})
        self.patch(update.recovery,'OBJECTS',new={name:(self.original_generation(name),
                   update.planner.digest(self.row(name))) for name in ('prepare-intent','prepared','stage-intent')})

    def original_generation(self,name):
        return self.cloud.receipt_generation(CANDIDATE+'/'+name+'.json')

    def row(self,name):
        return next(value for path,value in self.cloud.records if path == CANDIDATE+'/'+name+'.json')

    def restore(self):
        for name,value in self.snapshot.items():
            setattr(self.cloud,name,deepcopy(value))

    def recover(self, **changes):
        return update.execute(self.cloud,TARGET,{**self.req('stage',RECOVER,OPERATOR),**self.stage_fields,**changes},
                              {'fixture':'synthetic CI'})

    def promote(self,staged,**changes):
        stage={k:staged[k] for k in update.STAGE_FIELDS}
        return update.execute(self.cloud,TARGET,{**self.req('promote',PROMOTE,OPERATOR),**self.stage_fields,
                                                 **stage,**changes},{'fixture':'synthetic CI'})

    def retire(self, staged):
        stage = {key: staged[key] for key in update.STAGE_FIELDS}
        return update.execute(self.cloud, TARGET, {
            **self.req('rollback', '50000000003', 'd' * 40), **self.stage_fields, **stage})

    def patch(self, obj, attr, **kw):
        substitute=patch.object(obj,attr,**kw)
        self.addCleanup(substitute.stop)
        return substitute.start()

    def req(self, phase, run, operator=CANDIDATE):
        return {**self.base,'operation':phase,'run':run,'source':operator,'actor':BOT,'actorId':BOT_ID}

    def test_original_stage_stopped_on_observed_latest_ready_alias(self):
        raw = self.cloud.services[service('coach')]
        ready = raw['status']['latestReadyRevisionName']
        created = raw['status']['latestCreatedRevisionName']
        self.assertEqual(ready,self.before['coach']['revision'])
        self.assertNotEqual(ready,created)
        self.assertEqual(raw['status']['traffic'],[{'revisionName':ready,'percent':100}])
        revision = self.cloud.revisions[created]
        self.assertEqual(revision['status']['conditions'][:2],[{'type':'Ready','status':'True','reason':'Retired'},
                                                               {'type':'Active','status':'False','reason':'NoTraffic'}])
        self.assertEqual(self.cloud.receipt_generation(CANDIDATE+'/stage-intent.json'),'1796099808797009')
        self.assertIsNone(self.cloud.receipt_generation(CANDIDATE+'/promote-intent.json'))

    def test_recovers_three_and_binds_normal_protected_promote(self):
        start = deepcopy(self.before)
        staged=self.recover()
        self.assertEqual(staged['status'],'DEV_UPDATE_STAGED')
        self.assertEqual(staged['stageRunId'],RECOVER)
        self.assertEqual(self.original_generation('stage-intent'),'1796099808797009')
        self.assertEqual(self.row('stage-intent'),self.original)
        self.assertEqual(self.row('stage-verified')['receipt']['before'],start)
        updates=self.cloud.writes()
        self.assertEqual([(cmd[2],cmd[3]) for cmd in updates],[('update',service(c)) for c in update.release.ORDER])
        self.assertTrue(all('--no-traffic' in cmd for cmd in updates))
        for c in update.release.ORDER:
            status=self.cloud.services[service(c)]['status']
            self.assertEqual(status['traffic'],[{'revisionName':start[c]['revision'],'percent':100}])
            self.assertNotEqual(status['latestCreatedRevisionName'],status['latestReadyRevisionName'])
        for run in (PREPARE,ORIGINAL_STAGE,INSPECT):
            self.review.assert_any_call(run,environment=update.ENVIRONMENT)
        self.cloud.services[service('coach')]['metadata']['resourceVersion'] = 'status-only-observation'
        result=self.promote(staged)
        self.assertEqual(result['status'],'DEV_UPDATE_PROMOTED')
        self.assertEqual(self.row('stage-intent')['before'],start)
        for c in update.release.ORDER:
            status=self.cloud.services[service(c)]['status']
            self.assertEqual(status['traffic'],[{'revisionName':status['latestCreatedRevisionName'],'percent':100}])
        self.assertEqual([(cmd[2],cmd[3]) for cmd in self.cloud.writes()[4:]],
                         [('update-traffic',service(c)) for c in update.release.ORDER])
        self.review.assert_any_call(RECOVER,environment=update.ENVIRONMENT)
        self.assertFalse(self.row('promote-verified')['rollbackAfterPromotionAllowed'])

    def test_coach_ready_retired_requires_the_exact_candidate(self):
        from dev_stage_revision import candidate_service
        name=self.cloud.services[service('coach')]['status']['latestCreatedRevisionName']
        image=self.manifest['images']['coach']
        for resolved in (image,image.split('@')[1]):
            with self.subTest(resolved=resolved):
                self.cloud.revisions[name]['status']['imageDigest']=resolved
                view=candidate_service(self.cloud,self.manifest,self.previous,'coach',self.before['coach'])
                self.assertEqual(view['revision'],name)
                self.assertEqual(view['traffic'],self.before['coach']['traffic'])

    def test_final_stage_read_seals_fresh_versions_and_refuses_identity_or_generation_drift(self):
        for change in ('observation only', 'uid', 'generation'):
            with self.subTest(change=change):
                self.restore()
                original_run = self.cloud.run
                final_reads = []

                def observe(*args):
                    if args[:3] == ('run', 'services', 'describe') and len(self.cloud.writes()) == 4:
                        if not final_reads and args[3] == service('coach'):
                            for component in update.release.ORDER:
                                metadata = self.cloud.services[service(component)]['metadata']
                                metadata['resourceVersion'] = 'controller-final-' + component
                            app = self.cloud.services[service('app')]
                            if change == 'uid':
                                app['metadata']['uid'] = 'recreated-app'
                            elif change == 'generation':
                                app['metadata']['generation'] = int(app['metadata']['generation']) + 1
                                app['status']['observedGeneration'] = app['metadata']['generation']
                        if final_reads or args[3] == service('coach'):
                            final_reads.append(args[3])
                    return original_run(*args)

                with patch.object(self.cloud, 'run', side_effect=observe):
                    if change == 'observation only':
                        self.assertEqual(self.recover()['status'], 'DEV_UPDATE_STAGED')
                        sealed = self.row('stage-verified')['receipt']['candidate']
                        for component in update.release.ORDER:
                            self.assertIn(service(component), final_reads)
                            self.assertEqual(sealed[component]['resourceVersion']['resourceVersion'],
                                             'controller-final-' + component)
                    else:
                        with self.assertRaises(update.planner.DevError):
                            self.recover()
                        self.assertIn(service('app'), final_reads)
                        self.assertIsNone(self.original_generation('stage-verified'))
                self.assertEqual(len(self.cloud.writes()), 4)
                self.assertTrue(all('--no-traffic' in cmd for cmd in self.cloud.writes()))

    def test_stale_target_template_revision_ready_config_or_traffic_refuses(self):
        def change(case):
            raw=self.cloud.services[service('coach')]
            status=raw['status']; current=status['latestCreatedRevisionName']; rev=self.cloud.revisions[current]
            if case=='created': status['latestCreatedRevisionName']=service('coach')+'-superseded'
            if case=='ready pointer': status['latestReadyRevisionName']=service('coach')+'-foreign'
            if case=='template image': raw['spec']['template']['spec']['containers'][0]['image']=self.previous['images']['coach']
            if case=='wrong digest': rev['status']['imageDigest']='sha256:'+'0'*64
            if case=='missing digest': del rev['status']['imageDigest']
            if case=='revision image': rev['spec']['containers'][0]['image']=self.previous['images']['coach']
            if case=='revision ready': rev['status']['conditions'][0]['status']='False'
            if case=='revision parent': rev['metadata']['labels']['serving.knative.dev/service']=service('app')
            if case=='revision namespace': rev['metadata']['namespace']='999'
            if case=='revision name': rev['metadata']['name']=service('coach')+'-wrong'
            if case=='identity': rev['spec']['serviceAccountName']='wrong@example.invalid'
            if case=='runtime drift': rev['spec']['timeoutSeconds']=10
            if case=='invoker': self.cloud.access['coach']['bindings'][0]['members'].append('allUsers')
            if case=='serving revision': self.cloud.revisions[self.before['coach']['revision']]['spec']['timeoutSeconds']=4
            if case=='candidate traffic': status['traffic']=[{'revisionName':current,'percent':100}]
            if case=='untouched service': self.cloud.services[service('app')]['spec']['template']['spec']['timeoutSeconds']=4
        for case in ('created','ready pointer','template image','wrong digest','missing digest','revision image','revision ready',
                     'revision parent','revision namespace','revision name','identity','runtime drift','invoker','serving revision',
                     'candidate traffic','untouched service'):
            with self.subTest(case=case):
                self.restore()
                change(case)
                with self.assertRaises(update.planner.DevError):
                    self.recover()
                self.assertEqual(len(self.cloud.writes()),1)
                self.assertIsNone(self.original_generation('stage-verified'))

    def test_wrong_or_superseded_original_objects_fail_before_mutation(self):
        for key,value in [('manifestGeneration','99'),('appImageGeneration','99'),('serviceImageGeneration','99'),
                          ('previousManifestGeneration','99'),('manifestSha256','0'*64)]:
            with self.subTest(changed=key), self.assertRaises((update.planner.DevError,KeyError)):
                self.recover(**{key:value})
        for name in ('prepare-intent','prepared','stage-intent'):
            with self.subTest(object=name):
                self.restore()
                path=update.RECEIPTS+CANDIDATE+'/'+name+'.json'
                self.cloud.put(path,'999999',self.row(name))
                with self.assertRaises(update.planner.DevError):
                    self.recover()
                self.assertEqual(len(self.cloud.writes()),1)

    def test_historical_attempts_and_owner_must_be_verified(self):
        for rid in (PREPARE,ORIGINAL_STAGE,INSPECT):
            rec=self.history['actions/runs/'+rid]
            for field,value in [('run_attempt',2),('id',1),('workflow_id',1),('conclusion','cancelled'),('actor',{'id':7,'login':'other'}),
                                ('head_sha',OPERATOR),('path','.github/workflows/foreign.yml')]:
                with self.subTest(run=rid,field=field),patch.dict(rec,{field:value}),self.assertRaises(update.planner.DevError):
                    self.recover()
            def deny(current,*,environment):
                if current==rid:
                    raise update.planner.DevError('OWNER_APPROVAL_ABSENT')
            with self.subTest(owner=rid),patch.object(update.protected,'verify_owner_review',side_effect=deny),self.assertRaises(update.planner.DevError):
                self.recover()
        self.assertEqual(len(self.cloud.writes()),1)
        self.assertIsNone(self.original_generation('stage-recovery-intent'))

    def test_historical_hosted_job_and_exact_step_outcomes_required(self):
        job = self.history['actions/jobs/142399328135']
        for changes in ({'run_id': int(PREPARE)}, {'run_attempt': 2}, {'name': 'other'},
                        {'steps': job['steps'][:1]}, {'steps': job['steps'] * 2},
                        {'steps': [job['steps'][0], {**job['steps'][1], 'conclusion': 'success'}]}):
            with self.subTest(changes=changes), patch.dict(job, changes), self.assertRaises(update.planner.DevError):
                self.recover()
        self.assertIsNone(self.original_generation('stage-recovery-intent'))
        self.assertEqual(len(self.cloud.writes()), 1)

    def test_failed_recovery_never_replays_accepted_write_or_replaces_baseline(self):
        self.cloud.fail_after=2
        with self.assertRaises(update.planner.PlanCommandFailure):
            self.recover()
        self.assertEqual([cmd[3] for cmd in self.cloud.writes()],[service('coach'),service('preview')])
        self.assertIsNotNone(self.original_generation('stage-recovery-intent'))
        self.assertIsNone(self.original_generation('stage-verified'))
        self.cloud.fail_after=None
        with self.assertRaises(update.planner.DevError):
            self.recover(run='50000000003')
        self.assertEqual(len(self.cloud.writes()),2)
        self.assertEqual(self.row('stage-intent'),self.original)

    def test_excludes_preexisting_traffic_or_stage_latches(self):
        for name in ('stage-verified','promote-intent','promote-verified','rollback-intent','rollback-verified','stage-recovery-intent'):
            with self.subTest(name=name):
                self.restore()
                self.cloud.append(CANDIDATE+'/'+name+'.json',{'fixture':'earlier decision'})
                with self.assertRaises(update.planner.DevError):
                    self.recover()
                self.assertEqual(len(self.cloud.writes()),1)

    def test_promote_requires_exact_recovery_run_and_generation_and_approval(self):
        staged=self.recover()
        for key,value in [('stageGeneration','999'),('stageSha256','0'*64),('stageRunId',ORIGINAL_STAGE)]:
            with self.subTest(key=key),self.assertRaises((update.planner.DevError,KeyError)):
                self.promote(staged,**{key:value})
        with patch.object(update.protected,'verify_owner_review',side_effect=update.planner.DevError('missing approval')),self.assertRaises(update.planner.DevError):
            self.promote(staged)
        self.assertEqual(len(self.cloud.writes()),4)
        self.assertIsNone(self.original_generation('promote-intent'))

    def test_superseded_recovered_revision_blocks_traffic_before_first_change(self):
        staged=self.recover()
        self.cloud.services[service('app')]['status']['latestCreatedRevisionName']=service('app')+'-later'
        with self.assertRaises(update.planner.DevError):
            self.promote(staged)
        self.assertFalse(any(cmd[2]=='update-traffic' for cmd in self.cloud.writes()))

    def test_same_template_new_service_generation_blocks_all_promotion_writes(self):
        staged = self.recover()
        raw = self.cloud.services[service('app')]
        raw['metadata']['generation'] = int(raw['metadata']['generation']) + 1
        raw['status']['observedGeneration'] = raw['metadata']['generation']
        raw['metadata']['resourceVersion'] = 'new-generation'
        with self.assertRaisesRegex(update.planner.DevError, 'STAGED_GENERATION_CHANGED'):
            self.promote(staged)
        self.assertFalse(any(cmd[2] == 'update-traffic' for cmd in self.cloud.writes()))

    def test_separately_authorized_retirement_keeps_original_traffic_and_retires_once(self):
        staged = self.recover()
        writes = deepcopy(self.cloud.writes())
        result = self.retire(staged)
        self.assertEqual(result['status'], 'DEV_UPDATE_STAGE_RETIRED')
        self.assertEqual(self.row('rollback-verified')['source'], 'd' * 40)
        self.assertEqual(self.row('rollback-verified')['result']['runtimeMutations'], 0)
        self.assertEqual(self.row('rollback-verified')['stageSha256'], staged['stageSha256'])
        self.assertEqual(self.row('stage-intent'), self.original)
        self.assertIsNone(self.original_generation('promote-intent'))
        self.review.assert_any_call(RECOVER, environment=update.ENVIRONMENT)
        for component in update.release.ORDER:
            raw = self.cloud.services[service(component)]
            baseline = self.before[component]['revision']
            self.assertEqual(raw['status']['traffic'], [{'revisionName': baseline, 'percent': 100}])
            self.assertEqual(raw['status']['latestReadyRevisionName'], baseline)
        for operation in (self.retire, self.promote):
            with self.assertRaises(update.planner.DevError):
                operation(staged)
        self.assertEqual(self.cloud.writes(), writes)

    def test_retirement_is_closed_after_promotion_intent_or_live_drift(self):
        for state in ('promote-intent', 'traffic drift', 'candidate drift'):
            with self.subTest(state=state):
                self.restore()
                staged = self.recover()
                writes = deepcopy(self.cloud.writes())
                raw = self.cloud.services[service('app')]
                if state == 'promote-intent':
                    self.cloud.append(CANDIDATE + '/promote-intent.json', {'status': 'DEV_UPDATE_PROMOTE_STARTED'})
                elif state == 'traffic drift':
                    raw['status']['traffic'] = [{'revisionName': raw['status']['latestCreatedRevisionName'],
                                                  'percent': 100}]
                else:
                    raw['status']['latestCreatedRevisionName'] = service('app') + '-superseding'
                with self.assertRaises(update.planner.DevError):
                    self.retire(staged)
                self.assertIsNone(self.original_generation('rollback-verified'))
                self.assertEqual(self.cloud.writes(), writes)

    def test_changed_service_version_between_precheck_and_first_traffic_write_refuses(self):
        staged=self.recover()
        original=self.cloud.run
        coach_reads=0
        def race(*args):
            nonlocal coach_reads
            if args[:4]==('run','services','describe',service('coach')):
                coach_reads+=1
                if coach_reads==2:
                    self.cloud.services[service('coach')]['metadata']['resourceVersion']='concurrent-update'
            return original(*args)
        with patch.object(self.cloud,'run',side_effect=race),self.assertRaises(update.planner.DevError):
            self.promote(staged)
        self.assertGreaterEqual(coach_reads,2)
        self.assertFalse(any(cmd[2]=='update-traffic' for cmd in self.cloud.writes()))
