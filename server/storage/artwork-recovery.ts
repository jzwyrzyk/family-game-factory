import {createHash} from 'node:crypto';
import type {PrivateArtifacts,ArtifactRef} from './artifacts';
import {validateRef} from './artifacts';
import type {Documents} from '../beta/documents';
import type {FamilyDirectory} from '../beta/store';
import {activeFamily,uuid} from '../beta/model';
import {authorizeBackupData} from '../beta/recovery';
import {guardedBackupOperation,BackupOperationNotStarted} from '../beta/backup-operations';
import {artworkRoot,artworkProfilePath,artworkErasurePath,assertArtworkObjectClaims,assertStoredArtworkPictureProofs,mergeArtworkPictureProofs,
  type ArtworkStoredSnapshot,type ArtworkStoredObject,type ArtworkLedger,type ArtworkHealth} from '../beta/artwork-copies';
import {ARTWORK_COPY_LIMITS as LIMIT,artworkCanonical,artworkImageIdentity,artworkObjects,validateArtworkManifest,type ArtworkSketchTombstone} from '../../src/family-beta/artwork-contract';

const digest=(bytes:Buffer|string)=>createHash('sha256').update(bytes).digest('hex');
/** This is a separate, current erasure authority, never a marker read from the
 * recovery point being restored. Unavailable or unknown state denies restore. */
