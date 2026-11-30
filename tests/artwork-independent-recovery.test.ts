import test from 'node:test';
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {manifest,png,sha} from './artwork-copy-fixture';
import {backupArtFixture as artFixture,IndependentSink,SeparateErasureJournal} from './artwork-recovery-fixture';
import {BACKUP_DOMAINS} from '../src/storage/cloud-recovery';
import {exportIndependentArtwork,inspectIndependentArtwork,restoreIndependentArtwork,listIndependentArtwork,artworkQuarantinePath,type ArtworkRecoveryStore,type ArtworkRecoveryReceipt,type ArtworkErasureJournal,type ArtworkErasureState} from '../server/storage/artwork-recovery';
import {FixtureDocuments} from '../server/beta/documents';
import {FamilyDirectory} from '../server/beta/store';
import {artworkRoot,artworkProfilePath,artworkErasurePath} from '../server/beta/artwork-copies';
import type {PrivateArtifacts,ArtifactRef} from '../server/storage/artifacts';
import {artworkCanonical,artworkImageIdentity} from '../src/family-beta/artwork-contract';
async function freshTarget(x:Awaited<ReturnType<typeof artFixture>>,quarantined=true){
  // Independent identity/control-plane records are deliberately supplied by the
  // fixture authority, not read or restored from the artwork archive.
  const authorization=await x.d.db.run(async tx=>({family:await x.d.family(tx,x.a.id),policy:await x.d.policy(tx),grant:await tx.get(x.d.path(x.a.id)+'/continuity/authorization')}));
  const db=new FixtureDocuments(),target=new FamilyDirectory(db,structuredClone(x.d.config));
  await db.run(async tx=>{tx.set(target.root,authorization.policy);tx.set(target.path(x.a.id),{...authorization.family,plays:[]});tx.set(target.path(x.a.id)+'/continuity/authorization',authorization.grant);if(quarantined)tx.set(artworkQuarantinePath(target,x.a.id),{schema:'jems.artwork-restore-quarantine.v1',family:x.a.id,erasureVersion:0,createdAt:Date.now(),state:'quarantined'});});return target;
}
test('independent exact-original restore works with the entire original database unavailable, keeps references and restores no credentials',async()=>{
 const x=await artFixture(),m=manifest(),image=m.drawings[0],rig=randomUUID();m.rigs=[{id:rig,parentId:null,savedAt:'2026-11-29T00:00:00Z',assembly:{schemaVersion:1,sourceId:image.id,sourceSha256:image.sha256,kind:'picture',revision:1,notes:'Synthetic fixture',pieces:[{id:'body',name:'Body',role:'body',region:{x:0,y:0,w:1,h:1,shape:'rect'},parentId:null,physical:false}]}}];m.activeRigId=rig;m.references=[{targetKind:'scene',targetId:'synthetic-scene',drawingId:image.id,rigId:rig}];
 const start=await x.begin(m);await x.finish(start);const sink=new IndependentSink(),journal=new SeparateErasureJournal(),receipt=await exportIndependentArtwork(x.d,x.a.id,[x.profile],sink,journal),target=await freshTarget(x);
 const all=[...sink.bytes.values()].map(b=>b.toString('utf8')).join('');assert.ok(!all.includes(x.cookies));assert.ok(!all.includes('parentPassphrase'));assert.ok(!all.includes('pairedDevice'));
 x.d.db.run=async()=>{throw Error('ORIGINAL_STORAGE_UNAVAILABLE');};
 const discovered=await listIndependentArtwork(x.a.id,sink,journal);assert.equal(discovered.points.length,1);assert.deepEqual(discovered.points[0],receipt);
 const verified=await inspectIndependentArtwork(x.a.id,discovered.points[0].ref,sink,journal);assert.equal(verified.objects,1);assert.equal(verified.bytes,png().length);
 const attempt=randomUUID(),restored=await restoreIndependentArtwork(target,x.a.id,attempt,receipt.ref,sink,journal);assert.equal(restored.objects,1);assert.equal(restored.snapshots,1);
 const p=artworkProfilePath(x.a.id,x.profile),snapshot=await target.db.run(tx=>tx.get<any>(p+'/snapshots/'+start.op));assert.deepEqual(snapshot.manifest,m);
 const object=await target.db.run(tx=>tx.get<any>(p+'/objects/'+image.sha256)),part=await target.db.run(tx=>tx.get<any>(p+'/operations/'+object.operation+'/chunks/'+image.sha256+'-000'));assert.deepEqual(Buffer.from(part.data,'base64'),png());
 const family=await target.withFamily(x.a.id,async(_tx,f)=>f);assert.deepEqual(family.plays,[]);assert.equal(await target.db.run(tx=>tx.get(target.path(x.a.id)+'/metadata/devices')),undefined);
 const before=await target.db.run(tx=>tx.get<any>(p+'/restore-safety/'+attempt));assert.equal(before.state,null);
 assert.deepEqual(await restoreIndependentArtwork(target,x.a.id,attempt,receipt.ref,sink,journal),restored,'lost acknowledgment retries do not replay over later work');
 const ledger=await target.db.run(tx=>tx.get<any>(artworkRoot(x.a.id)+'/metadata/ledger'));assert.equal(ledger.originals,1);assert.equal(ledger.reservedBytes,0);
});
test('empty and removal-only histories restore without a fabricated original; an active target is refused',async()=>{
 const x=await artFixture(),empty=manifest();empty.drawings=[];empty.sketchTombstones=[{schema:'jems.sketch-tombstone.v1',id:randomUUID(),revision:2,deletedAt:'2026-11-29T00:00:00Z',reason:'discarded'}];
 const start=await x.begin(empty);await x.call('commit',{operation:start.op,epoch:start.epoch});const sink=new IndependentSink(),journal=new SeparateErasureJournal(),receipt=await exportIndependentArtwork(x.d,x.a.id,[x.profile],sink,journal);
 const active=await freshTarget(x,false);await assert.rejects(restoreIndependentArtwork(active,x.a.id,randomUUID(),receipt.ref,sink,journal),/ARTWORK_RESTORE_QUARANTINE_REQUIRED/);assert.equal(await active.db.run(tx=>tx.get(artworkRoot(x.a.id)+'/metadata/ledger')),undefined);
 const target=await freshTarget(x),restored=await restoreIndependentArtwork(target,x.a.id,randomUUID(),receipt.ref,sink,journal);assert.equal(restored.objects,0);assert.equal(restored.bytes,0);assert.equal(restored.snapshots,1);assert.equal((await target.db.run(tx=>tx.get<any>(artworkQuarantinePath(target,x.a.id)))).state,'quarantined');
 const onlyEmpty=await artFixture(),emptySink=new IndependentSink(),emptyReceipt=await exportIndependentArtwork(onlyEmpty.d,onlyEmpty.a.id,[onlyEmpty.profile],emptySink,journal),emptyTarget=await freshTarget(onlyEmpty);assert.equal((await restoreIndependentArtwork(emptyTarget,onlyEmpty.a.id,randomUUID(),emptyReceipt.ref,emptySink,journal)).snapshots,0);
});
test('restoring an older independent point retains later verified draft removals with the source database unavailable',async()=>{
 const x=await artFixture(),m=manifest(),draftId=randomUUID(),image=m.drawings[0];
 m.sketchDrafts=[{schema:'jems.sketch-draft.v1',id:draftId,revision:1,name:'An unfinished idea',category:'other',sha256:image.sha256,bytes:image.bytes,createdAt:image.createdAt,updatedAt:image.createdAt}];
 const first=await x.begin(m);await x.finish(first);const sink=new IndependentSink(),journal=new SeparateErasureJournal(),oldPoint=await exportIndependentArtwork(x.d,x.a.id,[x.profile],sink,journal);
 const changed=structuredClone(m);changed.sketchDrafts=[];const tombstone={schema:'jems.sketch-tombstone.v1' as const,id:draftId,revision:2,deletedAt:'2026-11-29T01:00:00Z',reason:'discarded' as const};changed.sketchTombstones=[tombstone];const second=await x.begin(changed,first.op);await x.finish(second);await exportIndependentArtwork(x.d,x.a.id,[x.profile],sink,journal);
 const target=await freshTarget(x);x.d.db.run=async()=>{throw Error('ORIGINAL_STORAGE_UNAVAILABLE');};
 assert.equal((await listIndependentArtwork(x.a.id,sink,journal)).points.length,2);await restoreIndependentArtwork(target,x.a.id,randomUUID(),oldPoint.ref,sink,journal);
 const p=artworkProfilePath(x.a.id,x.profile),historic=await target.db.run(tx=>tx.get<any>(p+'/snapshots/'+first.op)),current=await target.db.run(tx=>tx.get<any>(p+'/metadata/identities'));
 assert.equal(historic.manifest.sketchDrafts.length,1,'The old immutable receipt remains byte-for-byte history.');assert.deepEqual(current.tombstones[draftId],tombstone,'The latest independently verified removal checkpoint overrides the historical live draft.');
 sink.removals=undefined;await assert.rejects(inspectIndependentArtwork(x.a.id,oldPoint.ref,sink,journal),/ARTWORK_REMOVAL_AUTHORITY_UNAVAILABLE/);
});
test('an interrupted destination write resumes exactly once without replacing the first safety point',async()=>{
 const x=await artFixture(),start=await x.begin();await x.finish(start);const sink=new IndependentSink(),journal=new SeparateErasureJournal(),receipt=await exportIndependentArtwork(x.d,x.a.id,[x.profile],sink,journal),target=await freshTarget(x),attempt=randomUUID(),run=target.db.run.bind(target.db);let fail=true;
 target.db.run=(operation,readOnly)=>run(tx=>operation({...tx,create(path,value){if(fail&&path.includes('/chunks/')){fail=false;throw Error('SYNTHETIC_TARGET_INTERRUPTION');}tx.create(path,value);}}),readOnly);
 await assert.rejects(restoreIndependentArtwork(target,x.a.id,attempt,receipt.ref,sink,journal),/SYNTHETIC_TARGET_INTERRUPTION/);const p=artworkProfilePath(x.a.id,x.profile),before=await run(tx=>tx.get<any>(p+'/restore-safety/'+attempt));assert.equal(before.state,null);assert.equal(await run(tx=>tx.get(target.path(x.a.id)+'/artwork-restores/'+attempt)),undefined);
 const restored=await restoreIndependentArtwork(target,x.a.id,attempt,receipt.ref,sink,journal);assert.equal(restored.objects,1);assert.deepEqual(await run(tx=>tx.get(p+'/restore-safety/'+attempt)),before);const ledger=await run(tx=>tx.get<any>(artworkRoot(x.a.id)+'/metadata/ledger'));assert.equal(ledger.reservedBytes,0);assert.equal(ledger.originals,1);
});
test('an erasure arriving during independent download cannot activate partially restored data',async()=>{
 const x=await artFixture(),start=await x.begin();await x.finish(start);const sink=new IndependentSink(),journal=new SeparateErasureJournal(),receipt=await exportIndependentArtwork(x.d,x.a.id,[x.profile],sink,journal),target=await freshTarget(x),get=sink.get.bind(sink),attempt=randomUUID();
 sink.get=async ref=>{const data=await get(ref);if(await target.db.run(tx=>tx.get(artworkRoot(x.a.id)+'/metadata/ledger')))journal.erased=true;return data;};
 await assert.rejects(restoreIndependentArtwork(target,x.a.id,attempt,receipt.ref,sink,journal),/ARTWORK_ERASED/);assert.equal(await target.db.run(tx=>tx.get(target.path(x.a.id)+'/artwork-restores/'+attempt)),undefined);assert.equal((await target.db.run(tx=>tx.get<any>(artworkQuarantinePath(target,x.a.id)))).state,'quarantined');
});
test('erased families never reappear from an older complete archive; unavailable current erasure authority also refuses restore',async()=>{
 const x=await artFixture(),start=await x.begin();await x.finish(start);const sink=new IndependentSink(),journal=new SeparateErasureJournal(),receipt=await exportIndependentArtwork(x.d,x.a.id,[x.profile],sink,journal),target=await freshTarget(x);
 journal.erased=true;await assert.rejects(restoreIndependentArtwork(target,x.a.id,randomUUID(),receipt.ref,sink,journal),/ARTWORK_ERASED/);assert.equal(await target.db.run(tx=>tx.get(artworkRoot(x.a.id)+'/metadata/ledger')),undefined);
 journal.erased=false;journal.unavailable=true;await assert.rejects(restoreIndependentArtwork(target,x.a.id,randomUUID(),receipt.ref,sink,journal),/ERASURE_JOURNAL_UNAVAILABLE/);
 journal.unavailable=false;await target.db.run(async tx=>tx.set(artworkErasurePath(target.config.environment,x.a.id),{schema:'jems.artwork-erasure.v1',all:true}));await assert.rejects(restoreIndependentArtwork(target,x.a.id,randomUUID(),receipt.ref,sink,journal),/ARTWORK_RECOVERY_DENIED/);
});
test('missing originals, changed archive format and cross-family target fail before destination metadata publishes',async()=>{
 const x=await artFixture(),start=await x.begin();await x.finish(start);const sink=new IndependentSink(),journal=new SeparateErasureJournal(),receipt=await exportIndependentArtwork(x.d,x.a.id,[x.profile],sink,journal),target=await freshTarget(x);
 await assert.rejects(inspectIndependentArtwork(randomUUID(),receipt.ref,sink,journal),/ARTWORK_RECOVERY_FORMAT_UNSUPPORTED/);
 const root=JSON.parse((await sink.get(receipt.ref)).toString()),badRef=await sink.put(Buffer.from(JSON.stringify({...root,schema:'jems.artwork-independent-recovery.v99'})));await assert.rejects(restoreIndependentArtwork(target,x.a.id,randomUUID(),badRef,sink,journal),/ARTWORK_RECOVERY_FORMAT_UNSUPPORTED/);
 const object=JSON.parse((await sink.get(root.profiles[0].objects[0])).toString());sink.bytes.delete(object.chunks[0].sha256);await assert.rejects(restoreIndependentArtwork(target,x.a.id,randomUUID(),receipt.ref,sink,journal),/INDEPENDENT_SINK_CORRUPT/);assert.equal(await target.db.run(tx=>tx.get(artworkRoot(x.a.id)+'/metadata/ledger')),undefined);
});
test('incomplete independent writes retain the deletion barrier and cannot claim a backup receipt',async()=>{
 const x=await artFixture(),start=await x.begin();await x.finish(start);const sink=new IndependentSink();sink.fail=true;
 await assert.rejects(exportIndependentArtwork(x.d,x.a.id,[x.profile],sink,new SeparateErasureJournal()),/INDEPENDENT_SINK_UNAVAILABLE/);
 assert.equal((await x.d.db.run(tx=>tx.page(x.d.path(x.a.id)+'/artwork-recovery','',2))).length,0);
 assert.equal((await x.d.db.run(tx=>tx.page('factoryBackupSchedules/beta-'+x.a.id+'/activeOperations','',2))).length,1);
});
test('independent copies preserve exact picture recipes and their proofs; an omitted proof or conflicting identity refuses recovery',async()=>{
 const x=await artFixture(),bytes=png(false),m=manifest(bytes),base=m.drawings[0],recipe={schema:'jems.picture-transform.v1' as const,left:0,top:0,right:0,bottom:0,turns:0,flip:false,paper:false,smooth:false},image={...base,id:randomUUID(),sourceId:base.id,sourceSha256:base.sha256,pictureTransform:recipe};m.drawings.push(image);
 await x.d.withFamily(x.a.id,async(tx,f)=>{f.approvedArt=[base.sha256];tx.set(x.d.path(f.id),f);});const start=await x.begin(m),request={operation:start.op,epoch:start.epoch,sha256:base.sha256};await x.call('chunk',{...request,index:0,data:bytes.toString('base64')});await x.call('verify',request);await x.call('verify',{...request,drawing:image.id});await x.call('commit',{operation:start.op,epoch:start.epoch});
 const sink=new IndependentSink(),journal=new SeparateErasureJournal(),receipt=await exportIndependentArtwork(x.d,x.a.id,[x.profile],sink,journal),target=await freshTarget(x),p=artworkProfilePath(x.a.id,x.profile);x.d.db.run=async()=>{throw Error('ORIGINAL_STORAGE_UNAVAILABLE');};await restoreIndependentArtwork(target,x.a.id,randomUUID(),receipt.ref,sink,journal);
 const stored=await target.db.run(tx=>tx.get<any>(p+'/objects/'+base.sha256));assert.equal(Object.keys(stored.pictureProofs).length,1);assert.deepEqual((await target.db.run(tx=>tx.get<any>(p+'/snapshots/'+start.op))).manifest.drawings[1].pictureTransform,recipe);
 await target.db.run(async tx=>{const path=p+'/metadata/identities',identities=await tx.get<any>(path);identities.images[image.id]=sha(artworkImageIdentity({...image,pictureTransform:{...recipe,flip:true}}));tx.set(path,identities);});await assert.rejects(restoreIndependentArtwork(target,x.a.id,randomUUID(),receipt.ref,sink,journal),/ARTWORK_IMMUTABLE_CONFLICT/);
 const root=JSON.parse((await sink.get(receipt.ref)).toString()),object=JSON.parse((await sink.get(root.profiles[0].objects[0])).toString());delete object.object.pictureProofs;root.profiles[0].objects[0]=await sink.put(Buffer.from(artworkCanonical(object)));const corrupted=await sink.put(Buffer.from(artworkCanonical(root)));await assert.rejects(inspectIndependentArtwork(x.a.id,corrupted,sink,journal),/ARTWORK_PICTURE_PROOF_REQUIRED/);
});
