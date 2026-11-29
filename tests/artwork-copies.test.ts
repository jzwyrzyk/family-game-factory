import test from 'node:test';
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {artFixture,manifest,png,sha} from './artwork-copy-fixture';
import {ArtworkCopies,artworkRoot,artworkProfilePath,assertCompatibleArtwork,expireArtworkUpload,exportArtworkPage,reconcileArtworkUploads} from '../server/beta/artwork-copies';
import {ARTWORK_RATE_LIMITS} from '../server/beta/artwork-budget';
import {continuityRequest,storageConsent} from '../server/beta/continuity';
import {fixtureKey} from './beta-fixture';

test('publishes a receipt only after exact original and complete source admission; retries do not duplicate',async()=>{
 const x=await artFixture(),start=await x.begin();await assert.rejects(x.call('commit',{operation:start.op,epoch:start.epoch}),/ARTWORK_INCOMPLETE/);
 const first:any=await x.finish(start),again=await x.call('commit',{operation:start.op,epoch:start.epoch});assert.deepEqual(again,first);assert.equal(first.objects,1);assert.equal(first.fingerprint.length,64);assert.equal((await x.status()).latest?.operation,start.op);
 const lookup:any=await x.call('lookup',{operation:start.op,epoch:start.epoch});assert.equal(lookup.state,'committed');assert.deepEqual(lookup.receipt,first);
 const copy:any=await x.call('read',{snapshot:start.op});assert.equal(copy.manifest.drawings[0].sha256,sha(png()));const part:any=await x.call('read-chunk',{snapshot:start.op,sha256:sha(png()),index:0});assert.deepEqual(Buffer.from(part.data,'base64'),png());
 const ledger=await x.d.db.run(tx=>tx.get<any>(artworkRoot(x.a.id)+'/metadata/ledger'));assert.equal(ledger.snapshots,1);assert.equal(ledger.bytes,png().length);assert.equal(ledger.reservedBytes,0);
});
test('external PNG approval is still exact; a native label cannot make an unapproved import eligible',async()=>{
 const x=await artFixture(),bytes=png(false),start=await x.begin(manifest(bytes));await x.call('chunk',{operation:start.op,epoch:start.epoch,sha256:sha(bytes),index:0,data:bytes.toString('base64')});await assert.rejects(x.call('verify',{operation:start.op,epoch:start.epoch,sha256:sha(bytes)}),/ART_REVIEW_REQUIRED/);
 await x.d.withFamily(x.a.id,async(tx,f)=>{f.approvedArt=[sha(bytes)];tx.set(x.d.path(f.id),f);});await x.call('verify',{operation:start.op,epoch:start.epoch,sha256:sha(bytes)});await x.call('commit',{operation:start.op,epoch:start.epoch});
 const fake=manifest(bytes);fake.sketchDrafts=[{schema:'jems.sketch-draft.v1',id:randomUUID(),revision:1,name:'forged',category:'other',sha256:sha(bytes),bytes:bytes.length,createdAt:'2026-11-29T00:00:00Z',updatedAt:'2026-11-29T00:00:00Z'}];const next=await x.begin(fake,start.op);await assert.rejects(x.call('verify',{operation:next.op,epoch:next.epoch,sha256:sha(bytes)}),/ARTWORK_SOURCE_REJECTED/);await assert.rejects(x.call('commit',{operation:next.op,epoch:next.epoch}),/ARTWORK_SOURCE_REJECTED/);
 await assert.rejects(continuityRequest(x.d,x.a.id,x.cookies,fixtureKey,'/v1/storage/commit',{profile:x.profile,operation:{id:'bypass',scope:{family:x.a.id,profile:x.profile},changes:[{id:'x',collection:'artwork',expectedVersion:0,value:{native:true,data:bytes.toString('base64')}}]}}),/ARTWORK_VALIDATED_ROUTE_REQUIRED/);
});
test('conflicting devices preserve heads and immutable identities cannot be rebound after omission',async()=>{
 const x=await artFixture(),base=await x.begin();await x.finish(base);const a=structuredClone(base.m);a.drawings[0].name='First label';const b=structuredClone(base.m);b.drawings[0].name='Second label';
 const one=await x.begin(a,base.op),two=await x.begin(b,base.op);await x.finish(one);const receipt:any=await x.finish(two);assert.equal(receipt.branched,true);assert.deepEqual(new Set(receipt.heads),new Set([one.op,two.op]));
 const reused=structuredClone(base.m);reused.drawings[0].sha256='b'.repeat(64);await assert.rejects(x.begin(reused,base.op,one.op),/ARTWORK_OPERATION_REUSED/);
 const empty={...base.m,drawings:[]};const omitted=await x.begin(empty,one.op);await x.call('commit',{operation:omitted.op,epoch:omitted.epoch});const altered=manifest(png(true,true),base.m.drawings[0].id),conflict=await x.begin(altered,omitted.op);await assert.rejects(x.finish(conflict,png(true,true)),/ARTWORK_IMMUTABLE_CONFLICT/);
});
for(const reason of ['discarded','kept'] as const)test('a '+reason+' draft identity cannot publish a higher revision; a fresh branch retains the exact work',async()=>{
 const x=await artFixture(),m=manifest(),image=m.drawings[0],draftId=randomUUID();
 m.sketchDrafts=[{schema:'jems.sketch-draft.v1',id:draftId,revision:1,name:'Unfinished idea',category:'other',sha256:image.sha256,bytes:image.bytes,createdAt:image.createdAt,updatedAt:image.createdAt}];
 const first=await x.begin(m);await x.finish(first);
 const concurrent=structuredClone(m);concurrent.sketchDrafts[0].revision=3;
 const staged=await x.begin(concurrent,first.op);await x.call('verify',{operation:staged.op,epoch:staged.epoch,sha256:image.sha256});
 const removed=structuredClone(m);removed.sketchDrafts=[];removed.sketchTombstones=[{schema:'jems.sketch-tombstone.v1',id:draftId,revision:2,deletedAt:'2026-11-29T01:00:00Z',reason,...(reason==='kept'?{keptDrawingId:image.id}:{})}];
 const deletion=await x.begin(removed,first.op);await x.finish(deletion);
 const p=artworkProfilePath(x.a.id,x.profile);
 await assert.rejects(x.call('commit',{operation:staged.op,epoch:staged.epoch}),/ARTWORK_DRAFT_REMOVED/);
 await assert.rejects(x.call('commit',{operation:staged.op,epoch:staged.epoch}),/ARTWORK_DRAFT_REMOVED/);
 assert.equal(await x.d.db.run(tx=>tx.get(p+'/snapshots/'+staged.op)),undefined,'A late commit cannot publish a receipt for the removed identity.');
 assert.equal((await x.status()).latest?.operation,deletion.op);
 const lookup=await x.call('lookup',{operation:staged.op,epoch:staged.epoch}) as any;assert.equal(lookup.state,'pending');assert.equal(lookup.receipt,null);
 assert.throws(()=>assertCompatibleArtwork(removed,concurrent),/ARTWORK_DRAFT_REMOVED/);
 await x.call('cancel',{operation:staged.op});
 const branch=structuredClone(concurrent);branch.sketchDrafts[0].id=randomUUID();branch.sketchTombstones=removed.sketchTombstones;
 assert.doesNotThrow(()=>assertCompatibleArtwork(removed,branch));
 const preserved=await x.begin(branch,deletion.op);await x.finish(preserved);
 const copy=await x.call('read',{snapshot:preserved.op}) as any;
 assert.deepEqual(copy.manifest.sketchDrafts,[branch.sketchDrafts[0]],'The newer work survives under a fresh identity without changing its exact bytes.');
 assert.deepEqual(copy.currentTombstones,removed.sketchTombstones);
 const bytes=await x.call('read-chunk',{snapshot:preserved.op,sha256:image.sha256,index:0}) as any;assert.deepEqual(Buffer.from(bytes.data,'base64'),png());
});
test('one incoming copy cannot publish both a removal and a higher revision of the same draft identity',async()=>{
 const x=await artFixture(),m=manifest(),image=m.drawings[0],id=randomUUID();
 m.sketchDrafts=[{schema:'jems.sketch-draft.v1',id,revision:3,name:'Conflicting idea',category:'other',sha256:image.sha256,bytes:image.bytes,createdAt:image.createdAt,updatedAt:image.createdAt}];
 m.sketchTombstones=[{schema:'jems.sketch-tombstone.v1',id,revision:2,deletedAt:'2026-11-29T01:00:00Z',reason:'discarded'}];
 const start=await x.begin(m);await assert.rejects(x.finish(start),/ARTWORK_DRAFT_REMOVED/);
 assert.equal((await x.status()).latest,null);assert.equal((await x.d.db.run(tx=>tx.page(artworkProfilePath(x.a.id,x.profile)+'/snapshots','',4))).length,0);
});
test('withdrawal produces local-only status, stops staged data, and still permits approved privacy export',async()=>{
 const x=await artFixture(),start=await x.begin();await storageConsent(x.d,x.a.id,x.cookies,fixtureKey,{notice:x.d.config.continuity!.notice,profiles:[],domains:[],acknowledged:true});assert.equal((await x.status()).consented,false);
 await assert.rejects(x.call('chunk',{operation:start.op,epoch:start.epoch,sha256:sha(png()),index:0,data:png().toString('base64')}),/STORAGE_CONSENT_REQUIRED/);
 await x.call('cancel',{operation:start.op});const ledger=await x.d.db.run(tx=>tx.get<any>(artworkRoot(x.a.id)+'/metadata/ledger'));assert.equal(ledger.pending,0);assert.equal(ledger.reservedBytes,0);
 const page=await x.d.withFamily(x.a.id,(tx,f)=>exportArtworkPage(tx,x.d,f,{profile:x.profile,kind:'operations',after:'',operation:null}));assert.equal(page.rows.length,1);
});
for(const change of ['device','notice','profile','family'] as const)test('scope is checked again after chunks are uploaded: '+change,async()=>{
 const x=await artFixture(),start=await x.begin();await x.call('chunk',{operation:start.op,epoch:start.epoch,sha256:sha(png()),index:0,data:png().toString('base64')});
 await x.d.withFamily(x.a.id,async(tx,f)=>{if(change==='device'){const path=x.d.path(f.id)+'/metadata/devices',v=await tx.get<any>(path);v.devices[0].revokedAt=Date.now();tx.set(path,v);}if(change==='notice')f.guardian.noticeVersion='old';if(change==='profile')f.profiles=[];if(change==='family')f.status='revoked';tx.set(x.d.path(f.id),f);});
 await assert.rejects(x.call('verify',{operation:start.op,epoch:start.epoch,sha256:sha(png())}));assert.equal((await x.d.db.run(tx=>tx.page(artworkProfilePath(x.a.id,x.profile)+'/snapshots','',10))).length,0);
});
test('expired uploads cannot publish; bounded cleanup does not erase completed originals',async()=>{
 const x=await artFixture(),kept=await x.begin();await x.finish(kept);const bytes=png(true,true),pending=await x.begin(manifest(bytes),kept.op);await x.call('chunk',{operation:pending.op,epoch:pending.epoch,sha256:sha(bytes),index:0,data:bytes.toString('base64')});
 assert.equal(await expireArtworkUpload(x.d,x.a.id,x.profile,pending.op,Date.now()+2*86400000),true);await assert.rejects(x.call('commit',{operation:pending.op,epoch:pending.epoch}),/ARTWORK_OPERATION_EXPIRED/);
 assert.equal((await x.d.db.run(tx=>tx.page(artworkProfilePath(x.a.id,x.profile)+'/operations/'+pending.op+'/chunks','',10))).length,0);assert.ok(await x.call('read',{snapshot:kept.op}));
});
test('broken revision graphs, unknown payload fields and overlarge bodies fail before any reservation',async()=>{
 const x=await artFixture(),m=manifest();m.drawings[0].sourceId=randomUUID();m.drawings[0].sourceSha256='a'.repeat(64);await assert.rejects(x.begin(m),/INVALID_ARTWORK_MANIFEST/);
 const extra=manifest() as any;extra.drawings[0].appCreated=true;await assert.rejects(x.begin(extra),/INVALID_ARTWORK_MANIFEST/);assert.equal((await x.status()).reservedBytes,0);
});

