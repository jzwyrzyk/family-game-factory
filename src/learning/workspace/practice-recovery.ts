import {setIconLabel} from '../../brand/icons';

export function showPracticeRecovery(target:HTMLElement,retry:()=>void,leave:()=>void,leaveLabel:string){
  const message=document.createElement('p');
  message.setAttribute('role','alert');
  message.textContent='Practice could not open.';
  const again=document.createElement('button');
  again.type='button';
  again.className='jems-action';
  again.dataset.variant='primary';
  setIconLabel(again,'retry','Try practice again');
  again.onclick=retry;
  const back=document.createElement('button');
  back.type='button';
  back.className='jems-action';
  back.dataset.variant='secondary';
  setIconLabel(back,'arrow',leaveLabel,'jems-icon--back');
  back.onclick=leave;
  target.replaceChildren(message,again,back);
  again.focus();
}
