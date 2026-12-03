const assert=require('node:assert/strict');

/** One real reload with the usual load milestone. A renderer crash or refused
 * navigation is a failed observation; the old page is never used as proof. */
exports.reloadPreparedStudio=async function reloadPreparedStudio(page,phase,ready){
 const started=await page.evaluate(()=>performance.timeOrigin);
 const lifecycle=[],ongoing=new Map();
 const documentRequest=req=>req.isNavigationRequest()&&req.frame()===page.mainFrame();
 const request=req=>{ongoing.set(req,req.resourceType());if(documentRequest(req))lifecycle.push('document requested');};
 const done=req=>ongoing.delete(req);
 const response=res=>{if(documentRequest(res.request()))lifecycle.push('document response '+res.status());};
 const commit=frame=>{if(frame===page.mainFrame())lifecycle.push('document committed');};
 const dom=()=>lifecycle.push('DOMContentLoaded'),load=()=>lifecycle.push('load'),crash=()=>lifecycle.push('renderer crashed');
 const dialog=d=>lifecycle.push('dialog '+d.type());
 const observers={request,requestfinished:done,requestfailed:done,response,framenavigated:commit,domcontentloaded:dom,load,crash,dialog};
 for(const [event,handler] of Object.entries(observers))page.on(event,handler);
 try{
  const result=await page.reload();
  assert.ok(result?.ok(),'the fresh document must be served successfully');
  await ready();
  const next=await page.evaluate(()=>({started:performance.timeOrigin,kind:performance.getEntriesByType('navigation')[0]?.type,ready:document.readyState}));
  assert.notEqual(next.started,started,'the restored work must be read from a new document');
  assert.equal(next.kind,'reload');assert.equal(next.ready,'complete');
 }catch(error){
  const pending={};for(const type of ongoing.values())pending[type]=(pending[type]??0)+1;
  throw new Error('Prepared Studio reload failed '+JSON.stringify({phase,lifecycle,pending,engine:page.context().browser()?.browserType().name()}),{cause:error});
 }finally{for(const [event,handler] of Object.entries(observers))page.off(event,handler);}
};
