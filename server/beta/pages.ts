import {betaNotice,participationNotice,type BetaConfig} from './model';
import {aboutJemsHtml} from '../../src/brand/about-jems';

const esc=(s:string)=>s.replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]!));
const pic=(file:string,cls:string)=>`<img class="${cls}" alt="" src="/welcome-assets/art/mind-your-jems/${file}.webp">`;
function mining(){
 return `<figure class="mine" aria-label="Mind Your Jems! A little miner rides a smiling rock above a waterfall.">
 ${pic('scene-sky','sky')}<span class="rock">${pic('rock-expressions','sprite')}</span><span class="miner">${pic('miner-poses','sprite')}</span>${pic('cart-empty','cart')}
 <figcaption>Mind Your Jems!</figcaption></figure>`;
}
const label=(name:string,caption:string,type='text',attrs='')=>`<label>${caption}<input name="${name}" type="${type}" required ${attrs}></label>`;
const pass=(newPass=false)=>label('passphrase',newPass?'Choose your parent passphrase':'Parent passphrase','password','minlength="12" maxlength="128" autocomplete="'+(newPass?'new-password':'current-password')+'"');
const code=(name:string,caption:string)=>label(name,caption,'password','maxlength="100" autocomplete="off" spellcheck="false"');
const check=(name:string,caption:string)=>`<label class="check"><input type="checkbox" name="${name}" required><span>${caption}</span></label>`;
const form=(id:string,body:string,action:string,waitForHandler=false)=>`<form method="post" id="${id}">${body}<button type="submit" class="primary"${waitForHandler?' data-await-handler disabled':''}>${action}</button></form>`;
const link=(href:string,label:string,cls='secondary')=>`<a class="${cls}" href="${href}">${label}</a>`;
const terms='<p class="links"><a href="/privacy">Privacy notice</a> · <a href="/terms">Pilot participation terms</a></p>';
export function publicPage(path:string,config:Pick<BetaConfig,'operatorContact'>,family:boolean,options:{interactive?:boolean}={}):string|undefined{
 const welcome=path==='/';let body='',title='Welcome to Jems!',art=false;
 if(welcome){
  art=true;body=`<p class="eyebrow"><span aria-hidden="true">◆</span> Private Family Beta</p><h1>Little creators.<br> <em>Limitless imagination.</em></h1>
   <p class="lead">Dream up games, bring ideas to life and discover the joy of learning.</p><h2>Welcome to Jems!</h2>
   <p>Our workshop is currently open to a small group of invited families.</p><div class="actions">${link('/login','Family login','primary')}${link('/invitation','I have an invitation')}</div>`;
 }else if((path==='/login'||path==='/invitation'||path==='/device'||path==='/recovery')&&!family){
  title='Find your family workshop';body='<h1>'+title+'</h1><p>Use the workshop code your family received privately.</p>'+form('workshop',label('code','Workshop code','text','autocomplete="off" maxlength="36"'),'Open family workshop');
 }else if(path==='/login'){
  art=true;title='Family login';body='<h1>Welcome back!</h1><p role="status" id="checking">Checking this device…</p><div id="loginChoices" hidden>'+link('/device','Connect a trusted device','primary')+' '+link('/recovery','Account recovery')+'</div>';
 }else if(path==='/invitation'||path==='/recovery'){
  art=true;title=path==='/recovery'?'Recover your family account':'Open your invitation';
  body='<h1>'+title+'</h1><p>Use the private code sent to the invited grown-up. Your operator will confirm this device with you separately.</p>'+terms+
   form('redeem',code('invitation',path==='/recovery'?'Recovery code':'New-family invitation code')+pass(true)+check('guardianAffirmed','I am the invited adult guardian. I have read the privacy notice and agree to the pilot participation terms.'),'Pair this device')+
   '<section id="paired" hidden><h2>Confirm your device</h2><p>Share this pairing code with the Jems operator through your established private contact.</p><output></output>'+link('/login','Check approval','primary')+'</section>';
 }else if(path==='/device'){
  title='Connect a trusted device';body='<h1>'+title+'</h1><p>Ask a grown-up on a connected device for a ten-minute device code.</p>'+
   form('device',code('invitation','Trusted-device code')+pass(),'Connect this device');
 }else if(path==='/acknowledge'){
  art=true;title='Parents, a quick check before we play!';body='<h1>'+title+'</h1><p>Jems is an experimental AI-powered learning and game creation experience available to invited families.</p>'+terms+
   form('ack',check('adult','I am an adult parent or legal guardian authorized to participate in this pilot.')+
    check('supervise',"I will supervise my child's use and understand that AI-generated content may contain errors.")+
    check('avoidIdentifying','I will avoid entering personal or identifying information about my child.')+pass(),'Enter Jems',true)+
    '<noscript><p>Enable JavaScript to confirm the family acknowledgement and enter play.</p></noscript>'+
    '<p>'+link('/grown-ups','For parents: family, privacy and help','textlink')+'</p>';
 }else if(path==='/renew-participation'){
  title='Review the updated family notices';body='<h1>'+title+'</h1><p>Your saved work stays here. Review the current notices to continue. Optional remote processing stays off until its separate choices are verified again.</p>'+terms+
   form('renewParticipation',check('adult','I am the verified adult guardian. I have read the updated privacy notice and participation terms.')+pass(),'Accept updated notices');
 }else if(path==='/privacy-export'){
  title='Download your approved family export';body='<h1>'+title+'</h1><p>Your operator has released this privacy case. Use your parent passphrase on this trusted device to download your family records. This does not restart play or optional processing.</p>'+form('exportUnlock',pass(),'Unlock this export')+'<section id="familyControls" hidden><button id="familyExport">Download approved family export</button></section>';
 }else if(path==='/grown-ups'){
  return page('For parents','<div id="parentEntry"><noscript><h1>For parents</h1><p>Turn on JavaScript to use family controls, or <a href="/contact">contact jems</a> for help and privacy requests.</p></noscript></div>',{script:'/entry/parent-center.js',styles:['/entry/parent-center.css']});
 }else if(path==='/privacy-requests'){
  title='Your privacy requests';body='<div id="parentRightsEntry"><h1>Your privacy requests</h1><p>Review or start a request on this trusted device, even while play is paused. This does not renew participation or turn on optional processing.</p>'+form('requestUnlock',pass(),'Unlock privacy requests')+'<p>'+link('/contact','Lost access to this device? Contact jems','textlink')+'</p></div>';
  return page(title,body,{script:'/entry/parent-center.js',styles:['/entry/parent-center.css']});
 }else if(path==='/about'){title='About jems';body=aboutJemsHtml();}
 else if(path==='/privacy'){title='Family privacy notice';body=`<h1>Family privacy notice</h1><p>Notice version ${betaNotice}</p><p>Your family’s workshop is private. Use nicknames. Leave out real names, birthdays, schools, addresses, photos and identifying voice details.</p>
 <h2>What stays on your device</h2><p>Local play, learning progress, drawings, saved scenes, rewards and notebooks use this browser’s storage. Other devices need an explicit transfer for those local records. If separately released for your family, private copies use only the profiles and data categories you choose in family controls. Participation and AI processing choices do not turn on these copies. Unsent edits stay on this device when you withdraw; previously copied data remains subject to the separately reviewed deletion and backup policy.</p>
 <h2>What Jems keeps</h2><p>Google Cloud hosts family access records, verified consent receipts, budgets and approved remote work in private storage. Jems keeps device credentials as digests. The operator sees access status and usage. The administration dashboard does not display child conversations. Parent-authored support and privacy messages, request status and operator responses are retained privately with the family’s records; no child artwork or transcript is attached automatically.</p>
 <h2>Optional remote processing</h2><p>With separate guardian verification and provider approval, game prompts and selected game context can go to OpenAI through a private worker. Coaching sends the selected conversation context to the approved private coach and OpenAI. Optional remote speech sends the recording to Google Cloud Speech for transcription. Jems saves game revisions and briefly stores coaching replies on its server to recover interrupted requests. The cleanup service removes expired replies after their 15-minute recovery window. Device copies and backups have separate retention periods. Provider retention depends on the approved service and project.</p>
 <p>Participation, play acknowledgment and optional processing choices are separate. A grown-up can withdraw optional processing in family controls and contact the operator for access, export, correction or deletion. Device copies and private backups also need handling. No advertising or marketing analytics are included.</p><h2>Your choices and requests</h2><p>Use For parents → Privacy &amp; data to request a copy, correction or deletion for one child or the whole family. The team verifies scope before fulfillment. You can contact jems without signing in; a suspended play session can still use the separate privacy-request route. Acknowledging a request does not mean its work is complete.</p>
 <p>${link('/contact','Contact the Jems operator','textlink')} · ${link('/terms','Pilot participation terms','textlink')}</p>`;}
 else if(path==='/terms'){title='Pilot participation terms';body='<h1>'+title+'</h1><p>Participation terms '+participationNotice+'</p><p>The workshop is an invitation-only pilot. An authorized adult holds the account, controls trusted devices and supervises every play session. Please keep your invitation and parent passphrase private.</p><p>AI can make mistakes. Review generated content with your child and stop an activity if it feels unsuitable. Share concerns or withdraw from the pilot through the operator.</p>'+terms;}
 else if(path==='/contact'){title='Contact jems';body='<h1>Contact the jems team</h1><p>Get help with access, missing work, learning settings, a content concern or your family’s information.</p><section class="ops"><h2>Email the team</h2><p>You can use this address even if you cannot sign in. Include a request reference if you have one. Leave out children’s real names, school details, recordings and private conversations.</p>'+link(esc('mailto:'+encodeURIComponent(config.operatorContact).replaceAll('%40','@')),esc(config.operatorContact),'textlink')+' <button type="button" id="copyOperatorContact" data-email="'+esc(config.operatorContact)+'">Copy email address</button><p>If this tablet has no email app, copy the address and use your usual email service.</p></section><h2>Track a family request</h2><p>In your family workshop, For parents → Privacy &amp; data keeps request references and next steps. An acknowledgment means your request was received; it does not mean a deletion or export has finished.</p><p>'+link(family?'/privacy-requests':'/login','Open privacy requests','primary')+'</p><h2>Something concerning?</h2><p>Leave the activity and keep your child with a trusted grown-up. Describe the concern without attaching private child content. Use the contact above if you cannot open a family request.</p>';}
 else return;
 if(options.interactive===false)body=body.replace(/ <button type="button" id="copyOperatorContact"[^>]*>Copy email address<\/button>/,'');
 return page(title,body,{art,footer:path==='/acknowledge'?'Invitation only · Parent-supervised experience':'Created for curious minds. Designed for families.',script:options.interactive===false?undefined:'/entry.js'});
}
export function page(title:string,body:string,options:{art?:boolean;footer?:string;script?:string;styles?:string[]}={}){
 return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
 <meta name="referrer" content="no-referrer"><title>${esc(title)} · Jems</title><link rel="stylesheet" href="/entry.css">${(options.styles??[]).map(href=>'<link rel="stylesheet" href="'+esc(href)+'">').join('')}</head>
 <body><header class="mast"><a href="/" aria-label="jems welcome"><img class="logo" src="/welcome-assets/jems-logo.svg" alt="jems"></a><nav aria-label="Information"><a href="/about">About jems</a><a href="/privacy">Privacy</a><a href="/contact">Contact</a></nav></header>
 <main class="${options.art?'hero':'sheet'}"><section class="copy">${body}<p role="status" aria-live="polite" id="message"></p></section>${options.art?mining():''}</main>
 <footer>${options.footer??'Invitation only · Parent-supervised experience'}<nav class="public-policy-links" aria-label="Policies"><a href="/privacy">Privacy notice</a><a href="/terms">Participation terms</a></nav></footer>${options.script?'<script type="module" src="'+options.script+'"></script>':''}</body></html>`;
}


/** Generic recovery for browser document GETs. Never expose the rejected path,
 * household identity, untrusted input or protected content in this response. */
export function documentRecovery(household = false): string {
 const links = household ? '<a href="/">Open the household workshop</a>' : '<a href="/">Welcome to jems</a> · <a href="/login">Family login</a> · <a href="/contact">Get help with access</a>';
 return '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Page unavailable · jems</title><main><h1>This page could not open</h1><p>Check your connection and access, then try again.</p><nav aria-label="Continue">'+links+'</nav></main></html>';
}
