// Actual IndexedDB transactions and the browser PNG codec; synthetic art only.
module.exports = async function sketchDraftStorage() {
  let owner='draft-owner';window.FG={store:{current:()=>({id:owner})}};
  const checks=[],check=(ok,label)=>{if(!ok)throw Error(label);checks.push(label);};
  const reject=async(action,label)=>{let failed=false;try{await action();}catch{failed=true;}check(failed,label);};
  const events=[];window.addEventListener('jems-art-changed',event=>events.push(event.detail));
  const canvas=document.createElement('canvas');canvas.width=900;canvas.height=560;
  const ctx=canvas.getContext('2d');
  let sheet={version:1,transparent:true,marks:[{tool:'circle',size:8,color:'#285fe1',points:[{x:80,y:100},{x:140,y:160}]}]};
  const render=()=>art.renderPaper(ctx,sheet);
  const id=crypto.randomUUID(),input={id,revision:0,name:'Unfinished moon',category:'character',sheet};
  render();const first=await art.checkpointSketchDraft(owner,input,canvas,()=>true);
  check(first.revision===1 && first.sha256===await art.drawingHash(first.bytes),'first exact draft is acknowledged after commit');
  check((await art.listSketchDrafts(owner)).length===1 && (await art.drawings(owner)).length===0,'autosave does not Keep or publish a picture');
  check((await art.verifySketchDraft(owner,id)).sheet.marks.length===1,'draft raster and editable source reopen together');
  const portable=await art.portableSketchDraft(first);
  check(!('owner' in portable) && !('bytes' in portable) && (await art.reviveSketchDraft(owner,portable)).sha256===first.sha256,'portable draft preserves exact bytes without source owner');
  await reject(()=>art.validatePortableSketchDraft({...portable,owner:'foreign'}),'portable owner injection rejected');
  await reject(()=>art.validatePortableSketchDraft({...portable,sha256:'f'.repeat(64)}),'corrupt portable fingerprint rejected');
  await reject(()=>art.validatePortableSketchDraft({...portable,sourceSha256:'f'.repeat(64)}),'orphan source fingerprint rejected');
  const incomplete=first.bytes.slice(0,45+new DataView(first.bytes).getUint32(33));
  await reject(async()=>art.validatePortableSketchDraft({...portable,data:btoa(String.fromCharCode(...new Uint8Array(incomplete))),sha256:await art.drawingHash(incomplete)}),'undecodable PNG with a valid editable header and digest is rejected');
  ctx.fillStyle='#ffffff';ctx.fillRect(0,0,20,20);
  const differentRaster=await art.captureSketchPng(canvas,sheet).arrayBuffer();
  const mismatch=await art.portableSketchDraft({...first,id:crypto.randomUUID(),bytes:differentRaster,sha256:await art.drawingHash(differentRaster)});
  const prepared=await art.reviveSketchDraft(owner,mismatch);
  await art.withArtTransaction(['meta','drawingMetadata'],'readwrite',tx=>art.writeSketchDraftRecords(tx,owner,[prepared]));
  await reject(()=>art.verifySketchDraft(owner,prepared.id),'renderer mismatch blocks editing instead of replacing original pixels');
  check((await art.readSketchDraft(owner,prepared.id)).sha256===prepared.sha256,'exact raster remains downloadable when editable replay differs');
  await art.discardSketchDraft(owner,prepared.id,prepared.revision);
  sheet=structuredClone(sheet);sheet.marks.push({tool:'line',size:9,color:'#bc2641',points:[{x:200,y:100},{x:220,y:180}]});render();
  // Fail after the new draft row has been enqueued, at its reservation write.
  const nativePut=IDBObjectStore.prototype.put, beforeFailure=events.length;
  IDBObjectStore.prototype.put=function(row,...args){if(this.name==='meta' && row.id.startsWith('sketch-draft-size:')){
    IDBObjectStore.prototype.put=nativePut;throw new DOMException('Synthetic quota failure','QuotaExceededError');
  }return nativePut.call(this,row,...args);};
  await reject(()=>art.checkpointSketchDraft(owner,{...input,revision:1,sheet},canvas),'quota abort rejects a replacement checkpoint');
  check((await art.readSketchDraft(owner,id)).sha256===first.sha256 && events.length===beforeFailure,'quota rollback preserves prior exact bytes and emits no success event');
  const second=await art.checkpointSketchDraft(owner,{...input,revision:1,sheet},canvas);
  check(second.revision===2 && second.sha256!==first.sha256,'retry commits the latest editable drawing');
  await reject(()=>art.checkpointSketchDraft(owner,{...input,revision:1,sheet},canvas),'stale revision cannot overwrite a newer checkpoint');
  const captured=structuredClone(sheet);render();
  const pending=art.checkpointSketchDraft(owner,{...input,revision:2,sheet},canvas);
  sheet.marks[0].color='#ffffff';render();
  const third=await pending;
  check(JSON.stringify(art.readSketch(third.bytes))===JSON.stringify(captured),'asynchronous save captures marks before later edits');
  check(third.sha256===second.sha256,'later canvas edits cannot change an in-flight exact PNG');
  const two=await Promise.allSettled([
    art.checkpointSketchDraft(owner,{...input,revision:3,sheet},canvas),
    art.checkpointSketchDraft(owner,{...input,revision:3,sheet},canvas),
  ]);
  check(two.filter(row=>row.status==='fulfilled').length===1 && two.filter(row=>row.status==='rejected').length===1,'concurrent local writers cannot both acknowledge the same parent revision');
  const newest=await art.readSketchDraft(owner,id);
  let alive=true;
  const closed=art.checkpointSketchDraft(owner,{...input,id:crypto.randomUUID(),revision:0,sheet},canvas,()=>alive);
  alive=false;await reject(()=>closed,'closed editor cannot commit a delayed checkpoint');
  owner='draft-sibling';
  check(!(await art.listSketchDrafts(owner)).length,'sibling does not enumerate unfinished pages');
  await reject(()=>art.readSketchDraft('draft-owner',id),'sibling cannot read another child’s draft');
  await reject(()=>art.checkpointSketchDraft('draft-owner',{...input,revision:newest.revision,sheet},canvas),'sibling cannot finish a stale draft callback');
  owner='draft-owner';
  await reject(()=>art.discardSketchDraft(owner,id,1),'stale discard preserves newer work');
  await art.discardSketchDraft(owner,id,newest.revision);
  const tombstones=await art.withArtTransaction(['meta'],'readonly',tx=>art.readSketchTombstoneRecords(tx,owner));
  check(await art.readSketchDraft(owner,id)===null && tombstones.find(row=>row.id===id).revision===newest.revision+1,'discard records a monotone tombstone in the removal transaction');
  await reject(()=>art.withArtTransaction(['meta','drawingMetadata'],'readwrite',tx=>art.writeSketchDraftRecords(tx,owner,[first])),'stale restored draft cannot resurrect a discarded page');
  await reject(()=>art.checkpointSketchDraft(owner,{...input,revision:0,sheet},canvas),'discarded identity cannot be reused by a stale page');

  const keepId=crypto.randomUUID();render();
  const draft=await art.checkpointSketchDraft(owner,{...input,id:keepId,revision:0,sheet},canvas);
  const keep={token:keepId,name:input.name,category:input.category,sheet};
  const file=await art.stageSketchKeep(owner,keep,()=>true,canvas);
  await art.withArtTransaction(['drawingMetadata'],'readwrite',tx=>tx.objectStore('drawingMetadata').put({id:'reserved-capacity',owner,originalBytes:20*1024*1024-draft.bytes.byteLength-200}));
  const larger={...sheet,marks:[...sheet.marks,...Array.from({length:40},(_,i)=>({tool:'circle',size:8,color:'#285fe1',points:[{x:300+i,y:100+i},{x:330+i,y:150+i}]}))]};
  art.renderPaper(ctx,larger);
  await reject(()=>art.checkpointSketchDraft(owner,{...input,id:keepId,revision:1,sheet:larger},canvas),'a larger draft cannot hide behind its smaller interrupted-Keep reservation');
  await art.withArtTransaction(['drawingMetadata'],'readwrite',tx=>tx.objectStore('drawingMetadata').delete('reserved-capacity'));render();
  const nativeAdd=IDBObjectStore.prototype.add;
  IDBObjectStore.prototype.add=function(...args){if(this.name==='drawings'){
    IDBObjectStore.prototype.add=nativeAdd;throw new DOMException('Synthetic final Keep failure','QuotaExceededError');
  }return nativeAdd.apply(this,args);};
  await reject(()=>art.saveDrawing(owner,keep.name,file,undefined,()=>true,keep.category,keepId),'failed Keep aborts original, draft consumption and tombstone together');
  check((await art.readSketchDraft(owner,keepId)).sha256===draft.sha256 && (await art.drawings(owner)).length===0,'failed Keep retains the protected draft and creates no kept art');
  const kept=await art.finishSketchKeep(owner,keepId,()=>true);
  check(kept.id===keepId && kept.sha256===draft.sha256 && await art.readSketchDraft(owner,keepId)===null,'explicit Keep consumes only its matching exact draft');
  const afterKeep=await art.withArtTransaction(['meta'],'readonly',tx=>art.readSketchTombstoneRecords(tx,owner));
  check(afterKeep.some(row=>row.id===keepId && row.reason==='kept' && row.keptDrawingId===kept.id),'Kept draft tombstone pins the committed picture');
  const childId=crypto.randomUUID(),child=await art.checkpointSketchDraft(owner,{...input,id:childId,revision:0,sheet,sourceId:kept.id,sourceSha256:kept.sha256},canvas);
  await reject(()=>art.deleteArtwork(owner,kept.id),'unfinished derivative protects its immutable original');
  check((await art.drawing(owner,kept.id)).sha256===kept.sha256,'editing drafts never changes an earlier kept picture');
  await art.discardSketchDraft(owner,childId,child.revision);

  // App-level byte and record ceilings include unfinished art, without pruning it.
  await art.withArtTransaction(['drawingMetadata'],'readwrite',tx=>tx.objectStore('drawingMetadata').put({id:'capacity-fixture',owner,originalBytes:20*1024*1024}));
  await reject(()=>art.checkpointSketchDraft(owner,{...input,id:crypto.randomUUID(),revision:0,sheet},canvas),'aggregate artwork capacity includes draft reservations');
  check((await art.drawing(owner,kept.id)).sha256===kept.sha256,'capacity refusal does not prune originals');
  await art.withArtTransaction(['drawingMetadata'],'readwrite',tx=>tx.objectStore('drawingMetadata').delete('capacity-fixture'));
  check(events.every(row=>Object.keys(row).every(key=>['owner','kind','id','operation','revision'].includes(key))),'committed change signals contain no pixels, labels or editable source');
  return checks;
};
