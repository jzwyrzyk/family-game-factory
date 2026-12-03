/** Exercise the isolated worker entry point with local Chromium and entirely synthetic artwork. */
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import {spawn} from 'node:child_process';
import {pixelGame} from './generated-art-fixtures';
import {validateCompiled,type GeneratedGame} from '../server/agent/generated';
import {validateQualityEvidence} from '../server/quality/game-quality';
import {neutralSlots} from '../server/sandbox/art-slots.cjs';

function run(game:GeneratedGame,captureQuality:boolean){
 const child=spawn(process.execPath,['server/sandbox/worker.cjs'],{
  env:{PATH:process.env.PATH,HOME:process.env.HOME,PLAYWRIGHT_BROWSERS_PATH:process.env.PLAYWRIGHT_BROWSERS_PATH,WORKER_BROWSER_PATH:process.env.CHROMIUM_PATH||process.env.WORKER_BROWSER_PATH||''},
  stdio:['pipe','pipe','inherit']
 });
 let text='';
 child.stdout.on('data',chunk=>{text+=chunk;});
 child.stdin.end(JSON.stringify({game,captureQuality}));
 return new Promise<any>((resolve,reject)=>{
  child.on('error',reject);child.on('close',code=>{
   if(code!==0)return reject(Error('Worker exited with '+code));
   try{resolve(JSON.parse(text));}catch(error){reject(error);}
  });
 });
}
async function main(){
 const game:GeneratedGame={...pixelGame(),artRoles:['obstacle','player']};
 delete game.assets;
 game.source=game.source.replace('twoColors','slot_player').replace("input.pressed.includes('right')","(input.pressed.includes('right')||input.tap)");
 // The obstacle enters after tick 180, beyond the short generic technical probe.
 game.source=game.source.replace('x:180','x:180,tick:0').replace('step(s,input){','step(s,input){s.tick++;')
  .replace("height:64}];","height:64},...(s.tick>=180?[{type:'image',assetId:'slot_obstacle',x:430,y:280,width:60,height:60}]:[])];");
 const ok=await run(game,true);
 assert.equal(ok.ok,true,ok.diagnostics);
 const tested=validateCompiled(game,ok.game),evidence=validateQualityEvidence(tested,ok.qualityEvidence);
 assert.equal(tested.compiled?.tests.artSlots,true);
 assert.deepEqual(evidence.sessions.map(s=>s.device).sort(),['desktop','tablet']);
 const tile=neutralSlots(tested).find(a=>a.id==='slot_player')!;
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||undefined,args:['--no-sandbox']});
 try{
  const page=await browser.newPage();await page.route('**/*',route=>route.abort());
  for(const shot of evidence.captures.filter(c=>c.phase==='initial')){
   const visible=await page.evaluate(async({capture,tile})=>{
    const [expected,shot]=await Promise.all([tile,capture].map(async data=>{
     const bitmap=await createImageBitmap(new Blob([Uint8Array.from(atob(data),c=>c.charCodeAt(0))],{type:'image/png'}));
     const canvas=new OffscreenCanvas(bitmap.width,bitmap.height),ctx=canvas.getContext('2d')!;
     ctx.drawImage(bitmap,0,0);bitmap.close();return ctx.getImageData(0,0,canvas.width,canvas.height).data;
    }));
    const counts=[0,0];
    const colors=[expected.slice(0,4),expected.slice(8*4,8*4+4)];
    for(let i=0;i<shot.length;i+=4){
     colors.forEach((color,id)=>{if(color.every((v,k)=>shot[i+k]===v))counts[id]++;});
    }
    return counts.every(n=>n>=64);
   },{capture:shot.data,tile:tile.data});
   assert.equal(visible,true,'ordinary '+shot.device+' provider capture contains both neutral tile colors');
  }
 }finally{await browser.close();}
 const unused=await run({...game,artRoles:['obstacle','player','vehicle']},true);
 assert.equal(unused.ok,false);assert.match(unused.diagnostics,/ART_SLOT_NOT_VISIBLE/);
 console.log('Role slot capture passed on desktop and touch. A missing selected role failed the worker gate.');
}
main().catch(error=>{console.error(error);process.exitCode=1;});
