import type {Firestore} from '@google-cloud/firestore';
import {databaseFor} from '../storage/database';
import {Storage} from '@google-cloud/storage';
import {readFile} from 'node:fs/promises';
import {uuid,workspaceOf,defaultCapabilities,type Family} from './model';
import {reconcileGeneratedRestoreOperation} from './backup-operations';
import {artworkRoot,artworkErasurePath,type ArtworkErasure} from './artwork-copies';
import {GcsArtworkErasureJournal} from '../storage/artwork-erasure-journal';

export function deletionTarget(f:Family,id:string,requestId:string){
 if(!uuid(id)||!uuid(requestId)||f.id!==id||f.status!=='revoked'||f.request?.kind!=='deletion'||
  f.request.id!==requestId||!['deleting','completed'].includes(f.request.state)||!f.request.approvedAt)throw Error('VERIFIED_DELETION_CASE_REQUIRED');
 return workspaceOf(f);
}
// Dedicated operations identity. Gateway and administrator dashboard cannot list object bytes.
export async function processDeletion(db:Firestore,storage:Storage,config:{environment:string;artifactBucket:string;artworkRecoveryBucket?:string},id:string,requestId:string,apply:boolean){
 if(!/^[-a-z0-9]{1,30}$/.test(config.environment)||!uuid(id)||!uuid(requestId))throw Error('INVALID_CASE');
 const root=db.doc('factoryBeta/'+config.environment),family=root.collection('families').doc(id);
 const snapshot=await family.get();if(!snapshot.exists)throw Error('INVALID_CASE');
 const f=snapshot.data() as Family,workspace=deletionTarget(f,id,requestId);
 // Admissions read the family state and create this barrier atomically before
 // any external write. Deletion was already fenced by the approved revoked case.
 // An old or failed operation is unresolved, never presumed safe after a timeout.
 if(apply){
  // Lost replies may leave a completed restore's barrier. Its atomic receipt
  // proves completion even after access was revoked. Unknown writes stay held.
  const operations=await db.collection('factoryBackupSchedules/'+workspace+'/activeOperations').limit(100).get();
  for(const operation of operations.docs)await db.runTransaction(async native=>{
   await reconcileGeneratedRestoreOperation({get:async<T>(path:string)=>{const row=await native.get(db.doc(path));return row.exists?row.data() as T:undefined;},delete:path=>{native.delete(db.doc(path));}},family.path,id,workspace,operation.id);
  });
 }
 const pending=await db.collection('factoryBackupSchedules/'+workspace+'/activeOperations').limit(1).get();
 if(!apply)return {authorized:true,workspace,apply:false,pendingStorageOperations:!pending.empty};
 if(!pending.empty)throw Error('STORAGE_OPERATIONS_PENDING');
 // A restore must consult a current exclusion outside its old archive. Keep the
 // minimal local marker outside the subtree erased below, and mirror it to the
 // independent recovery authority before removing those retained originals.
 const recovery=await family.collection('artwork-recovery').limit(1).get();
 const recoveryLocation=(await family.collection('metadata').doc('artwork-recovery-location').get()).data() as {bucket?:string;environment?:string}|undefined;
 if((!recovery.empty||recoveryLocation)&&!config.artworkRecoveryBucket||recoveryLocation&&(recoveryLocation.bucket!==config.artworkRecoveryBucket||recoveryLocation.environment!==config.environment))throw Error('ARTWORK_RECOVERY_ERASURE_CONFIGURATION_REQUIRED');
 if(config.artworkRecoveryBucket)await new GcsArtworkErasureJournal(config.artworkRecoveryBucket,config.environment,storage).erase(id);
 await db.runTransaction(async tx=>{const current=(await tx.get(family)).data() as Family;deletionTarget(current,id,requestId);tx.set(db.doc(artworkErasurePath(config.environment,id)),{schema:'jems.artwork-erasure.v1',family:id,version:1,erasedAt:Date.now(),caseId:requestId,all:true} satisfies ArtworkErasure);});
 if(config.artworkRecoveryBucket){const recoveryBucket=storage.bucket(config.artworkRecoveryBucket),recoveryPrefix='factory/artwork-recovery-'+id+'/';
  for(;;){const [files]=await recoveryBucket.getFiles({prefix:recoveryPrefix,versions:true,autoPaginate:false,maxResults:100});if(!files.length)break;for(const file of files){if(!file.name.startsWith(recoveryPrefix)||!file.metadata.generation)throw Error('OBJECT_SCOPE_UNCONFIRMED');await file.delete({ifGenerationMatch:file.metadata.generation,ignoreNotFound:true});}}
 }
 const prefix='factory/'+workspace+'/',bucket=storage.bucket(config.artifactBucket);
 // Include noncurrent object generations. Bucket soft-delete holds and backup retention are tracked separately.
 for(;;){
  const [files]=await bucket.getFiles({prefix,versions:true,autoPaginate:false,maxResults:100});
  if(!files.length)break;
  for(const file of files){if(!file.name.startsWith(prefix)||!file.metadata.generation)throw Error('OBJECT_SCOPE_UNCONFIRMED');
   await file.delete({ifGenerationMatch:file.metadata.generation,ignoreNotFound:true});}
 }
 await db.recursiveDelete(db.doc('factoryWorkspaces/'+workspace));
 await db.recursiveDelete(db.doc('factoryContinuity/'+workspace));
 await db.recursiveDelete(db.doc('factoryBackupSchedules/'+workspace));
 await db.recursiveDelete(db.doc(artworkRoot(id)));
 for(const collection of ['verification','jobs']){
  for(;;){const page=await root.collection(collection).where('familyId','==',id).limit(300).get();if(page.empty)break;
   const batch=db.batch();for(const row of page.docs)batch.delete(row.ref);await batch.commit();}
 }
 for(const path of ['acknowledgments','metadata','usage','continuity','storage-consents','backup-scans','generated-restores','artwork-recovery','artwork-restores','requests','request-operations','request-events'])await db.recursiveDelete(family.collection(path));
 await db.runTransaction(async tx=>{
  const current=(await tx.get(family)).data() as Family;deletionTarget(current,id,requestId);
  tx.set(family,{id,workspace,status:'revoked',guardian:{id:'retired',contactRef:'retired'},profiles:[],capabilities:defaultCapabilities(),
   allowance:0,paused:true,generationPaused:true,plays:[],createdAt:current.createdAt,request:{...current.request,state:'completed'}});
 });
 return {authorized:true,workspace,apply:true,pendingStorageOperations:false};
}
async function main(){
 const [mode,id,requestId]=process.argv.slice(2);
 if(!['--check','--apply-verified-case'].includes(mode)||!process.env.JEMS_PRIVACY_OPERATIONS_CONFIG)throw Error('OPERATIONS_CONFIGURATION_REQUIRED');
 const cfg=JSON.parse(await readFile(process.env.JEMS_PRIVACY_OPERATIONS_CONFIG,'utf8'));
 if(typeof cfg.projectId!=='string'||typeof cfg.artifactBucket!=='string'||!cfg.projectId||!cfg.artifactBucket)throw Error('OPERATIONS_CONFIGURATION_REQUIRED');
 const result=await processDeletion(databaseFor(cfg),new Storage({projectId:cfg.projectId}),cfg,id,requestId,mode==='--apply-verified-case');
 console.log(JSON.stringify({verified:result.authorized,applied:result.apply,pendingStorageOperations:result.pendingStorageOperations}));
}
if(process.argv[1]?.endsWith('/beta/erase.ts'))void main().catch(()=>{console.error('Privacy case incomplete. The case can be checked and retried.');process.exitCode=1;});