export interface ArtworkErasureState {schema:'jems.artwork-erasure-state.v1';family:string;version:number;erased:boolean}
export interface ArtworkErasureJournal {current(family:string):Promise<ArtworkErasureState>}
interface RecoveryObject {schema:'jems.artwork-recovery-object.v1';family:string;profile:string;object:ArtworkStoredObject;chunks:ArtifactRef[]}
interface RecoverySnapshot {schema:'jems.artwork-recovery-snapshot.v1';family:string;profile:string;snapshot:ArtworkStoredSnapshot}
interface RecoveryRoot {schema:'jems.artwork-independent-recovery.v1';family:string;createdAt:number;erasureVersion:number;profiles:{profile:string;heads:string[];tombstones:ArtworkSketchTombstone[];snapshots:ArtifactRef[];objects:ArtifactRef[]}[]}
export interface ArtworkRecoveryReceipt {schema:'jems.artwork-independent-receipt.v1';family:string;createdAt:number;ref:ArtifactRef;headFingerprint:string;profiles:number;snapshots:number;objects:number;bytes:number}
export interface ArtworkRestoreReceipt {schema:'jems.artwork-independent-restore.v1';attempt:string;family:string;source:string;completedAt:number;objects:number;snapshots:number;bytes:number}
export interface ArtworkRecoveryStore extends PrivateArtifacts {
  readonly location?:{kind:'gcs';bucket:string};
  publishRecovery(receipt:ArtworkRecoveryReceipt,removals:ArtworkRemovalCheckpoint):Promise<void>;
  recovery(family:string,sha256:string):Promise<ArtworkRecoveryReceipt|undefined>;
  recoveries(family:string,after?:string):Promise<{points:ArtworkRecoveryReceipt[];next:string|null;total:number}>;
  currentRemovals(family:string):Promise<ArtworkRemovalCheckpoint|undefined>;
}
export interface ArtworkRemovalCheckpoint {schema:'jems.artwork-removal-checkpoint.v1';family:string;erasureVersion:number;updatedAt:number;profiles:{profile:string;tombstones:ArtworkSketchTombstone[]}[]}
export function validateArtworkRemovals(value:ArtworkRemovalCheckpoint,family:string,version?:number){
  if(!value||value.schema!=='jems.artwork-removal-checkpoint.v1'||value.family!==family||!Number.isSafeInteger(value.erasureVersion)||value.erasureVersion<0||version!==undefined&&value.erasureVersion!==version||!Number.isSafeInteger(value.updatedAt)||value.updatedAt<1||!Array.isArray(value.profiles)||value.profiles.length>32||new Set(value.profiles.map(p=>p.profile)).size!==value.profiles.length)throw Error('ARTWORK_REMOVAL_AUTHORITY_UNAVAILABLE');
  for(const profile of value.profiles){if(!uuid(profile.profile))throw Error('ARTWORK_REMOVAL_AUTHORITY_UNAVAILABLE');validateArtworkManifest({schema:'jems.family-artwork.v1',drawings:[],rigs:[],drafts:[],sketchDrafts:[],sketchTombstones:profile.tombstones,references:[],activeRigId:null});}return value;
}
export function mergeArtworkRemovals(previous:ArtworkRemovalCheckpoint|undefined,next:ArtworkRemovalCheckpoint){
  validateArtworkRemovals(next,next.family);if(previous)validateArtworkRemovals(previous,next.family,next.erasureVersion);
  const profiles=new Map((previous?.profiles??[]).map(p=>[p.profile,new Map(p.tombstones.map(t=>[t.id,t]))]));for(const p of next.profiles){const tombstones=profiles.get(p.profile)??new Map<string,ArtworkSketchTombstone>();for(const dead of p.tombstones)if(dead.revision>(tombstones.get(dead.id)?.revision??0))tombstones.set(dead.id,dead);profiles.set(p.profile,tombstones);}
  return validateArtworkRemovals({...next,updatedAt:Math.max(previous?.updatedAt??0,next.updatedAt),profiles:[...profiles].map(([profile,tombstones])=>({profile,tombstones:[...tombstones.values()]}))},next.family);
}
async function currentRemovals(sink:ArtworkRecoveryStore,id:string,version:number,profiles:string[]){const current=await sink.currentRemovals(id);if(!current)throw Error('ARTWORK_REMOVAL_AUTHORITY_UNAVAILABLE');validateArtworkRemovals(current,id,version);if(profiles.some(profile=>!current.profiles.some(p=>p.profile===profile)))throw Error('ARTWORK_REMOVAL_AUTHORITY_UNAVAILABLE');return current;}
async function writeCurrentRemovals(tx:Documents,id:string,profiles:string[],checkpoint:ArtworkRemovalCheckpoint){
  const rows=await Promise.all(profiles.map(async profile=>{const path=artworkProfilePath(id,profile)+'/metadata/identities',value=await tx.get<{images:Record<string,string>;rigs:Record<string,string>;tombstones:Record<string,ArtworkSketchTombstone>}>(path)??{images:{},rigs:{},tombstones:{}};for(const dead of checkpoint.profiles.find(p=>p.profile===profile)!.tombstones)if(dead.revision>(value.tombstones[dead.id]?.revision??0))value.tombstones[dead.id]=dead;if(Buffer.byteLength(JSON.stringify(value))>512*1024)throw Error('ARTWORK_CAPACITY_REQUIRED');return {path,value};}));
  for(const row of rows)tx.set(row.path,row.value);
}
export const ARTWORK_INDEPENDENT_POINTS=256;
export interface ArtworkRestoreQuarantine {schema:'jems.artwork-restore-quarantine.v1';family:string;erasureVersion:number;createdAt:number;state:'quarantined'}
export const artworkQuarantinePath=(d:FamilyDirectory,id:string)=>d.path(id)+'/metadata/artwork-restore-quarantine';
export function artworkRecoveryHeadFingerprint(profiles:{profile:string;heads:string[];tombstones:ArtworkSketchTombstone[]}[]){return digest(artworkCanonical(profiles.map(p=>({profile:p.profile,heads:[...p.heads].sort(),tombstones:[...p.tombstones].sort((a,b)=>a.id.localeCompare(b.id))})).sort((a,b)=>a.profile.localeCompare(b.profile))));}
const json=(value:unknown)=>Buffer.from(artworkCanonical(value));
async function putVerified(store:PrivateArtifacts,bytes:Buffer){const ref=await store.put(bytes,{verifyStored:true});validateRef(ref);const read=await store.get(ref);if(read.length!==bytes.length||digest(read)!==digest(bytes)||ref.sha256!==digest(bytes))throw Error('ARTWORK_RECOVERY_INTEGRITY_FAILED');return ref;}
async function getJson<T>(store:PrivateArtifacts,ref:ArtifactRef):Promise<T>{validateRef(ref);const bytes=await store.get(ref);if(bytes.length!==ref.bytes||digest(bytes)!==ref.sha256)throw Error('ARTWORK_RECOVERY_INTEGRITY_FAILED');try{return JSON.parse(bytes.toString('utf8')) as T;}catch{throw Error('ARTWORK_RECOVERY_FORMAT_UNSUPPORTED');}}
async function erasures(journal:ArtworkErasureJournal,id:string,version?:number){const row=await journal.current(id);if(!row||row.schema!=='jems.artwork-erasure-state.v1'||row.family!==id||!Number.isSafeInteger(row.version)||row.version<0||typeof row.erased!=='boolean')throw Error('ARTWORK_ERASURE_AUTHORITY_UNAVAILABLE');if(row.erased)throw Error('ARTWORK_ERASED');if(version!==undefined&&row.version!==version)throw Error('ARTWORK_ERASURE_CHANGED');return row;}
export async function authorizeArtworkRecovery(d:FamilyDirectory,tx:Documents,id:string,profiles:string[],restoring=false){
  const f=await d.family(tx,id);activeFamily(f,await d.policy(tx));const config=d.config.continuity;
  if(!config?.enabled||!(config as {nativeArtworkCopies?:boolean}).nativeArtworkCopies||!f.capabilities.artwork||f.request?.kind==='deletion'||!profiles.length||profiles.length>6||new Set(profiles).size!==profiles.length||profiles.some(p=>!f.profiles?.includes(p))||await tx.get(artworkErasurePath(d.config.environment,id)))throw Error('ARTWORK_RECOVERY_DENIED');
  // Keep the existing "Complete recovery copies" consent semantics: every
  // included category and family profile must remain permitted. This archive
  // reads only artwork, even when the broader backup grant is present.
  await authorizeBackupData(d,tx,id,profiles[0]);
  if(!restoring&&await tx.get(artworkQuarantinePath(d,id)))throw Error('ARTWORK_RECOVERY_DENIED');
}

