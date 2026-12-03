import {inflateSync} from 'node:zlib';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {build} from 'esbuild';
import {chromium, webkit} from 'playwright';
import {crc32} from '../../src/drawing/png-crc';
import {parseSheet,sheetSize,maxSheetBytes,type Sheet} from '../../src/drawing/workspace-engine';
import {readCrayonSource,paperWidth,paperHeight,maxStrokes,maxStrokePoints} from '../../src/drawing/crayon-source';
import {parsePictureTransform,type PictureTransform} from '../../src/drawing/picture-transform';
import {ARTWORK_COPY_LIMITS,artworkCanonical} from '../../src/family-beta/artwork-contract';

export type NativeArtworkSource=Sheet|{kind:'crayon'}|{kind:'picture';parent:string;recipe:PictureTransform};
type ReplayEngine = 'chromium' | 'webkit';
export interface NativeArtworkVerifier {verify(bytes:Buffer,source:NativeArtworkSource,engine?:ReplayEngine):Promise<void>}
const rejected=()=>Error('ARTWORK_SOURCE_REJECTED');
/** Checks every PNG chunk, checksum, decoded-size bound, filter and complete
 * deflate consumption before a decoder sees untrusted pixels. No metadata other
 * than the versioned, bounded jeMS document enters the native lane. */
export function inspectArtworkPng(bytes:Buffer):{sheet:Sheet|null;crayon:boolean;width:number;height:number;engine:ReplayEngine} {
  if(bytes.length<45||bytes.length>ARTWORK_COPY_LIMITS.imageBytes||!bytes.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10])))throw rejected();
  let width=0,height=0,depth=0,colour=0,interlace=0,sheet:Sheet|null=null,crayon=false,ended=false,intent=false,palette=0,transparency=false;
  const compressed:Buffer[]=[];let dataEnded=false, fullPrecisionBits=false;
  for(let off=8;off<bytes.length;){
    if(off+12>bytes.length)throw rejected();const length=bytes.readUInt32BE(off),end=off+12+length;
    if(end>bytes.length||crc32(bytes.subarray(off+4,end-4))!==bytes.readUInt32BE(end-4))throw rejected();
    const kind=bytes.toString('ascii',off+4,off+8),data=bytes.subarray(off+8,end-4);
    if(off===8){
      if(kind!=='IHDR'||length!==13)throw rejected();width=data.readUInt32BE(0);height=data.readUInt32BE(4);depth=data[8];colour=data[9];interlace=data[12];
      if(width<1||height<1||width>4096||height>4096||data[10]||data[11]||interlace>1)throw rejected();
    }else if(kind==='jeMS'){
      if(sheet||crayon)throw rejected();
      if(off===33){
        if(length>maxSheetBytes)throw rejected();try{sheet=parseSheet(JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(data)));}catch{throw rejected();}
        const size=sheetSize(sheet);if(width!==size.width||height!==size.height)throw rejected();
      }else{
        if(!compressed.length||end+12!==bytes.length||length>4+maxStrokes*(4+4*maxStrokePoints)||width!==paperWidth||height!==paperHeight)throw rejected();
        const source=Uint8Array.from(bytes).buffer;if(!readCrayonSource(source,64)&&!readCrayonSource(source,32))throw rejected();crayon=true;
      }
      if(depth!==8||![2,6].includes(colour)||interlace!==0)throw rejected();
    }else if(kind==='IDAT'){
      if(dataEnded||compressed.length>=4096||colour===3&&!palette)throw rejected();compressed.push(data);
    }else if(kind==='sRGB'&&!intent&&!palette&&!compressed.length&&length===1&&data[0]<=3){intent=true;
    }else if(kind==='sBIT'&&!fullPrecisionBits&&!palette&&!compressed.length&&depth===8&&(colour===2||colour===6)){
      // WebKit's fixed RGB(A) encoder declares eight significant bits per
      // channel. Accept only this constant declaration, never arbitrary metadata.
      if(length!==(colour===6?4:3)||!data.every(bits=>bits===8))throw rejected();
      fullPrecisionBits=true;
    }else if(kind==='PLTE'&&!sheet&&!palette&&!compressed.length&&!transparency&&colour===3){palette=length/3;if(!Number.isInteger(palette)||palette<1||palette>2**depth)throw rejected();
    }else if(kind==='tRNS'&&!sheet&&!transparency&&!compressed.length){
      if(colour===3?length<1||length>palette:!((colour===0&&length===2)||(colour===2&&length===6)))throw rejected();
      if(colour!==3)for(let i=0;i<data.length;i+=2)if(data.readUInt16BE(i)>=2**depth)throw rejected();transparency=true;
    }else if(kind==='IEND'&&length===0&&end===bytes.length){ended=true;
    }else throw rejected();
    if(compressed.length&&kind!=='IDAT')dataEnded=true;off=end;
  }
  const formats:Record<number,{channels:number;depths:number[]}>={0:{channels:1,depths:[1,2,4,8,16]},2:{channels:3,depths:[8,16]},3:{channels:1,depths:[1,2,4,8]},4:{channels:2,depths:[8,16]},6:{channels:4,depths:[8,16]}};
  const format=formats[colour];if(!ended||!compressed.length||!format?.depths.includes(depth))throw rejected();
  const rows:number[]=[];for(const [x,y,dx,dy] of interlace?[[0,0,8,8],[4,0,8,8],[0,4,4,8],[2,0,4,4],[0,2,2,4],[1,0,2,2],[0,1,1,2]]:[[0,0,1,1]]){
    if(x>=width||y>=height)continue;const length=1+Math.ceil(Math.ceil((width-x)/dx)*format.channels*depth/8);for(let row=0;row<Math.ceil((height-y)/dy);row++)rows.push(length);
  }
  const expected=rows.reduce((a,b)=>a+b,0),packed=Buffer.concat(compressed);
  try{const decoded=inflateSync(packed,{maxOutputLength:expected,info:true}) as unknown as {buffer:Buffer;engine:{bytesWritten:number}};
    if(decoded.buffer.length!==expected||decoded.engine.bytesWritten!==packed.length)throw rejected();let off=0;for(const row of rows){if(decoded.buffer[off]>4)throw rejected();off+=row;}
  }catch{throw rejected();}
  return {sheet,crayon,width,height,engine:fullPrecisionBits?'webkit':'chromium'};
}

