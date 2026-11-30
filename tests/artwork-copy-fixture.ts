import {createHash,randomUUID} from 'node:crypto';
import {deflateSync} from 'node:zlib';
import {crc32} from '../src/drawing/png-crc';
import {syncFixture} from './storage-sync-fixture';
import {ArtworkCopies} from '../server/beta/artwork-copies';
import {fixtureKey} from './beta-fixture';
import type {NativeArtworkVerifier} from '../server/beta/native-art';
import {ARTWORK_COPY_LIMITS,type ArtworkManifest} from '../src/family-beta/artwork-contract';
export const sha=(bytes:Buffer|string)=>createHash('sha256').update(bytes).digest('hex');
export function png(native=true,different=false):Buffer {
  const width=native?900:2,height=native?560:2,rows=Buffer.alloc((width*4+1)*height,255);for(let y=0;y<height;y++)rows[y*(width*4+1)]=0;if(different)rows[1]=0;
  function chunk(type:string,data:Buffer){const b=Buffer.alloc(data.length+12);b.writeUInt32BE(data.length);b.write(type,4);data.copy(b,8);b.writeUInt32BE(crc32(b.subarray(4,-4)),b.length-4);return b;}
  const header=Buffer.alloc(13);header.writeUInt32BE(width);header.writeUInt32BE(height,4);header[8]=8;header[9]=6;
  const source=chunk('jeMS',Buffer.from(JSON.stringify({version:1,transparent:false,marks:[]})));
  return Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]),chunk('IHDR',header),...(native?[source]:[]),chunk('IDAT',deflateSync(rows)),chunk('IEND',Buffer.alloc(0))]);
}
export function manifest(bytes=png(),id:string=randomUUID()):ArtworkManifest {return {schema:'jems.family-artwork.v1',drawings:[{id,name:'Synthetic art',mime:'image/png',sha256:sha(bytes),bytes:bytes.length,createdAt:'2026-11-29T00:00:00.000Z',category:'other'}],rigs:[],drafts:[],sketchDrafts:[],sketchTombstones:[],references:[],activeRigId:null};}
export async function artFixture(verifier:NativeArtworkVerifier={verify:async()=>{}}){
  const x=await syncFixture();await x.activate(['artwork','backups']);Object.assign(x.d.config.continuity!,{nativeArtworkCopies:true});await x.d.withFamily(x.a.id,async(tx,f)=>{f.capabilities.artwork=true;tx.set(x.d.path(f.id),f);});
  const service=new ArtworkCopies(x.d,fixtureKey,verifier),call=(name:string,body:Record<string,unknown>,cookies=x.cookies)=>service.request(x.a.id,cookies,'/v1/artwork/'+name,{profile:x.profile,...body});
  const status=()=>service.status(x.a.id,x.profile,x.cookies);
  async function begin(m=manifest(),base:string|null=null,op:string=randomUUID()){const epoch=(await status()).epoch!;const result=await call('begin',{operation:op,epoch,base,manifest:m});return {op,epoch,m,result};}
  async function finish(start:Awaited<ReturnType<typeof begin>>,bytes=png()){
    const sha256=sha(bytes),{op:operation,epoch}=start;
    if((start.result as any).upload.includes(sha256))for(let offset=0,index=0;offset<bytes.length;offset+=ARTWORK_COPY_LIMITS.chunkBytes,index++)await call('chunk',{operation,epoch,sha256,index,data:bytes.subarray(offset,offset+ARTWORK_COPY_LIMITS.chunkBytes).toString('base64')});
    await call('verify',{operation,epoch,sha256});return call('commit',{operation,epoch});
  }
  return {...x,service,call,status,begin,finish};
}
