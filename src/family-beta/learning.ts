import {mountMathActivity} from '../learning/activity';
import {mountLanguageActivity} from '../language/activity';
import {unfinishedWriting} from '../language/engine';
import {showPracticeRecovery} from '../learning/workspace/practice-recovery';
import '../brand/icons.css';
import '../learning/early/style.css';
import '../speech/read-aloud.css';
import '../learning/activity.css';
import '../language/activity.css';
export function open(root:HTMLElement,home:()=>void){
 const store=(window as any).FG.store,profile=store.current();
 let activity:{dispose():void}|undefined;
 const start=(subject:string,continueWriting=false)=>{
  activity?.dispose();activity=undefined;
  const options={profile,context:{opportunity:'practice' as const,gameId:subject+'-lab'},onSave:()=>store.save(),onComplete:home,onLeave:home,leaveLabel:'Back to activities',continueWriting};
  try{activity=subject==='math'?mountMathActivity(root,options):mountLanguageActivity(root,options);}
  catch{showPracticeRecovery(root,()=>start(subject,continueWriting),home,'Back to activities');}
 };
 for(const [subject,title] of [['math','Practice math'],['language','Practice English']]){
  const btn=document.createElement('button');btn.textContent=title;root.append(btn);
  btn.onclick=()=>start(subject);
 }
 if(!store.loadError&&unfinishedWriting(profile)){
  const resume=document.createElement('button');resume.type='button';resume.textContent='Continue my writing';resume.onclick=()=>start('language',true);root.append(resume);
 }
 return ()=>activity?.dispose();
}
