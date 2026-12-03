// This function is serialized into the isolated, networkless HTML document.
// No artwork is included in the response or the generated-code worker.
function artViewer(client,config,launch){
 const identity={channel:config.channel,artifactId:config.artifactId,nonce:launch.nonce,digest:launch.digest};
 const pipe=new MessageChannel(),port=pipe.port1;
 let started=false,expires=launch.expiresAt;
 const status=document.getElementById('status');
 status.textContent='Opening your game pictures…';
 const timer=setInterval(()=>{if(Date.now()>=expires){clearInterval(timer);location.replace('about:blank');}},500);
 port.onmessage=event=>{
  const message=event.data;
  if(!message||Date.now()>=expires||
     !Object.keys(identity).every(key=>message[key]===identity[key]))return;
  if(message.type==='jems-art-renew'&&started){
   if(Number.isSafeInteger(message.expiresAt)&&message.expiresAt>expires&&message.expiresAt<=Date.now()+120000)expires=message.expiresAt;
   return;
  }
  if(started||message.type!=='jems-art-pictures'||!Array.isArray(message.assets)||message.assets.length!==launch.slots.length)return;
  const replacements=new Map();
  for(const asset of message.assets){
   if(!asset||Object.keys(asset).sort().join(',')!=='data,height,id,width'||!launch.slots.includes(asset.id)||replacements.has(asset.id)||
      ![asset.width,asset.height].every(n=>Number.isInteger(n)&&n>=1&&n<=1024)||typeof asset.data!=='string'||
      !asset.data.startsWith('iVBORw0KGgo')||asset.data.length>1500000)return;
   replacements.set(asset.id,{...asset,mime:'image/png',sampling:'smooth',fit:'contain'});
  }
  started=true;
  client.startClient({...config,assets:config.assets.map(a=>replacements.get(a.id)||a)});
  port.postMessage({type:'jems-art-started',...identity});
 };
 parent.postMessage({type:'jems-art-ready',...identity},launch.origin,[pipe.port2]);
}
module.exports={artViewer};