/** Copies actual bytes into an independently supplied private sink. No root or
 * completed receipt publishes until every original and metadata dependency has
 * been re-read from that sink. Configuration alone is not a recovery receipt. */
export async function exportIndependentArtwork(d:FamilyDirectory,id:string,profiles:string[],sink:ArtworkRecoveryStore,journal:ArtworkErasureJournal,authorizeExtra:(tx:Documents)=>Promise<unknown>=async()=>{}):Promise<ArtworkRecoveryReceipt>{
  let writePossible=false;const original=sink;sink={location:original.location,get:ref=>original.get(ref),put:(bytes,options)=>{writePossible=true;return original.put(bytes,options);},publishRecovery:(receipt,removals)=>{writePossible=true;return original.publishRecovery(receipt,removals);},recovery:(family,hash)=>original.recovery(family,hash),recoveries:(family,after)=>original.recoveries(family,after),currentRemovals:family=>original.currentRemovals(family)};
  try{
  const authorize=async(tx:Documents)=>{await authorizeArtworkRecovery(d,tx,id,profiles);await authorizeExtra(tx);};
  const erased=await erasures(journal,id);await d.db.run(authorize,true);
  if(sink.location){const location=sink.location;await d.db.run(async tx=>{await authorize(tx);const path=d.path(id)+'/metadata/artwork-recovery-location',prior=await tx.get<{bucket:string}>(path);if(prior&&prior.bucket!==location.bucket)throw Error('ARTWORK_RECOVERY_LOCATION_CHANGED');if(!prior)tx.create(path,{schema:'jems.artwork-recovery-location.v1',kind:'gcs',bucket:location.bucket,environment:d.config.environment});});}
  if((await sink.recoveries(id)).total>=ARTWORK_INDEPENDENT_POINTS)throw Error('ARTWORK_RECOVERY_CAPACITY');
  return await guardedBackupOperation(d,id,profiles[0],'artifact-write',authorize,async()=>{
    try{
    const root:RecoveryRoot={schema:'jems.artwork-independent-recovery.v1',family:id,createdAt:Date.now(),erasureVersion:erased.version,profiles:[]};let objectCount=0,snapshotCount=0,totalBytes=0;
    for(const profile of profiles){
      const p=artworkProfilePath(id,profile),captured=await d.db.run(async tx=>{await authorize(tx);return {state:await tx.get<{heads:string[]}>(p),identities:await tx.get<{tombstones:Record<string,ArtworkSketchTombstone>}>(p+'/metadata/identities')};},true),out={profile,heads:captured.state?.heads??[],tombstones:Object.values(captured.identities?.tombstones??{}),snapshots:[] as ArtifactRef[],objects:[] as ArtifactRef[]};const needed=new Map<string,number>();
      if(out.heads.length>LIMIT.heads||new Set(out.heads).size!==out.heads.length)throw Error('ARTWORK_RECOVERY_CAPACITY');
      // One recovery point protects the current complete branches. Previous
      // points retain their own history; do not recopy thousands of historical
      // manifests every time an unrelated new draft changes the live head.
      for(const head of out.heads){
        const snapshot=await d.db.run(async tx=>{await authorize(tx);return tx.get<ArtworkStoredSnapshot>(p+'/snapshots/'+head);},true);if(!snapshot)throw Error('ARTWORK_RECOVERY_INCOMPLETE');
        validateArtworkManifest(snapshot.manifest);if(snapshot.receipt.family!==id||snapshot.receipt.profile!==profile||snapshot.receipt.operation!==head||digest(artworkCanonical(snapshot.manifest))!==snapshot.receipt.fingerprint)throw Error('ARTWORK_RECOVERY_INTEGRITY_FAILED');
          for(const object of artworkObjects(snapshot.manifest)){if(needed.has(object.sha256)&&needed.get(object.sha256)!==object.bytes)throw Error('ARTWORK_RECOVERY_INTEGRITY_FAILED');needed.set(object.sha256,object.bytes);}
          await erasures(journal,id,erased.version);await d.db.run(authorize,true);out.snapshots.push(await putVerified(sink,json({schema:'jems.artwork-recovery-snapshot.v1',family:id,profile,snapshot} satisfies RecoverySnapshot)));if(++snapshotCount>6*LIMIT.heads)throw Error('ARTWORK_RECOVERY_CAPACITY');
      }
      for(const [sha,expectedBytes] of needed){
        const object=await d.db.run(async tx=>{await authorize(tx);return tx.get<ArtworkStoredObject>(p+'/objects/'+sha);},true);
        if(!object?.published||!object.admission||object.sha256!==sha||object.bytes!==expectedBytes)throw Error('ARTWORK_RECOVERY_INCOMPLETE');
        const copied:ArtifactRef[]=[],hash=createHash('sha256');let size=0;
        for(let index=0;index<Math.ceil(object.bytes/LIMIT.chunkBytes);index++){
          const part=await d.db.run(async tx=>{await authorize(tx);return tx.get<{data:string;bytes:number;sha256:string}>(p+'/operations/'+object.operation+'/chunks/'+sha+'-'+String(index).padStart(3,'0'));},true);
          if(!part)throw Error('ARTWORK_RECOVERY_INCOMPLETE');const bytes=Buffer.from(part.data,'base64');if(bytes.toString('base64')!==part.data||bytes.length!==part.bytes||digest(bytes)!==part.sha256)throw Error('ARTWORK_RECOVERY_INTEGRITY_FAILED');hash.update(bytes);size+=bytes.length;
          await erasures(journal,id,erased.version);await d.db.run(authorize,true);copied.push(await putVerified(sink,bytes));
        }
        if(size!==object.bytes||hash.digest('hex')!==sha)throw Error('ARTWORK_RECOVERY_INTEGRITY_FAILED');totalBytes+=size;if(totalBytes>LIMIT.familyBytes||++objectCount>8192)throw Error('ARTWORK_RECOVERY_CAPACITY');
        out.objects.push(await putVerified(sink,json({schema:'jems.artwork-recovery-object.v1',family:id,profile,object,chunks:copied} satisfies RecoveryObject)));
      }
      root.profiles.push(out);
    }
    await erasures(journal,id,erased.version);await d.db.run(authorize,true);const ref=await putVerified(sink,json(root));
    const receipt:ArtworkRecoveryReceipt={schema:'jems.artwork-independent-receipt.v1',family:id,createdAt:root.createdAt,ref,headFingerprint:artworkRecoveryHeadFingerprint(root.profiles),profiles:profiles.length,snapshots:snapshotCount,objects:objectCount,bytes:totalBytes};
    // A source-only pointer is not disaster recovery. Publish and freshly read
    // the discovery record in the independent store before the source receipt.
    await sink.publishRecovery(receipt,{schema:'jems.artwork-removal-checkpoint.v1',family:id,erasureVersion:erased.version,updatedAt:root.createdAt,profiles:root.profiles.map(p=>({profile:p.profile,tombstones:p.tombstones}))});const independent=await sink.recovery(id,ref.sha256);if(artworkCanonical(independent)!==artworkCanonical(receipt))throw Error('ARTWORK_RECOVERY_INDEX_UNCONFIRMED');await currentRemovals(sink,id,erased.version,profiles);
    await d.db.run(async tx=>{await authorize(tx);tx.create(d.path(id)+'/artwork-recovery/'+ref.sha256,receipt);});return receipt;
    }catch(error){if(!writePossible)throw new BackupOperationNotStarted(error);throw error;}
  });
  }catch(error){const failure=error instanceof Error?error:Error('ARTWORK_RECOVERY_INCOMPLETE');Object.assign(failure,{artworkExternalWritePossible:writePossible});throw failure;}
}

