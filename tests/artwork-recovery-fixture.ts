import {artFixture as artOnlyFixture,sha} from './artwork-copy-fixture';
import {BACKUP_DOMAINS} from '../src/storage/cloud-recovery';
import {mergeArtworkRemovals,type ArtworkRemovalCheckpoint,type ArtworkRecoveryStore,type ArtworkRecoveryReceipt,type ArtworkErasureJournal,type ArtworkErasureState} from '../server/storage/artwork-recovery';
import type {ArtifactRef} from '../server/storage/artifacts';
export async function backupArtFixture(){const x=await artOnlyFixture();await x.activate([...BACKUP_DOMAINS]);x.d.config.continuity!.nativeArtworkCopies=true;return x;}

export class IndependentSink implements ArtworkRecoveryStore {
  readonly bytes=new Map<string,Buffer>();fail=false;
  readonly points=new Map<string,ArtworkRecoveryReceipt>();
  removals?:ArtworkRemovalCheckpoint;
  async put(bytes:Buffer):Promise<ArtifactRef>{if(this.fail)throw Error('INDEPENDENT_SINK_UNAVAILABLE');const ref:ArtifactRef={storage:'private-artifact-v1',sha256:sha(bytes),bytes:bytes.length};if(!this.bytes.has(ref.sha256))this.bytes.set(ref.sha256,Buffer.from(bytes));return ref;}
  async get(ref:ArtifactRef){if(this.fail)throw Error('INDEPENDENT_SINK_UNAVAILABLE');const bytes=this.bytes.get(ref.sha256);if(!bytes||bytes.length!==ref.bytes||sha(bytes)!==ref.sha256)throw Error('INDEPENDENT_SINK_CORRUPT');return Buffer.from(bytes);}
  async publishRecovery(point:ArtworkRecoveryReceipt,removals:ArtworkRemovalCheckpoint){if(this.fail)throw Error('INDEPENDENT_SINK_UNAVAILABLE');this.points.set(point.ref.sha256,structuredClone(point));this.removals=mergeArtworkRemovals(this.removals,removals);}
  async currentRemovals(_family:string){return structuredClone(this.removals);}
  async recovery(family:string,hash:string){const point=this.points.get(hash);return point?.family===family?structuredClone(point):undefined;}
  async recoveries(family:string,after=''){const all=[...this.points.values()].filter(p=>p.family===family),rows=all.filter(p=>p.ref.sha256>after).sort((a,b)=>a.ref.sha256.localeCompare(b.ref.sha256)),points=rows.slice(0,20);return {points:structuredClone(points),next:rows.length>20?points.at(-1)!.ref.sha256:null,total:all.length};}
}
export class SeparateErasureJournal implements ArtworkErasureJournal {
  erased=false;unavailable=false;
  async initialize(family:string){const value=await this.current(family);if(value.erased)throw Error('ARTWORK_ERASED');return value;}
  async current(family:string):Promise<ArtworkErasureState>{if(this.unavailable)throw Error('ERASURE_JOURNAL_UNAVAILABLE');return {schema:'jems.artwork-erasure-state.v1',family,version:this.erased?1:0,erased:this.erased};}
}
