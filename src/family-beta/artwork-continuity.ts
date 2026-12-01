import {exportArtBundle,restoreArtBundle,type ArtBundle} from '../drawing/transfer';
import {ART_LIMITS,artRequest,withArtTransaction,type DrawingMetadata} from '../drawing/library';
import {artFootprint,sketchSizeRange,invalidSketchKeep} from '../drawing/sketch-keep-record';
import {sketchDraftSizeRange} from '../drawing/sketch-draft-record';
import {drawingHash} from '../assets/private-drawings';
import {ARTWORK_COPY_LIMITS as LIMIT,artworkFingerprint,artworkObjects,artworkVerificationOrder,validateArtworkManifest,
  type ArtworkManifest,type ArtworkCopyReceipt,type ArtworkCopyStatus,type ArtworkSketchTombstone} from './artwork-contract';

export interface ArtworkContinuityStatus {
  state:'device-only'|'saved-device'|'copying'|'saved-family'|'waiting-connection'|'needs-help';
  profile:string|null;lastVerifiedAt:number|null;pendingCount:number;oldestPendingAt:number|null;
  bytes:number;capacityBytes:number;branched:boolean;errorCode?:string;
}
export interface ArtworkSnapshot {manifest:ArtworkManifest;data:Record<string,string>}
interface Pending {operation:string;epoch:string;base:string|null;fingerprint:string;snapshot:ArtworkSnapshot;queuedAt:number}
interface LocalState {id:string;owner:string;pending?:Pending;receipt?:ArtworkCopyReceipt}
interface RestoreSafety {id:string;owner:string;snapshotId:string;attempt:string;createdAt:number;bundle:ArtBundle;state:'prepared'|'completed';afterFingerprint?:string;result?:Awaited<ReturnType<typeof restoreArtBundle>>}
export interface ArtworkTransport {request<T>(name:string,input:unknown,signal?:AbortSignal):Promise<T>}
export interface ArtworkContinuityOptions {
  owner:()=>string|null;onStatus?:(status:ArtworkContinuityStatus)=>void;
  /** Parent entry without an active child uses false and an explicit, currently
   * selected server profile. Reads still require a fresh server parent grant. */
  autoSync?:boolean;key?:string;transport?:ArtworkTransport;requestTimeoutMs?:number;
}
const transport:ArtworkTransport={async request<T>(name:string,input:unknown,signal?:AbortSignal){
  const response=await fetch('/v1/artwork/'+name,{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',signal,
    headers:{'Content-Type':'application/json','X-Factory-Request':'1'},body:JSON.stringify(input)});
  const data=await response.json();if(!response.ok)throw Error(typeof data.errorCode==='string'?data.errorCode:'ARTWORK_COPY_UNAVAILABLE');return data as T;
}};
const key=(owner:string)=>'artwork-continuity:'+JSON.stringify(owner);
function decode(data:string):Uint8Array<ArrayBuffer>{const raw=atob(data),bytes=new Uint8Array(raw.length);for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i);return bytes;}
function encode(bytes:Uint8Array):string{let raw='';for(let i=0;i<bytes.length;i+=32768)raw+=String.fromCharCode(...bytes.subarray(i,i+32768));return btoa(raw);}
async function local(owner:string):Promise<LocalState>{return withArtTransaction(['meta'],'readonly',async tx=>await artRequest(tx.objectStore('meta').get(key(owner)))??{id:key(owner),owner});}
async function saveLocal(state:LocalState,check:()=>void){check();await withArtTransaction(['meta'],'readwrite',tx=>{check();tx.objectStore('meta').put(state);},{durability:'strict'});check();}

/** Existing logical library quota, shared across this device's profiles. Reads
 * metadata/reservations, never original PNGs or editable sources. This is not
 * browser free space: outbox/safety-copy duplication and browser overhead are
 * excluded. Parent pre-play must not call it without an active workshop. */
