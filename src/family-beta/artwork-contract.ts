import {validateAssembly} from '../drawing/model';
import {parsePictureTransform} from '../drawing/picture-transform';
import type {PortableDrawing, PortableRig, PortableDraft} from '../drawing/transfer';

/** A deliberately bounded, data-only native-art contract. The server separately
 * validates each exact original. A native label is never an admission proof. */
export const ARTWORK_COPY_LIMITS = Object.freeze({
  imageBytes: 5 * 1024 * 1024, chunkBytes: 192 * 1024, objects: 256,
  manifestBytes: 512 * 1024, snapshotBytes: 64 * 1024 * 1024,
  familyBytes: 512 * 1024 * 1024, pendingPerProfile: 4, pendingPerFamily:24,
  snapshotsPerProfile: 4096, operationsPerProfile:8192, heads: 16, pictureProofsPerObject:16, lifetimeMs: 24 * 60 * 60 * 1000,
});
export interface ArtworkObject {sha256:string;bytes:number}
export type ArtworkImage = Omit<PortableDrawing,'data'> & {bytes:number};
export interface ArtworkSketch extends ArtworkObject {
  schema:'jems.sketch-draft.v1';id:string;revision:number;name:string;category:string;
  createdAt:string;updatedAt:string;sourceId?:string;sourceSha256?:string;sourceKind?:'crayon';
}
export interface ArtworkSketchTombstone {
  schema:'jems.sketch-tombstone.v1';id:string;revision:number;deletedAt:string;reason:'discarded'|'kept';keptDrawingId?:string;
}
export interface ArtworkReference {targetKind:'scene'|'game';targetId:string;drawingId:string;rigId?:string}
export interface ArtworkManifest {
  schema:'jems.family-artwork.v1';drawings:ArtworkImage[];rigs:PortableRig[];
  drafts:PortableDraft[];sketchDrafts:ArtworkSketch[];sketchTombstones:ArtworkSketchTombstone[];
  references:ArtworkReference[];activeRigId:string|null;
}
export interface ArtworkCopyReceipt {
  schema:'jems.artwork-copy-receipt.v1';operation:string;family:string;profile:string;
  fingerprint:string;epoch:string;erasureVersion:number;verifiedAt:number;
  objects:number;bytes:number;heads:string[];branched:boolean;
}
export interface ArtworkCopyStatus {
  version:1;family:string;profile:string;enabled:boolean;consented:boolean;epoch:string|null;
  heads:string[];erasureVersion:number;bytes:number;reservedBytes:number;capacityBytes:number;
  latest:ArtworkCopyReceipt|null;
}
export const artworkId=(value:unknown):value is string=>typeof value==='string'&&/^[A-Za-z0-9_-]{1,100}$/.test(value)&&!['constructor','prototype','__proto__'].includes(value);
export const artworkHash=(value:unknown):value is string=>typeof value==='string'&&/^[a-f0-9]{64}$/.test(value);
const date=(v:unknown)=>typeof v==='string'&&v.length<=40&&/^\d{4}-\d\d-\d\dT/.test(v)&&Number.isFinite(Date.parse(v));
const text=(v:unknown,n:number)=>typeof v==='string'&&v.length>0&&v.length<=n&&!/[\u0000-\u001f]/.test(v);
const category=(v:unknown)=>['character','vehicle','prop','world','other'].includes(String(v));
function fail():never{throw Error('INVALID_ARTWORK_MANIFEST');}
function only(value:unknown,keys:string[]):asserts value is Record<string,any>{
  if(!value||typeof value!=='object'||Array.isArray(value)||Object.getPrototypeOf(value)!==Object.prototype||Object.keys(value).some(k=>!keys.includes(k)))fail();
}
function unique<T extends {id:string}>(rows:T[]):Map<string,T>{const map=new Map(rows.map(r=>[r.id,r]));if(map.size!==rows.length)fail();return map;}
export function artworkCanonical(value:unknown):string {
  if(value===null||typeof value==='string'||typeof value==='boolean'||typeof value==='number'&&Number.isFinite(value))return JSON.stringify(value);
  if(Array.isArray(value))return '['+value.map(artworkCanonical).join(',')+']';
  if(value&&typeof value==='object'&&Object.getPrototypeOf(value)===Object.prototype)return '{'+Object.keys(value).sort().map(k=>JSON.stringify(k)+':'+artworkCanonical((value as Record<string,unknown>)[k])).join(',')+'}';
  return fail();
}
export async function artworkFingerprint(value:unknown):Promise<string>{
  return [...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(artworkCanonical(value))))].map(b=>b.toString(16).padStart(2,'0')).join('');
}
export function artworkObjects(manifest:ArtworkManifest):ArtworkObject[]{
  const map=new Map<string,ArtworkObject>();
  for(const item of [...manifest.drawings,...manifest.sketchDrafts]){
    const prior=map.get(item.sha256);if(prior&&prior.bytes!==item.bytes)fail();map.set(item.sha256,{sha256:item.sha256,bytes:item.bytes});
  }
  return [...map.values()].sort((a,b)=>a.sha256.localeCompare(b.sha256));
}
/** Preserve pre-recipe immutable bindings exactly. A recipe is additional
 * identity, never a mutable label on an already stored picture. */