test('lookup exposes expired stages and the scheduler releases abandoned bytes after copying is withdrawn',async()=>{
 const x=await artFixture(),start=await x.begin(),p=artworkProfilePath(x.a.id,x.profile);await x.call('chunk',{operation:start.op,epoch:start.epoch,sha256:sha(png()),index:0,data:png().toString('base64')});
 await x.d.db.run(async tx=>{const op=await tx.get<any>(p+'/operations/'+start.op);tx.set(p+'/operations/'+start.op,{...op,expiresAt:1});});
 assert.equal((await x.call('lookup',{operation:start.op,epoch:start.epoch}) as any).state,'expired');
 await storageConsent(x.d,x.a.id,x.cookies,fixtureKey,{notice:x.d.config.continuity!.notice,profiles:[],domains:[],acknowledged:true});
 assert.equal(await reconcileArtworkUploads(x.d,x.a.id),1);assert.equal((await x.d.db.run(tx=>tx.page(p+'/operations/'+start.op+'/chunks','',4))).length,0);
 const ledger=await x.d.db.run(tx=>tx.get<any>(artworkRoot(x.a.id)+'/metadata/ledger'));assert.deepEqual(ledger.pendingUploads,[]);assert.equal(ledger.reservedBytes,0);assert.equal(await reconcileArtworkUploads(x.d,x.a.id),0);
});

