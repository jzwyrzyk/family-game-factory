import {createIcon,setIconLabel} from '../brand/icons';
import iconStyles from '../brand/icons.css?inline';
import controlStyles from '../runtime/control-gestures.css?inline';
// Adapted from checksum-pinned recovered original; native scoped DOM, shared lifecycle.
export default class Original { constructor(mount,host){
 this.next=()=>{};this.restart=()=>{};this.unmount=()=>{};this.snapshot=()=>({});
 const element=document.createElement('div'),root=element.attachShadow({mode:'open'});mount.append(element);
 const nativeDocument=document;
 const scopeDocument={createElement:(...a)=>nativeDocument.createElement(...a),getElementById:id=>root.getElementById(id),querySelector:s=>root.querySelector(s),querySelectorAll:s=>root.querySelectorAll(s)};
 let alive=true,raf=0;const listeners=[],timers=[];
 const listen=(type,fn)=>{window.addEventListener(type,fn);listeners.push([type,fn])};
 const frame=fn=>{if(alive)raf=requestAnimationFrame(fn)};
 const later=(fn,ms)=>{const id=setTimeout(()=>{if(alive)fn()},ms);timers.push(id);return id};
 root.innerHTML="<style>\n:root{color-scheme:dark}*{box-sizing:border-box}html,body{min-height:100%;margin:0}body{background:radial-gradient(ellipse at 50% -10%,#473c85 0%,#1b1a40 50%,#090c1b 100%);font-family:'Trebuchet MS',system-ui,sans-serif;color:#f5f3ff;display:flex;justify-content:center;align-items:center;padding:12px}main{width:min(1220px,100%);margin:auto}.eyebrow{text-align:center;color:#c4b7ff;font-size:11px;font-weight:900;letter-spacing:.3em;margin:4px 0 11px}.frame{position:relative;aspect-ratio:16/9;border:3px solid #8682db;border-radius:18px;overflow:hidden;background:#151a37;box-shadow:0 0 0 4px #171331,0 22px 75px #050410ac,0 0 65px #8c70fb35}canvas{display:block;width:100%;height:100%;outline:0;touch-action:manipulation}.sound{position:absolute;right:13px;top:12px;z-index:5;border:1px solid #b4b4f38a;color:white;background:#131b43cc;border-radius:11px;padding:9px 12px;font-size:12px;font-weight:900;cursor:pointer;backdrop-filter:blur(8px)}.footer{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:14px 3px;color:#c3c0df;font-size:12px;font-weight:700}.key{display:inline-block;color:#fff;padding:2px 7px;background:#30305e;border:1px solid #a39de2;border-bottom-width:3px;border-radius:6px;margin:0 3px}.touch{display:none;justify-content:center;gap:14px;align-items:center;margin-top:10px}.touch button{min-width:66px;height:50px;font-size:22px;font-weight:900;border-radius:14px;border:2px solid #ada5ef;color:#fff;background:#343363;box-shadow:0 4px 0 #171532;touch-action:manipulation}.touch .go{min-width:126px;font-size:16px;background:#986de3}.touch .gradeBtn{min-width:46px;font-size:18px}\n@media(pointer:coarse){.touch{display:flex}}@media(max-width:750px){body{padding:6px;align-items:flex-start}.eyebrow{letter-spacing:.14em;font-size:9px}.frame{border-width:2px;border-radius:10px}.footer{font-size:10px;justify-content:center;text-align:center}.footer .extra{display:none}.sound{top:5px;right:5px;font-size:9px;padding:5px 6px}.touch{display:flex;gap:8px}.touch button{height:47px;min-width:55px}.touch .go{min-width:108px}}\n\n:host{display:block;width:100%;font-family:system-ui}.touch,#touch{display:flex;flex-wrap:wrap}button{min-height:44px}canvas{max-width:100%}.foot{display:none}</style><main><div class=\"eyebrow\">\u2726 THE INFINITE, RIDICULOUS BUCKET CHALLENGE \u2726</div><div class=\"frame\"><canvas id=\"game\" width=\"1200\" height=\"675\" aria-label=\"Splash or Pass: three buckets, manual bucket choice, optional down-arrow roulette. Arrow keys and space bar to play.\" tabindex=\"0\"></canvas><button class=\"sound\" id=\"sound\">\u266b SOUND ON</button></div><div class=\"footer\"><div><span class=\"key\">\u2190 \u2192</span> pick a bucket &nbsp; <span class=\"key\">SPACE</span> confirm / continue &nbsp; <span class=\"key\">\u2193</span> optional randomizer &nbsp; <span class=\"key\">\u2191</span> math grade</div><div class=\"extra\">3 BUCKETS \u00b7 YOUR CHOICE \u00b7 OPTIONAL RANDOMIZER \u00b7 INFINITE WORLDS</div></div><div class=\"touch\"><button id=\"left\" aria-label=\"Left arrow\">\u2190</button><button id=\"up\" class=\"gradeBtn\" aria-label=\"Grade up\">\u2191</button><button id=\"go\" class=\"go\">SPACE / GO</button><button id=\"down\" class=\"gradeBtn\" aria-label=\"Grade down\">\u2193</button><button id=\"right\" aria-label=\"Right arrow\">\u2192</button></div></main>\n";
 const iconStyle=nativeDocument.createElement('style');iconStyle.textContent=iconStyles+controlStyles;root.append(iconStyle);
 setIconLabel(root.getElementById('sound'),'volume','SOUND ON');root.getElementById('sound').setAttribute('aria-pressed','true');
 setIconLabel(root.getElementById('go'),'play','SPACE / GO');
 for(const [id,variant] of [['left','jems-icon--back'],['right',''],['up','jems-icon--up'],['down','jems-icon--down']])root.getElementById(id).replaceChildren(createIcon('arrow',variant));
 function run(document){


const canvas=document.getElementById('game'),ctx=canvas.getContext('2d'),W=1200,H=675,PI=Math.PI,TAU=2*PI;
ctx.imageSmoothingEnabled=true;
const C={white:'#fff9ff',mint:'#7ffff1',yellow:'#ffe6a1',pink:'#ff9ddb',blue:'#b7d2ff',navy:'#12152e'};
const heroes=[
{name:'NOVA',tag:'STAR STRIKER',skin:'#c98868',skinShade:'#985742',hair:'#252043',hairLight:'#ed5dcd',shirt:'#aa64f4',shirtShade:'#7042b9',trim:'#ffd6ed',shorts:'#252458',shoe:'#f8ecff',style:0},
{name:'KAI',tag:'THE SPEEDSTER',skin:'#af7551',skinShade:'#80452e',hair:'#1b2841',hairLight:'#6ff9ed',shirt:'#49c5d8',shirtShade:'#287da2',trim:'#fff3a2',shorts:'#213554',shoe:'#f5f0ca',style:1},
{name:'PIXIE',tag:'THE WILDCARD',skin:'#e0a484',skinShade:'#a96c52',hair:'#793785',hairLight:'#ffe77f',shirt:'#f47d82',shirtShade:'#b84477',trim:'#fff0ac',shorts:'#602d66',shoe:'#fff0ff',style:2}
];
const hazards=[
{name:'SLIME',kind:'goo',color:'#91ed59',dark:'#378c50'},
{name:'NACHO CHEESE',kind:'goo',color:'#ffcb43',dark:'#ce7c20'},
{name:'RUBBER DUCKIES',kind:'duck',color:'#ffe34b',dark:'#e49d22'},
{name:'RAMEN NOODLES',kind:'ramen',color:'#f6bd62',dark:'#c96d35'},
{name:'MEATBALL MAYHEM',kind:'meatball',color:'#ad5634',dark:'#703b2e'},
{name:'PIZZA PARTY',kind:'pizza',color:'#ffcb68',dark:'#bd503b'},
{name:'BUBBLE TEA',kind:'boba',color:'#cda2f8',dark:'#70559c'},
{name:'RAINBOW JELLY',kind:'goo',color:'#ed86de',dark:'#9147b1'},
{name:'SPAGHETTI TORNADO',kind:'ramen',color:'#fbb67e',dark:'#bd483b'},
{name:'PINK PAINT',kind:'goo',color:'#ff75b0',dark:'#a03474'},
{name:'PANCAKE SYRUP',kind:'goo',color:'#c68b53',dark:'#7c4e31'},
{name:'COSMIC GOO',kind:'goo',color:'#ab92ff',dark:'#624db2'},
{name:'POPCORN',kind:'popcorn',color:'#fff1b0',dark:'#d9a45f'},
{name:'WATER BALLOONS',kind:'boba',color:'#7be5fd',dark:'#338caf'},
{name:'FIZZY SODA',kind:'goo',color:'#72dcef',dark:'#2a93b6'},
{name:'MARSHMALLOWS',kind:'popcorn',color:'#fff3f7',dark:'#cdb8da'},
{name:'CHOCOLATE FUDGE',kind:'goo',color:'#a96b4d',dark:'#5b352d'},
{name:'TOMATO SOUP',kind:'goo',color:'#f27553',dark:'#b63b3f'}
];
const arenas=[
{name:'THE NEON PITCH',tag:'SOCCER STADIUM',id:'soccer',sky:['#111a3b','#87517e'],floor:['#267766','#0b3744'],accent:'#83ffe1'},
{name:'TURBO TRACK',tag:'RACETRACK',id:'track',sky:['#241746','#cb6689'],floor:['#434660','#20233d'],accent:'#ffafce'},
{name:'CANDY CARNIVAL',tag:'CANDY PARK',id:'candy',sky:['#3d2875','#df79a6'],floor:['#728a79','#425d6f'],accent:'#ffd9ab'},
{name:'COSMIC COURT',tag:'SPACE ARENA',id:'cosmic',sky:['#0d1749','#4f4ac3'],floor:['#3d4f8f','#1b265b'],accent:'#a9d6ff'},
{name:'SPLASHY BOARDWALK',tag:'BEACH BOARDWALK',id:'beach',sky:['#3854a5','#ffb481'],floor:['#6c8eb9','#354e7c'],accent:'#fff1b8'},
{name:'JUNGLE JUMP',tag:'JUNGLE ARENA',id:'jungle',sky:['#143e4a','#70a67e'],floor:['#50866a','#244d54'],accent:'#dbf7a0'},
{name:'CLOUD NINE',tag:'SKY KINGDOM',id:'cloud',sky:['#3d66b5','#ed93b4'],floor:['#8074bb','#403976'],accent:'#fce4f0'}
];
const X=Array.from({length:host.config.bucketCount},(_,i)=>180+i*840/(host.config.bucketCount-1)),PY=195,FEET=612;
let hostPaused=false;let mode='title',hero=0,grade=2,world=0,cleared=0,best=0,stageStep=0,selection=1,safe=0,lastPick=-1,usedRandom=false,dirty=false,current=hazards[0],timer=0,clock=0,shake=0,question=null,answer=1,particles=[],stain=0,dropAccum=0,champion=false,mathFeedback='',soundEnabled=true;
const rand=(a,b)=>a+Math.random()*(b-a),rint=(a,b)=>Math.floor(rand(a,b+1)),pick=a=>a[rint(0,a.length-1)],clamp=(v,a,b)=>Math.max(a,Math.min(b,v)),lerp=(a,b,t)=>a+(b-a)*t;
best=window.FG.store.current().stats.buckets?.bestLevel||0;
try{const profile=window.FG.store.current();if(!profile.importedSplashBest){best=Math.max(best,Number(localStorage.getItem('splash-or-pass-highscore-v3'))||0);profile.stats.buckets||={played:0,wins:0,bestLevel:0};profile.stats.buckets.bestLevel=best;profile.importedSplashBest=true;window.FG.store.save()}}catch{}
function saveBest(){best=Math.max(best,cleared)}
function rr(x,y,w,h,r,fill,stroke,lw=2){ctx.beginPath();ctx.roundRect(x,y,w,h,r);if(fill){ctx.fillStyle=fill;ctx.fill()}if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=lw;ctx.stroke()}}
function fill(x,y,w,h,col){ctx.fillStyle=col;ctx.fillRect(x,y,w,h)}
function line(x1,y1,x2,y2,color,width=2){ctx.strokeStyle=color;ctx.lineWidth=width;ctx.beginPath();ctx.moveTo(x1,y1);ctx.lineTo(x2,y2);ctx.stroke()}
function ell(x,y,rx,ry,color){ctx.beginPath();ctx.ellipse(x,y,Math.max(.01,rx),Math.max(.01,ry),0,0,TAU);ctx.fillStyle=color;ctx.fill()}
function grad(a,b,y1=0,y2=H){let g=ctx.createLinearGradient(0,y1,0,y2);g.addColorStop(0,a);g.addColorStop(1,b);return g}
function radial(x,y,r,a,b){let g=ctx.createRadialGradient(x,y,2,x,y,r);g.addColorStop(0,a);g.addColorStop(1,b);return g}
function txt(s,x,y,size=22,color=C.white,weight=900,shadow=false,align='center'){ctx.save();ctx.font=`${weight} ${size}px "Trebuchet MS", "Arial Rounded MT Bold",system-ui,sans-serif`;ctx.textBaseline='middle';ctx.textAlign=align;if(shadow){ctx.shadowColor='#0a0826';ctx.shadowBlur=8;ctx.shadowOffsetY=4}ctx.fillStyle=color;ctx.fillText(s,x,y);ctx.restore()}
function pill(s,x,y,w,col=C.mint,bg='#111d40'){rr(x-w/2,y-17,w,34,17,bg,col+'ad',1.6);txt(s,x,y,14,col,900)}
function stage(){return arenas[world%arenas.length]}
function canvasBg(){let a=stage(),t=clock;fill(0,0,W,H,grad(...a.sky));
 // atmospheric stadium / arena lighting
 ell(600,238,610,280,radial(600,238,720,'#ffffff19','#ffffff00'));
 if(a.id==='soccer'||a.id==='track'){
  for(let j=0;j<7;j++){let x=j*205-20;ctx.fillStyle='#f6e9ff09';ctx.beginPath();ctx.moveTo(x,74);ctx.lineTo(x-120,365);ctx.lineTo(x+155,365);ctx.fill()}
  fill(0,195,W,180,'#1b244e');fill(0,235,W,135,'#263457');
  for(let r=0;r<8;r++)for(let j=0;j<93;j++){let x=j*13+(r%2)*7,y=215+r*17;ctx.globalAlpha=.45+.2*Math.sin(j+r+t*1.7);rr(x,y,7,5,2,['#89f3e3','#ffb8e4','#ffda90','#b1c1ff'][(j*5+r*3)%4]);}ctx.globalAlpha=1;
  for(let x of [112,1088]){line(x,140,x,234,'#45536d',12);rr(x-64,139,128,19,5,'#26304e','#a9cfff',2);for(let j=0;j<7;j++)rr(x-56+j*16,144,10,10,2,'#fff4c5')}
 }else if(a.id==='cosmic'){for(let i=0;i<55;i++){let x=(i*191)%1200,y=(i*101)%390;ell(x,y,1.6+i%2,1.6+i%2,'#edf3ffb1')}ell(930,140,91,91,radial(930,140,92,'#e8a7ff','#804fbd'));}
 else if(a.id==='jungle'){for(let i=0;i<13;i++){let x=i*108-20;ell(x,295,65,118,i%3?'#226a55':'#214b56');line(x,275,x,460,'#275653',15);ell(x+35,275,92,63,'#3e9873') }}
 else if(a.id==='beach'){ell(975,135,80,80,radial(975,135,95,'#ffe09b','#ffda9180'));fill(0,305,W,100,'#7bdce34c');for(let j=0;j<6;j++)line(0,328+j*11,1200,333+j*11,'#d3f8ff3a',3)}
 else if(a.id==='cloud'){for(let j=0;j<10;j++){let x=j*146-20,y=275+(j%3)*35;for(let k=0;k<3;k++)ell(x+k*24,y,53,25,'#ffffff78')}}
 else {for(let j=0;j<12;j++){let x=j*120+35;rr(x-14,225+(j%3)*22,28,164,9,j%2?'#8e66ad':'#e8a5a4');ell(x,230+(j%3)*22,58,42,j%2?'#ffc6eb':'#b5afff')}}
 fill(0,389,W,286,grad(...a.floor,389,675));
 if(a.id==='soccer'){
  for(let i=0;i<13;i++)fill(i*110,400,55,275,'#ffffff09');ctx.strokeStyle='#c6ffef6b';ctx.lineWidth=3;ctx.strokeRect(55,420,1090,390);ctx.beginPath();ctx.ellipse(600,626,183,108,0,0,TAU);ctx.stroke();line(600,420,600,675,'#d9fff760',2);
 }else if(a.id==='track'){
  line(0,430,W,430,'#ffdcdbd0',13);for(let j=0;j<19;j++){rr(j*73+8,536,43,9,3,'#f8edf49c')}for(let j=0;j<22;j++)fill(j*59,652,29,22,j%2?'#e76b87':'#fff5ef');
 }else{for(let j=0;j<23;j++)line(j*66,441,j*66-55,675,'#ffffff12',2);line(0,473,W,473,'#ffffff38',3);line(0,585,W,585,'#ffffff22',2)}
 // foreground atmospheric edge, smooth vignette
 fill(0,0,W,H,radial(600,320,830,'#00000000','#08071b9b'));
}
function header(){rr(27,21,1146,82,16,'#111a39cf','#b7caff58',1.6);pill(stage().tag,171,62,244,stage().accent);txt('LEVEL '+(cleared+1),548,59,31,C.white,900,true);txt('BEST '+best,852,56,23,C.yellow);pill('SHARED MATH',1060,63,151,'#ffceab');
  // three dots represent progress to ceiling break
  for(let i=0;i<3;i++)rr(510+i*30,87,22,5,3,i<stageStep?'#76efca':i===stageStep?'#ffdfa0':'#536188');
}
function heroDraw(cx,feet,scale=1,p=heroes[hero],stretch=1,wet=0,actionPose=0){ctx.save();ctx.translate(cx,feet);ctx.scale(scale,scale);
 const bob=stretch===1?Math.sin(clock*5+actionPose)*2:0,L=46*stretch;ctx.translate(0,bob);
 // shadow and body, smooth outlined cartoon with nuanced shading
 let j=wet?current:null;
 function bodyBox(x,y,w,h,r,color,stroke='#252342',lw=3){rr(x,y,w,h,r,color,stroke,lw)}
 // shoes and legs
 bodyBox(-25,-L-1,19,L-8,9,p.skin,p.skinShade,2);bodyBox(7,-L-1,19,L-8,9,p.skin,p.skinShade,2);
 if(stretch===1){bodyBox(-26,-L+3,22,25,9,p.shorts);bodyBox(6,-L+3,22,25,9,p.shorts)}
 bodyBox(-36,-15,36,17,8,p.shoe,'#282b50');bodyBox(3,-15,36,17,8,p.shoe,'#282b50');line(-30,-6,-5,-6,'#a8a2d6',2);line(7,-6,31,-6,'#a8a2d6',2);
 let y=-L;
 bodyBox(-36,y-58,72,59,18,p.shirt,p.shirtShade,4);rr(-29,y-51,58,10,5,p.trim);rr(-26,y-24,52,7,4,'#ffffff4b');
 bodyBox(-49,y-49,16,45,9,p.skin,p.skinShade,2);bodyBox(33,y-49,16,45,9,p.skin,p.skinShade,2);
 bodyBox(-10,y-72,20,19,7,p.skin,p.skinShade,2);
 // ears, face and expressive eyes
 ell(-31,y-108,9,14,p.skinShade);ell(31,y-108,9,14,p.skinShade);
 bodyBox(-33,y-144,66,76,23,grad(p.skin,p.skinShade,y-144,y-67),'#2d2443',4);
 ell(-13,y-110,5,6,'#201a3c');ell(13,y-110,5,6,'#201a3c');ell(-15,y-112,2,2,'white');ell(11,y-112,2,2,'white');
 ctx.strokeStyle='#9b4f5b';ctx.lineWidth=2.5;ctx.beginPath();ctx.arc(0,y-96,7,0.15,PI-.15);ctx.stroke();ell(-23,y-100,8,4,'#ef908055');ell(23,y-100,8,4,'#ef908055');
 // hair (different silhouettes)
 ctx.fillStyle=p.hair;ctx.beginPath();if(p.style===0){ctx.moveTo(-34,y-111);ctx.bezierCurveTo(-51,y-168,-13,y-165,6,y-161);ctx.bezierCurveTo(43,y-180,43,y-146,34,y-106);ctx.lineTo(20,y-125);ctx.quadraticCurveTo(1,y-117,-6,y-140);ctx.quadraticCurveTo(-23,y-118,-34,y-111)}
 else if(p.style===1){ctx.moveTo(-35,y-116);ctx.lineTo(-35,y-151);ctx.lineTo(-16,y-169);ctx.lineTo(-5,y-161);ctx.lineTo(6,y-175);ctx.lineTo(23,y-164);ctx.lineTo(38,y-151);ctx.lineTo(33,y-116);ctx.quadraticCurveTo(3,y-143,-35,y-116)}
 else{ctx.moveTo(-36,y-117);ctx.bezierCurveTo(-46,y-168,-10,y-166,1,y-159);ctx.bezierCurveTo(34,y-179,43,y-140,36,y-116);ctx.lineTo(29,y-125);ctx.quadraticCurveTo(0,y-138,-36,y-117)}ctx.closePath();ctx.fill();
 if(p.style===2){ell(-39,y-111,17,24,p.hair);ell(39,y-111,17,24,p.hair)}
 ctx.strokeStyle=p.hairLight;ctx.lineWidth=8;ctx.lineCap='round';ctx.beginPath();ctx.moveTo(-22,y-157);ctx.quadraticCurveTo(-1,y-169,15,y-152);ctx.stroke();if(p.style===2){ell(-39,y-134,9,9,p.hairLight);ell(39,y-134,9,9,p.hairLight)}
 // highlight / jersey insignia
 ell(0,y-36,8,8,'#fff5cc');txt('★',0,y-36,13,p.shirtShade);
 if(wet>0){ctx.save();ctx.globalAlpha=clamp(wet*1.35,0,1);const c=j.color,d=j.dark;
  // melted cap, pouring down forehead, across face and shoulders
  ell(-7,y-148,31,10,c);ell(22,y-137,17,10,c);rr(-29,y-145,13,32,7,c);rr(9,y-147,13,42,8,c);ell(-14,y-112,7,11,c);ell(19,y-109,9,5,c);
  ell(-22,y-53,26,13,c);ell(23,y-50,24,12,c);rr(-28,y-51,13,51,6,c);rr(9,y-47,15,40,7,c);rr(-9,y-39,17,36,7,d);
  ell(-44,y-27,12,11,c);rr(37,y-37,10,38,4,c);
  for(let s=0;s<3;s++){let xx=s===0?-17:s===1?10:29;rr(xx,y+3,8,L-5,5,c)}ell(-11,-9,18,7,c);ell(16,-10,16,6,c);ctx.restore()}
 ctx.restore()}
function drawBucket(x,y,highlight=false,tilt=0,index=0){ctx.save();ctx.translate(x,y);const a=stage().accent;
 if(highlight){ell(0,69,113,114,radial(0,69,137,'#fffbd036','#fffbd000'));rr(-106,-24,212,166,23,'#fff6bf0d','#fff4b5cc',4)}
 // top cable and bearing
 line(0,-147,0,-61,'#9cadc5',7);ell(0,-65,11,10,'#f5faff');ell(0,-65,5,5,'#7186b0');
 ctx.translate(0,-24);ctx.rotate(tilt);ctx.translate(0,24);
 ctx.strokeStyle='#d1e2f3';ctx.lineWidth=10;ctx.beginPath();ctx.arc(0,14,56,PI,TAU);ctx.stroke();
 ctx.fillStyle=grad('#8eacce','#47668e',14,123);ctx.strokeStyle='#e9f4ff';ctx.lineWidth=4;ctx.beginPath();ctx.moveTo(-66,17);ctx.lineTo(-51,120);ctx.quadraticCurveTo(0,137,51,120);ctx.lineTo(66,17);ctx.closePath();ctx.fill();ctx.stroke();
 ctx.save();ctx.globalAlpha=.44;rr(-48,38,15,71,6,'#e0f1ff');ctx.restore();line(-49,104,49,104,'#a8c6e6',5);
 rr(-74,6,148,24,9,grad('#fffaff','#9fbedf',5,29),'#eaf4ff',3);rr(-64,12,128,5,3,'#eff9ff');
 txt('?',0,79,43,'#f9fcff',900,true);ctx.restore();
}
function floorShadow(x){ell(x,607,77,13,'#0910266c')}
function makeEvent(){const level=cleared;const first=[hazards[0],hazards[1],hazards[2],hazards[3],hazards[4],hazards[5]];current=level<first.length?first[level]:pick(hazards.slice(3));safe=rint(0,X.length-1);selection=1;usedRandom=false;dirty=false;stain=0;particles=[];timer=0;dropAccum=0;}
function freshRun(){world=0;cleared=0;stageStep=0;lastPick=-1;makeEvent();mode='intro'}
function nextEvent(){cleared++;saveBest();stageStep++;particles=[];stain=0;if(stageStep>=3){mode='break';timer=0;audio.breakSound();audio.musicOn(false)}else{makeEvent();mode='play';audio.musicOn(true)}}
function nextArena(){world++;stageStep=0;makeEvent();mode='intro';timer=0;audio.musicOn(true)}
function startSpin(){if(mode!=='play')return;usedRandom=true;mode='spin';timer=0;selection=(selection+1+rint(0,1))%3;audio.whoop()}
function startReveal(){if(mode!=='play'&&mode!=='spin')return;mode='suspense';timer=0;audio.musicOn(false);audio.suspense()}
function startPour(){mode='drop';timer=0;dropAccum=0;dirty=selection!==safe;stain=0;if(dirty){shake=10;audio.splat();}else{audio.win();burst(X[selection],425,72,'confetti')}}
function dropSource(){return {x:X[selection]+15,y:PY+28}}
function spawnDrop(x,y,type,amt){for(let i=0;i<amt;i++){let a=rand(-80,80);particles.push({x:x+rand(-25,25),y:y+rand(-9,15),vx:a,vy:rand(35,220),grav:rand(370,640),size:rand(8,18),rot:rand(0,TAU),vr:rand(-5,5),life:rand(1.4,2.7),ttl:2.7,kind:type,color:current.color,dark:current.dark})}if(particles.length>390)particles.splice(0,particles.length-390)}
function burst(x,y,n,kind='confetti'){for(let i=0;i<n;i++)particles.push({x:x+rand(-45,45),y:y+rand(-15,20),vx:rand(-280,280),vy:rand(-350,-70),grav:rand(360,630),size:rand(4,11),rot:rand(0,TAU),vr:rand(-8,8),life:rand(1,2.25),ttl:2.25,kind,color:pick(['#a4ffdb','#ffa6d0','#fff1a1','#a8baff','#ffb37b']),dark:'#8368aa'})}
function part(p){ctx.save();ctx.translate(p.x,p.y);ctx.rotate(p.rot);let r=p.size,c=p.color,d=p.dark;ctx.globalAlpha=clamp(p.life/.35,0,1);
 if(p.kind==='duck'){ell(0,3,r,r*.69,'#ffda46');ell(r*.45,-r*.45,r*.63,r*.65,'#ffe56d');ell(r*.98,-r*.43,r*.45,r*.23,'#f18d40');ell(r*.56,-r*.58,r*.12,r*.12,'#24284a');ell(-r*.3,2,r*.4,r*.32,'#ffec9c')}
 else if(p.kind==='meatball'){ell(1,2,r+2,r+2,'#7a3827');ell(0,0,r,r,grad('#cf8652','#85422d',-r,r));ell(-r*.25,-r*.32,r*.28,r*.18,'#e8b481');ell(r*.32,r*.3,r*.24,r*.21,'#f36b4c')}
 else if(p.kind==='pizza'){ctx.beginPath();ctx.moveTo(-r,-r);ctx.lineTo(r*.95,-r*.6);ctx.lineTo(r*.2,r*1.4);ctx.closePath();ctx.fillStyle='#eb8644';ctx.fill();ctx.beginPath();ctx.moveTo(-r*.8,-r*.8);ctx.lineTo(r*.76,-r*.54);ctx.lineTo(r*.12,r*1.13);ctx.closePath();ctx.fillStyle='#ffe385';ctx.fill();line(-r*.92,-r*.99,r*.95,-r*.65,'#b7773f',7);ell(-r*.15,-r*.25,r*.25,r*.22,'#d54d44');ell(r*.35,.25*r,r*.24,r*.21,'#d54d44')}
 else if(p.kind==='ramen'){ctx.strokeStyle=c;ctx.lineWidth=6;ctx.lineCap='round';ctx.beginPath();ctx.moveTo(-r,-r);ctx.bezierCurveTo(r*1.2,-r*.7,-r*1.1,r*.3,r,r);ctx.stroke();ctx.lineWidth=2;ctx.strokeStyle='#fff4b9';ctx.stroke()}
 else if(p.kind==='boba'){ell(0,0,r,r,grad(c,d,-r,r));ell(-r*.32,-r*.35,r*.28,r*.27,'#ffffff8c');ell(r*.25,r*.31,r*.24,r*.23,d)}
 else if(p.kind==='popcorn'){for(let j=0;j<4;j++)ell(Math.sin(j*2)*r*.5,Math.cos(j*2)*r*.42,r*.63,r*.53,j%2?'#fff4c7':c)}
 else if(p.kind==='confetti'){rr(-r*.5,-r*.3,r,r*.65,2,c)}
 else{ell(0,0,r*.85,r*1.25,grad(c,d,-r,r));ell(-r*.25,-r*.55,r*.3,r*.35,'#ffffff59')}
 ctx.restore()}
function particlesDraw(){for(let p of particles)part(p)}
function gooStream(x,y,duration){if(!dirty||timer<.15)return;let t=timer-.15,grow=clamp(t/.65,0,1),fade=clamp((3.12-t)/.6,0,1);if(fade<=0)return;let end=lerp(y+10,FEET-68,grow),base=20+Math.sin(clock*15)*5;
 if(['goo','boba'].includes(current.kind)){
  ctx.save();ctx.globalAlpha=fade;ctx.lineJoin='round';ctx.lineCap='round';
  for(let i=-2;i<=2;i++){let xx=x+i*13,off=Math.sin(clock*14+i)*12;ctx.beginPath();ctx.moveTo(xx,y);ctx.bezierCurveTo(xx+off+12,y+90,xx-off-32,end-70,xx+off*.5,end);ctx.strokeStyle=i%2?current.dark:current.color;ctx.lineWidth=base+5-i*i*2;ctx.stroke();if(i%2===0){ctx.strokeStyle='#ffffff4a';ctx.lineWidth=4;ctx.stroke()}}
  ctx.restore();
 }else if(current.kind==='ramen'){
  ctx.save();ctx.globalAlpha=fade;for(let i=0;i<8;i++){ctx.beginPath();let xx=x+Math.sin(i*2)*24;ctx.moveTo(xx,y);ctx.bezierCurveTo(xx+40*Math.sin(clock*4+i),y+105,xx-48*Math.cos(clock*5+i),end-80,xx+Math.cos(i*3)*39,end);ctx.strokeStyle=i%3?current.color:'#ffeaba';ctx.lineWidth=i%2?5:7;ctx.stroke()}ctx.restore();
 }else{
  ctx.save();ctx.globalAlpha=fade*.82;for(let i=0;i<5;i++){let xx=x+Math.sin(i*2.2)*36;ctx.strokeStyle=current.kind==='meatball'?'#e87651':current.kind==='pizza'?'#ffcb62':current.color;ctx.lineWidth=3+i%2*2;ctx.beginPath();ctx.moveTo(xx,y);ctx.quadraticCurveTo(xx+12,y+110,xx-22,end);ctx.stroke()}ctx.restore();
 }
}
function splatterCoat(){if(mode!=='drop'||!dirty)return;const x=X[selection],t=clamp((timer-.5)/1.5,0,1);ctx.save();ctx.globalAlpha=t*.94;ell(x,606,69+45*t,10+16*t,current.dark);ell(x-35,601,35+15*t,9+13*t,current.color);ell(x+40,606,38+20*t,10+12*t,current.color);for(let i=0;i<11;i++){let v=i*17.37;ell(x+Math.sin(v)*110,600+Math.cos(v)*12,2+(i%4)*2,3+(i%3)*2,current.color)}ctx.restore()}
function drawPlay(){canvasBg();let spinning=mode==='spin',suspense=mode==='suspense',pouring=mode==='drop',result=mode==='result';
 // ground shadows and bucket cables
 for(let i=0;i<X.length;i++){floorShadow(X[i]);const hot=selection===i;if(hot)ell(X[i],588,112,38,radial(X[i],590,116,'#ffdf7973','#ffcf5c00'));drawBucket(X[i],PY,hot,hot&&pouring?(-1.22*Math.min(1,Math.max(0,(timer-.06)/.4)))*(1-clamp((timer-2.7)/.38,0,1)):0,i);
  pill(String(i+1).padStart(2,'0'),X[i],441,70,hot?'#fff4bd':'#bcd6f9',hot?'#4d3c62':'#162445');}
 header();txt(`${current.name} ... OR NOTHING?`,600,148,38,C.yellow,900,true);txt('THREE BUCKETS  •  TWO MESSY  •  ONE EMPTY',600,187,17,'#e2e4ff');
 const x=X[selection],walkT=spinning?Math.sin(clock*17)*6:0;
 splatterCoat();
 heroDraw(x+walkT,FEET,1.27,heroes[hero],1,pouring&&dirty?clamp((timer-.45)/1.3,0,1):result&&dirty?1:0);
 // falling content is placed ON TOP of the character, not behind it
 if(pouring&&dirty){const src=dropSource();gooStream(src.x,src.y,timer);}
 particlesDraw();
 if(mode==='play'){
  rr(235,615,730,49,12,'#111a3bd9','#b7d3f37a');txt('← → PICK    SPACE ▶ DROP    ↓ ▶ RANDOMIZE',600,640,21,'#d8ffee');
  txt('YOU PICK THE BUCKET!  OR PRESS ↓ FOR SURPRISE MODE',600,527,18,'#fff4d2');
  txt('↑ CYCLE MATH GRADE',600,560,14,'#c8e8fc');
 }
 if(spinning){rr(344,513,512,72,15,'#252147e6','#fce0a8',3);txt('🎲  RANDOMIZING YOUR SPOT...',600,549,24,'#fff5ca');}
 if(suspense){fill(0,0,W,H,'#0c0a25b0');txt('UH OH... HERE IT COMES!',600,176,43,C.pink,900,true);txt(String(Math.max(1,Math.ceil(2.05-timer))),600,329,141,C.white,900,true);txt('DUM • DUM • DUUUUM',600,472,25,C.yellow,900,true);}
 if(pouring){rr(414,502,372,64,17,'#1d2245c8',dirty?'#ffb4a5':'#9af9de',2);txt(dirty?'OH NOOOOO!':'THE BUCKET IS EMPTY!',600,532,29,dirty?'#ffcdad':'#9dffe0',900,true);if(!dirty)txt('NO SPLASH THIS TIME!',600,584,21,'#e9ffdc');}
 if(result){fill(0,0,W,H,'#0b102c82');rr(260,210,680,300,24,'#161a39f2',dirty?'#ff9f9c':'#9effdf',4);txt(dirty?'YOU GOT COVERED!':'CLEAN ESCAPE!',600,264,51,dirty?'#ffc0a5':'#9effdf',900,true);txt(dirty?`${current.name} ALL OVER YOU!`:(usedRandom?'THE RANDOMIZER PICKED THE EMPTY ONE!':'YOU PICKED THE EMPTY BUCKET!'),600,337,23,C.white);txt(dirty?'ONE MATH QUESTION. ONE CHANCE.':`LEVEL ${cleared+1} SURVIVED — KEEP GOING!`,600,381,21,'#e8dafc');rr(390,428,420,55,13,dirty?'#b54d83':'#25766d','#ffffffba');txt(dirty?'SPACE  ▶  MATH RESCUE':'SPACE  ▶  NEXT LEVEL',600,456,23,'#fff9ec');}
 if(shake>0&&pouring){ctx.save();ctx.globalAlpha=clamp(shake/15,0,.5);fill(0,0,W,H,'#ffffff08');ctx.restore()}
}
function menuBg(){canvasBg();fill(0,0,W,H,'#12102bbc');for(let i=0;i<55;i++){let xx=(i*139+31)%1200,yy=(i*61+Math.sin(clock*1.3+i)*9)%675;ell(xx,yy,i%4?1.6:3,i%4?1.6:3,'#efdbff6e')}}
function menuCard(x,y,w,h,active){ctx.save();if(active){ctx.shadowColor='#b69dff';ctx.shadowBlur=27}rr(x,y,w,h,22,active?'#39326be8':'#1e2646ed',active?'#fff1b3':'#737fba',active?4:2);ctx.restore()}
function title(){menuBg();pill('THE INFINITE ARCADE ADVENTURE',600,62,371,'#fcd8ff');ctx.save();ctx.shadowColor='#ef8ccf';ctx.shadowBlur=34;txt('SPLASH',600,182,112,'#ffa8e1',900,true);ctx.restore();txt('OR PASS!',600,277,103,'#9ffff0',900,true);
 heroDraw(325,542,1.32,heroes[0],1,0,0);heroDraw(600,542,1.32,heroes[1],1,0,1);heroDraw(875,542,1.32,heroes[2],1,0,2);
 pill('3 BUCKETS  •  MATH RESCUES  •  ENDLESS WORLDS',600,576,565,C.yellow,'#282447');
 rr(396,605,408,57,14,'#8159d4','#dec7ff',3);txt('SPACE  ▶  LET’S PLAY!',600,634,27,C.white);if(best)txt('PERSONAL BEST: '+best+' LEVELS',600,92,17,C.mint)}
function chooseHero(){menuBg();txt('CHOOSE YOUR HERO',600,89,53,C.yellow,900,true);txt('THREE STARS. ONE VERY SPLASHY DESTINY.',600,143,20,C.blue);
 for(let i=0;i<3;i++){let x=189+i*278;menuCard(x,203,266,326,hero===i);rr(x+20,220,226,222,17,'#41416c99','#ffffff31');heroDraw(x+133,429,1.46,heroes[i],1,0,i);txt(heroes[i].name,x+133,472,33,hero===i?C.yellow:C.white);txt(heroes[i].tag,x+133,508,15,'#b9caff')}
 txt('← → SELECT A CHARACTER     •     SPACE TO CONTINUE',600,613,22,'#e8e9ff')}
function intro(){menuBg();pill(`WORLD ${world+1}  •  LEVEL ${cleared+1}`,600,97,253,C.yellow);txt(stage().name,600,209,69,stage().accent,900,true);txt(world===0?'FIRST STOP: THE SOCCER STADIUM':world===1?'NEXT STOP: AN ALL-NEW RACETRACK':`NEW WORLD UNLOCKED!  ${stage().tag}`,600,273,23,C.white);
 txt('ONE EMPTY BUCKET. TWO MESSY. YOU PICK!',600,321,21,C.yellow);
 for(let i=0;i<3;i++){ctx.save();ctx.translate(445+i*155,389);ctx.scale(.65,.65);drawBucket(0,0,i===1,0,i);ctx.restore()}
 txt('← → CHOOSE  •  ↓ RANDOMIZER  •  SPACE TO GO',600,526,23,C.mint);
 rr(405,572,390,64,15,'#7762d0','#eadcff',3);txt('SPACE  ▶  ENTER WORLD',600,603,26,C.white)}
function gameOver(){menuBg();rr(218,130,765,439,25,'#311d3ded','#ff8baf',4);txt('GAME OVER!',600,208,79,C.pink,900,true);txt('This run has ended. You can try again.',600,278,22,C.white);
 txt(`LEVELS CLEARED: ${cleared}`,600,355,37,C.yellow);txt(`PERSONAL BEST: ${best}`,600,402,31,C.mint);
 rr(356,464,488,65,14,'#ac528f','#fff0de',3);txt('SPACE  ▶  START OVER',600,497,26,C.white);
 txt('← → CHANGE HERO ON THE NEXT RUN',600,594,16,C.blue)}
function breakScene(){canvasBg();fill(0,0,W,H,'#110d2888');let t=clamp(timer/3.8,0,1),stretch=1+11*Math.pow(clamp(t/.8,0,1),1.4);
 if(t>.35){ctx.save();ctx.lineWidth=4;ctx.strokeStyle='#ffeac0';for(let i=0;i<13;i++){let xx=600+(i-6)*55,yy=20+Math.sin(i*32)*18;line(600,-25,xx,yy+i%2*22,'#fff2c6',3);ell(xx,yy,4+i%4,4+i%4,'#ffd6a0')}ctx.restore()}
 heroDraw(600,682,2.2,heroes[hero],stretch,0);
 if(t>.58){for(let i=0;i<25;i++){let xx=(i*239+clock*40)%1200,yy=(i*57+clock*70)%350;rr(xx,yy,7+i%5,8+i%6,3,i%2?'#ffdfae':'#a6fdf0')}}
 rr(203,45,794,156,23,'#151932eb','#dfaeff',4);txt('LEGENDARY LEG GROWTH!',600,105,48,C.yellow,900,true);txt(t>.56?'YOU BROKE THROUGH THE GAME CEILING!':'UP... UP... AND AWAY!',600,155,25,C.mint);
 txt('NEXT WORLD INCOMING!',600,602,26,C.pink,900,true)}
function shift(n){if(mode==='hero'){hero=(hero+n+3)%3;audio.tick()}
 else if(mode==='grade'){grade=clamp(grade+n,1,3);audio.tick()}
 else if(mode==='play'){selection=(selection+n+X.length)%X.length;audio.tick()}
 else if(mode==='math'){answer=clamp(answer+n,0,2);audio.tick()}}
function changeGrade(n){}
function action(){audio.unlock();if(mode==='title'){mode='hero';audio.musicOn(true);audio.confirm()}
 else if(mode==='hero'){freshRun();audio.confirm()}
 else if(mode==='grade'){freshRun();audio.confirm()}
 else if(mode==='intro'){mode='play';timer=0;audio.musicOn(true);audio.confirm()}
 else if(mode==='play')startReveal();
 else if(mode==='result'){mode='waiting';audio.musicOn(false);host.finish({won:true,level:cleared+1,title:dirty?'Splash!':'Stayed dry!',description:dirty?'The '+current.name.toLowerCase()+' covered your hero. Shared math practice helps you continue.':'You stayed dry. Continue your endless run.'})}

 else if(mode==='gameover'){freshRun();audio.musicOn(true);audio.confirm()}
 else if(mode==='break'&&timer>3.15)nextArena()}
function tick(dt){clock+=dt;shake=Math.max(0,shake-36*dt);
 if(mode==='spin'){timer+=dt; // roulette walks quickly across all three buckets and settles randomly
  if(timer<1.48){let idx=Math.floor((timer*10+timer*timer*1.3));selection=idx%3;}
  else if(timer<1.7){selection=(Math.floor(timer*6)%3)}
  else{let opts=X.map((_,i)=>i).filter(i=>i!==lastPick);selection=pick(opts);lastPick=selection;startReveal();}}
 else if(mode==='suspense'){timer+=dt;if(timer>=2.15)startPour()}
 else if(mode==='drop'){timer+=dt;if(dirty){stain=clamp((timer-.35)/1.65,0,1);
   if(timer<2.8){dropAccum+=dt;while(dropAccum>.041){dropAccum-=.041;const s=dropSource();spawnDrop(s.x+rand(-15,15),s.y+rand(0,22),current.kind,current.kind==='goo'?3:4)}}
   if(timer>.9&&timer<2.4&&Math.random()<dt*28){let xx=X[selection]+rand(-35,35);spawnDrop(xx,FEET-208,current.kind,1)}
  }
  if(timer>(dirty?3.42:2.05)){mode='result';timer=0;audio.musicOn(true)} }
 else if(mode==='break'){timer+=dt;if(timer>3.95)nextArena()}
 for(let i=particles.length-1;i>=0;i--){let p=particles[i];p.x+=p.vx*dt;p.y+=p.vy*dt;p.vy+=p.grav*dt;p.rot+=p.vr*dt;p.life-=dt;if(p.y>636){if(p.kind!=='confetti'&&Math.random()<.25&&p.vy<470){p.y=629;p.vy=-Math.abs(p.vy)*.3;p.vx*=.65}else p.life=0}if(p.life<=0)particles.splice(i,1)}
}
class ArcadeAudio{
 constructor(){this.ctx=null;this.on=false;this.muted=false;this.step=0;this.next=0;this.interval=null}
 unlock(){if(!this.ctx){try{const A=window.AudioContext||window.webkitAudioContext;this.ctx=new A();this.master=this.ctx.createGain();this.master.gain.value=.58;this.master.connect(this.ctx.destination);this.music=this.ctx.createGain();this.music.gain.value=0;this.music.connect(this.master);this.fx=this.ctx.createGain();this.fx.gain.value=.9;this.fx.connect(this.master);this.next=this.ctx.currentTime+.06;this.interval=setInterval(()=>this.schedule(),35)}catch(e){return}}if(this.ctx.state==='suspended')this.ctx.resume()}
 note(n,t,d=.13,amp=.04,type='triangle',cut=1600,bus=this.music){if(!this.ctx||this.muted)return;let o=this.ctx.createOscillator(),f=this.ctx.createBiquadFilter(),g=this.ctx.createGain();o.type=type;o.frequency.setValueAtTime(440*Math.pow(2,(n-69)/12),t);f.type='lowpass';f.frequency.value=cut;g.gain.setValueAtTime(.0001,t);g.gain.exponentialRampToValueAtTime(Math.max(.0003,amp),t+.009);g.gain.exponentialRampToValueAtTime(.0001,t+d);o.connect(f);f.connect(g);g.connect(bus);o.start(t);o.stop(t+d+.02)}
 kick(t){if(!this.ctx||this.muted)return;let o=this.ctx.createOscillator(),g=this.ctx.createGain();o.type='sine';o.frequency.setValueAtTime(140,t);o.frequency.exponentialRampToValueAtTime(40,t+.11);g.gain.setValueAtTime(.2,t);g.gain.exponentialRampToValueAtTime(.0001,t+.2);o.connect(g);g.connect(this.music);o.start(t);o.stop(t+.2)}
 noise(t,d=.06,amp=.033,high=1800,bus=this.music){if(!this.ctx||this.muted)return;let b=this.ctx.createBuffer(1,Math.ceil(this.ctx.sampleRate*d),this.ctx.sampleRate),a=b.getChannelData(0);for(let i=0;i<a.length;i++)a[i]=Math.random()*2-1;let s=this.ctx.createBufferSource(),f=this.ctx.createBiquadFilter(),g=this.ctx.createGain();s.buffer=b;f.type='bandpass';f.frequency.value=high;f.Q.value=.75;g.gain.setValueAtTime(amp,t);g.gain.exponentialRampToValueAtTime(.0001,t+d);s.connect(f);f.connect(g);g.connect(bus);s.start(t);s.stop(t+d)}
 schedule(){if(!this.ctx||!this.on||this.muted)return;let beat=60/156,stepTime=beat/4,progress=[[48,55,60,64],[43,50,55,59],[45,52,57,60],[41,48,53,57]],riff=[[64,67,69,72,69,67,64,67],[67,71,74,72,71,67,69,71],[69,72,76,74,72,69,67,69],[65,69,72,69,67,65,64,67]];
 if(this.next<this.ctx.currentTime-.12)this.next=this.ctx.currentTime+.025;
 while(this.next<this.ctx.currentTime+.14){let i=this.step%16,bar=Math.floor(this.step/16)%4,ch=progress[bar],t=this.next;
 if([0,6,8,14].includes(i))this.kick(t);
 if(i===4||i===12){this.noise(t,.11,.10,1100);this.note(46,t,.09,.065,'triangle',500)}
 if(i%2===0)this.noise(t,.028,.014,i===0?2200:2800);
 if([0,3,6,8,11,14].includes(i))this.note(ch[0]-12+(i===11?7:0),t,.14,.16,'sawtooth',470);
 if(i===0||i===8){for(let j=1;j<4;j++)this.note(ch[j]+12,t,.26,.028,'triangle',1150)}
 if(i%2===0){let index=i/2,m=riff[bar][index];this.note(m,t,i===6?.23:.12,.059,'triangle',1450);if(i===6)this.note(m-12,t,.2,.026,'sine',750)}
 if(i===15)this.note(riff[bar][7]-2,t,.073,.025,'triangle',900);
 this.step++;this.next+=stepTime;}
 }
 musicOn(enabled){this.on=enabled;if(!this.ctx)return;let t=this.ctx.currentTime;this.music.gain.cancelScheduledValues(t);this.music.gain.setTargetAtTime(enabled?1:0,t,enabled?.065:.016);if(enabled)this.next=t+.045}
 tone(freq,d=.13,vol=.10,type='triangle',slide=1){if(!this.ctx||this.muted)return;let t=this.ctx.currentTime,o=this.ctx.createOscillator(),g=this.ctx.createGain(),f=this.ctx.createBiquadFilter();o.type=type;o.frequency.setValueAtTime(freq,t);o.frequency.exponentialRampToValueAtTime(Math.max(25,freq*slide),t+d);f.type='lowpass';f.frequency.value=1200;g.gain.setValueAtTime(vol,t);g.gain.exponentialRampToValueAtTime(.0001,t+d);o.connect(f);f.connect(g);g.connect(this.fx);o.start(t);o.stop(t+d+.02)}
 tick(){this.tone(340,.075,.04,'sine',1.2)}confirm(){this.tone(345,.14,.09,'triangle',1.5)}whoop(){this.tone(290,.38,.10,'triangle',1.75)}
 win(){this.tone(340,.2,.14,'triangle',1.34);later(()=>this.tone(450,.3,.11,'triangle',1.4),130)}
 error(){this.tone(192,.55,.23,'sawtooth',.47);if(this.ctx)this.noise(this.ctx.currentTime,.37,.13,540,this.fx)}
 splat(){this.tone(135,.52,.34,'sawtooth',.42);if(this.ctx){this.noise(this.ctx.currentTime,.42,.25,570,this.fx);later(()=>this.tone(108,.45,.18,'triangle',.72),180)}}
 suspense(){for(let i=0;i<3;i++){later(()=>{if(!this.ctx)return;this.tone(150-i*15,.3,.21,'sine',.78);this.noise(this.ctx.currentTime,.20,.095,450,this.fx)},i*620)}}
 breakSound(){this.tone(115,.92,.3,'sawtooth',.44);if(this.ctx)this.noise(this.ctx.currentTime,.7,.18,650,this.fx)}
 mute(){this.muted=!this.muted;if(this.ctx){this.master.gain.value=this.muted?0:.58;if(!this.muted)this.next=this.ctx.currentTime+.04}return this.muted}
}
const audio=new ArcadeAudio();
function render(ms){if(!render.prev)render.prev=ms;let dt=Math.min((ms-render.prev)/1000,.045);render.prev=ms;if(!hostPaused)tick(dt*(mode==='drop'?1900/host.config.splashMs:1));ctx.clearRect(0,0,W,H);ctx.save();if(shake&&mode==='drop')ctx.translate(rand(-shake,shake),rand(-shake/2,shake/2));
 if(mode==='title')title();else if(mode==='hero')chooseHero();else if(mode==='intro')intro();else if(['play','spin','suspense','drop','result'].includes(mode))drawPlay();else if(mode==='gameover')gameOver();else if(mode==='break')breakScene();
 if(['mathwin'].includes(mode))particlesDraw();if(host.config.revealSafe&&mode==='play')txt('SAFE',X[safe],140,25,C.mint);ctx.restore();frame(render)}
function key(k){if(hostPaused)return;if(k==='ArrowLeft')shift(-1);else if(k==='ArrowRight')shift(1);else if(k==='ArrowUp')changeGrade(1);else if(k==='ArrowDown'){if(mode==='play'){audio.unlock();startSpin()}else changeGrade(-1);}else if(k==='Space'||k==='Enter')action()}
listen('keydown',e=>{if(mode==='waiting'||/INPUT|TEXTAREA/.test(e.target.tagName))return;if(['Space','ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Enter'].includes(e.code)){e.preventDefault();if(!e.repeat)key(e.code)}});
for(let [id,k] of [['left','ArrowLeft'],['right','ArrowRight'],['up','ArrowUp'],['down','ArrowDown'],['go','Space']])document.getElementById(id).addEventListener('pointerdown',e=>{e.preventDefault();key(k);canvas.focus()});
document.getElementById('sound').addEventListener('click',()=>{audio.unlock();soundEnabled=!audio.mute();setIconLabel(document.getElementById('sound'),'volume',soundEnabled?'SOUND ON':'SOUND OFF');document.getElementById('sound').setAttribute('aria-pressed',String(soundEnabled));canvas.focus()});
canvas.addEventListener('pointerdown',e=>{if(hostPaused)return;let b=canvas.getBoundingClientRect(),x=(e.clientX-b.left)*W/b.width,y=(e.clientY-b.top)*H/b.height;
 if(mode==='hero'&&y>190&&y<540){hero=clamp(Math.floor((x-189)/278),0,2);audio.tick()}
 else if(mode==='grade'&&y>195&&y<530){grade=clamp(Math.floor((x-161)/297)+1,1,3);audio.tick()}
 else if(mode==='math'&&y>397&&y<513){answer=clamp(Math.floor((x-198)/277),0,2);audio.tick()}
 else if(mode==='play'){selection=Math.max(0,Math.min(X.length-1,Math.round((x-X[0])/(X[1]-X[0]))));}canvas.focus()});
makeEvent();frame(render);


document.getElementById('up').hidden=true;document.getElementById('down').setAttribute('aria-label','Randomize');root.querySelector('.footer').textContent='Left / right or tap a bucket to choose. Down randomizes. Space confirms. Shared parent math settings apply.';
this.isPlaying=()=>mode==='play'&&!hostPaused;this.pause=()=>{if(mode!=='play'||hostPaused)return false;hostPaused=true;audio.musicOn(false);return true};this.resume=()=>{hostPaused=false;audio.musicOn(true)};this.next=()=>{nextEvent()};this.restart=()=>{freshRun()};this.snapshot=()=>({level:cleared+1,mode,selection,safe,bucketCount:X.length,usedRandom,splashMs:host.config.splashMs,revealSafe:host.config.revealSafe,hazard:current.kind,particles:particles.length,best});this.unmount=()=>{alive=false;cancelAnimationFrame(raf);listeners.forEach(([t,f])=>window.removeEventListener(t,f));timers.forEach(clearTimeout);clearInterval(audio.interval);audio.ctx?.close();mount.replaceChildren()};
}
run.call(this,scopeDocument);
}
}