export function artworkImageIdentity(image:ArtworkImage):string {
  return artworkCanonical([image.sha256,image.bytes,image.mime,image.sourceId??null,image.sourceSha256??null,...(image.pictureTransform?[image.pictureTransform]:[])]);
}
/** Walk image identities, rather than sorted content hashes: two edits can have
 * identical bytes while retaining different, acyclic source relationships. */
export function artworkVerificationOrder(manifest:ArtworkManifest):{sha256:string;drawing?:string}[]{
  const images=new Map(manifest.drawings.map(image=>[image.id,image])),visited=new Set<string>(),visiting=new Set<string>(),proofs=new Set<string>(),ordered:{sha256:string;drawing?:string}[]=[];
  const visit=(id:string)=>{if(visited.has(id))return;if(visiting.has(id))fail();const image=images.get(id);if(!image)fail();visiting.add(id);if(image.sourceId)visit(image.sourceId);
    const key=artworkCanonical([image.sha256,...(image.pictureTransform?[image.sourceSha256,image.pictureTransform]:[])]);
    if(!proofs.has(key)){proofs.add(key);ordered.push({sha256:image.sha256,...(image.pictureTransform?{drawing:image.id}:{})});}visiting.delete(id);visited.add(id);
  };
  for(const image of manifest.drawings)visit(image.id);
  for(const draft of manifest.sketchDrafts){const key=artworkCanonical([draft.sha256]);if(!proofs.has(key)){proofs.add(key);ordered.push({sha256:draft.sha256});}}
  return ordered;
}
/** Validate metadata and the entire image/rig/draft reference closure, without
 * a browser, network, permissive object spread or external resource strings. */
