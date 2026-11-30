/* Real browser IndexedDB + exact PNGs; injected deterministic remote transport.
 * This qualifies the automatic outbox, not live hosting, native admission,
 * production authentication, physical-device durability or Parent Center UI. */
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {readFileSync,mkdirSync,writeFileSync} = require('node:fs');
const {createServer} = require('node:http');
const {resolve} = require('node:path');
const {build} = require('esbuild');
const {chromium,webkit} = require('playwright');

const sourceRoot=resolve(process.env.JEMS_ARTWORK_TEST_SOURCE_ROOT||process.cwd());
const controllerPath=resolve(sourceRoot,'src/family-beta/artwork-continuity.ts');
const browserName=process.env.ARTWORK_CONTINUITY_BROWSER||'chromium';
if(!['chromium','webkit'].includes(browserName))throw Error('ARTWORK_CONTINUITY_BROWSER must be chromium or webkit.');
const out=browserName==='webkit'?'test-results/artwork-continuity-webkit':'test-results/artwork-continuity';
const A='11111111-1111-4111-8111-111111111111',B='22222222-2222-4222-8222-222222222222';
const FAMILY='aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',CHUNK=192*1024;
const hash=bytes=>createHash('sha256').update(bytes).digest('hex');
const canonical=value=>value===null||typeof value!=='object'?JSON.stringify(value):Array.isArray(value)?'['+value.map(canonical).join(',')+']':'{'+Object.keys(value).sort().map(key=>JSON.stringify(key)+':'+canonical(value[key])).join(',')+'}';
const fingerprint=value=>hash(Buffer.from(canonical(value)));
const deferred=()=>{let resolve;const promise=new Promise(done=>{resolve=done;});return {promise,resolve};};
async function bounded(promise,label){let timer;try{return await Promise.race([promise,new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error(label+' did not finish')),15000);})]);}finally{clearTimeout(timer);}}

