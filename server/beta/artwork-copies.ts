import {createHash} from 'node:crypto';
import type {IncomingMessage,ServerResponse} from 'node:http';
import {readJsonBody} from '../http-json';
import type {Documents} from './documents';
import type {FamilyDirectory} from './store';
import {activeFamily,uuid,type Family} from './model';
import {exact,metadataSession,metadataParent,metadataPlay} from './access';
import {artworkStorageGrant} from './continuity';
import {ARTWORK_RATE_LIMITS,consumeArtworkRequest,reserveArtworkValidation,releaseArtworkValidation} from './artwork-budget';
import {admitArtwork,admitPictureArtwork,pictureProofKey,pictureRecipeFingerprint,BrowserNativeArtworkVerifier,type NativeArtworkVerifier} from './native-art';
import {ARTWORK_COPY_LIMITS as LIMIT,artworkCanonical,artworkImageIdentity,artworkHash,artworkObjects,validateArtworkManifest,
  type ArtworkObject,type ArtworkManifest,type ArtworkCopyReceipt,type ArtworkCopyStatus,type ArtworkSketchTombstone} from '../../src/family-beta/artwork-contract';

type PictureAdmission=Awaited<ReturnType<typeof admitPictureArtwork>>;
type Admission=Awaited<ReturnType<typeof admitArtwork>>|PictureAdmission;
const artworkReplayVersion = 2;
interface ValidationAttempt {attempts:number;failed?:string;failedWith?:number}
export interface ArtworkStoredObject extends ArtworkObject {schema:'jems.artwork-object.v1';operation:string;published:boolean;admission:Admission|null;verifiedAt:number|null;validation?:ValidationAttempt&{token?:string;expiresAt?:number;pictureKey?:string};pictureProofs?:Record<string,PictureAdmission>;pictureAttempts?:Record<string,ValidationAttempt>}
export interface ArtworkStoredSnapshot {manifest:ArtworkManifest;receipt:ArtworkCopyReceipt;base:string|null}
interface Operation {schema:'jems.artwork-operation.v1';id:string;profile:string;device:string;epoch:string;erasureVersion:number;fingerprint:string;base:string|null;manifest:ArtworkManifest;newObjects:string[];reservedBytes:number;createdAt:number;expiresAt:number;state:'pending'|'committed'|'expired';receipt?:ArtworkCopyReceipt}
interface ProfileState {heads:string[];snapshots:number;pending:number;operations?:number;latest:ArtworkCopyReceipt|null}
interface Identities {images:Record<string,string>;rigs:Record<string,string>;tombstones:Record<string,ArtworkSketchTombstone>}
export interface ArtworkLedger {schema:'jems.artwork-ledger.v1';bytes:number;reservedBytes:number;originals:number;snapshots:number;pending:number;pendingUploads?:{profile:string;operation:string}[];profiles:string[];erasureVersion:number;lastVerifiedAt:number|null}
export interface ArtworkHealth {schema:'jems.artwork-health.v1';updatedAt:number;profilesCovered:number;snapshots:number;originals:number;bytes:number;pendingCount:number;lastVerifiedAt:number|null;recovery:{state:'unknown'|'verified';lastVerifiedAt:number|null}}
export interface ArtworkErasure {schema:'jems.artwork-erasure.v1';family:string;version:number;erasedAt:number;caseId:string;all:true}
const emptyLedger=():ArtworkLedger=>({schema:'jems.artwork-ledger.v1',bytes:0,reservedBytes:0,originals:0,snapshots:0,pending:0,profiles:[],erasureVersion:0,lastVerifiedAt:null});
const emptyProfile=():ProfileState=>({heads:[],snapshots:0,pending:0,latest:null});
const hash=(value:Buffer|string)=>createHash('sha256').update(value).digest('hex');
function requiredNative(manifest:ArtworkManifest,sha256:string):false|'sheet'|'crayon'{const draft=manifest.sketchDrafts.find(row=>row.sha256===sha256);return draft?(draft.sourceKind??'sheet'):false;}
function matchesNative(admission:Admission,required:false|'sheet'|'crayon'){return !required||admission.kind===(required==='crayon'?'validated-native-crayon':'validated-native-sheet');}
function hasPictureProof(object:ArtworkStoredObject,image:ArtworkManifest['drawings'][number]){
  if(!image.pictureTransform||!image.sourceSha256)return false;const proof=object.pictureProofs?.[pictureProofKey(image.sourceSha256,image.pictureTransform)];
  return !!proof&&proof.schema==='jems.artwork-admission.v1'&&proof.kind==='validated-picture-transform'&&proof.renderer==='picture-v1'&&proof.sha256===image.sha256&&proof.parentSha256===image.sourceSha256&&proof.recipeFingerprint===pictureRecipeFingerprint(image.pictureTransform);
}
/** Every claimed derivative relationship needs its own bounded proof even when
 * a different relationship already admitted the same deduplicated PNG bytes. */
