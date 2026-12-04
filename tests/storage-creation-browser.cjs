/* Real IndexedDB tests for the scene authority, with synthetic original data. */
const assert=require('node:assert/strict'),http=require('node:http'),{build}=require('esbuild'),{chromium,webkit}=require('playwright');
(async()=>{const bundle=await build({stdin:{contents:`export * from './src/storage/indexed-creation';export * from './src/creation/storage';export * from './src/creation/projects';export * from './src/assets/private-drawings';export * from './src/drawing/library';export {nativeScope} from './src/storage/native-workspace';`,resolveDir:process.cwd()},bundle:true,write:false,format:'iife',globalName:'sceneTest',platform:'browser'}),server=http.createServer((req,res)=>{res.setHeader('Content-Type',req.url==='/test.js'?'text/javascript':'text/html');res.end(req.url==='/test.js'?bundle.outputFiles[0].text:'<!doctype html><script src="/test.js"></script>');}).listen(0,'127.0.0.1');await new Promise(resolve=>server.listening?resolve():server.once('listening',resolve));let browser,engine;try{engine=process.env.STORAGE_BROWSER==='webkit'?webkit:chromium;browser=await engine.launch({...(engine===chromium?{executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']}:{}),headless:true});const page=await browser.newPage();await page.goto(`http://127.0.0.1:${server.address().port}`);const result=await page.evaluate(async png=>{
 const check=(condition,message)=>{if(!condition)throw Error(message);},reject=async(fn,message)=>{let failed=false;try{await fn();}catch{failed=true;}check(failed,message);},memory=new Map(),port={getItem:k=>memory.get(k)??null,setItem:(k,v)=>memory.set(k,v)},legacy=new sceneTest.CreationStore(port),owner='player1';let first;
 for(let i=0;i<30;i++){const p=legacy.create(owner,sceneTest.createStarterProject('dragon','Scene '+String(i).padStart(2,'0')));if(!i){first=p;let head=p.headId;for(let n=0;n<50;n++)head=legacy.save(p.id,owner,legacy.load(p.id,owner).scene,head).id;legacy.keep(p.id,owner,head);first=legacy.get(p.id,owner);}}
 legacy.create('player2',sceneTest.createStarterProject('robot','Sibling'));const raw=port.getItem(sceneTest.CREATION_KEY),scope={family:'creation-browser',profile:owner},store=await sceneTest.IndexedCreationStore.open(scope,()=>{});
 await reject(()=>store.migrateLegacy(raw,{onBatch:()=>{throw Error('interrupted');}}),'missing interrupted migration');check(!await store.isActive(),'partial source published');await reject(()=>store.load(first.id),'partial scene readable');await store.migrateLegacy(raw);check(port.getItem(sceneTest.CREATION_KEY)===raw,'legacy bytes changed');const firstPage=await store.page(null,24),secondPage=await store.page(firstPage.next,24);check(firstPage.items.length===24&&secondPage.items.length===6,'project pagination or owner filtering failed');
 const original=await store.load(first.id),reads=[];const get=store.records.get.bind(store.records);store.records.get=async(c,id)=>{reads.push([c,id]);return get(c,id);};const draft=structuredClone(original.scene);draft.actors[0].x=90;await store.autosave(first.id,draft,original.revision.id);check(reads.filter(([c])=>c==='creation-revisions').length<=3,'draft hydrated retained revision history');check((await store.load(first.id)).revision.id===original.revision.id,'autosave promoted draft');const saved=await store.save(first.id,draft,original.revision.id);await store.keep(first.id,saved.id);check(!(await store.load(first.id)).draft,'saved draft still pending');check((await store.historyPage(first.id,null,24)).next,'retained history not paginated');
 const competing=await Promise.allSettled([store.save(first.id,draft,saved.id,'first'),store.save(first.id,draft,saved.id,'second')]);check(competing.filter(r=>r.status==='fulfilled').length===1,'concurrent head overwrite');const head=(await store.get(first.id)).headId;const copied=await store.copy(first.id,'Independent copy');check((await store.load(copied.id)).scene.provenance.sourceRevisionId===head,'copy provenance lost');await reject(()=>store.create(original.scene),'existing identity replaced');
 const keptWorld=await store.copy(first.id,undefined,{keptRevisionId:saved.id,detachChallenge:true});
 const forkedWorld=await store.load(keptWorld.id);
 check(forkedWorld.scene.provenance.sourceRevisionId===saved.id && forkedWorld.scene.provenance.sourceProjectId===first.id,'prepared reuse drifted to the later head');
 check((await store.get(first.id)).headId===head && forkedWorld.project.keptId===null,'prepared reuse changed a project pointer');
 await reject(()=>store.copy(first.id,undefined,{keptRevisionId:head}),'stale kept pointer accepted');
 // A timed-out leave can resume editing before the old save obtains its
 // snapshot. The project-row CAS alone cannot detect old input paired with
 // the newer snapshot, so the originating editor must still own the save.
 const pendingScene=await store.load(copied.id),beforePending=structuredClone(pendingScene.scene);
 beforePending.title='Draft before delayed exit';await store.autosave(copied.id,beforePending,pendingScene.revision.id);
 let releaseSave,startedSave,stillCurrent=true;
 const started=new Promise(resolve=>{startedSave=resolve;}),held=new Promise(resolve=>{releaseSave=resolve;});
 const ordinaryGet=store.records.get.bind(store.records);let holdSave=true;
 store.records.get=async(collection,id)=>{const value=await ordinaryGet(collection,id);if(holdSave&&collection==='creation-control'&&id==='migration'){holdSave=false;startedSave();await held;}return value;};
 const oldSave=store.save(copied.id,beforePending,pendingScene.revision.id,undefined,()=>{if(!stillCurrent)throw Error('Stale editor save');})
  .then(()=>({saved:true}),error=>({saved:false,message:error.message}));
 await started;
 const newerDraft=structuredClone(beforePending);newerDraft.title='Newer draft after canceling exit';
 await store.autosave(copied.id,newerDraft,pendingScene.revision.id);stillCurrent=false;releaseSave();
 const oldResult=await oldSave;check(!oldResult.saved&&oldResult.message==='Stale editor save','stale pre-snapshot save was admitted');
 store.records.get=ordinaryGet;
 const afterPending=await store.load(copied.id);
 check(afterPending.revision.id===pendingScene.revision.id,'timed-out save promoted the old input');
 check(JSON.stringify(afterPending.draft.scene)===JSON.stringify(newerDraft),'late save cleared the newer recoverable draft');
 check(afterPending.project.keptId===pendingScene.project.keptId,'exit recovery changed explicit Keep');
 const challenge=await store.create(sceneTest.createStarterProject('robot','Challenge'),{challengeId:'repeat-route'});await store.markHintUsed(challenge.id);await store.recordAttempt(challenge.id,challenge.headId,{challengeId:'repeat-route',passed:true,hintUsed:false});check((await store.recentChecks(5))[0].hintUsed,'hint provenance lost');const rewards=await store.pendingRewards();check(rewards.length===1,'evidence reward not atomic');check((await store.records.pending()).length===0,'local scenes queued for upload');
 const snapshot=await store.snapshot(),later=await store.save(first.id,draft,head,'later');await store.restoreSnapshot(snapshot,'reviewed-scene-restore');check((await store.get(first.id)).headId===head,'reviewed head not restored');check((await store.history(first.id)).some(r=>r.id===later.id),'restore erased newer original');const corrupt=structuredClone(snapshot);corrupt.revisions[0].label='Changed retained original';await reject(()=>store.restoreSnapshot(corrupt,'bad-restore'),'immutable conflict accepted');store.close();const reopened=await sceneTest.IndexedCreationStore.open(scope,()=>{});check((await reopened.load(copied.id)).scene.provenance.sourceRevisionId===head,'reload lost copy');reopened.close();
 const artOwner='art-player',artScope=await sceneTest.nativeScope(artOwner);
 const artScenes=await sceneTest.IndexedCreationStore.open(artScope,()=>{});
 await artScenes.migrateLegacy(JSON.stringify({schema:'jems.creation.workspace.v1',projects:[],revisions:[],drafts:[],attempts:[]}));
 const bytes=Uint8Array.from(atob(png),char=>char.charCodeAt(0));
 const picture=await sceneTest.saveDrawing(artOwner,'Retained original',new Blob([bytes],{type:'image/png'}));
 const scene=sceneTest.createStarterProject('dragon');
 scene.actors[0].assetId='art:image:'+picture.id+':'+picture.sha256;
 await artScenes.create(scene);
 await reject(()=>sceneTest.deleteArtwork(artOwner,picture.id),'prepared scene original erased without usage index');
 const protectedBytes=new Uint8Array((await sceneTest.drawing(artOwner,picture.id)).bytes);
 check(protectedBytes.length===bytes.length && protectedBytes.every((byte,i)=>byte===bytes[i]),'protected original changed');
 await sceneTest.updateDrawing(artOwner,picture.id,{archived:true});
 const archived=await sceneTest.drawing(artOwner,picture.id);
 check(archived.archived,'safe archive blocked');
 const damaged=archived.bytes.slice(0);
 new Uint8Array(damaged)[50]^=1;
 await sceneTest.withArtTransaction(['drawings'],'readwrite',tx=>tx.objectStore('drawings').put({...archived,bytes:damaged}));
 await reject(()=>sceneTest.drawing(artOwner,picture.id),'altered archived pixels returned as the original');
 artScenes.close();
 return {projects:32,retainedVersions:54,boundedDraft:true,resumable:true,scope:true,cas:true,staleSave:true,rewards:true,restore:true,originals:true};},require('node:fs').readFileSync(require.resolve('./fixtures/storage-original-4k.png'),'base64'));assert.equal(result.projects,32);console.log('PASS scene IndexedDB authority',JSON.stringify(result));}finally{await browser?.close();await new Promise(resolve=>server.close(resolve));}})().catch(error=>{console.error(error);process.exitCode=1;});