export async function readArtworkLibraryCapacity(guard:()=>void=()=>{}){
  guard();const result=await withArtTransaction(['drawingMetadata','meta'],'readonly',async tx=>{
    guard();const pictures=await artRequest(tx.objectStore('drawingMetadata').getAll()) as DrawingMetadata[];guard();const occupied=new Map(pictures.map(row=>{const value=artFootprint(row);if(!Number.isSafeInteger(value.size)||value.size<0)throw invalidSketchKeep();return [value.id,value];}));
    const reservations=await Promise.all([artRequest(tx.objectStore('meta').getAll(sketchSizeRange())),artRequest(tx.objectStore('meta').getAll(sketchDraftSizeRange()))]);guard();
    for(const row of reservations.flat()){if(typeof row.owner!=='string'||!Number.isSafeInteger(row.size)||row.size<1||row.size>ART_LIMITS.imageBytes)throw invalidSketchKeep();const previous=occupied.get(row.revisionId);if(previous&&previous.owner!==row.owner)throw invalidSketchKeep();if(!previous||row.size>previous.size)occupied.set(row.revisionId,{id:row.revisionId,owner:row.owner,size:row.size});}
    return {scope:'device-art-library' as const,usedBytes:[...occupied.values()].reduce((sum,row)=>sum+row.size,0),capacityBytes:ART_LIMITS.storageBytes,pictures:occupied.size};
  });guard();return result;
}

/** Exact originals and editor drafts are captured after their local commits.
 * A missed browser event is repaired by startup/foreground scanning. This is
 * not falsely described as one transaction across the local and remote stores. */
export async function captureArtworkSnapshot(owner:string,check:()=>void):Promise<ArtworkSnapshot>{
  check();const bundle=await exportArtBundle(owner);check();
  const data:Record<string,string>={};
  const drawings=bundle.drawings.map(({data:bytes,...row})=>{const length=decode(bytes).byteLength;data[row.sha256]=bytes;return {...row,bytes:length};});
  const sketchDrafts=(bundle.sketchDrafts??[]).map(({data:bytes,...row})=>{data[row.sha256]=bytes;return {...row,bytes:decode(bytes).byteLength};});
  const manifest=validateArtworkManifest({schema:'jems.family-artwork.v1',drawings,rigs:bundle.rigs,drafts:bundle.drafts??[],sketchDrafts,sketchTombstones:bundle.sketchTombstones??[],
    references:bundle.references??[],activeRigId:bundle.activeRigId??null});
  check();return {manifest,data};
}
export function snapshotArtBundle(snapshot:ArtworkSnapshot):ArtBundle {
  const m=validateArtworkManifest(snapshot.manifest);
  return {schema:'jems.art-bundle.v1',exportedAt:new Date().toISOString(),drawings:m.drawings.map(({bytes:_bytes,...row})=>({...row,data:snapshot.data[row.sha256]})),
    rigs:m.rigs,references:m.references,activeRigId:m.activeRigId,...(m.drafts.length?{drafts:m.drafts}:{}),...(m.sketchDrafts.length?{sketchDrafts:m.sketchDrafts.map(({bytes:_bytes,...row})=>({...row,category:row.category as 'character'|'vehicle'|'prop'|'world'|'other',data:snapshot.data[row.sha256]}))}:{}),...(m.sketchTombstones.length?{sketchTombstones:m.sketchTombstones}:{})};
}
function verifyReceipt(value:ArtworkCopyReceipt,pending:Pending,remote:ArtworkCopyStatus){
  if(value?.schema!=='jems.artwork-copy-receipt.v1'||value.operation!==pending.operation||value.fingerprint!==pending.fingerprint||value.family!==remote.family||value.profile!==remote.profile||value.epoch!==pending.epoch||value.epoch!==remote.epoch||value.erasureVersion!==remote.erasureVersion||!Number.isSafeInteger(value.verifiedAt)||value.verifiedAt<1)throw Error('ARTWORK_RECEIPT_INVALID');return value;
}
function applyCurrentTombstones(snapshot:ArtworkSnapshot,current:ArtworkSketchTombstone[]):ArtworkSnapshot{
  const tombstones=new Map(snapshot.manifest.sketchTombstones.map(t=>[t.id,t]));for(const dead of current)if(dead.revision>(tombstones.get(dead.id)?.revision??0))tombstones.set(dead.id,dead);
  return {...snapshot,manifest:validateArtworkManifest({...snapshot.manifest,sketchTombstones:[...tombstones.values()],sketchDrafts:snapshot.manifest.sketchDrafts.filter(d=>(tombstones.get(d.id)?.revision??0)<d.revision)})};
}

