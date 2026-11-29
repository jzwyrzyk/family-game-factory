import { PROBLEM_SOLVING_KEY, type ProblemSolvingEpisode } from './model';
import './progress.css';

const node=<K extends keyof HTMLElementTagNameMap>(tag:K,text='',className='')=>{const e=document.createElement(tag);e.textContent=text;e.className=className;return e;};

/** Child practice entry. The shared parent dashboard owns all adult reporting. */
export function installProblemSolvingProgress():void {
  if(document.getElementById('problemSolvingLabProgress'))return;
  const FG=(window as any).FG,host=document.getElementById('page-lab');if(!host)return;
  const panel=node('section','','panel ps-evidence-panel');
  panel.id='problemSolvingLabProgress';panel.hidden=true;host.append(panel);
  function clear(){panel.hidden=true;panel.replaceChildren();}
  function render(){
    clear();const api=FG.problemSolvingEvidence;if(!api)return;
    const title=node('h2','My experiments');title.id=panel.id+'Title';panel.setAttribute('aria-labelledby',title.id);
    panel.append(title);
    const warning=api.warning();
    if(warning){const notice=node('p',warning,'learning-save-warning');notice.setAttribute('role','alert');panel.append(notice);}
    let episodes:ProblemSolvingEpisode[];
    try{episodes=api.list();}catch(error){panel.append(node('p',(error as Error).message,'notice'));panel.hidden=false;return;}
    const practice=episodes.filter(e=>e.kind==='structured-practice'&&(e.status===undefined||e.status==='completed'));
    if(practice.length)panel.append(node('p',`You have ${practice.length} saved ${practice.length===1?'experiment':'experiments'}.`));
    panel.hidden=!warning&&!practice.length;
  }
  function visible(){if(!host!.classList.contains('hidden'))render();else clear();}
  window.addEventListener('factory-page',event=>{if((event as CustomEvent).detail==='lab')render();else clear();});
  window.addEventListener('factory-profile-changing',clear);
  window.addEventListener('factory-profile',()=>{clear();queueMicrotask(visible);});
  window.addEventListener('factory-problem-solving-updated',visible);
  window.addEventListener('storage',event=>{if(event.key===null||event.key.endsWith(PROBLEM_SOLVING_KEY))visible();});
  visible();
}
