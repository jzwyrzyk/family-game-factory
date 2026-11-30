import {Storage} from '@google-cloud/storage';
import {uuid} from '../beta/model';
import type {ArtworkErasureJournal,ArtworkErasureState} from './artwork-recovery';

/** A minimal monotone exclusion ledger outside every family's removable object
 * prefix. The recovery bucket must be independently configured and operated;
 * this adapter creates neither that bucket nor a retention policy. */
export class GcsArtworkErasureJournal implements ArtworkErasureJournal {
  private bucket;
  constructor(bucket:string,private environment:string,client=new Storage()){
    if(!/^[a-z0-9][a-z0-9._-]{1,220}[a-z0-9]$/.test(bucket)||!/^[-a-z0-9]{1,30}$/.test(environment))throw Error('ARTWORK_RECOVERY_CONFIGURATION_REQUIRED');this.bucket=client.bucket(bucket);
  }
  private file(id:string){if(!uuid(id))throw Error('INVALID_FAMILY');return this.bucket.file('jems-erasure-ledger/'+this.environment+'/artwork-families/'+id+'.json');}
  async current(family:string):Promise<ArtworkErasureState>{
    try{const [bytes]=await this.file(family).download({start:0,end:4096});const row=JSON.parse(bytes.toString('utf8')) as ArtworkErasureState;
      if(row.schema!=='jems.artwork-erasure-state.v1'||row.family!==family||!Number.isSafeInteger(row.version)||row.version<0||typeof row.erased!=='boolean')throw Error();return row;
    }catch{throw Error('ARTWORK_ERASURE_AUTHORITY_UNAVAILABLE');}
  }
  /** The first capture can register an active family; a prior erased family is
   * never reset. ifGenerationMatch:0 is the authority, not an existence probe. */
  async initialize(family:string){
    const value:ArtworkErasureState={schema:'jems.artwork-erasure-state.v1',family,version:0,erased:false};
    try{await this.file(family).save(JSON.stringify(value),{resumable:false,preconditionOpts:{ifGenerationMatch:0},metadata:{contentType:'application/json',cacheControl:'private,no-store'}});}catch(error){if((error as {code?:number}).code!==412)throw Error('ARTWORK_ERASURE_AUTHORITY_UNAVAILABLE');}
    const current=await this.current(family);if(current.erased)throw Error('ARTWORK_ERASED');return current;
  }
  async erase(family:string){
    // Whole-family erasure is terminal. Repeating the same true marker cannot
    // restore authority or decrease a prior allowed-generation decision.
    const value:ArtworkErasureState={schema:'jems.artwork-erasure-state.v1',family,version:1,erased:true};
    await this.file(family).save(JSON.stringify(value),{resumable:false,metadata:{contentType:'application/json',cacheControl:'private,no-store'}});
    const current=await this.current(family);if(!current.erased)throw Error('ARTWORK_ERASURE_AUTHORITY_UNAVAILABLE');return current;
  }
}
