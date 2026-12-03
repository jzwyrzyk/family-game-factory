import test from 'node:test';
import assert from 'node:assert/strict';
import {build} from 'esbuild';
import {resolve} from 'node:path';
import {chromium,webkit,type BrowserType} from 'playwright';
import {readFile} from 'node:fs/promises';
import {crc32} from '../src/drawing/png-crc';
import {BrowserNativeArtworkVerifier,inspectArtworkPng,admitArtwork} from '../server/beta/native-art';
import {png,sha} from './artwork-copy-fixture';
import {maxSheetBytes,maxPointsPerMark,type Sheet} from '../src/drawing/workspace-engine';
import type {CrayonSource} from '../src/drawing/crayon-source';
const fixtureVerifier=()=>new BrowserNativeArtworkVerifier({syntheticUnsandboxed:true,executablePath:process.env.CHROMIUM_PATH??chromium.executablePath()});

test('native replay independently rejects a forged raster paired with a valid blank source',async()=>{
 const verifier=fixtureVerifier();const good=png(),bad=png(true,true);
 await admitArtwork(good,[],verifier);await assert.rejects(admitArtwork(bad,[],verifier),/ARTWORK_SOURCE_MISMATCH/);assert.notEqual(sha(good),sha(bad));
 const external=png(false);await assert.rejects(admitArtwork(external,[],verifier),/ART_REVIEW_REQUIRED/);await admitArtwork(external,[sha(external)],verifier);
});
test('unknown metadata, compressed trailing data and absent validator fail closed',async()=>{
 const bytes=png(),withTail=Buffer.concat([bytes,Buffer.from('extra identifying metadata')]);assert.throws(()=>inspectArtworkPng(withTail),/ARTWORK_SOURCE_REJECTED/);
 const verifier=new BrowserNativeArtworkVerifier({executablePath:'/does-not-exist/artwork-chromium',syntheticUnsandboxed:true});await assert.rejects(admitArtwork(bytes,[],verifier),/ARTWORK_VALIDATOR_UNAVAILABLE/);
});
async function browserOriginal(kind:BrowserType,sheet:Sheet){
 const compiled=await build({stdin:{contents:"import {renderPaper,prepareStamps,sheetSize} from './src/drawing/workspace-engine'; window.paper={renderPaper,prepareStamps,sheetSize};",resolveDir:process.cwd()},bundle:true,write:false,format:'iife',platform:'browser'});
 const browser=await kind.launch({headless:true,...(kind===chromium?{executablePath:process.env.CHROMIUM_PATH??chromium.executablePath(),args:['--no-sandbox']}:{}),env:{PATH:'/usr/bin:/bin',...(process.env.ARTWORK_TEST_LIBRARY_PATH?{LD_LIBRARY_PATH:process.env.ARTWORK_TEST_LIBRARY_PATH}:{})}});
 try{const context=await browser.newContext();await context.route('**/*',async route=>{const match=/^https:\/\/fixture\.invalid\/jems-art\/gem_(blue|gold|mint)\.webp$/.exec(route.request().url());if(match)return route.fulfill({contentType:'image/webp',body:await readFile(resolve('public/jems-art/gem_'+match[1]+'.webp'))});if(route.request().url()==='https://fixture.invalid/')return route.fulfill({body:'<!doctype html><title>Synthetic paper</title>',contentType:'text/html'});await route.abort();});const page=await context.newPage();await page.goto('https://fixture.invalid/');await page.addScriptTag({content:compiled.outputFiles[0].text});
   const original=await page.evaluate(async sheet=>{const paper=(window as any).paper;await paper.prepareStamps();const canvas=document.createElement('canvas'),size=paper.sheetSize(sheet);canvas.width=size.width;canvas.height=size.height;paper.renderPaper(canvas.getContext('2d'),sheet);return canvas.toDataURL('image/png').split(',')[1];},sheet);
   const raster=Buffer.from(original,'base64'),data=Buffer.from(JSON.stringify(sheet)),chunk=Buffer.alloc(data.length+12);chunk.writeUInt32BE(data.length);chunk.write('jeMS',4);data.copy(chunk,8);chunk.writeUInt32BE(crc32(chunk.subarray(4,-4)),chunk.length-4);return Buffer.concat([raster.subarray(0,33),chunk,raster.subarray(33)]);
 }finally{await browser.close();}
}
test('expanded editable drawings share the same bounded source budget with family-copy admission',async()=>{
 const sheet:Sheet={version:1,transparent:true,marks:Array.from({length:8},(_,mark)=>({
  tool:'brush',color:'#202b39',size:4,points:Array.from({length:maxPointsPerMark},(_,point)=>({
   x:100.125+point%160,y:100.375+mark*20,p:.5,
  })),
 }))};
 const source=Buffer.from(JSON.stringify(sheet));
 assert.ok(source.length>1024*1024,'this fixture crosses the old one-MiB server ceiling');
 assert.ok(source.length<=maxSheetBytes,'the document stays inside the editor’s shared byte allowance');
 const bytes=await browserOriginal(chromium,sheet),fingerprint=sha(bytes);
 assert.deepEqual(inspectArtworkPng(bytes).sheet,sheet);
 assert.equal((await admitArtwork(bytes,[],fixtureVerifier(),'sheet')).kind,'validated-native-sheet');
 assert.equal(sha(bytes),fingerprint,'admission retains every original byte and editable mark');
 // Whitespace is valid JSON but still consumes transport/parser work. Bound
 // the raw ancillary chunk before decoding, in addition to parseSheet's data.
 const oversized=Buffer.concat([source,Buffer.alloc(maxSheetBytes+1-source.length,32)]);
 const chunk=Buffer.alloc(oversized.length+12);chunk.writeUInt32BE(oversized.length);chunk.write('jeMS',4);
 oversized.copy(chunk,8);chunk.writeUInt32BE(crc32(chunk.subarray(4,-4)),chunk.length-4);
 const oldChunkEnd=33+bytes.readUInt32BE(33)+12;
 const tooLarge=Buffer.concat([bytes.subarray(0,33),chunk,bytes.subarray(oldChunkEnd)]);
 assert.throws(()=>inspectArtworkPng(tooLarge),/ARTWORK_SOURCE_REJECTED/);
});
for(const kind of [chromium,webkit])test('admits exact original/source replay for '+kind.name(),async t=>{
 const sheet:Sheet={version:1,transparent:false,marks:[{tool:'crayon',color:'#6942c9',size:14,points:[{x:40,y:60,p:0.3},{x:80,y:95,p:0.7},{x:150,y:50,p:0.4}]},{tool:'circle',color:'#002d61',size:8,points:[{x:250,y:80},{x:400,y:250}]},{tool:'stamp',stamp:'gold',color:'#ffffff',size:40,points:[{x:600,y:100},{x:760,y:250}]}]};
 const original=await browserOriginal(kind,sheet),fingerprint=sha(original),verifier=fixtureVerifier();
 const admission=await admitArtwork(original,[],verifier);
 assert.equal(admission.kind,'validated-native-sheet');
 assert.equal(admission.sha256,fingerprint);
 assert.equal(sha(original),fingerprint,'Admission preserves the original and editable bytes.');
 t.diagnostic(kind.name()+': accepted exact original '+fingerprint);
});

