import base64
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import io
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

import dev_fixed_build as build
import dev_fixed_build_proof as proof
import dev_fixed_build_transport as tx

NOW = datetime(2026, 12, 3, 18, 0, 0, tzinfo=timezone.utc)
SHA = 'a' * 40
PIN = 'b' * 40
DIGEST = 'c' * 64
RUN = '212'
REQUEST = {'run':RUN,'source':SHA,'candidate':'d'*40,'planRun':'211','planSha256':DIGEST}
VALUE = {'version':1, 'controllerSource':SHA,'operatorSource':SHA,'candidate':'d'*40,'planRunId':'211',
         'submitRunId':RUN,'planSha256':DIGEST,
         'artifacts':{'ci':{'id':'401','runId':'201','size':200,'sha256':'1'*64},
                      'plan':{'id':'402','runId':'211','size':300,'sha256':'2'*64}}}
EXEC = tx.JOB + '-ks9c7'
ERROR = build.images.planner.foundation.DevError


def b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip('=')


def zipbytes(data):
    out = io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for name,row in data:
            z.writestr(name,row)
    return out.getvalue()


class FixedPackageTests(unittest.TestCase):
    def test_executor_imports_from_packaged_files(self):
        import dev_fixed_build_package as package

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in package.FILES:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(package.ROOT / name, path)
            subprocess.run([sys.executable, '-I', '-B', '-c',
                            "import sys; sys.path.insert(0,sys.argv[1]); import dev_fixed_build",
                            str(root / 'scripts/ops')], cwd=root, check=True)