export function assertArtworkObjectClaims(manifest:ArtworkManifest,objects:ArtworkStoredObject[]){
  const byHash=new Map(objects.map(object=>[object.sha256,object]));
  for(const draft of manifest.sketchDrafts){const object=byHash.get(draft.sha256);if(!object?.admission||!matchesNative(object.admission,draft.sourceKind??'sheet'))throw Error('ARTWORK_SOURCE_REJECTED');}
  for(const image of manifest.drawings)if(image.pictureTransform){const object=byHash.get(image.sha256),parent=byHash.get(image.sourceSha256!);if(!object||!parent?.admission||!hasPictureProof(object,image))throw Error('ARTWORK_PICTURE_PROOF_REQUIRED');}
}
export function mergeArtworkPictureProofs(a:ArtworkStoredObject['pictureProofs'],b:ArtworkStoredObject['pictureProofs']){
  const merged={...a,...b};for(const key of Object.keys(a??{}))if(b?.[key]&&artworkCanonical(a![key])!==artworkCanonical(b[key]))throw Error('ARTWORK_IMMUTABLE_CONFLICT');
  if(Object.keys(merged).length>LIMIT.pictureProofsPerObject)throw Error('ARTWORK_PICTURE_CAPACITY_REQUIRED');return Object.keys(merged).length?merged:undefined;
}
export function assertStoredArtworkPictureProofs(object:ArtworkStoredObject){
  if(object.pictureProofs!==undefined&&(!object.pictureProofs||typeof object.pictureProofs!=='object'||Array.isArray(object.pictureProofs)||Object.keys(object.pictureProofs).length>LIMIT.pictureProofsPerObject))throw Error('ARTWORK_PICTURE_PROOF_REQUIRED');
  for(const [key,proof] of Object.entries(object.pictureProofs??{}))if(!artworkHash(key)||!proof||proof.schema!=='jems.artwork-admission.v1'||proof.kind!=='validated-picture-transform'||proof.renderer!=='picture-v1'||proof.sha256!==object.sha256||!artworkHash(proof.parentSha256)||!artworkHash(proof.recipeFingerprint)||![proof.width,proof.height].every(n=>Number.isSafeInteger(n)&&n>=1&&n<=1600)||key!==hash(artworkCanonical([proof.parentSha256,proof.recipeFingerprint])))throw Error('ARTWORK_PICTURE_PROOF_REQUIRED');
  if(object.admission?.kind==='validated-picture-transform'&&!Object.values(object.pictureProofs??{}).some(proof=>artworkCanonical(proof)===artworkCanonical(object.admission)))throw Error('ARTWORK_PICTURE_PROOF_REQUIRED');
}
export function artworkRoot(family:string){if(!uuid(family))throw Error('INVALID_FAMILY');return 'factoryArtwork/beta-'+family;}
export function artworkProfilePath(family:string,profile:string){if(!uuid(profile))throw Error('INVALID_ARTWORK_PROFILE');return artworkRoot(family)+'/profiles/'+profile;}
export function artworkErasurePath(environment:string,family:string){if(!/^[-a-z0-9]{1,30}$/.test(environment)||!uuid(family))throw Error('INVALID_FAMILY');return 'factoryArtworkErasures/'+environment+'/families/'+family;}
function paths(id:string,profile:string){const p=artworkProfilePath(id,profile);return {p,ledger:artworkRoot(id)+'/metadata/ledger',operation:(op:string)=>p+'/operations/'+op,object:(sha:string)=>p+'/objects/'+sha,snapshot:(op:string)=>p+'/snapshots/'+op,chunk:(op:string,sha:string,index:number)=>p+'/operations/'+op+'/chunks/'+sha+'-'+String(index).padStart(3,'0')};}
const released=(d:FamilyDirectory)=>d.config.continuity?.enabled===true&&(d.config.continuity as {nativeArtworkCopies?:boolean}).nativeArtworkCopies===true;
function publishHealth(tx:Documents,d:FamilyDirectory,id:string,ledger:ArtworkLedger,now:number){
  const value:ArtworkHealth={schema:'jems.artwork-health.v1',updatedAt:now,profilesCovered:ledger.profiles.length,snapshots:ledger.snapshots,originals:ledger.originals,bytes:ledger.bytes,pendingCount:ledger.pending,lastVerifiedAt:ledger.lastVerifiedAt,recovery:{state:'unknown',lastVerifiedAt:null}};
  tx.set(d.path(id)+'/metadata/artwork-health',value);
}
/** Metadata only. Absence remains unknown, not an invented zero or backup success. */
export async function artworkCopyHealth(tx:Documents,d:FamilyDirectory,id:string):Promise<ArtworkHealth|null>{
  const row=await tx.get<ArtworkHealth>(d.path(id)+'/metadata/artwork-health');return row?.schema==='jems.artwork-health.v1'?row:null;
}
async function assertNotErased(d:FamilyDirectory,tx:Documents,id:string){if(await tx.get(artworkErasurePath(d.config.environment,id)))throw Error('ARTWORK_ERASED');}
async function assertNotQuarantined(d:FamilyDirectory,tx:Documents,id:string){if(await tx.get(d.path(id)+'/metadata/artwork-restore-quarantine'))throw Error('ARTWORK_RESTORE_QUARANTINED');}

