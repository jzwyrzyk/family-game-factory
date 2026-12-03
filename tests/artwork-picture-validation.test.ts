import test from 'node:test';
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {build} from 'esbuild';
import {chromium,webkit} from 'playwright';
import {crc32} from '../src/drawing/png-crc';
import {parsePictureTransform,type PictureTransform} from '../src/drawing/picture-transform';
import {artworkVerificationOrder,ARTWORK_COPY_LIMITS,validateArtworkManifest} from '../src/family-beta/artwork-contract';
import {BrowserNativeArtworkVerifier,admitArtwork,admitPictureArtwork} from '../server/beta/native-art';
import {artworkProfilePath} from '../server/beta/artwork-copies';
import {artFixture,manifest,png,sha} from './artwork-copy-fixture';
import {storageConsent} from '../server/beta/continuity';
import {fixtureKey} from './beta-fixture';

const identity:PictureTransform={schema:'jems.picture-transform.v1',left:0,top:0,right:0,bottom:0,turns:0,flip:false,paper:false,smooth:false};
const verifier=()=>new BrowserNativeArtworkVerifier({syntheticUnsandboxed:true,executablePath:process.env.CHROMIUM_PATH??chromium.executablePath()});
const sourceBrowsers = process.env.ARTWORK_PICTURE_BROWSER === 'chromium' ? [chromium] : process.env.ARTWORK_PICTURE_BROWSER === 'webkit' ? [webkit] : [chromium,webkit];
async function renderedPicture(sourceBrowser:typeof chromium){
  const compiled=await build({stdin:{contents:"import {renderPaper,sheetSize} from './src/drawing/workspace-engine'; import {createPictureTransformBase,renderPictureTransform} from './src/drawing/picture-transform'; window.fixture={renderPaper,sheetSize,createPictureTransformBase,renderPictureTransform};",resolveDir:process.cwd()},bundle:true,write:false,format:'iife',platform:'browser'});
  const browser=await sourceBrowser.launch({headless:true,...(sourceBrowser===chromium?{executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']}:{}),env:{PATH:'/usr/bin:/bin'}});
  try{
    const page=await browser.newPage();await page.addScriptTag({content:compiled.outputFiles[0].text});
    const sheet={version:1 as const,transparent:false,marks:[{tool:'crayon' as const,color:'#6942c9',size:16,points:[{x:70,y:90,p:0.4},{x:240,y:300,p:0.7},{x:380,y:130,p:0.6}]},{tool:'circle' as const,color:'#003c61',size:8,points:[{x:420,y:80},{x:670,y:300}]}]},recipe={...identity,left:8,top:5,right:11,bottom:9,turns:1,flip:true,paper:true,smooth:true};
    const result=await page.evaluate(({sheet,recipe})=>{
      const f=(window as any).fixture,canvas=document.createElement('canvas'),size=f.sheetSize(sheet);canvas.width=size.width;canvas.height=size.height;f.renderPaper(canvas.getContext('2d'),sheet);
      const parent=canvas.toDataURL('image/png').split(',')[1],base=f.createPictureTransformBase(canvas,canvas.width,canvas.height),edited=document.createElement('canvas');f.renderPictureTransform(edited,base,recipe);
      const child=edited.toDataURL('image/png').split(',')[1];edited.getContext('2d')!.fillStyle='#ff0000';edited.getContext('2d')!.fillRect(5,5,10,10);return {parent,child,forged:edited.toDataURL('image/png').split(',')[1]};
    },{sheet,recipe});
    const raster=Buffer.from(result.parent,'base64'),data=Buffer.from(JSON.stringify(sheet)),chunk=Buffer.alloc(data.length+12);chunk.writeUInt32BE(data.length);chunk.write('jeMS',4);data.copy(chunk,8);chunk.writeUInt32BE(crc32(chunk.subarray(4,-4)),chunk.length-4);
    return {parent:Buffer.concat([raster.subarray(0,33),chunk,raster.subarray(33)]),child:Buffer.from(result.child,'base64'),forged:Buffer.from(result.forged,'base64'),recipe};
  }finally{await browser.close();}
}
for (const sourceBrowser of sourceBrowsers) test('trusted Picture-tools replay retains exact native parent and derivative bytes from '+sourceBrowser.name(),async t=>{
  const picture=await renderedPicture(sourceBrowser),runtime=verifier(),original=sha(picture.child);
  await admitArtwork(picture.parent,[],runtime);const admitted=await admitPictureArtwork(picture.child,picture.parent,picture.recipe,runtime);
  assert.equal(admitted.kind,'validated-picture-transform');assert.equal(admitted.parentSha256,sha(picture.parent));assert.equal(sha(picture.child),original);
  await assert.rejects(admitPictureArtwork(picture.forged,picture.parent,picture.recipe,runtime),/ARTWORK_SOURCE_MISMATCH/);
  await assert.rejects(admitPictureArtwork(picture.child,picture.parent,{...picture.recipe,flip:false},runtime),/ARTWORK_SOURCE_MISMATCH/);
  assert.throws(()=>parsePictureTransform({...identity,left:46}),/ARTWORK_PICTURE_TRANSFORM_INVALID/);assert.throws(()=>parsePictureTransform({...identity,url:'https://untrusted.invalid'}),/ARTWORK_PICTURE_TRANSFORM_INVALID/);
  const family=await artFixture(runtime),graph=manifest(picture.parent),parent=graph.drawings[0];
  graph.drawings.push({...manifest(picture.child).drawings[0],sourceId:parent.id,sourceSha256:parent.sha256,pictureTransform:picture.recipe});
  const pending=await family.begin(graph);await upload(family,pending,[picture.parent,picture.child]);
  for(const proof of artworkVerificationOrder(graph))await family.call('verify',{operation:pending.op,epoch:pending.epoch,...proof});
  const receipt=await family.call('commit',{operation:pending.op,epoch:pending.epoch}) as {objects:number};
  assert.equal(receipt.objects,2,'Exact graph passed the family copy service with synthetic consent and data.');
  t.diagnostic(sourceBrowser.name()+': exact parent '+sha(picture.parent)+'; exact derivative '+original);
});

async function upload(x:Awaited<ReturnType<typeof artFixture>>,start:Awaited<ReturnType<Awaited<ReturnType<typeof artFixture>>['begin']>>,bytes:Buffer[]){
  for(const data of bytes)if((start.result as {upload:string[]}).upload.includes(sha(data)))for(let offset=0,index=0;offset<data.length;offset+=ARTWORK_COPY_LIMITS.chunkBytes,index++)await x.call('chunk',{operation:start.op,epoch:start.epoch,sha256:sha(data),index,data:data.subarray(offset,offset+ARTWORK_COPY_LIMITS.chunkBytes).toString('base64')});
}
test('published reviewed bytes cannot impersonate another parent; valid identical-byte edits need separate idempotent proofs',async()=>{
  const runtime=verifier();let renders=0;const x=await artFixture({verify:async(bytes,source,engine)=>{renders++;return runtime.verify(bytes,source,engine);}}),white=png(false),marked=png(false,true),m=manifest(white),second=manifest(marked).drawings[0];m.drawings.push(second);
  await x.d.withFamily(x.a.id,async(tx,f)=>{f.approvedArt=[sha(white),sha(marked)];tx.set(x.d.path(f.id),f);});
  const first=await x.begin(m);await upload(x,first,[white,marked]);for(const proof of artworkVerificationOrder(m))await x.call('verify',{operation:first.op,epoch:first.epoch,...proof});await x.call('commit',{operation:first.op,epoch:first.epoch});assert.equal(renders,0);
  const falseClaim={...second,id:randomUUID(),sourceId:m.drawings[0].id,sourceSha256:sha(white),pictureTransform:identity},forged={...m,drawings:[...m.drawings,falseClaim]},bad=await x.begin(forged,first.op);
  await x.call('verify',{operation:bad.op,epoch:bad.epoch,sha256:sha(marked)});
  await assert.rejects(x.call('commit',{operation:bad.op,epoch:bad.epoch}),/ARTWORK_PICTURE_PROOF_REQUIRED/);
  const wrong={operation:bad.op,epoch:bad.epoch,sha256:sha(marked),drawing:falseClaim.id};await assert.rejects(x.call('verify',wrong),/ARTWORK_SOURCE_MISMATCH/);await assert.rejects(x.call('verify',wrong),/ARTWORK_SOURCE_MISMATCH/);assert.equal(renders,1,'A rejected relationship is cached without invalidating the original content.');
  const sameWhite={...m.drawings[0],id:randomUUID(),sourceId:m.drawings[0].id,sourceSha256:sha(white),pictureTransform:identity},sameMarked={...second,id:randomUUID(),sourceId:second.id,sourceSha256:sha(marked),pictureTransform:identity};
  const valid={...m,drawings:[sameWhite,sameMarked,...m.drawings]},good=await x.begin(valid,first.op);assert.deepEqual(artworkVerificationOrder(valid).map(p=>p.drawing??p.sha256),[sha(white),sameWhite.id,sha(marked),sameMarked.id]);
  for(const proof of artworkVerificationOrder(valid))await x.call('verify',{operation:good.op,epoch:good.epoch,...proof});assert.equal(renders,3);await x.call('verify',{operation:good.op,epoch:good.epoch,sha256:sha(marked),drawing:sameMarked.id});assert.equal(renders,3);
  const receipt=await x.call('commit',{operation:good.op,epoch:good.epoch}) as any;assert.equal(receipt.objects,2,'Identical bytes remain deduplicated.');
  const changed=structuredClone(valid);changed.drawings[0].pictureTransform={...identity,flip:true};const conflict=await x.begin(changed,good.op);await x.call('verify',{operation:conflict.op,epoch:conflict.epoch,sha256:sha(white),drawing:sameWhite.id});await assert.rejects(x.call('commit',{operation:conflict.op,epoch:conflict.epoch}),/ARTWORK_IMMUTABLE_CONFLICT/);
  const object=await x.d.db.run(tx=>tx.get<any>(artworkProfilePath(x.a.id,x.profile)+'/objects/'+sha(marked)));assert.equal(object.admission.kind,'reviewed-external-png');assert.equal(Object.keys(object.pictureProofs).length,1);
});
test('unadmitted parents, malformed recipes and proof capacity fail before publication',async()=>{
  let renders=0;const x=await artFixture({verify:async()=>{renders++;}}),bytes=png(false),m=manifest(bytes),base=m.drawings[0];
  const edited={...base,id:randomUUID(),sourceId:base.id,sourceSha256:base.sha256,pictureTransform:identity};m.drawings.unshift(edited);const start=await x.begin(m);await upload(x,start,[bytes]);
  await assert.rejects(x.call('verify',{operation:start.op,epoch:start.epoch,sha256:base.sha256,drawing:edited.id}),/ARTWORK_TRANSFORM_SOURCE_UNAVAILABLE/);assert.equal(renders,0);await assert.rejects(x.call('verify',{operation:start.op,epoch:start.epoch,sha256:base.sha256}),/ART_REVIEW_REQUIRED/);
  await x.d.withFamily(x.a.id,async(tx,f)=>{f.approvedArt=[base.sha256];tx.set(x.d.path(f.id),f);});await x.call('verify',{operation:start.op,epoch:start.epoch,sha256:base.sha256});await x.call('verify',{operation:start.op,epoch:start.epoch,sha256:base.sha256,drawing:edited.id});await x.call('commit',{operation:start.op,epoch:start.epoch});
  let parent=start.op;for(let i=1;i<16;i++){const derivative={...edited,id:randomUUID(),pictureTransform:{...identity,left:i}},next=await x.begin({...m,drawings:[base,derivative]},parent);await x.call('verify',{operation:next.op,epoch:next.epoch,sha256:base.sha256,drawing:derivative.id});await x.call('commit',{operation:next.op,epoch:next.epoch});parent=next.op;}
  const derivative={...edited,id:randomUUID(),pictureTransform:{...identity,left:16}},full=await x.begin({...m,drawings:[base,derivative]},parent);await assert.rejects(x.call('verify',{operation:full.op,epoch:full.epoch,sha256:base.sha256,drawing:derivative.id}),/ARTWORK_PICTURE_CAPACITY_REQUIRED/);assert.equal(renders,16);
  const invalid=structuredClone(m);delete invalid.drawings[0].sourceId;delete invalid.drawings[0].sourceSha256;assert.throws(()=>validateArtworkManifest(invalid),/INVALID_ARTWORK_MANIFEST/);
});
test('a recipe replay cannot publish after its captured consent is withdrawn',async()=>{
  let entered!:()=>void,release!:()=>void;const ready=new Promise<void>(ok=>entered=ok),held=new Promise<void>(ok=>release=ok);
  const x=await artFixture({verify:async(_bytes,source)=>{assert.equal('kind' in source&&source.kind,'picture');entered();await held;}}),bytes=png(false),m=manifest(bytes),base=m.drawings[0],image={...base,id:randomUUID(),sourceId:base.id,sourceSha256:base.sha256,pictureTransform:identity};m.drawings.push(image);
  await x.d.withFamily(x.a.id,async(tx,f)=>{f.approvedArt=[base.sha256];tx.set(x.d.path(f.id),f);});const start=await x.begin(m);await upload(x,start,[bytes]);await x.call('verify',{operation:start.op,epoch:start.epoch,sha256:base.sha256});
  const work=x.call('verify',{operation:start.op,epoch:start.epoch,sha256:base.sha256,drawing:image.id});await ready;
  await storageConsent(x.d,x.a.id,x.cookies,fixtureKey,{notice:x.d.config.continuity!.notice,profiles:[],domains:[],acknowledged:true});release();await assert.rejects(work,/STORAGE_CONSENT_REQUIRED/);
  const object=await x.d.db.run(tx=>tx.get<any>(artworkProfilePath(x.a.id,x.profile)+'/objects/'+base.sha256));assert.equal(object.pictureProofs,undefined);assert.equal((await x.d.db.run(tx=>tx.page(artworkProfilePath(x.a.id,x.profile)+'/snapshots','',2))).length,0);assert.equal((await x.d.db.run(tx=>tx.get<any>(x.d.path(x.a.id)+'/metadata/artwork-budget'))).active,undefined);
});

test('a historical format refusal gets a bounded retry without discarding original bytes',async()=>{
 let renders=0;
 const family=await artFixture({verify:async()=>{renders++;}});
 const bytes=png(),pending=await family.begin(manifest(bytes));
 await upload(family,pending,[bytes]);
 const path=artworkProfilePath(family.a.id,family.profile)+'/objects/'+sha(bytes);
 await family.d.db.run(async tx=>{
  const object=await tx.get<any>(path);
  tx.set(path,{...object,validation:{attempts:1,failed:'ARTWORK_SOURCE_REJECTED'}});
 });
 const request={operation:pending.op,epoch:pending.epoch,sha256:sha(bytes)};
 await family.call('verify',request);
 await family.call('verify',request);
 assert.equal(renders,1);
 const object=await family.d.db.run(tx=>tx.get<any>(path));
 assert.equal(object.validation.attempts,2);
 assert.equal(object.admission.sha256,sha(bytes));
});
