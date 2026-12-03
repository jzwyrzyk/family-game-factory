import {test} from 'node:test';import assert from 'node:assert/strict';
import {buildRecoveryArchive,validateRecoveryArchive} from '../src/storage/recovery-vault';
import {uploadCloudRecovery,readCloudRecovery,BACKUP_DOMAINS,type CloudRecoveryTransport} from '../src/storage/cloud-recovery';
import {ContinuityService,MemoryContinuityRepository} from '../server/storage/continuity';
import {RecoveryPoints} from '../server/storage/recovery-points';
const scope={family:'family1',profile:'player1'},local={origin:'https://family.example',audience:'family',owners:['player1']};
function setup(){const service=new ContinuityService(new MemoryContinuityRepository(),true);let allowed=true,writes=0,failAfter=0;const remote:CloudRecoveryTransport={status:async()=>({version:1,...scope,epoch:'current-epoch',guardian:allowed,profiles:['player1'],domains:allowed?[...BACKUP_DOMAINS]:[]}),lookup:id=>service.lookup(scope,scope,id),commit:async op=>{if(!allowed)throw Error('revoked');const receipt=await service.commit(scope,op);if(++writes===failAfter)throw Error('lost reply');return receipt;},read:(collection,id,version)=>{if(!allowed)throw Error('revoked');return service.read(scope,scope,collection,id,version);},changes:async()=>({through:'0',records:[],hasMore:false})};return {service,remote,deny:()=>{allowed=false;},fail:(at:number)=>{failAfter=at;},writes:()=>writes};}
test('cloud copy remains disabled without current guardian and every separate data-domain grant',async()=>{const t=setup(),archive=await buildRecoveryArchive(local,'Test',{progress:'synthetic',art:'original'});t.deny();await assert.rejects(uploadCloudRecovery(archive,t.remote),/approve/);assert.equal(t.writes(),0);});
test('lost cloud chunk acknowledgment resumes with receipt lookup and publishes one complete root',async()=>{const t=setup(),values={progress:'synthetic',art:'original bytes '.repeat(9000)},archive=await buildRecoveryArchive(local,'Test',values);t.fail(2);await assert.rejects(uploadCloudRecovery(archive,t.remote),/lost reply/);assert.equal(await t.service.read(scope,scope,'recovery-points',archive.manifest.id),null);await uploadCloudRecovery(archive,t.remote);const restored=await readCloudRecovery(archive.manifest.id,local,t.remote);assert.deepEqual(await validateRecoveryArchive(restored,local),values);const writes=t.writes();await uploadCloudRecovery(archive,t.remote);assert.equal(t.writes(),writes);t.deny();await assert.rejects(readCloudRecovery(archive.manifest.id,local,t.remote),/approve|revoked/);});
test('cloud archive version pin preserves original bytes after a later record version',async()=>{const t=setup(),archive=await buildRecoveryArchive(local,'Original',{progress:'exact original'});await uploadCloudRecovery(archive,t.remote);const root=await t.service.read(scope,scope,'recovery-points',archive.manifest.id);await t.service.commit(scope,{id:'later-root',scope,changes:[{collection:'recovery-points',id:archive.manifest.id,expectedVersion:1,value:{changed:true}}]});assert.equal((await readCloudRecovery(archive.manifest.id,local,t.remote)).manifest.checksum,archive.manifest.checksum);assert.equal(root?.version,1);});
test('scheduled cloud snapshot reopens complete original archive independently of upload pointers',async()=>{const t=setup(),archive=await buildRecoveryArchive(local,'Original',{progress:'synthetic',art:'exact image bytes'}),points=new RecoveryPoints(t.service);await points.prepare(scope,scope,'scheduled-copy',{'archive-00':JSON.stringify(archive)});const recovered=await readCloudRecovery('scheduled-copy',local,t.remote);assert.deepEqual(recovered,archive);});

test('fresh-device recovery rejects a removed owner before reading uploaded originals', async () => {
 const t = setup();
 const expanded = {...local, owners:['player1','player2']};
 const archive = await buildRecoveryArchive(expanded, 'Family copy', {progress:'two synthetic profiles'});
 const remote = {...t.remote, status:async () => ({...await t.remote.status(), profiles:expanded.owners})};
 await uploadCloudRecovery(archive, remote);
 const reads: string[] = [];
 const target = {read: async (collection:string,id:string,version?:number) => {
  reads.push(collection);
  return t.remote.read(collection,id,version);
 }};
 await assert.rejects(readCloudRecovery(archive.manifest.id,local,target), /outside/);
 assert.deepEqual(reads,['recovery-points']);
 reads.length=0;
 await assert.rejects(readCloudRecovery(archive.manifest.id,expanded,{...target,status:t.remote.status}),/outside/);
 assert.deepEqual(reads,['recovery-points'],'a stale browser roster cannot grant access');
 assert.deepEqual(await readCloudRecovery(archive.manifest.id,expanded,target),archive);
 const points = new RecoveryPoints(t.service);
 await points.prepare(scope,scope,'scheduled-family-copy',{'archive-00':JSON.stringify(archive)});
 await assert.rejects(readCloudRecovery('scheduled-family-copy',local,target), /outside/);
});

test('an unexpected record version cannot supply cloud recovery bytes', async () => {
 const t = setup(), archive = await buildRecoveryArchive(local,'Original',{progress:'retained'});
 await uploadCloudRecovery(archive,t.remote);
 const target = {read: async (collection:string,id:string,version?:number) => {
  const record = await t.remote.read(collection,id,version);
  return record && collection==='recovery-chunks' ? {...record,version:2} : record;
 }};
 await assert.rejects(readCloudRecovery(archive.manifest.id,local,target), /unavailable/);
});

test('a parent or profile change during receipt lookup stops the next cloud write',async()=>{
 const t=setup(),point=await buildRecoveryArchive(local,'Checked upload',{progress:'exact words'});
 let current=true;
 const transport={...t.remote,lookup:async(id:string)=>{const receipt=await t.remote.lookup(id);current=false;return receipt;}};
 await assert.rejects(uploadCloudRecovery(point,transport,()=>{if(!current)throw Error('PARENT_ACCESS_CHANGED');}),/PARENT_ACCESS_CHANGED/);
 assert.equal(t.writes(),0);
 assert.equal(await t.service.read(scope,scope,'recovery-points',point.manifest.id),null);
});
