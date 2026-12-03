import {protectDialogWork} from '../design-system/interactions/dialog';
import {movementExit} from './movement-exit';
import {drawingBlob,drawingHash,type Drawing} from '../assets/private-drawings';
import {iconMarkup} from '../brand/icons';
import {createFixedClock} from '../quality/clock';
import {assertRewardSourceWritable,rewardSourceWritable} from '../rewards/write-guard';
import {createReadAloudControl} from '../speech/read-aloud-control';
import {assemblyRig,validateAssembly,type DrawingAssembly} from './model';
import {usesOriginalSprite} from './motion';
import {assemblyLayers} from './segmentation';
import {createDrawingPlayground} from './playground';
import {listRigs,rigById,loadDrawingDraft,saveDrawingDraft,saveRig,type SavedRig} from './store';
import {MAX_CHILD_PARTS,pieceContains,rectangleOutline,selectChildPart,simplifyOutline,
  type ChildPartKind,type OutlinePoint} from './part-selection';
import './child-parts.css';

export interface ChildPartsOptions {rigId?:string;onAdvanced?:()=>void|Promise<void>}
const clamp=(n:number,a:number,b:number)=>Math.max(a,Math.min(b,n));
const DEFAULT_HINT='Circle a part to move. Or tap its two corners.';