export class ArtworkCopies {
  constructor(readonly directory:FamilyDirectory,private key:string,private verifier:NativeArtworkVerifier=new BrowserNativeArtworkVerifier()){}
  private async authorize(tx:Documents,id:string,profile:string,raw:string|undefined,epoch?:string,mode:'play'|'parent'|'session'='play',now=Date.now()){
    const d=this.directory,f=await d.family(tx,id);activeFamily(f,await d.policy(tx));
    if(f.request?.kind==='deletion')throw Error('DELETION_PENDING');
    if(!f.profiles?.includes(profile))throw Error('STORAGE_SCOPE_DENIED');
    const session=mode==='parent'?(await metadataParent(d,tx,f,raw,this.key,now)).session:mode==='session'?await metadataSession(d,tx,f,raw,this.key,now):await metadataPlay(d,tx,f,raw,this.key,now);
    await assertNotErased(d,tx,id);
    await assertNotQuarantined(d,tx,id);
    if(!released(d))throw Error('ARTWORK_COPIES_DISABLED');
    if(!f.capabilities.artwork)throw Error('ARTWORK_CAPABILITY_REQUIRED');
    const grant=await artworkStorageGrant(d,tx,f,profile);
    if(epoch!==undefined&&epoch!==grant.epoch)throw Error('STORAGE_CONSENT_CHANGED');
    return {family:f,session,epoch:grant.epoch};
  }
  async status(id:string,profile:string,raw:string|undefined):Promise<ArtworkCopyStatus>{
    const d=this.directory,p=paths(id,profile);
    return d.db.run(async tx=>{
      const family=await d.family(tx,id);activeFamily(family,await d.policy(tx));await metadataSession(d,tx,family,raw,this.key);await assertNotErased(d,tx,id);await assertNotQuarantined(d,tx,id);
      if(!family.profiles?.includes(profile))throw Error('STORAGE_SCOPE_DENIED');
      let epoch:string|null=null;const enabled=released(d)&&family.capabilities.artwork;
      if(enabled)try{epoch=(await artworkStorageGrant(d,tx,family,profile)).epoch;}catch(e){if(!(e instanceof Error)||!['STORAGE_CONSENT_REQUIRED','STORAGE_DOMAIN_DENIED'].includes(e.message))throw e;}
      // Declining copies never reads original records and never enters an upload.
      const ledger=await tx.get<ArtworkLedger>(p.ledger)??emptyLedger(),state=epoch?await tx.get<ProfileState>(p.p):undefined;
      return {version:1,family:id,profile,enabled,consented:epoch!==null,epoch,heads:state?.heads??[],erasureVersion:ledger.erasureVersion,bytes:ledger.bytes,reservedBytes:ledger.reservedBytes,capacityBytes:LIMIT.familyBytes,latest:state?.latest??null};
    },true);
  }
  async begin(id:string,raw:string|undefined,input:Record<string,unknown>,now=Date.now()){
    exact(input,['profile','operation','epoch','base','manifest']);const {profile,operation,epoch,base}=input;
    if(!uuid(profile)||!uuid(operation)||typeof epoch!=='string'||base!==null&&!uuid(base))throw Error('INVALID_ARTWORK_REQUEST');
    const manifest=validateArtworkManifest(input.manifest),fingerprint=hash(artworkCanonical(manifest)),objects=artworkObjects(manifest),d=this.directory,p=paths(id,profile);
    return d.db.run(async tx=>{
      const auth=await this.authorize(tx,id,profile,raw,epoch,'play',now),prior=await tx.get<Operation>(p.operation(operation));
      if(prior){if(prior.fingerprint!==fingerprint||prior.base!==base||prior.device!==auth.session.deviceId||prior.epoch!==epoch)throw Error('ARTWORK_OPERATION_REUSED');return {operation,state:prior.state,fingerprint,upload:prior.newObjects,receipt:prior.receipt??null};}
      const [ledger,state,parent]=await Promise.all([tx.get<ArtworkLedger>(p.ledger),tx.get<ProfileState>(p.p),base?tx.get<ArtworkStoredSnapshot>(p.snapshot(base)):undefined]);
      const count=ledger??emptyLedger(),head=state??emptyProfile();
      if(base&&!parent)throw Error('ARTWORK_BASE_UNAVAILABLE');
      if(head.pending>=LIMIT.pendingPerProfile||head.snapshots>=LIMIT.snapshotsPerProfile||(head.operations??head.snapshots)>=LIMIT.operationsPerProfile||(count.pendingUploads?.length??0)>=LIMIT.pendingPerFamily)throw Error('ARTWORK_CAPACITY_REQUIRED');
      const existing=await Promise.all(objects.map(o=>tx.get<ArtworkStoredObject>(p.object(o.sha256))));
      const fresh=objects.filter((o,i)=>{const old=existing[i];if(old&&old.bytes!==o.bytes)throw Error('ARTWORK_INTEGRITY_FAILED');if(old&&!old.published)throw Error('ARTWORK_OBJECT_PENDING');return !old;});
      const reserve=fresh.reduce((n,o)=>n+o.bytes,0);
      if(count.bytes+count.reservedBytes+reserve>LIMIT.familyBytes)throw Error('ARTWORK_CAPACITY_REQUIRED');
      const op:Operation={schema:'jems.artwork-operation.v1',id:operation,profile,device:auth.session.deviceId!,epoch,erasureVersion:count.erasureVersion,fingerprint,base,manifest,newObjects:fresh.map(o=>o.sha256),reservedBytes:reserve,createdAt:now,expiresAt:now+LIMIT.lifetimeMs,state:'pending'};
      for(const object of fresh)tx.create(p.object(object.sha256),{schema:'jems.artwork-object.v1',...object,operation,published:false,admission:null,verifiedAt:null} satisfies ArtworkStoredObject);
      tx.create(p.operation(operation),op);tx.set(p.p,{...head,pending:head.pending+1,operations:(head.operations??head.snapshots)+1});const next={...count,reservedBytes:count.reservedBytes+reserve,pending:count.pending+1,pendingUploads:[...(count.pendingUploads??[]),{profile,operation}]};tx.set(p.ledger,next);publishHealth(tx,d,id,next,now);
      return {operation,state:'pending' as const,fingerprint,upload:op.newObjects,receipt:null};
    });
  }
  private async operation(tx:Documents,id:string,profile:string,operation:string,raw:string|undefined,epoch:string,now=Date.now()){
    const auth=await this.authorize(tx,id,profile,raw,epoch,'play',now),p=paths(id,profile),op=await tx.get<Operation>(p.operation(operation)),ledger=await tx.get<ArtworkLedger>(p.ledger);
    if(!op||op.device!==auth.session.deviceId||op.profile!==profile||op.epoch!==epoch)throw Error('ARTWORK_OPERATION_UNAVAILABLE');
    if(!ledger||op.erasureVersion!==ledger.erasureVersion)throw Error('ARTWORK_ERASED');
    if(op.state==='expired'||op.state==='pending'&&op.expiresAt<=now)throw Error('ARTWORK_OPERATION_EXPIRED');return {op,auth,ledger,p};
  }
  async chunk(id:string,raw:string|undefined,input:Record<string,unknown>){
    exact(input,['profile','operation','epoch','sha256','index','data']);const {profile,operation,epoch,sha256,index,data}=input;
    if(!uuid(profile)||!uuid(operation)||typeof epoch!=='string'||!artworkHash(sha256)||!Number.isSafeInteger(index)||Number(index)<0||typeof data!=='string'||data.length>Math.ceil(LIMIT.chunkBytes/3)*4||!/^[A-Za-z0-9+/]+={0,2}$/.test(data))throw Error('INVALID_ARTWORK_CHUNK');
    const bytes=Buffer.from(data,'base64');if(bytes.toString('base64')!==data)throw Error('INVALID_ARTWORK_CHUNK');
    return this.directory.db.run(async tx=>{
      const {op,p}=await this.operation(tx,id,profile,operation,raw,epoch);if(op.state!=='pending')return {stored:false,committed:true};
      const object=await tx.get<ArtworkStoredObject>(p.object(sha256));
      if(!object||object.operation!==operation||object.published||!op.newObjects.includes(sha256))throw Error('ARTWORK_OBJECT_UNAVAILABLE');
      const expected=Math.min(LIMIT.chunkBytes,object.bytes-Number(index)*LIMIT.chunkBytes);if(expected<=0||expected!==bytes.length)throw Error('INVALID_ARTWORK_CHUNK');
      const path=p.chunk(operation,sha256,Number(index)),prior=await tx.get<{data:string}>(path);
      if(prior&&prior.data!==data)throw Error('ARTWORK_IMMUTABLE_CONFLICT');if(!prior)tx.create(path,{data,sha256:hash(bytes),bytes:bytes.length});return {stored:true};
    });
  }
  async verify(id:string,raw:string|undefined,input:Record<string,unknown>){
    exact(input,Object.hasOwn(input,'drawing')?['profile','operation','epoch','sha256','drawing']:['profile','operation','epoch','sha256']);const {profile,operation,epoch,sha256,drawing}=input;
    if(!uuid(profile)||!uuid(operation)||typeof epoch!=='string'||!artworkHash(sha256)||drawing!==undefined&&typeof drawing!=='string')throw Error('INVALID_ARTWORK_REQUEST');
    const d=this.directory,start=await d.db.run(async tx=>{
      const context=await this.operation(tx,id,profile,operation,raw,epoch),object=await tx.get<ArtworkStoredObject>(context.p.object(sha256));
      if(!object||!artworkObjects(context.op.manifest).some(x=>x.sha256===sha256))throw Error('ARTWORK_OBJECT_UNAVAILABLE');
      const image=drawing===undefined?null:context.op.manifest.drawings.find(image=>image.id===drawing&&image.sha256===sha256&&image.pictureTransform);
      if(drawing!==undefined&&!image)throw Error('INVALID_ARTWORK_REQUEST');
      const pictureKey=image?pictureProofKey(image.sourceSha256!,image.pictureTransform!):null;
      if(image&&requiredNative(context.op.manifest,sha256))throw Error('ARTWORK_SOURCE_REJECTED');
      if(image?hasPictureProof(object,image):!!object.admission){
        if(!image&&!matchesNative(object.admission!,requiredNative(context.op.manifest,sha256)))throw Error('ARTWORK_SOURCE_REJECTED');
        return {op:context.op,auth:context.auth,object,image,pictureKey,parent:null,lease:null};
      }
      if(context.op.state!=='pending'||!object.published&&object.operation!==operation)throw Error('ARTWORK_OPERATION_UNAVAILABLE');
      const parent=image?await tx.get<ArtworkStoredObject>(context.p.object(image.sourceSha256!)):null;
      if(image&&(!parent?.admission||parent.sha256!==image.sourceSha256||!parent.published&&parent.operation!==operation))throw Error('ARTWORK_TRANSFORM_SOURCE_UNAVAILABLE');
      const attempt=pictureKey?object.pictureAttempts?.[pictureKey]:object.validation;
      if(attempt?.failed && attempt.failedWith===artworkReplayVersion)throw Error(attempt.failed);
      if(object.validation?.token&&(object.validation.expiresAt??0)>Date.now())throw Error('ARTWORK_VALIDATION_BUSY');
      if((attempt?.attempts??0)>=ARTWORK_RATE_LIMITS.attemptsPerObject)throw Error('ARTWORK_VALIDATION_ATTEMPTS_REQUIRED');
      if(pictureKey&&new Set([...Object.keys(object.pictureProofs??{}),...Object.keys(object.pictureAttempts??{}),pictureKey]).size>LIMIT.pictureProofsPerObject)throw Error('ARTWORK_PICTURE_CAPACITY_REQUIRED');
      const lease=await reserveArtworkValidation(d,tx,id,context.auth.session.deviceId!,profile,sha256),counter={attempts:(attempt?.attempts??0)+1};
      const leaseMetadata={token:lease.token,expiresAt:lease.expiresAt},validation=pictureKey?{attempts:object.validation?.attempts??0,...(object.validation?.failed?{failed:object.validation.failed}:{}),...(object.validation?.failedWith?{failedWith:object.validation.failedWith}:{}),pictureKey,...leaseMetadata}:{...counter,...leaseMetadata};
      tx.set(context.p.object(sha256),{...object,validation,...(pictureKey?{pictureAttempts:{...object.pictureAttempts,[pictureKey]:counter}}:{})});
      return {op:context.op,auth:context.auth,object,image,pictureKey,parent,lease};
    });
    if(!start.lease)return {verified:true,sha256};
    try{
      const authorize=(tx:Documents)=>this.operation(tx,id,profile,operation,raw,epoch),bytes=await this.bytes(id,profile,start.object,authorize);
      const admission=start.image?await admitPictureArtwork(bytes,await this.bytes(id,profile,start.parent!,authorize),start.image.pictureTransform!,this.verifier):await admitArtwork(bytes,start.auth.family.approvedArt??[],this.verifier,requiredNative(start.op.manifest,sha256));
      return await d.db.run(async tx=>{
        const {op,p,auth}=await this.operation(tx,id,profile,operation,raw,epoch),object=await tx.get<ArtworkStoredObject>(p.object(sha256)),parent=start.image?await tx.get<ArtworkStoredObject>(p.object(start.image.sourceSha256!)):null;
        if(!object||!object.published&&object.operation!==operation||object.bytes!==bytes.length||op.state!=='pending')throw Error('ARTWORK_OPERATION_UNAVAILABLE');
        if(start.image&&(!parent?.admission||!parent.published&&parent.operation!==operation))throw Error('ARTWORK_TRANSFORM_SOURCE_UNAVAILABLE');
        if(object.validation?.token!==start.lease!.token||(object.validation?.expiresAt??0)<=Date.now())throw Error('ARTWORK_VALIDATION_LEASE_LOST');
        if(admission.kind==='reviewed-external-png'&&!auth.family.approvedArt?.includes(sha256))throw Error('ART_REVIEW_REQUIRED');
        if(parent?.admission?.kind==='reviewed-external-png'&&!parent.published&&!auth.family.approvedArt?.includes(parent.sha256))throw Error('ART_REVIEW_REQUIRED');
        const {token:_token,expiresAt:_expires,pictureKey:_key,...validation}=object.validation!;
        await releaseArtworkValidation(d,tx,id,start.lease!.token);
        tx.set(p.object(sha256),{...object,admission:object.admission??admission,verifiedAt:object.verifiedAt??Date.now(),validation,...(start.pictureKey?{pictureProofs:{...object.pictureProofs,[start.pictureKey]:admission as PictureAdmission}}:{})});
        return {verified:true,sha256};
      });
    }catch(error){
      // Erasure prevents a late completion from recreating metadata. A refused
      // recipe is cached separately so it cannot poison a different valid proof.
      await d.db.run(async tx=>{
        if(await tx.get(artworkErasurePath(d.config.environment,id)))return;
        const p=paths(id,profile),object=await tx.get<ArtworkStoredObject>(p.object(sha256));await releaseArtworkValidation(d,tx,id,start.lease!.token);
        if(object&&object.validation?.token===start.lease!.token){
          const code=error instanceof Error?error.message:'',failed=/^ARTWORK_SOURCE_(MISMATCH|REJECTED)$/.test(code)?{failed:code,failedWith:artworkReplayVersion}:{};
          const {token:_token,expiresAt:_expires,pictureKey:_key,...validation}=object.validation;
          tx.set(p.object(sha256),{...object,validation:{...validation,...(!start.pictureKey?failed:{})},...(start.pictureKey?{pictureAttempts:{...object.pictureAttempts,[start.pictureKey]:{...object.pictureAttempts![start.pictureKey],...failed}}}:{})});
        }
      }).catch(()=>{});throw error;
    }
  }
  /** Each read is independently reauthorized. At most one <=5 MiB original is
   * assembled outside a transaction; original chunks are immutable. */
  async bytes(id:string,profile:string,object:ArtworkStoredObject,authorize:(tx:Documents)=>Promise<unknown>):Promise<Buffer>{
    const p=paths(id,profile),parts:Buffer[]=[];
    for(let index=0;index<Math.ceil(object.bytes/LIMIT.chunkBytes);index++){
      const part=await this.directory.db.run(async tx=>{await authorize(tx);return tx.get<{data:string;sha256:string;bytes:number}>(p.chunk(object.operation,object.sha256,index));},true);
      if(!part)throw Error('ARTWORK_INCOMPLETE');const bytes=Buffer.from(part.data,'base64');if(bytes.toString('base64')!==part.data||bytes.length!==part.bytes||hash(bytes)!==part.sha256)throw Error('ARTWORK_INTEGRITY_FAILED');parts.push(bytes);
    }
    const result=Buffer.concat(parts);if(result.length!==object.bytes||hash(result)!==object.sha256)throw Error('ARTWORK_INTEGRITY_FAILED');return result;
  }
  async commit(id:string,raw:string|undefined,input:Record<string,unknown>){
    exact(input,['profile','operation','epoch']);const {profile,operation,epoch}=input;if(!uuid(profile)||!uuid(operation)||typeof epoch!=='string')throw Error('INVALID_ARTWORK_REQUEST');
    const d=this.directory;
    return d.db.run(async tx=>{
      const {op,p,ledger,auth}=await this.operation(tx,id,profile,operation,raw,epoch);
      if(op.state==='committed')return op.receipt!;
      const objects=await Promise.all(artworkObjects(op.manifest).map(o=>tx.get<ArtworkStoredObject>(p.object(o.sha256)))),state=await tx.get<ProfileState>(p.p)??emptyProfile();
      const identities=await tx.get<Identities>(p.p+'/metadata/identities')??{images:{},rigs:{},tombstones:{}};
      if(objects.some((object,i)=>!object?.admission||object.bytes!==artworkObjects(op.manifest)[i].bytes||!object.published&&object.operation!==operation))throw Error('ARTWORK_INCOMPLETE');
      assertArtworkObjectClaims(op.manifest,objects as ArtworkStoredObject[]);
      if(objects.some(object=>object!.admission!.kind==='reviewed-external-png'&&!object!.published&&!auth.family.approvedArt?.includes(object!.sha256)))throw Error('ART_REVIEW_REQUIRED');
      // Original/rig identities may never be rebound to different immutable data.
      // The bounded identity map retains immutable bindings and tombstones
      // across every branch. Do not re-read 16 full manifests in one database
      // transaction: at the maximum manifest size that would approach 10 MiB.
      for(const image of op.manifest.drawings){const identity=hash(artworkImageIdentity(image));if(identities.images[image.id]&&identities.images[image.id]!==identity)throw Error('ARTWORK_IMMUTABLE_CONFLICT');identities.images[image.id]=identity;}
      for(const rig of op.manifest.rigs){const identity=hash(artworkCanonical(rig));if(identities.rigs[rig.id]&&identities.rigs[rig.id]!==identity)throw Error('ARTWORK_IMMUTABLE_CONFLICT');identities.rigs[rig.id]=identity;}
      for(const dead of op.manifest.sketchTombstones)if(dead.revision>(identities.tombstones[dead.id]?.revision??0))identities.tombstones[dead.id]=dead;
      // Removal closes the identity, not just earlier revision numbers. A
      // concurrent unfinished version must be preserved under a fresh ID.
      for(const draft of op.manifest.sketchDrafts)if(Object.hasOwn(identities.tombstones,draft.id))throw Error('ARTWORK_DRAFT_REMOVED');
      if(Buffer.byteLength(JSON.stringify(identities))>512*1024)throw Error('ARTWORK_CAPACITY_REQUIRED');
      const heads=[...state.heads.filter(h=>h!==op.base),operation];if(heads.length>LIMIT.heads)throw Error('ARTWORK_BRANCH_LIMIT');
      const verifiedAt=Date.now(),receipt:ArtworkCopyReceipt={schema:'jems.artwork-copy-receipt.v1',operation,family:id,profile,fingerprint:op.fingerprint,epoch,erasureVersion:ledger.erasureVersion,verifiedAt,objects:objects.length,bytes:objects.reduce((n,o)=>n+o!.bytes,0),heads,branched:heads.length>1};
      for(const object of objects)if(!object!.published)tx.set(p.object(object!.sha256),{...object!,published:true});
      tx.create(p.snapshot(operation),{manifest:op.manifest,receipt,base:op.base} satisfies ArtworkStoredSnapshot);
      tx.set(p.p+'/metadata/identities',identities);
      tx.set(p.operation(operation),{...op,state:'committed',receipt});tx.set(p.p,{...state,heads,snapshots:state.snapshots+1,pending:state.pending-1,latest:receipt});
      const next={...ledger,bytes:ledger.bytes+op.reservedBytes,reservedBytes:ledger.reservedBytes-op.reservedBytes,originals:ledger.originals+op.newObjects.length,snapshots:ledger.snapshots+1,pending:ledger.pending-1,pendingUploads:(ledger.pendingUploads??[]).filter(p=>p.operation!==operation||p.profile!==profile),profiles:[...new Set([...ledger.profiles,profile])],lastVerifiedAt:verifiedAt};
      tx.set(p.ledger,next);publishHealth(tx,d,id,next,verifiedAt);return receipt;
    });
  }
  async lookup(id:string,raw:string|undefined,input:Record<string,unknown>){
    exact(input,['profile','operation','epoch']);const {profile,operation,epoch}=input;if(!uuid(profile)||!uuid(operation)||typeof epoch!=='string')throw Error('INVALID_ARTWORK_REQUEST');
    return this.directory.db.run(async tx=>{const auth=await this.authorize(tx,id,profile,raw,epoch,'session'),op=await tx.get<Operation>(paths(id,profile).operation(operation));if(op&&op.device!==auth.session.deviceId)throw Error('ARTWORK_OPERATION_UNAVAILABLE');return {state:op?.state==='pending'&&op.expiresAt<=Date.now()?'expired':op?.state??'missing',fingerprint:op?.fingerprint??null,receipt:op?.receipt??null};},true);
  }
  async cancel(id:string,raw:string|undefined,input:Record<string,unknown>){
    exact(input,['profile','operation']);const {profile,operation}=input;if(!uuid(profile)||!uuid(operation))throw Error('INVALID_ARTWORK_REQUEST');const d=this.directory,p=paths(id,profile),now=Date.now();
    const terminal=await d.db.run(async tx=>{const f=await d.family(tx,id);activeFamily(f,await d.policy(tx));const session=await metadataSession(d,tx,f,raw,this.key);if(!f.profiles?.includes(profile))throw Error('STORAGE_SCOPE_DENIED');const op=await tx.get<Operation>(p.operation(operation));if(!op)return true;if(op.device!==session.deviceId)await metadataParent(d,tx,f,raw,this.key);if(op.state==='committed')return true;tx.set(p.operation(operation),{...op,expiresAt:now});return false;});
    if(!terminal)await expireArtworkUpload(d,id,profile,operation,now);return {cancelled:!terminal};
  }
  async list(id:string,raw:string|undefined,input:Record<string,unknown>){
    exact(input,['profile','after']);const {profile,after}=input;if(!uuid(profile)||typeof after!=='string'||after.length>1600)throw Error('INVALID_ARTWORK_REQUEST');
    let cursor:{after:string;seen:string[]}|null=null;
    if(after){try{cursor=JSON.parse(Buffer.from(after,'base64url').toString('utf8'));exact(cursor,['after','seen']);if(typeof cursor!.after!=='string'||cursor!.after&&!uuid(cursor!.after)||!Array.isArray(cursor!.seen)||cursor!.seen.length>LIMIT.heads||cursor!.seen.some(id=>!uuid(id)))throw Error();}catch{throw Error('INVALID_ARTWORK_REQUEST');}}
    return this.directory.db.run(async tx=>{
      await this.authorize(tx,id,profile,raw,undefined,'parent');const p=paths(id,profile),state=await tx.get<ProfileState>(p.p)??emptyProfile(),seen=cursor?.seen??state.heads;
      if(seen.length>LIMIT.heads)throw Error('ARTWORK_INCOMPLETE');
      const heads=cursor?[]:(await Promise.all(seen.map(head=>tx.get<ArtworkStoredSnapshot>(p.snapshot(head))))).filter((row):row is ArtworkStoredSnapshot=>!!row).map(row=>row.receipt).sort((a,b)=>a.operation===state.latest?.operation?-1:b.operation===state.latest?.operation?1:b.verifiedAt-a.verifiedAt);
      const limit=Math.max(0,8-heads.length),rows=limit?await tx.page<ArtworkStoredSnapshot>(p.p+'/snapshots',cursor?.after??'',limit):[];
      const copies=[...heads,...rows.filter(row=>!seen.includes(row.id)).map(row=>row.value.receipt)];
      const more=limit?rows.length===limit:state.snapshots>heads.length;
      const next=more?Buffer.from(JSON.stringify({after:rows.at(-1)?.id??cursor?.after??'',seen})).toString('base64url'):null;
      return {copies,next};
    },true);
  }
  async receipt(id:string,raw:string|undefined,input:Record<string,unknown>){
    exact(input,['profile','snapshot','epoch']);const {profile,snapshot,epoch}=input;if(!uuid(profile)||!uuid(snapshot)||typeof epoch!=='string')throw Error('INVALID_ARTWORK_REQUEST');
    return this.directory.db.run(async tx=>{await this.authorize(tx,id,profile,raw,epoch,'session');const copy=await tx.get<ArtworkStoredSnapshot>(paths(id,profile).snapshot(snapshot));return {receipt:copy?.receipt??null};},true);
  }
  async read(id:string,raw:string|undefined,input:Record<string,unknown>){
    exact(input,['profile','snapshot']);const {profile,snapshot}=input;if(!uuid(profile)||!uuid(snapshot))throw Error('INVALID_ARTWORK_REQUEST');
    return this.directory.db.run(async tx=>{await this.authorize(tx,id,profile,raw,undefined,'parent');const p=paths(id,profile),result=await tx.get<ArtworkStoredSnapshot>(p.snapshot(snapshot)),identities=await tx.get<Identities>(p.p+'/metadata/identities');if(!result)throw Error('ARTWORK_COPY_UNAVAILABLE');return {...result,currentTombstones:Object.values(identities?.tombstones??{})};},true);
  }
  async readChunk(id:string,raw:string|undefined,input:Record<string,unknown>){
    exact(input,['profile','snapshot','sha256','index']);const {profile,snapshot,sha256,index}=input;if(!uuid(profile)||!uuid(snapshot)||!artworkHash(sha256)||!Number.isSafeInteger(index)||Number(index)<0)throw Error('INVALID_ARTWORK_REQUEST');
    return this.directory.db.run(async tx=>{
      await this.authorize(tx,id,profile,raw,undefined,'parent');const p=paths(id,profile),copy=await tx.get<ArtworkStoredSnapshot>(p.snapshot(snapshot));
      if(!copy||!artworkObjects(copy.manifest).some(o=>o.sha256===sha256))throw Error('ARTWORK_COPY_UNAVAILABLE');const object=await tx.get<ArtworkStoredObject>(p.object(sha256));
      if(!object?.published||!object.admission||Number(index)>=Math.ceil(object.bytes/LIMIT.chunkBytes))throw Error('ARTWORK_INCOMPLETE');const part=await tx.get(p.chunk(object.operation,sha256,Number(index)));if(!part)throw Error('ARTWORK_INCOMPLETE');return part;
    },true);
  }
  async request(id:string,raw:string|undefined,path:string,input:unknown){
    if(!input||typeof input!=='object')throw Error('INVALID_ARTWORK_REQUEST');const body=input as Record<string,unknown>;
    if(!uuid(body.profile))throw Error('INVALID_ARTWORK_REQUEST');
    await this.directory.db.run(async tx=>{const d=this.directory,f=await d.family(tx,id);activeFamily(f,await d.policy(tx));const session=await metadataSession(d,tx,f,raw,this.key);await assertNotErased(d,tx,id);if(!f.profiles?.includes(body.profile as string))throw Error('STORAGE_SCOPE_DENIED');await consumeArtworkRequest(d,tx,id,session.deviceId!);});
    if(path==='/v1/artwork/status'){exact(body,['profile']);if(!uuid(body.profile))throw Error('INVALID_ARTWORK_REQUEST');return this.status(id,body.profile,raw);}
    const methods={'begin':this.begin,'chunk':this.chunk,'verify':this.verify,'commit':this.commit,'lookup':this.lookup,'cancel':this.cancel,'receipt':this.receipt,'list':this.list,'read':this.read,'read-chunk':this.readChunk};
    const name=path.slice('/v1/artwork/'.length);if(!Object.hasOwn(methods,name))throw Error('NOT_FOUND');return methods[name as keyof typeof methods].call(this,id,raw,body);
  }
}

