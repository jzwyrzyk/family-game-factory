import {Storage} from '@google-cloud/storage';
import {GcsPrivateArtifacts,validateRef,type ArtifactRef} from './artifacts';
import {GcsArtworkErasureJournal} from './artwork-erasure-journal';
import {ARTWORK_INDEPENDENT_POINTS,mergeArtworkRemovals,validateArtworkRemovals,type ArtworkRecoveryStore,type ArtworkRecoveryReceipt,type ArtworkRemovalCheckpoint} from './artwork-recovery';
import {artworkCanonical} from '../../src/family-beta/artwork-contract';
import {uuid} from '../beta/model';

interface Catalog {schema:'jems.artwork-recovery-catalog.v1';family:string;points:ArtworkRecoveryReceipt[];removals?:ArtworkRemovalCheckpoint}
const catalogBytes=4*1024*1024;
/** Independent object reads deliberately use a fresh adapter, bypassing the
 * ordinary artifact adapter's process cache. A durable receipt needs an actual
 * readback from the selected private storage authority. */
export class GcsArtworkRecoveryStore implements ArtworkRecoveryStore {
  readonly location:{kind:'gcs';bucket:string};
  private bucket;private writer: GcsPrivateArtifacts;private prefix:string;
  constructor(private bucketName:string,private family:string,private client=new Storage()){
    if(!uuid(family))throw Error('INVALID_FAMILY');this.location={kind:'gcs',bucket:bucketName};this.writer=new GcsPrivateArtifacts(bucketName,'artwork-recovery-'+family,client);this.bucket=client.bucket(bucketName);this.prefix='factory/artwork-recovery-'+family+'/';
  }
  async put(bytes:Buffer,options:{verifyStored?:boolean}={}){const ref=await this.writer.put(bytes,{verifyStored:options.verifyStored});if(options.verifyStored)await this.get(ref);return ref;}
  get(ref:ArtifactRef){return new GcsPrivateArtifacts(this.bucketName,'artwork-recovery-'+this.family,this.client).get(ref);}
  private assertFamily(family:string){if(family!==this.family)throw Error('ARTWORK_RECOVERY_SCOPE_DENIED');}
  private async catalog():Promise<{value:Catalog;generation:string|number}>{
    const path=this.prefix+'catalog.json';let generation:string|number;
    try{const [metadata]=await this.bucket.file(path).getMetadata();if(!metadata.generation)throw Error();generation=metadata.generation;}catch(error){if((error as {code?:number}).code===404)return {value:{schema:'jems.artwork-recovery-catalog.v1',family:this.family,points:[]},generation:0};throw Error('ARTWORK_RECOVERY_INDEX_UNAVAILABLE');}
    const [bytes]=await this.bucket.file(path,{generation}).download({start:0,end:catalogBytes});if(bytes.length>catalogBytes)throw Error('ARTWORK_RECOVERY_INDEX_UNAVAILABLE');let value:Catalog;try{value=JSON.parse(bytes.toString('utf8'));}catch{throw Error('ARTWORK_RECOVERY_INDEX_UNAVAILABLE');}
    if(value.schema!=='jems.artwork-recovery-catalog.v1'||value.family!==this.family||!Array.isArray(value.points)||value.points.length>ARTWORK_INDEPENDENT_POINTS||new Set(value.points.map(p=>p.ref?.sha256)).size!==value.points.length)throw Error('ARTWORK_RECOVERY_INDEX_UNAVAILABLE');
    for(const point of value.points)this.validatePoint(point);if(value.removals)validateArtworkRemovals(value.removals,this.family);return {value,generation};
  }
  private validatePoint(point:ArtworkRecoveryReceipt){
    if(point.schema!=='jems.artwork-independent-receipt.v1'||point.family!==this.family||!Number.isSafeInteger(point.createdAt)||point.createdAt<1||!Number.isSafeInteger(point.profiles)||point.profiles<1||point.profiles>6||!Number.isSafeInteger(point.snapshots)||point.snapshots<0||!Number.isSafeInteger(point.objects)||point.objects<0||!Number.isSafeInteger(point.bytes)||point.bytes<0||!/^[a-f0-9]{64}$/.test(point.headFingerprint))throw Error('ARTWORK_RECOVERY_INDEX_UNAVAILABLE');validateRef(point.ref);
  }
  async publishRecovery(point:ArtworkRecoveryReceipt,removals:ArtworkRemovalCheckpoint){
    this.validatePoint(point);validateArtworkRemovals(removals,this.family);
    for(let retry=0;retry<5;retry++){
      const {value,generation}=await this.catalog(),prior=value.points.find(p=>p.ref.sha256===point.ref.sha256);
      if(prior&&artworkCanonical(prior)!==artworkCanonical(point))throw Error('ARTWORK_RECOVERY_INDEX_UNCONFIRMED');
      const merged=mergeArtworkRemovals(value.removals,removals);if(prior&&value.removals&&artworkCanonical(merged)===artworkCanonical(value.removals))return;
      if(!prior){if(value.points.length>=ARTWORK_INDEPENDENT_POINTS)throw Error('ARTWORK_RECOVERY_CAPACITY');value.points.push(point);}value.removals=merged;
      if(Buffer.byteLength(artworkCanonical(value))>catalogBytes)throw Error('ARTWORK_RECOVERY_CAPACITY');
      try{await this.bucket.file(this.prefix+'catalog.json').save(artworkCanonical(value),{resumable:false,preconditionOpts:{ifGenerationMatch:generation},metadata:{contentType:'application/json',cacheControl:'private,no-store'}});return;}
      catch(error){if((error as {code?:number}).code!==412)throw Error('ARTWORK_RECOVERY_INDEX_UNAVAILABLE');}
    }throw Error('ARTWORK_RECOVERY_INDEX_BUSY');
  }
  async recovery(family:string,sha256:string){this.assertFamily(family);if(!/^[a-f0-9]{64}$/.test(sha256))throw Error('INVALID_ARTWORK_RECOVERY');return (await this.catalog()).value.points.find(p=>p.ref.sha256===sha256);}
  async currentRemovals(family:string){this.assertFamily(family);return (await this.catalog()).value.removals;}
  async recoveries(family:string,after=''){
    this.assertFamily(family);if(after&&!/^[a-f0-9]{64}$/.test(after))throw Error('INVALID_ARTWORK_RECOVERY');const all=(await this.catalog()).value.points,rows=all.filter(p=>p.ref.sha256>after).sort((a,b)=>a.ref.sha256.localeCompare(b.ref.sha256)),points=rows.slice(0,20);return {points,next:rows.length>20?points.at(-1)!.ref.sha256:null,total:all.length};
  }
}

/** No bucket, role, schedule or consent is provisioned here. The selected
 * recovery bucket must differ from the live private-artifact bucket; its exact
 * prefix is also removed by the verified privacy erasure executor. */
export function configuredArtworkRecovery(options:{primaryArtifactBucket:string;recoveryBucket:string;environment:string},client=new Storage()){
  if(!options.primaryArtifactBucket||options.recoveryBucket===options.primaryArtifactBucket)throw Error('ARTWORK_INDEPENDENT_BUCKET_REQUIRED');
  const journal=new GcsArtworkErasureJournal(options.recoveryBucket,options.environment,client);return {journal,forFamily:(family:string)=>new GcsArtworkRecoveryStore(options.recoveryBucket,family,client)};
}