let trustedBundle:Promise<string>|undefined;
function bundle(){return trustedBundle??=build({entryPoints:[fileURLToPath(new URL('../../src/drawing/native-art-replay.ts',import.meta.url))],bundle:true,write:false,format:'iife',platform:'browser',target:'es2022',logLevel:'silent'}).then(r=>r.outputFiles[0].text);}
/** This runtime is deliberately separate from generation. It receives no keys,
 * library locator or family identity. A fresh process has no inherited env or
 * profile; only three fixed host stamps may be fulfilled from trusted files. */
export class BrowserNativeArtworkVerifier implements NativeArtworkVerifier {
  private active=false;
  constructor(private options:{executablePath?:string;syntheticUnsandboxed?:boolean;timeoutMs?:number}={}){
    if(options.syntheticUnsandboxed&&process.env.K_SERVICE)throw Error('ARTWORK_SYNTHETIC_RUNTIME_FORBIDDEN');
  }
  async verify(bytes:Buffer,source:NativeArtworkSource,engine:ReplayEngine='chromium'):Promise<void>{
    if(!('kind' in source))parseSheet(source);else if(source.kind==='picture'){
      parsePictureTransform(source.recipe);if(typeof source.parent!=='string'||source.parent.length>Math.ceil(ARTWORK_COPY_LIMITS.imageBytes/3)*4)throw rejected();const parent=Buffer.from(source.parent,'base64');if(parent.toString('base64')!==source.parent)throw rejected();inspectArtworkPng(parent);
    }else if(source.kind!=='crayon')throw rejected();if(this.active)throw Error('ARTWORK_VALIDATOR_BUSY');this.active=true;
    let browser:Awaited<ReturnType<typeof chromium.launch>>|undefined,timer:ReturnType<typeof setTimeout>|undefined;
    try{
      const script=await bundle();
      const stamps=new Map(await Promise.all(['blue','gold','mint'].map(async name=>[name,await readFile(new URL('../../public/jems-art/gem_'+name+'.webp',import.meta.url))] as const)));
      const limits={headless:true, timeout:this.options.timeoutMs??15000, env:{PATH:'/usr/bin:/bin'}};
      // The encoder signature selects one independent replay implementation.
      // Only exact pixel equality grants admission. A missing sandbox or engine
      // is an operational failure and must not be cached as a content refusal.
      if(engine==='webkit'){
        browser=await webkit.launch({...limits,executablePath:this.options.syntheticUnsandboxed?webkit.executablePath():'/usr/local/bin/jems-artwork-webkit'});
      }else{
        browser=await chromium.launch({...limits,executablePath:this.options.executablePath??process.env.JEMS_ARTWORK_CHROMIUM_PATH??'/usr/bin/chromium',
          chromiumSandbox:!this.options.syntheticUnsandboxed,args:['--disable-dev-shm-usage','--disable-background-networking','--disable-breakpad','--disable-crash-reporter','--disable-extensions']});
      }
      const instance=browser;
      const timeout=new Promise<never>((_,reject)=>{timer=setTimeout(()=>{void instance.close();reject(Error('ARTWORK_VALIDATOR_TIMEOUT'));},this.options.timeoutMs??15000);});
      await Promise.race([(async()=>{
        const context=await instance.newContext({serviceWorkers:'block',acceptDownloads:false,permissions:[]});
        await context.route('**/*',async route=>{
          const url=route.request().url();
          if(url==='https://native-art.invalid/'&&route.request().isNavigationRequest())return route.fulfill({status:200,contentType:'text/html',headers:{'Content-Security-Policy':"default-src 'none'; img-src 'self' blob:; script-src 'unsafe-inline'; connect-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'"},body:'<!doctype html><meta charset="utf-8"><title>Private art validation</title>'});
          const match=/^https:\/\/native-art\.invalid\/jems-art\/gem_(blue|gold|mint)\.webp$/.exec(url);
          if(match&&route.request().resourceType()==='image')return route.fulfill({status:200,contentType:'image/webp',body:stamps.get(match[1])!});
          await route.abort('blockedbyclient');
        });
        const page=await context.newPage();await page.goto('https://native-art.invalid/');await page.addScriptTag({content:script});
        const result=await page.evaluate(async({data,source})=>(window as any).verifyNativeArtwork(data,source),{data:bytes.toString('base64'),source});
        if(result!==true)throw Error('ARTWORK_SOURCE_MISMATCH');
      })(),timeout]);
    }catch(error){if(error instanceof Error&&/^ARTWORK_/.test(error.message))throw error;throw Error('ARTWORK_VALIDATOR_UNAVAILABLE');}
    finally{if(timer)clearTimeout(timer);await browser?.close().catch(()=>{});this.active=false;}
  }
}

