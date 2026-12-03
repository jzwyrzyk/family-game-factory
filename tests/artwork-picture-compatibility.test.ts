import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {dirname,resolve} from 'node:path';
import {build} from 'esbuild';
import {chromium,webkit,type Browser} from 'playwright';
import {crc32} from '../src/drawing/png-crc';
import {parseSheet,type Sheet} from '../src/drawing/workspace-engine';
import {parsePictureTransform,type PictureTransform} from '../src/drawing/picture-transform';
import {BrowserNativeArtworkVerifier,admitArtwork,admitPictureArtwork} from '../server/beta/native-art';

const sha=(value:Buffer|string)=>createHash('sha256').update(value).digest('hex');
const output=resolve('test-results/artwork-picture-compatibility/results.json');
function pngStructure(bytes:Buffer){
  const chunks:{kind:string;length:number}[]=[];
  let at=8,reachedIend=false,overrun=false,ihdr:Record<string,number>|null=null;
  while(at+12<=bytes.length&&chunks.length<64){
    const length=bytes.readUInt32BE(at),kind=bytes.toString('ascii',at+4,at+8),end=at+length+12;
    chunks.push({kind,length});if(end>bytes.length){overrun=true;break;}
    if(kind==='IHDR'&&length===13)ihdr={width:bytes.readUInt32BE(at+8),height:bytes.readUInt32BE(at+12),bitDepth:bytes[at+16],colorType:bytes[at+17],compression:bytes[at+18],filter:bytes[at+19],interlace:bytes[at+20]};
    at=end;if(kind==='IEND'){reachedIend=true;break;}
  }
  return {signature:bytes.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10])),chunks,ihdr,reachedIend,overrun,chunksTruncated:chunks.length===64&&!reachedIend,remainingBytes:Math.max(0,bytes.length-at)};
}
const recipe:PictureTransform={schema:'jems.picture-transform.v1',left:8,top:5,right:11,bottom:9,turns:1,flip:true,paper:true,smooth:true};
const sheet:Sheet={version:1,transparent:false,marks:[
  {tool:'crayon',color:'#6942c9',size:16,points:[{x:70,y:90,p:0.4},{x:240,y:300,p:0.7},{x:380,y:130,p:0.6}]},
  {tool:'circle',color:'#003c61',size:8,points:[{x:420,y:80},{x:670,y:300}]},
]};
type Outcome={state:'accepted';kind:string;renderer:string|null}|{state:'unsupported';code:'ARTWORK_SOURCE_MISMATCH'|'ARTWORK_SOURCE_REJECTED'};
async function classify(work:()=>Promise<{kind:string;renderer:string|null}>):Promise<Outcome>{
  try{const result=await work();return {state:'accepted',kind:result.kind,renderer:result.renderer};}
  catch(error){
    // Only the contract's explicit content/format refusal is a compatibility
    // result. Missing browsers, timeouts and unexpected errors fail this test.
    if(error instanceof Error&&(error.message==='ARTWORK_SOURCE_MISMATCH'||error.message==='ARTWORK_SOURCE_REJECTED'))return {state:'unsupported',code:error.message};
    throw error;
  }
}

