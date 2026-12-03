import {drawing, drawingBlob, saveDrawing, type Drawing} from '../assets/private-drawings';
import {iconMarkup} from '../brand/icons';
import {createReadAloudControl} from '../speech/read-aloud-control';
import {assertRewardSourceWritable} from '../rewards/write-guard';
import {readSketch} from './sketch';
import {applyPictureMask,createPictureTransformBase, parsePictureTransform, renderPictureTransform,
  type PictureTransform, type PictureMaskStroke} from './picture-transform';
import './background-editor.css';

const initial = (paper = false): PictureTransform => ({schema:'jems.picture-transform.v1',
  left:0, top:0, right:0, bottom:0, turns:0, flip:false, paper, smooth:false});
const owned = (owner:string, current:()=>boolean) => current() && String((window as any).FG?.store?.current()?.id) === owner;
const png = (canvas:HTMLCanvasElement) => new Promise<Blob>((resolve,reject) =>
  canvas.toBlob(blob => blob ? resolve(blob) : reject(Error('Your picture could not be saved. Try again.')), 'image/png'));

/** The source has already committed before this optional derivative is made.
 * Native clear sheets and worlds keep their deliberate pixels. Paper cleanup is
 * local, conservative and reversible; it is not general photo segmentation. */
export async function automaticCutout(owner:string, source:Drawing, current:()=>boolean):Promise<Drawing> {
  if (!owned(owner,current) || source.owner !== owner) throw Error('Open your own picture to continue.');
  if (source.category === 'world' || source.pictureTransform || source.mime === 'image/png' && readSketch(source.bytes)?.transparent) return source;
  const bitmap = await createImageBitmap(drawingBlob(source));
  let base:HTMLCanvasElement|undefined, result:HTMLCanvasElement|undefined;
  try {
    if (!owned(owner,current)) return source;
    base = createPictureTransformBase(bitmap,bitmap.width,bitmap.height);
    const context = base.getContext('2d',{willReadFrequently:true})!;
    const before = context.getImageData(0,0,base.width,base.height).data;
    // An existing clear edge is intentional artwork, not paper waiting to be cut.
    let clear = 0, border = 0;
    const edge = (x:number,y:number) => {border++; if (before[(y*base!.width+x)*4+3] < 250) clear++;};
    for (let x=0;x<base.width;x++){edge(x,0);edge(x,base.height-1);}
    for (let y=1;y+1<base.height;y++){edge(0,y);edge(base.width-1,y);}
    if (clear > border*.2) return source;
    result = document.createElement('canvas');
    const recipe = initial(true);
    renderPictureTransform(result,base,recipe);
    const after = result.getContext('2d')!.getImageData(0,0,result.width,result.height).data;
    let removed=0, retained=0;
    for (let i=3;i<after.length;i+=4){if (before[i] && !after[i]) removed++; if (after[i]) retained++;}
    // Blank paper is not a successful character cutout.
    if (!removed || retained < 4 || !owned(owner,current)) return source;
    const blob = await png(result);
    if (!owned(owner,current)) return source;
    return await saveDrawing(owner,source.name,blob,source.id,()=>owned(owner,current),
      source.category,undefined,undefined,recipe);
  } finally {bitmap.close(); if(base)base.width=base.height=1;if(result)result.width=result.height=1;}
}

/** Optional corrections share the exact recipe/replay/backup authority with
 * Picture tools. The only editable data is alpha; original color never changes. */
