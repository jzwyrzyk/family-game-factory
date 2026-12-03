import test from 'node:test';
import assert from 'node:assert/strict';
import {installParentGuidance,hasParentGuidance,learnerHeaders} from '../src/family-beta/guidance';

test('a delayed supervised start cannot revive authority after End, profile round trip, or page hide',async()=>{
 const previous={window:globalThis.window,document:globalThis.document,fetch:globalThis.fetch};
 const nodes=new Map<string,any>();
 const node=()=>({id:'',hidden:false,disabled:false,textContent:'',innerHTML:'',className:'',onclick:null as any,setAttribute(){},append(value:any){nodes.set(value.id,value);},prepend(value:any){nodes.set(value.id,value);},querySelector(selector:string){return nodes.get(selector.slice(1));}});
 for(const id of ['parentPanel-settings','page-studio','parentGuidanceStatus','parentGuidanceStart','parentGuidanceEnd'])nodes.set(id,node());
 let profile='early-one';const window=new EventTarget() as any;window.FG={store:{current:()=>({id:profile,grade:-1})}};
 Object.assign(globalThis,{window,document:{documentElement:{dataset:{privateBeta:'true',parentGuidance:'true'}},getElementById:(id:string)=>nodes.get(id),createElement:()=>node()}});
 let resolveStart:(response:Response)=>void=()=>{};
 globalThis.fetch=(async(_url:unknown,init:RequestInit)=>JSON.parse(String(init.body)).supervise?new Promise<Response>(resolve=>{resolveStart=resolve;}):new Response(JSON.stringify({ended:true}),{status:200})) as typeof fetch;
 try{
  installParentGuidance();
  assert.equal(nodes.has('builderConnection'),false,'The remote builder is deliberately not installed.');
  assert.equal(nodes.has('parentGuidance'),true,'Local Parent settings must contain guidance before remote configuration arrives.');
  for(const stop of ['end','profile','pagehide']){
   const pending=nodes.get('parentGuidanceStart').onclick();
   if(stop==='end')await nodes.get('parentGuidanceEnd').onclick();
   if(stop==='profile'){window.dispatchEvent(new Event('factory-profile-changing'));profile='other';window.dispatchEvent(new Event('factory-profile'));profile='early-one';window.dispatchEvent(new Event('factory-profile'));}
   if(stop==='pagehide')window.dispatchEvent(new Event('pagehide'));
   resolveStart(new Response(JSON.stringify({token:'synthetic-grant',profileId:profile,expiresAt:Date.now()+60000}),{status:200}));await pending;
   assert.equal(hasParentGuidance(profile),false,stop+' must invalidate the in-flight grant');
  }
  globalThis.fetch=async()=>new Response(JSON.stringify({token:'only-for-this-tab',profileId:profile,expiresAt:Date.now()+60000}));
  await nodes.get('parentGuidanceStart').onclick();
  assert.equal(hasParentGuidance(profile),true);
  globalThis.fetch=async()=>{throw new TypeError('Connection lost');};
  await nodes.get('parentGuidanceEnd').onclick();
  assert.equal(hasParentGuidance(profile),false);
  assert.equal(nodes.get('parentGuidanceEnd').hidden,false);
  assert.equal(nodes.get('parentGuidanceStart').hidden,true);
  assert.match(nodes.get('parentGuidanceStatus').textContent,/retry to confirm/);
  globalThis.fetch=async()=>new Response(JSON.stringify({ended:true}));
  await nodes.get('parentGuidanceEnd').onclick();
  assert.equal(nodes.get('parentGuidanceEnd').hidden,true);
  assert.equal(nodes.get('parentGuidanceStart').hidden,false);
 }finally{window.dispatchEvent(new Event('pagehide'));Object.assign(globalThis,previous);}
});

test('guidance warns before expiry, drops stale authority and requires an explicit new session',async()=>{
 const previous={window:globalThis.window,document:globalThis.document,fetch:globalThis.fetch},clock=Date.now;
 const nodes=new Map<string,any>();
 const node=()=>({id:'',hidden:false,disabled:false,textContent:'',innerHTML:'',className:'',onclick:null as any,setAttribute(){},append(value:any){nodes.set(value.id,value);},prepend(value:any){nodes.set(value.id,value);},querySelector(selector:string){return nodes.get(selector.slice(1));}});
 for(const id of ['parentPanel-settings','page-studio','parentGuidanceStatus','parentGuidanceStart','parentGuidanceEnd'])nodes.set(id,node());
 let now=clock(),calls=0;Date.now=()=>now;
 const window=new EventTarget() as any;window.FG={store:{current:()=>({id:'early-one',grade:-1})}};
 Object.assign(globalThis,{window,document:{documentElement:{dataset:{privateBeta:'true',parentGuidance:'true'}},getElementById:(id:string)=>nodes.get(id),createElement:()=>node()}});
 globalThis.fetch=(async()=>{calls++;return new Response(JSON.stringify({token:'synthetic-grant',profileId:'early-one',expiresAt:now+60000}),{status:200});}) as typeof fetch;
 try{
  installParentGuidance();await nodes.get('parentGuidanceStart').onclick();
  assert.equal(hasParentGuidance('early-one'),true);
  assert.match(nodes.get('parentGuidanceStatus').textContent,/Less than two minutes/);
  assert.match(nodes.get('guidedCreationTogether').textContent,/ends soon/);
  now+=61000;
  const headers=new Headers({'X-Jems-Parent-Guidance':'stale'});learnerHeaders(headers,'early-one');
  assert.equal(headers.has('X-Jems-Parent-Guidance'),false);
  assert.equal(hasParentGuidance('early-one'),false);
  assert.equal(nodes.get('parentGuidanceStart').hidden,false);
  assert.match(nodes.get('parentGuidanceStatus').textContent,/Saved local work stays here/);
  assert.equal(calls,1,'Warning and expiry never extend authority or repeat paid work.');
  await nodes.get('parentGuidanceStart').onclick();assert.equal(calls,2);assert.equal(hasParentGuidance('early-one'),true);
 }finally{window.dispatchEvent(new Event('pagehide'));Date.now=clock;Object.assign(globalThis,previous);}
});
