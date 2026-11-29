import test from 'node:test';
import assert from 'node:assert/strict';
import {cpSync,existsSync,mkdirSync,mkdtempSync,readFileSync,realpathSync,rmSync,statSync,symlinkSync} from 'node:fs';
import {basename,dirname,join,posix,relative,resolve,sep} from 'node:path';
import {tmpdir} from 'node:os';
import {spawnSync} from 'node:child_process';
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

test('authenticated family final-stage source imports without access to builder-only application source',async()=>{
 const dockerfile=readFileSync(resolve(root,'infra/nonproduction/family-beta/Dockerfile'),'utf8');
 const stages=dockerfile.replace(/\\\r?\n/g,' ').split(/^FROM /m).slice(1).map(stage=>stage.split(/\r?\n/).map(line=>line.trim()).filter(line=>line&&!line.startsWith('#')));
 assert.equal(stages.length,2,'Review the runtime projection when the family build stages change.');
 const [builder,runtime]=stages;
 assert.match(builder[0],/^node:22-bookworm-slim AS builder$/);
 assert.equal(runtime[0],'node:22-bookworm-slim');
 assert.deepEqual(builder.filter(line=>line.startsWith('WORKDIR ')),['WORKDIR /source']);
 assert.deepEqual(runtime.filter(line=>line.startsWith('WORKDIR ')),['WORKDIR /app']);
 assert.deepEqual(runtime.filter(line=>line.startsWith('USER ')),['USER node'],'The family image must keep its non-root runtime.');
 for(const line of builder.slice(1))assert.match(line,/^(?:WORKDIR|COPY|RUN) /,'Review unmodelled builder instructions.');
 for(const line of runtime.slice(1))assert.match(line,/^(?:WORKDIR|COPY|ENV|USER|EXPOSE|CMD) /,'Review unmodelled runtime instructions.');
 const parseCopy=(line:string)=>{
  const tokens=line.split(/\s+/).slice(1),options=tokens.filter(value=>value.startsWith('--'));
  for(const option of options)assert.match(option,/^--(?:chown=node:node|from=builder)$/,'Review newly added COPY options.');
  const paths=tokens.filter(value=>!value.startsWith('--')),target=paths.pop()!;
  assert.ok(paths.length&&target,'COPY must have explicit inputs and a destination.');
  for(const path of [...paths,target])assert.doesNotMatch(path,/[\[\]*?${}]/,'Family runtime inputs need exact reviewed paths.');
  return {paths,target,fromBuilder:options.includes('--from=builder')};
 };
 const builderCopies=builder.filter(line=>line.startsWith('COPY ')).map(parseCopy);
 const runs=builder.filter(line=>line.startsWith('RUN '));
 const removed:string[]=[];
 for(const line of runs){
  if(line==='RUN npm ci --ignore-scripts --no-audit --no-fund'||line==='RUN node scripts/beta/build.mjs')continue;
  assert.match(line,/^RUN rm -f (?:server\/[\w./-]+\s*)+$/,'Review unmodelled builder filesystem changes.');
  assert.ok(builder.indexOf(line)>builder.map(value=>value.startsWith('COPY ')).lastIndexOf(true),'Builder removals must follow all source copies.');
  removed.push(...line.slice('RUN rm -f '.length).trim().split(/\s+/));
 }
 const privateExecutors=['server/coach/private-provider.ts','server/coach/private-executor.ts','server/coach/private-speech-provider.ts','server/coach/cloud-token.ts'];
 for(const path of privateExecutors)assert.ok(removed.includes(path),'Family builder must remove '+path);
 assert.ok(!runtime.some(line=>line.startsWith('RUN ')),'Review runtime filesystem changes before projecting them.');
 const targetPath=(directory:string,target:string,source:string,multiple:boolean)=>{
  const container=posix.resolve(directory,target);
  assert.ok(container===directory||container.startsWith(directory+'/'),'COPY must stay in its declared work directory.');
  return !statSync(resolve(root,source)).isDirectory()&&(target.endsWith('/')||multiple)?posix.join(container,basename(source)):container;
 };
 const destination=mkdtempSync(join(tmpdir(),'jems-family-runtime-')),available:string[]=[],artifacts=new Set<string>();
 try{
  for(const instruction of runtime.filter(line=>line.startsWith('COPY ')).map(parseCopy)){
   for(let source of instruction.paths){
    if(instruction.fromBuilder){
     if(source==='/source/node_modules'||source==='/source/dist-family-beta'){
      // These generated artifacts are built and inspected by service-image-contracts.
      // This source-import test must never copy the builder's full src/ tree.
      assert.equal(instruction.target,source.replace('/source/','./'));
      assert.ok(runs.includes(source.endsWith('node_modules')?'RUN npm ci --ignore-scripts --no-audit --no-fund':'RUN node scripts/beta/build.mjs'));
      artifacts.add(source);
      continue;
     }
     const copy=builderCopies.flatMap(copy=>copy.paths.map(path=>({copy,path}))).find(({copy,path})=>!copy.fromBuilder&&targetPath('/source',copy.target,path,copy.paths.length>1)===source);
     assert.ok(copy,'A runtime stage input must resolve to an explicit builder source COPY: '+source);
     source=copy.path;
    }
    assert.ok(!posix.isAbsolute(source)&&!source.split('/').includes('..'));
    assert.ok(source==='server'||statSync(resolve(root,source)).isFile(),'Do not copy a broad application source directory into the runtime.');
    const target=targetPath('/app',instruction.target,source,instruction.paths.length>1);
    const out=resolve(destination,'.'+target.slice('/app'.length));
    mkdirSync(dirname(out),{recursive:true});
    cpSync(resolve(root,source),out,{recursive:true,filter:path=>{
     const name=relative(root,path).split(sep).join('/');
     // Mirror the family context's server exclusions and the builder's removals.
     if(name==='server/testing'||name.startsWith('server/testing/')||/(?:^|\/)(?:node_modules|\.env[^/]*)(?:\/|$)|\.(?:pem|key)$/.test(name)||/^server\/(?:.*\/)?(?:config[^/]*|[^/]*private[^/]*config[^/]*|credentials[^/]*|secrets[^/]*|service-account[^/]*)\.json$/.test(name))return false;
     return !instruction.fromBuilder||!removed.includes(name);
    }});
    available.push(source);
   }
  }
  assert.ok(artifacts.has('/source/node_modules')&&artifacts.has('/source/dist-family-beta'),'The runtime must copy both generated artifacts from the builder.');
  symlinkSync(realpathSync(resolve(root,'node_modules')),join(destination,'node_modules'),'dir');
  for(const path of [...privateExecutors,'src/drawing/native-art-replay.ts','public/jems-art','src/main.ts'])assert.ok(!existsSync(resolve(destination,path)),'Family runtime must exclude '+path);
  const imported=spawnSync(process.execPath,['--import','tsx','--input-type=module','-e','await import("./server/gateway.ts");'],{
   cwd:destination,env:{PATH:dirname(process.execPath),HOME:destination,NODE_ENV:'production',TSX_DISABLE_CACHE:'1'},encoding:'utf8',timeout:30_000,
  });
  assert.equal(imported.error,undefined,'Packaged family import must complete without starting a service.');
  assert.equal(imported.status,0,'Family final-stage import failed:\n'+imported.stderr);
  await dependencyClosure('server/gateway.ts',available,'node',removed);
 }finally{rmSync(destination,{recursive:true,force:true});}
});