/** Same original/rig IDs remain immutable across branches. Mutable labels and
 * distinct draft revisions may differ; every branch stays independently kept. */
export function assertCompatibleArtwork(a:ArtworkManifest,b:ArtworkManifest,checkRemovedDrafts=true){
  const drawings=new Map(a.drawings.map(d=>[d.id,d])),rigs=new Map(a.rigs.map(r=>[r.id,r]));
  for(const image of b.drawings){const prior=drawings.get(image.id);if(prior&&artworkImageIdentity(prior)!==artworkImageIdentity(image))throw Error('ARTWORK_IMMUTABLE_CONFLICT');}
  for(const rig of b.rigs){const prior=rigs.get(rig.id);if(prior&&artworkCanonical(prior)!==artworkCanonical(rig))throw Error('ARTWORK_IMMUTABLE_CONFLICT');}
  const deleted=new Set(a.sketchTombstones.map(t=>t.id));if(checkRemovedDrafts)for(const draft of b.sketchDrafts)if(deleted.has(draft.id))throw Error('ARTWORK_DRAFT_REMOVED');
}

/** Expiry is fenced before cleanup. It cannot race a late publish, delete a
 * published original or turn an old request into a newly admitted operation. */
export async function expireArtworkUpload(d:FamilyDirectory,id:string,profile:string,operation:string,now=Date.now()){
  if(!uuid(operation))throw Error('INVALID_ARTWORK_REQUEST');const p=paths(id,profile);
  const expired=await d.db.run(async tx=>{
    await assertNotErased(d,tx,id);
    const op=await tx.get<Operation>(p.operation(operation));if(!op||op.schema!=='jems.artwork-operation.v1'||op.state==='committed'||op.expiresAt>now)return null;
    const ledger=await tx.get<ArtworkLedger>(p.ledger),state=await tx.get<ProfileState>(p.p);if(!ledger||!state)throw Error('ARTWORK_INCOMPLETE');
    const objects=await Promise.all(op.newObjects.map(sha=>tx.get<ArtworkStoredObject>(p.object(sha))));
    if(objects.some(o=>o?.published))throw Error('ARTWORK_CLEANUP_REFERENCE_REQUIRED');
    if(op.state==='pending'){const next={...ledger,reservedBytes:ledger.reservedBytes-op.reservedBytes,pending:ledger.pending-1};tx.set(p.ledger,next);tx.set(p.p,{...state,pending:state.pending-1});publishHealth(tx,d,id,next,now);}
    for(const sha of op.newObjects)tx.delete(p.object(sha));tx.set(p.operation(operation),{...op,state:'expired',manifest:{...op.manifest,drawings:[],rigs:[],drafts:[],sketchDrafts:[],sketchTombstones:[],references:[],activeRigId:null},newObjects:[],reservedBytes:0});return true;
  });
  if(!expired)return false;
  // Sixteen 192 KiB chunks are at most 4 MiB once base64 encoded. Keep cleanup
  // comfortably inside the database's 10 MiB transaction request ceiling.
  for(;;){const removed=await d.db.run(async tx=>{await assertNotErased(d,tx,id);const op=await tx.get<Operation>(p.operation(operation));if(op?.state!=='expired')throw Error('ARTWORK_CLEANUP_REFERENCE_REQUIRED');const rows=await tx.page(p.operation(operation)+'/chunks','',16);for(const row of rows)tx.delete(p.operation(operation)+'/chunks/'+row.id);return rows.length;});if(!removed)break;}
  await d.db.run(async tx=>{await assertNotErased(d,tx,id);const ledger=await tx.get<ArtworkLedger>(p.ledger);if(!ledger)throw Error('ARTWORK_INCOMPLETE');tx.set(p.ledger,{...ledger,pendingUploads:(ledger.pendingUploads??[]).filter(p=>p.profile!==profile||p.operation!==operation)});});
  return true;
}

