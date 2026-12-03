import {exportArtBundle,validateArtBundle} from './transfer';
import {validateAssembly, type DrawingAssembly} from './model';

export interface MovementCopy {
  owner: string;
  parentId: string | null;
  assembly: DrawingAssembly;
}

/** Every exit waits for the existing write. A slow or rejected write leaves an
 * independent way to take the working design or explicitly leave the editor. */
export function movementExit(dialog:HTMLDialogElement, options:{
  current():boolean;
  saving():boolean;
  flush():Promise<void>;
  copy():MovementCopy;
  message(value:string):void;
}) {
  const recovery=document.createElement('div');
  recovery.dataset.movementRecovery='';
  recovery.hidden=true;
  const button=(label:string)=>{
    const item=document.createElement('button');
    item.type='button';item.className='art-button';item.textContent=label;
    recovery.append(item);return item;
  };
  const retry=button('Try saving again'), download=button('Download my changes'), leave=button('Leave editor');
  dialog.append(recovery);
  const available=()=>dialog.open && options.current();
  let waiting=false;
  const show=(message:string)=>{
    if(!available())return;
    recovery.hidden=false;options.message(message);
  };
  async function close(){
    if(!available())return;
    if(options.saving() || waiting){
      show('Still saving. You can download your changes or leave.');return;
    }
    waiting=true;retry.disabled=true;
    const timer=setTimeout(()=>show('Still saving. You can download your changes or leave.'),4000);
    try {
      await options.flush();
      if(available())dialog.close();
    } catch(error) {
      show((error as Error).message+' Try saving again, download your changes, or leave.');
    } finally {
      clearTimeout(timer);waiting=false;retry.disabled=false;
    }
  }
  retry.onclick=()=>void close();
  leave.onclick=()=>{
    if(available() && confirm('Leave this editor? Download your latest changes first to keep a copy.'))dialog.close();
  };
  download.onclick=async()=>{
    if(!available() || download.disabled)return;
    download.disabled=true;
    try {
      const {owner,assembly,parentId}=options.copy();
      const draft=validateAssembly(assembly);
      const bundle=await exportArtBundle(owner,{drawingIds:[draft.sourceId],rigIds:parentId?[parentId]:[]});
      if(!available())return;
      bundle.drafts=[{sourceId:draft.sourceId,parentId,assembly:draft,updatedAt:new Date().toISOString()}];
      const checked=await validateArtBundle(bundle);
      if(!available())return;
      const url=URL.createObjectURL(new Blob([JSON.stringify(checked)],{type:'application/json'}));
      const link=document.createElement('a');link.href=url;link.download='jems-movement-draft.json';link.click();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
      options.message('Open your downloaded art library in My Art to resume these changes.');
    } catch(error) {
      if(available())options.message('Could not download your changes. '+(error as Error).message);
    } finally {download.disabled=false;}
  };
  dialog.addEventListener('cancel',event=>{event.preventDefault();void close();});
  return {close,show};
}
