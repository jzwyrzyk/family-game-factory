import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {createServer,type ServerOptions} from 'node:https';
import type {AddressInfo} from 'node:net';
import {chromium,webkit} from 'playwright';
import {familyOrigin} from '../server/beta/model';
import {guardFamilyDev} from '../server/beta/dev-host';
import {betaHosting} from '../server/beta/hosting';
import {betaRouter} from '../server/beta/router';
import {trustedDeviceHandler} from '../server/trusted-devices';
import {betaFixture,fixtureKey,parent} from './beta-fixture';
import {syntheticHttpsTunnel} from './beta-https';

export async function devFamilyBrowser(tls:ServerOptions,engine:'chromium'|'webkit'){
 const id=randomUUID(),profile=randomUUID(),sibling=randomUUID();
 const {d,enroll}=await betaFixture(undefined,'dev-private',id);
 d.config.earlyLearningPreview=true;d.config.parentGuidedCreation=true;
 const family=await enroll('dev-fixture');
 await d.withFamily(id,async(tx,f)=>{f.profiles=[profile,sibling];tx.set(d.path(id),f);});
 const origin=familyOrigin(d.config,id),workshop=new URL(origin).host;
 const route=betaRouter(d,fixtureKey,{runtime:async()=>trustedDeviceHandler(d.repository(id),{familyId:id,sessionKey:fixtureKey,appOrigin:origin,firstParty:true}),
  surface:betaHosting('dist-family-beta',d.config,'https://preview.example')});
 // This is a local synthetic identity; the server still checks the actual family grant and session.
 const privateHost=guardFamilyDev({role:'gateway',scheduler:undefined,administrator:d.config.administrator,workshop,hub:new URL(d.config.hubOrigin).host,preview:'preview.example'},
  route,async assertion=>{if(assertion!=='local-browser-fixture')throw Error();return d.config.administrator.subject;});
 const server=createServer(tls,(req,res)=>{void privateHost(req,res);});
 await new Promise<void>(resolve=>server.listen(0,'127.0.0.1',resolve));
 const tunnel=await syntheticHttpsTunnel((server.address() as AddressInfo).port,[workshop]);
 try{
  const browser=await (engine==='webkit'?webkit:chromium).launch({proxy:tunnel.proxy,...(engine==='chromium'&&process.env.BETA_CHROMIUM_PATH?{executablePath:process.env.BETA_CHROMIUM_PATH}:{})});
  try{
   const ctx=await browser.newContext({ignoreHTTPSErrors:true});
   assert.equal((await ctx.request.get(origin+'/play/',{maxRedirects:0})).status(),403);
   await ctx.setExtraHTTPHeaders({'x-goog-iap-jwt-assertion':'local-browser-fixture'});
   for(const pair of family.cookies.split('; ')){const split=pair.indexOf('=');await ctx.addCookies([{name:pair.slice(0,split),value:pair.slice(split+1),url:origin,secure:true,httpOnly:true,sameSite:'Strict'}]);}
   const page=await ctx.newPage();await page.goto(origin+'/grown-ups');
   await page.getByLabel('Parent passphrase').fill(parent);await page.getByRole('button',{name:'Unlock family controls'}).click();
   await page.getByRole('button',{name:'Add an explorer'}).waitFor();await page.goto(origin+'/acknowledge');
   await page.getByLabel('Parent passphrase').fill(parent);for(const box of await page.getByRole('checkbox').all())await box.check();
   await page.getByRole('button',{name:'Enter Jems'}).click();await page.waitForFunction(()=>!!(window as any).FG?.studio);
   assert.equal(await page.locator('html').getAttribute('data-dev-early-learning'),'true');
   assert.deepEqual(await page.locator('#parentGrade option').evaluateAll(options=>options.map(option=>(option as HTMLOptionElement).value)),['-1','0','1','2','3','4']);
   assert.equal(await page.evaluate(async owner=>{const store=(window as any).FG.store;store.choose(owner);await store.changeLearningProfile({grade:-1});return store.current().grade;},profile),-1);
   await d.withFamily(id,async(_tx,f)=>{assert.equal(f.profileSettings?.[profile]?.grade,-1);assert.equal(f.profileSettings?.[sibling],undefined);});
   await ctx.close();
  }finally{await browser.close();}
 }finally{await tunnel.close();server.closeAllConnections();await new Promise<void>(resolve=>server.close(()=>resolve()));}
}