test('requires exact WebKit original and derivative eligibility before reporting compatibility', {timeout:120000},async t=>{
  const executablePath=process.env.CHROMIUM_PATH??chromium.executablePath();
  const evidence:Record<string,any>={
    schema:'jems.artwork-picture-compatibility.v1',observedAt:new Date().toISOString(),status:'in-progress',
    source:{head:execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8'}).trim(),tree:execFileSync('git',['rev-parse','HEAD^{tree}'],{encoding:'utf8'}).trim(),dirty:!!execFileSync('git',['status','--porcelain'],{encoding:'utf8'}).trim(),files:{}},
    sourceBrowser:{engine:'webkit',version:null,launched:false,generated:false},
    validator:{engine:'webkit',version:null,syntheticUnsandboxed:true,productionSandboxQualified:false}, chromiumComparison:{executablePath,version:null},
    recipe,receiptPublished:false,fullCopyAdmissibility:{state:'not-evaluated'},
  };
  let browser:Browser|undefined,probe:Browser|undefined,stage='source-provenance';
  let parent:Buffer|undefined,derivative:Buffer|undefined,originalParent:Buffer|undefined,originalDerivative:Buffer|undefined;
  const unchanged=()=>{if(parent&&originalParent)assert.deepEqual(parent,originalParent,'Compatibility evaluation must preserve every original parent byte.');if(derivative&&originalDerivative)assert.deepEqual(derivative,originalDerivative,'Compatibility evaluation must preserve every derivative byte.');};
  try{
    for(const path of ['tests/artwork-picture-compatibility.test.ts','server/beta/native-art.ts','src/drawing/native-art-replay.ts','src/drawing/workspace-engine.ts','src/drawing/picture-transform.ts','src/drawing/png-replay.ts','src/family-beta/artwork-contract.ts'])evidence.source.files[path]=sha(await readFile(path));
    const parsedSheet=parseSheet(sheet);parsePictureTransform(recipe);
    const compiled=await build({stdin:{contents:"import {renderPaper,sheetSize} from './src/drawing/workspace-engine'; import {createPictureTransformBase,renderPictureTransform} from './src/drawing/picture-transform'; window.fixture={renderPaper,sheetSize,createPictureTransformBase,renderPictureTransform};",resolveDir:process.cwd()},bundle:true,write:false,format:'iife',platform:'browser'});
    evidence.source.fixtureBundleSha256=sha(compiled.outputFiles[0].text);
    stage='webkit-launch';browser=await webkit.launch({headless:true,env:{PATH:'/usr/bin:/bin'}});
    evidence.validator.version=browser.version();
    evidence.sourceBrowser={engine:'webkit',version:browser.version(),launched:true,generated:false};
    const context=await browser.newContext({serviceWorkers:'block',acceptDownloads:false,permissions:[]});await context.route('**/*',route=>route.abort('blockedbyclient'));
    const page=await context.newPage();await page.addScriptTag({content:compiled.outputFiles[0].text});
    stage='webkit-parent';const encoded=await page.evaluate(sheet=>{
      const f=(window as any).fixture,canvas=document.createElement('canvas'),size=f.sheetSize(sheet);canvas.width=size.width;canvas.height=size.height;f.renderPaper(canvas.getContext('2d'),sheet);return canvas.toDataURL('image/png').split(',')[1];
    },sheet);
    const raster=Buffer.from(encoded,'base64'),source=Buffer.from(JSON.stringify(sheet)),chunk=Buffer.alloc(source.length+12);chunk.writeUInt32BE(source.length);chunk.write('jeMS',4);source.copy(chunk,8);chunk.writeUInt32BE(crc32(chunk.subarray(4,-4)),chunk.length-4);
    parent=Buffer.concat([raster.subarray(0,33),chunk,raster.subarray(33)]);originalParent=Buffer.from(parent);
    stage='webkit-derivative';const transformed=await page.evaluate(async({data,recipe})=>{
      const bytes=Uint8Array.from(atob(data),c=>c.charCodeAt(0)),bitmap=await createImageBitmap(new Blob([bytes],{type:'image/png'}));
      let base:HTMLCanvasElement|undefined,canvas:HTMLCanvasElement|undefined;
      try{const f=(window as any).fixture;base=f.createPictureTransformBase(bitmap,bitmap.width,bitmap.height);canvas=document.createElement('canvas');f.renderPictureTransform(canvas,base,recipe);return {data:canvas.toDataURL('image/png').split(',')[1],width:canvas.width,height:canvas.height};}
      finally{bitmap.close();if(base)base.width=base.height=1;if(canvas)canvas.width=canvas.height=1;}
    },{data:parent.toString('base64'),recipe});
    derivative=Buffer.from(transformed.data,'base64');originalDerivative=Buffer.from(derivative);evidence.sourceBrowser.generated=true;
    evidence.originals={parent:{sha256:sha(parent),bytes:parent.length,width:900,height:560},derivative:{sha256:sha(derivative),bytes:derivative.length,width:transformed.width,height:transformed.height}};
    await browser.close();browser=undefined;
    // Probe the same executable used by the isolated verifier. Its version is
    // runtime provenance, not a claim about the production sandbox/container.
    stage='chromium-version-probe';probe=await chromium.launch({executablePath,headless:true,chromiumSandbox:false,env:{PATH:'/usr/bin:/bin'},timeout:15000,args:['--disable-dev-shm-usage','--disable-background-networking','--disable-breakpad','--disable-crash-reporter','--disable-extensions']});
    evidence.chromiumComparison.version=probe.version();await probe.close();probe=undefined;
    const runtime=new BrowserNativeArtworkVerifier({executablePath,syntheticUnsandboxed:true,timeoutMs:15000});
    stage='native-parent-admission';const parentAdmission=await classify(()=>admitArtwork(parent!,[],runtime));unchanged();evidence.parentAdmission=parentAdmission;
    // Synthetic diagnosis only: bypass the format-admission decision to learn
    // whether the unchanged parent raster also differs from its parsed marks.
    // This result never grants admission or changes complete-copy eligibility.
    stage='diagnostic-only-parent-raster-replay';
    let rasterDiagnostic:{state:'matched'|'mismatch'|'rejected';code?:string};
    try{await runtime.verify(parent,parsedSheet);rasterDiagnostic={state:'matched'};}
    catch(error){
      if(error instanceof Error&&(error.message==='ARTWORK_SOURCE_MISMATCH'||error.message==='ARTWORK_SOURCE_REJECTED'))rasterDiagnostic={state:error.message==='ARTWORK_SOURCE_MISMATCH'?'mismatch':'rejected',code:error.message};
      else throw error;
    }
    unchanged();evidence.parentRasterReplayDiagnostic={engine:'chromium',diagnosticOnly:true,admissionGranted:false,...rasterDiagnostic};
    t.diagnostic('Diagnostic-only WebKit parent raster replay: '+JSON.stringify(evidence.parentRasterReplayDiagnostic));
    // Evaluate recipe raster compatibility independently even when the native
    // parent is unsupported. This helper result grants no family admission.
    stage='independent-derivative-replay';const derivativeReplay=await classify(()=>admitPictureArtwork(derivative!,parent!,recipe,runtime));unchanged();evidence.derivativeReplay=derivativeReplay;
    if(parentAdmission.state==='accepted')assert.equal(parentAdmission.kind,'validated-native-sheet');
    if(derivativeReplay.state==='accepted')assert.equal(derivativeReplay.kind,'validated-picture-transform');
    const blockedBy=[...(parentAdmission.state==='unsupported'?['native-parent']:[]),...(derivativeReplay.state==='unsupported'?['derivative-replay']:[])];
    evidence.fullCopyAdmissibility={state:blockedBy.length?'blocked':'compatible',blockedBy,meaning:blockedBy.length?'No complete family copy may be admitted for these exact bytes.':'Both replay checks accept these exact bytes; ordinary family/profile/device/consent/receipt gates are still required.'};
    assert.equal(evidence.fullCopyAdmissibility.state==='compatible',parentAdmission.state==='accepted'&&derivativeReplay.state==='accepted');
    if(parentAdmission.state==='unsupported')assert.equal(evidence.fullCopyAdmissibility.state,'blocked','A matching derivative cannot overrule an unsupported native parent.');
    assert.equal(parentAdmission.state,'accepted','WebKit originals must independently replay exactly.');
    assert.equal(derivativeReplay.state,'accepted','WebKit derivative must replay its exact parent and recipe.');
    evidence.exactBytesPreserved=true;evidence.status='completed';
    t.diagnostic(`WebKit ${evidence.sourceBrowser.version}: parent ${parentAdmission.state}, derivative ${derivativeReplay.state}, complete-copy eligibility ${evidence.fullCopyAdmissibility.state}; no family receipt published.`);
  }catch(error){
    evidence.status='failed';evidence.failure={stage,code:error instanceof Error?error.name:'UnknownError',message:error instanceof Error?error.message.slice(0,1800):'Unknown test failure'};throw error;
  }finally{
    await browser?.close().catch(()=>{});await probe?.close().catch(()=>{});await mkdir(dirname(output),{recursive:true});
    // Persist only the fixed synthetic outputs generated above, including when
    // ordinary admission correctly classifies their format as unsupported.
    evidence.syntheticPngDiagnostics={};
    for(const [kind,bytes,original] of [['parent',parent,originalParent],['derivative',derivative,originalDerivative]] as const){
      if(!bytes)continue;assert.ok(original);assert.deepEqual(bytes,original);
      const file='synthetic-webkit-'+kind+'.png',fingerprint=sha(original);await writeFile(resolve(dirname(output),file),bytes);
      const saved=await readFile(resolve(dirname(output),file));assert.deepEqual(saved,original);assert.equal(sha(saved),fingerprint);
      evidence.syntheticPngDiagnostics[kind]={file,sha256:fingerprint,bytes:saved.length,...pngStructure(saved)};
      t.diagnostic('Synthetic WebKit '+kind+' PNG: '+JSON.stringify(evidence.syntheticPngDiagnostics[kind]));
    }
    await writeFile(output,JSON.stringify(evidence,null,2)+'\n');
  }
});