/** This is the discovery entry after losing the source database. It requires
 * current external exclusion state and contains no inherited login authority. */
export async function listIndependentArtwork(id:string,sink:ArtworkRecoveryStore,journal:ArtworkErasureJournal,after=''){
  if(!uuid(id)||after&&!/^[a-f0-9]{64}$/.test(after))throw Error('INVALID_ARTWORK_RECOVERY');await erasures(journal,id);const page=await sink.recoveries(id,after);
  if(!Array.isArray(page.points)||page.points.length>20||page.next!==null&&!/^[a-f0-9]{64}$/.test(page.next))throw Error('ARTWORK_RECOVERY_INDEX_UNCONFIRMED');
  for(const point of page.points){if(point.schema!=='jems.artwork-independent-receipt.v1'||point.family!==id)throw Error('ARTWORK_RECOVERY_INDEX_UNCONFIRMED');validateRef(point.ref);}return page;
}

/** An operator must explicitly isolate the destination before any recovery
 * writes. The normal native-art routes deny access while this marker exists.
 * Promotion is a separate deployment operation with fresh erasure reconciliation.
 * No archive, client field or restored credential can remove this gate. */
export async function quarantineArtworkRestoreTarget(target:FamilyDirectory,id:string,journal:ArtworkErasureJournal,authorizeOperator:(tx:Documents)=>Promise<unknown>){
  const current=await erasures(journal,id);await target.db.run(async tx=>{await authorizeOperator(tx);const f=await target.family(tx,id);activeFamily(f,await target.policy(tx));if(f.request?.kind==='deletion'||await tx.get(artworkErasurePath(target.config.environment,id)))throw Error('ARTWORK_RECOVERY_DENIED');const prior=await tx.get<ArtworkRestoreQuarantine>(artworkQuarantinePath(target,id));if(prior&&(prior.family!==id||prior.erasureVersion!==current.version))throw Error('ARTWORK_ERASURE_CHANGED');if(!prior)tx.create(artworkQuarantinePath(target,id),{schema:'jems.artwork-restore-quarantine.v1',family:id,erasureVersion:current.version,createdAt:Date.now(),state:'quarantined'} satisfies ArtworkRestoreQuarantine);});
}