/** Existing authenticated scheduler invokes a finite metadata index, including
 * withdrawn-consent/lost-device stages. Cleanup grants no copying authority. */
export async function reconcileArtworkUploads(d:FamilyDirectory,id:string,now=Date.now()){
  const uploads=await d.db.run(async tx=>{await assertNotErased(d,tx,id);return (await tx.get<ArtworkLedger>(artworkRoot(id)+'/metadata/ledger'))?.pendingUploads??[];},true);
  if(uploads.length>LIMIT.pendingPerFamily)throw Error('ARTWORK_CLEANUP_REFERENCE_REQUIRED');
  // At most four complete operations per tick; the rest remain indexed for the
  // next tick. A failed cleanup retains its index and resumes from remaining chunks.
  let cleaned=0;for(const item of uploads){if(cleaned>=4)break;if(await expireArtworkUpload(d,id,item.profile,item.operation,now))cleaned++;}return cleaned;
}

export async function artworkHttp(service:ArtworkCopies,id:string,raw:string|undefined,req:IncomingMessage,res:ServerResponse){
  if(req.method!=='POST')throw Error('FORBIDDEN');const input=await readJsonBody(req,768*1024,{invalidJsonError:'INVALID_ARTWORK_REQUEST'});
  const result=await service.request(id,raw,new URL(req.url!,'https://unused.invalid').pathname,input);res.writeHead(200,{'Content-Type':'application/json; charset=utf-8'});res.end(JSON.stringify(result));
}

