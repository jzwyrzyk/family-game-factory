import assert from 'node:assert/strict';
import {installStudioPrivateSpeech} from '../src/studio/private-speech';
import {createFriendlyNarrator,stopReadAloud} from '../src/speech/friendly-narrator';

class Button {
 hidden=false;textContent='';onclick:(()=>void)|null=null;attrs:Record<string,string>={};
 setAttribute(k:string,v:string){this.attrs[k]=v;}
}
class Status {textContent='';}
let mediaStarts=0,trackStops=0,captureAllowed=true,availability=true,scope='player:game-one';
let learning=false,privateUploads=0,drafts:string[]=[];
let resolveTranscript:((text:string)=>void)|undefined;
let permission:Promise<typeof stream>|null=null;
const playbackAtCapture:boolean[]=[];
const audio=new Uint8Array(150);audio.set([0x1a,0x45,0xdf,0xa3],0);
const saved=new Map<string,PropertyDescriptor|undefined>();
for(const key of ['window','navigator','document','SpeechSynthesisUtterance'])saved.set(key,Object.getOwnPropertyDescriptor(globalThis,key));
const windowEvents=new Map<string,()=>void>(),documentEvents=new Map<string,()=>void>();
class FakeRecorder {
 state='inactive';mimeType='audio/webm;codecs=opus';ondataavailable:((event:{data:Blob})=>void)|null=null;
 onstop:(()=>void)|null=null;onerror:(()=>void)|null=null;
 static isTypeSupported(type:string){return type==='audio/webm;codecs=opus';}
 constructor(_stream:MediaStream,options:{mimeType:string}){assert.equal(options.mimeType,this.mimeType);}
 start(){playbackAtCapture.push(!!(window as any).speechSynthesis?.speaking);mediaStarts++;this.state='recording';}
 stop(){this.state='inactive';this.ondataavailable?.({data:new Blob([audio],{type:this.mimeType})});this.onstop?.();}
}
const stream={getTracks:()=>[{stop(){trackStops++;}}]};
Object.defineProperty(globalThis,'window',{configurable:true,value:{
 MediaRecorder:FakeRecorder,addEventListener:(name:string,cb:()=>void)=>windowEvents.set(name,cb),
 removeEventListener:(name:string,cb:()=>void)=>{if(windowEvents.get(name)===cb)windowEvents.delete(name);}
}});
Object.defineProperty(globalThis,'navigator',{configurable:true,value:{
 mediaDevices:{getUserMedia:async()=>{if(!captureAllowed)throw Error('PERMISSION_DENIED');return permission??stream;}}
}});
Object.defineProperty(globalThis,'document',{configurable:true,value:{
 hidden:false,addEventListener:(name:string,cb:()=>void)=>documentEvents.set(name,cb),
 removeEventListener:(name:string,cb:()=>void)=>{if(documentEvents.get(name)===cb)documentEvents.delete(name);}
}});
const tick=()=>new Promise<void>(resolve=>setImmediate(resolve));
let count=0;async function test(name:string,fn:()=>Promise<void>){
 await fn();count++;console.log('PASS '+name);
}
async function main(){
 const button=new Button(),status=new Status();
 const speech=installStudioPrivateSpeech({
  button:button as unknown as HTMLButtonElement,status:status as unknown as HTMLElement,
  scope:()=>scope,canListen:()=>!learning,
  available:async()=>availability,
  transcribe:async(blob,signal)=>{
   privateUploads++;assert.equal(blob.type,'audio/webm;codecs=opus');
   assert.ok(blob.size>=100&&blob.size<=320000);
   return new Promise<string>((resolve,reject)=>{
    resolveTranscript=resolve;signal.addEventListener('abort',()=>reject(Error('ABORTED')),{once:true});
   });
  },
  onTranscript:async text=>{drafts.push(text);},
  onRecordingStart:()=>{}
 });
 await test('opt-in private mic starts hidden and only appears after approved status',async()=>{
  assert.equal(button.hidden,true);
  await speech.refresh();assert.equal(button.hidden,false);
  assert.equal(button.attrs['aria-pressed'],'false');
 });
 await test('guardian revocation after status display denies microphone at the moment of tap',async()=>{
  availability=false;
  button.onclick?.();await tick();
  assert.equal(mediaStarts,0,'no audio capture after live permission withdrawal');
  assert.equal(privateUploads,0);
  assert.equal(button.hidden,true);
  availability=true;await speech.refresh();assert.equal(button.hidden,false);
 });
 await test('explicit tap records one thought; transcription enters editable draft only',async()=>{
  button.onclick?.();await tick();
  assert.equal(mediaStarts,1);assert.equal(button.attrs['aria-pressed'],'true');
  assert.match(status.textContent,/recording/i);
  button.onclick?.();await tick();assert.equal(trackStops,1);
  assert.equal(privateUploads,1);
  resolveTranscript?.('The dragon sneezes spaghetti!');await tick();
  assert.deepEqual(drafts,['The dragon sneezes spaghetti!']);
  assert.match(status.textContent,/Send to jems/);
 });
 await test('profile switch aborts request and prevents late child transcript',async()=>{
  button.onclick?.();await tick();button.onclick?.();await tick();
  assert.equal(privateUploads,2);
  scope='other-player:game-two';speech.cancel();
  resolveTranscript?.('Private words from another child');await tick();
  assert.equal(drafts.length,1);
 });
 await test('active learning guard blocks audio and the private mic cannot open again',async()=>{
  learning=true;await speech.refresh();assert.equal(button.hidden,true);
  button.onclick?.();await tick();assert.equal(mediaStarts,2);
  learning=false;scope='player:game-one';availability=false;
  await speech.refresh();assert.equal(button.hidden,true);
  button.onclick?.();await tick();assert.equal(mediaStarts,2);
 });
 await test('permission denial cannot send audio or leave a microphone open',async()=>{
  availability=true;captureAllowed=false;await speech.refresh();
  button.onclick?.();await tick();
  assert.equal(mediaStarts,2);assert.equal(privateUploads,2);
  assert.match(status.textContent,/permission/);
  captureAllowed=true;
 });
 await test('pagehide and background tab release active private recording',async()=>{
  await speech.refresh();button.onclick?.();await tick();
  assert.equal(mediaStarts,3);windowEvents.get('pagehide')?.();
  assert.equal(button.attrs['aria-pressed'],'false');
  assert.ok(trackStops>=3);
  await speech.refresh();button.onclick?.();await tick();
  (globalThis as any).document.hidden=true;documentEvents.get('visibilitychange')?.();
  assert.equal(button.attrs['aria-pressed'],'false');
  assert.ok(trackStops>=4);
 });
 await test('explicit cancel while private transcription is pending prevents a late draft',async()=>{
  (globalThis as any).document.hidden=false;
  scope='player:game-one';availability=true;captureAllowed=true;
  await speech.refresh();
  button.onclick?.();await tick();button.onclick?.();await tick();
  assert.equal(privateUploads,3);
  assert.match(button.textContent,/Cancel transcription/);
  button.onclick?.();await tick();
  resolveTranscript?.('Late text after explicit Cancel');await tick();
  assert.equal(drafts.length,1,'late canceled speech must not change the draft');
 });
 await test('private capture stops saved-message reading before and after a delayed microphone permission',async()=>{
  class Utterance {
   onstart:(()=>void)|null=null;onend:(()=>void)|null=null;onerror:(()=>void)|null=null;
   constructor(public text:string){}
  }
  class Synth extends EventTarget {
   speaking=false;spoken:Utterance[]=[];
   getVoices(){return [{name:'Samantha (Enhanced)',voiceURI:'Samantha',lang:'en-US',localService:true}];}
   speak(utterance:Utterance){this.spoken.push(utterance);this.speaking=true;utterance.onstart?.();}
   cancel(){this.speaking=false;}
  }
  const synth=new Synth();(window as any).speechSynthesis=synth;
  Object.defineProperty(globalThis,'SpeechSynthesisUtterance',{configurable:true,value:Utterance});
  let allow!:(value:typeof stream)=>void;
  permission=new Promise(resolve=>{allow=resolve;});
  const savedMessage=createFriendlyNarrator(()=>true),laterMessage=createFriendlyNarrator(()=>true);
  const beforeStarts=mediaStarts,beforeUploads=privateUploads;
  try{
   await speech.refresh();
   savedMessage.speak('A saved helper reply.');
   assert.equal(savedMessage.active,true);assert.equal(synth.speaking,true);
   button.onclick?.();await tick();
   assert.equal(savedMessage.active,false,'the independent saved-message reader stops before requesting permission');
   assert.equal(synth.speaking,false);assert.equal(mediaStarts,beforeStarts,'permission is still pending');
   laterMessage.speak('Another reply while permission is pending.');
   assert.equal(laterMessage.active,true);assert.equal(synth.speaking,true);
   allow(stream);await tick();
   assert.equal(mediaStarts,beforeStarts+1,'one explicit tap starts one recorder');
   assert.equal(playbackAtCapture.at(-1),false,'the recorder starts only after all read-aloud audio stops');
   assert.equal(laterMessage.active,false);assert.equal(synth.speaking,false);
   speech.cancel();await tick();
   assert.equal(privateUploads,beforeUploads,'cancelling the recording cannot upload or send a message');
   // A stale permission result must release its stream without interrupting a
   // new profile's separate reading or starting the former profile's recorder.
   permission=new Promise(resolve=>{allow=resolve;});
   await speech.refresh();button.onclick?.();await tick();
   assert.equal(button.textContent,'Cancel microphone','permission waiting has a visible cancel action');
   assert.equal(speech.active(),true,'a pending capture owns the microphone control');
   button.onclick?.();scope='other-player:game-two';
   laterMessage.speak('The other player chose this reading.');
   const stopsBefore=trackStops;
   allow(stream);await tick();
   assert.equal(mediaStarts,beforeStarts+1,'stale permission cannot start another recorder');
   assert.equal(trackStops,stopsBefore+1,'the stale permission stream is released');
   assert.equal(laterMessage.active,true,'stale capture cannot cancel the new profile reading');
   assert.equal(synth.speaking,true);
  }finally{permission=null;scope='player:game-one';speech.cancel();stopReadAloud();delete (window as any).speechSynthesis;}
 });
 await test('changing the active learner before the recorder stops discards its captured audio',async()=>{
  const priorUploads=privateUploads,priorStops=trackStops;
  await speech.refresh();button.onclick?.();await tick();
  assert.equal(button.attrs['aria-pressed'],'true');
  scope='other-player:game-two';
  button.onclick?.();await tick();
  assert.equal(privateUploads,priorUploads);
  assert.equal(trackStops,priorStops+1);
  assert.equal(speech.active(),false);
  assert.match(status.textContent,/recording was discarded/);
 });
 await test('unmounting a family microphone releases its page listeners and discards further status probes',async()=>{
  const field=new Button();let probes=0;
  const mounted=installStudioPrivateSpeech({button:field as unknown as HTMLButtonElement,status:status as unknown as HTMLElement,
   scope:()=>scope,canListen:()=>true,available:async()=>{probes++;return true;},
   transcribe:async()=>{throw Error('No recording expected');},onTranscript:()=>{}});
  await mounted.refresh();assert.equal(probes,1);
  mounted.dispose();await mounted.refresh();
  assert.equal(probes,1);assert.equal(field.onclick,null);
  assert.equal(windowEvents.has('pagehide'),false);assert.equal(documentEvents.has('visibilitychange'),false);
 });
 assert.equal(drafts.length,1,'no cross-child audio transcript; no automatic chat turn or build');
 console.log(count+' private voice interaction tests passed; no live microphone or cloud STT was used.');
}
main().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>{
 stopReadAloud();
 for(const [key,descriptor]of saved){if(descriptor)Object.defineProperty(globalThis,key,descriptor);else delete (globalThis as any)[key];}
});
