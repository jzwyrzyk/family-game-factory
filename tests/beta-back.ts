import assert from 'node:assert/strict';
import type {BrowserContext,Frame,Page} from 'playwright';

export async function waitForEndedPlayLanding(page:Page,origin:string):Promise<void>{
 // This enrolled fixture has profiles and current notices. /login first checks
 // the device and replaces itself; it is not the final navigation boundary.
 await page.waitForURL(origin+'/acknowledge',{waitUntil:'load'});
 await page.getByRole('heading',{name:'Parents, a quick check before we play!',exact:true}).waitFor({state:'visible'});
}

/** WebKit can report a superseded history navigation as a policy cancellation.
 * This predicate permits checking the resulting document; it proves no access
 * boundary by itself. Every other navigation failure remains a test failure. */
export function isWebKitHistoryCancellation(engine:string,error:unknown):boolean{
 return engine==='webkit'&&error instanceof Error&&/^page\.goBack: Navigation canceled by policy check(?:\r?\n|$)/.test(error.message);
}

export async function assertEndedPlayEntry(page:Page,context:BrowserContext,expectedURL:string):Promise<void>{
 const expected=new URL(expectedURL);assert.equal(expected.pathname,'/grown-ups');
 await page.waitForURL(expectedURL,{waitUntil:'load'});
 await page.getByRole('heading',{name:'For parents',exact:true}).waitFor({state:'visible'});
 await page.locator('#parentAccessGate').waitFor({state:'visible'});
 await page.waitForFunction(()=>document.readyState==='complete');
 const documentState=await page.evaluate(()=>{
  const controls=document.getElementById('familyControls');
  // The shared public parent bundle marks the root for remote Parent Mode.
  // That authority marker is not a private-play document or restored play state.
  return {url:location.href,origin:location.origin,remoteParentMode:document.documentElement.dataset.privateBeta==='true',hasParentEntry:!!document.getElementById('parentEntry'),hasFG:'FG' in window,hasStore:!!(window as any).FG?.store,
   privatePlayScripts:[...document.scripts].filter(script=>script.src&&new URL(script.src).pathname.startsWith('/play/')).length,
   studio:document.querySelectorAll('#page-studio,#studioLibraryTitle,#studioWelcomeTitle,#studioLibrary,#studioGameHost').length,
   controlsHidden:!!controls&&controls.hidden&&getComputedStyle(controls).display==='none',controlsInert:!!controls&&controls.inert,
   profileCards:document.querySelectorAll('#parentFamilyProfiles [data-profile-position]').length,requestCases:document.querySelectorAll('#parentRequestHistory article').length};
 });
 assert.deepEqual(documentState,{url:expectedURL,origin:expected.origin,remoteParentMode:true,hasParentEntry:true,hasFG:false,hasStore:false,privatePlayScripts:0,studio:0,controlsHidden:true,controlsInert:true,profileCards:0,requestCases:0});
 assert.equal((await context.request.get(expected.origin+'/entry/check',{maxRedirects:0})).status(),401,'Back must not restore the ended play authorization');
 const denied=await context.request.get(expected.origin+'/play/',{maxRedirects:0});
 assert.ok([303,401].includes(denied.status()),'private play remains unavailable after Back');
 if(denied.status()===303)assert.equal(denied.headers().location,'/acknowledge');
}

export async function backToEndedPlayEntry(page:Page,context:BrowserContext,engine:string,expectedURL:string):Promise<void>{
 const transitions=[page.url()];let policyCancellation=false;
 const navigated=(frame:Frame)=>{if(frame===page.mainFrame()){transitions.push(frame.url());if(transitions.length>20)transitions.shift();}};
 page.on('framenavigated',navigated);
 try{
  try{await page.goBack();}catch(error){if(!isWebKitHistoryCancellation(engine,error))throw error;policyCancellation=true;}
  await assertEndedPlayEntry(page,context,expectedURL);
  console.log(JSON.stringify({engine,endedPlayHistory:{policyCancellation,expectedURL,transitions}}));
 }catch(error){console.error(JSON.stringify({engine,endedPlayHistoryFailure:{policyCancellation,expectedURL,actualURL:page.url(),transitions}}));throw error;}
 finally{page.off('framenavigated',navigated);}
}