class RemoteFixture {
  constructor(){this.enabled=true;this.consented=true;this.epoch='1'.repeat(64);this.erasureVersion=0;this.calls=[];this.operations=new Map();this.objects=new Map();this.holds=[];this.failures=[];this.receiptTransform=receipt=>receipt;}
  pause(name,select=()=>true){const waiting=deferred(),release=deferred(),hold={name,select,waiting,release,used:false};this.holds.push(hold);return {waiting:waiting.promise,release:()=>release.resolve()};}
  failOnce(name,kind='network',message='Synthetic acknowledgement lost'){this.failures.push({name,kind,message});}
  releaseAll(){for(const hold of this.holds)hold.release.resolve();}
  objectsFor(manifest){return [...new Map([...manifest.drawings,...manifest.sketchDrafts].map(row=>[row.sha256,{sha256:row.sha256,bytes:row.bytes}])).values()];}
  async request({name,input,id}){
    const call={name,input:structuredClone(input),id};this.calls.push(call);
    let result;try{result=this.handle(name,input);}catch(error){return {failure:{kind:'application',message:error.message}};}
    const hold=this.holds.find(row=>!row.used&&row.name===name&&row.select(input));if(hold){hold.used=true;hold.waiting.resolve(call);await hold.release.promise;}
    const fail=this.failures.findIndex(row=>row.name===name);if(fail!==-1)return {failure:this.failures.splice(fail,1)[0]};
    return {value:structuredClone(result)};
  }
  handle(name,input){
    assert.ok([A,B].includes(input.profile),'transport only receives an explicit synthetic owner');
    const committed=[...this.operations.values()].filter(op=>op.profile===input.profile&&op.state==='committed'),latest=committed.at(-1)?.receipt??null;
    if(name==='status')return {version:1,family:FAMILY,profile:input.profile,enabled:this.enabled,consented:this.consented,epoch:this.consented?this.epoch:null,heads:latest?[latest.operation]:[],erasureVersion:this.erasureVersion,bytes:[...this.objects.values()].reduce((sum,bytes)=>sum+bytes.length,0),reservedBytes:0,capacityBytes:512*1024*1024,latest};
    if(name==='list')return {copies:committed.map(op=>op.receipt),next:null};
    if(name==='cancel'){const operation=this.operations.get(input.operation);if(operation&&operation.state!=='committed')operation.state='cancelled';return {cancelled:true};}
    if(name==='lookup'){const operation=this.operations.get(input.operation);return {state:operation?.state??'missing',receipt:operation?.receipt??null};}
    if(name==='receipt')return {receipt:this.receiptTransform(this.operations.get(input.snapshot)?.receipt??null)};
    if(name==='begin'){
      assert.ok(this.enabled&&this.consented,'no upload admission while copying is off');assert.equal(input.epoch,this.epoch);
      const existing=this.operations.get(input.operation),digest=fingerprint(input.manifest);
      if(existing){assert.equal(existing.fingerprint,digest,'an operation cannot change content');return {state:existing.state,fingerprint:digest,upload:[],receipt:existing.receipt??null};}
      const operation={id:input.operation,profile:input.profile,epoch:input.epoch,fingerprint:digest,manifest:structuredClone(input.manifest),state:'pending',chunks:new Map(),verifiedContent:new Set(),verifiedPictures:new Set()};this.operations.set(operation.id,operation);
      return {state:'pending',fingerprint:digest,upload:this.objectsFor(operation.manifest).filter(row=>!this.objects.has(row.sha256)).map(row=>row.sha256),receipt:null};
    }
    if(name==='read'){
      const operation=this.operations.get(input.snapshot);assert.equal(operation?.profile,input.profile);assert.equal(operation.state,'committed');return {manifest:operation.manifest,receipt:operation.receipt,currentTombstones:[]};
    }
    if(name==='read-chunk'){
      const operation=this.operations.get(input.snapshot);assert.equal(operation?.profile,input.profile);assert.ok(this.objectsFor(operation.manifest).some(row=>row.sha256===input.sha256));
      const bytes=this.objects.get(input.sha256).subarray(input.index*CHUNK,(input.index+1)*CHUNK);return {data:bytes.toString('base64'),sha256:hash(bytes),bytes:bytes.length};
    }
    const operation=this.operations.get(input.operation);assert.equal(operation?.profile,input.profile);assert.equal(operation.epoch,input.epoch);assert.ok(this.enabled&&this.consented,'withdrawn consent stops subsequent image operations');
    if(name==='chunk'){
      const bytes=Buffer.from(input.data,'base64');assert.ok(bytes.length>0&&bytes.length<=CHUNK);assert.ok(this.objectsFor(operation.manifest).some(row=>row.sha256===input.sha256));
      const chunks=operation.chunks.get(input.sha256)??[];chunks[input.index]=bytes;operation.chunks.set(input.sha256,chunks);return {accepted:true};
    }
    if(name==='verify'){
      const item=this.objectsFor(operation.manifest).find(row=>row.sha256===input.sha256),bytes=this.objects.get(input.sha256)??Buffer.concat(operation.chunks.get(input.sha256)??[]);
      assert.ok(item);assert.equal(bytes.length,item.bytes);assert.equal(hash(bytes),item.sha256,'uploaded bytes match the captured original');
      // Transport-order oracle only: actual independent pixel admission has its
      // own backend/browser suite. Distinct recipes must not inherit byte proof.
      if(input.drawing){
        const image=operation.manifest.drawings.find(row=>row.id===input.drawing),parent=operation.manifest.drawings.find(row=>row.id===image?.sourceId);
        assert.equal(image?.sha256,input.sha256);assert.ok(image.pictureTransform);assert.equal(parent?.sha256,image.sourceSha256);
        assert.ok(parent.pictureTransform?operation.verifiedPictures.has(canonical([parent.sha256,parent.sourceSha256,parent.pictureTransform])):operation.verifiedContent.has(parent.sha256),'the exact parent proof must precede its derivative');
        operation.verifiedPictures.add(canonical([image.sha256,image.sourceSha256,image.pictureTransform]));
      }else operation.verifiedContent.add(item.sha256);
      this.objects.set(item.sha256,bytes);return {verified:true};
    }
    if(name==='commit'){
      for(const item of this.objectsFor(operation.manifest))assert.equal(this.objects.get(item.sha256)?.length,item.bytes,'publication requires every original');
      for(const image of operation.manifest.drawings)if(image.pictureTransform)assert.ok(operation.verifiedPictures.has(canonical([image.sha256,image.sourceSha256,image.pictureTransform])),'publication requires each bounded source/recipe proof');
      operation.state='committed';operation.receipt??={schema:'jems.artwork-copy-receipt.v1',operation:operation.id,family:FAMILY,profile:operation.profile,fingerprint:operation.fingerprint,epoch:operation.epoch,erasureVersion:this.erasureVersion,verifiedAt:Date.now(),objects:this.objectsFor(operation.manifest).length,bytes:this.objectsFor(operation.manifest).reduce((sum,row)=>sum+row.bytes,0),heads:[operation.id],branched:false};return operation.receipt;
    }
    throw Error('Unexpected synthetic artwork request: '+name);
  }
}

