import {parseSheet,prepareStamps,renderPaper,sheetSize} from './workspace-engine';
import {pixelsMatchPng} from './png-replay';
import {verifiedCrayonSource} from './crayon-source';
import {parsePictureTransform,createPictureTransformBase,renderPictureTransform} from './picture-transform';
/** Trusted isolated validator entry. No application, profile, storage or remote
 * services are imported. Input is already bounded and is treated only as data. */
(window as any).verifyNativeArtwork=async(data:string,value:unknown)=>{
  const binary=atob(data),bytes=new Uint8Array(binary.length);
  for(let i=0;i<binary.length;i++)bytes[i]=binary.charCodeAt(i);
  if(value&&typeof value==='object'&&(value as {kind?:unknown}).kind==='crayon'){try{await verifiedCrayonSource(bytes.buffer);return true;}catch{return false;}}
  if(value&&typeof value==='object'&&(value as {kind?:unknown}).kind==='picture'){
    const source=value as {parent:string;recipe:unknown},recipe=parsePictureTransform(source.recipe),parent=Uint8Array.from(atob(source.parent),c=>c.charCodeAt(0));
    let bitmap:ImageBitmap|undefined,base:HTMLCanvasElement|undefined,canvas:HTMLCanvasElement|undefined;
    try{bitmap=await createImageBitmap(new Blob([parent],{type:'image/png'}));base=createPictureTransformBase(bitmap,bitmap.width,bitmap.height);canvas=document.createElement('canvas');renderPictureTransform(canvas,base,recipe);const expected=canvas;return await pixelsMatchPng(bytes.buffer,canvas.width,canvas.height,ctx=>{ctx.clearRect(0,0,expected.width,expected.height);ctx.drawImage(expected,0,0);});}
    finally{bitmap?.close();if(base)base.width=base.height=1;if(canvas)canvas.width=canvas.height=1;}
  }
  const sheet=parseSheet(value);
  if(sheet.marks.some(mark=>mark.tool==='stamp'))await prepareStamps();
  const {width,height}=sheetSize(sheet);
  return pixelsMatchPng(bytes.buffer,width,height,ctx=>renderPaper(ctx,sheet));
};
