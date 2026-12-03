import {drawing, saveDrawing, type Drawing, type DrawingCategory} from '../assets/private-drawings';
import {iconMarkup} from '../brand/icons';
import {createReadAloudControl} from '../speech/read-aloud-control';
import {assertRewardSourceWritable, rewardSourceWritable} from '../rewards/write-guard';
import {
  PaperHistory, prepareStamps, renderPaper, renderMark, hitMark, transformMark, pointerPoint,
  markBounds, fillWouldChange, maxPointsPerMark, maxPoints, maxMarks, maxSheetBytes, sheetSize, type PaperRenderMode, type Sheet, type Tool, type Point, type Mark, type Stamp,
} from './workspace-engine';
import {readSketchKeep, verifySketchKeep, stageSketchKeep, finishSketchKeep, discardSketchKeep, type SketchKeep} from './sketch-keep';
import {readSketchDraft, verifySketchDraft} from './sketch-drafts';
import {chooseSketchDraft, downloadSketch} from './sketch-draft-picker';
import {sketchAutosave} from './sketch-autosave';
import {captureSketchPng, readSketch} from './sketch';
import {editLegacyCrayons} from './legacy-crayon-editor';
import './style.css';

const palette = {
  Charcoal:'#202b39', Berry:'#db5679', Sunshine:'#ffb541', Teal:'#268e8c', Lilac:'#6d61ca', Leaf:'#7dbc58',
  Sky:'#438cdc', White:'#ffffff', Cherry:'#bb293c', Tangerine:'#ef7838',
  Ocean:'#255588', Rose:'#f3a3bc', Cocoa:'#945e48', Silver:'#b0b4c1',
};
const toolNames: Record<Tool,string> = {
  pencil:'Pencil', crayon:'Crayon', brush:'Draw', marker:'Marker', eraser:'Erase', fill:'Fill',
  line:'Line', circle:'Circle', rectangle:'Rectangle', triangle:'Triangle', star:'Star', stamp:'Stamp', select:'Select',
};
const freehand: Tool[] = ['pencil','crayon','brush','marker','eraser'];
const toolRow = (tools: Tool[]) => tools.map(tool =>
  `<button type="button" data-tool="${tool}" aria-pressed="false"><i aria-hidden="true" class="dp-tool-icon dp-icon-${tool}"></i>${toolNames[tool]}</button>`).join('');
const invitations: Record<string,{category:DrawingCategory;hint:string}> = {
  Anything:{category:'other',hint:''},
  Character:{category:'character',hint:'Who will be in your story?'},
  Thing:{category:'prop',hint:'What could someone pick up or play with?'},
  World:{category:'world',hint:'Where will your story happen?'},
};
const limit = (n:number, min:number, max:number) => Math.max(min,Math.min(max,n));

async function unfinishedChoice(keep:SketchKeep, isCurrent:()=>boolean, newerDraft=false):Promise<'keep'|'resume'|'discard'|'close'> {
  const dialog=document.createElement('dialog');
  dialog.className='drawing-lab dp-recovery';
  dialog.setAttribute('aria-labelledby','sketchRecoveryHeading');
  dialog.innerHTML=`<h2 id="sketchRecoveryHeading">Finish saving your art?</h2><p data-name></p>
    <div><button type="button" data-keep>${iconMarkup('save')} Keep this picture</button><button type="button" data-resume>${iconMarkup('edit')} Open my drawing</button>
    <button type="button" data-discard>Discard unfinished save</button>
    <button type="button" data-close>Close</button></div>`;
  dialog.querySelector('[data-name]')!.textContent=keep.name;
  if(newerDraft){
    dialog.querySelector('[data-keep]')!.setAttribute('hidden','');
    dialog.querySelector('[data-name]')!.textContent='Your newer changes are saved too. Open your drawing to continue.';
  }
  document.body.append(dialog);
  const onChange=()=>{if(!isCurrent())dialog.close('close');};
  window.addEventListener('factory-profile',onChange);window.addEventListener('factory-page',onChange);
  return new Promise(resolve=>{
    dialog.querySelector<HTMLButtonElement>('[data-keep]')!.onclick=()=>dialog.close('keep');
    dialog.querySelector<HTMLButtonElement>('[data-resume]')!.onclick=()=>dialog.close('resume');
    dialog.querySelector<HTMLButtonElement>('[data-close]')!.onclick=()=>dialog.close('close');
    dialog.querySelector<HTMLButtonElement>('[data-discard]')!.onclick=()=>{
      if(isCurrent() && confirm('Discard this unfinished save? Earlier saved art stays in My Art.'))dialog.close('discard');
    };
    dialog.addEventListener('close',()=>{
      const action=dialog.returnValue;
      window.removeEventListener('factory-profile',onChange);window.removeEventListener('factory-page',onChange);
      dialog.remove();resolve(isCurrent() && (action==='keep' || action==='resume' || action==='discard')?action:'close');
    },{once:true});
    dialog.showModal();
  });
}

