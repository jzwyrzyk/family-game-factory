/**
 * Explicit tap-to-talk for a child-directed Studio.
 *
 * IMPORTANT: Some browser SpeechRecognition implementations upload audio to a
 * platform service. This adapter deliberately refuses those implementations:
 * it requires both an on-device availability check and processLocally=true.
 * No MediaRecorder, remote STT endpoint, raw audio, or persistent microphone
 * state is used. System-keyboard dictation remains a separate OS choice.
 * Recognition creates an editable draft ONLY; the child explicitly sends it.
 */
import {createFriendlyNarrator,stopReadAloud} from '../speech/friendly-narrator';
type VoiceAvailability = 'available' | 'downloadable' | 'downloading' | 'unavailable';
interface RecognitionResult {isFinal:boolean;[index:number]:{transcript:string}}
interface RecognitionLike {
  lang:string;continuous:boolean;interimResults:boolean;processLocally?:boolean;
  onresult:((event:{results:ArrayLike<RecognitionResult>})=>void)|null;
  onerror:((event:{error:string})=>void)|null;
  onend:(()=>void)|null;
  start():void;stop():void;abort():void;
}
interface RecognitionCtor {
  new():RecognitionLike;
  available?(options:{langs:string[];processLocally:true;quality:'dictation'}):Promise<VoiceAvailability>;
  install?(options:{langs:string[];processLocally:true;quality:'dictation'}):Promise<boolean>;
}
export interface StudioVoiceOptions {
  microphone:HTMLButtonElement;installPack:HTMLButtonElement;hearReply:HTMLButtonElement;
  status:HTMLElement;scope:()=>string;canListen:()=>boolean;
  onTranscript:(text:string)=>void|Promise<void>;
  /** The host owns visual branding; the voice adapter supplies truthful labels. */
  renderMicrophone?:(state:'idle'|'recording'|'finishing',label:string)=>void;
  renderReading?:(active:boolean,waiting?:boolean)=>void;
}
export function installStudioVoice(ui:StudioVoiceOptions){
 let recognition:RecognitionLike|null=null;
 let generation=0,finalWords='',listening=false,failed=false,finishing=false;
 let spokenReply='',replyScope='';
 let readingScope='';
 const narrator=createFriendlyNarrator(()=>readingScope===ui.scope()&&ui.canListen()&&!listening);
 const getCtor=():RecognitionCtor|undefined=>(window as any).SpeechRecognition||(window as any).webkitSpeechRecognition;
 const announce=(message:string)=>{ui.status.textContent=message;};
 const readingButton=(active:boolean,waiting=false)=>{
  ui.hearReply.setAttribute('aria-pressed',String(active));
  if(ui.renderReading)ui.renderReading(active,waiting);else ui.hearReply.textContent=waiting?'Play reading':active?'Stop reading':'Hear reply';
 };
 const buttons=()=>{
  const state=listening?(finishing?'finishing':'recording'):'idle';
  const label=state==='idle'?'Speak':state==='recording'?'Finish speaking':'Cancel transcription';
  if(ui.renderMicrophone)ui.renderMicrophone(state,label);else ui.microphone.textContent=label;
  // A stalled browser speech session must still have an accessible cancel action.
  ui.microphone.disabled=false;
  ui.microphone.setAttribute('aria-pressed',String(listening));
  ui.installPack.hidden=true;
 };
 // Prefer full-thought dictation over the API's short-command default.
 const voiceOptions={langs:['en-US'],processLocally:true as const,quality:'dictation' as const};
 function cancel(){
  generation++;finalWords='';spokenReply='';replyScope='';ui.hearReply.disabled=true;failed=true;finishing=false;
  const active=recognition;recognition=null;listening=false;buttons();announce('Microphone off.');
  try{active?.abort();}catch{/* The browser may already have stopped. */}
  narrator.cancel();
 }
 async function listen(){
  if(recognition){
   if(finishing){cancel();announce('Transcription canceled. Your existing draft is unchanged.');return;}
   finishing=true;buttons();announce('Finishing speech…');
   try{recognition.stop();}catch{cancel();announce('Could not finish transcription. Please try again or type.');}
   return;
  }
  if(!ui.canListen()){announce('Finish your current activity before talking.');return;}
  // Avoid the coach's last spoken response being recognized as a new child turn.
  stopReadAloud();
  const Ctor=getCtor(),scope=ui.scope(),seq=++generation;
  if(!Ctor||typeof Ctor.available!=='function'){
   announce('Private on-device speech is not supported here. Tap the text box and use your device keyboard microphone, or type.');return;
  }
  announce('Checking for private on-device speech…');
  let availability:VoiceAvailability;
  try{availability=await Ctor.available(voiceOptions);}
  catch{announce('Could not check private speech support. You can use keyboard dictation or type.');return;}
  if(seq!==generation||scope!==ui.scope())return;
  // A learning activity or navigation may begin during the asynchronous check.
  // Never open a microphone after Studio loses its explicit permission to listen.
  if(!ui.canListen()){announce('Finish your current activity before talking.');return;}
  if(availability==='downloadable'){
   ui.installPack.hidden=false;announce('An on-device English speech pack is available. Choose Install voice pack, then tap Speak.');return;
  }
  if(availability!=='available'){
   announce('On-device speech is not ready on this browser. You can use keyboard dictation or type.');return;
  }
  const next=new Ctor();
  if(!('processLocally' in next)){
   announce('This browser cannot guarantee private speech recognition. Use keyboard dictation or type.');return;
  }
  try{next.processLocally=true;}catch{announce('This browser cannot guarantee private speech recognition. Use keyboard dictation or type.');return;}
  if(next.processLocally!==true){announce('This browser cannot guarantee private speech recognition. Use keyboard dictation or type.');return;}
  next.lang='en-US';next.continuous=false;next.interimResults=true;
  next.onresult=event=>{
   if(seq!==generation||recognition!==next)return;
   const words:string[]=[];
   for(let i=0;i<event.results.length;i++){
    const item=event.results[i];if(item.isFinal)words.push(item[0]?.transcript||'');
   }
   const thought=words.join(' ').trim();
   if(thought.length>2000){
    failed=true;finalWords='';announce('That thought is too long for one message. Try a shorter part.');return;
   }
   finalWords=thought;
   if(finalWords)announce('Heard you. Finishing transcription…');
  };
  next.onerror=event=>{
   if(seq!==generation)return;
   failed=true;
   const reason=event.error==='not-allowed'?'Microphone permission was not granted.':
    event.error==='no-speech'?'I did not hear words. Tap Speak to try again.':
    'Speech recognition stopped. Use keyboard dictation or type.';
   announce(reason);
  };
  next.onend=()=>{
   if(recognition!==next||seq!==generation)return;
   recognition=null;listening=false;finishing=false;buttons();
   const transcript=finalWords;finalWords='';
   if(failed||!transcript){if(!failed)announce('Nothing was sent. Tap Speak to try again.');return;}
   if(scope!==ui.scope()||!ui.canListen())return;
   announce('Words ready. Review them, then choose Send to jems.');
   try{void Promise.resolve(ui.onTranscript(transcript)).catch(()=>{
    if(seq===generation&&scope===ui.scope())announce('Could not save your words. Check the draft before leaving.');
   });}catch{announce('Could not add the words to your draft. Please type instead.');}
  };
  finalWords='';failed=false;finishing=false;recognition=next;listening=true;buttons();
  announce('Listening on this device. Speak one thought, then pause or tap Finish speaking.');
  // Hear reply may have restarted while the asynchronous availability check ran.
  stopReadAloud();
  try{next.start();}
  catch{recognition=null;listening=false;buttons();announce('Could not start on-device speech. Use keyboard dictation or type.');}
 }
 async function installPack(){
  if(recognition||!ui.canListen())return;
  const Ctor=getCtor(),scope=ui.scope(),seq=++generation;
  if(typeof Ctor?.install!=='function'){announce('Voice pack installation is unavailable on this browser.');return;}
  announce('Installing a local speech language pack…');
  try{
   const installed=await Ctor.install(voiceOptions);
   if(seq!==generation||scope!==ui.scope())return;
   announce(installed?'Voice pack installed. Tap Speak to talk.':'Could not install the voice pack. You can type or use keyboard dictation.');
   ui.installPack.hidden=true;
  }catch{if(seq===generation)announce('Voice pack installation is unavailable. Use keyboard dictation or type.');}
 }
 function speak(text:string){
  if(narrator.waitingToPlay){announce('');readingButton(true);narrator.resume();return;}
  if(narrator.active){narrator.cancel();return;}
  readingScope=ui.scope();
  readingButton(true);
  narrator.speak(text,{onStarted:()=>{announce('');readingButton(true);},onPlayRequired:()=>{readingButton(false,true);announce('Tap Play reading to hear it.');},onFinished:()=>{readingButton(false);if(ui.status.textContent==='Tap Play reading to hear it.')announce('');},onUnavailable:()=>announce('Voice is not ready here. You can read the reply.')});
 }
 function reply(text:string){
  const next=text,scope=ui.scope();
  if(next===spokenReply&&scope===replyScope){ui.hearReply.disabled=!next;return;}
  narrator.cancel();readingButton(false);
  spokenReply=next;replyScope=scope;ui.hearReply.disabled=!spokenReply;
  // Replies are read aloud only when the child explicitly chooses Hear reply.
 }
 function stopForBackground(){
  const retained=replyScope===ui.scope()?spokenReply:'';
  cancel();
  if(retained)reply(retained);
 }
 if(typeof window.addEventListener==='function')window.addEventListener('pagehide',stopForBackground);
 if(typeof document!=='undefined'&&typeof document.addEventListener==='function'){
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stopForBackground();});
 }
 ui.microphone.onclick=()=>{void listen();};
 ui.installPack.onclick=()=>{void installPack();};
 ui.hearReply.onclick=()=>{if(spokenReply)speak(spokenReply);};
 ui.hearReply.disabled=true;readingButton(false);buttons();
 return {cancel,reply,listen};
}