class ForwardControllerTests(unittest.TestCase):
    def setUp(self):
        import test_dev_feedback_qualification as fixture
        self.g, self.f = fixture.g, fixture.f
        self.candidate = self.f.FORWARD_PROVIDER_CHECKPOINT[0]
        self.base, self.baseline, self.signer, self.controller, self.sync, self.final = (
            fixture.ident('fixed-306-example-'+name) for name in ('base','baseline','signer','controller','sync','final'))
        self.api = Mock()
        self.parents = {self.baseline: [self.f.FIXED_PREVIOUS], self.signer: [self.baseline],
                        self.controller: [self.signer], self.sync: [self.controller, self.base], self.final: [self.base, self.sync]}
        tree = fixture.ident('original baseline tree')
        self.enterContext(patch.object(self.f, 'FIXED_CHECKPOINT', (self.baseline,tree)))
        self.enterContext(patch.object(self.g, '_commit_parents', side_effect=lambda api, sha: self.parents[sha]))
        self.enterContext(patch.object(self.g.ci_evidence, 'commit', side_effect=lambda api, sha: {
            'tree':{'sha':tree if sha == self.baseline else fixture.ident('sealed controller tree')}}))
        self.pr = {'head':{'sha':self.sync}, 'base':{'sha':self.base}, 'merge_commit_sha':self.final}
        self.previous = {'head':{'sha':self.f.FIXED_PROVIDER_HEAD}, 'merge_commit_sha':self.base}
        self.enterContext(patch.object(self.g, '_repair_pr', side_effect=lambda api, number, branch:
                                      self.pr if number == 306 else self.previous))
        self.api.pages.return_value = [{'number':306,'merge_commit_sha':self.final}]
        self.provider = self.enterContext(patch.object(self.f,'forward_provider_controller',return_value=True))
        self.blobs = {}
        def file(data):
            data = data.encode()
            sha = hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
            self.blobs[sha] = {'sha':sha,'encoding':'base64','content':base64.b64encode(data).decode()}
            return ('100644','blob',sha)
        self.api.request.side_effect = lambda route: self.blobs[route.rsplit('/',1)[-1]]
        f = self.f
        before = {f.MODULE:file('test\nFIXED_CHECKPOINT = None\n'), f.FIXED_CALLER:file('uses: app@'+f.FIXED_OLD_SIGNER+'\n'),
                  f.FIXED_PIN:file(f.FIXED_OLD_SIGNER+'\n')}
        signed = {**before, f.MODULE:file('test\nFIXED_CHECKPOINT = '+repr(f.FIXED_CHECKPOINT)+'\n')}
        pinned = {**signed, f.FIXED_CALLER:file('uses: app@'+self.signer+'\n'), f.FIXED_PIN:file(self.signer+'\n')}
        self.files = {self.baseline:before,self.signer:signed,self.controller:pinned}
        self.enterContext(patch.object(self.g, '_files', side_effect=lambda api,sha: self.files[sha]))

    def admit(self):
        return self.f.fixed_build_controller(self.g,self.api,self.candidate,self.final)

    def test_exact_original_pair_required_before_fixed_witness(self):
        self.assertEqual(self.admit(),self.controller)
        self.provider.assert_called_once_with(self.g,self.api,self.candidate,self.base)
        for changes in ({'head':{'sha':self.signer}}, {'base':{'sha':self.final}}):
            with self.subTest(changes=changes), patch.dict(self.pr,changes), self.assertRaises(self.g.GitHubError):
                self.admit()
        self.provider.return_value = False
        with self.assertRaises(self.g.GitHubError):
            self.admit()

    def test_substituted_signer_caller_tree_or_secondary_pr_stops(self):
        for sha, path in ((self.signer, self.f.MODULE),(self.controller,self.f.FIXED_CALLER),
                          (self.controller,self.f.FIXED_PIN),(self.controller,'unreviewed.py')):
            with self.subTest(path=path), patch.dict(self.files[sha],{path:('100644','blob','e'*40)}):
                with self.assertRaises(self.g.GitHubError):
                    self.admit()
        with patch.dict(self.parents,{self.sync:[self.base,self.controller]}), self.assertRaises(self.g.GitHubError):
            self.admit()
        self.api.pages.return_value += [{'number':311,'merge_commit_sha':self.final}]
        with self.assertRaises(self.g.GitHubError):
            self.admit()

    def test_static_hold_checks_the_reviewed_fixed_merge_before_the_older_runtime_seal(self):
        f, g = self.f, self.g
        current = {**self.files[self.controller], f.FORWARD_NATIVE: ('100644', 'blob', f.FORWARD_NATIVE_BLOB)}
        records = {f.FORWARD_PR: {'merge_commit_sha': self.candidate}, 305: self.previous, 306: self.pr}
        self.provider.side_effect = lambda g, api, candidate, source: source == self.base
        with patch.object(f, 'matching_release', return_value=None), patch.object(f, 'runtime_history_controller') as history, \
             patch.object(g, '_repair_pr', side_effect=lambda api, n, branch: records[n]):
            self.assertTrue(f.static_hold(g, self.api, self.final, self.parents[self.final], current))
            with patch.dict(self.parents, {self.sync: [self.base, self.controller]}), self.assertRaises(g.GitHubError):
                f.static_hold(g, self.api, self.final, self.parents[self.final], current)
            history.assert_not_called()

    def test_provider_read_on_fixed_merge_requires_unchanged_305_operator_and_private_pins(self):
        import dev_runtime_images as images

        self.provider.side_effect = lambda g, api, candidate, source: source == self.base
        original = {path: ('100644', 'blob', SHA) for path in images.PROVIDER_OPERATOR_PATHS}
        self.files[self.f.FIXED_PROVIDER_HEAD] = original
        current = {**self.files[self.controller], **original}
        self.assertTrue(images.provider_controller_matches(self.api, self.candidate, self.final, current))
        for path in original:
            for entry in (('100644', 'blob', PIN), ('100755', 'blob', SHA), None):
                with self.subTest(path=path, entry=entry), patch.dict(current, {path: entry}):
                    self.assertFalse(images.provider_controller_matches(self.api, self.candidate, self.final, current))
        with patch.dict(self.parents, {self.baseline: [self.signer]}), self.assertRaises(self.g.GitHubError):
            images.provider_controller_matches(self.api, self.candidate, self.final, current)
        self.assertFalse(images.provider_controller_matches(self.api, self.candidate, self.sync, current))
        self.assertFalse(images.provider_controller_matches(self.api, PIN, self.final, current))

    def test_unregistered_and_foreign_candidate_do_not_read(self):
        with patch.object(self.f,'FIXED_CHECKPOINT',None):
            self.assertIsNone(self.admit())
        self.assertIsNone(self.f.fixed_build_controller(self.g,self.api,'a'*40,self.final))
        self.api.pages.assert_not_called()


class ProofTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.key = Path(cls.tmp.name)/'key'
        subprocess.run(['openssl','genpkey','-algorithm','RSA','-pkeyopt','rsa_keygen_bits:2048','-out',str(cls.key)],
                       stderr=subprocess.DEVNULL,check=True)
        modulus = subprocess.check_output(['openssl','rsa','-in',str(cls.key),'-modulus','-noout']).decode().split('=')[1]
        cls.jwks = {'keys':[{'alg':'RS256','use':'sig','kty':'RSA','kid':'native','e':'AQAB',
                             'n':b64(bytes.fromhex(modulus))}]}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def signed(self, **changes):
        repo = build.planner.REPOSITORY
        statement = {'version':1,'release':deepcopy(VALUE),'reviewerId':356692244,'environment':build.ENV,
                     'policySha256':DIGEST,'ciTree':SHA,'created':(NOW-timedelta(seconds=60)).isoformat(),
                     'reviewBy':(NOW+timedelta(seconds=3540)).isoformat(),'ciStarted':NOW.isoformat(),
                     'ciCompleted':NOW.isoformat()}
        epoch = int(NOW.timestamp())
        claims = {'iss':proof.ISSUER,'aud':proof.audience(statement),'sub':f'repo:{repo}:ref:refs/heads/main',
                  'repository':repo,'repository_id':'1458033181','repository_owner_id':'356692244',
                  'repository_visibility':'public','ref':'refs/heads/main','ref_type':'branch','event_name':'workflow_dispatch',
                  'run_id':RUN,'run_attempt':'1','runner_environment':'github-hosted','actor':build.BOT['login'],
                  'actor_id':str(build.BOT['id']),'sha':SHA,'workflow_sha':SHA,
                  'workflow_ref':f'{repo}/{proof.CALLER}@refs/heads/main','job_workflow_ref':f'{repo}/{proof.WITNESS}@{PIN}',
                  'job_workflow_sha':PIN,'iat':epoch-1,'nbf':epoch-3,'exp':epoch+300,**changes}
        parts = [b64(json.dumps({'kid':'native','alg':'RS256','typ':'JWT'}).encode()), b64(json.dumps(claims).encode())]
        sig = subprocess.check_output(['openssl','dgst','-sha256','-sign',str(self.key)],input='.'.join(parts).encode())
        return {'statement':statement,'signature':[*parts,b64(sig)]}

    def test_independent_signed_exact_request(self):
        item = self.signed()
        self.assertEqual(proof.verify(item, VALUE, PIN, NOW, self.jwks),item['statement'])

    def test_native_identity_time_and_replay(self):
        for change in ({'job_workflow_sha':SHA},{'job_workflow_ref':f'{proof.WITNESS}@main'},
                       {'workflow_sha':PIN},{'actor_id':'356692244'}, {'run_attempt':'2'},
                       {'run_id':'213'},{'environment':'jems-dev-runtime-images'},{'iat':int(NOW.timestamp())-301},
                       {'aud':'https://iam.googleapis.com/'},{'iss':'https://another.example'},{'runner_environment':'self-hosted'}):
            with self.subTest(change=change), self.assertRaises(ERROR):
                proof.verify(self.signed(**change), VALUE, PIN, NOW, self.jwks)

    def test_mutated_bytes_wrong_artifact_or_forged_signature(self):
        packet = self.signed()
        packet['statement']['release']['artifacts']['ci']['id'] = '801'
        with self.assertRaises(ERROR): proof.verify(packet, packet['statement']['release'], PIN, NOW, self.jwks)
        packet = self.signed()
        packet['signature'][2] = b64(b'X'*256)
        with self.assertRaises(ERROR): proof.verify(packet,VALUE,PIN,NOW,self.jwks)