/** My Art and the older drawing entry share this editor and private save path. */
export async function drawOnTablet(owner:string, onSaved:(drawing:Drawing)=>Promise<void>|void,
  isCurrent:()=>boolean=()=>true, previous?:{item:Drawing;sketch:Sheet;renderMode:PaperRenderMode}, requestedDraftId?:string) {
  const hasEditor=()=>Boolean(document.querySelector('dialog.drawing-paint[open],dialog.dp-recovery[open]'));
  if(hasEditor())return;
  const profile = () => (window as any).FG?.store?.current();
  const checkOwner = () => String(profile()?.id ?? '') === owner;
  if (!checkOwner() || previous && previous.item.owner !== owner) throw Error('Choose the player who owns this drawing.');
  if (!isCurrent()) throw Error('Open a drawing from My Art.');
  assertRewardSourceWritable();
  const returnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  const originPage = document.querySelector<HTMLElement>('.page:not(.hidden)')?.id.replace(/^page-/,'');
  const openingCurrent = () => checkOwner() && isCurrent() && (!originPage || document.getElementById('page-'+originPage)?.classList.contains('hidden')===false);
  let source=previous?.item, initial=previous?.sketch, token:string=crypto.randomUUID();
  let renderMode:PaperRenderMode=previous?.renderMode ?? 'per-mark';
  let initialName=source?.name??'', initialCategory:DrawingCategory=source?.category ?? 'other', recovered=false, initialRevision=0;
  const pending=await readSketchKeep(owner);
  if(!openingCurrent() || hasEditor())return;
  if(pending){
    const latest=await readSketchDraft(owner,pending.token);
    if(!openingCurrent())return;
    const newer=Boolean(latest && (JSON.stringify(readSketch(latest.bytes))!==JSON.stringify(pending.sheet) ||
      (latest.name.trim() || 'My drawing')!==pending.name || latest.category!==pending.category));
    const choice=await unfinishedChoice(pending,openingCurrent,newer);
    if(choice==='close' || !openingCurrent())return;
    if(choice==='keep'){
      const saved=await finishSketchKeep(owner,pending.token,openingCurrent);
      if(openingCurrent())await onSaved(saved);
      return;
    }
    if(choice==='discard'){
      await discardSketchKeep(owner,pending.token,openingCurrent);
    }else{
      const protectedDraft=latest?await verifySketchDraft(owner,latest.id):null;
      const checked=protectedDraft ? {token:protectedDraft.draft.id,name:protectedDraft.draft.name,category:protectedDraft.draft.category,
        sheet:protectedDraft.sheet,renderMode:protectedDraft.renderMode,sourceId:protectedDraft.draft.sourceId,sourceSha256:protectedDraft.draft.sourceSha256} : await verifySketchKeep(owner,pending.token);
      if(!openingCurrent())return;
      source=checked.sourceId?await drawing(owner,checked.sourceId):undefined;
      if(checked.sourceId && source?.sha256!==checked.sourceSha256)throw Error('Restore the earlier version to finish this save. Your unfinished page is safe.');
      token=checked.token;initial=checked.sheet;renderMode=checked.renderMode;initialName=checked.name;initialCategory=checked.category;recovered=true;
      initialRevision=protectedDraft?.draft.revision ?? 0;
    }
  }
  if(!recovered && openingCurrent()){
    const choice=await chooseSketchDraft(owner,openingCurrent,{sourceId:previous?.item.id,draftId:requestedDraftId,...(previous?{sourceKind:'sheet' as const}:{})});
    if(choice==='close' || !openingCurrent())return;
    if(choice!=='new'){
      const {draft}=choice;
      source=draft.sourceId?await drawing(owner,draft.sourceId):undefined;
      if(draft.sourceId && source?.sha256!==draft.sourceSha256)throw Error('Restore the original picture to continue this unfinished drawing.');
      if('crayons' in choice){
        if(!source)throw Error('Restore the original picture to continue its crayon drawing.');
        if(openingCurrent())return editLegacyCrayons(owner,source,onSaved,isCurrent,choice);
        return;
      }
      token=draft.id;initial=choice.sheet;renderMode=choice.renderMode;initialName=draft.name;initialCategory=draft.category;initialRevision=draft.revision;recovered=true;
    }
  }
  if(!openingCurrent() || hasEditor())return;
  if(!initial && matchMedia('(max-width: 1024px) and (orientation: portrait)').matches){
    initial={version:1,transparent:true,marks:[],orientation:'portrait'};
  }
  const dialog = document.createElement('dialog');
  dialog.className = 'drawing-lab drawing-paint';
  dialog.setAttribute('aria-label',source || recovered?'Keep drawing':'Draw something new');
  const helpKey='jems.drawing-help.'+owner;
  let showedHelp=false;
  try { showedHelp=localStorage.getItem(helpKey)==='seen'; } catch { /* Optional guidance never blocks art. */ }
  dialog.innerHTML = `<header class="dp-head">
    <h2>${source || recovered?'Keep drawing':'My drawing'}</h2>
    <div class="dp-head-actions"><button type="button" class="jems-action" data-variant="secondary" data-undo>${iconMarkup('undo')} Undo</button>
    <button type="button" class="jems-action" data-variant="secondary" data-redo>${iconMarkup('retry')} Redo</button>
    <button type="button" class="jems-action" data-variant="primary" data-save>${iconMarkup('save')} Save</button>
    <button type="button" class="jems-action" data-variant="quiet" data-exit aria-label="Close drawing page">${iconMarkup('close')} Close</button></div>
  </header>
  <div class="dp-work">
    <aside class="dp-tools" aria-label="Art supplies">
      <div class="dp-tool-row dp-basic-tools" role="group" aria-label="Drawing tools">${toolRow(['brush','eraser','fill'])}</div>
      <div class="dp-brush-sizes" role="group" aria-label="Choose a size">${[3,7,12,20,32].map((s,i)=>`<button type="button" data-size="${s}" aria-label="${['Very small','Small','Medium','Large','Very large'][i]}" aria-pressed="${i===2}"><i aria-hidden="true" style="width:${Math.max(4,s)}px;height:${Math.max(4,s)}px"></i></button>`).join('')}</div>
      <div data-colors role="group" aria-label="Colors"></div>
      <details data-more-tools><summary>Shapes & stamps</summary><div class="dp-more-panel">
        <div class="dp-tool-row" role="group" aria-label="Shapes">${toolRow(['line','circle','rectangle','triangle','star','select'])}</div>
        <div class="dp-stamps" role="group" aria-label="Jems stamps">${(['blue','gold','mint'] as Stamp[]).map(stamp=>`<button type="button" data-stamp="${stamp}" aria-label="${stamp} gem stamp" aria-pressed="false"><img src="./jems-art/gem_${stamp}.webp" alt=""></button>`).join('')}</div>
      </div></details>
      <div class="dp-selection" hidden><button data-next-mark type="button">Next mark</button><button data-shrink type="button">Smaller</button><button data-grow type="button">Bigger</button></div>
    </aside>
    <section class="dp-desk" aria-label="Drawing page">
      <div class="dp-help" ${showedHelp || source || recovered?'hidden':''}><p data-hint>Draw an outline. Tap Fill to color it in!</p><span data-reader></span><button type="button" data-dismiss-help aria-label="Hide drawing tip">${iconMarkup('close')}</button></div>
      <div class="dp-paper-viewport" data-viewport><canvas data-paper width="900" height="560" tabindex="0" aria-label="Drawing page. One finger draws. Two fingers zoom and move the page."></canvas></div>
      <div class="dp-view-tools" aria-label="View controls"><button type="button" data-zoom-out aria-label="Zoom out">−</button><output data-zoom aria-live="off">100%</output><button type="button" data-zoom-in aria-label="Zoom in">+</button><button type="button" data-fit>Fit</button><button type="button" data-focus aria-pressed="false">${iconMarkup('search')} More room</button></div>
    </section>
  </div>
  <footer class="dp-keep">
    <details data-options><summary>Drawing options</summary><div class="dp-options-panel">
      <label>Name<input data-title maxlength="60" placeholder="My drawing"></label>
      <div class="dp-invite" role="group" aria-label="Kind of art">${Object.keys(invitations).map(name=>`<button type="button" data-idea="${name}" aria-pressed="${invitations[name].category===initialCategory}">${name}</button>`).join('')}</div>
      <label>Background<select data-background><option value="clear">No background</option><option value="white">White paper</option></select></label>
      <label>Mix a color<input type="color" data-custom value="#202b39"></label>
      <button type="button" data-clear>${iconMarkup('trash')} Clear page</button>
      <p>Arrows move. Hold Space and use arrows to draw. Enter makes one mark. With Select, Enter picks a mark and arrows move it.</p>
    </div></details>
    <button type="button" data-help>Drawing tip</button><p role="status" aria-live="polite" data-message></p>
    <div class="dp-protection"><span data-draft-state role="status" aria-live="off"></span><button type="button" data-draft-retry hidden>${iconMarkup('retry')} Retry saving</button>
    <button type="button" data-draft-download hidden>${iconMarkup('download')} Download drawing</button>
    <button type="button" data-draft-leave hidden>Leave page</button></div></footer>`;
  document.body.append(dialog);
  const find = <T extends HTMLElement>(selector:string) => dialog.querySelector<T>(selector)!;
  const canvas = find<HTMLCanvasElement>('[data-paper]');
  const history = new PaperHistory(initial);
  const extent=sheetSize(history.sheet);
  canvas.width=extent.width;canvas.height=extent.height;
  canvas.style.setProperty('--dp-aspect',String(extent.width/extent.height));
  const ctx = canvas.getContext('2d');
  const committed = document.createElement('canvas');
  committed.width = canvas.width; committed.height = canvas.height;
  const cache = committed.getContext('2d');
  if (!ctx || !cache) { dialog.remove(); throw Error('This device could not open a drawing page. Your pictures are safe.'); }
  const renderer = ctx, backing = cache;
  const title = find<HTMLInputElement>('[data-title]');
  title.value = initialName;
  const status = find('[data-message]'), paper = find<HTMLSelectElement>('[data-background]');
  let tool:Tool='brush', stamp:Stamp='blue', color:string=palette.Charcoal, size=12, category:DrawingCategory=initialCategory;
  let selected=-1, active:Mark|null=null, start:Point|null=null, drag:Mark|null=null, pointer:number|null=null;
  let activeChunks:Mark[]=[];
  let resizePending=false,capacityReached=false,remainingPoints=0,remainingBytes=0,remainingMarks=0;
  const capacityMessage='Your drawing has lots of detail and is safe. Save it, or Undo a mark to make room.';
  let keyboard=false, showCursor=false, saving=false, dirty=recovered, disposed=false, pageCurrent=true, pendingFrame=0;
  let stampsReady=false, loadingPrevious=Boolean(initial?.marks.some(mark=>mark.tool==='stamp'));
  const cursor:Point={x:extent.width/2,y:extent.height/2};
  const alive=()=>!disposed && dialog.open && pageCurrent && checkOwner() && isCurrent();
  const canEdit=()=>{
    if(!alive() || saving || loadingPrevious)return false;
    if(!rewardSourceWritable()){status.textContent='Saving is paused. Return to the active Jems tab to continue.';return false;}
    return true;
  };
  const checkpointCanvas=document.createElement('canvas');
  checkpointCanvas.width=extent.width;checkpointCanvas.height=extent.height;
  const checkpointCache=checkpointCanvas.getContext('2d');
  if(!checkpointCache){dialog.remove();throw Error('This device could not protect a drawing page. Reopen My Art to try again.');}
  const checkpointContext=checkpointCache;
  const protection=find<HTMLElement>('.dp-protection'), draftState=find<HTMLElement>('[data-draft-state]');
  const retry=find<HTMLButtonElement>('[data-draft-retry]'), download=find<HTMLButtonElement>('[data-draft-download]');
  const leave=find<HTMLButtonElement>('[data-draft-leave]');
  protection.hidden=initialRevision===0;
  if(initialRevision)draftState.textContent='Saved on this device';
  function snapshot(){
    const sheet=structuredClone(history.sheet);
    if(drag && selected>=0)sheet.marks[selected]=structuredClone(drag);
    else {sheet.marks.push(...structuredClone(activeChunks));if(active && active.tool!=='fill')sheet.marks.push(structuredClone(active));}
    checkpointContext.clearRect(0,0,extent.width,extent.height);
    if(renderMode==='whole-page' || drag && selected>=0 || activeChunks.length)renderPaper(checkpointContext,sheet,renderMode);
    else{
      checkpointContext.drawImage(committed,0,0);
      if(active && active.tool!=='fill')renderMark(checkpointContext,active,sheet.transparent);
    }
    return {input:{id:token,name:title.value,category,sheet,...(source?{sourceId:source.id,sourceSha256:source.sha256}:{})},canvas:checkpointCanvas};
  }
  const autosave=sketchAutosave({owner,revision:initialRevision,
    // An already-open page may finish its own checkpoint during a route change.
    // It can never write after disposal or into the newly selected sibling.
    guard:()=>!disposed && dialog.open && checkOwner(),snapshot,
    state:state=>{
      protection.hidden=state.kind==='idle';
      const failed=state.kind==='failed';retry.hidden=download.hidden=leave.hidden=!failed;
      draftState.classList.toggle('is-error',failed);
      draftState.setAttribute('aria-live',failed?'polite':'off');
      draftState.textContent=state.kind==='saving'?'Saving on this device…':state.kind==='saved'?'Saved on this device':failed?
        'Latest changes are not saved. '+state.message:'';
    },
  });
  const ownsOpenDraft=()=>!disposed && dialog.open && checkOwner();
  function showPendingExit(){
    if(!ownsOpenDraft())return;
    protection.hidden=download.hidden=leave.hidden=false;
    draftState.textContent='Still saving. You can download your drawing or leave.';
  }
  retry.onclick=()=>{if(ownsOpenDraft() && !saving){retry.disabled=true;void autosave.flush().finally(()=>{retry.disabled=false;});}};
  download.onclick=()=>{
    if(!ownsOpenDraft())return;
    try{const captured=snapshot();downloadSketch(captureSketchPng(captured.canvas,captured.input.sheet),captured.input.name);}
    catch(error){status.textContent=(error as Error).message;}
  };
  leave.onclick=()=>{
    if(ownsOpenDraft() && confirm('Leave without the latest changes? Download this drawing first to keep those changes. Any earlier saved copy will stay on this device.'))dialog.close();
  };
  title.oninput=()=>{if(alive()&&!saving&&!loadingPrevious){dirty=true;autosave.changed();updateControls();}};

  function updateControls(){
    const sheet=history.sheet;
    for(const button of dialog.querySelectorAll<HTMLButtonElement>('button[data-tool]'))button.setAttribute('aria-pressed',String(button.dataset.tool===tool));
    for(const button of dialog.querySelectorAll<HTMLButtonElement>('button[data-stamp]')){
      button.setAttribute('aria-pressed',String(tool==='stamp' && stamp===button.dataset.stamp));
      button.disabled=!stampsReady || saving;
    }
    for(const button of dialog.querySelectorAll<HTMLButtonElement>('button[data-color]'))button.setAttribute('aria-pressed',String(button.dataset.color===color));
    for(const button of dialog.querySelectorAll<HTMLButtonElement>('button[data-size]'))button.setAttribute('aria-pressed',String(Number(button.dataset.size)===size));
    paper.value=sheet.transparent?'clear':'white';
    canvas.classList.toggle('dp-transparent',sheet.transparent);
    find('[data-undo]').toggleAttribute('disabled',saving || !history.canUndo);
    find('[data-redo]').toggleAttribute('disabled',saving || !history.canRedo);
    find('[data-save]').toggleAttribute('disabled',saving || !sheet.marks.length || !dirty);
    find('[data-clear]').toggleAttribute('disabled',saving || !sheet.marks.length);
    find('.dp-selection').hidden=tool!=='select';
    find('[data-grow]').toggleAttribute('disabled',saving || selected<0);
    find('[data-shrink]').toggleAttribute('disabled',saving || selected<0);
    find('[data-next-mark]').toggleAttribute('disabled',saving || !sheet.marks.length);
    title.disabled=saving;
  }

  function display(){
    const sheet=history.sheet;
    if(drag && selected>=0){
      const marks=sheet.marks.slice();marks[selected]=drag;
      renderPaper(renderer,{...sheet,marks},renderMode);
    }else{
      renderer.clearRect(0,0,canvas.width,canvas.height);renderer.drawImage(committed,0,0);
      for(const chunk of activeChunks)renderMark(renderer,chunk,sheet.transparent);
      if(active && active.tool!=='fill')renderMark(renderer,active,sheet.transparent);
    }
    renderer.save();
    if(tool==='select' && selected>=0 && sheet.marks[selected]){
      const box=markBounds(drag??sheet.marks[selected]);renderer.strokeStyle='#6135a8';renderer.lineWidth=3;renderer.setLineDash([8,5]);
      renderer.strokeRect(box.left-3,box.top-3,box.right-box.left+6,box.bottom-box.top+6);
    }
    if(showCursor){renderer.strokeStyle='#574475';renderer.lineWidth=2;renderer.setLineDash([3,3]);renderer.beginPath();renderer.arc(cursor.x,cursor.y,Math.max(10,size),0,Math.PI*2);renderer.stroke();}
    renderer.restore();
  }
  function schedule(){
    if(!pendingFrame)pendingFrame=requestAnimationFrame(()=>{pendingFrame=0;if(!disposed)display();});
  }
  function refresh(){renderPaper(backing,history.sheet,renderMode);updateControls();display();}
  function commit(sheet:Sheet){
    const before=history.sheet;
    try{
      history.apply(sheet);dirty=true;status.textContent='';autosave.changed();
      // Appending a stroke or recolor only paints that operation. Replaying all
      // earlier floods on every touch made a small-looking page feel broken.
      if(renderMode==='per-mark' && sheet.transparent===before.transparent && sheet.orientation===before.orientation && sheet.marks.length===before.marks.length+1 && before.marks.every((mark,i)=>mark===sheet.marks[i]))
        renderMark(backing,sheet.marks[before.marks.length],sheet.transparent);
      else renderPaper(backing,sheet,renderMode);
    }catch(error){status.textContent=(error as Error).message;}
    updateControls();display();
  }
  function discardGesture(){active=null;activeChunks=[];start=null;drag=null;pointer=null;keyboard=false;}
  function begin(point:Point){
    if(tool==='select'){
      selected=hitMark(history.sheet,point);start=point;updateControls();
    }else{
      if(tool==='fill'&&!fillWouldChange(backing,point,color))return;
      const mark:Mark={tool,color,size,points:[point],...(tool==='stamp'?{stamp}:{})};
      const sheet=history.sheet;capacityReached=false;
      remainingMarks=maxMarks-sheet.marks.length-1;
      remainingPoints=maxPoints-sheet.marks.reduce((total,entry)=>total+entry.points.length,0)-1;
      remainingBytes=maxSheetBytes-new TextEncoder().encode(JSON.stringify(sheet)).length-JSON.stringify(mark).length-1;
      if(remainingMarks<0||remainingPoints<0||remainingBytes<0){status.textContent=capacityMessage;return;}
      active=mark;
      if(tool!=='fill')autosave.changed(750);
    }
    schedule();
  }
  function move(point:Point){
    if(tool==='select' && start && selected>=0){
      drag=transformMark(history.sheet.marks[selected],point.x-start.x,point.y-start.y,1,history.sheet);
    }else if(active){
      const last=active.points.at(-1)!;
      if(freehand.includes(active.tool)){
        if(Math.hypot(point.x-last.x,point.y-last.y)>.8){
          const splitting=active.points.length===maxPointsPerMark;
          const pointCost=splitting?2:1,byteCost=JSON.stringify(point).length+1+(splitting?200:0);
          if(remainingPoints<pointCost||remainingBytes<byteCost||(splitting&&remainingMarks<1)){capacityReached=true;status.textContent=capacityMessage;return;}
          remainingPoints-=pointCost;remainingBytes-=byteCost;
          if(splitting){
            remainingMarks--;
            // Continue a long gesture in exact opaque segments. One Undo still
            // removes the entire gesture; no points are silently truncated.
            activeChunks.push(active);active={...active,points:[last]};
          }
          active.points.push(point);
        }
      }else if(active.tool!=='fill'){
        if(!active.points[1]){if(remainingPoints<1||remainingBytes<64){capacityReached=true;status.textContent=capacityMessage;return;}remainingPoints--;remainingBytes-=64;}
        active.points[1]=point;
      }
    }
    if(drag || active && active.tool!=='fill')autosave.changed(750);
    schedule();
  }
  function finish(){
    const sheet=history.sheet, mark=active, chunks=activeChunks, moved=drag;
    discardGesture();
    if(mark && (mark.tool!=='fill' || fillWouldChange(backing,mark.points[0],mark.color)))commit({...sheet,marks:[...sheet.marks,...chunks,mark]});
    else if(moved && selected>=0){const marks=sheet.marks.slice();marks[selected]=moved;commit({...sheet,marks});}
    else display();
    if(capacityReached)status.textContent=capacityMessage;
    if(resizePending){resizePending=false;updateView();}
  }
  function selectTool(next:Tool){
    const hadGesture=Boolean(active || drag);discardGesture();if(hadGesture)autosave.changed();
    tool=next;selected=-1;status.textContent=next==='select'?'Pick a mark to move it.':'';
    find('[data-more-tools] summary').textContent=['brush','eraser','fill'].includes(next)?'Shapes & stamps':toolNames[next];
    updateControls();display();
  }
  const viewport=find<HTMLElement>('[data-viewport]');
  const touches=new Map<number,{x:number;y:number}>();
  let gesture=false,zoom=1,panX=0,panY=0,fitScale=1,displayWidth=1,displayHeight=1;
  let pinch:{distance:number;x:number;y:number;zoom:number;panX:number;panY:number}|null=null;
  let inkPointerType='';
  const viewPoint=(event:PointerEvent)=>{const r=viewport.getBoundingClientRect();return {x:event.clientX-r.left,y:event.clientY-r.top};};
  function updateView(){
    const area=viewport.getBoundingClientRect(), w=area.width,h=area.height;
    fitScale=Math.min(w/extent.width,h/extent.height);
    displayWidth=extent.width*fitScale;displayHeight=extent.height*fitScale;
    // Keep paper reachable after pan, zoom, orientation changes and tool trays.
    panX=limit(panX,Math.min(0,w-displayWidth*zoom),Math.max(0,w-displayWidth*zoom));
    panY=limit(panY,Math.min(0,h-displayHeight*zoom),Math.max(0,h-displayHeight*zoom));
    if(displayWidth*zoom<=w)panX=(w-displayWidth*zoom)/2;
    if(displayHeight*zoom<=h)panY=(h-displayHeight*zoom)/2;
    canvas.style.width=displayWidth+'px';canvas.style.height=displayHeight+'px';
    canvas.style.transform=`translate(${panX}px,${panY}px) scale(${zoom})`;
    find('[data-zoom]').textContent=Math.round(zoom*100)+'%';
    find('[data-zoom-out]').toggleAttribute('disabled',zoom<=1);
    find('[data-zoom-in]').toggleAttribute('disabled',zoom>=5);
  }
  function zoomAt(next:number,x:number,y:number){
    const ratio=limit(next,1,5)/zoom;panX=x-(x-panX)*ratio;panY=y-(y-panY)*ratio;zoom=limit(next,1,5);updateView();
  }
  function buttonZoom(factor:number){if(pointer!==null||keyboard)return;const area=viewport.getBoundingClientRect();zoomAt(zoom*factor,area.width/2,area.height/2);}
  find('[data-zoom-in]').onclick=()=>buttonZoom(1.5);find('[data-zoom-out]').onclick=()=>buttonZoom(1/1.5);
  find('[data-fit]').onclick=()=>{if(pointer!==null||keyboard)return;zoom=1;panX=panY=0;updateView();};
  const resized=new ResizeObserver(()=>{
    // Autosave notices or late font layout must not move ink under a held finger.
    if(pointer!==null||keyboard){resizePending=true;return;}
    updateView();
  });resized.observe(viewport);
  function pinchState(){
    const [a,b]=Array.from(touches.values());if(!a||!b)return null;
    return {distance:Math.max(1,Math.hypot(b.x-a.x,b.y-a.y)),x:(a.x+b.x)/2,y:(a.y+b.y)/2,zoom,panX,panY};
  }
  viewport.addEventListener('pointerdown',event=>{
    if(!canEdit() || keyboard || event.button!==0)return;
    if(event.pointerType==='touch' && pointer!==null && inkPointerType==='pen')return;
    event.preventDefault();
    if(event.pointerType==='touch'){
      touches.set(event.pointerId,viewPoint(event));viewport.setPointerCapture(event.pointerId);
      if(touches.size>1){
        const changed=Boolean(active||drag);discardGesture();if(changed)autosave.changed();
        gesture=true;pinch=pinchState();display();return;
      }
      if(gesture)return;
    }
    if(pointer!==null)return;
    const bounds=canvas.getBoundingClientRect();
    if(event.clientX<bounds.left||event.clientX>bounds.right||event.clientY<bounds.top||event.clientY>bounds.bottom)return;
    showCursor=false;pointer=event.pointerId;inkPointerType=event.pointerType;
    viewport.setPointerCapture(pointer);begin(pointerPoint(canvas,event));
  });
  viewport.addEventListener('pointermove',event=>{
    if(touches.has(event.pointerId))touches.set(event.pointerId,viewPoint(event));
    if(gesture){
      if(pinch && touches.size>=2){
        const at=pinchState()!,next=limit(pinch.zoom*at.distance/pinch.distance,1,5),ratio=next/pinch.zoom;
        panX=at.x-(pinch.x-pinch.panX)*ratio;panY=at.y-(pinch.y-pinch.panY)*ratio;zoom=next;updateView();
      }
      event.preventDefault();return;
    }
    if(pointer!==event.pointerId || !canEdit())return;
    event.preventDefault();
    const samples=event.getCoalescedEvents?.()??[];
    for(const sample of samples.length?samples:[event])move(pointerPoint(canvas,sample));
  });
  viewport.addEventListener('pointerup',event=>{
    touches.delete(event.pointerId);
    if(gesture){if(touches.size>=2)pinch=pinchState();else if(touches.size===0){gesture=false;pinch=null;}return;}
    if(pointer!==event.pointerId)return;
    if(!canEdit()){discardGesture();display();return;}
    move(pointerPoint(canvas,event));finish();
  });
  const cancelPointer=(event:PointerEvent)=>{
    touches.delete(event.pointerId);
    if(pointer===event.pointerId){discardGesture();if(alive())autosave.changed();display();}
    if(gesture&&touches.size>=2)pinch=pinchState();else if(touches.size===0){gesture=false;pinch=null;}
    if(resizePending&&pointer===null){resizePending=false;updateView();}
  };
  viewport.addEventListener('pointercancel',cancelPointer);viewport.addEventListener('lostpointercapture',cancelPointer);

  function transformSelected(dx:number,dy:number,scale=1){
    if(selected<0)return;
    const sheet=history.sheet, marks=sheet.marks.slice();
    marks[selected]=transformMark(marks[selected],dx,dy,scale,sheet);commit({...sheet,marks});
  }
  canvas.addEventListener('keydown',event=>{
    if(!canEdit() || pointer!==null)return;
    const delta=event.shiftKey?2:10;
    if(event.code==='Space'){
      event.preventDefault();if(!keyboard){keyboard=true;showCursor=true;begin({...cursor});}
    }else if(event.code==='Enter'){
      event.preventDefault();if(keyboard || event.repeat)return;showCursor=true;begin({...cursor});finish();
    }else if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.code)){
      event.preventDefault();showCursor=true;
      const dx=event.code==='ArrowLeft'?-delta:event.code==='ArrowRight'?delta:0;
      const dy=event.code==='ArrowUp'?-delta:event.code==='ArrowDown'?delta:0;
      cursor.x=limit(cursor.x+dx,0,canvas.width);cursor.y=limit(cursor.y+dy,0,canvas.height);
      if(keyboard)move({...cursor});
      else if(tool==='select' && selected>=0)transformSelected(dx,dy);
      else display();
    }else if(event.code==='Escape' && keyboard){event.preventDefault();discardGesture();autosave.changed();display();}
  });
  canvas.addEventListener('keyup',event=>{if(event.code==='Space' && keyboard){event.preventDefault();finish();}});
  canvas.addEventListener('blur',()=>{if(keyboard)finish();showCursor=false;display();});

  for(const [name,shade] of Object.entries(palette)){
    const button=document.createElement('button');button.type='button';button.style.backgroundColor=shade;button.dataset.color=shade;
    button.setAttribute('aria-label',name);button.title=name;find('[data-colors]').append(button);
  }
  dialog.addEventListener('click',event=>{
    const button=(event.target as HTMLElement).closest<HTMLButtonElement>('button');
    if(!button || !canEdit())return;
    if(button.dataset.tool){selectTool(button.dataset.tool as Tool);if(button.closest('[data-more-tools]'))find<HTMLDetailsElement>('[data-more-tools]').open=false;}
    else if(button.dataset.stamp){stamp=button.dataset.stamp as Stamp;selectTool('stamp');find<HTMLDetailsElement>('[data-more-tools]').open=false;}
    else if(button.dataset.color){color=button.dataset.color;find<HTMLInputElement>('[data-custom]').value=color;updateControls();}
    else if(button.dataset.size){size=Number(button.dataset.size);updateControls();}
    else if(button.dataset.idea){
      const idea=invitations[button.dataset.idea];category=idea.category;
      dirty=true;autosave.changed();updateControls();
      for(const other of dialog.querySelectorAll('button[data-idea]'))other.setAttribute('aria-pressed',String(other===button));
    }
  });
  find<HTMLInputElement>('[data-custom]').oninput=event=>{if(canEdit()){color=(event.target as HTMLInputElement).value;updateControls();}};
  paper.onchange=()=>{if(canEdit())commit({...history.sheet,transparent:paper.value==='clear'});};
  for(const action of ['undo','redo'] as const)find('[data-'+action+']').onclick=()=>{
    if(!canEdit())return;discardGesture();selected=-1;history[action]();dirty=true;capacityReached=false;status.textContent='';autosave.changed();refresh();
  };
  const focusMode=find<HTMLButtonElement>('[data-focus]');
  focusMode.onclick=()=>{
    const focused=dialog.classList.toggle('dp-focus');focusMode.setAttribute('aria-pressed',String(focused));
    focusMode.innerHTML=iconMarkup(focused?'edit':'search')+(focused?' Show tools':' More room');
    if(focused)canvas.focus({preventScroll:true});
  };
  const tip=find<HTMLElement>('.dp-help');
  const reader=createReadAloudControl({text:()=>find('[data-hint]').textContent??'',label:'Read tip',canRead:()=>alive()&&!tip.hidden});
  find('[data-reader]').append(reader.element);
  find('[data-dismiss-help]').onclick=()=>{tip.hidden=true;reader.stop();try{localStorage.setItem(helpKey,'seen');}catch{}};
  find('[data-help]').onclick=()=>{tip.hidden=!tip.hidden;if(tip.hidden)reader.stop();};
  find('[data-grow]').onclick=()=>{if(canEdit())transformSelected(0,0,1.2);};
  find('[data-shrink]').onclick=()=>{if(canEdit())transformSelected(0,0,1/1.2);};
  find('[data-next-mark]').onclick=()=>{
    if(!canEdit() || !history.sheet.marks.length)return;
    selected=(selected+1)%history.sheet.marks.length;status.textContent='Selected '+toolNames[history.sheet.marks[selected].tool]+'.';updateControls();canvas.focus();display();
  };
  find('[data-clear]').onclick=()=>{
    if(!canEdit() || !history.sheet.marks.length)return;
    if(confirm('Clear this page? You can undo this.')){discardGesture();selected=-1;commit({...history.sheet,marks:[]});}
  };
  find('[data-save]').onclick=async()=>{
    if(!canEdit() || !history.sheet.marks.length)return;
    if(active || drag)finish();else discardGesture();saving=true;updateControls();
    try{
      if(!await autosave.flush() || !alive())return;
      const keep={token,name:title.value.trim() || 'My drawing',category,sheet:history.sheet,
        ...(source?{sourceId:source.id,sourceSha256:source.sha256}:{})};
      const file=await stageSketchKeep(owner,keep,alive,committed,autosave.revision);
      if(!alive())return;
      const saved=await saveDrawing(owner,keep.name,file,source?.id,alive,category,token);
      if(!alive())return;
      dirty=false;await onSaved(saved);if(alive())dialog.close();
    }catch(error){if(alive())status.textContent=(error as Error).message;}
    finally{saving=false;if(alive())updateControls();}
  };
  async function requestClose(){
    if(saving){showPendingExit();return;}
    if(active || drag)finish();
    saving=true;updateControls();
    const timer=setTimeout(showPendingExit,4000);
    try{if(await autosave.flush() && ownsOpenDraft())dialog.close();}
    finally{clearTimeout(timer);saving=false;if(alive())updateControls();}
  }
  find('[data-exit]').onclick=()=>{void requestClose();};
  dialog.addEventListener('cancel',event=>{event.preventDefault();void requestClose();});
  const beforeProfile=(event:Event)=>{
    if(!checkOwner() || disposed)return;
    if(active || drag)finish();
    if(!autosave.pending() && !saving)return;
    if(event.cancelable)event.preventDefault();
    if(saving){status.textContent='Finishing your save. Then you can switch explorers.';return;}
    void autosave.flush().then(saved=>{if(saved && alive())status.textContent='Saved. You can switch explorers now.';});
  };
  const leaving=(event:BeforeUnloadEvent)=>{
    if(!disposed && checkOwner() && autosave.pending()){void autosave.flush();event.preventDefault();event.returnValue='';}
  };
  const hidden=()=>{if(document.visibilityState==='hidden' && !disposed && checkOwner())void autosave.flush();};
  const onProfile=()=>{if(!checkOwner()){disposed=true;pageCurrent=false;dialog.close();}};
  const onPage=(event:Event)=>{
    pageCurrent=(!originPage || (event as CustomEvent).detail===originPage) && isCurrent();
    if(pageCurrent){refresh();return;}
    if(active || drag)finish();
    void autosave.flush().then(saved=>{
      if(disposed || pageCurrent)return;
      if(saved)dialog.close();else status.textContent='Your drawing is open. Return to My Art to retry saving or download it.';
    });
  };
  window.addEventListener('factory-profile-before-change',beforeProfile);
  window.addEventListener('factory-profile',onProfile);
  window.addEventListener('factory-page',onPage);
  window.addEventListener('beforeunload',leaving);
  window.addEventListener('pagehide',hidden);
  document.addEventListener('visibilitychange',hidden);
  dialog.addEventListener('close',()=>{
    disposed=true;autosave.dispose();cancelAnimationFrame(pendingFrame);discardGesture();touches.clear();resized.disconnect();reader.dispose();
    window.removeEventListener('factory-profile-before-change',beforeProfile);
    window.removeEventListener('factory-profile',onProfile);window.removeEventListener('factory-page',onPage);
    window.removeEventListener('beforeunload',leaving);window.removeEventListener('pagehide',hidden);document.removeEventListener('visibilitychange',hidden);
    dialog.remove();committed.width=checkpointCanvas.width=canvas.width=1;
    if(checkOwner() && pageCurrent && isCurrent() && returnFocus?.isConnected)returnFocus.focus({preventScroll:true});
  },{once:true});
  const needsStamps=history.sheet.marks.some(mark=>mark.tool==='stamp');
  dialog.showModal();
  updateView();updateControls();
  if(!needsStamps)refresh();
  try{await prepareStamps();if(alive()){stampsReady=true;loadingPrevious=false;refresh();}}
  catch{if(alive()){
    if(needsStamps){dialog.close();throw Error('The gem stamps could not open. Try again to edit your saved drawing.');}
    status.textContent='Gem stamps are unavailable. You can still draw.';updateControls();
  }}
  return dialog;
}