export async function editBackground(owner:string, source:Drawing, onSaved:(item:Drawing)=>Promise<void>|void,
  current:()=>boolean=()=>true):Promise<HTMLDialogElement|undefined> {
  const valid=()=>owned(owner,current);
  if (!valid() || source.owner!==owner) throw Error('Open your own picture to continue.');
  const parent=source.pictureTransform && source.sourceId ? await drawing(owner,source.sourceId) : source;
  if (source.pictureTransform && parent.sha256!==source.sourceSha256) throw Error('Restore the original picture before changing its background.');
  if (!valid()) return;
  const bitmap=await createImageBitmap(drawingBlob(parent));
  if (!valid()){bitmap.close();return;}
  const base=createPictureTransformBase(bitmap,bitmap.width,bitmap.height);bitmap.close();
  const opener=document.activeElement instanceof HTMLElement?document.activeElement:null;
  const dialog=document.createElement('dialog');dialog.className='art-background';
  dialog.setAttribute('aria-labelledby','artBackgroundTitle');
  dialog.innerHTML=`<header><h2 id="artBackgroundTitle">Fix the background</h2><button type="button" data-close>${iconMarkup('close')} Back</button></header>
    <p class="art-bg-hint">Remove a little. Bring it back with Restore.</p>
    <div class="art-bg-work"><div class="art-bg-viewport art-checker"><canvas data-background-canvas tabindex="0" aria-label="Background. Tap or draw to remove or restore pixels. Use plus and minus to zoom."></canvas></div>
    <aside><div class="art-bg-row"><button type="button" data-remove aria-pressed="true">${iconMarkup('edit')} Remove</button><button type="button" data-restore aria-pressed="false">${iconMarkup('undo')} Restore</button></div>
    <div class="art-bg-sizes" role="group" aria-label="Brush size">${[.012,.028,.055].map((size,index)=>`<button type="button" data-size="${size}" aria-label="${['Small','Medium','Large'][index]}" aria-pressed="${index===1}"><i style="width:${[8,16,26][index]}px;height:${[8,16,26][index]}px" aria-hidden="true"></i></button>`).join('')}</div>
    <div class="art-bg-row"><button type="button" data-undo>${iconMarkup('undo')} Undo</button><button type="button" data-redo>${iconMarkup('retry')} Redo</button></div>
    <div class="art-bg-row" aria-label="Zoom"><button type="button" data-zoom-out aria-label="Zoom out">−</button><button type="button" data-zoom-in aria-label="Zoom in">+</button><button type="button" data-fit>Fit</button></div>
    <label><input type="checkbox" data-paper> Remove paper automatically</label><div data-reader></div></aside></div>
    <footer><p data-status role="status" aria-live="polite"></p><button type="button" data-save>${iconMarkup('save')} Save</button></footer>`;
  const q=<T extends HTMLElement=HTMLElement>(selector:string)=>dialog.querySelector<T>(selector)!;
  const canvas=q<HTMLCanvasElement>('[data-background-canvas]'),viewport=q('.art-bg-viewport'),status=q('[data-status]');
  let edit=parsePictureTransform(source.pictureTransform??initial()),undo:PictureTransform[]=[],redo:PictureTransform[]=[];
  let action:PictureMaskStroke['action']='exclude',radius=.028,busy=false,closed=false,saved:Drawing|undefined;
  let pointer:number|null=null,before:PictureTransform|undefined,stroke:PictureMaskStroke|undefined,frame=0;
  const pointers=new Map<number,{x:number;y:number}>();
  let gesture=false,pinch:{distance:number;x:number;y:number;scale:number;ox:number;oy:number}|undefined;
  let scale=1,offsetX=0,offsetY=0;
  let committedPixels:ImageData|undefined,previewPixels:ImageData|undefined,originalAlpha:Uint8Array|undefined;
  const active=()=>!closed && dialog.open && valid();
  const canEdit=()=>active()&&!busy&&!saved;
  const reader=createReadAloudControl({text:()=>q('.art-bg-hint').textContent||'',canRead:active,buttonClass:'art-bg-read'});
  q('[data-reader]').append(reader.element);
  function layout(){
    const box=viewport.getBoundingClientRect(),fit=Math.min((box.width-8)/canvas.width,(box.height-8)/canvas.height);
    const width=Math.max(1,canvas.width*fit),height=Math.max(1,canvas.height*fit);
    const maxX=Math.max(0,(width*scale-box.width)/2),maxY=Math.max(0,(height*scale-box.height)/2);
    offsetX=Math.max(-maxX,Math.min(maxX,offsetX));offsetY=Math.max(-maxY,Math.min(maxY,offsetY));
    canvas.style.width=width+'px';canvas.style.height=height+'px';
    canvas.style.transform=`translate(calc(-50% + ${offsetX}px),calc(-50% + ${offsetY}px)) scale(${scale})`;
  }
  function render(){
    frame=0;
    if(!committedPixels){
      const unchanged=document.createElement('canvas');
      renderPictureTransform(unchanged,base,{...edit,paper:false,smooth:false,mask:[]});
      const original=unchanged.getContext('2d')!.getImageData(0,0,unchanged.width,unchanged.height);
      originalAlpha=Uint8Array.from({length:original.width*original.height},(_,i)=>original.data[i*4+3]);
      renderPictureTransform(canvas,base,edit);
      const current=canvas.getContext('2d')!.getImageData(0,0,canvas.width,canvas.height);
      // Retain hidden RGB in memory so Restore never paints black where the
      // preview canvas has already discarded fully transparent source pixels.
      for(let i=0;i<current.data.length;i+=4){current.data[i]=original.data[i];current.data[i+1]=original.data[i+1];current.data[i+2]=original.data[i+2];}
      committedPixels=current;unchanged.width=unchanged.height=1;
    }
    if(pointer!==null&&stroke){
      previewPixels=new ImageData(new Uint8ClampedArray(committedPixels.data),committedPixels.width,committedPixels.height);
      const displayStroke={...stroke,points:stroke.points.map(point=>{
        const x=edit.flip?1-point.x:point.x,y=point.y;
        return [{x,y},{x:1-y,y:x},{x:1-x,y:1-y},{x:y,y:1-x}][edit.turns];
      })};
      applyPictureMask(previewPixels,originalAlpha!,[displayStroke]);
      canvas.getContext('2d')!.putImageData(previewPixels,0,0);
    }else{previewPixels=undefined;canvas.getContext('2d')!.putImageData(committedPixels,0,0);}
    layout();
    q<HTMLButtonElement>('[data-undo]').disabled=busy||!undo.length;
    q<HTMLButtonElement>('[data-redo]').disabled=busy||!redo.length;
    q<HTMLButtonElement>('[data-save]').disabled=busy||!!saved;
    q<HTMLButtonElement>('[data-remove]').setAttribute('aria-pressed',String(action==='exclude'));
    q<HTMLButtonElement>('[data-restore]').setAttribute('aria-pressed',String(action==='include'));
    q<HTMLInputElement>('[data-paper]').checked=edit.paper;
  }
  const schedule=()=>{if(!frame)frame=requestAnimationFrame(render);};
  function remember(prior:PictureTransform){undo.push(prior);if(undo.length>48)undo.shift();redo=[];render();}
  function cancelStroke(){if(before)edit=before;pointer=null;before=undefined;stroke=undefined;previewPixels=undefined;schedule();}
  function point(event:PointerEvent){
    const box=canvas.getBoundingClientRect(),u=Math.max(0,Math.min(1,(event.clientX-box.left)/box.width)),v=Math.max(0,Math.min(1,(event.clientY-box.top)/box.height));
    const rotated=[{x:u,y:v},{x:v,y:1-u},{x:1-u,y:1-v},{x:1-v,y:u}][edit.turns];
    return {x:edit.flip?1-rotated.x:rotated.x,y:rotated.y};
  }
  function sample(event:PointerEvent){
    if(!stroke||pointer!==event.pointerId)return;
    const p=point(event),last=stroke.points.at(-1)!;
    if(Math.hypot((p.x-last.x)*canvas.width,(p.y-last.y)*canvas.height)<2)return;
    if(stroke.points.length>=128){stroke.points=stroke.points.filter((_,index)=>index%2===0);}
    stroke.points.push(p);schedule();
  }
  function anchorPinch(){
    const [a,b]=[...pointers.values()];
    pinch=a&&b?{distance:Math.max(1,Math.hypot(b.x-a.x,b.y-a.y)),x:(a.x+b.x)/2,y:(a.y+b.y)/2,scale,ox:offsetX,oy:offsetY}:undefined;
  }
  viewport.onpointerdown=event=>{
    if(!canEdit()||event.button!==0)return;event.preventDefault();
    pointers.set(event.pointerId,{x:event.clientX,y:event.clientY});viewport.setPointerCapture(event.pointerId);
    if(pointers.size>1){cancelStroke();gesture=true;anchorPinch();return;}
    if(gesture)return;
    const bounds=canvas.getBoundingClientRect();
    if(event.clientX<bounds.left||event.clientX>bounds.right||event.clientY<bounds.top||event.clientY>bounds.bottom)return;
    if((edit.mask?.length??0)>=256 || (edit.mask??[]).reduce((n,s)=>n+s.points.length,0)>=8064){status.textContent='Your background edits are safe. Save this version, or Undo a brushstroke to change it.';return;}
    before=structuredClone(edit);pointer=event.pointerId;
    stroke={action,radius,points:[point(event)]};edit={...edit,mask:[...(edit.mask??[]),stroke]};schedule();
  };
  viewport.onpointermove=event=>{
    if(!pointers.has(event.pointerId)||!canEdit())return;
    pointers.set(event.pointerId,{x:event.clientX,y:event.clientY});
    if(gesture && pinch && pointers.size>=2){const [a,b]=[...pointers.values()];
      scale=Math.max(1,Math.min(4,pinch.scale*Math.hypot(b.x-a.x,b.y-a.y)/pinch.distance));
      offsetX=pinch.ox+(a.x+b.x)/2-pinch.x;offsetY=pinch.oy+(a.y+b.y)/2-pinch.y;layout();return;}
    sample(event);
  };
  function finish(event:PointerEvent,cancel=false){
    if(!pointers.has(event.pointerId))return;
    if(pointer===event.pointerId){
      if(cancel||!canEdit())cancelStroke();
      else{sample(event);render();if(previewPixels)committedPixels=previewPixels;const prior=before!;pointer=null;before=undefined;stroke=undefined;remember(prior);}
    }
    pointers.delete(event.pointerId);
    if(!pointers.size){gesture=false;pinch=undefined;}
    else if(gesture)anchorPinch();
    if(viewport.hasPointerCapture(event.pointerId))viewport.releasePointerCapture(event.pointerId);
  }
  viewport.onpointerup=event=>finish(event);
  viewport.onpointercancel=event=>finish(event,true);
  viewport.onlostpointercapture=event=>finish(event,true);
  q('[data-remove]').onclick=()=>{if(canEdit()){action='exclude';render();}};
  q('[data-restore]').onclick=()=>{if(canEdit()){action='include';render();}};
  for(const button of dialog.querySelectorAll<HTMLButtonElement>('[data-size]'))button.onclick=()=>{
    if(!canEdit())return;radius=Number(button.dataset.size);
    for(const other of dialog.querySelectorAll('[data-size]'))other.setAttribute('aria-pressed',String(other===button));
  };
  q<HTMLInputElement>('[data-paper]').onchange=()=>{if(!canEdit())return;cancelStroke();const prior=structuredClone(edit);edit.paper=q<HTMLInputElement>('[data-paper]').checked;committedPixels=undefined;remember(prior);};
  q('[data-undo]').onclick=()=>{if(!canEdit()||!undo.length)return;cancelStroke();redo.push(structuredClone(edit));edit=undo.pop()!;committedPixels=undefined;render();};
  q('[data-redo]').onclick=()=>{if(!canEdit()||!redo.length)return;cancelStroke();undo.push(structuredClone(edit));edit=redo.pop()!;committedPixels=undefined;render();};
  q('[data-zoom-in]').onclick=()=>{scale=Math.min(4,scale*1.5);layout();};
  q('[data-zoom-out]').onclick=()=>{scale=Math.max(1,scale/1.5);layout();};
  q('[data-fit]').onclick=()=>{scale=1;offsetX=offsetY=0;layout();};
  const close=()=>{if(busy){
    if(confirm('Leave while your picture is saving? Check My Art before saving again.'))dialog.close();
    return;
  }if(!saved&&undo.length&&!confirm('Leave these background edits? Your saved picture is safe.'))return;dialog.close();};
  q('[data-close]').onclick=close;dialog.oncancel=event=>{event.preventDefault();close();};
  q('[data-save]').onclick=async()=>{
    if(!canEdit()||pointer!==null||gesture)return;
    busy=true;status.textContent='Saving…';render();
    try{
      assertRewardSourceWritable();const recipe=parsePictureTransform(edit),blob=await png(canvas);
      if(!active())return;
      saved=await saveDrawing(owner,source.name,blob,parent.id,active,source.category,undefined,undefined,recipe);
      if(active()){await onSaved(saved);dialog.close();}
    }catch(error){if(active())status.textContent=saved?'Your picture is saved. Close and reopen My Art to see it.':(error as Error).message;}
    finally{busy=false;if(active())render();}
  };
  const depart=()=>{if(!valid())dialog.close();};
  window.addEventListener('factory-profile',depart);window.addEventListener('factory-page',depart);
  const resize=new ResizeObserver(layout);resize.observe(viewport);
  dialog.addEventListener('close',()=>{
    closed=true;cancelAnimationFrame(frame);resize.disconnect();reader.dispose();
    window.removeEventListener('factory-profile',depart);window.removeEventListener('factory-page',depart);
    base.width=base.height=canvas.width=canvas.height=1;committedPixels=previewPixels=undefined;originalAlpha=undefined;dialog.remove();if(valid()&&opener?.isConnected)opener.focus({preventScroll:true});
  },{once:true});
  document.body.append(dialog);dialog.showModal();render();return dialog;
}
