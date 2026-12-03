import '../legacy/store.js';
import {installRewardWriteGuard} from '../rewards/write-guard';
import {installArtworkContinuity} from './artwork-continuity';
const FG=(window as any).FG;
const main=document.querySelector<HTMLElement>('#familyTools')!,target=document.querySelector<HTMLElement>('#familyActivity')!;
const caps=JSON.parse(document.documentElement.dataset.capabilities!);
const remote=caps.conversation||caps.generation||caps.remoteSpeech;
const names:Record<string,string>={games:'Mind Your Jems!',learning:'Math and English',coding:'Create & code',problemSolving:'Try an idea',remote:'My creative workshop'};
let dispose:(()=>void)|undefined;
let selection=0;
function home(){
 if(!window.dispatchEvent(new Event('factory-before-navigation',{cancelable:true})))return false;
 selection++;dispose?.();dispose=undefined;target.replaceChildren();main.hidden=false;target.hidden=true;return true;
}
FG.learning={active:false,checkpoint:()=>false};FG.app={page:home};
void installRewardWriteGuard().then(writable=>{
 if(!writable)return;
 installArtworkContinuity({owner:()=>String(FG.store.current()?.id??'')||null});
 const select=document.createElement('select');select.setAttribute('aria-label','Explorer profile');
 for(const p of FG.store.data.profiles){const opt=new Option(p.name,p.id);select.append(opt);}select.value=FG.store.current().id;
 select.onchange=()=>{if(!home()||!FG.store.choose(select.value))select.value=FG.store.current().id;};main.append(select);
 for(const [name,title] of Object.entries(names)){
  if(name==='remote'?!remote:caps[name]!==true)continue;
  const button=document.createElement('button');button.textContent=title;main.append(button);
  button.onclick=async()=>{
   const request=++selection,activity=document.createElement('section');
   main.hidden=true;target.hidden=false;target.replaceChildren(activity);
   try{
    const module=await import(new URL(name+'.js',import.meta.url).href);
    if(request!==selection)return;
    const close=await module.open(activity,home);
    if(request===selection)dispose=close;else close?.();
   }catch{
    if(request!==selection)return;
    home();document.getElementById('familyExitStatus')!.textContent='This activity is unavailable. Your saved work stays here.';button.focus();
   }
  };
 }
 document.getElementById('familyHome')!.onclick=home;
});