class TransportTests(unittest.TestCase):
    def test_only_expected_single_regular_file(self):
        data = zipbytes([('dev-image-plan.json',b'{}')])
        self.assertEqual(tx.plan_document(data),b'{}')
        for archive in (zipbytes([('../dev-image-plan.json',b'{}')]),zipbytes([('dev-image-plan.json',b'{}'),('extra',b'{}')])):
            with self.assertRaises(ERROR): tx.plan_document(archive)

    def test_multiple_live_minutes_fail_closed(self):
        store = Mock()
        def meta(slot):
            for n in range(2):
                when = NOW - timedelta(minutes=n)
                if slot == tx.slot(when):
                    return {'timeCreated':when.isoformat(),'name':slot}
        store.metadata.side_effect = meta
        with self.assertRaisesRegex(ERROR,'EXACTLY_ONE'): tx.current_request(store,NOW)

    def test_only_empty_job_invocation_and_create_only_inputs(self):
        store = Mock()
        def create(name,raw,kind): return {'name':name,'generation':'981','timeCreated':NOW.isoformat()}
        store.create.side_effect = create
        store.call.return_value=json.dumps({'metadata':{'name':tx.RESOURCE+'/executions/'+EXEC}}).encode()
        expected = build.submit_request(store,VALUE,{'ci':b'ci','plan':b'plan'}, {'statement':{}},clock=lambda:NOW)
        self.assertEqual(expected,{'execution':EXEC,'requestGeneration':'981'})
        self.assertEqual(store.call.call_args.kwargs,{'data':b'{}'})
        self.assertEqual([c.args[0] for c in store.create.call_args_list],
                         [f'build-job-inputs/{RUN}/witness.json',build.input_key(RUN,'plan'),
                          build.input_key(RUN,'ci'),tx.slot(NOW)])
        for bad in ('projects/another/jobs/'+tx.JOB+'/executions/'+EXEC,tx.RESOURCE+'/executions/unrelated'):
            store.call.return_value=json.dumps({'metadata':{'name':bad}}).encode()
            with self.assertRaisesRegex(ERROR,'EXECUTION_ID'):build.submit_request(store,VALUE,{'ci':b'','plan':b''},{},clock=lambda:NOW)

    def test_failed_or_ambiguous_invocation_never_replayed(self):
        store=Mock()
        store.create.return_value={'generation':'891','timeCreated':NOW.isoformat()}
        store.call.side_effect=TimeoutError
        with self.assertRaises(TimeoutError):build.submit_request(store,VALUE,{'ci':b'','plan':b''},{},clock=lambda:NOW)
        self.assertEqual(store.call.call_count,1)

    def test_current_run_rejects_closed_mismatched_approvers_or_rerun(self):
        run={'id':int(RUN),'path':build.images.WORKFLOW_PATH,'event':'workflow_dispatch','run_attempt':1,
             'head_branch':'main','head_sha':SHA,'status':'in_progress','actor':build.BOT,'triggering_actor':build.BOT,
             'repository':{'id':1458033181},'head_repository':{'id':1458033181},
             'display_title':f"DEV images build {REQUEST['candidate']} on {SHA} with plan {DIGEST}"}
        build.verify_run(lambda path:run,REQUEST)
        for changed in ({'status':'completed'},{'triggering_actor':{'id':1}}, {'run_attempt':2},{'head_sha':PIN}):
            with self.assertRaises(ERROR):build.verify_run(lambda path:{**run,**changed},REQUEST)

    def test_immutable_results_all_five_images(self):
        expected={'execution':EXEC,'requestGeneration':'981'}
        rows={}
        for index,(group,components) in enumerate(build.images.GROUPS.items(),1):
            images={}
            for component in components:
                registry='jems-dev-sandbox' if component=='sandbox' else 'jems-dev-images'
                images[component]=f'us-east5-docker.pkg.dev/jems-jzw-dev/{registry}/{component}@sha256:'+DIGEST
            rows[group]={'buildId':f'00000000-0000-0000-0000-{index:012d}','receiptGeneration':str(index),'images':images}
        result={'status':'DEV_FIXED_IMAGES_VERIFIED','controllerSource':PIN,'operatorSource':SHA,'candidate':REQUEST['candidate'],
                'submitRunId':RUN,'planRunId':'211','planSha256':DIGEST,**expected,'builds':rows}
        build.verify_result(result,REQUEST,PIN,expected)
        del rows['services']['images']['sandbox']
        with self.assertRaisesRegex(ERROR,'IMAGES'):build.verify_result(result,REQUEST,PIN,expected)

    def test_witness_and_invoker_have_distinct_immutable_identities(self):
        root=build.images.ROOT
        workflow=(root/build.images.WORKFLOW_PATH).read_text()
        pin=build.witness_pin()
        self.assertIn('uses: '+build.planner.REPOSITORY+'/'+proof.WITNESS+'@'+pin,workflow)
        native=(root/proof.WITNESS).read_text()
        self.assertNotIn('google-github-actions/auth',native)
        self.assertNotIn('environment:',native)
        self.assertIn('github.ref_protected',native)
        self.assertIn('ref: ${{ steps.identity.outputs.sha }}',native)
        self.assertIn('DEV fixed build route is held.',workflow)
        self.assertLess(workflow.index('Check the installed DEV build route'),workflow.index('Authenticate the fixed DEV job invoker'))

    def test_completed_valid_request_allows_successor_in_following_minute(self):
        store=Mock()
        previous=tx.slot(NOW-timedelta(minutes=1))
        current=tx.slot(NOW)
        rows={previous:{'name':previous,'timeCreated':(NOW-timedelta(minutes=1)).isoformat()},
              current:{'name':current,'timeCreated':NOW.isoformat()}}
        store.metadata.side_effect=rows.get
        self.assertEqual(tx.current_request(store,NOW,lambda item:item['name']==previous),rows[current])

    def test_prepared_source_is_alpha_numeric_and_no_override_is_allowed(self):
        for value in ('HOLD','','main',SHA+' ','A'*40):
            with self.assertRaises(ERROR):build.pinned_source({build.SOURCE:value})
        self.assertEqual(build.pinned_source({build.SOURCE:SHA}),SHA)

    def test_witness_expiring_during_live_reads_stops_before_intent(self):
        row={'name':tx.slot(NOW),'generation':'12'}
        store=Mock()
        store.metadata.return_value={'generation':'13'}
        store.contents.return_value=b'{"statement":{},"signature":[]}'
        with patch.object(build,'pinned_request',return_value=(row,VALUE)), \
             patch.object(build,'witness_pin',return_value=PIN), patch.object(proof,'issuer_keys',return_value={}), \
             patch.object(proof,'verify',side_effect=[{},ERROR('FIXED_BUILD_WITNESS_EXPIRED')]) as certify, \
             patch.object(tx.PublicReads,'current_main') as main, patch.object(build,'verify_run') as live_run, \
             patch.object(tx,'git') as fetch, patch.object(build.images,'submit') as submit:
            with self.assertRaisesRegex(ERROR,'EXPIRED'):
                build.execute(Mock(),store,Path('/unused'),SHA,EXEC)
            self.assertEqual(certify.call_count,2)
            main.assert_called_once_with(SHA)
            live_run.assert_called_once()
            fetch.assert_not_called()
            submit.assert_not_called()
