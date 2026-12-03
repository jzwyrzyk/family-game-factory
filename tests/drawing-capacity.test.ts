import assert from 'node:assert/strict';
import {test} from 'node:test';
import {build} from 'esbuild';
import {chromium} from 'playwright';
import {PaperHistory,parseSheet,maxMarks,maxPoints,maxPointsPerMark,maxSheetBytes,type Sheet,type Mark} from '../src/drawing/workspace-engine';

const fill=(color:string):Mark=>({tool:'fill',color,size:12,points:[{x:450,y:280}]});

test('a small drawing can be recolored repeatedly, then drawn on and undone',()=>{
  const history=new PaperHistory();
  for(let i=0;i<80;i++)history.apply({...history.sheet,marks:[...history.sheet.marks,fill(i%2?'#123456':'#abcdef')]});
  const before=history.sheet;
  history.apply({...before,marks:[...before.marks,{tool:'brush',color:'#ffffff',size:12,points:[{x:40,y:40},{x:80,y:80}]}]});
  assert.equal(history.sheet.marks.length,81);
  history.undo();assert.deepEqual(history.sheet,before);
  history.redo();assert.equal(history.sheet.marks.at(-1)?.tool,'brush');
  assert.equal(parseSheet(history.sheet),history.sheet);
});

test('editable capacity is bounded without a separate lifetime Fill count',()=>{
  const sheet:Sheet={version:1,transparent:true,marks:Array.from({length:maxMarks},()=>fill('#123456'))};
  assert.equal(parseSheet(sheet).marks.length,maxMarks);
  assert.throws(()=>parseSheet({...sheet,marks:[...sheet.marks,fill('#abcdef')]}));
  const points=Array.from({length:maxPointsPerMark},(_,i)=>({x:i%900,y:i%560}));
  const dense:Sheet={version:1,transparent:true,marks:Array.from({length:maxPoints/maxPointsPerMark},()=>({tool:'brush',color:'#123456',size:12,points}))};
  assert.equal(parseSheet(dense).marks.length,8);
  assert.throws(()=>parseSheet({...dense,marks:[...dense.marks,fill('#abcdef')]}),/detail/);
  const precise=points.map(()=>({x:123.12345678901234,y:234.23456789012345,p:.12345678901234567}));
  const over={...dense,marks:dense.marks.map(mark=>({...mark,points:precise}))};
  assert.ok(new TextEncoder().encode(JSON.stringify(over)).length>maxSheetBytes);
  assert.throws(()=>parseSheet(over),/detail/,'source bound must reject before PNG promotion, without weakening image storage');
});

test('new sheets are clear; historical opaque paper remains opaque',()=>{
  assert.equal(new PaperHistory().sheet.transparent,true);
  const old:Sheet={version:1,transparent:false,marks:[fill('#ffffff')]};
  assert.equal(new PaperHistory(old).sheet.transparent,false);
});

test('cached Fill replay preserves merging boundaries, isolated regions and pixels',async()=>{
  const bundle=await build({stdin:{contents:'export * from "./src/drawing/workspace-engine";',resolveDir:process.cwd()},bundle:true,write:false,format:'iife',globalName:'paper',platform:'browser'});
  const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,headless:true,args:['--no-sandbox']});
  try{
    const page=await browser.newPage();await page.addScriptTag({content:'window.__name = (fn) => fn;'});await page.addScriptTag({content:bundle.outputFiles[0].text});
    const result=await page.evaluate(()=>{
      const p=(window as any).paper;
      const canvas=()=>{const c=document.createElement('canvas');c.width=900;c.height=560;return c;};
      const makeFill=(color:string,x=450,y=280)=>({tool:'fill',color,size:12,points:[{x,y}]});
      const marks=[makeFill('#000000'),{tool:'rectangle',color:'#ff0000',size:20,points:[{x:200,y:100},{x:700,y:450}]},makeFill('#00ff00'),makeFill('#ff0000'),makeFill('#0000ff'),makeFill('#ffff00',10,10),makeFill('#ff00ff',10,10),makeFill('#00ffff'),makeFill('#00ffff')];
      const expected=canvas(),actual=canvas(),reference=expected.getContext('2d')!,cached=actual.getContext('2d')!;
      for(const mark of marks)p.renderMark(reference,mark,true);
      p.renderPaper(cached,{version:1,transparent:true,marks});
      const a=cached.getImageData(0,0,900,560).data,b=reference.getImageData(0,0,900,560).data;
      let mismatches=0;for(let i=0;i<a.length;i++)if(a[i]!==b[i])mismatches++;
      const same=p.fillWouldChange(cached,{x:450,y:280},'#00ffff'),different=p.fillWouldChange(cached,{x:450,y:280},'#abcdef');
      const batch={version:1,transparent:true,marks:Array.from({length:p.maxMarks},(_,i)=>makeFill(i%2?'#123456':'#abcdef'))};
      const start=performance.now();p.renderPaper(cached,batch);const milliseconds=performance.now()-start;
      return {mismatches,same,different,milliseconds,center:[...cached.getImageData(450,280,1,1).data]};
    });
    assert.equal(result.mismatches,0,'safe region reuse must match a fresh flood at every channel');
    assert.equal(result.same,false);assert.equal(result.different,true);
    assert.deepEqual(result.center,[18,52,86,255]);
    assert.ok(result.milliseconds<15000,`maximum repeated fills replay within existing native verifier budget (${Math.round(result.milliseconds)} ms)`);
  }finally{await browser.close();}
});

test('abandoned artwork opens close late handles and cannot apply a late schema upgrade', async t => {
  t.mock.timers.enable({apis:['setTimeout']});
  const {openLocalDatabase} = await import('../src/storage/indexed-operation');
  const close = t.mock.fn(), abort = t.mock.fn(), upgrade = t.mock.fn();
  for (const blocked of [false,true]) {
    const request = {result:{close}, transaction:{abort}} as unknown as IDBOpenDBRequest;
    const opened = openLocalDatabase(request, upgrade, 'reopen');
    if (blocked) request.onblocked!.call(request, {} as IDBVersionChangeEvent);
    else t.mock.timers.tick(15_000);
    await assert.rejects(opened, /reopen/);
    request.onupgradeneeded!.call(request, {} as IDBVersionChangeEvent);
    request.onsuccess!.call(request, {} as Event);
  }
  assert.equal(close.mock.callCount(),2);
  assert.equal(abort.mock.callCount(),2);
  assert.equal(upgrade.mock.callCount(),0);
});

test('a stalled artwork transaction is aborted and cannot report saved from a late completion',async t=>{
  t.mock.timers.enable({apis:['setTimeout']});
  const {completeLocalTransaction} = await import('../src/storage/indexed-operation');
  const abort = t.mock.fn();
  const tx = {abort} as unknown as IDBTransaction;
  let finish!: (value:string)=>void;
  const operation = completeLocalTransaction(tx,()=>new Promise<string>(resolve=>{finish=resolve;}),'unconfirmed');
  t.mock.timers.tick(15_000);
  await assert.rejects(operation,/unconfirmed/);
  assert.equal(abort.mock.callCount(),1);
  finish('saved');
  tx.oncomplete!.call(tx,{} as Event);
  await assert.rejects(operation,/unconfirmed/);
  const retry = {abort} as unknown as IDBTransaction;
  const committed = completeLocalTransaction(retry,()=> 'confirmed','unconfirmed');
  retry.oncomplete!.call(retry,{} as Event);
  assert.equal(await committed,'confirmed');
});
