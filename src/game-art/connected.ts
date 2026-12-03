import type {Preview} from '../builder/client';
import type {GameArtPin} from './bindings';
import {encodeReviewRaster} from './raster';
import {resolveGamePictures} from './resolve';

// Draw decoded pixels only. The uploaded source, its metadata and local record
// never leave My Art. Object URLs here belong to the host document and get revoked.
async function visiblePictures(owner:string,pins:GameArtPin[],assertCurrent:()=>void){
 const assets=[];
 for(const picture of await resolveGamePictures(owner,pins,assertCurrent)){
  assertCurrent();
  const image=new Image(),url=URL.createObjectURL(new Blob([picture.bytes],{type:picture.mime}));
  try{
   image.src=url;await image.decode();assertCurrent();
   let scale=Math.min(1,1024/Math.max(image.naturalWidth,image.naturalHeight));
   while(true){
    const width=Math.max(1,Math.round(image.naturalWidth*scale)),height=Math.max(1,Math.round(image.naturalHeight*scale));
    try{assets.push({id:picture.id,width,height,data:encodeReviewRaster(image,width,height)});break;}
    catch(error){if(scale*Math.max(image.naturalWidth,image.naturalHeight)<=256)throw error;scale/=2;}
   }
  }finally{URL.revokeObjectURL(url);}
 }
 assertCurrent();
 return assets;
}

/** Pin the document via its transferred port. A WindowProxy survives iframe navigation. */
export function connectGameArt(frame:HTMLIFrameElement,preview:Preview,channel:string,owner:string,pins:GameArtPin[],
  assertCurrent:()=>void,claim:()=>Promise<void>,renew:()=>Promise<Preview>,onUnavailable:(message:string)=>void){
 const art=preview.art!;
 const identity={channel,artifactId:preview.artifactId,nonce:art.nonce,digest:art.digest};
 const session=new AbortController();
 let expires=preview.expiresAt,port:MessagePort|null=null,checking=false,started=false;
 const check=()=>{
  if(session.signal.aborted||!frame.isConnected||Date.now()>=expires)throw Error('Reopen this game to check access to its pictures.');
  assertCurrent();
 };
 const stop=()=>{session.abort();port?.close();port=null;};
 const fail=(reason:unknown)=>{
  if(session.signal.aborted)return;
  stop();frame.remove();onUnavailable(reason instanceof Error?reason.message:'Reopen this game to check its pictures.');
 };
 const startDeadline=setTimeout(()=>fail(Error('The private picture preview did not open. Reopen the game to try again.')),20000);
 const timer=setInterval(async()=>{
  if(checking)return;
  try{
   check();if(!started)return;checking=true;
   // A fresh authenticated read checks revocation. It never resubmits the build.
   const latest=await renew();
   check();
   if(!latest.art||latest.art.digest!==art.digest||latest.art.owner!==owner||latest.art.requestId!==art.requestId||
      latest.artifactId!==preview.artifactId||latest.projectId!==preview.projectId||latest.url!==preview.url||
      JSON.stringify(latest.art.roles)!==JSON.stringify(art.roles))throw Error('Access to these game pictures changed. Reopen your game.');
   expires=latest.expiresAt;port?.postMessage({type:'jems-art-renew',...identity,expiresAt:expires});
  }catch{fail(Error('Access to these game pictures could not be confirmed. Reopen your game.'));}
  finally{checking=false;}
 },15000);
 session.signal.addEventListener('abort',()=>{clearTimeout(startDeadline);clearInterval(timer);},{once:true});
 for(const event of ['pagehide','factory-profile-changing','factory-parent-guidance','factory-art-updated'])
  window.addEventListener(event,()=>fail(Error('Reopen your game to check its pictures.')),{signal:session.signal});
 window.addEventListener('message',async(event:MessageEvent)=>{
  if(port||event.source!==frame.contentWindow||event.origin!=='null'||event.ports.length!==1||event.data?.type!=='jems-art-ready'||
     !Object.entries(identity).every(([k,v])=>event.data[k]===v))return;
  port=event.ports[0];
  port.onmessage=e=>{
   if(e.data?.type==='jems-art-started'&&Object.entries(identity).every(([k,v])=>e.data[k]===v)){started=true;clearTimeout(startDeadline);}
  };
  try{
   check();
   const assets=await visiblePictures(owner,pins,check);
   check();await claim();check();port?.postMessage({type:'jems-art-pictures',...identity,assets});
  }catch(error){fail(error);}
 },{signal:session.signal});
 return stop;
}
