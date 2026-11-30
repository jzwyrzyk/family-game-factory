import {randomUUID} from 'node:crypto';
import type {FamilyDirectory} from './store';
import type {Documents} from './documents';
import {uuid} from './model';
import {artworkProfilePath} from './artwork-copies';
import {authorizeArtworkRecovery,artworkRecoveryHeadFingerprint,exportIndependentArtwork,type ArtworkRecoveryStore,type ArtworkErasureJournal,type ArtworkErasureState,type ArtworkRecoveryReceipt} from '../storage/artwork-recovery';
import type {ArtworkSketchTombstone} from '../../src/family-beta/artwork-contract';

export interface ArtworkRecoveryScheduleConfig {enabled:boolean;bucket?:string;intervalMs?:number;maxFamiliesPerRun?:number}
export interface ArtworkRecoverySchedule {enabled:boolean;bucket:string|null;intervalMs:number;maxFamiliesPerRun:number}
export interface ArtworkRecoveryBackend {forFamily:(family:string)=>ArtworkRecoveryStore;journal:ArtworkErasureJournal&{initialize:(family:string)=>Promise<ArtworkErasureState>}}
interface ScheduledState {schema:'jems.artwork-recovery-schedule.v1';lastCopiedAt?:number;headFingerprint?:string;receipt?:string;running?:{attempt:string;startedAt:number};retryAfter?:number;failure?:{at:number;code:string}}
export function artworkRecoverySchedule(value:ArtworkRecoveryScheduleConfig|undefined,primaryBucket:string|undefined):ArtworkRecoverySchedule {
  if(value===undefined)return {enabled:false,bucket:null,intervalMs:86400000,maxFamiliesPerRun:1};
  if(!value||typeof value.enabled!=='boolean'||Object.keys(value).some(k=>!['enabled','bucket','intervalMs','maxFamiliesPerRun'].includes(k)))throw Error('ARTWORK_RECOVERY_CONFIGURATION_REQUIRED');
  const intervalMs=value.intervalMs??86400000,maxFamiliesPerRun=value.maxFamiliesPerRun??1,bucket=value.bucket??null;
  if(!Number.isSafeInteger(intervalMs)||intervalMs<300000||intervalMs>30*86400000||!Number.isSafeInteger(maxFamiliesPerRun)||maxFamiliesPerRun<1||maxFamiliesPerRun>4||bucket!==null&&!/^[a-z0-9][a-z0-9._-]{1,220}[a-z0-9]$/.test(bucket)||value.enabled&&(!bucket||!primaryBucket||bucket===primaryBucket))throw Error('ARTWORK_RECOVERY_CONFIGURATION_REQUIRED');
  return {enabled:value.enabled,bucket,intervalMs,maxFamiliesPerRun};
}
const ineligible=(error:unknown)=>error instanceof Error&&/^(BACKUP_SCHEDULE_DENIED|ARTWORK_RECOVERY_DENIED|ARTWORK_RECOVERY_CONSENT_REQUIRED|STORAGE_CONSENT_REQUIRED|STORAGE_DOMAIN_DENIED|FAMILY_ACCESS_PAUSED|CURRENT_NOTICE_REQUIRED|DELETION_PENDING|FAMILY_UNAVAILABLE)$/.test(error.message);
async function plan(d:FamilyDirectory,tx:Documents,id:string){
  const family=await d.family(tx,id),profiles=family.profiles??[];await authorizeArtworkRecovery(d,tx,id,profiles);
  const captured=await Promise.all(profiles.map(async profile=>{const p=artworkProfilePath(id,profile),state=await tx.get<{heads:string[]}>(p),identity=await tx.get<{tombstones:Record<string,ArtworkSketchTombstone>}>(p+'/metadata/identities');return {profile,heads:state?.heads??[],tombstones:Object.values(identity?.tombstones??{})};}));
  return {profiles,meaningful:captured.some(p=>p.heads.length),fingerprint:artworkRecoveryHeadFingerprint(captured)};
}
/** One finite point per family, current complete branch graphs only. A selected
 * bucket/schedule does not manufacture guardian permission or a receipt. */
