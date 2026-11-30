import {drawings,drawing,saveDrawing,updateDrawing,drawingBlob} from './private-drawings';
import {openDrawingLab} from '../drawing/lab';
import {drawOnTablet} from '../drawing/paint';
import {editPicture} from '../drawing/picture';
export function installDrawings(){const FG=(window as any).FG;const panel=document.createElement('section');panel.className='panel';panel.innerHTML='<h2>My drawings</h2><p>Your pictures belong to this player. Keep your original, bring its pieces to life in the drawing lab, or decorate a saved construction. Export drawings separately before moving devices.</p><button type="button" class="btn primary" id="drawHere">✏️ Draw here</button><label for="drawingCamera">📷 Take a picture of a paper drawing</label><input id="drawingCamera" type="file" accept="image/png,image/jpeg" capture="environment"><label for="drawingUpload">Or choose a PNG/JPEG (up to 5 MB)</label><input id="drawingUpload" type="file" accept="image/png,image/jpeg"><p id="drawingStatus" role="status"></p><button type="button" class="btn secondary" id="drawingShowArchive">Show archived drawings</button><details><summary>About archived drawings</summary><p id="drawingArchiveHelp"></p></details><div id="drawingList" class="game-grid"></div>';document.getElementById('page-creations')!.append(panel);const status=panel.querySelector('#drawingStatus')!,list=panel.querySelector('#drawingList')!,archiveButton=panel.querySelector<HTMLButtonElement>('#drawingShowArchive')!;let urls:string[]=[],generation=0,archive=false;
panel.querySelector('#drawingArchiveHelp')!.textContent='Archive keeps your picture and its movement. For permanent removal, ask your grown-up to open For parents → Privacy & data.'+(document.documentElement.dataset.privateBeta==='true'?' Choose Request removal or deletion.':'');
const owner=()=>FG.store.current().id;const button=(label:string,fn:()=>Promise<void>)=>{const b=document.createElement('button');b.className='btn secondary';b.textContent=label;b.onclick=()=>{b.disabled=true;fn().catch(e=>status.textContent=e.message).finally(()=>b.disabled=false)};return b};
// A later navigation can cancel the next asynchronous render. Clear the former
// owner's private DOM and blob URLs before starting any replacement read.
const clearProfile=()=>{++generation;urls.forEach(URL.revokeObjectURL);urls=[];list.replaceChildren();status.textContent='';archive=false;};
async function render(){const id=owner(),run=++generation,items=await drawings(id);if(run!==generation||id!==owner())return;urls.forEach(URL.revokeObjectURL);urls=[];list.replaceChildren();archiveButton.textContent=archive?'Show current drawings':'Show archived drawings';for(const d of items.filter(item=>Boolean(item.archived)===archive)){const card=document.createElement('article');card.className='panel';const img=document.createElement('img'),url=URL.createObjectURL(drawingBlob(d));urls.push(url);if(d.preview){const thumb=URL.createObjectURL(new Blob([d.preview],{type:'image/png'}));urls.push(thumb);img.src=thumb}else img.src=url;img.loading='lazy';img.alt=d.name;img.style.cssText='width:100%;height:160px;object-fit:contain';const title=document.createElement('h3');title.textContent=d.name;card.append(img,title);
card.append(button('✨ Bring to life',async()=>{if(owner()!==id)return;await openDrawingLab(id,d,rigId=>{if(owner()===id)FG.app.openGame('hill',{drawingRigId:rigId,stateKey:'art-rally-'+rigId})});}),button('Use on build body',async()=>{if(owner()!==id)return;FG.store.current().drawingAssetId=d.id;if(!FG.store.save())throw Error('Could not save your choice.');status.textContent='Your original construction workshop can use this drawing. The physical workshop uses its toy parts for now.'}),button('Export original',async()=>{if(owner()!==id||run!==generation)return;const a=document.createElement('a');a.href=url;a.download='my-drawing.'+(d.mime==='image/png'?'png':'jpg');a.click()}),button('Trim, turn & clean up',async()=>{
 const current=()=>owner()===id&&run===generation;
 await editPicture(id,d,async()=>{if(!current())return;status.textContent='New picture saved separately. Your original is unchanged.';archive=false;await render()},current);
}),button(d.archived?'Restore to My drawings':'Archive picture',async()=>{
 const current=()=>owner()===id&&run===generation;
 await updateDrawing(id,d.id,{archived:!d.archived},current);if(!current())return;
 status.textContent=d.archived?'Picture returned to My drawings.':'Picture archived. Saved games and scenes can still use it.';await render();
}));list.append(card)}}
archiveButton.onclick=()=>{archive=!archive;void render().catch(e=>status.textContent=e.message)};
const acceptFile=async(e:Event)=>{
 const input=e.target as HTMLInputElement,file=input.files?.[0],id=owner();if(!file)return;
 try{await saveDrawing(id,file.name.replace(/\.[^.]+$/,''),file);if(id===owner()){status.textContent='Drawing saved privately on this device.';archive=false;await render()}}
 catch(e){status.textContent=(e as Error).message}finally{input.value=''}
};
(panel.querySelector('#drawingUpload') as HTMLInputElement).onchange=acceptFile;
(panel.querySelector('#drawingCamera') as HTMLInputElement).onchange=acceptFile;
(panel.querySelector('#drawHere') as HTMLButtonElement).onclick=()=>{const id=owner();void drawOnTablet(id,async()=>{if(id===owner()){status.textContent='Your own drawing is saved!';archive=false;await render();}}).catch(e=>status.textContent=(e as Error).message)};
window.addEventListener('factory-profile-changing',clearProfile);
window.addEventListener('factory-profile',()=>{clearProfile();void render().catch(e=>status.textContent=e.message)});window.addEventListener('factory-page',(e)=>{if((e as CustomEvent).detail==='creations')void render().catch(e=>status.textContent=e.message);else ++generation;});
FG.drawings={load:async(id:string)=>drawingBlob(await drawing(owner(),id))};
}
