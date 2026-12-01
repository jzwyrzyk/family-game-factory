import {discardSketchDraft, listSketchDrafts, readSketchDraft, verifySketchDraft, verifyCrayonDraft, type SketchDraft} from './sketch-drafts';
import {iconMarkup} from '../brand/icons';
import type {PaperRenderMode,Sheet} from './workspace-engine';
import type {CrayonSource} from './crayon-source';

export type ChosenSketchDraft = {draft:SketchDraft;sheet:Sheet;renderMode:PaperRenderMode} | {draft:SketchDraft;crayons:CrayonSource};

export function downloadSketch(bytes: ArrayBuffer | Blob, name: string) {
  const url=URL.createObjectURL(bytes instanceof Blob ? bytes : new Blob([bytes],{type:'image/png'}));
  const link=document.createElement('a');link.href=url;
  link.download=(name.trim() || 'My unfinished drawing').replace(/[\\/<>:"|?*\u0000-\u001f]/g,'_')+'.png';
  link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}

/** Drafts remain separate from the kept art shelf, rewards and game selections. */
export async function chooseSketchDraft(owner:string, current:()=>boolean, options:{sourceId?:string;draftId?:string;sourceKind?:'sheet'|'crayon'} = {}):Promise<'new'|'close'|ChosenSketchDraft> {
  const relevant=(draft:SketchDraft)=>(!options.sourceKind || (draft.sourceKind ?? 'sheet')===options.sourceKind) &&
    (options.draftId ? draft.id===options.draftId : !options.sourceId || draft.sourceId===options.sourceId);
  let drafts=(await listSketchDrafts(owner)).filter(relevant);
  if (!current()) return 'close';
  if (!drafts.length) return 'new';
  const dialog=document.createElement('dialog');dialog.className='drawing-lab dp-recovery dp-draft-picker';
  dialog.setAttribute('aria-labelledby','draftRecoveryHeading');
  dialog.innerHTML=`<h2 id="draftRecoveryHeading">Finish your drawing?</h2><p>Your unfinished pages are saved on this device.</p>
    <section data-draft-list aria-label="Unfinished drawings"></section><p data-draft-error role="alert"></p>
    <div><button type="button" data-new>Start a new ${options.sourceId?'version':'drawing'}</button><button type="button" data-close>Close</button></div>`;
  const urls:string[]=[];let busy=false, closed=false;
  const allowed=()=>!closed && current();
  const message=dialog.querySelector<HTMLElement>('[data-draft-error]')!;
  const release=()=>{for (const url of urls) URL.revokeObjectURL(url);urls.length=0;};
  let selected:'new'|'close'|ChosenSketchDraft='close';
  function render() {
    release();const list=dialog.querySelector('[data-draft-list]')!;list.replaceChildren();
    for (const draft of drafts) {
      const row=document.createElement('article');row.className='dp-draft-card';
      const image=document.createElement('img');image.alt='';image.loading='lazy';image.src=URL.createObjectURL(new Blob([draft.bytes],{type:'image/png'}));urls.push(image.src);
      const title=document.createElement('h3');title.textContent=draft.name || 'My drawing';
      const actions=document.createElement('div');
      const button=(text:string,action:()=>Promise<void>)=>{const item=document.createElement('button');item.type='button';item.textContent=text;item.onclick=()=>{
        if (busy || !allowed()) return;busy=true;item.disabled=true;message.textContent='';
        void action().catch(error=>{if(allowed())message.textContent=(error as Error).message;}).finally(()=>{busy=false;item.disabled=false;});
      };actions.append(item);return item;};
      const open=button('Open my drawing',async()=>{
        const checked=draft.sourceKind==='crayon'?await verifyCrayonDraft(owner,draft.id):await verifySketchDraft(owner,draft.id);
        if (allowed()) {selected=checked;dialog.close();}
      });open.dataset.resume='';open.setAttribute('aria-label',drafts.length===1?'Open my drawing':'Open '+(draft.name || 'my drawing'));
      button('Download drawing',async()=>{
        const exact=await readSketchDraft(owner,draft.id);
        if (allowed() && exact) downloadSketch(exact.bytes,exact.name);
      }).innerHTML=iconMarkup('download')+' Download drawing';
      button('Discard',async()=>{
        if (!confirm('Discard this unfinished drawing? Your kept pictures stay in My Art.')) return;
        await discardSketchDraft(owner,draft.id,draft.revision,allowed);
        if (!allowed()) return;
        drafts=(await listSketchDrafts(owner)).filter(relevant);
        if (!allowed()) return;
        if (drafts.length) render(); else {selected='new';dialog.close();}
      });
      row.append(image,title,actions);list.append(row);
    }
  }
  document.body.append(dialog);render();
  return new Promise(resolve=>{
    const changed=()=>{if (!current()) dialog.close();};
    window.addEventListener('factory-profile',changed);window.addEventListener('factory-page',changed);
    dialog.querySelector<HTMLButtonElement>('[data-new]')!.onclick=()=>{if(!busy){selected='new';dialog.close();}};
    dialog.querySelector<HTMLButtonElement>('[data-close]')!.onclick=()=>dialog.close();
    dialog.addEventListener('close',()=>{
      closed=true;
      window.removeEventListener('factory-profile',changed);window.removeEventListener('factory-page',changed);
      release();dialog.remove();resolve(current()?selected:'close');
    },{once:true});
    dialog.showModal();
  });
}
