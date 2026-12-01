import {createFriendlyNarrator, chooseFriendlyVoice, localReadingVoices, isEnhancedReadingVoice, preferredReadingVoice, setPreferredReadingVoice} from './friendly-narrator';
import {setIconLabel} from '../brand/icons';

/** A device preference, separate from a child's learning/profile records. */
export function installVoiceSettings(target: HTMLElement | null) {
  if (!target) return;
  const panel = document.createElement('section'); panel.className = 'jems-voice-settings';
  panel.setAttribute('aria-labelledby', 'parentReadingVoiceTitle');
  const heading = document.createElement('h3'); heading.id = 'parentReadingVoiceTitle'; heading.textContent = 'Reading voice';
  const explanation = document.createElement('p'); explanation.textContent = 'Jems uses its natural voice when it is available for this session. Choose and preview the on-device backup voice below.';
  const label = document.createElement('label'); label.htmlFor = 'parentReadingVoiceChoice'; label.textContent = 'On-device voice';
  const select = document.createElement('select'); select.id = label.htmlFor;
  const actions = document.createElement('div'); actions.className = 'jems-read-aloud';
  const naturalPreview=document.createElement('button');naturalPreview.type='button';naturalPreview.id='parentNaturalVoicePreview';naturalPreview.className='jems-read-aloud-button';
  const preview = document.createElement('button'); preview.type = 'button'; preview.id = 'parentReadingVoicePreview'; preview.className = 'jems-read-aloud-button';
  const notice = document.createElement('p'); notice.className = 'jems-reading-notice'; notice.setAttribute('role', 'status'); notice.setAttribute('aria-live', 'polite');
  const narrator = createFriendlyNarrator(() => panel.isConnected && !!panel.getClientRects().length);
  let activePreview:'natural'|'device'|null=null,playingMode:'natural'|'device'|null=null,deviceAvailable=false;
  const idle = () => { if(notice.textContent==='Tap Play preview to hear the voice.')notice.textContent='';activePreview=null;setIconLabel(preview, 'volume', 'Preview device voice'); preview.setAttribute('aria-pressed', 'false');preview.disabled=!deviceAvailable;setIconLabel(naturalPreview,'volume','Preview Jems voice');naturalPreview.setAttribute('aria-pressed','false'); };
  function refresh() {
    const chosen = preferredReadingVoice(); select.replaceChildren();
    let voices: SpeechSynthesisVoice[] = [];
    try { voices = localReadingVoices(window.speechSynthesis?.getVoices() || []); } catch { /* Written instructions stay available. */ }
    const automaticVoice=chooseFriendlyVoice(voices),selected=voices.find(voice=>(voice.voiceURI||voice.name)===chosen);
    const automatic = document.createElement('option'); automatic.value = '';
    automatic.textContent=automaticVoice?`Automatic · ${automaticVoice.name}`:voices.length?'Choose a device voice':'No on-device English voice reported';
    automatic.disabled=!automaticVoice;select.append(automatic);
    for (const voice of voices) {
      const option = document.createElement('option'); option.value = voice.voiceURI || voice.name;
      option.textContent = voice.name + (isEnhancedReadingVoice(voice) ? ' · higher quality' : ' · device voice'); select.append(option);
    }
    if (selected) select.value = chosen;
    else select.value = '';
    select.disabled=!voices.length;deviceAvailable=Boolean(selected||automaticVoice);
    preview.disabled=activePreview!=='device'&&!deviceAvailable;
    if(narrator.active)return;
    if(!voices.length)notice.textContent='This browser has not reported an on-device English voice. Check the device’s speech settings or try another browser. Jems natural narration has separate session availability.';
    else if(chosen&&!selected)notice.textContent=automaticVoice?'Your chosen voice is not reported here. The automatic voice is available to preview.':'Your chosen voice is not reported here. Choose an available on-device voice to preview.';
    else if(!deviceAvailable)notice.textContent='Choose a device voice above, then preview it. These voices need your choice before Jems uses them.';
    else if (!voices.some(isEnhancedReadingVoice)) notice.textContent = 'These device voices may sound synthetic. Preview one before choosing it.';
    else notice.textContent = 'Voice choice is saved only on this browser. Speech never turns on the microphone.';
  }
  select.onchange = () => {
    const saved = setPreferredReadingVoice(select.value);
    refresh();
    notice.textContent = saved ? 'Device voice saved. Preview it to hear the difference.' : 'This browser could not save the voice choice.';
  };
  const deviceHelp=()=>select.disabled?'This browser has not reported an on-device English voice. Check its speech settings or try another browser.':'Choose an on-device voice above, then preview it.';
  function previewVoice(deviceOnly:boolean) {
    const kind=deviceOnly?'device':'natural',button=deviceOnly?preview:naturalPreview;
    if(activePreview===kind&&narrator.waitingToPlay){notice.textContent='';setIconLabel(button,'stop','Stop preview');button.setAttribute('aria-pressed','true');narrator.resume();return;}
    if(activePreview===kind&&narrator.active){narrator.cancel();return;}
    narrator.cancel();activePreview=kind;playingMode=null;
    notice.textContent=deviceOnly?'Preparing the device preview.':'Checking the Jems voice for this session.';
    setIconLabel(button, 'stop', 'Stop preview'); button.setAttribute('aria-pressed', 'true');
    narrator.speak('Hi! I’m here to help. Take your time, and tell me what you would like to make.', {
      onMode: mode=>{if(mode!=='recorded'){playingMode=mode;button.dataset.voiceMode=mode;}},
      onStarted:()=>{notice.textContent=playingMode==='natural'?'Now playing the Jems natural voice.':deviceOnly?'Now playing your on-device voice.':'This preview uses the device voice. Natural narration is not available for this request.';},
      onPlayRequired:()=>{setIconLabel(button,'volume','Play preview');button.setAttribute('aria-pressed','false');notice.textContent='Tap Play preview to hear the voice.';},
      onFinished: idle,
      onUnavailable: reason => {
        if(deviceOnly)notice.textContent=reason==='voice'?deviceHelp():'The selected device voice could not play. Try another voice or check the device’s sound and speech settings.';
        else if(reason==='voice')notice.textContent='Jems natural narration is unavailable for this request. '+deviceHelp();
        else if(playingMode==='device')notice.textContent='Jems natural narration is unavailable for this request. The selected device voice could not play; try another device voice.';
        else notice.textContent='The Jems voice preview could not play. '+(deviceAvailable?'You can try the separate device preview below.':deviceHelp());
      },
    }, {deviceOnly});
  }
  preview.onclick=()=>previewVoice(true);naturalPreview.onclick=()=>previewVoice(false);
  actions.append(naturalPreview,preview); panel.append(heading, explanation, label, select, actions, notice); target.replaceChildren(panel);
  window.speechSynthesis?.addEventListener?.('voiceschanged', refresh);
  window.addEventListener('factory-page', refresh); idle(); refresh();
}