export function validateArtworkManifest(value:unknown):ArtworkManifest {
  only(value,['schema','drawings','rigs','drafts','sketchDrafts','sketchTombstones','references','activeRigId']);
  if(value.schema!=='jems.family-artwork.v1'||new TextEncoder().encode(artworkCanonical(value)).length>ARTWORK_COPY_LIMITS.manifestBytes)fail();
  for(const key of ['drawings','rigs','drafts','sketchDrafts','sketchTombstones','references'])if(!Array.isArray(value[key]))fail();
  const m=value as unknown as ArtworkManifest;
  if(m.drawings.length>256||m.rigs.length>256||m.drafts.length>256||m.sketchDrafts.length>64||m.sketchTombstones.length>1024||m.references.length>1024)fail();
  for(const item of m.drawings){
    only(item,['id','name','mime','sha256','bytes','createdAt','sourceId','sourceSha256','category','semanticIdentity','archived','updatedAt','pictureTransform']);
    if(!artworkId(item.id)||!text(item.name,60)||item.mime!=='image/png'||!artworkHash(item.sha256)||!Number.isSafeInteger(item.bytes)||item.bytes<45||item.bytes>ARTWORK_COPY_LIMITS.imageBytes||!date(item.createdAt)||item.category!==undefined&&!category(item.category)||item.semanticIdentity!==undefined&&!text(item.semanticIdentity,120)||item.archived!==undefined&&typeof item.archived!=='boolean'||item.updatedAt!==undefined&&!date(item.updatedAt))fail();
    if(item.sourceId!==undefined&&!artworkId(item.sourceId)||item.sourceSha256!==undefined&&!artworkHash(item.sourceSha256)||Boolean(item.sourceId)!==Boolean(item.sourceSha256))fail();
    if(item.pictureTransform!==undefined){if(!item.sourceId)fail();try{parsePictureTransform(item.pictureTransform);}catch{fail();}}
  }
  const images=unique(m.drawings),rigs=unique(m.rigs),sketches=unique(m.sketchDrafts),tombstones=unique(m.sketchTombstones);
  for(const image of m.drawings){let current=image;const seen=new Set([current.id]);while(current.sourceId){const parent=images.get(current.sourceId);if(!parent||parent.sha256!==current.sourceSha256||seen.has(parent.id))fail();seen.add(parent.id);current=parent;}}
  const checkAssembly=(a:unknown)=>{let parsed;try{parsed=validateAssembly(a);}catch{return fail();}if(images.get(parsed.sourceId)?.sha256!==parsed.sourceSha256)fail();return parsed;};
  for(const rig of m.rigs){only(rig,['id','parentId','assembly','savedAt']);if(!artworkId(rig.id)||rig.parentId!==null&&!artworkId(rig.parentId)||!date(rig.savedAt))fail();checkAssembly(rig.assembly);let parentId=rig.parentId;const seen=new Set([rig.id]);while(parentId){const p=rigs.get(parentId);if(!p||p.assembly.sourceId!==rig.assembly.sourceId||seen.has(p.id))fail();seen.add(p.id);parentId=p.parentId;}}
  const draftSources=new Set<string>();
  for(const draft of m.drafts){only(draft,['sourceId','parentId','assembly','updatedAt']);if(!artworkId(draft.sourceId)||draftSources.has(draft.sourceId)||!date(draft.updatedAt)||draft.parentId!==null&&!artworkId(draft.parentId))fail();draftSources.add(draft.sourceId);checkAssembly(draft.assembly);if(draft.sourceId!==draft.assembly.sourceId||draft.parentId&&rigs.get(draft.parentId)?.assembly.sourceId!==draft.sourceId)fail();}
  for(const draft of m.sketchDrafts){
    only(draft,['schema','id','revision','name','category','sha256','bytes','createdAt','updatedAt','sourceId','sourceSha256','sourceKind']);
    if(draft.schema!=='jems.sketch-draft.v1'||!artworkId(draft.id)||!Number.isSafeInteger(draft.revision)||draft.revision<1||!text(draft.name,60)||!category(draft.category)||!artworkHash(draft.sha256)||!Number.isSafeInteger(draft.bytes)||draft.bytes<45||draft.bytes>ARTWORK_COPY_LIMITS.imageBytes||!date(draft.createdAt)||!date(draft.updatedAt)||Boolean(draft.sourceId)!==Boolean(draft.sourceSha256)||draft.sourceId&&images.get(draft.sourceId)?.sha256!==draft.sourceSha256)fail();
    if(draft.sourceKind!==undefined&&(draft.sourceKind!=='crayon'||!draft.sourceId))fail();
  }
  for(const draft of m.sketchDrafts)if(m.sketchDrafts.some(other=>other.sha256===draft.sha256&&other.sourceKind!==draft.sourceKind))fail();
  for(const dead of m.sketchTombstones){only(dead,['schema','id','revision','deletedAt','reason','keptDrawingId']);if(dead.schema!=='jems.sketch-tombstone.v1'||!artworkId(dead.id)||!Number.isSafeInteger(dead.revision)||dead.revision<2||!date(dead.deletedAt)||!['discarded','kept'].includes(dead.reason)||dead.keptDrawingId!==undefined&&!artworkId(dead.keptDrawingId)||(dead.reason==='kept')!==Boolean(dead.keptDrawingId)||sketches.has(dead.id)&&sketches.get(dead.id)!.revision<=dead.revision)fail();}
  void tombstones;
  if(m.activeRigId!==null&&!rigs.has(m.activeRigId))fail();
  for(const ref of m.references){only(ref,['targetKind','targetId','drawingId','rigId']);if(!['scene','game'].includes(ref.targetKind)||!text(ref.targetId,160)||!images.has(ref.drawingId)||ref.rigId!==undefined&&rigs.get(ref.rigId)?.assembly.sourceId!==ref.drawingId)fail();}
  const objects=artworkObjects(m);if(objects.length>ARTWORK_COPY_LIMITS.objects||objects.reduce((n,o)=>n+o.bytes,0)>ARTWORK_COPY_LIMITS.snapshotBytes)fail();
  return m;
}
