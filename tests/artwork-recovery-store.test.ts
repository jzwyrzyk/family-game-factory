import test from 'node:test';
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {GcsArtworkRecoveryStore,configuredArtworkRecovery} from '../server/storage/artwork-recovery-store';
import type {ArtworkRecoveryReceipt,ArtworkRemovalCheckpoint} from '../server/storage/artwork-recovery';
import {sha} from './artwork-copy-fixture';

function storageDouble(){
 const files=new Map<string,{generation:number;versions:Map<number,Buffer>}>();let reads=0;
 const client:any={bucket:(bucket:string)=>({file:(path:string,options?:{generation?:number|string})=>{
  const key=bucket+'/'+path;return {
   async getMetadata(){const row=files.get(key);if(!row)throw Object.assign(Error('NOT_FOUND'),{code:404});return [{generation:String(row.generation)}];},
   async save(data:Buffer|string,opts:any){const old=files.get(key),expected=opts?.preconditionOpts?.ifGenerationMatch;if(expected!==undefined&&Number(expected)!==(old?.generation??0))throw Object.assign(Error('PRECONDITION'),{code:412});const row=old??{generation:0,versions:new Map<number,Buffer>()};row.generation++;row.versions.set(row.generation,Buffer.from(data));files.set(key,row);},
   async download(range?:{start?:number;end?:number}){reads++;const row=files.get(key),bytes=row?.versions.get(Number(options?.generation??row?.generation));if(!bytes)throw Object.assign(Error('NOT_FOUND'),{code:404});return [Buffer.from(bytes.subarray(range?.start??0,range?.end===undefined?undefined:range.end+1))];},
  };
 }})};return {client,files,reads:()=>reads};
}
function receipt(family:string,n:number):ArtworkRecoveryReceipt {const bytes=Buffer.from('synthetic recovery '+n);return {schema:'jems.artwork-independent-receipt.v1',family,createdAt:Date.now(),ref:{storage:'private-artifact-v1',sha256:sha(bytes),bytes:bytes.length},headFingerprint:sha('heads '+n),profiles:1,snapshots:1,objects:1,bytes:bytes.length};}
function removals(family:string):ArtworkRemovalCheckpoint{return {schema:'jems.artwork-removal-checkpoint.v1',family,updatedAt:1,erasureVersion:0,profiles:[{profile:'11111111-1111-4111-8111-111111111111',tombstones:[]}]};}

test('the configured independent adapter uses a separate bucket and actual fresh reads, not the writer cache',async()=>{
 const fake=storageDouble(),family=randomUUID();assert.throws(()=>configuredArtworkRecovery({primaryArtifactBucket:'same-bucket',recoveryBucket:'same-bucket',environment:'test'},fake.client),/ARTWORK_INDEPENDENT_BUCKET_REQUIRED/);
 const configured=configuredArtworkRecovery({primaryArtifactBucket:'live-bucket',recoveryBucket:'independent-bucket',environment:'test'},fake.client),store=configured.forFamily(family),bytes=Buffer.from('exact synthetic art'),ref=await store.put(bytes,{verifyStored:true});assert.ok(fake.reads()>0);assert.deepEqual(await store.get(ref),bytes);
 const path='independent-bucket/factory/artwork-recovery-'+family+'/sha256/'+ref.sha256;fake.files.delete(path);await assert.rejects(store.get(ref),/NOT_FOUND/,'A process-cached value cannot masquerade as an independent readback.');
 await configured.journal.initialize(family);await configured.journal.erase(family);await assert.rejects(configured.journal.initialize(family),/ARTWORK_ERASED/);assert.equal((await configured.journal.current(family)).erased,true);
});
test('independent discovery survives source loss, concurrent index updates and a fresh adapter instance',async()=>{
 const fake=storageDouble(),family=randomUUID(),a=new GcsArtworkRecoveryStore('independent-bucket',family,fake.client),b=new GcsArtworkRecoveryStore('independent-bucket',family,fake.client),points=[receipt(family,1),receipt(family,2),receipt(family,3)];
 await Promise.all(points.map((point,index)=>(index%2?a:b).publishRecovery(point,removals(family))));const recovered=new GcsArtworkRecoveryStore('independent-bucket',family,fake.client),page=await recovered.recoveries(family);assert.equal(page.total,3);assert.deepEqual(new Set(page.points.map(p=>p.ref.sha256)),new Set(points.map(p=>p.ref.sha256)));
 await recovered.publishRecovery(points[0],removals(family));assert.equal((await recovered.recoveries(family)).total,3);await assert.rejects(recovered.recovery(randomUUID(),points[0].ref.sha256),/ARTWORK_RECOVERY_SCOPE_DENIED/);
 await assert.rejects(recovered.publishRecovery({...points[0],createdAt:points[0].createdAt+1},removals(family)),/ARTWORK_RECOVERY_INDEX_UNCONFIRMED/);
});