/** Optional movement after Save. The source and earlier movement versions stay immutable. */
export async function openChildParts(owner:string,source:Drawing,isCurrent:()=>boolean,
  onSaved:(rig:SavedRig)=>void|Promise<void>,options:ChildPartsOptions={}) {
  const sameOwner=()=>String((window as any).FG?.store?.current()?.id??'')===owner;
  const current=()=>sameOwner()&&isCurrent();
  if(source.owner!==owner||!current())throw Error('Open this drawing in your own My Art.');
  if(document.querySelector('dialog.child-parts[open]'))return;
  assertRewardSourceWritable();
  if(await drawingHash(source.bytes)!==source.sha256)throw Error('Restore this original picture before changing its movement.');
  if(!current())return;
  const [bitmap,draft,versions]=await Promise.all([
    createImageBitmap(drawingBlob(source)),options.rigId?Promise.resolve(null):loadDrawingDraft(owner,source.id),listRigs(owner),
  ]);
  if(!current()){bitmap.close();return;}
  const original=document.createElement('canvas'),ratio=Math.min(1,1024/Math.max(bitmap.width,bitmap.height));
  const aspect=bitmap.width/bitmap.height;
  original.width=Math.max(1,Math.round(bitmap.width*ratio));original.height=Math.max(1,Math.round(bitmap.height*ratio));
  original.getContext('2d')!.drawImage(bitmap,0,0,original.width,original.height);bitmap.close();
  const pixels=original.getContext('2d',{willReadFrequently:true})!.getImageData(0,0,original.width,original.height);
  let parent=options.rigId?await rigById(owner,options.rigId):versions.find(rig=>rig.assembly.sourceId===source.id&&!usesOriginalSprite(rig.assembly.motion));
  if(!current())return;
  if(parent&&(parent.assembly.sourceId!==source.id||parent.assembly.sourceSha256!==source.sha256))throw Error('Choose the saved parts for this drawing.');
  let assembly:DrawingAssembly=validateAssembly(draft?.assembly??parent?.assembly??{
    schemaVersion:1,sourceId:source.id,sourceSha256:source.sha256,kind:'character',cutoutMode:'selected-parts',notes:'',revision:1,
    pieces:[{id:'body',name:'My drawing',role:'body',parentId:null,physical:true,region:{x:0,y:0,w:1,h:1,shape:'rect'}}],
  });
  if(draft)parent=versions.find(rig=>rig.id===draft.parentId);
  // Older technical designs retain their exact extraction and behavior. A
  // child-circled design never silently converts the meaning of a saved rig.
  if(assembly.cutoutMode!=='selected-parts'||!assembly.pieces[0].physical||assembly.pieces[0].parentId!==null){
    original.width=original.height=1;
    if(options.onAdvanced){await options.onAdvanced();return;}
    throw Error('Open More movement tools to keep changing this earlier design.');
  }
  if(document.querySelector('dialog.child-parts[open]')){original.width=original.height=1;return;}
  const dialog=document.createElement('dialog');dialog.className='child-parts';dialog.id='artChildParts';
  dialog.setAttribute('aria-labelledby','childPartsTitle');
  dialog.innerHTML=`<header class="cp-head"><h2 id="childPartsTitle">Make it move</h2>
    <button type="button" data-cp-close aria-label="Close movement">${iconMarkup('close')} Close</button></header>
    <div class="cp-intro"><p data-cp-hint>${DEFAULT_HINT}</p><span data-cp-reader></span></div>
    <div class="cp-toolbar"><div class="cp-kinds" role="group" aria-label="Moving part">
      <button type="button" data-cp-kind="arm" aria-pressed="true">Arm</button>
      <button type="button" data-cp-kind="leg" aria-pressed="false">Leg</button>
      <button type="button" data-cp-kind="wing" aria-pressed="false">Wing</button></div>
      <button type="button" data-cp-add>${iconMarkup('add')} Add a part</button>
      <div class="cp-zoom" role="group" aria-label="Zoom"><button type="button" data-cp-zoom="out" aria-label="Zoom out">−</button>
      <button type="button" data-cp-zoom="in" aria-label="Zoom in">+</button><button type="button" data-cp-zoom="fit">Fit</button></div></div>
    <div class="cp-stage"><canvas data-cp-canvas tabindex="0" aria-label="Circle a moving part, or tap two corners. Arrow keys move the pointer. Enter chooses a corner."></canvas></div>
    <div class="cp-parts" data-cp-parts role="group" aria-label="Your moving parts"></div>
    <footer class="cp-footer"><div class="cp-actions"><button type="button" data-cp-undo>${iconMarkup('undo')} Undo</button>
      <button type="button" data-cp-redo>${iconMarkup('retry')} Redo</button>
      <button type="button" data-cp-preview>${iconMarkup('play')} Preview</button>
      <button type="button" data-cp-save>${iconMarkup('check')} Done</button></div>
      <p data-cp-status role="status" aria-live="polite"></p><details data-cp-more><summary>More options</summary>
      <div class="cp-refine" data-cp-refine hidden><button type="button" data-cp-bend aria-pressed="false">Move bend</button>
      <button type="button" data-cp-remove>${iconMarkup('trash')} Remove part</button></div>
      <p>Pinch to zoom. Use two fingers to move the page.</p><button type="button" data-cp-advanced>More movement tools</button></details></footer>`;
  const q=<T extends HTMLElement=HTMLElement>(selector:string)=>dialog.querySelector<T>(selector)!;
  const canvas=q<HTMLCanvasElement>('[data-cp-canvas]'),ctx=canvas.getContext('2d')!;
  const hint=q('[data-cp-hint]'),status=q('[data-cp-status]'),list=q('[data-cp-parts]');
  const opener=document.activeElement instanceof HTMLElement?document.activeElement:null;
  let disposed=false,saving=false,leaving=false,dirty=Boolean(draft),selected='',kind:ChildPartKind='arm',bend=false;
  let sequence=0,savedSequence=0,draftError:Error|null=null,draftQueue=Promise.resolve();
  const undo:DrawingAssembly[]=[],redo:DrawingAssembly[]=[];
  let layers:Map<string,HTMLCanvasElement>|undefined;
  let simulation:ReturnType<typeof createDrawingPlayground>|undefined,clock:ReturnType<typeof createFixedClock>|undefined;
  let zoom=1,center={x:.5,y:.5},imageRect={x:0,y:0,w:1,h:1},view={w:1,h:1},cursor:OutlinePoint={x:.5,y:.5},showCursor=false;
  let stroke:{id:number;points:OutlinePoint[];start:{x:number;y:number}}|null=null,corner:OutlinePoint|null=null;
  const pointers=new Map<number,{x:number;y:number}>();
  let gesture=false,pinch:{distance:number;zoom:number;anchor:OutlinePoint}|null=null;
  const alive=()=>!disposed&&!leaving&&current()&&dialog.open;
  const draftAlive=()=>!disposed&&dialog.open&&sameOwner()&&(isCurrent()||leaving);
  const canEdit=()=>alive()&&!saving&&rewardSourceWritable();
  const reader=createReadAloudControl({text:()=>hint.textContent||DEFAULT_HINT,canRead:alive,label:'Hear help'});
  q('[data-cp-reader]').append(reader.element);
  q('[data-cp-advanced]').hidden=!options.onAdvanced;

  function message(text:string){if(!disposed)status.textContent=text;}
  function queueDraft(){
    dirty=true;const id=++sequence,copy=validateAssembly(assembly),parentId=parent?.id??null;
    draftQueue=draftQueue.then(async()=>{
      if(!draftAlive()||id!==sequence)return;
      await saveDrawingDraft(owner,copy,parentId,draftAlive);
      if(draftAlive()){savedSequence=id;if(id===sequence)draftError=null;}
    }).catch(error=>{if(draftAlive()){draftError=error instanceof Error?error:Error('Could not save these changes.');message('Changes are not saved yet. Keep this page open and try Done again.');}});
  }
  async function flushDraft(){
    if(draftError&&savedSequence<sequence)queueDraft();await draftQueue;
    if(savedSequence<sequence)throw draftError??Error('Keep this page open while your changes save.');
  }
  function stopPreview(){clock?.dispose();clock=undefined;simulation?.dispose();simulation=undefined;}
  function clearGesture(){stroke=null;corner=null;bend=false;pointers.clear();pinch=null;gesture=false;}
  function remember(before:DrawingAssembly){
    validateAssembly(assembly);
    if(JSON.stringify(before)===JSON.stringify(assembly))return;
    undo.push(before);if(undo.length>40)undo.shift();redo.length=0;layers=undefined;queueDraft();refresh();
  }
  function restore(direction:'undo'|'redo'){
    if(!canEdit())return;stopPreview();clearGesture();
    const from=direction==='undo'?undo:redo,to=direction==='undo'?redo:undo,prior=from.pop();if(!prior)return;
    to.push(structuredClone(assembly));assembly=prior;selected='';layers=undefined;queueDraft();refresh();message(direction==='undo'?'Change undone.':'Change restored.');
  }
  function fit(){
    const bounds=canvas.getBoundingClientRect(),w=Math.max(1,bounds.width),h=Math.max(1,bounds.height),dpr=Math.min(2,devicePixelRatio||1);
    if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);}
    ctx.setTransform(dpr,0,0,dpr,0,0);view={w,h};
    const scale=Math.min((w-24)/original.width,(h-24)/original.height)*zoom;
    const width=original.width*scale,height=original.height*scale;
    center.x=width<=w?.5:clamp(center.x,w/2/width,1-w/2/width);
    center.y=height<=h?.5:clamp(center.y,h/2/height,1-h/2/height);
    imageRect={x:w/2-center.x*width,y:h/2-center.y*height,w:width,h:height};
  }
  function screen(point:OutlinePoint){return {x:imageRect.x+point.x*imageRect.w,y:imageRect.y+point.y*imageRect.h};}
  function sourcePoint(point:{x:number;y:number}):OutlinePoint{return {x:clamp((point.x-imageRect.x)/imageRect.w,0,1),y:clamp((point.y-imageRect.y)/imageRect.h,0,1)};}
  function eventPoint(event:PointerEvent){const bounds=canvas.getBoundingClientRect();return {x:event.clientX-bounds.left,y:event.clientY-bounds.top};}
  function trace(points:readonly OutlinePoint[],closed=true){
    ctx.beginPath();points.forEach((point,index)=>{const p=screen(point);index?ctx.lineTo(p.x,p.y):ctx.moveTo(p.x,p.y);});if(closed)ctx.closePath();
  }
  function draw(){
    if(disposed)return;fit();ctx.clearRect(0,0,view.w,view.h);
    if(simulation){
      const state=simulation.snapshot(),body=state.parts[0];
      const scale=Math.min(view.w/5.5,view.h/Math.max(3.8,4/aspect));
      layers??=assemblyLayers(original,assembly);
      for(const part of state.parts){const layer=layers.get(part.id);if(!layer)continue;
        ctx.save();ctx.translate(view.w/2+(part.x-body.x)*scale,view.h/2+(part.y-body.y)*scale);ctx.rotate(part.angle);
        ctx.drawImage(layer,-part.w*scale/2,-part.h*scale/2,part.w*scale,part.h*scale);ctx.restore();}
      return;
    }
    ctx.drawImage(original,imageRect.x,imageRect.y,imageRect.w,imageRect.h);
    for(const part of assembly.pieces.slice(1)){
      const r=part.region;trace(part.outline??rectangleOutline({x:r.x,y:r.y},{x:r.x+r.w,y:r.y+r.h}));
      ctx.strokeStyle=part.id===selected?'#7136c9':'#07684f';ctx.lineWidth=part.id===selected?3:2;ctx.setLineDash([7,5]);ctx.stroke();ctx.setLineDash([]);
      if(part.id===selected){
        const p=screen({x:r.x+(part.pivot?.x??.5)*r.w,y:r.y+(part.pivot?.y??.5)*r.h});
        ctx.beginPath();ctx.arc(p.x,p.y,8,0,2*Math.PI);ctx.fillStyle='#ffc24d';ctx.fill();ctx.strokeStyle='#0b1e3b';ctx.lineWidth=2;ctx.stroke();
      }
    }
    if(stroke&&stroke.points.length>1){trace(stroke.points,false);ctx.lineWidth=3;ctx.strokeStyle='#7136c9';ctx.stroke();}
    for(const point of [corner,showCursor?cursor:null].filter(Boolean) as OutlinePoint[]){
      const p=screen(point);ctx.strokeStyle='#7136c9';ctx.lineWidth=2;ctx.beginPath();ctx.arc(p.x,p.y,10,0,2*Math.PI);ctx.stroke();
      ctx.beginPath();ctx.moveTo(p.x-14,p.y);ctx.lineTo(p.x+14,p.y);ctx.moveTo(p.x,p.y-14);ctx.lineTo(p.x,p.y+14);ctx.stroke();
    }
  }
  function refresh(){
    if(disposed)return;
    dialog.dataset.partCount=String(assembly.pieces.length-1);dialog.dataset.preview=String(Boolean(simulation));
    q<HTMLButtonElement>('[data-cp-undo]').disabled=saving||!undo.length;
    q<HTMLButtonElement>('[data-cp-redo]').disabled=saving||!redo.length;
    q<HTMLButtonElement>('[data-cp-save]').disabled=saving;
    q<HTMLButtonElement>('[data-cp-add]').disabled=saving||assembly.pieces.length-1>=MAX_CHILD_PARTS;
    q('[data-cp-preview]').innerHTML=iconMarkup(simulation?'edit':'play')+(simulation?' Edit parts':' Preview');
    q('[data-cp-bend]').setAttribute('aria-pressed',String(bend));
    q('[data-cp-refine]').hidden=!selected||Boolean(simulation);
    for(const button of dialog.querySelectorAll<HTMLButtonElement>('[data-cp-kind]')){
      button.setAttribute('aria-pressed',String(button.dataset.cpKind===kind));button.disabled=saving;
    }
    list.replaceChildren();
    for(const part of assembly.pieces.slice(1)){
      const button=document.createElement('button');button.type='button';button.textContent=part.name;button.dataset.cpPart=part.id;
      button.setAttribute('aria-pressed',String(part.id===selected));button.disabled=saving;
      button.onclick=()=>{if(!canEdit())return;stopPreview();clearGesture();select(part.id);};list.append(button);
    }
    hint.textContent=simulation?'Your parts are moving! Tap Edit parts to change them.':bend?'Tap where this part should bend.':corner?'Tap the other corner.':DEFAULT_HINT;
    draw();
  }
  function select(id:string){selected=id;const part=assembly.pieces.find(p=>p.id===id);if(part)kind=part.role==='wing'?'wing':part.name.startsWith('Leg')?'leg':'arm';refresh();}
  function addOutline(points:OutlinePoint[]){
    if(!canEdit())return;
    try{
      const before=structuredClone(assembly),id='part_'+crypto.randomUUID().slice(0,8);
      const piece=selectChildPart(pixels,points,kind,assembly.pieces,id);
      assembly={...assembly,cutoutMode:'selected-parts',pieces:[...assembly.pieces,piece]};
      if(assembly.motion&&!('stops' in assembly.motion))assembly.motion.sprite='cutout';
      selected=id;corner=null;remember(before);message('Part added. Tap Preview to see it move.');
    }catch(error){corner=null;refresh();message((error as Error).message);}
  }
  function tap(at:OutlinePoint){
    if(bend){
      const part=assembly.pieces.find(p=>p.id===selected);
      if(!part||!pieceContains(part,at)){message('Tap inside the selected part.');return;}
      const before=structuredClone(assembly);part.pivot={x:(at.x-part.region.x)/part.region.w,y:(at.y-part.region.y)/part.region.h};bend=false;remember(before);message('Bend moved. Tap Preview to try it.');return;
    }
    if(corner){addOutline(rectangleOutline(corner,at));return;}
    const hit=assembly.pieces.slice(1).reverse().find(part=>pieceContains(part,at));
    if(hit){select(hit.id);return;}
    selected='';corner=at;refresh();
  }
  function startPreview(){
    if(!canEdit())return;
    if(simulation){stopPreview();refresh();message('Circle another part, or tap a part to change it.');return;}
    clearGesture();
    try{
      assemblyRig(assembly,aspect);simulation=createDrawingPlayground(assembly,aspect);layers=assemblyLayers(original,assembly);
      clock=createFixedClock({update:dt=>{if(!alive()){stopPreview();return;}simulation?.step(dt,{go:true});},render:()=>draw()});
      clock.start();refresh();message(assembly.pieces.length>1?'Tap Edit parts whenever you want to change a part.':'Your picture moves together. Circle a part to give it a bend.');
    }catch(error){stopPreview();refresh();message((error as Error).message);}
  }
  canvas.addEventListener('pointerdown',event=>{
    if(!canEdit()||simulation||event.button!==0)return;event.preventDefault();showCursor=false;
    const at=eventPoint(event);pointers.set(event.pointerId,at);canvas.setPointerCapture(event.pointerId);
    if(pointers.size>1){
      stroke=null;corner=null;bend=false;gesture=true;
      const [a,b]=[...pointers.values()];pinch={distance:Math.max(1,Math.hypot(a.x-b.x,a.y-b.y)),zoom,anchor:sourcePoint({x:(a.x+b.x)/2,y:(a.y+b.y)/2})};refresh();return;
    }
    if(gesture)return;stroke={id:event.pointerId,points:[sourcePoint(at)],start:at};
  });
  canvas.addEventListener('pointermove',event=>{
    if(!pointers.has(event.pointerId)||!canEdit())return;event.preventDefault();pointers.set(event.pointerId,eventPoint(event));
    if(gesture){
      if(pointers.size>=2&&pinch){
        const [a,b]=[...pointers.values()],mid={x:(a.x+b.x)/2,y:(a.y+b.y)/2};
        zoom=clamp(pinch.zoom*Math.hypot(a.x-b.x,a.y-b.y)/pinch.distance,1,4);fit();
        center={x:pinch.anchor.x-(mid.x-view.w/2)/imageRect.w,y:pinch.anchor.y-(mid.y-view.h/2)/imageRect.h};draw();
      }
      return;
    }
    if(!stroke||stroke.id!==event.pointerId||bend)return;
    const events=event.getCoalescedEvents?.()??[event];
    for(const next of events.length?events:[event]){
      const at=sourcePoint(eventPoint(next)),last=stroke.points.at(-1)!;
      if(Math.hypot(at.x-last.x,at.y-last.y)>.001)stroke.points.push(at);
      if(stroke.points.length>512)stroke.points=simplifyOutline(stroke.points);
    }
    draw();
  });
  function finishPointer(event:PointerEvent,cancel=false){
    if(!pointers.has(event.pointerId))return;
    pointers.delete(event.pointerId);
    if(gesture){if(!pointers.size){gesture=false;pinch=null;}stroke=null;return;}
    const captured=stroke;if(!captured||captured.id!==event.pointerId)return;stroke=null;
    if(cancel||!canEdit()){refresh();return;}
    const at=sourcePoint(eventPoint(event));
    if(bend||captured.points.length<3||Math.hypot(eventPoint(event).x-captured.start.x,eventPoint(event).y-captured.start.y)<7&&captured.points.length<5)tap(at);
    else addOutline(captured.points);
  }
  canvas.addEventListener('pointerup',event=>finishPointer(event));
  canvas.addEventListener('pointercancel',event=>finishPointer(event,true));
  canvas.addEventListener('lostpointercapture',event=>finishPointer(event,true));
  canvas.addEventListener('keydown',event=>{
    if(!canEdit()||simulation)return;
    if(event.key.startsWith('Arrow')){event.preventDefault();showCursor=true;const step=event.shiftKey?.01:.04;
      cursor={x:clamp(cursor.x+(event.key==='ArrowRight'?step:event.key==='ArrowLeft'?-step:0),0,1),
        y:clamp(cursor.y+(event.key==='ArrowDown'?step:event.key==='ArrowUp'?-step:0),0,1)};draw();}
    else if(event.key==='Enter'||event.key===' '){event.preventDefault();tap(cursor);}
  });
  for(const button of dialog.querySelectorAll<HTMLButtonElement>('[data-cp-kind]'))button.onclick=()=>{
    if(!canEdit())return;stopPreview();const next=button.dataset.cpKind as ChildPartKind;kind=next;
    const part=assembly.pieces.find(p=>p.id===selected);
    if(part){const before=structuredClone(assembly),label=next[0].toUpperCase()+next.slice(1);part.role=next==='wing'?'wing':'limb';
      if(!part.name.startsWith(label+' ')){let number=1;while(assembly.pieces.some(p=>p.id!==part.id&&p.name===label+' '+number))number++;part.name=label+' '+number;}remember(before);}
    refresh();
  };
  q('[data-cp-add]').onclick=()=>{if(!canEdit())return;stopPreview();clearGesture();selected='';refresh();canvas.focus({preventScroll:true});};
  q('[data-cp-bend]').onclick=()=>{if(!canEdit())return;bend=!bend;corner=null;refresh();};
  q('[data-cp-remove]').onclick=()=>{
    if(!canEdit()||!selected)return;const before=structuredClone(assembly);
    assembly.pieces=assembly.pieces.filter(p=>p.id!==selected);for(const p of assembly.pieces)if(p.parentId===selected)p.parentId=assembly.pieces[0].id;
    selected='';clearGesture();remember(before);message('Part removed. Its art stays in your drawing.');
  };
  q('[data-cp-undo]').onclick=()=>restore('undo');q('[data-cp-redo]').onclick=()=>restore('redo');
  q('[data-cp-preview]').onclick=startPreview;
  for(const button of dialog.querySelectorAll<HTMLButtonElement>('[data-cp-zoom]'))button.onclick=()=>{
    if(!canEdit()||simulation)return;clearGesture();zoom=button.dataset.cpZoom==='fit'?1:clamp(zoom*(button.dataset.cpZoom==='in'?1.5:1/1.5),1,4);if(zoom===1)center={x:.5,y:.5};refresh();
  };
  const exit=movementExit(dialog,{
    current:()=>!disposed && sameOwner(),saving:()=>saving,
    flush:async()=>{stopPreview();clearGesture();await flushDraft();},
    copy:()=>({owner,assembly,parentId:parent?.id??null}),message,
  });
  protectDialogWork(dialog,()=>saving || savedSequence<sequence,()=>{
    exit.show('Save or close your movement before leaving.');
  });
  q('[data-cp-close]').onclick=()=>void exit.close();
  dialog.addEventListener('keydown',event=>{if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='z'){event.preventDefault();restore(event.shiftKey?'redo':'undo');}});
  q('[data-cp-save]').onclick=async()=>{
    if(!canEdit()||stroke||pointers.size)return;
    stopPreview();saving=true;refresh();message('Saving your movement…');
    try{
      await flushDraft();if(!alive())return;
      if(!dirty&&parent){dialog.close();await onSaved(parent);return;}
      // An unchanged empty editor finishes without manufacturing a movement version.
      if(!dirty&&assembly.pieces.length===1){dialog.close();return;}
      const copy=validateAssembly({...assembly,revision:parent?Math.max(parent.assembly.revision,assembly.revision)+1:assembly.revision});
      assemblyRig(copy,aspect);
      const saved=await saveRig(owner,copy,parent?.id??null,alive);
      if(!alive())return;dirty=false;parent=saved;assembly=copy;dialog.close();await onSaved(saved);
    }catch(error){if(alive())exit.show('Could not save yet. '+(error as Error).message);}
    finally{saving=false;if(alive())refresh();}
  };
  q('[data-cp-advanced]').onclick=async()=>{
    if(!canEdit()||!options.onAdvanced)return;
    try{await flushDraft();if(!alive())return;dialog.close();await options.onAdvanced();}
    catch(error){if(alive())message((error as Error).message);}
  };
  const profileChanged=()=>{if(!sameOwner()){leaving=true;dialog.close();}};
  const pageChanged=()=>{if(!isCurrent()){leaving=true;stopPreview();void exit.close();}};
  const resize=new ResizeObserver(()=>draw());
  dialog.addEventListener('close',()=>{
    disposed=true;stopPreview();reader.dispose();resize.disconnect();pointers.clear();
    window.removeEventListener('factory-profile',profileChanged);window.removeEventListener('factory-page',pageChanged);
    original.width=original.height=1;dialog.remove();if(current()&&opener?.isConnected)opener.focus({preventScroll:true});
  },{once:true});
  window.addEventListener('factory-profile',profileChanged);window.addEventListener('factory-page',pageChanged);
  document.body.append(dialog);dialog.showModal();resize.observe(canvas);refresh();
  if(draft)message('Your unfinished parts are here.');canvas.focus({preventScroll:true});return dialog;
}