async function legacyOriginal(source:CrayonSource,forged=false){
 const compiled=await build({stdin:{contents:"import {renderStrokes,includeCrayonSource} from './src/drawing/crayon-source'; window.crayons={renderStrokes,includeCrayonSource};",resolveDir:process.cwd()},bundle:true,write:false,format:'iife',platform:'browser'});
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,headless:true,args:['--no-sandbox'],env:{PATH:'/usr/bin:/bin'}});
 try{const page=await browser.newPage();await page.addScriptTag({content:compiled.outputFiles[0].text});const raw=await page.evaluate(async({source,forged})=>{
  const canvas=document.createElement('canvas');canvas.width=900;canvas.height=560;const ctx=canvas.getContext('2d')!;(window as any).crayons.renderStrokes(ctx,source.strokes,source.transparent);if(forged){ctx.fillStyle='#ff0000';ctx.fillRect(810,410,10,10);}
  const png=await new Promise<Blob>(resolve=>canvas.toBlob(blob=>resolve(blob!),'image/png')),blob=(window as any).crayons.includeCrayonSource(png,source),data=new Uint8Array(await blob.arrayBuffer());return Array.from(data);
 },{source,forged});return Buffer.from(raw);}finally{await browser.close();}
}
test('legacy binary native sources retain exact 64/32-coordinate rasters and blank protected drafts',async()=>{
 const source:CrayonSource={transparent:false,strokes:[{color:'#202b39',size:8,points:[{x:40,y:70},{x:150,y:190},{x:230,y:90}]}]},bytes=await legacyOriginal(source),verifier=fixtureVerifier();
 assert.equal((await admitArtwork(bytes,[],verifier,'crayon')).kind,'validated-native-crayon');await assert.rejects(admitArtwork(bytes,[],verifier,'sheet'),/ARTWORK_SOURCE_REJECTED/);
 const historic=Buffer.from(bytes);for(let offset=8;offset<historic.length;){const length=historic.readUInt32BE(offset),end=offset+12+length;if(historic.toString('ascii',offset+4,offset+8)==='jeMS'){let position=offset+12;const count=historic.readUInt16BE(offset+10);for(let i=0;i<count;i++){const points=historic.readUInt16BE(position+2);position+=4;for(let point=0;point<points;point++){historic.writeUInt16BE(historic.readUInt16BE(position)/2,position);historic.writeUInt16BE(historic.readUInt16BE(position+2)/2,position+2);position+=4;}}historic.writeUInt32BE(crc32(historic.subarray(offset+4,end-4)),end-4);}offset=end;}
 const fingerprint=sha(historic);await admitArtwork(historic,[],verifier,'crayon');assert.equal(sha(historic),fingerprint);
 await assert.rejects(admitArtwork(await legacyOriginal(source,true),[],verifier,'crayon'),/ARTWORK_SOURCE_MISMATCH/);
 const blank=await legacyOriginal({transparent:true,strokes:[]});assert.equal((await admitArtwork(blank,[],verifier,'crayon')).kind,'validated-native-crayon');
});