async function seed(page){
  return page.evaluate(async owner=>{
    window.__owner=owner;window.FG={store:{current:()=>window.__owner?{id:window.__owner}:null}};
    const canvas=document.createElement('canvas');canvas.width=900;canvas.height=560;
    const sheet={version:1,transparent:false,marks:[{tool:'rectangle',color:'#8b5cf6',size:8,points:[{x:30,y:40},{x:210,y:180}]}]};
    art.renderPaper(canvas.getContext('2d'),sheet);
    const png=art.captureSketchPng(canvas,sheet),original=await art.saveDrawing(owner,'Synthetic kept picture',png);
    const working=structuredClone(sheet);working.marks.push({tool:'crayon',color:'#334455',size:12,points:[{x:310,y:210},{x:480,y:280}]});art.renderPaper(canvas.getContext('2d'),working);
    const draft=await art.checkpointSketchDraft(owner,{id:crypto.randomUUID(),revision:0,name:'Synthetic unfinished picture',category:'other',sheet:working},canvas);
    const snapshot=await art.captureArtworkSnapshot(owner,()=>{});
    return {owner,original:{id:original.id,sha256:original.sha256},draft:{id:draft.id,sha256:draft.sha256},snapshot};
  },A);
}
async function pictureChain(page,fixture){
  return page.evaluate(async({owner,sourceId})=>{
    const source=await art.drawing(owner,sourceId),sourcePng=new Blob([source.bytes],{type:source.mime});
    const save=async(id,name,png,parent,recipe)=>{
      const randomUUID=crypto.randomUUID;crypto.randomUUID=()=>id;
      try{return await art.saveDrawing(owner,name,png,parent,undefined,undefined,undefined,undefined,recipe);}finally{crypto.randomUUID=randomUUID;}
    };
    // Reverse ancestry in the IndexedDB primary-key order, so a plain manifest
    // walk would verify the identical-byte child before either of its parents.
    const base=await save('eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee','Exact native source',sourcePng);
    const recipe={schema:'jems.picture-transform.v1',left:8,top:5,right:11,bottom:9,turns:1,flip:true,paper:true,smooth:true};
    const bitmap=await createImageBitmap(sourcePng),canvas=document.createElement('canvas');
    try{art.renderPictureTransform(canvas,art.createPictureTransformBase(bitmap,bitmap.width,bitmap.height),recipe);}finally{bitmap.close();}
    const png=await new Promise((resolve,reject)=>canvas.toBlob(blob=>blob?resolve(blob):reject(Error('Synthetic picture rendering failed')),'image/png'));
    const derivative=await save('bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb','Bounded Picture-tools edit',png,base.id,recipe);
    const identity={schema:'jems.picture-transform.v1',left:0,top:0,right:0,bottom:0,turns:0,flip:false,paper:false,smooth:false};
    // Identity intentionally retains the exact PNG bytes but has a separate
    // source relationship. Hash deduplication must not skip that relationship.
    const identical=await save('00000000-0000-4000-8000-000000000001','Identical-byte child',png,derivative.id,identity);
    const describe=({id,sha256,sourceId,sourceSha256,pictureTransform})=>({id,sha256,sourceId,sourceSha256,pictureTransform});
    return {base:describe(base),derivative:describe(derivative),identical:describe(identical),bundle:await art.exportArtBundle(owner,{drawingIds:[identical.id]}),snapshot:await art.captureArtworkSnapshot(owner,()=>{})};
  },{owner:fixture.owner,sourceId:fixture.original.id});
}
async function start(page,options={}){
  await page.evaluate(({owner,options})=>{
    window.__controller?.dispose();window.__owner=owner;window.FG={store:{current:()=>window.__owner?{id:window.__owner}:null}};window.__statuses=[];window.__aborted=[];
    window.__controller=art.createArtworkContinuity({...options,owner:()=>window.__owner,onStatus:status=>window.__statuses.push(status),transport:{async request(name,input,signal){
      const id=crypto.randomUUID();signal?.addEventListener('abort',()=>window.__aborted.push({name,id,reason:String(signal.reason?.message??signal.reason)}),{once:true});
      const reply=await window.__artTransport({name,input,id});if(reply.failure){if(reply.failure.kind==='network')throw new TypeError(reply.failure.message);throw Error(reply.failure.message);}return reply.value;
    }}});
  },{owner:A,options});
}
const status=page=>page.evaluate(()=>window.__controller.status());
const waitState=(page,state)=>page.waitForFunction(expected=>window.__controller.status().state===expected,state,{timeout:15000});
const retry=page=>page.evaluate(()=>window.__controller.retry());
const stateRecord=page=>page.evaluate(()=>art.withArtTransaction(['meta'],'readonly',tx=>art.artRequest(tx.objectStore('meta').get('artwork-continuity:'+JSON.stringify(window.__owner)))));
async function intact(page,fixture){
  const hashes=await page.evaluate(async({owner,original,draft})=>({original:(await art.drawing(owner,original.id)).sha256,draft:(await art.readSketchDraft(owner,draft.id)).sha256}),fixture);
  assert.deepEqual(hashes,{original:fixture.original.sha256,draft:fixture.draft.sha256},'copy/retry preserves both kept and pre-Keep work');
}
function exactRemote(remote,fixture){for(const [digest,data]of Object.entries(fixture.snapshot.data))assert.deepEqual(remote.objects.get(digest),Buffer.from(data,'base64'),'remote fixture retains every original PNG/source byte');}