test('latest and concurrent heads lead the first page; the stable history cursor excludes those heads',async()=>{
 const x=await artFixture(),m=manifest();let base:string|null=null;const ids:string[]=[];
 for(let i=0;i<11;i++){const start=await x.begin(m,base);await x.finish(start);base=start.op;ids.push(start.op);}
 const first=await x.call('list',{after:''}) as any;assert.equal(first.copies[0].operation,base);assert.equal(new Set(first.copies.map((c:any)=>c.operation)).size,first.copies.length);
 const all=new Set(first.copies.map((c:any)=>c.operation));let next=first.next;while(next){const page=await x.call('list',{after:next}) as any;for(const copy of page.copies){assert.ok(!all.has(copy.operation));all.add(copy.operation);}next=page.next;}
 assert.deepEqual([...all].sort(),ids.sort());await assert.rejects(x.call('list',{after:'../metadata'}),/INVALID_ARTWORK_REQUEST/);
});

test('native replay has distributed family leases, persistent attempt budgets and free verified reuse',async t=>{
 const now=Date.now();t.mock.method(Date,'now',()=>now);
 let release!:()=>void,entered!:()=>void,calls=0;const started=new Promise<void>(ok=>entered=ok),gate=new Promise<void>(ok=>release=ok),verifier={verify:async()=>{calls++;entered();await gate;}};
 const x=await artFixture(verifier),start=await x.begin(),body={profile:x.profile,operation:start.op,epoch:start.epoch,sha256:sha(png())};await x.call('chunk',{...body,index:0,data:png().toString('base64')});
 const first=x.call('verify',body);await started;const secondProcess=new ArtworkCopies(x.d,fixtureKey,{verify:async()=>{throw Error('SHOULD_NOT_RUN');}});
 await assert.rejects(secondProcess.request(x.a.id,x.cookies,'/v1/artwork/verify',body),/ARTWORK_VALIDATION_BUSY/);release();await first;await x.call('verify',body);assert.equal(calls,1);
 const budget=await x.d.db.run(tx=>tx.get<any>(x.d.path(x.a.id)+'/metadata/artwork-budget'));assert.equal(budget.validations.count,1);assert.equal(budget.active,undefined);
 const rejected=await artFixture({verify:async()=>{throw Error('ARTWORK_SOURCE_MISMATCH');}}),bad=await rejected.begin();await rejected.call('chunk',{operation:bad.op,epoch:bad.epoch,sha256:sha(png()),index:0,data:png().toString('base64')});
 await assert.rejects(rejected.call('verify',{operation:bad.op,epoch:bad.epoch,sha256:sha(png())}),/ARTWORK_SOURCE_MISMATCH/);await assert.rejects(rejected.call('verify',{operation:bad.op,epoch:bad.epoch,sha256:sha(png())}),/ARTWORK_SOURCE_MISMATCH/);
 assert.equal((await rejected.d.db.run(tx=>tx.get<any>(rejected.d.path(rejected.a.id)+'/metadata/artwork-budget'))).validations.count,1);
 await x.d.db.run(async tx=>{const path=x.d.path(x.a.id)+'/metadata/artwork-budget',b=await tx.get<any>(path);b.requests.count=ARTWORK_RATE_LIMITS.requestsPerMinute;tx.set(path,b);});await assert.rejects(x.call('status',{}),/ARTWORK_RATE_LIMIT/);
});