/** Read/verify has no source-directory dependency. The caller can deliberately
 * make the original database unavailable during a drill. */
export async function inspectIndependentArtwork(id:string,ref:ArtifactRef,sink:ArtworkRecoveryStore,journal:ArtworkErasureJournal){
  if(!uuid(id))throw Error('INVALID_FAMILY');const root=await getJson<RecoveryRoot>(sink,ref);
  if(root.schema!=='jems.artwork-independent-recovery.v1'||root.family!==id||!Number.isSafeInteger(root.createdAt)||!Number.isSafeInteger(root.erasureVersion)||!Array.isArray(root.profiles)||!root.profiles.length||root.profiles.length>6||new Set(root.profiles.map(p=>p.profile)).size!==root.profiles.length)throw Error('ARTWORK_RECOVERY_FORMAT_UNSUPPORTED');
  await erasures(journal,id,root.erasureVersion);await currentRemovals(sink,id,root.erasureVersion,root.profiles.map(p=>p.profile));let bytes=0,objects=0,snapshots=0;
  for(const profile of root.profiles){
    if(!uuid(profile.profile)||!Array.isArray(profile.objects)||profile.objects.length>8192||!Array.isArray(profile.snapshots)||profile.snapshots.length>LIMIT.heads||!Array.isArray(profile.heads)||profile.heads.length>LIMIT.heads||profile.heads.some(h=>!uuid(h))||!Array.isArray(profile.tombstones))throw Error('ARTWORK_RECOVERY_FORMAT_UNSUPPORTED');
    validateArtworkManifest({schema:'jems.family-artwork.v1',drawings:[],rigs:[],drafts:[],sketchDrafts:[],sketchTombstones:profile.tombstones,references:[],activeRigId:null});
    const available=new Map<string,ArtworkStoredObject>();
    for(const pointer of profile.objects){const source=await getJson<RecoveryObject>(sink,pointer);
      if(source.schema!=='jems.artwork-recovery-object.v1'||source.family!==id||source.profile!==profile.profile||source.object.schema!=='jems.artwork-object.v1'||!source.object.published||!source.object.admission||source.object.admission.sha256!==source.object.sha256||!['validated-native-sheet','validated-native-crayon','reviewed-external-png','validated-picture-transform'].includes(source.object.admission.kind)||!Number.isSafeInteger(source.object.bytes)||source.object.bytes<45||source.object.bytes>LIMIT.imageBytes||!Array.isArray(source.chunks)||source.chunks.length!==Math.ceil(source.object.bytes/LIMIT.chunkBytes)||available.has(source.object.sha256))throw Error('ARTWORK_RECOVERY_FORMAT_UNSUPPORTED');
      assertStoredArtworkPictureProofs(source.object);
      const hash=createHash('sha256');let size=0;for(const [index,chunk] of source.chunks.entries()){validateRef(chunk);const data=await sink.get(chunk);if(data.length!==Math.min(LIMIT.chunkBytes,source.object.bytes-index*LIMIT.chunkBytes)||data.length!==chunk.bytes||digest(data)!==chunk.sha256)throw Error('ARTWORK_RECOVERY_INTEGRITY_FAILED');hash.update(data);size+=data.length;}
      if(hash.digest('hex')!==source.object.sha256||size!==source.object.bytes)throw Error('ARTWORK_RECOVERY_INTEGRITY_FAILED');available.set(source.object.sha256,source.object);bytes+=size;if(bytes>LIMIT.familyBytes||++objects>8192)throw Error('ARTWORK_RECOVERY_CAPACITY');await erasures(journal,id,root.erasureVersion);
    }
    const ids=new Set<string>();for(const pointer of profile.snapshots){const source=await getJson<RecoverySnapshot>(sink,pointer);if(source.schema!=='jems.artwork-recovery-snapshot.v1'||source.family!==id||source.profile!==profile.profile)throw Error('ARTWORK_RECOVERY_FORMAT_UNSUPPORTED');const m=validateArtworkManifest(source.snapshot.manifest),receipt=source.snapshot.receipt;
      if(receipt.schema!=='jems.artwork-copy-receipt.v1'||receipt.family!==id||receipt.profile!==profile.profile||!uuid(receipt.operation)||receipt.fingerprint!==digest(artworkCanonical(m))||ids.has(receipt.operation)||artworkObjects(m).some(o=>available.get(o.sha256)?.bytes!==o.bytes))throw Error('ARTWORK_RECOVERY_INCOMPLETE');assertArtworkObjectClaims(m,[...available.values()]);ids.add(receipt.operation);snapshots++;
    }
    if(profile.heads.some(h=>!ids.has(h)))throw Error('ARTWORK_RECOVERY_INCOMPLETE');
  }
  return {root,bytes,objects,snapshots};
}