/** Invoked only inside the existing approved privacy-export authorization.
 * Withdrawal of optional copying does not hide the family's retained records. */
export async function exportArtworkPage(tx:Documents,d:FamilyDirectory,f:Family,input:Record<string,unknown>){
  exact(input,['profile','kind','after','operation']);const {profile,kind,after,operation}=input;
  if(typeof kind!=='string'||typeof after!=='string'||after&&!/^[A-Za-z0-9_-]{1,160}$/.test(after)||operation!==null&&!uuid(operation))throw Error('INVALID_ARTWORK_EXPORT');
  let collection:string;
  if(kind==='family-metadata'){
    if(profile!==null||operation!==null)throw Error('INVALID_ARTWORK_EXPORT');const keys=['artwork-budget','artwork-health','artwork-recovery-location','artwork-recovery-schedule','artwork-restore-quarantine'].filter(key=>key>after).slice(0,2),records=await Promise.all(keys.map(async id=>({id,value:await tx.get(d.path(f.id)+'/metadata/'+id)})));return {rows:records.filter(row=>row.value!==undefined),next:keys.length===2?keys.at(-1)!:null};
  }
  if(kind==='ledger'){if(profile!==null||operation!==null)throw Error('INVALID_ARTWORK_EXPORT');collection=artworkRoot(f.id)+'/metadata';}
  else if(['recovery','restores'].includes(kind)){if(profile!==null||operation!==null)throw Error('INVALID_ARTWORK_EXPORT');collection=d.path(f.id)+'/'+(kind==='recovery'?'artwork-recovery':'artwork-restores');}
  else {
    if(!uuid(profile)||!f.profiles?.includes(profile))throw Error('STORAGE_SCOPE_DENIED');const p=artworkProfilePath(f.id,profile);
    if(kind==='chunks'){if(!uuid(operation))throw Error('INVALID_ARTWORK_EXPORT');collection=p+'/operations/'+operation+'/chunks';}
    else{if(!['snapshots','objects','operations','metadata','restore-safety'].includes(kind)||operation!==null)throw Error('INVALID_ARTWORK_EXPORT');collection=p+'/'+kind;}
  }
  const rows=await tx.page(collection,after,2);return {rows:rows.map(row=>({id:row.id,value:row.value})),next:rows.length===2?rows.at(-1)!.id:null};
}