test('publication and cleanup respect Firestore read-before-write and bounded transaction payloads',async()=>{
 const x=await artFixture(),run=x.d.db.run.bind(x.d.db);let maxBytes=0;
 x.d.db.run=(operation,readOnly)=>run(async tx=>{let wrote=false,bytes=0;const read=async<T>(work:()=>Promise<T>)=>{if(wrote)throw Error('FIRESTORE_READ_AFTER_WRITE');const value=await work();bytes+=Buffer.byteLength(JSON.stringify(value)??'');return value;};
  const result=await operation({get:path=>read(()=>tx.get(path)),page:(path,after,limit)=>read(()=>tx.page(path,after,limit)),set:(path,value)=>{wrote=true;bytes+=Buffer.byteLength(JSON.stringify(value));tx.set(path,value);},create:(path,value)=>{wrote=true;bytes+=Buffer.byteLength(JSON.stringify(value));tx.create(path,value);},delete:path=>{wrote=true;tx.delete(path);}});maxBytes=Math.max(maxBytes,bytes);assert.ok(bytes<8*1024*1024);return result;
 },readOnly);
 const start=await x.begin();await x.finish(start);const draft=await x.begin(manifest(png(true,true)));await expireArtworkUpload(x.d,x.a.id,x.profile,draft.op,Date.now()+2*86400000);assert.ok(maxBytes>0);
});