test('only fixed full-precision RGB(A) WebKit metadata selects its exact replay',async()=>{
 const original = png();
 const afterSource = 33 + 12 + original.readUInt32BE(33);
 const chunk = (channels:number[]) => {
  const bytes=Buffer.alloc(12+channels.length);
  bytes.writeUInt32BE(channels.length);
  bytes.write('sBIT',4);
  Buffer.from(channels).copy(bytes,8);
  bytes.writeUInt32BE(crc32(bytes.subarray(4,-4)),bytes.length-4);
  return bytes;
 };
 const withBits = (...chunks:Buffer[]) => Buffer.concat([original.subarray(0,afterSource),...chunks,original.subarray(afterSource)]);
 const full = chunk([8,8,8,8]);
 assert.equal(inspectArtworkPng(original).engine,'chromium');
 const calls:string[]=[];
 const exact = withBits(full);
 await assert.rejects(admitArtwork(exact,[],{verify:async(_bytes,_source,engine)=>{
  calls.push(engine!);throw Error('ARTWORK_SOURCE_MISMATCH');
 }}),/ARTWORK_SOURCE_MISMATCH/);
 assert.deepEqual(calls,['webkit']);
 for(const invalid of [withBits(chunk([8,8,8,7])),withBits(chunk([8,8,8])),withBits(full,full)]){
  assert.throws(()=>inspectArtworkPng(invalid),/ARTWORK_SOURCE_REJECTED/);
 }
});