export async function runScheduledArtworkRecovery(d:FamilyDirectory,id:string,schedule:ArtworkRecoverySchedule,backend:ArtworkRecoveryBackend,now=Date.now()):Promise<{copied:number;pending:boolean;needsHelp:boolean}>{
  const skipped={copied:0,pending:false,needsHelp:false};if(!schedule.enabled)return skipped;
  const path=d.path(id)+'/metadata/artwork-recovery-schedule';let selected:{attempt:string;profiles:string[]}|null;
  try{selected=await d.db.run(async tx=>{
    const current=await plan(d,tx,id),state=await tx.get<ScheduledState>(path);if(!current.meaningful||state?.running||state?.retryAfter!==undefined&&state.retryAfter>now||state?.headFingerprint===current.fingerprint||state?.lastCopiedAt!==undefined&&now-state.lastCopiedAt<schedule.intervalMs)return null;
    const attempt=randomUUID(),next:ScheduledState={schema:'jems.artwork-recovery-schedule.v1',...(state??{}),running:{attempt,startedAt:now}};delete next.retryAfter;delete next.failure;tx.set(path,next);return {attempt,profiles:current.profiles};
  });}catch(error){if(ineligible(error))return skipped;throw error;}
  if(!selected){const state=await d.db.run(tx=>tx.get<ScheduledState>(path),true);return {...skipped,pending:!!state?.running,needsHelp:!!state?.failure};}
  const attempt=selected.attempt,authorize=async(tx:Documents)=>{await authorizeArtworkRecovery(d,tx,id,selected!.profiles);const state=await tx.get<ScheduledState>(path);if(state?.running?.attempt!==attempt)throw Error('ARTWORK_RECOVERY_OPERATION_CHANGED');};
  let enteredCapture=false;try{
    await d.db.run(authorize,true);
    // Conditional initialization never resets a terminal exclusion. Restored
    // targets are quarantined and cannot enter this scheduled capture path.
    await backend.journal.initialize(id);await d.db.run(authorize,true);
    enteredCapture=true;const receipt:ArtworkRecoveryReceipt=await exportIndependentArtwork(d,id,selected.profiles,backend.forFamily(id),backend.journal,authorize);
    await d.db.run(async tx=>{await authorize(tx);tx.set(path,{schema:'jems.artwork-recovery-schedule.v1',lastCopiedAt:now,headFingerprint:receipt.headFingerprint,receipt:receipt.ref.sha256} satisfies ScheduledState);});return {copied:1,pending:false,needsHelp:false};
  }catch(error){
    // Preserve an uncertain operation and its erasure barrier. A timer must not
    // authorize a duplicate external writer or invent a completed backup.
    const code=error instanceof Error&&/^[-A-Z_]{1,80}$/.test(error.message)?error.message:'ARTWORK_RECOVERY_INCOMPLETE';
    const uncertain=(error as {artworkExternalWritePossible?:boolean})?.artworkExternalWritePossible??enteredCapture;
    await d.db.run(async tx=>{const state=await tx.get<ScheduledState>(path);if(state?.running?.attempt===attempt){const next:ScheduledState={...state,failure:{at:Date.now(),code}};if(!uncertain){delete next.running;next.retryAfter=now+60000;}tx.set(path,next);}}).catch(()=>{});throw error;
  }
}

/** Existing authenticated scheduler calls this after its ordinary bounded
 * reconciliation. Scan at most40 family IDs and capture at most1–4 points.
 * The cursor prevents an always-changing first family starving later families. */
export async function runScheduledArtworkRecoveries(d:FamilyDirectory,ids:string[],schedule:ArtworkRecoverySchedule,backend:ArtworkRecoveryBackend,now=Date.now()){
  if(!schedule.enabled)return {copied:0,pending:0};if(ids.length>40||new Set(ids).size!==ids.length||ids.some(id=>!uuid(id)))throw Error('BETA_CAPACITY');
  const cursorPath=d.root+'/metadata/artwork-recovery-cursor',prior=await d.db.run(tx=>tx.get<{after:string}>(cursorPath),true),ordered=[...ids].sort(),offset=prior?ordered.findIndex(id=>id>prior.after):-1,sequence=offset>0?[...ordered.slice(offset),...ordered.slice(0,offset)]:ordered;let copied=0,pending=0,attempted=0,failures=0,last=prior?.after??'';
  for(const id of sequence){try{const result=await runScheduledArtworkRecovery(d,id,schedule,backend,now);copied+=result.copied;attempted+=result.copied;pending+=Number(result.pending);}catch{failures++;attempted++;}last=id;if(attempted>=schedule.maxFamiliesPerRun)break;}
  if(last)await d.db.run(async tx=>tx.set(cursorPath,{after:last,observedAt:now}));if(failures)throw Error('ARTWORK_RECOVERY_RECONCILIATION_INCOMPLETE');return {copied,pending};
}
