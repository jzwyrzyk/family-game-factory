/* Synthetic IndexedDB/native+notebook recovery and actual preview Studio. */
const assert=require('node:assert/strict'),http=require('node:http');
const {build}=require('esbuild'),{chromium,webkit}=require('playwright');
async function checkRevisionSelection(page){
 const observations=await page.evaluate(async()=>{
  const owner='player1',adult='adult:11111111-2222-3333-4444-555555555555';
  let foreground=owner;
  const api=new studioTest.AsyncStudioGames(localStorage,{store:{current:()=>({id:foreground})}});
  const [project]=await api.list(owner);
  const revision=await api.revision(project.id,owner);
  if(api.cachedRevision(project.id,owner)?.id!==revision.id)throw Error('Missing foreground revision');
  foreground='player2';
  const otherPlayer=api.cachedRevision(project.id,owner)===undefined;
  foreground=owner;
  studioTest.setAdultWorkspace(adult);
  const otherWorkspace=api.cachedRevision(project.id,owner)===undefined;
  studioTest.setAdultWorkspace(null);

  // Hold delivery after a real native read finishes, then leave and reopen
  // the same profile. An old completion must not refill its new selection.
  const prototype=studioTest.NativeWorkspace.prototype,read=prototype.revision;
  let entered,release;
  const waiting=new Promise(resolve=>{entered=resolve;});
  const hold=new Promise(resolve=>{release=resolve;});
  prototype.revision=async function(...args){
   const value=await read.apply(this,args);
   entered();
   await hold;
   return value;
  };
  try{
   const pending=api.revision(project.id,owner).then(()=>false,error=>/Player changed/.test(error.message));
   await Promise.race([waiting,pending.then(()=>{throw Error('Native read ended before the profile change');})]);
   foreground='player2';window.dispatchEvent(new Event('factory-profile'));
   foreground=owner;window.dispatchEvent(new Event('factory-profile'));
   await api.ready(owner);
   release();
   const refused=await pending;
   const cleared=api.cachedRevision(project.id,owner)===undefined;
   const reopened=await api.revision(project.id,owner);
   return {otherPlayer,otherWorkspace,refused,cleared,reopened:reopened.id===revision.id};
  }finally{release();prototype.revision=read;}
 });
 assert.deepEqual(observations,{otherPlayer:true,otherWorkspace:true,refused:true,cleared:true,reopened:true});
 console.log('PASS foreground revision cache and pending read on profile return and workspace change');
}
(async()=>{
 const bundle=await build({stdin:{contents:`export * from './src/storage/native-workspace';export * from './src/storage/indexed-native';export * from './src/storage/indexed-notebook';export * from './src/storage/studio-native-transaction';export * from './src/studio/local-project';export * from './src/studio/notebook';export * from './src/studio/adapter';export * from './src/factory/workspace';export * from './src/storage/family-state';export * from './src/runtime/manifests';export * from './src/rewards/write-guard';export {setAdultWorkspace} from './src/adult-pilot/storage';`,resolveDir:process.cwd()},define:{'import.meta.env.MODE':'"storage-preview"'},bundle:true,write:false,format:'iife',globalName:'studioTest',platform:'browser'});
 const server=http.createServer((req,res)=>{res.setHeader('Content-Type',req.url==='/test.js'?'text/javascript':'text/html');res.end(req.url==='/test.js'?bundle.outputFiles[0].text:'<!doctype html><body><script src="/test.js"></script></body>');}).listen(0,'127.0.0.1');await new Promise(resolve=>server.listening?resolve():server.once('listening',resolve));let browser;
 try{
  browser=await (process.env.STORAGE_BROWSER==='webkit'?webkit:chromium).launch({...(process.env.STORAGE_BROWSER==='webkit'?{}:{executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']}),headless:true});const context=await browser.newContext(),page=await context.newPage();await page.goto(`http://127.0.0.1:${server.address().port}`);
  const checks=await page.evaluate(async()=>{
   const T=studioTest,owner='player1',profile={id:owner,name:'Synthetic',skills:{},stats:{},constructionStates:{}},data={version:1,profiles:[profile],feedback:[]};let current=profile;
   const host={store:{current:()=>current,data,save:()=>{localStorage.setItem(T.FAMILY_STATE_KEY,JSON.stringify(data));return true;}}};host.store.save();
   const legacy=new T.RevisionStore(localStorage),original=legacy.create(owner,'buckets','Original'),book=new T.StudioNotebook(localStorage),session=book.create(owner,'buckets','Original',original.id),raw=localStorage.getItem(T.WORKSPACE_KEY);
   const scope=await T.nativeScope(owner),indexed=await T.IndexedNativeStore.open(scope,()=>{});await indexed.migrateLegacy(raw);
   const create=(games,notebook)=>{const project=games.create(owner,'robot','Created in indexed Studio',T.defaults('robot'));return notebook.create(owner,'robot',project.name,project.id);};
   const created=await T.saveStudioProject(localStorage,host,owner,create);if(localStorage.getItem(T.WORKSPACE_KEY)!==raw)throw Error('Legacy authority changed');if((await indexed.project(created.projectId)).name!==created.name)throw Error('Native half missing');if(book.get(created.id,owner).projectId!==created.projectId)throw Error('Notebook half missing');
   const api=new T.AsyncStudioGames(localStorage,host);if((await api.revision(created.projectId,owner)).id!==(await indexed.project(created.projectId)).headId)throw Error('Actual adapter read stale legacy');
   // Local write failure leaves a durable native intent, then restart recovery
   // completes exact images once without recreating the native graph.
   let fail=true;const interrupted={getItem:k=>localStorage.getItem(k),removeItem:k=>localStorage.removeItem(k),setItem:(k,v)=>{if(fail&&k===T.STUDIO_KEY)throw Error('Synthetic quota');localStorage.setItem(k,v);}};
   let rejected=false;try{await T.saveStudioProject(interrupted,host,owner,create);}catch{rejected=true;}if(!rejected)throw Error('Interruption was not exposed');
   const beforeRecovery=await indexed.page(null,24);if(beforeRecovery.items.length!==3)throw Error('Native committed intent missing');fail=false;
   if(!await T.recoverStudioNative(indexed.records,localStorage,()=>{},owner,true))throw Error('Pending local half not recovered');if(await T.recoverStudioNative(indexed.records,localStorage,()=>{},owner,true))throw Error('Recovery repeated');if(book.list(owner).length!==3||(await indexed.page(null,24)).items.length!==3)throw Error('Recovery lost or duplicated records');
   // A completed native Keep also captures the notebook pointer and exact
   // construction state in the same recoverable operation.
   const base=await indexed.revision(original.id),candidate={id:'test-candidate',baseId:base.id,config:{...base.config,bucketCount:4},prompt:'Four buckets',summary:'Four buckets'};book.saveExperiment(session.id,owner,candidate);profile.constructionStates[candidate.id]={pieces:[{id:'exact'}]};host.store.save();
   await T.saveStudioProject(localStorage,host,owner,(games,notebook)=>{const kept=games.keep(owner,original.id,base.id,candidate.config,candidate.prompt,'',candidate.id);notebook.keepExperiment(session.id,owner,candidate.id,{revisionId:kept.id,baseId:base.id,kind:'local',contentChanged:true});return notebook.get(session.id,owner);},undefined,undefined,original.id);
   const kept=await indexed.revision(original.id);if(kept.id===base.id||book.get(session.id,owner).candidate!==null||profile.constructionStates[kept.id].pieces[0].id!=='exact')throw Error('Keep crossed authorities');if(localStorage.getItem(T.WORKSPACE_KEY)!==raw)throw Error('Keep rewrote legacy workspace');
   // Unknown source bytes block deterministic replay and remain untouched.
   const before=localStorage.getItem(T.STUDIO_KEY),changes=await T.prepareStudioNativeIntent(indexed.records,owner,[{key:T.STUDIO_KEY,before,after:before+' '}]);await indexed.restoreSnapshot(await indexed.snapshotProject(null),'unknown-source',changes);localStorage.setItem(T.STUDIO_KEY,before+'\n');rejected=false;try{await T.recoverStudioNative(indexed.records,localStorage,()=>{},owner,true);}catch{rejected=true;}if(!rejected||localStorage.getItem(T.STUDIO_KEY)!==before+'\n')throw Error('Unknown bytes overwritten');localStorage.setItem(T.STUDIO_KEY,before);await T.recoverStudioNative(indexed.records,localStorage,()=>{},owner,true);
   const indexedBook=await T.IndexedNotebook.open(scope,()=>{});await indexedBook.migrateLegacy(localStorage.getItem(T.STUDIO_KEY));const originalNotebook=localStorage.getItem(T.STUDIO_KEY);
   const dual=await T.saveStudioProject(localStorage,host,owner,create);if((await indexedBook.get(dual.id,owner)).projectId!==dual.projectId||!(await indexed.project(dual.projectId)))throw Error('Atomic dual authority missing');if(localStorage.getItem(T.STUDIO_KEY)!==originalNotebook)throw Error('Indexed notebook legacy source rewritten');
   // The selected native project can exceed the legacy whole-key history cap.
   // Its scoped compound staging still commits native/notebook/profile once.
   let largeHead=kept.id;for(let i=0;i<499;i++)largeHead=(await indexed.commit(original.id,T.defaults('buckets'),'Retained large edition '+i,'',largeHead)).id;
   const largeSource=await indexed.snapshotProject(original.id);if(largeSource.revisions.length!==501)throw Error('Large prepared history not admitted');
   rejected=false;try{new T.RevisionStore({getItem:()=>JSON.stringify(largeSource),setItem:()=>{}});}catch{rejected=true;}if(!rejected)throw Error('Ordinary legacy constructor accepted oversized source');
   const largeCandidate={id:'large-candidate',baseId:largeHead,config:{...T.defaults('buckets'),bucketCount:5},prompt:'Five buckets',summary:'Five buckets'};await indexedBook.transaction(b=>b.saveExperiment(session.id,owner,largeCandidate));profile.constructionStates[largeCandidate.id]={pieces:[{id:'large-exact'}]};host.store.save();
   const keepLarge=(games,notebook)=>{const revision=games.keep(owner,original.id,largeHead,largeCandidate.config,largeCandidate.prompt,'',largeCandidate.id);notebook.keepExperiment(session.id,owner,largeCandidate.id,{revisionId:revision.id,baseId:largeHead,kind:'local',contentChanged:true});return notebook.get(session.id,owner);};
   const prototype=Object.getPrototypeOf(indexed.records),restoreLocal=prototype.restoreLocal;prototype.restoreLocal=async function(operation){if(operation.changes.some(c=>c.collection==='native-projects')&&operation.changes.some(c=>c.collection==='notebook-control'&&c.id==='head'))throw Error('Synthetic large compound quota');return restoreLocal.call(this,operation);};
   rejected=false;try{await T.saveStudioProject(localStorage,host,owner,keepLarge,undefined,undefined,original.id);}catch{rejected=true;}finally{prototype.restoreLocal=restoreLocal;}
   if(!rejected||(await indexed.project(original.id)).headId!==largeHead||(await indexedBook.get(session.id,owner)).candidate?.id!==largeCandidate.id||(await indexed.snapshotProject(original.id)).revisions.length!==501)throw Error('Rejected large compound save partially published');
   await T.saveStudioProject(localStorage,host,owner,keepLarge,undefined,undefined,original.id);const largeKept=await indexed.revision(original.id);if((await indexedBook.get(session.id,owner)).candidate!==null||profile.constructionStates[largeKept.id]?.pieces[0].id!=='large-exact'||(await indexed.project(original.id)).keptId!==largeKept.id)throw Error('Large compound Keep lost state or pointers');
   const largeCopy=await T.saveStudioProject(localStorage,host,owner,(games,notebook)=>{const copied=games.fork(owner,original.id,'Large retained copy');return notebook.create(owner,'buckets',copied.name,copied.id);},undefined,undefined,original.id);
   if((await indexed.revision(largeCopy.projectId)).sourceRevisionId!==largeKept.id||(await indexedBook.get(largeCopy.id,owner)).projectId!==largeCopy.projectId||localStorage.getItem(T.WORKSPACE_KEY)!==raw||localStorage.getItem(T.STUDIO_KEY)!==originalNotebook)throw Error('Large compound copy lost provenance or rewrote legacy originals');indexedBook.close();
   // A separately prepared notebook also works before native migration. An
   // interrupted legacy-native half remains replayable from the same IDB receipt.
   const mixedOwner='player3',values=new Map(),mixedPort={getItem:k=>values.get(k)??null,setItem:(k,v)=>values.set(k,v),removeItem:k=>values.delete(k)},mixedProfile={id:mixedOwner,name:'Mixed synthetic',skills:{},stats:{},constructionStates:{}},mixedData={version:1,profiles:[mixedProfile],feedback:[]},mixedHost={store:{current:()=>mixedProfile,data:mixedData,save:()=>true}};
   mixedPort.setItem(T.FAMILY_STATE_KEY,JSON.stringify(mixedData));const legacyMixed=new T.RevisionStore(mixedPort),mixedOriginal=legacyMixed.create(mixedOwner,'buckets','Mixed original');new T.StudioNotebook(mixedPort).create(mixedOwner,'buckets','Mixed original',mixedOriginal.id);
   const mixedScope=await T.nativeScope(mixedOwner),mixedBook=await T.IndexedNotebook.open(mixedScope,()=>{}),mixedNative=await T.IndexedNativeStore.open(mixedScope,()=>{}),oldNotebook=mixedPort.getItem(T.STUDIO_KEY);await mixedBook.migrateLegacy(oldNotebook);let failNative=true;
   const mixedFault={...mixedPort,setItem:(k,v)=>{if(failNative&&k===T.WORKSPACE_KEY)throw Error('Synthetic native quota');mixedPort.setItem(k,v);}};
   rejected=false;try{await T.saveStudioProject(mixedFault,mixedHost,mixedOwner,(games,notebook)=>{const p=games.create(mixedOwner,'robot','Mixed new',T.defaults('robot'));return notebook.create(mixedOwner,'robot',p.name,p.id);});}catch{rejected=true;}if(!rejected||await mixedNative.isActive())throw Error('Mixed authority selection failed');failNative=false;
   await T.recoverStudioNative(mixedNative.records,mixedPort,()=>{},mixedOwner,true);if(new T.RevisionStore(mixedPort).list(mixedOwner).length!==2||(await mixedBook.snapshot()).sessions.length!==2||mixedPort.getItem(T.STUDIO_KEY)!==oldNotebook)throw Error('Mixed source recovery lost originals');mixedBook.close();mixedNative.close();
   current={...profile,id:'player2'};rejected=false;try{await api.revision(original.id,owner);}catch{rejected=true;}if(!rejected)throw Error('Stale profile read');
   const other=await T.IndexedNativeStore.open(await T.nativeScope('player2'),()=>{});rejected=false;try{await other.project(original.id);}catch{rejected=true;}other.close();if(!rejected)throw Error('Cross-profile native access');indexed.close();
   return ['actual async authority','atomic native/local intent','interrupted local writes recover once','Keep preserves construction and notebook','unknown source preserved','profile switch denied','atomic native plus indexed notebook','notebook-only authority recovers legacy native half','large prepared history compound Keep/copy and atomic failed-save isolation'];
  });assert.equal(checks.length,9);console.log(JSON.stringify({browser:process.env.STORAGE_BROWSER??'chromium',checks}));await checkRevisionSelection(page);await context.close();
 }finally{await browser?.close();await new Promise(resolve=>server.close(resolve));}
})().catch(error=>{console.error(error);process.exitCode=1;});
