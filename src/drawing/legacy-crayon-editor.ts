import type {Drawing} from '../assets/private-drawings';
import {iconMarkup} from '../brand/icons';
import {assertRewardSourceWritable,rewardSourceWritable} from '../rewards/write-guard';
import {crayons as colors, paperWidth, paperHeight, maxStrokes, maxStrokePoints, renderStrokes, captureCrayonPng, verifiedCrayonSource, snapCoordinate, type Stroke, type CrayonSource} from './crayon-source';
import {checkpointCrayonDraft, keepCrayonDraft, type SketchDraft} from './sketch-drafts';
import {sketchAutosave} from './sketch-autosave';
import {chooseSketchDraft, downloadSketch} from './sketch-draft-picker';
import './style.css';

const colorNames=['Charcoal','Berry','Sunshine','Teal','Lilac','Leaf','White'];
const clamp=(n:number,a:number,b:number)=>Math.max(a,Math.min(b,n));
/** Continue a version-one binary crayon sheet at its original precision. */
export async function editLegacyCrayons(owner:string, source:Drawing, onSaved:(drawing:Drawing)=>Promise<void>|void, isCurrent:()=>boolean, resumed?:{draft:SketchDraft;crayons:CrayonSource}) {
 const checkOwner=()=>String((window as any).FG?.store?.current()?.id||'')===owner;
 if(!checkOwner()||source.owner!==owner||!isCurrent())return;
 if(document.querySelector('dialog.drawing-paint[open],dialog.dp-recovery[open]'))return;
 assertRewardSourceWritable();
 const openingCurrent=()=>checkOwner()&&isCurrent();
 if(!resumed){
  const choice=await chooseSketchDraft(owner,openingCurrent,{sourceId:source.id,sourceKind:'crayon'});
  if(choice==='close'||!openingCurrent())return;
  if(choice!=='new' && 'crayons' in choice)resumed=choice;
 }
 if(resumed && (resumed.draft.owner!==owner || resumed.draft.sourceId!==source.id || resumed.draft.sourceSha256!==source.sha256))
  throw Error('Restore the original picture before continuing this unfinished crayon drawing.');
 const reopened=resumed?.crayons ?? await verifiedCrayonSource(source.bytes);
 if(!isCurrent()||!checkOwner())return;
 const returnFocus=document.activeElement instanceof HTMLElement?document.activeElement:null;
 const originPage=document.querySelector<HTMLElement>('.page:not(.hidden)')?.id.replace(/^page-/,'');
 const dialog=document.createElement('dialog');dialog.className='drawing-lab drawing-paint legacy-crayons';
 dialog.setAttribute('aria-label','Keep drawing');
 dialog.innerHTML=`<div class="dl-shell"><header class="dl-header"><div><h2>Keep drawing</h2><p>Keep a new version when you’re ready.</p></div><button type="button" data-exit aria-label="Close drawing page">${iconMarkup('close')} Close</button></header><div class="dp-work"><div><canvas data-paper aria-label="Drawing canvas. Draw with a finger or mouse. Keyboard: arrows move the crayon, hold Space while moving to draw, Enter makes a dot." tabindex="0"></canvas><p class="dl-canvas-help">Finger, mouse or keyboard. Arrows move the crayon; hold Space to draw.</p></div><div class="dp-tools"><h3>Your crayons</h3><div data-colors role="group" aria-label="Choose a crayon color"></div><button type="button" data-eraser aria-pressed="false">Eraser</button><label>Brush size<input data-size type="range" min="3" max="24" value="8"></label><label class="dp-paper-toggle"><input type="checkbox" data-transparent> Clear background</label><label>My drawing is called<input data-title maxlength="60" value="My new invention"></label><div class="dl-edit-row"><button type="button" data-undo>${iconMarkup('undo')} Undo a stroke</button><button type="button" data-redo>${iconMarkup('retry')} Redo</button></div><button type="button" data-clear>${iconMarkup('trash')} Start over</button><button type="button" data-save>${iconMarkup('save')} Keep my drawing</button><p role="status" data-message></p></div></div></div>`;
 document.body.append(dialog);const canvas=dialog.querySelector<HTMLCanvasElement>('[data-paper]')!;
 const context=canvas.getContext('2d'),checkpointCanvas=document.createElement('canvas');checkpointCanvas.width=paperWidth;checkpointCanvas.height=paperHeight;
 const checkpointCache=checkpointCanvas.getContext('2d');
 if(!context||!checkpointCache){dialog.remove();throw Error('This device could not protect a drawing page. Reopen My Art to try again.');}
 const ctx=context,checkpointContext=checkpointCache,colorsPanel=dialog.querySelector<HTMLElement>('[data-colors]')!;
 const status=dialog.querySelector<HTMLElement>('[data-message]')!;
 let color:string=colors[0],size=8,strokes:Stroke[]=reopened.strokes,redo:Stroke[]=[],active:Stroke|null=null,disposed=false,saving=false,dirty=Boolean(resumed),keyboardDrawing=false,keyboardCursor=false,pageCurrent=true;
 let transparent=reopened.transparent,committed=false;
 const eraser=dialog.querySelector<HTMLButtonElement>('[data-eraser]')!;
 const paperToggle=dialog.querySelector<HTMLInputElement>('[data-transparent]')!;
 paperToggle.checked=transparent;
 const title=dialog.querySelector<HTMLInputElement>('[data-title]')!;title.value=resumed?.draft.name ?? source.name;
 const token=resumed?.draft.id ?? crypto.randomUUID();
 const cursor={x:450,y:280};
 const alive=()=>!disposed&&dialog.open&&checkOwner()&&pageCurrent&&isCurrent();
 const canEdit=()=>{if(!alive()||saving||committed)return false;if(!rewardSourceWritable()){status.textContent='Saving is paused. Return to the active Jems tab to continue.';return false;}return true;};
 const localCurrent=()=>!disposed && dialog.open && checkOwner();
 const protection=document.createElement('div');protection.className='dp-protection';
 protection.innerHTML=`<span data-draft-state role="status" aria-live="off"></span><button type="button" data-draft-retry hidden>${iconMarkup('retry')} Retry saving</button><button type="button" data-draft-download hidden>${iconMarkup('download')} Download drawing</button><button type="button" data-draft-leave hidden>Leave page</button>`;
 status.after(protection);
 const draftState=protection.querySelector<HTMLElement>('[data-draft-state]')!,retry=protection.querySelector<HTMLButtonElement>('[data-draft-retry]')!,download=protection.querySelector<HTMLButtonElement>('[data-draft-download]')!,leave=protection.querySelector<HTMLButtonElement>('[data-draft-leave]')!;
 protection.hidden=!resumed;if(resumed)draftState.textContent='Saved on this device';
 const snapshot=()=>{
  const crayons=structuredClone({transparent,strokes:active?[...strokes,active]:strokes});
  renderStrokes(checkpointContext,crayons.strokes,crayons.transparent);return crayons;
 };
 const autosave=sketchAutosave({owner,revision:resumed?.draft.revision??0,guard:localCurrent,
  checkpoint:revision=>checkpointCrayonDraft(owner,{id:token,revision,name:title.value,category:source.category??'other',sourceId:source.id,sourceSha256:source.sha256,crayons:snapshot()},checkpointCanvas,localCurrent),
  state:state=>{
   protection.hidden=state.kind==='idle';const failed=state.kind==='failed';retry.hidden=download.hidden=leave.hidden=!failed;
   draftState.classList.toggle('is-error',failed);draftState.setAttribute('aria-live',failed?'polite':'off');
   draftState.textContent=state.kind==='saving'?'Saving on this device…':state.kind==='saved'?'Saved on this device':failed?'Latest changes are not saved. '+state.message:'';
  },
 });
 const ownsOpenDraft=()=>!disposed && dialog.open && checkOwner();
 function showPendingExit(){
  if(!ownsOpenDraft())return;
  protection.hidden=download.hidden=leave.hidden=false;
  draftState.textContent='Still saving. You can download your drawing or leave.';
 }
 retry.onclick=()=>{if(ownsOpenDraft()&&!saving){retry.disabled=true;void autosave.flush().finally(()=>{retry.disabled=false;});}};
 download.onclick=()=>{if(ownsOpenDraft())try{downloadSketch(captureCrayonPng(checkpointCanvas,snapshot()),title.value);}catch(error){status.textContent=(error as Error).message;}};
 leave.onclick=()=>{if(ownsOpenDraft()&&confirm('Leave without the latest changes? Download this drawing first to keep those changes. Any earlier saved copy will stay on this device.'))dialog.close();};
 const cw=paperWidth,ch=paperHeight;canvas.width=cw;canvas.height=ch;
 const draw=(showCursor=true)=>{
  renderStrokes(ctx,active?[...strokes,active]:strokes,transparent);
  canvas.classList.toggle('dp-transparent',transparent);
  if(showCursor&&keyboardCursor){ctx.save();ctx.strokeStyle='#7160a8';ctx.lineWidth=2;ctx.setLineDash([5,4]);ctx.beginPath();ctx.arc(cursor.x,cursor.y,Math.max(10,size),0,Math.PI*2);ctx.stroke();ctx.restore();}
  dialog.querySelector<HTMLButtonElement>('[data-undo]')!.disabled=saving||committed||!strokes.length;
  dialog.querySelector<HTMLButtonElement>('[data-redo]')!.disabled=saving||committed||!redo.length;
  dialog.querySelector<HTMLButtonElement>('[data-save]')!.disabled=saving||committed||!!active||!strokes.length||!dirty;
  dialog.querySelector<HTMLButtonElement>('[data-clear]')!.disabled=saving||committed||!strokes.length;
  for(const control of dialog.querySelectorAll<HTMLInputElement|HTMLButtonElement>('[data-colors] button,input,[data-eraser]'))control.disabled=saving||committed;
 };
 const point=(e:PointerEvent)=>{
  const r=canvas.getBoundingClientRect();
  return {x:snapCoordinate(clamp((e.clientX-r.left)*cw/Math.max(1,r.width),0,cw)),
    y:snapCoordinate(clamp((e.clientY-r.top)*ch/Math.max(1,r.height),0,ch))};
 };
 canvas.addEventListener('pointerdown',e=>{
  if(!canEdit()||e.button>0||active)return;keyboardCursor=false;
  if(strokes.length>=maxStrokes){status.textContent='That is a full page! Keep it to start another.';return;}
  e.preventDefault();canvas.setPointerCapture(e.pointerId);
  active={color,size,points:[point(e)]};autosave.changed(750);draw();
 });
 canvas.addEventListener('pointermove',e=>{
  if(!active||!canvas.hasPointerCapture(e.pointerId)||!canEdit())return;
  if(active.points.length>=maxStrokePoints)return;
  const p=point(e),last=active.points.at(-1)!;
  if(Math.hypot(p.x-last.x,p.y-last.y)>.9){active.points.push(p);autosave.changed(750);}
  draw();e.preventDefault();
 });
 const finishGesture=()=>{
  if(active){if(strokes.length<maxStrokes){strokes.push(active);redo=[];dirty=true;}else status.textContent='That is a full page! Keep it to start another.';active=null;autosave.changed();}
  keyboardDrawing=false;draw();
 };
 canvas.addEventListener('pointerup',e=>{if(active&&canvas.hasPointerCapture(e.pointerId)&&canEdit())finishGesture();});
 const cancelGesture=()=>{if(active){active=null;keyboardDrawing=false;if(alive())autosave.changed();draw();}};
 canvas.addEventListener('pointercancel',cancelGesture);canvas.addEventListener('lostpointercapture',cancelGesture);
 const finishKeyboard=()=>{if(keyboardDrawing)finishGesture();};
 canvas.addEventListener('keydown',event=>{
  if(!canEdit())return;
  if(event.code==='Space'){event.preventDefault();if(!active&&strokes.length<maxStrokes){keyboardCursor=true;keyboardDrawing=true;active={color,size,points:[{...cursor}]};autosave.changed(750);draw();}return;}
  if(event.code==='Enter'){event.preventDefault();if(strokes.length<maxStrokes){strokes.push({color,size,points:[{...cursor}]});redo=[];dirty=true;keyboardCursor=true;autosave.changed();draw();}return;}
  if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.code))return;
  event.preventDefault();keyboardCursor=true;const delta=event.shiftKey?2:10;
  if(event.code==='ArrowLeft')cursor.x=clamp(cursor.x-delta,0,cw);if(event.code==='ArrowRight')cursor.x=clamp(cursor.x+delta,0,cw);
  if(event.code==='ArrowUp')cursor.y=clamp(cursor.y-delta,0,ch);if(event.code==='ArrowDown')cursor.y=clamp(cursor.y+delta,0,ch);
  if(keyboardDrawing&&active&&active.points.length<maxStrokePoints){active.points.push({...cursor});autosave.changed(750);}draw();
 });
 canvas.addEventListener('keyup',event=>{if(event.code==='Space'){event.preventDefault();finishKeyboard();}});
 canvas.addEventListener('blur',()=>{finishKeyboard();keyboardCursor=false;draw();});
 for(const shade of colors){
  const b=document.createElement('button');b.type='button';b.style.background=shade;b.style.borderColor='#556b67';
  const name=colorNames[colors.indexOf(shade)];b.setAttribute('aria-label','Use '+name+' crayon');b.title=name;b.setAttribute('aria-pressed',String(color===shade));
  b.onclick=()=>{if(!canEdit())return;color=shade;eraser.setAttribute('aria-pressed','false');colorsPanel.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));};
  colorsPanel.append(b);
 }
 eraser.onclick=()=>{if(!canEdit())return;color='erase';eraser.setAttribute('aria-pressed','true');colorsPanel.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed','false'));};
 paperToggle.onchange=()=>{if(!canEdit())return;transparent=paperToggle.checked;dirty=true;autosave.changed();draw();};
 title.oninput=()=>{if(alive()&&!saving&&!committed){dirty=true;autosave.changed();draw();}};
 dialog.querySelector<HTMLInputElement>('[data-size]')!.oninput=e=>{size=Number((e.target as HTMLInputElement).value)};
 dialog.querySelector<HTMLButtonElement>('[data-undo]')!.onclick=()=>{if(!canEdit())return;const stroke=strokes.pop();if(stroke){redo.push(stroke);dirty=true;autosave.changed();}draw();};
 dialog.querySelector<HTMLButtonElement>('[data-redo]')!.onclick=()=>{if(!canEdit())return;const stroke=redo.pop();if(stroke){strokes.push(stroke);dirty=true;autosave.changed();}draw();};
 dialog.querySelector<HTMLButtonElement>('[data-clear]')!.onclick=()=>{
  if(!canEdit()||!strokes.length)return;
  if(!confirm('Start over? Your earlier version stays in My Art.'))return;
  strokes=[];redo=[];dirty=true;autosave.changed();draw();
 };
 dialog.querySelector<HTMLButtonElement>('[data-save]')!.onclick=async()=>{
  if(!canEdit()||active)return;
  if(!strokes.length){status.textContent='Draw something first!';return;}
  saving=true;draw(false);try{
   if(!await autosave.flush()||!alive())return;
   const saved=await keepCrayonDraft(owner,token,autosave.revision,alive);
   committed=true;
   if(!alive())return;dirty=false;status.textContent='Saved in Art Studio!';await onSaved(saved);if(dialog.open)dialog.close();
  }catch(e){if(alive())status.textContent=committed?'Your drawing is saved. Close this page and reopen My Art to see it.':(e as Error).message;}finally{saving=false;if(alive())draw();}
 };
 const requestClose=async()=>{
  if(saving){showPendingExit();return;}
  finishGesture();saving=true;draw();
  const timer=setTimeout(showPendingExit,4000);
  try{if(await autosave.flush()&&ownsOpenDraft())dialog.close();}
  finally{clearTimeout(timer);saving=false;if(alive())draw();}
 };
 dialog.querySelector<HTMLButtonElement>('[data-exit]')!.onclick=()=>{void requestClose();};
 dialog.addEventListener('cancel',event=>{event.preventDefault();void requestClose();});
 const beforeProfile=(event:Event)=>{
  if(!localCurrent())return;finishGesture();if(!autosave.pending()&&!saving)return;
  if(event.cancelable)event.preventDefault();
  if(saving){status.textContent='Finishing your save. Then you can switch explorers.';return;}
  void autosave.flush().then(saved=>{if(saved&&alive())status.textContent='Saved. You can switch explorers now.';});
 };
 const hidden=()=>{if(document.visibilityState==='hidden'&&localCurrent())void autosave.flush();};
 const leaving=(event:BeforeUnloadEvent)=>{if(localCurrent()&&autosave.pending()){void autosave.flush();event.preventDefault();event.returnValue='';}};
 const onProfile=()=>{if(!checkOwner()){disposed=true;pageCurrent=false;dialog.close();}};
 const onPage=(event:Event)=>{
  pageCurrent=(!originPage||(event as CustomEvent).detail===originPage)&&isCurrent();
  if(pageCurrent){draw();return;}
  finishGesture();void autosave.flush().then(saved=>{if(disposed||pageCurrent)return;if(saved)dialog.close();else status.textContent='Your drawing is open. Return to My Art to retry saving or download it.';});
 };
 window.addEventListener('factory-profile-before-change',beforeProfile);
 window.addEventListener('factory-profile',onProfile);
 window.addEventListener('factory-page',onPage);
 window.addEventListener('beforeunload',leaving);window.addEventListener('pagehide',hidden);document.addEventListener('visibilitychange',hidden);
 dialog.addEventListener('close',()=>{disposed=true;autosave.dispose();active=null;window.removeEventListener('factory-profile-before-change',beforeProfile);window.removeEventListener('factory-profile',onProfile);window.removeEventListener('factory-page',onPage);window.removeEventListener('beforeunload',leaving);window.removeEventListener('pagehide',hidden);document.removeEventListener('visibilitychange',hidden);strokes=[];redo=[];checkpointCanvas.width=canvas.width=canvas.height=1;dialog.remove();if(checkOwner()&&pageCurrent&&isCurrent()&&returnFocus?.isConnected)returnFocus.focus({preventScroll:true});},{once:true});
 draw();dialog.showModal();return dialog;
}
