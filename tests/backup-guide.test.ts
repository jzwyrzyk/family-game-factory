import assert from 'node:assert/strict';
import {test} from 'node:test';
import {backupGuide} from '../src/storage/backup-guide';
import type {CompleteBackup} from '../src/storage/complete-backup';
import {buildRecoveryArchive} from '../src/storage/recovery-format';

const at='2026-11-29T12:00:00.000Z',scope={origin:'https://synthetic.jems.example',audience:'family',owners:['player1']};
const progress=()=>({profiles:[{id:'player1',name:'Synthetic explorer',grade:2}],feedback:[],
 factoryWorkspace:{projects:[{id:'legacy',owner:'player1',title:'Older local game'}],revisions:[]},
 factoryStudio:{sessions:[],conversationChapters:[]},factoryCreation:{projects:[],revisions:[],drafts:[]},
 factoryProblemSolving:{episodes:[],drafts:[]},factoryRewards:{data:{profiles:[]}},factoryPals:{data:{profiles:[]}}});
test('complete copy guide inventories prepared libraries and original art without changing a byte of the archive',async()=>{
 const data=progress(),snapshot={progress:data,art:[{owner:'player1',bundle:{schema:'jems.art-bundle.v1',exportedAt:at,drawings:[{id:'picture-one',name:'My exact picture',mime:'image/png',sha256:'a'.repeat(64),createdAt:at,data:'ZXhhY3Qgb3JpZ2luYWw='}],rigs:[],drafts:[]}}],
  native:[{owner:'player1',workspace:{projects:[{id:'prepared',owner:'player1',title:'Prepared game'}],revisions:[{id:'v1',projectId:'prepared'}],plays:[]}}],
  notebooks:[{owner:'player1',notebook:{sessions:[{id:'conversation',owner:'player1',title:'Saved original words',messages:[{text:'My original idea'}]}],conversationChapters:[]}}],
  creations:[{owner:'player1',workspace:{projects:[{id:'scene',owner:'player1',title:'Prepared scene'}],revisions:[],drafts:[{id:'draft',projectId:'scene'}],attempts:[]}}]} as unknown as CompleteBackup;
 const archive=await buildRecoveryArchive(scope,'Synthetic original copy',{progress:JSON.stringify(data),art:JSON.stringify(snapshot.art)},'synthetic-copy',at);
 const before=JSON.stringify({snapshot,archive}),guide=backupGuide(data,{origin:scope.origin,audience:'family',createdAt:at,complete:snapshot,point:archive.manifest});
 assert.match(guide,/Native saved games: 1; saved versions: 1/);assert.match(guide,/Coding scenes: 1; saved versions: 0; drafts: 1/);
 assert.match(guide,/Prepared game/);assert.doesNotMatch(guide,/Older local game/);assert.match(guide,/Saved original words/);
 assert.match(guide,/Picture: My exact picture/);assert.ok(guide.includes('a'.repeat(64)));assert.ok(guide.includes(archive.manifest.checksum));
 assert.doesNotMatch(guide,/ZXhhY3Qgb3JpZ2luYWw=/,'the readable guide points to exact bytes in JSON without re-encoding them');
 assert.match(guide,/Online account records/);assert.match(guide,/another browser, device/);assert.match(guide,/guide cannot restore/);
 assert.equal(JSON.stringify({snapshot,archive}),before);
});
test('progress-only and damaged-domain guides identify omissions and unknown counts explicitly',()=>{
 const data:any=progress();delete data.factoryStudio;data.factoryStudioRecoveryRaw='preserved damaged original';delete data.factoryRewards;data.factoryRewardsRecovery={raw:{unreadable:true}};
 const guide=backupGuide(data,{...scope,createdAt:at});
 assert.match(guide,/progress-only copy/);assert.match(guide,/does not include the separate original artwork/);
 assert.match(guide,/Some records need recovery/);assert.match(guide,/Notebooks: unavailable/);assert.match(guide,/conversation chapters: unavailable/);
 assert.match(guide,/Gem receipts: unavailable/);assert.doesNotMatch(guide,/Gem receipts: 0/);assert.match(guide,/factoryStudioRecoveryRaw/);
 assert.match(guide,/Problem-solving episodes: 0/);assert.match(guide,/Family beta does not accept recovery-file uploads/);
});
test('profile recovery without parseable profiles never invents an empty family',()=>{
 const guide=backupGuide({factoryStateRecoveryRaw:'original damaged bytes'},{...scope,createdAt:at});
 assert.match(guide,/Players in this copy: unavailable/);assert.doesNotMatch(guide,/Players in this copy: 0/);
});