/** Additive, interrupted-attempt-safe restore into already authorized accounts.
 * It never imports a guardian, device cookie, grant, play session or allowance.
 * A completed attempt is returned without replaying over later destination work. */
export async function restoreIndependentArtwork(target:FamilyDirectory,id:string,attempt:string,ref:ArtifactRef,sink:ArtworkRecoveryStore,journal:ArtworkErasureJournal,authorizeExtra:(tx:Documents)=>Promise<unknown>=async()=>{}):Promise<ArtworkRestoreReceipt>{
  if(!uuid(attempt))throw Error('INVALID_ARTWORK_RESTORE');
  const verified=await inspectIndependentArtwork(id,ref,sink,journal),profiles=verified.root.profiles.map(p=>p.profile),authorize=async(tx:Documents)=>{await authorizeArtworkRecovery(target,tx,id,profiles,true);await authorizeExtra(tx);const gate=await tx.get<ArtworkRestoreQuarantine>(artworkQuarantinePath(target,id));if(gate?.schema!=='jems.artwork-restore-quarantine.v1'||gate.family!==id||gate.state!=='quarantined'||gate.erasureVersion!==verified.root.erasureVersion)throw Error('ARTWORK_RESTORE_QUARANTINE_REQUIRED');};
  const receiptPath=target.path(id)+'/artwork-restores/'+attempt;
  const old=await target.db.run(async tx=>{await authorize(tx);return tx.get<ArtworkRestoreReceipt>(receiptPath);},true);if(old){if(old.source!==ref.sha256)throw Error('ARTWORK_OPERATION_REUSED');const current=await currentRemovals(sink,id,verified.root.erasureVersion,profiles);await target.db.run(async tx=>{await authorize(tx);await writeCurrentRemovals(tx,id,profiles,current);});return old;}
  const ledgerPath=artworkRoot(id)+'/metadata/ledger';
  await target.db.run(async tx=>{await authorize(tx);const ledger=await tx.get<ArtworkLedger>(ledgerPath);if(ledger&&ledger.erasureVersion!==verified.root.erasureVersion)throw Error('ARTWORK_ERASURE_CHANGED');if(!ledger)tx.create(ledgerPath,{schema:'jems.artwork-ledger.v1',bytes:0,reservedBytes:0,originals:0,snapshots:0,pending:0,profiles:[],erasureVersion:verified.root.erasureVersion,lastVerifiedAt:null} satisfies ArtworkLedger);});
  for(const profile of verified.root.profiles){
    const p=artworkProfilePath(id,profile.profile);
    const removals=await currentRemovals(sink,id,verified.root.erasureVersion,profiles),currentTombstones=removals.profiles.find(p=>p.profile===profile.profile)!.tombstones;
    await target.db.run(async tx=>{await authorize(tx);const state=await tx.get(p),safe=await tx.get(p+'/restore-safety/'+attempt),identityPath=p+'/metadata/identities',identities=await tx.get<{images:Record<string,string>;rigs:Record<string,string>;tombstones:Record<string,ArtworkSketchTombstone>}>(identityPath)??{images:{},rigs:{},tombstones:{}};
      for(const dead of [...profile.tombstones,...currentTombstones])if(dead.revision>(identities.tombstones[dead.id]?.revision??0))identities.tombstones[dead.id]=dead;if(Buffer.byteLength(JSON.stringify(identities))>512*1024)throw Error('ARTWORK_CAPACITY_REQUIRED');if(!safe)tx.create(p+'/restore-safety/'+attempt,{schema:'jems.artwork-restore-safety.v1',createdAt:Date.now(),state:state??null,source:ref.sha256});tx.set(identityPath,identities);
    });
    for(const pointer of profile.objects){
      await erasures(journal,id,verified.root.erasureVersion);const source=await getJson<RecoveryObject>(sink,pointer),sha=source.object.sha256;
      const object=await target.db.run(async tx=>{
        await authorize(tx);const old=await tx.get<ArtworkStoredObject>(p+'/objects/'+sha),ledger=await tx.get<ArtworkLedger>(ledgerPath)??{schema:'jems.artwork-ledger.v1',bytes:0,reservedBytes:0,originals:0,snapshots:0,pending:0,profiles:[],erasureVersion:verified.root.erasureVersion,lastVerifiedAt:null};
        if(old){if(old.bytes!==source.object.bytes||old.sha256!==sha||!old.published&&old.operation!==attempt)throw Error('ARTWORK_IMMUTABLE_CONFLICT');const pictureProofs=mergeArtworkPictureProofs(old.pictureProofs,source.object.pictureProofs),merged={...old,...(pictureProofs?{pictureProofs}:{})};if(artworkCanonical(merged)!==artworkCanonical(old))tx.set(p+'/objects/'+sha,merged);return merged;}
        if(ledger.bytes+ledger.reservedBytes+source.object.bytes>LIMIT.familyBytes)throw Error('ARTWORK_CAPACITY_REQUIRED');
        const fresh:ArtworkStoredObject={schema:'jems.artwork-object.v1',sha256:source.object.sha256,bytes:source.object.bytes,admission:source.object.admission,...(source.object.pictureProofs?{pictureProofs:source.object.pictureProofs}:{}),verifiedAt:source.object.verifiedAt,operation:attempt,published:false};tx.create(p+'/objects/'+sha,fresh);tx.set(ledgerPath,{...ledger,reservedBytes:ledger.reservedBytes+fresh.bytes});return fresh;
      });
      for(const [index,chunk] of source.chunks.entries()){
        await erasures(journal,id,verified.root.erasureVersion);const bytes=await sink.get(chunk);if(bytes.length!==chunk.bytes||digest(bytes)!==chunk.sha256)throw Error('ARTWORK_RECOVERY_INTEGRITY_FAILED');const part={data:bytes.toString('base64'),bytes:bytes.length,sha256:digest(bytes)},path=p+'/operations/'+object.operation+'/chunks/'+sha+'-'+String(index).padStart(3,'0');
        await target.db.run(async tx=>{await authorize(tx);const old=await tx.get<typeof part>(path);if(old&&artworkCanonical(old)!==artworkCanonical(part))throw Error('ARTWORK_IMMUTABLE_CONFLICT');if(!old)tx.create(path,part);});
      }
    }
    for(const pointer of profile.snapshots){
      await erasures(journal,id,verified.root.erasureVersion);const source=await getJson<RecoverySnapshot>(sink,pointer),snapshot=source.snapshot;
      await target.db.run(async tx=>{
        await authorize(tx);const old=await tx.get<ArtworkStoredSnapshot>(p+'/snapshots/'+snapshot.receipt.operation),ledger=await tx.get<ArtworkLedger>(ledgerPath),state=await tx.get<{heads:string[];snapshots:number;pending:number;latest:ArtworkStoredSnapshot['receipt']|null}>(p)??{heads:[],snapshots:0,pending:0,latest:null};if(!ledger)throw Error('ARTWORK_RECOVERY_INCOMPLETE');
        if(old&&artworkCanonical(old)!==artworkCanonical(snapshot))throw Error('ARTWORK_IMMUTABLE_CONFLICT');
        if(!old&&state.snapshots>=LIMIT.snapshotsPerProfile)throw Error('ARTWORK_CAPACITY_REQUIRED');
        const objects=await Promise.all(artworkObjects(snapshot.manifest).map(o=>tx.get<ArtworkStoredObject>(p+'/objects/'+o.sha256)));if(objects.some(o=>!o?.admission))throw Error('ARTWORK_RECOVERY_INCOMPLETE');assertArtworkObjectClaims(snapshot.manifest,objects as ArtworkStoredObject[]);
        const newObjects=objects.filter((o):o is ArtworkStoredObject=>!!o&&!o.published),addedBytes=newObjects.reduce((n,o)=>n+o.bytes,0),heads=[...new Set([...state.heads,...(profile.heads.includes(snapshot.receipt.operation)?[snapshot.receipt.operation]:[])])];if(heads.length>LIMIT.heads)throw Error('ARTWORK_BRANCH_LIMIT');
        const identityPath=p+'/metadata/identities',identities=await tx.get<{images:Record<string,string>;rigs:Record<string,string>;tombstones:Record<string,ArtworkSketchTombstone>}>(identityPath)??{images:{},rigs:{},tombstones:{}};
        for(const image of snapshot.manifest.drawings){const identity=digest(artworkImageIdentity(image));if(identities.images[image.id]&&identities.images[image.id]!==identity)throw Error('ARTWORK_IMMUTABLE_CONFLICT');identities.images[image.id]=identity;}
        for(const rig of snapshot.manifest.rigs){const identity=digest(artworkCanonical(rig));if(identities.rigs[rig.id]&&identities.rigs[rig.id]!==identity)throw Error('ARTWORK_IMMUTABLE_CONFLICT');identities.rigs[rig.id]=identity;}
        // Restore historic snapshots as history. Current tombstones remain the
        // authority and block an offline client publishing an old live draft.
        for(const dead of snapshot.manifest.sketchTombstones)if(dead.revision>(identities.tombstones[dead.id]?.revision??0))identities.tombstones[dead.id]=dead;
        if(Buffer.byteLength(JSON.stringify(identities))>512*1024)throw Error('ARTWORK_CAPACITY_REQUIRED');
        for(const object of newObjects)tx.set(p+'/objects/'+object.sha256,{...object,published:true});if(!old)tx.create(p+'/snapshots/'+snapshot.receipt.operation,snapshot);tx.set(identityPath,identities);
        tx.set(p,{...state,heads,snapshots:state.snapshots+(old?0:1),latest:state.latest??snapshot.receipt});tx.set(ledgerPath,{...ledger,bytes:ledger.bytes+addedBytes,reservedBytes:ledger.reservedBytes-addedBytes,originals:ledger.originals+newObjects.length,snapshots:ledger.snapshots+(old?0:1),profiles:[...new Set([...ledger.profiles,profile.profile])],lastVerifiedAt:Date.now()});
      });
    }
  }
  await erasures(journal,id,verified.root.erasureVersion);
  const latestRemovals=await currentRemovals(sink,id,verified.root.erasureVersion,profiles);
  const result:ArtworkRestoreReceipt={schema:'jems.artwork-independent-restore.v1',attempt,family:id,source:ref.sha256,completedAt:Date.now(),objects:verified.objects,snapshots:verified.snapshots,bytes:verified.bytes};
  await target.db.run(async tx=>{
    await authorize(tx);const ledger=await tx.get<ArtworkLedger>(ledgerPath);if(!ledger)throw Error('ARTWORK_RECOVERY_INCOMPLETE');const prior=await tx.get<ArtworkRestoreReceipt>(receiptPath);if(prior&&prior.source!==ref.sha256)throw Error('ARTWORK_OPERATION_REUSED');await writeCurrentRemovals(tx,id,profiles,latestRemovals);if(!prior)tx.create(receiptPath,result);
    tx.set(target.path(id)+'/metadata/artwork-health',{schema:'jems.artwork-health.v1',updatedAt:Date.now(),profilesCovered:ledger.profiles.length,snapshots:ledger.snapshots,originals:ledger.originals,bytes:ledger.bytes,pendingCount:ledger.pending,lastVerifiedAt:ledger.lastVerifiedAt,recovery:{state:'verified',lastVerifiedAt:result.completedAt}} satisfies ArtworkHealth);
  });return result;
}