async function main(){
  const controllerSha256=hash(readFileSync(controllerPath));
  const bundle=await build({stdin:{contents:`export {createArtworkContinuity,captureArtworkSnapshot} from './src/family-beta/artwork-continuity';export {saveDrawing,updateDrawing,drawing} from './src/assets/private-drawings';export {checkpointSketchDraft,readSketchDraft} from './src/drawing/sketch-drafts';export {renderPaper} from './src/drawing/workspace-engine';export {captureSketchPng} from './src/drawing/sketch';export {artRequest,withArtTransaction} from './src/drawing/library';export {createPictureTransformBase,renderPictureTransform} from './src/drawing/picture-transform';export {exportArtBundle,importArtBundle,restoreArtBundle} from './src/drawing/transfer';`,resolveDir:sourceRoot},bundle:true,write:false,format:'iife',globalName:'art',platform:'browser',define:{'import.meta.env':'{}'}});
  assert.equal(hash(readFileSync(controllerPath)),controllerSha256,'Controller changed while compiling; rerun against one source snapshot.');
  const bundleSha256=hash(Buffer.from(bundle.outputFiles[0].text));
  const server=createServer((req,res)=>{if(req.url==='/fixture.js'){res.setHeader('Content-Type','text/javascript');res.end(bundle.outputFiles[0].text);}else if(req.url==='/'){res.setHeader('Content-Type','text/html');res.end('<!doctype html><html><head><meta charset="utf-8"></head><body><script src="/fixture.js"></script></body></html>');}else{res.writeHead(404);res.end();}}).listen(0,'127.0.0.1');
  await new Promise(resolve=>server.listening?resolve():server.once('listening',resolve));const origin=`http://127.0.0.1:${server.address().port}`,results=[];let browser;
  try{
    browser=await (browserName==='webkit'?webkit:chromium).launch({headless:true}).catch(error=>{results.push({journey:'browser-launch',status:'failed',details:String(error)});throw error;});
    async function journey(name,run){
      const context=await browser.newContext(),remote=new RemoteFixture(),errors=[],unexpected=[];
      await context.route('**/*',route=>{const request=route.request();if(new URL(request.url()).origin!==origin||request.method()!=='GET'){unexpected.push(request.method()+' '+request.url());return route.abort();}return route.continue();});
      await context.exposeBinding('__artTransport',(_source,call)=>remote.request(call));const page=await context.newPage();page.on('pageerror',error=>errors.push(error.message));
      try{await page.goto(origin);const fixture=await seed(page);await run({page,remote,fixture});await intact(page,fixture);assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[]);results.push({journey:name,status:'passed',requests:remote.calls.length});console.log('PASS artwork continuity ('+browserName+'): '+name);}
      catch(error){results.push({journey:name,status:'failed',details:String(error)});throw error;}
      finally{remote.releaseAll();await page.evaluate(()=>window.__controller?.dispose()).catch(()=>{});await context.close();}
    }

    await journey('Picture-tools portable recovery preserves exact PNGs, recipes and remapped source pins',async({page,remote,fixture})=>{
      const chain=await pictureChain(page,fixture);assert.equal(chain.bundle.drawings.length,3);assert.equal(chain.identical.sha256,chain.derivative.sha256);
      assert.notEqual(chain.base.sha256,chain.derivative.sha256);assert.ok(chain.bundle.drawings.find(row=>row.id===chain.base.id),'selected child export includes its native ancestor');
      // Simulate loss of these synthetic local rows, then recover through the
      // public additive restore API after a real browser reload.
      await page.evaluate(ids=>art.withArtTransaction(['drawings'],'readwrite',tx=>{for(const id of ids){tx.objectStore('drawings').delete(id);tx.objectStore('drawingMetadata').delete(id);}}),chain.bundle.drawings.map(row=>row.id));
      await page.reload();
      const roundtrip=await page.evaluate(async({owner,other,bundle,child})=>{
        window.__owner=owner;window.FG={store:{current:()=>({id:window.__owner})}};
        const missing=await art.withArtTransaction(['drawings'],'readonly',tx=>Promise.all(bundle.drawings.map(row=>art.artRequest(tx.objectStore('drawings').get(row.id)))));
        await art.restoreArtBundle(owner,bundle);const restored=await art.exportArtBundle(owner,{drawingIds:[child]});
        window.__owner=other;const imported=await art.importArtBundle(other,bundle);const copied=await art.exportArtBundle(other,{drawingIds:[imported.drawingIds[child]]});
        window.__owner=owner;return {missing:missing.every(row=>row===undefined),restored,copied,mapping:imported.drawingIds};
      },{owner:A,other:B,bundle:chain.bundle,child:chain.identical.id});
      assert.ok(roundtrip.missing);assert.deepEqual(roundtrip.restored.drawings,chain.bundle.drawings,'same-owner recovery preserves exact IDs, source bindings, recipes and PNG bytes');
      assert.equal(roundtrip.copied.drawings.length,3);
      for(const original of chain.bundle.drawings){
        const copied=roundtrip.copied.drawings.find(row=>row.id===roundtrip.mapping[original.id]);assert.ok(copied);assert.notEqual(copied.id,original.id);
        assert.deepEqual(copied,{...original,id:roundtrip.mapping[original.id],...(original.sourceId?{sourceId:roundtrip.mapping[original.sourceId]}:{})},'new-owner import remaps IDs while retaining exact source digest, recipe and bytes');
      }
      assert.equal(remote.calls.length,0,'portable local recovery never contacts the remote transport');
    });

    await journey('automatic copying proves source ancestry before derivatives even with identical PNG bytes',async({page,remote,fixture})=>{
      const chain=await pictureChain(page,fixture),ids=chain.snapshot.manifest.drawings.map(row=>row.id);
      assert.ok(ids.indexOf(chain.identical.id)<ids.indexOf(chain.derivative.id));assert.ok(ids.indexOf(chain.derivative.id)<ids.indexOf(chain.base.id));assert.equal(chain.identical.sha256,chain.derivative.sha256);
      await start(page);await waitState(page,'saved-family');exactRemote(remote,chain);
      const proofs=remote.calls.filter(call=>call.name==='verify').map(call=>call.input),native=proofs.findIndex(row=>row.sha256===chain.base.sha256&&!row.drawing),edit=proofs.findIndex(row=>row.drawing===chain.derivative.id),identity=proofs.findIndex(row=>row.drawing===chain.identical.id);
      assert.ok(native>=0&&native<edit&&edit<identity,'native source proof, bounded derivative proof, then identical-byte child proof');
      assert.equal(proofs[edit].sha256,proofs[identity].sha256,'identical content still receives both distinct recipe proofs');
      assert.equal(proofs.filter(row=>row.sha256===chain.base.sha256&&!row.drawing).length,1,'native duplicate bytes need one content proof');
      const firstProof=remote.calls.findIndex(call=>call.name==='verify'),lastChunk=remote.calls.findLastIndex(call=>call.name==='chunk');assert.ok(lastChunk<firstProof,'all exact byte uploads finish before ancestry verification');
      const chunks=remote.calls.filter(call=>call.name==='chunk'&&call.input.sha256===chain.derivative.sha256);assert.equal(chunks.length,Math.ceil(Buffer.from(chain.snapshot.data[chain.derivative.sha256],'base64').length/CHUNK),'identical parent/child PNG bytes are uploaded once');
      const saved=await stateRecord(page);assert.equal(saved.pending,undefined);assert.equal(saved.receipt.fingerprint,fingerprint(chain.snapshot.manifest));assert.equal(saved.receipt.objects,Object.keys(chain.snapshot.data).length);
    });

    await journey('consent off never begins or uploads; local work remains exact',async({page,remote})=>{
      remote.consented=false;await start(page);await waitState(page,'device-only');assert.deepEqual(remote.calls.map(call=>call.name),['status']);assert.equal((await status(page)).lastVerifiedAt,null);
      assert.equal((await stateRecord(page))?.pending,undefined);
    });

    await journey('lost commit reply reopens the durable outbox and recovers one receipt',async({page,remote,fixture})=>{
      const held=remote.pause('commit');remote.failOnce('commit');await start(page);
      const commit=await bounded(held.waiting,'Admitted artwork commit');
      await page.evaluate(()=>window.dispatchEvent(new PageTransitionEvent('pagehide')));
      assert.equal(await page.evaluate(id=>window.__aborted.some(call=>call.id===id),commit.id),false,'The pagehide handler must leave an admitted commit to its existing recovery path.');
      held.release();await waitState(page,'waiting-connection');const before=await stateRecord(page);assert.ok(before.pending);assert.equal((await status(page)).pendingCount,1);assert.ok((await status(page)).oldestPendingAt>0);
      const count=remote.calls.length;await page.reload();remote.failOnce('status','application','SYNTHETIC_STATUS_UNAVAILABLE');await start(page);await waitState(page,'needs-help');
      assert.equal((await status(page)).pendingCount,1,'reopening exposes the durable pending copy even before server authority can be checked');assert.equal((await status(page)).oldestPendingAt,before.pending.queuedAt);assert.equal((await stateRecord(page)).pending.operation,before.pending.operation);
      await retry(page);await waitState(page,'saved-family');const recovered=await stateRecord(page);
      assert.equal(recovered.pending,undefined);assert.equal(recovered.receipt.operation,before.pending.operation);assert.deepEqual(remote.calls.slice(count).map(call=>call.name),['status','status','lookup','receipt']);assert.equal(remote.calls.filter(call=>call.name==='commit').length,1);assert.equal((await status(page)).pendingCount,0);assert.equal((await status(page)).oldestPendingAt,null);exactRemote(remote,fixture);
    });

    await journey('expired outbox cancels its old identity and requeues the exact current art',async({page,remote,fixture})=>{
      remote.failOnce('begin');await start(page);await waitState(page,'waiting-connection');const pending=(await stateRecord(page)).pending;remote.operations.get(pending.operation).state='expired';
      await retry(page);await waitState(page,'saved-family');const saved=await stateRecord(page);assert.notEqual(saved.receipt.operation,pending.operation);assert.equal(remote.operations.get(pending.operation).state,'cancelled');
      assert.deepEqual(remote.calls.filter(call=>['lookup','cancel'].includes(call.name)).map(call=>[call.name,call.input.operation]),[['lookup',pending.operation],['cancel',pending.operation]]);assert.equal(remote.calls.filter(call=>call.name==='begin').length,2);exactRemote(remote,fixture);
    });

    await journey('copy-choice withdrawal aborts pending admission before any original uploads',async({page,remote})=>{
      const held=remote.pause('begin');await start(page);const begun=await bounded(held.waiting,'Pending admission');remote.consented=false;
      await page.evaluate(()=>window.dispatchEvent(new Event('jems-artwork-choices')));await waitState(page,'device-only');held.release();
      assert.equal(remote.calls.filter(call=>['chunk','verify','commit'].includes(call.name)).length,0);assert.equal(remote.operations.get(begun.input.operation).state,'cancelled');assert.equal((await stateRecord(page)).pending,undefined);assert.ok(await page.evaluate(()=>window.__aborted.some(row=>row.name==='begin')));
    });

    await journey('copy-choice changes recheck authority and parent-only mode never uploads',async({page,remote,fixture})=>{
      remote.consented=false;await start(page);await waitState(page,'device-only');remote.consented=true;remote.epoch='2'.repeat(64);await page.evaluate(()=>window.dispatchEvent(new Event('jems-artwork-choices')));await waitState(page,'saved-family');exactRemote(remote,fixture);
      const before=remote.calls.length;await start(page,{autoSync:false});remote.consented=false;await page.evaluate(()=>window.dispatchEvent(new Event('jems-artwork-choices')));await waitState(page,'device-only');assert.deepEqual(remote.calls.slice(before).map(call=>call.name),['status']);assert.equal(await page.evaluate(()=>window.__statuses.some(row=>row.state==='saved-family')),false,'retained-copy history cannot enable automatic copying or a current saved-family claim');
    });

    await journey('a stale live receipt cannot renew the saved-family claim',async({page,remote})=>{
      await start(page);await waitState(page,'saved-family');const old=(await stateRecord(page)).receipt;
      remote.receiptTransform=receipt=>({...receipt,erasureVersion:receipt.erasureVersion+1});const held=remote.pause('begin',input=>input.operation!==old.operation);
      await start(page);const replacement=await bounded(held.waiting,'Replacement after stale receipt');assert.notEqual(replacement.input.operation,old.operation);
      assert.equal(await page.evaluate(()=>window.__statuses.some(row=>row.state==='saved-family')),false);assert.equal((await status(page)).state,'copying');assert.equal((await stateRecord(page)).receipt,undefined);
      held.release();await waitState(page,'saved-family');assert.notEqual((await stateRecord(page)).receipt.operation,old.operation);
    });

    for(const phase of ['commit','receipt'])await journey('new local edits cannot inherit an older '+phase+' acknowledgement',async({page,remote,fixture})=>{
      if(phase==='receipt'){await start(page);await waitState(page,'saved-family');}
      const held=remote.pause(phase);if(phase==='commit')await start(page);else await page.evaluate(()=>{window.__statuses=[];void window.__controller.retry();});
      const delayed=await bounded(held.waiting,'Old '+phase),oldId=phase==='commit'?delayed.input.operation:delayed.input.snapshot;
      const next=remote.pause('begin',input=>input.operation!==oldId);
      await page.evaluate(async id=>{await art.updateDrawing(window.__owner,id,{name:'Newer child choice'});window.__statuses=[];},fixture.original.id);
      held.release();await bounded(next.waiting,'Fresh snapshot after changed art');assert.equal(await page.evaluate(()=>window.__statuses.some(row=>row.state==='saved-family')),false,'old acknowledgement cannot bless the newer local version');
      const queued=(await stateRecord(page)).pending;assert.notEqual(queued.fingerprint,remote.operations.get(oldId).fingerprint);assert.equal(queued.snapshot.manifest.drawings[0].name,'Newer child choice');next.release();await waitState(page,'saved-family');assert.equal((await stateRecord(page)).receipt.fingerprint,queued.fingerprint);exactRemote(remote,fixture);
    });

    await journey('local receipt-write failure retains the outbox and safely reconciles on reopen',async({page,remote,fixture})=>{
      await page.evaluate(()=>{const put=IDBObjectStore.prototype.put;window.__restoreOutboxPut=()=>{IDBObjectStore.prototype.put=put;};IDBObjectStore.prototype.put=function(value,...args){if(this.name==='meta'&&String(value?.id).startsWith('artwork-continuity:')&&value.receipt&&!value.pending){IDBObjectStore.prototype.put=put;this.transaction.abort();throw new DOMException('Synthetic receipt storage full','QuotaExceededError');}return put.call(this,value,...args);};});
      await start(page);await waitState(page,'needs-help');const pending=(await stateRecord(page)).pending;assert.ok(pending);assert.equal(remote.operations.get(pending.operation).state,'committed');assert.equal((await status(page)).pendingCount,1);
      await page.reload();await start(page);await waitState(page,'saved-family');assert.equal((await stateRecord(page)).receipt.operation,pending.operation);assert.equal(remote.calls.filter(call=>call.name==='commit').length,1);exactRemote(remote,fixture);
    });

    await journey('bounded reads time out, pass list cursors through and abort their transport',async({page,remote})=>{
      await start(page,{autoSync:false,requestTimeoutMs:60});const held=remote.pause('list');await page.evaluate(()=>{window.__readResult=null;void window.__controller.listCopies('opaque-cursor-2').then(value=>window.__readResult={ok:true,value},error=>window.__readResult={error:error.message});});
      const call=await bounded(held.waiting,'Timed list');assert.equal(call.input.after,'opaque-cursor-2');await page.waitForFunction(()=>window.__readResult!==null);assert.deepEqual(await page.evaluate(()=>window.__readResult),{error:'ARTWORK_REQUEST_TIMEOUT'});assert.ok(await page.evaluate(()=>window.__aborted.some(row=>row.name==='list'&&row.reason==='ARTWORK_REQUEST_TIMEOUT')));held.release();assert.equal((await status(page)).lastVerifiedAt,null);
    });

    await journey('A to B to A and lock invalidation fence delayed lists and downloaded bytes',async({page,remote})=>{
      await start(page);await waitState(page,'saved-family');const receipt=(await stateRecord(page)).receipt;await start(page,{autoSync:false});
      const listed=remote.pause('list');await page.evaluate(()=>{window.__readResult=null;void window.__controller.listCopies().then(()=>window.__readResult={ok:true},error=>window.__readResult={error:error.message});});await bounded(listed.waiting,'Profile-bound list');
      await page.evaluate(({a,b})=>{window.__owner=b;window.__controller.invalidate();window.__owner=a;window.__controller.invalidate();},{a:A,b:B});await page.waitForFunction(()=>window.__readResult!==null);assert.deepEqual(await page.evaluate(()=>window.__readResult),{error:'ARTWORK_PROFILE_CHANGED'});listed.release();
      const downloaded=remote.pause('read-chunk');await page.evaluate(operation=>{window.__readResult=null;void window.__controller.downloadCopy(operation).then(()=>window.__readResult={ok:true},error=>window.__readResult={error:error.message});},receipt.operation);await bounded(downloaded.waiting,'Lock-bound download');
      await page.evaluate(()=>{window.__owner=null;window.__controller.invalidate();});await page.waitForFunction(()=>window.__readResult!==null);assert.deepEqual(await page.evaluate(()=>window.__readResult),{error:'ARTWORK_PROFILE_CHANGED'});assert.equal((await status(page)).profile,null);assert.equal((await status(page)).lastVerifiedAt,null);downloaded.release();
      assert.ok(await page.evaluate(()=>['list','read-chunk'].every(name=>window.__aborted.some(row=>row.name===name))));await page.evaluate(owner=>{window.__owner=owner;},A);
    });
  } finally {
    mkdirSync(out,{recursive:true});writeFileSync(out+'/results.json',JSON.stringify({schema:'jems.artwork-continuity-browser.v1',browser:browserName,browserVersion:browser?.version()??null,sourceRoot,controllerSha256,bundleSha256,scope:'synthetic '+browserName+' controller with real IndexedDB, native editable PNGs and injected transport; no live service, admission-renderer, Parent Center UI or physical-device claim',results},null,2));await browser?.close();await new Promise(resolve=>server.close(resolve));
  }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
