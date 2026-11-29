import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {dirname,relative,resolve,sep} from 'node:path';
import {build} from 'esbuild';

const root=process.cwd();
const lines=(name:string)=>readFileSync(resolve(root,name),'utf8').split(/\r?\n/).map(line=>line.trim()).filter(line=>line&&!line.startsWith('#'));
function copies(kind:string){
 const result:string[]=[];
 for(const line of readFileSync(resolve(root,'server/Dockerfile.'+kind),'utf8').replace(/\\\r?\n/g,' ').split(/\r?\n/)){
  const tokens=line.trim().split(/\s+/);if(tokens[0]!=='COPY')continue;
  assert.ok(!tokens.some(t=>t.startsWith('--from=')),'This smoke must inspect every source COPY, including future stages.');
  for(const file of tokens.slice(1).filter(t=>!t.startsWith('--')).slice(0,-1)){
   assert.doesNotMatch(file,/[\[\]*?${}]/,'Runtime additions need exact reviewed paths.');result.push(file.replace(/\/$/,''));
  }
 }
 return result;
}
const context=lines('.dockerignore');
function inContext(path:string){
 if(path.startsWith('server/')){
  assert.ok(context.includes('!server/**'));
  assert.doesNotMatch(path,/^server\/testing\/|(?:^|\/)(?:\.env[^/]*|config(?:\.[^/]*)?\.json|credentials[^/]*|secrets[^/]*|service-account[^/]*)$|\.(?:pem|key)$/);
  return;
 }
 assert.ok(context.includes('!'+path),'Docker context excludes runtime input '+path);
 for(let parent=dirname(path);parent!=='.';parent=dirname(parent))assert.ok(context.includes('!'+parent+'/'),'Docker context excludes parent '+parent);
}
async function dependencyClosure(entry:string,available:string[],platform:'node'|'browser',removed:string[]=[]){
 const result=await build({absWorkingDir:root,entryPoints:[entry],bundle:true,write:false,format:'esm',platform,packages:'external',metafile:true,logLevel:'silent'});
 for(const input of Object.keys(result.metafile!.inputs)){
  const path=relative(root,resolve(root,input)).split(sep).join('/');
  assert.ok(!path.startsWith('../')&&available.some(item=>path===item||item==='server'&&path.startsWith('server/')),'Docker image omits transitive runtime dependency '+path);
  assert.ok(!removed.includes(path),'Runtime imports a private executor removed from its image: '+path);
  inContext(path);
 }
 return result;
}
test('artwork parser and replay runtime dependency closures exist in their exact Docker contexts',async()=>{
 assert.equal(context[0],'**');
 for(const wildcard of ['!src/**','!src/brand/**','!src/drawing/**','!src/family-beta/**','!public/**','!public/jems-art/**'])assert.ok(!context.includes(wildcard),'No broad application or library inclusion.');
 const ordinary=copies('gateway'),native=copies('artwork-gateway');
 const removed=[...readFileSync(resolve(root,'server/Dockerfile.gateway'),'utf8').matchAll(/\/app\/(server\/[\w/-]+\.ts)/g)].map(match=>match[1]);
 await dependencyClosure('server/gateway.ts',ordinary,'node',removed);
 await dependencyClosure('server/preview-server.ts',copies('preview'),'node');
 await dependencyClosure('server/beta/native-art.ts',ordinary,'node');
 await dependencyClosure('src/drawing/native-art-replay.ts',[...ordinary,...native],'browser');
 for(const name of ['blue','gold','mint']){
  const path='public/jems-art/gem_'+name+'.webp';assert.ok(native.includes(path));assert.ok(!ordinary.includes(path));inContext(path);
  const bytes=readFileSync(resolve(root,path));assert.equal(bytes.toString('ascii',0,4),'RIFF');assert.equal(bytes.toString('ascii',8,12),'WEBP');
 }
 assert.ok(!ordinary.includes('src/drawing/native-art-replay.ts'),'Ordinary gateway does not activate the replay image.');
});