export function createArtworkContinuity(options:ArtworkContinuityOptions){
  const remote=options.transport??transport;let disposed=false,running=false,again=false,generation=0,edits=0,retries=0,timer:ReturnType<typeof setTimeout>|undefined,abort:AbortController|undefined;
  const requests=new Set<AbortController>();
  let shown=true,backgroundStatus:AbortController|undefined;
  const statusPaused=Error('ARTWORK_STATUS_PAUSED');
  const canCheckStatus=()=>shown&&(typeof document==='undefined'||document.visibilityState!=='hidden');

  async function request<T>(name:string,input:unknown,signal?:AbortSignal):Promise<T>{
    const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(Error('ARTWORK_REQUEST_TIMEOUT')),Math.max(50,Math.min(60000,options.requestTimeoutMs??30000))),cancel=()=>controller.abort(signal?.reason);
    requests.add(controller);signal?.addEventListener('abort',cancel,{once:true});if(signal?.aborted)cancel();
    try{return await Promise.race([remote.request<T>(name,input,controller.signal),new Promise<never>((_,reject)=>{const fail=()=>reject(controller.signal.reason??Error('ARTWORK_REQUEST_CANCELLED'));if(controller.signal.aborted)fail();else controller.signal.addEventListener('abort',fail,{once:true});})]);}
    finally{clearTimeout(timeout);requests.delete(controller);signal?.removeEventListener('abort',cancel);}
  }
  let view:ArtworkContinuityStatus={state:'saved-device',profile:options.owner(),lastVerifiedAt:null,pendingCount:0,oldestPendingAt:null,bytes:0,capacityBytes:LIMIT.familyBytes,branched:false};
  const emit=(next:Partial<ArtworkContinuityStatus>)=>{if(disposed)return;view={...view,...next};options.onStatus?.({...view});if(typeof window!=='undefined')window.dispatchEvent(new CustomEvent('jems-artwork-copy-status',{detail:{...view}}));};
  function captureLifetime(){const owner=options.owner(),version=generation;if(!owner)throw Error('ARTWORK_PROFILE_REQUIRED');const check=()=>{if(disposed||generation!==version||options.owner()!==owner)throw Error('ARTWORK_PROFILE_CHANGED');};return {owner,check};}
  async function sync(){
    if(disposed||options.autoSync===false||!canCheckStatus())return;if(running){again=true;return;}const owner=options.owner();if(!owner)return;
    running=true;again=false;const {check}=captureLifetime(),observedEdits=edits;abort=new AbortController();
    try{
      let state=await local(owner);check();emit({pendingCount:state.pending?1:0,oldestPendingAt:state.pending?.queuedAt??null});
      if(!canCheckStatus())return;
      // Only the background status read belongs to the visible document. Once
      // this read finishes, the existing authority and outbox own any transfer.
      const status=abort;
      let access:ArtworkCopyStatus;
      backgroundStatus=status;
      try{access=await request<ArtworkCopyStatus>('status',{profile:owner},status.signal);}
      finally{backgroundStatus=undefined;}
      check();
      if(status.signal.aborted||!canCheckStatus())return;
      emit({profile:owner,bytes:access.bytes,capacityBytes:access.capacityBytes,branched:access.heads.length>1});
      if(!access.enabled||!access.consented||!access.epoch){
        // Consent withdrawal cancels only an unfinished transfer, not an already
        // verified family copy. No image bytes are sent on this path.
        if(state.pending){await request('cancel',{profile:owner,operation:state.pending.operation},abort.signal);check();delete state.pending;await saveLocal(state,check);}
        emit({state:'device-only',pendingCount:0,oldestPendingAt:null,lastVerifiedAt:null,errorCode:undefined});return;
      }
      if(state.pending&&state.pending.epoch!==access.epoch){await request('cancel',{profile:owner,operation:state.pending.operation},abort.signal);check();delete state.pending;await saveLocal(state,check);}
      if(state.pending){
        const found=await request<{state:string;receipt:ArtworkCopyReceipt|null}>('lookup',{profile:owner,operation:state.pending.operation,epoch:access.epoch},abort.signal);check();
        if(found.state==='committed'&&found.receipt){state.receipt=verifyReceipt(found.receipt,state.pending,access);delete state.pending;await saveLocal(state,check);}
        else if(found.state==='expired'){await request('cancel',{profile:owner,operation:state.pending.operation},abort.signal);check();delete state.pending;await saveLocal(state,check);}
      }
      const snapshot=await captureArtworkSnapshot(owner,check),fingerprint=await artworkFingerprint(snapshot.manifest);check();
      if(!state.pending&&state.receipt?.fingerprint===fingerprint&&state.receipt.epoch===access.epoch&&state.receipt.erasureVersion===access.erasureVersion){
        const live=await request<{receipt:ArtworkCopyReceipt|null}>('receipt',{profile:owner,snapshot:state.receipt.operation,epoch:access.epoch},abort.signal);check();
        if(live.receipt?.schema==='jems.artwork-copy-receipt.v1'&&live.receipt.operation===state.receipt.operation&&live.receipt.family===access.family&&live.receipt.profile===owner&&live.receipt.fingerprint===fingerprint&&live.receipt.epoch===access.epoch&&live.receipt.erasureVersion===access.erasureVersion){if(edits!==observedEdits){again=true;emit({state:'saved-device',pendingCount:0,oldestPendingAt:null,lastVerifiedAt:live.receipt.verifiedAt});}else emit({state:'saved-family',lastVerifiedAt:live.receipt.verifiedAt,pendingCount:0,oldestPendingAt:null,errorCode:undefined,branched:access.heads.length>1});return;}
        delete state.receipt;await saveLocal(state,check);
      }
      const meaningful=snapshot.manifest.drawings.length+snapshot.manifest.sketchDrafts.length+snapshot.manifest.sketchTombstones.length;
      if(!state.pending&&!meaningful){emit({state:'saved-device',lastVerifiedAt:null,pendingCount:0,oldestPendingAt:null,errorCode:undefined});return;}
      if(!state.pending){state.pending={operation:crypto.randomUUID(),epoch:access.epoch,base:state.receipt?.operation??null,fingerprint,snapshot,queuedAt:Date.now()};await saveLocal(state,check);}
      const pending=state.pending;emit({state:'copying',pendingCount:1,oldestPendingAt:pending.queuedAt,lastVerifiedAt:state.receipt?.verifiedAt??null,errorCode:undefined});
      const started=await request<{state:string;fingerprint:string;upload:string[];receipt:ArtworkCopyReceipt|null}>('begin',{profile:owner,operation:pending.operation,epoch:pending.epoch,base:pending.base,manifest:pending.snapshot.manifest},abort.signal);check();
      if(started.fingerprint!==pending.fingerprint||started.state==='expired')throw Error('ARTWORK_OPERATION_EXPIRED');
      let receipt=started.receipt;
      if(!receipt){
        for(const object of artworkObjects(pending.snapshot.manifest)){
          if(started.upload.includes(object.sha256)){
            const bytes=decode(pending.snapshot.data[object.sha256]);if(bytes.byteLength!==object.bytes||await drawingHash(bytes.buffer)!==object.sha256)throw Error('ARTWORK_LOCAL_COPY_CHANGED');check();
            for(let offset=0,index=0;offset<bytes.length;offset+=LIMIT.chunkBytes,index++){await request('chunk',{profile:owner,operation:pending.operation,epoch:pending.epoch,sha256:object.sha256,index,data:encode(bytes.subarray(offset,offset+LIMIT.chunkBytes))},abort.signal);check();}
          }
        }
        for(const proof of artworkVerificationOrder(pending.snapshot.manifest)){await request('verify',{profile:owner,operation:pending.operation,epoch:pending.epoch,...proof},abort.signal);check();}
        receipt=await request<ArtworkCopyReceipt>('commit',{profile:owner,operation:pending.operation,epoch:pending.epoch},abort.signal);check();
      }
      state.receipt=verifyReceipt(receipt,pending,access);delete state.pending;await saveLocal(state,check);retries=0;
      // The receipt belongs to the captured revision only. A new mark/rename
      // cannot inherit a green check while that old request is finishing.
      if(edits!==observedEdits||fingerprint!==pending.fingerprint){again=true;emit({state:'saved-device',pendingCount:0,oldestPendingAt:null,lastVerifiedAt:state.receipt.verifiedAt,branched:state.receipt.branched});}
      else emit({state:'saved-family',pendingCount:0,oldestPendingAt:null,lastVerifiedAt:state.receipt.verifiedAt,branched:state.receipt.branched,errorCode:undefined});
    }catch(error){
      if(abort?.signal.reason===statusPaused)return;
      try{check();}catch{return;}
      const code=error instanceof Error?error.message:'ARTWORK_COPY_UNAVAILABLE';
      const offline=typeof navigator!=='undefined'&&!navigator.onLine||error instanceof TypeError;
      emit({state:offline?'waiting-connection':'needs-help',errorCode:offline?'OFFLINE':code});
      if((offline||['SERVICE_UNAVAILABLE','ARTWORK_REQUEST_TIMEOUT','ARTWORK_VALIDATOR_BUSY','ARTWORK_VALIDATOR_TIMEOUT','ARTWORK_RATE_LIMIT','ARTWORK_VALIDATION_RATE_LIMIT','ARTWORK_VALIDATION_BUSY'].includes(code))&&retries<5){retries++;schedule(Math.min(60000,2000*2**retries));}
    }finally{running=false;abort=undefined;if(again&&!disposed)schedule(1500);}
  }
  function schedule(delay=1500){if(disposed||options.autoSync===false||!canCheckStatus())return;if(timer)clearTimeout(timer);timer=setTimeout(()=>{timer=undefined;void sync();},delay);}
  async function listCopies(after=''){const {owner,check}=captureLifetime();const result=await request<{copies:ArtworkCopyReceipt[];next:string|null}>('list',{profile:owner,after});check();return result;}
  async function fetchCopy(snapshotId:string,guard?:()=>void):Promise<ArtworkSnapshot>{
    const scope=captureLifetime(),owner=scope.owner,check=()=>{scope.check();guard?.();};check();const source=await request<{manifest:ArtworkManifest;receipt:ArtworkCopyReceipt;currentTombstones:ArtworkSketchTombstone[]}>('read',{profile:owner,snapshot:snapshotId});check();
    const manifest=validateArtworkManifest(source.manifest);if(await artworkFingerprint(manifest)!==source.receipt.fingerprint||source.receipt.profile!==owner||source.receipt.operation!==snapshotId)throw Error('ARTWORK_INTEGRITY_FAILED');check();
    const data:Record<string,string>={};for(const object of artworkObjects(manifest)){
      const bytes=new Uint8Array(object.bytes);for(let offset=0,index=0;offset<object.bytes;offset+=LIMIT.chunkBytes,index++){
        const part=await request<{data:string;sha256:string;bytes:number}>('read-chunk',{profile:owner,snapshot:snapshotId,sha256:object.sha256,index});check();const decoded=decode(part.data);
        if(decoded.length!==Math.min(LIMIT.chunkBytes,object.bytes-offset)||decoded.length!==part.bytes||await drawingHash(decoded.buffer)!==part.sha256)throw Error('ARTWORK_INTEGRITY_FAILED');check();bytes.set(decoded,offset);
      }
      if(await drawingHash(bytes.buffer)!==object.sha256)throw Error('ARTWORK_INTEGRITY_FAILED');check();data[object.sha256]=encode(bytes);
    }
    // Current removal records are separate from the historical receipt. Apply
    // them after verifying that original receipt, without inventing a new one.
    return applyCurrentTombstones({manifest,data},source.currentTombstones??[]);
  }
  async function downloadCopy(snapshotId:string){return new Blob([JSON.stringify(snapshotArtBundle(await fetchCopy(snapshotId)))],{type:'application/json'});}
  async function downloadBeforeRestore(){const {owner,check}=captureLifetime();const before=await withArtTransaction(['meta'],'readonly',tx=>artRequest(tx.objectStore('meta').get('artwork-before-restore:'+JSON.stringify(owner))));check();if(!before||before.owner!==owner||!before.bundle)throw Error('ARTWORK_SAFETY_COPY_UNAVAILABLE');return new Blob([JSON.stringify(before.bundle)],{type:'application/json'});}
  async function restoreCopy(snapshotId:string,guard?:()=>void){
    const scope=captureLifetime(),owner=scope.owner,check=()=>{scope.check();guard?.();};check();let snapshot=await fetchCopy(snapshotId,check);check();
    // Retain an exact, separately downloadable before-image. Restore below is
    // additive: conflicting originals fail and newer local drafts are preserved.
    const before=await exportArtBundle(owner);check();const safetyKey='artwork-before-restore:'+JSON.stringify(owner),fingerprint=await artworkFingerprint({...before,exportedAt:''});check();
    let safety=await withArtTransaction(['meta'],'readonly',tx=>artRequest(tx.objectStore('meta').get(safetyKey))) as RestoreSafety|undefined;check();
    const current=await request<{currentTombstones:ArtworkSketchTombstone[]}>('read',{profile:owner,snapshot:snapshotId});check(); // fresh parent authority immediately before local writes
    // A second device can discard/Keep a draft while its older bytes download.
    // Use the final read's removal authority, not only the first read's view.
    snapshot=applyCurrentTombstones(snapshot,current.currentTombstones??[]);check();
    if(safety?.owner===owner&&safety.snapshotId===snapshotId&&safety.state==='completed'&&safety.afterFingerprint===fingerprint&&safety.result)return safety.result;
    // An interrupted attempt keeps its first before-image. After a completed
    // attempt, genuinely changed local work starts a new bounded safety point.
    if(!safety||safety.owner!==owner||safety.snapshotId!==snapshotId||safety.state==='completed')safety={id:safetyKey,owner,snapshotId,attempt:crypto.randomUUID(),createdAt:Date.now(),bundle:before,state:'prepared'};
    const prepared=safety;await withArtTransaction(['meta'],'readwrite',tx=>{check();tx.objectStore('meta').put(prepared);},{durability:'strict'});check();
    const result=await restoreArtBundle(owner,snapshotArtBundle(snapshot),()=>{try{check();return true;}catch{return false;}});check();
    const after=await exportArtBundle(owner);check();const afterFingerprint=await artworkFingerprint({...after,exportedAt:''});check();
    await withArtTransaction(['meta'],'readwrite',async tx=>{check();const current=await artRequest(tx.objectStore('meta').get(safetyKey)) as RestoreSafety|undefined;check();if(current?.attempt!==prepared.attempt)throw Error('ARTWORK_RESTORE_CHANGED');tx.objectStore('meta').put({...prepared,state:'completed',afterFingerprint,result});},{durability:'strict'});check();
    // A remote art restore reconnects pinned IDs; it does not claim that the
    // separate games/scenes, learning records or account credentials were restored.
    edits++;emit({state:'saved-device',profile:owner,pendingCount:0,errorCode:undefined});schedule();return result;
  }
  const changed=(event:Event)=>{if((event as CustomEvent).detail?.owner!==options.owner())return;edits++;retries=0;emit({state:'saved-device',profile:options.owner(),errorCode:undefined});schedule();};
  const profile=()=>{generation++;abort?.abort();for(const request of requests)request.abort(Error('ARTWORK_PROFILE_CHANGED'));if(timer)clearTimeout(timer);edits++;emit({state:'saved-device',profile:options.owner(),lastVerifiedAt:null,pendingCount:0,oldestPendingAt:null,branched:false,errorCode:undefined});schedule(100);};
  const pauseStatus=()=>{
    if(timer){clearTimeout(timer);timer=undefined;}
    backgroundStatus?.abort(statusPaused);
  };
  const foreground=()=>{if(canCheckStatus())schedule(100);else pauseStatus();};
  const hide=()=>{shown=false;pauseStatus();};
  const show=()=>{shown=true;foreground();};
  const choices=()=>{profile();if(options.autoSync===false&&options.owner())void refreshStatus().catch(error=>emit({state:'needs-help',errorCode:error instanceof Error?error.message:'ARTWORK_COPY_UNAVAILABLE'}));};
  if(typeof window!=='undefined'){window.addEventListener('jems-art-changed',changed);window.addEventListener('jems-artwork-choices',choices);window.addEventListener('factory-profile-changing',profile);window.addEventListener('factory-profile',profile);window.addEventListener('online',foreground);window.addEventListener('pagehide',hide);window.addEventListener('pageshow',show);document.addEventListener('visibilitychange',foreground);}
  schedule(0);
  async function refreshStatus(){const {owner,check}=captureLifetime();const result=await request<ArtworkCopyStatus>('status',{profile:owner});check();emit({profile:owner,state:result.enabled&&result.consented?'saved-device':'device-only',lastVerifiedAt:result.latest?.verifiedAt??null,bytes:result.bytes,capacityBytes:result.capacityBytes,branched:result.heads.length>1,errorCode:undefined});return {...view};}
  return {status:()=>({...view}),invalidate:profile,retry:()=>options.autoSync===false?refreshStatus():sync(),refreshStatus,listCopies,downloadCopy,downloadBeforeRestore,restoreCopy,fetchCopy,
    dispose(){disposed=true;generation++;abort?.abort();for(const request of requests)request.abort(Error('ARTWORK_PROFILE_CHANGED'));if(timer)clearTimeout(timer);if(typeof window!=='undefined'){window.removeEventListener('jems-art-changed',changed);window.removeEventListener('jems-artwork-choices',choices);window.removeEventListener('factory-profile-changing',profile);window.removeEventListener('factory-profile',profile);window.removeEventListener('online',foreground);window.removeEventListener('pagehide',hide);window.removeEventListener('pageshow',show);document.removeEventListener('visibilitychange',foreground);}}};
}
export type ArtworkContinuityController=ReturnType<typeof createArtworkContinuity>;
const registry=Symbol.for('jems.artwork-continuity.controllers.v1');
const host=globalThis as typeof globalThis&{[registry]?:Map<string,ArtworkContinuityController>};
const installed=host[registry]??(host[registry]=new Map<string,ArtworkContinuityController>());
/** One controller per explicit host. Parent-only entry uses a separate key and
 * autoSync:false; it must not guess the first sibling or upload an empty library. */
export function installArtworkContinuity(options:ArtworkContinuityOptions):ArtworkContinuityController {
  const id=options.key??'family-artwork';const prior=installed.get(id);if(prior)return prior;
  const controller=createArtworkContinuity(options),dispose=controller.dispose;controller.dispose=()=>{dispose();installed.delete(id);};installed.set(id,controller);return controller;
}
export function getArtworkContinuity(key='family-artwork'){return installed.get(key);}