export async function admitArtwork(bytes:Buffer,approved:readonly string[],verifier:NativeArtworkVerifier,requiresNative:false|true|'sheet'|'crayon'=false){
  const sha256=createHash('sha256').update(bytes).digest('hex'),png=inspectArtworkPng(bytes);
  if(png.sheet){if(requiresNative==='crayon')throw rejected();await verifier.verify(bytes,png.sheet,png.engine);return {schema:'jems.artwork-admission.v1' as const,kind:'validated-native-sheet' as const,sha256,renderer:'paper-v1',width:png.width,height:png.height};}
  if(png.crayon){if(requiresNative==='sheet')throw rejected();await verifier.verify(bytes,{kind:'crayon'},png.engine);return {schema:'jems.artwork-admission.v1' as const,kind:'validated-native-crayon' as const,sha256,renderer:'crayon-v1',width:png.width,height:png.height};}
  if(requiresNative||!approved.includes(sha256))throw Error('ART_REVIEW_REQUIRED');
  return {schema:'jems.artwork-admission.v1' as const,kind:'reviewed-external-png' as const,sha256,renderer:null,width:png.width,height:png.height};
}

const digest=(value:Buffer|string)=>createHash('sha256').update(value).digest('hex');
export const pictureRecipeFingerprint=(recipe:PictureTransform)=>digest(artworkCanonical(parsePictureTransform(recipe)));
export const pictureProofKey=(parentSha256:string,recipe:PictureTransform)=>digest(artworkCanonical([parentSha256,pictureRecipeFingerprint(recipe)]));
/** Caller supplies bytes read from an already admitted object in this exact
 * family/profile. No client URL, source label or PNG digest substitutes for it. */
export async function admitPictureArtwork(bytes:Buffer,parent:Buffer,input:PictureTransform,verifier:NativeArtworkVerifier){
  const recipe=parsePictureTransform(input),png=inspectArtworkPng(bytes),source=inspectArtworkPng(parent);
  if(png.sheet||png.crayon)throw rejected();
  const ratio=Math.min(1,1600/Math.max(source.width,source.height)),baseWidth=Math.max(1,Math.round(source.width*ratio)),baseHeight=Math.max(1,Math.round(source.height*ratio));
  const width=Math.max(1,Math.round(baseWidth*(100-recipe.left-recipe.right)/100)),height=Math.max(1,Math.round(baseHeight*(100-recipe.top-recipe.bottom)/100));
  if(png.width!==(recipe.turns%2?height:width)||png.height!==(recipe.turns%2?width:height))throw Error('ARTWORK_SOURCE_MISMATCH');
  await verifier.verify(bytes,{kind:'picture',parent:parent.toString('base64'),recipe},png.engine);
  return {schema:'jems.artwork-admission.v1' as const,kind:'validated-picture-transform' as const,sha256:digest(bytes),renderer:'picture-v1' as const,width:png.width,height:png.height,parentSha256:digest(parent),recipeFingerprint:pictureRecipeFingerprint(recipe)};
}
