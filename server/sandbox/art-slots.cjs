// Trusted capture uses deterministic synthetic tiles. This module has no private-art resolver.
const labels=require('../../src/game-art/role-labels.json');
const {deflateSync}=require('node:zlib');
const {crc32}=require('../agent/game-assets.cjs');
const names=Object.keys(labels).sort();
function validateRoles(roles){
 if(!Array.isArray(roles)||roles.length<1||roles.length>8||roles.some((role,i)=>
  typeof role!=='string'||!Object.hasOwn(labels,role)||i>0&&roles[i-1]>=role))throw Error('ART_SLOT_BINDING_MISMATCH');
 return roles;
}
function marker(role){
 const i=names.indexOf(role);
 return [58+12*i,92+7*i,196-13*i];
}
function chunk(kind,data){
 const out=Buffer.alloc(data.length+12);out.writeUInt32BE(data.length);out.write(kind,4,4,'ascii');
 data.copy(out,8);out.writeUInt32BE(crc32(out,4,out.length-4),out.length-4);return out;
}
const tiles=new Map();
function tile(role){
 if(tiles.has(role))return tiles.get(role);
 const width=16,height=16,rgb=marker(role),header=Buffer.alloc(13),pixels=[];
 header.writeUInt32BE(width);header.writeUInt32BE(height,4);header[8]=8;header[9]=2;
 for(let y=0;y<height;y++){
  pixels.push(0);
  for(let x=0;x<width;x++)pixels.push(...((x<8)===(y<8)?rgb:rgb.map(c=>c+26)));
 }
 const data=Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]),chunk('IHDR',header),
  chunk('IDAT',deflateSync(Buffer.from(pixels))),chunk('IEND',Buffer.alloc(0))]).toString('base64');
 const asset=Object.freeze({id:'slot_'+role,mime:'image/png',width,height,sampling:'pixelated',fit:'contain',data});
 tiles.set(role,asset);return asset;
}
function neutralSlots(game){
 if(game.artRoles===undefined)return [];
 if(game.kind!=='generated-module-v2'||game.compiled?.runtimeVersion!=='quality-runtime-v2.1.1'||
   game.assets?.assets?.some(a=>a.id.startsWith('slot_')))throw Error('ART_SLOT_BINDING_MISMATCH');
 return validateRoles(game.artRoles).map(tile);
}
// Trusted frame commands and real canvas pixels must both show every requested role.
// Sampling multiple ordinary states permits a role to appear after the first interaction.
async function observeSlots(canvas,required,seen){
 if(!required)return;
 const markers=required.filter(role=>!seen.has(role)).map(role=>({role,rgb:marker(role)}));
 if(!markers.length)return;
 const observed=await canvas.evaluate((el,markers)=>{
  const commands=JSON.parse(el.dataset.snapshot||'[]'),ctx=el.getContext('2d');
  const data=ctx.getImageData(0,0,el.width,el.height).data;
  return markers.filter(({role,rgb})=>{
   if(!commands.some(c=>c.type==='image'&&c.assetId==='slot_'+role))return false;
   let first=0,second=0;
   for(let i=0;i<data.length;i+=4){
    if(data[i+3]!==255)continue;
    const delta=data[i]-rgb[0];
    if((delta===0||delta===26)&&data[i+1]===rgb[1]+delta&&data[i+2]===rgb[2]+delta){
     if(delta)second++;else first++;
     if(first>=8&&second>=8)return true;
    }
   }
   return false;
  }).map(entry=>entry.role);
 },markers);
 for(const role of observed)seen.add(role);
}
module.exports={neutralSlots,observeSlots};
