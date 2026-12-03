import {originalFor} from '../assets/art-lineage';
import {sceneAssetSlots} from '../creation/model';
import {artEdition,type ProtectedGameArt} from '../game-art/edition';
import {validateArtRoles} from '../game-art/roles';
import {retainedPins} from '../game-art/bindings';
import {indexedStoragePreview} from './native-workspace';
import {mapTransferredAdultBackup,transferredAdultMappings,remoteRecoveryReferences,remoteSessionReferences,requestAdultRecovery,type AdultRecoveryMapping} from './adult-transfer-recovery';
import {REWARDS_DB_NAME} from '../rewards/store';
import {WORKSPACE_KEY,validateIndexedNativeWorkspace} from '../factory/workspace';
import {STUDIO_KEY} from '../studio/notebook';
import {CREATION_KEY} from '../creation/storage';
import {captureCreationRecovery,mergeCreationRecovery,restoreCreationRecovery,creationSnapshotsOf,type CreationRecoverySnapshot} from './creation-recovery';
import {captureNotebookRecovery,mergeNotebookRecovery,restoreNotebookRecovery,notebookSnapshotsOf,type NotebookRecoverySnapshot} from './notebook-recovery';
import {activeRig} from '../drawing/store';
import {artDatabase} from '../drawing/library';
import {captureNativeRecovery,mergeNativeRecovery,restoreNativeRecovery,nativeSnapshotsOf,type NativeRecoverySnapshot} from './native-recovery';
import {continuityTransport} from './synchronizer';
import {requireCloudRecovery,uploadCloudRecovery,readCloudRecovery,listCloudRecovery,type CloudRecoveryTransport} from './cloud-recovery';
import {currentAdultSession} from '../adult-pilot/session';
import {adultRecoveryStorage,verifyAdultRecovery} from './adult-recovery';
import {PalsStore,PALS_DB_NAME} from '../pals/store';
import {adultStorageKey} from '../adult-pilot/storage';
import {adultWorkspaceId} from '../adult-pilot/storage';
import {exportArtBundle,validateArtBundle,restoreFamilyArtBundles,type ArtBundle} from '../drawing/transfer';
import {assemblyHash} from '../creation/private-art';
import {withPalsMaintenance} from '../pals/service';
import type {RewardsController} from '../rewards/service';
import {applyFamilyRewardBackup,captureFamilyRewardPayload,validateFamilyRewardBackup,rewardBackupCommitted} from '../rewards/backup';
import {assertRewardSourceLockHeld} from '../rewards/write-guard';
import {buildRecoveryArchive,RecoveryVault,validateRecoveryArchive,recoveryHash,type RecoveryArchive,type RecoveryScope} from './recovery-vault';
import {requireParentAccess,type ParentAccessGrant} from '../parent/access';
import {recordId} from './record-contract';
import {backupGuide} from './backup-guide';

export interface FamilyWorkshopCopy {schema:'jems.family-workshop-copy.v1';pointId:string;checksum:string}
function workshopCopy(value:unknown):FamilyWorkshopCopy {
 const copy=value as FamilyWorkshopCopy;
 if(!copy||Object.keys(copy).length!==3||copy.schema!=='jems.family-workshop-copy.v1'||typeof copy.pointId!=='string'||!/^scheduled-[a-f0-9]{48}$/.test(copy.pointId)||typeof copy.checksum!=='string'||!/^[a-f0-9]{64}$/.test(copy.checksum))throw Error('This copy has an invalid workshop reference.');
 return copy;
}
export interface CompleteBackup {workshop?:FamilyWorkshopCopy;preparedDomains?:true;provenance?:{schema:'jems.adult-recovery-map.v1';sourceScope:RecoveryScope;sourcePointId:string;sourceChecksum:string;targetAudience:string};progress:Record<string,any>;art:{owner:string;bundle:ArtBundle;activeRigId?:string|null}[];native?:NativeRecoverySnapshot[];notebooks?:NotebookRecoverySnapshot[];creations?:CreationRecoverySnapshot[]}
export function completeSources(snapshot:CompleteBackup){
 const owners=snapshot.progress.profiles?.map((p:any)=>p.id)??[];
 const native=nativeSnapshotsOf(snapshot.progress.factoryWorkspace,owners).map(row=>snapshot.native?.find(x=>x.owner===row.owner)??row),notebooks=notebookSnapshotsOf(snapshot.progress.factoryStudio,owners).map(row=>snapshot.notebooks?.find(x=>x.owner===row.owner)??row),creations=creationSnapshotsOf(snapshot.progress.factoryCreation,owners).map(row=>snapshot.creations?.find(x=>x.owner===row.owner)??row);
 return {native,notebooks,creations};
}
export async function checkCompleteArtwork(snapshot:CompleteBackup):Promise<void>{
 const owners=snapshot.progress.profiles?.map((p:any)=>p.id);if(!Array.isArray(owners)||!owners.length||new Set(owners).size!==owners.length||snapshot.art.length!==owners.length||new Set(snapshot.art.map(x=>x.owner)).size!==owners.length||snapshot.art.some(x=>!owners.includes(x.owner)))throw Error('This backup is missing a player’s original artwork.');
 const pictureIds = new Set<string>(), rigIds = new Set<string>();
 for (const entry of snapshot.art) {
   await validateArtBundle(entry.bundle);
   for (const [records, ids] of [[entry.bundle.drawings, pictureIds], [entry.bundle.rigs, rigIds]] as const) {
     for (const {id} of records) {
       if (ids.has(id)) throw Error('An artwork version in this backup belongs to more than one player.');
       ids.add(id);
     }
   }
   if (entry.activeRigId != null && !entry.bundle.rigs.some(rig => rig.id === entry.activeRigId)) throw Error('The selected movement version is missing.');
 }
 const find=(owner:string)=>snapshot.art.find(x=>x.owner===owner)?.bundle,sources=completeSources(snapshot);
 for(const {owner,notebook} of sources.notebooks){
  const images=new Map(find(owner)?.drawings.map(d=>[d.id,{...d,owner}]));
  for(const session of notebook.sessions)for(const pin of session.gameArt?retainedPins(session.gameArt):[]){
   const image=images.get(pin.drawingId);
   if(!image||image.sha256!==pin.sha256)throw Error('Restore the exact picture for this saved game idea.');
   const root=originalFor(image,images);
   if(root.id!==pin.logicalId||root.sha256!==pin.originalSha256)throw Error('The original picture for this saved game idea changed.');
  }
 }
 for(const {owner,workspace}of sources.native)for(const revision of workspace.revisions){if(revision.drawingRigId&&!find(owner)?.rigs.some(r=>r.id===revision.drawingRigId))throw Error('A saved game is missing its original movement artwork. Restore that art before making a complete recovery point.');}
 for(const {owner,workspace}of sources.creations)for(const revision of [...workspace.revisions,...workspace.drafts])for(const actor of sceneAssetSlots(revision.scene)){const ref=/^art:(image|rig):([A-Za-z0-9_-]{1,100}):([a-f0-9]{64})$/.exec(actor.assetId);if(!ref)continue;const bundle=find(owner);if(ref[1]==='image'){if(!bundle?.drawings.some(x=>x.id===ref[2]&&x.sha256===ref[3]))throw Error('A coding scene is missing its original picture.');}else{const rig=bundle?.rigs.find(x=>x.id===ref[2]);if(!rig||await assemblyHash(rig.assembly)!==ref[3])throw Error('A coding scene is missing its exact movement version.');}}
}
function checkPreparedDomains(snapshot:CompleteBackup){
 if(!snapshot.preparedDomains){if(JSON.stringify(mergeCreationRecovery(snapshot.progress.factoryCreation,snapshot.creations??[]))!==JSON.stringify(snapshot.progress.factoryCreation)||JSON.stringify(mergeNativeRecovery(snapshot.progress.factoryWorkspace,snapshot.native??[]))!==JSON.stringify(snapshot.progress.factoryWorkspace)||JSON.stringify(mergeNotebookRecovery(snapshot.progress.factoryStudio,snapshot.notebooks??[]))!==JSON.stringify(snapshot.progress.factoryStudio))throw Error('Prepared records do not match the complete recovery snapshot.');return;}
 const sources=completeSources(snapshot);for(const row of sources.native)validateIndexedNativeWorkspace(row.workspace,row.owner);for(const row of sources.creations)mergeCreationRecovery({schema:'jems.creation.workspace.v1',projects:[],revisions:[],drafts:[],attempts:[]},[row]);for(const row of sources.notebooks){mergeNotebookRecovery({version:1,sessions:[],active:{}},[row]);const workspace=sources.native.find(x=>x.owner===row.owner)!.workspace;for(const session of row.notebook.sessions)if(session.projectId&&!workspace.projects.some(p=>p.id===session.projectId&&p.owner===row.owner))throw Error('A private notebook is missing its own saved game.');}
}
export async function encodeCompleteBackup(scope:RecoveryScope,snapshot:CompleteBackup,label:string,id?:string,createdAt?:string):Promise<RecoveryArchive>{
 checkPreparedDomains(snapshot);await checkCompleteArtwork(snapshot);if(JSON.stringify([...scope.owners].sort())!==JSON.stringify(snapshot.progress.profiles.map((p:any)=>p.id).sort()))throw Error('Recovery profile ownership changed.');
 const values:Record<string,string>={progress:JSON.stringify(snapshot.progress)};if(snapshot.workshop){if(scope.audience!=='family')throw Error('This workshop copy belongs to a family.');values.workshop=JSON.stringify(workshopCopy(snapshot.workshop));}if(snapshot.provenance)values.provenance=JSON.stringify(snapshot.provenance);if(snapshot.preparedDomains)values['prepared-domains']='true';for(const [i,entry]of (snapshot.creations??[]).entries())values[`creation-${i}`]=JSON.stringify(entry);for(const [i,entry]of (snapshot.notebooks??[]).entries())values[`notebook-${i}`]=JSON.stringify(entry);for(const [i,entry]of (snapshot.native??[]).entries())values[`native-${i}`]=JSON.stringify(entry);for(const [i,entry] of snapshot.art.entries())values[`art-${i}`]=JSON.stringify(entry);return buildRecoveryArchive(scope,label,values,id,createdAt);
}
export async function decodeCompleteBackup(archive:RecoveryArchive,scope:RecoveryScope):Promise<CompleteBackup>{
 const values=await validateRecoveryArchive(archive,scope);if(!values.progress||Object.keys(values).some(key=>key!=='progress'&&key!=='workshop'&&key!=='provenance'&&key!=='prepared-domains'&&!/^(art|native|notebook|creation)-[0-5]$/.test(key)))throw Error('This complete backup uses unsupported records.');
 if(values['prepared-domains']!==undefined&&values['prepared-domains']!=='true')throw Error('The prepared recovery format is unsupported.');
 if(values.workshop!==undefined&&scope.audience!=='family')throw Error('This workshop copy belongs to a family.');
 const snapshot:CompleteBackup={...(values.workshop!==undefined?{workshop:workshopCopy(JSON.parse(values.workshop))}:{}),...(values['prepared-domains']?{preparedDomains:true}:{}),...(values.provenance?{provenance:JSON.parse(values.provenance)}:{}),progress:JSON.parse(values.progress),art:Object.entries(values).filter(([key])=>key.startsWith('art-')).sort(([a],[b])=>a.localeCompare(b)).map(([,text])=>JSON.parse(text)),creations:Object.entries(values).filter(([key])=>key.startsWith('creation-')).sort(([a],[b])=>a.localeCompare(b)).map(([,text])=>JSON.parse(text)),notebooks:Object.entries(values).filter(([key])=>key.startsWith('notebook-')).sort(([a],[b])=>a.localeCompare(b)).map(([,text])=>JSON.parse(text)),native:Object.entries(values).filter(([key])=>key.startsWith('native-')).sort(([a],[b])=>a.localeCompare(b)).map(([,text])=>JSON.parse(text))};
 if(snapshot.provenance&&(snapshot.provenance.schema!=='jems.adult-recovery-map.v1'||snapshot.provenance.targetAudience!==scope.audience||!/^adult:[a-f0-9-]{36}$/i.test(snapshot.provenance.sourceScope?.audience)||!/^[a-f0-9]{64}$/.test(snapshot.provenance.sourceChecksum)||typeof snapshot.provenance.sourcePointId!=='string'))throw Error('The private recovery provenance is invalid.');
 if(JSON.stringify([...archive.manifest.scope.owners].sort())!==JSON.stringify(snapshot.progress.profiles?.map((p:any)=>p.id).sort()))throw Error('Recovery profile ownership does not match its manifest.');if(snapshot.native?.some(x=>!snapshot.progress.profiles.some((p:any)=>p.id===x.owner))||new Set(snapshot.native?.map(x=>x.owner)).size!==(snapshot.native?.length??0))throw Error('Prepared library ownership is invalid.');if(snapshot.notebooks?.some(x=>!snapshot.progress.profiles.some((p:any)=>p.id===x.owner))||new Set(snapshot.notebooks?.map(x=>x.owner)).size!==(snapshot.notebooks?.length??0))throw Error('Prepared notebook ownership is invalid.');if(snapshot.creations?.some(x=>!snapshot.progress.profiles.some((p:any)=>p.id===x.owner))||new Set(snapshot.creations?.map(x=>x.owner)).size!==(snapshot.creations?.length??0))throw Error('Prepared scene ownership is invalid.');checkPreparedDomains(snapshot);await checkCompleteArtwork(snapshot);return snapshot;
}
export function transferredRecoveryScope(scope:RecoveryScope,storage:Pick<Storage,'getItem'>=localStorage):RecoveryScope|null {
 const raw=storage.getItem('jems-recovery-origin-transfer-v1');if(!raw)return null;
 let receipt:any;try{receipt=JSON.parse(raw);}catch{throw Error('The household recovery transfer receipt is damaged. Keep the original device.');}
 if(receipt.schema!=='jems.recovery-origin-transfer.v1'||receipt.targetOrigin!==scope.origin||receipt.sourceOrigin===receipt.targetOrigin||!['familyId','workspace'].every(k=>typeof receipt[k]==='string'&&/^[\w-]{1,100}$/.test(receipt[k])&&!receipt[k].startsWith('beta-'))||!/^[a-f0-9]{64}$/.test(receipt.archiveSha256))throw Error('The household recovery transfer does not match this origin.');
 for(const origin of [receipt.sourceOrigin,receipt.targetOrigin]){const url=new URL(origin);if(url.protocol!=='https:'||url.origin!==origin||/^f-[a-f\d-]{36}\./i.test(url.hostname))throw Error('Recovery transfer requires the approved household origins.');}
 return {...scope,origin:receipt.sourceOrigin};
}
function archiveScope(archive:RecoveryArchive,scope:RecoveryScope):RecoveryScope {
 if(archive.manifest.scope.origin===scope.origin)return scope;
 if(scope.audience!=='family')throw Error('Use Review transferred private copies to verify this earlier private workspace.');
 const source=transferredRecoveryScope(scope);if(!source||source.origin!==archive.manifest.scope.origin)throw Error('This recovery point belongs to another origin. Use the approved household transfer first.');return source;
}
function currentScope():RecoveryScope {const FG=(window as any).FG,adult=adultWorkspaceId();return {origin:location.origin,audience:adult??'family',owners:adult?[adult]:FG.store.familyProfiles().map((p:any)=>p.id)};}
const recoveryTransport=(profile=String((window as any).FG.store.current().id))=>continuityTransport(profile) as unknown as CloudRecoveryTransport;
function currentVault(){const scope=currentScope();return new RecoveryVault(scope,()=>{assertRewardSourceLockHeld();if(currentScope().audience!==scope.audience||scope.audience!=='family'&&currentAdultSession()?.profileId!==scope.audience||location.origin!==scope.origin)throw Error('The selected workspace changed. Reopen recovery for this family.');});}
async function requestGenerated(path:string,body:object) {
 if(adultWorkspaceId())return requestAdultRecovery('/v1/recovery/generated/'+path,body);
 const response=await fetch('/v1/recovery/generated/'+path,{method:'POST',credentials:'same-origin',redirect:'error',cache:'no-store',headers:{'Content-Type':'application/json','X-Factory-Request':'1'},body:JSON.stringify({profile:(window as any).FG.store.current().id,...body})});
 if(!response.ok)throw Error('Workshop recovery could not be verified. Reopen this copy to check again.');
 return response.json();
}
type WorkshopArtBinding=Omit<ProtectedGameArt,'nonce'>&{revision:string};
type WorkshopInventory={pointId:string;checksum:string}&(
 {revisionIds:string[];versions?:never;artBindings?:never}|
 {versions:string[];artBindings:WorkshopArtBinding[];revisionIds?:never}
);
export function verifyWorkshopInventory(snapshot:CompleteBackup,inventory:WorkshopInventory,origin:string) {
 const copy=workshopCopy(snapshot.workshop);
 if(!inventory||inventory.pointId!==copy.pointId||inventory.checksum!==copy.checksum)throw Error('The workshop inventory does not match this copy.');
 const ids=inventory.revisionIds??inventory.versions;
 if(!Array.isArray(ids)||ids.length>512||!ids.every(recordId)||new Set(ids).size!==ids.length)throw Error('The workshop version list is invalid.');
 const available=new Set(ids),bindings=new Map<string,WorkshopArtBinding>(),pinsByRevision=new Map<string,string>();
 if(inventory.versions!==undefined){
  if(inventory.revisionIds!==undefined||!Array.isArray(inventory.artBindings)||!inventory.artBindings.length||inventory.artBindings.length>ids.length)throw Error('The workshop picture bindings are invalid.');
 }else if(inventory.artBindings!==undefined)throw Error('The workshop picture bindings are invalid.');
 for(const binding of inventory.artBindings??[]){
  if(!binding||!available.has(binding.revision)||bindings.has(binding.revision)||!snapshot.progress.profiles.some((p:{id:string})=>p.id===binding.owner)||!recordId(binding.requestId)||!/^[a-f0-9]{64}$/.test(binding.digest))throw Error('The workshop picture binding is invalid or belongs to a different player.');
  validateArtRoles(binding.roles);bindings.set(binding.revision,binding);
 }
 for(const {owner,notebook} of completeSources(snapshot).notebooks)for(const session of notebook.sessions){
  const needed=new Set(remoteSessionReferences(session));
  if(session.job?.revisionId)needed.add(session.job.revisionId);
  if(session.pendingCopy)needed.add(session.pendingCopy.sourceRevisionId);
  for(const edition of session.gameArt?.editions??[])if(edition.revision)needed.add(edition.revision);
  for(const revision of needed){
   if(!available.has(revision))throw Error('A saved notebook needs a workshop version missing from this copy. Keep the original notebook and workshop.');
   const binding=bindings.get(revision),edition=artEdition(session.gameArt,origin,revision,owner,binding);
   if(!edition)continue;
   const pins=JSON.stringify(edition.pins.map(p=>[p.role,p.logicalId,p.originalSha256,p.drawingId,p.sha256]).sort(([a],[b])=>a.localeCompare(b)));
   if(pinsByRevision.has(revision)&&pinsByRevision.get(revision)!==pins)throw Error('Two notebooks disagree about the original pictures for this game.');
   pinsByRevision.set(revision,pins);
  }
 }
 if([...bindings.keys()].some(id=>!pinsByRevision.has(id)))throw Error('A workshop game needs its original picture edition from another device. Keep the original devices and save their work before making a family copy.');
}
function assertFamilyWorkshop(scope:RecoveryScope,access:ParentAccessGrant) {
 access.assertCurrent();
 const current=currentScope();
 if(document.documentElement.dataset.privateBeta!=='true'||scope.audience!=='family'||current.audience!=='family'||scope.origin!==current.origin||JSON.stringify([...scope.owners].sort())!==JSON.stringify([...current.owners].sort()))throw Error('Open Parent Mode in the original registered family workspace for this workshop copy.');
}
async function copyFamilyWorkshop(archive:RecoveryArchive,access:ParentAccessGrant) {
 const scope=archive.manifest.scope;
 assertFamilyWorkshop(scope,access);
 const snapshot=await decodeCompleteBackup(archive,scope);
 if(!snapshot.workshop){
  await access.recheck();assertFamilyWorkshop(scope,access);
  const point=await requestGenerated('capture',{requestId:'device-'+archive.manifest.checksum});
  snapshot.workshop=workshopCopy({schema:'jems.family-workshop-copy.v1',pointId:point.pointId,checksum:point.checksum});
 }
 await access.recheck();assertFamilyWorkshop(scope,access);
 verifyWorkshopInventory(snapshot,await requestGenerated('inventory',{pointId:snapshot.workshop.pointId}),scope.origin);
 if(archive.manifest.parts.some(part=>part.name==='workshop'))return archive;
 const id='family-'+await recoveryHash(JSON.stringify([archive.manifest.checksum,snapshot.workshop]));
 const linked=await encodeCompleteBackup(scope,snapshot,'Family device and workshop copy',id,archive.manifest.createdAt);
 await access.recheck();assertFamilyWorkshop(scope,access);
 await currentVault().save(linked);
 return linked;
}
export async function captureCompleteRecovery(rewards:RewardsController,label='Saved recovery point'):Promise<RecoveryArchive>{
 const FG=(window as any).FG;await FG.studio?.flushDraft?.();await FG.creation?.flush?.();const vault=currentVault();
 // An initial legacy-art migration may still be finishing after Home's bounded
 // presence check. Finish that preparation before maintenance forbids writes;
 // otherwise capture would invalidate the very source it is waiting to read.
 const artwork=await artDatabase();artwork.close();if(currentScope().audience!==vault.scope.audience)throw Error('Recovery workspace changed.');
 return withPalsMaintenance(pals=>rewards.maintenance(async ledger=>{const progress=await captureFamilyRewardPayload(FG,ledger,pals) as Record<string,any>;if(!Array.isArray(progress.profiles))throw Error('Saved progress needs repair before a complete recovery point can be made. Export the preserved records first.');const guard=()=>{assertRewardSourceLockHeld();if(currentScope().audience!==vault.scope.audience)throw Error('Recovery workspace changed.');};const native=await captureNativeRecovery(vault.scope.owners,guard);const notebooks=await captureNotebookRecovery(vault.scope.owners,guard);const creations=await captureCreationRecovery(vault.scope.owners,guard);const art=[];for(const owner of vault.scope.owners)art.push({owner,bundle:await exportArtBundle(owner),activeRigId:(await activeRig(owner))?.id??null});const archive=await encodeCompleteBackup(vault.scope,{progress,art,native,notebooks,creations,preparedDomains:true},label);await vault.save(archive);return archive;}));
}
export async function restoreCompleteRecovery(rewards:RewardsController,archive:RecoveryArchive,attemptId?:string,parentAccess?:ParentAccessGrant):Promise<'restored'|'already-restored'>{
 parentAccess?.assertCurrent();
 const FG=(window as any).FG,vault=currentVault(),beta=document.documentElement.dataset.privateBeta==='true';let cloudUntil=0;const refreshCloud=async()=>{if(!beta)return;const status=await requireCloudRecovery(recoveryTransport());cloudUntil=Number((status as {guardianUntil?:number}).guardianUntil);if(!Number.isFinite(cloudUntil)||cloudUntil<=Date.now()||JSON.stringify([...status.profiles].sort())!==JSON.stringify([...vault.scope.owners].sort()))throw Error('Reopen current grown-up access for every registered player before restoring.');};await refreshCloud();const adult=adultWorkspaceId(),adultGuard=adult?await verifyAdultRecovery(adult):undefined;
 const acceptedScope=archiveScope(archive,vault.scope),snapshot=await decodeCompleteBackup(archive,acceptedScope),plan=validateFamilyRewardBackup(JSON.stringify(snapshot.progress),FG.store.validateBackup,rewards.store(),new PalsStore(adultStorageKey(PALS_DB_NAME,adult)),adult??'family');
 if((snapshot.native?.length||snapshot.notebooks?.length||snapshot.creations?.length)&&!indexedStoragePreview())throw Error('Open the storage preview build to restore this prepared copy. Your original records and recovery copy are safe.');
 if(document.documentElement.dataset.privateBeta==='true'&&JSON.stringify([...plan.owners].sort())!==JSON.stringify([...vault.scope.owners].sort()))throw Error('This recovery point has different registered family profiles. Ask the guardian to verify the source.');
 if(attemptId!==undefined&&!/^[a-f0-9-]{36}$/.test(attemptId))throw Error('The reviewed restoration identity is invalid.');const restorePointId=attemptId?'restore-'+await recoveryHash(JSON.stringify([archive.manifest.scope,archive.manifest.id,archive.manifest.checksum,attemptId])):archive.manifest.id;
 if(snapshot.workshop&&(!parentAccess||!attemptId))throw Error('Preview this family copy and choose Restore to recover its workshop and device records.');
 const previous=await vault.receipt(restorePointId);if(previous?.phase==='complete')return 'already-restored';
 if(!adult&&FG.store.backupChangesGrades(plan.base))await FG.verifyParentSettings();
 if(currentScope().audience!==vault.scope.audience)throw Error('The workspace changed. Nothing was replaced.');
 // Keep a complete original recovery point before the first modifying step.
 if(localStorage.getItem(adultStorageKey(COMPLETE_RESTORE_KEY,adult))!==null)throw Error('Reload Jems to finish the previous recovery first.');
 if(snapshot.workshop){
  const {pointId,checksum}=snapshot.workshop;
  await parentAccess!.recheck();assertFamilyWorkshop(acceptedScope,parentAccess!);
  verifyWorkshopInventory(snapshot,await requestGenerated('inventory',{pointId}),acceptedScope.origin);
  await parentAccess!.recheck();assertFamilyWorkshop(acceptedScope,parentAccess!);
  const receipt=await requestGenerated('restore',{pointId,checksum,attemptId,approved:true});
  if(receipt.pointId!==pointId||receipt.checksum!==checksum||receipt.attemptId!==attemptId)throw Error('Workshop recovery is awaiting its matching receipt. Choose Restore on this same copy to continue.');
 }
 // Repair only verified missing originals before the safety capture. Existing
 // picture bytes, movement versions and active pointers are never replaced;
 // otherwise one missing referenced image would prevent its own recovery.
 await parentAccess?.recheck();
 await withPalsMaintenance(()=>rewards.maintenance(async()=>{const guard=()=>{assertRewardSourceLockHeld();parentAccess?.assertCurrent();adultGuard?.();if(beta&&Date.now()>=cloudUntil||adultWorkspaceId()!==adult||location.origin!==vault.scope.origin)throw Error('Recovery access changed.');};await restoreFamilyArtBundles(snapshot.art.map(({owner,bundle})=>({owner,bundle})),plan.owners,guard);}));
 const before=await captureCompleteRecovery(rewards,'Before restore'),rollbackId=before.manifest.id,baseline=completeSources(await decodeCompleteBackup(before,vault.scope)),incoming=completeSources(snapshot);
 if(acceptedScope.origin===vault.scope.origin)await vault.save(archive);await vault.recordRestore(restorePointId,rollbackId,'prepared');
 await withPalsMaintenance(pals=>rewards.maintenance(async ledger=>{
  await refreshCloud();await parentAccess?.recheck();const authorized=()=>{assertRewardSourceLockHeld();parentAccess?.assertCurrent();if(beta&&Date.now()>=cloudUntil)throw Error('Grown-up recovery access ended. Reopen it to continue.');adultGuard?.();if(adultWorkspaceId()!==adult||location.origin!==vault.scope.origin)throw Error('Recovery access changed.');};
  localStorage.setItem(adultStorageKey(COMPLETE_RESTORE_KEY,adult),JSON.stringify({schema:'jems.complete-restore.v1',scope:vault.scope,pointId:restorePointId,sourcePointId:archive.manifest.id,rollbackId}));
  await restoreFamilyArtBundles(snapshot.art,plan.owners,authorized);
  const restoredCreation=await restoreCreationRecovery(incoming.creations,crypto.randomUUID(),authorized,baseline.creations.filter(row=>snapshot.creations?.some(x=>x.owner===row.owner))),restoredNotebook=await restoreNotebookRecovery(incoming.notebooks,crypto.randomUUID(),authorized,baseline.notebooks.filter(row=>snapshot.notebooks?.some(x=>x.owner===row.owner))),restoredNative=await restoreNativeRecovery(incoming.native,crypto.randomUUID(),authorized,baseline.native.filter(row=>snapshot.native?.some(x=>x.owner===row.owner)));const preservedIndexed=[[CREATION_KEY,restoredCreation],[STUDIO_KEY,restoredNotebook],[WORKSPACE_KEY,restoredNative]].filter(([,owners])=>plan.owners.every(owner=>(owners as string[]).includes(owner))).map(([key])=>key as string);await vault.recordRestore(restorePointId,rollbackId,'art-restored');
  await refreshCloud();await parentAccess?.recheck();await applyFamilyRewardBackup(plan,adult?adultRecoveryStorage(adult):localStorage,ledger,'restore',pals,adult??'family',authorized,preservedIndexed,true);
  await vault.recordRestore(restorePointId,rollbackId,'complete');if(restorePointId!==archive.manifest.id)await vault.recordRestore(archive.manifest.id,rollbackId,'complete');localStorage.removeItem(adultStorageKey(COMPLETE_RESTORE_KEY,adult));
 }));return 'restored';
}
export const COMPLETE_RESTORE_KEY='jems-complete-restore-pending-v1';
/** Startup rollback before opening any saved readers. Adult callers must already
 * hold a newly issued grant; a journal never restores or invents that grant. */
export async function recoverCompleteRestore(audience='family'):Promise<void>{
 const key=adultStorageKey(COMPLETE_RESTORE_KEY,audience==='family'?null:audience),raw=localStorage.getItem(key);if(!raw)return;
 if(audience!=='family'&&currentAdultSession()?.profileId!==audience)throw Error('Open Private parent access to recover this workspace.');
 const marker=JSON.parse(raw);if(marker?.schema!=='jems.complete-restore.v1'||marker.scope?.origin!==location.origin||marker.scope?.audience!==audience||typeof marker.rollbackId!=='string'||typeof marker.pointId!=='string')throw Error('The recovery journal is invalid. Your saved work has not been discarded.');
 const guard=()=>{assertRewardSourceLockHeld();if(audience!=='family'&&currentAdultSession()?.profileId!==audience)throw Error('Private parent recovery access ended.');};
 const vault=new RecoveryVault(marker.scope,guard),receipt=await vault.receipt(marker.pointId);
 const adult=audience==='family'?null:audience,committed=await rewardBackupCommitted(adult?adultRecoveryStorage(adult):localStorage,adultStorageKey(REWARDS_DB_NAME,adult),adultStorageKey(PALS_DB_NAME,adult));
 if(committed||receipt?.phase==='complete'){await vault.recordRestore(marker.pointId,marker.rollbackId,'complete');if(marker.sourcePointId!==undefined){if(typeof marker.sourcePointId!=='string'||!/^[-A-Za-z0-9_]{1,100}$/.test(marker.sourcePointId))throw Error('The restored source identity is invalid.');await vault.recordRestore(marker.sourcePointId,marker.rollbackId,'complete');}}
 if(receipt?.phase!=='complete'&&!committed){const previous=await decodeCompleteBackup(await vault.read(marker.rollbackId),marker.scope);await restoreFamilyArtBundles(previous.art,marker.scope.owners,guard);const prior=completeSources(previous);await restoreCreationRecovery(prior.creations,'rollback-creation-'+marker.rollbackId,guard);await restoreNotebookRecovery(prior.notebooks,'rollback-notebook-'+marker.rollbackId,guard);await restoreNativeRecovery(prior.native,'rollback-native-'+marker.rollbackId,guard);}
 localStorage.removeItem(key);
}
/** A deliberate review may repair a later independent loss. An uncertain
 * attempt retains its exact identity across reload; ordinary API re-imports
 * retain their point-level duplicate protection. */
export async function restoreReviewedCompleteRecovery(rewards:RewardsController,archive:RecoveryArchive):Promise<'restored'|'already-restored'>{
 const access=await requireParentAccess('restore the reviewed complete copy');
 const scope=currentScope(),key=adultStorageKey('jems-local-recovery-attempt-v1:'+JSON.stringify([scope.origin,scope.audience,archive.manifest.scope.origin,archive.manifest.scope.audience,archive.manifest.id,archive.manifest.checksum])),raw=localStorage.getItem(key),pending=raw?JSON.parse(raw):{attemptId:crypto.randomUUID(),pointId:archive.manifest.id,checksum:archive.manifest.checksum};
 if(typeof pending.attemptId!=='string'||!/^[-a-f0-9]{36}$/.test(pending.attemptId)||pending.pointId!==archive.manifest.id||pending.checksum!==archive.manifest.checksum)throw Error('The pending local recovery identity is damaged. Keep the original copy.');await access.recheck();if(!raw)localStorage.setItem(key,JSON.stringify(pending));try{
  const result=await restoreCompleteRecovery(rewards,archive,pending.attemptId,access);
  localStorage.removeItem(key);return result;
 }catch(error){
  if(archive.manifest.parts.some(part=>part.name==='workshop'))throw Error((error instanceof Error?error.message+' ':'')+'Reopen this same family copy to check its workshop receipt and finish recovering device records.');
  throw error;
 }
}
async function checkedDownloadScope(archive:RecoveryArchive){
 const current=currentScope(),adult=adultWorkspaceId(),privateGuard=adult?await verifyAdultRecovery(adult):()=>{};
 if(adult&&(archive.manifest.scope.audience!==adult||archive.manifest.scope.origin!==current.origin)){
  const mapping=(await transferredAdultMappings()).find(item=>item.sourceAudience===archive.manifest.scope.audience&&item.sourceOrigin===archive.manifest.scope.origin&&item.targetAudience===adult);
  if(!mapping)throw Error('This private copy no longer has an approved source-to-target mapping.');
  return {scope:archive.manifest.scope,guard:()=>{privateGuard();if(Date.now()>=mapping.expiresAt)throw Error('Private transfer approval ended. Reopen recovery.');}};
 }
 return {scope:archiveScope(archive,current),guard:privateGuard};
}
async function downloadArchive(archive:RecoveryArchive){const access=await requireParentAccess('download a complete copy of this device’s saved work'),checked=await checkedDownloadScope(archive);await decodeCompleteBackup(archive,checked.scope);await access.recheck();checked.guard();const url=URL.createObjectURL(new Blob([JSON.stringify(archive)],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download='jems-complete-recovery.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
async function downloadGuide(archive:RecoveryArchive){const access=await requireParentAccess('download the readable complete-copy guide'),checked=await checkedDownloadScope(archive),snapshot=await decodeCompleteBackup(archive,checked.scope),text=backupGuide(snapshot.progress,{origin:location.origin,audience:currentScope().audience,createdAt:archive.manifest.createdAt,complete:snapshot,point:archive.manifest});await access.recheck();checked.guard();const url=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download='jems-complete-copy-guide.txt';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
export function installCompleteRecovery(rewards:RewardsController):void {
 const anchor=document.getElementById('exportData');if(!anchor||document.getElementById('jemsRecovery'))return;
 const section=document.createElement('section');section.id='jemsRecovery';section.className='panel';section.style.cssText='margin-block:20px;padding:20px;max-width:100%;color:#25324a;background:#fff8e8';
 const beta=document.documentElement.dataset.privateBeta==='true';
 const title=document.createElement('h3');title.textContent='Recovery copies';const help=document.createElement('p');help.textContent='Keep profiles, games, conversations and original pictures together. A complete recovery copy covers this browser’s selected workspace; online account records and other devices are separate. Save a copy, choose Preview, then download the complete JSON file and its readable guide before moving or clearing this browser.';
 const status=document.createElement('p');status.id='jemsRecoveryStatus';status.setAttribute('role','status');status.style.cssText='font-size:18px;overflow-wrap:anywhere';const controls=document.createElement('div');controls.style.cssText='display:flex;flex-wrap:wrap;gap:12px';
 const button=(text:string,id:string,run:()=>void)=>{const b=document.createElement('button');b.type='button';b.className='btn secondary';b.textContent=text;b.id=id;b.style.cssText='min-height:48px;padding:10px 16px;font-size:18px;margin-block:4px;max-width:100%;white-space:normal';b.onclick=run;return b;};
 const actions=document.createElement('fieldset');actions.setAttribute('aria-label','Recovery copies');actions.style.cssText='border:0;padding:0;margin:0;min-inline-size:0';
 let busy=false,viewEpoch=0,currentAccess:ParentAccessGrant|undefined;
 const viewAccess=async()=>{const access=currentAccess;if(!access)throw Error('Reopen Parent Mode to review recovery copies.');await access.recheck();if(access!==currentAccess)throw Error('Parent access changed. Reopen recovery.');};
 const action=async(work:(access:ParentAccessGrant)=>Promise<void>)=>{if(busy)return;busy=true;actions.disabled=true;const epoch=viewEpoch;try{const access=await requireParentAccess('review or change this device’s recovery copies');if(epoch!==viewEpoch)throw Error('The selected player or parent access changed. Open recovery again.');currentAccess=access;await work(access);await access.recheck();}catch(error){const message=error instanceof Error?error.message:'';status.textContent=/^STORAGE_|^CONTINUITY_/.test(message)?'Cloud recovery is unavailable or its approval has changed. Your local copies are safe. A grown-up can check access and try again.':message||'Your recovery copy could not finish. Existing work is still here.';status.setAttribute('role','alert');if(localStorage.getItem(adultStorageKey(COMPLETE_RESTORE_KEY))!==null)location.reload();}finally{actions.disabled=false;busy=false;currentAccess=undefined;if(epoch!==viewEpoch)clearRecoveryView();}};
 const list=document.createElement('div');list.id='jemsRecoveryList';const cursors=new Map<string,{createdAt:string;id:string}>();
 const show=async(reset=true)=>{if(reset){list.replaceChildren();cursors.clear();}const vaults=[currentVault()],source=adultWorkspaceId()?null:transferredRecoveryScope(currentScope());if(source)vaults.push(new RecoveryVault(source,()=>{}));const points=[];let hasMore=false;for(const vault of vaults){const page=await vault.list(cursors.get(vault.scope.origin),10);points.push(...page);hasMore ||= page.length===10;if(page.length)cursors.set(vault.scope.origin,{createdAt:page.at(-1)!.createdAt,id:page.at(-1)!.id});}await viewAccess();for(const point of points){const row=document.createElement('div');row.style.cssText='display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-block:10px';const label=document.createElement('span');label.textContent=`${point.label} · ${new Date(point.createdAt).toLocaleString()}`;row.append(label,button('Preview','recovery-preview-'+point.id,()=>void action(async()=>{
   const pointVault=point.scope.origin===location.origin?currentVault():new RecoveryVault({...currentScope(),origin:point.scope.origin},()=>{if(transferredRecoveryScope(currentScope())?.origin!==point.scope.origin)throw Error('Recovery transfer no longer matches.');});const archive=await pointVault.read(point.id),snapshot=await decodeCompleteBackup(archive,archiveScope(archive,currentScope()));const pictures=snapshot.art.reduce((n,x)=>n+x.bundle.drawings.length,0),games=completeSources(snapshot).native.reduce((n,row)=>n+row.workspace.projects.length,0);
   await viewAccess();preview.replaceChildren();const description=document.createElement('p');description.textContent=`${snapshot.progress.profiles.length} players, ${games} saved games and ${pictures} original pictures. Restoring replaces reviewed progress and game pointers. Prepared copies also prepare those sources on this device. Newer prepared game versions and current pictures stay safe, and a complete “Before restore” copy keeps your current progress.`;
   if(snapshot.workshop)description.append(' This family copy also restores its verified workshop originals. Missing workshop versions are added and newer workshop choices are kept.');
   preview.append(description,button('Download complete copy','recovery-download',()=>void action(()=>downloadArchive(archive))),button('Download copy guide','recovery-guide',()=>void action(()=>downloadGuide(archive))),button('Restore this copy','recovery-restore',()=>void action(async()=>{status.textContent='Checking originals and keeping a safety copy…';const result=await restoreReviewedCompleteRecovery(rewards,archive);status.textContent=result==='already-restored'?'This copy has already been restored. Your newer work was kept.':'Recovery finished. Reopening your saved work…';if(result==='restored')location.reload();})));preview.append(button(snapshot.workshop?'Resume family cloud copy':'Copy device records to approved cloud','recovery-cloud-resume',()=>void action(async access=>{await saveCloud(archive,!!snapshot.workshop,access);status.textContent='Approved cloud copy is complete.';})));
   if(beta&&!snapshot.workshop)preview.append(button('Include workshop and copy to cloud','recovery-cloud-link',()=>void action(async access=>{await saveCloud(archive,true,access);status.textContent='Device and workshop copy verified in the approved cloud.';})));
   preview.hidden=false;
  })));list.append(row);}more.hidden=!hasMore;};
 const preview=document.createElement('section');preview.id='jemsRecoveryPreview';preview.hidden=true;preview.style.cssText='padding:16px;border:2px solid #6f5689;border-radius:12px';
 const previewPrivate=async(archive:RecoveryArchive,mapping:AdultRecoveryMapping)=>{
  const original=await decodeCompleteBackup(archive,archive.manifest.scope),references=remoteRecoveryReferences(original);if(references.some(id=>!mapping.revisionMap?.[id]))throw Error('First restore the matching transferred workshop copy below. Then reopen this private copy to recover its notebook.');
  await new RecoveryVault(archive.manifest.scope,()=>{}).save(archive);const mapped=await mapTransferredAdultBackup(archive,mapping,{revisionMap:mapping.revisionMap??{},projectMap:mapping.projectMap??{}});if(adultWorkspaceId()!==mapping.targetAudience||currentAdultSession()?.profileId!==mapping.targetAudience)throw Error('Private parent access ended. Reopen it to preview this copy.');await viewAccess();preview.replaceChildren();const explanation=document.createElement('p');explanation.textContent=`Move this earlier private workspace into your current Private parent session: ${completeSources(original).native.reduce((n,row)=>n+row.workspace.projects.length,0)} native games, ${completeSources(original).notebooks.reduce((n,row)=>n+row.notebook.sessions.length,0)} notebooks and ${original.art.reduce((n,entry)=>n+entry.bundle.drawings.length,0)} original pictures. Source records and the source recovery copy stay unchanged. Workshop games are playback-only. Unfinished requests stay in the source copy and are not restarted. A safety copy protects your current private progress.`;
  preview.append(explanation,button('Download original private copy','recovery-private-download',()=>void action(()=>downloadArchive(archive))),button('Download private copy guide','recovery-private-guide',()=>void action(()=>downloadGuide(archive))),button('Restore transferred private copy','recovery-private-restore',()=>void action(async()=>{const current=(await transferredAdultMappings()).find(item=>item.sourceOrigin===mapping.sourceOrigin&&item.sourceAudience===mapping.sourceAudience&&item.targetAudience===mapping.targetAudience);if(!current)throw Error('The private transfer approval has changed.');const checked=await mapTransferredAdultBackup(archive,current,{revisionMap:current.revisionMap??{},projectMap:current.projectMap??{}});if(checked.manifest.checksum!==mapped.manifest.checksum)throw Error('Workshop recovery changed. Preview this private copy again.');const result=await restoreReviewedCompleteRecovery(rewards,checked);status.textContent=result==='already-restored'?'This private copy has already been restored. Newer work was kept.':'Private recovery finished. Reopen Private parent access to see it.';if(result==='restored')location.reload();})));preview.hidden=false;
 };
 const privateCursors=new Map<string,{createdAt:string;id:string}>();
 const showPrivate=async(reset=true)=>{if(reset){list.replaceChildren();privateCursors.clear();}document.getElementById('recovery-private-more')?.remove();let count=0,earlier=false;for(const mapping of await transferredAdultMappings()){const scope={origin:mapping.sourceOrigin,audience:mapping.sourceAudience,owners:[mapping.sourceAudience]},vault=new RecoveryVault(scope,()=>{}),key=JSON.stringify(scope),page=await vault.list(privateCursors.get(key),10);earlier ||=page.length===10;if(page.length)privateCursors.set(key,{createdAt:page.at(-1)!.createdAt,id:page.at(-1)!.id});await viewAccess();for(const point of page){count++;const row=document.createElement('div'),label=document.createElement('p');label.textContent=`Earlier private copy · ${new Date(point.createdAt).toLocaleString()}`;row.append(label,button('Preview private transfer','recovery-private-preview-'+point.id,()=>void action(async()=>previewPrivate(await vault.read(point.id),mapping))));list.append(row);}}if(earlier)list.append(button('Earlier private copies','recovery-private-more',()=>void action(()=>showPrivate(false))));status.textContent=count?'Review the earlier private copies before moving their saved work.':'No complete private copy was found on this page.';};
 const privateShow=button('Review transferred private copies','recovery-private-show',()=>void action(()=>showPrivate()));privateShow.hidden=!adultWorkspaceId();controls.append(privateShow);
 const more=button('Earlier copies','recovery-more',()=>void action(()=>show(false)));more.hidden=true;
 const input=document.createElement('input');input.type='file';input.accept='application/json,.json';input.hidden=true;input.id='recovery-import-file';input.onchange=()=>void action(async(access)=>{try{if(beta)throw Error('Recovery-file uploads are unavailable in family beta. Use the approved recovery options below.');const file=input.files?.[0];if(!file)return;if(file.size>100*1024*1024)throw Error('Choose a complete recovery file smaller than 100 MB.');const archive=JSON.parse(await file.text());if(adultWorkspaceId()&&(archive?.manifest?.scope?.audience!==adultWorkspaceId()||archive?.manifest?.scope?.origin!==location.origin)){const mapping=(await transferredAdultMappings()).find(item=>item.sourceOrigin===archive.manifest.scope.origin&&item.sourceAudience===archive.manifest.scope.audience);if(!mapping)throw Error('This private copy has no approved source-to-target mapping.');await previewPrivate(archive,mapping);return;}const scope=archiveScope(archive,currentScope());await decodeCompleteBackup(archive,scope);await access.recheck();await new RecoveryVault(scope,()=>{access.assertCurrent();assertRewardSourceLockHeld();archiveScope(archive,currentScope());}).save(archive);status.textContent='Complete copy checked. Choose Preview to review it before restoring.';await show();}finally{input.value='';}});
 controls.append(button('Save a recovery copy','recovery-save',()=>void action(async()=>{status.textContent='Keeping your saved work and original pictures…';await captureCompleteRecovery(rewards);status.textContent='Complete recovery copy saved on this device.';await show();})),button('Show recovery copies','recovery-show',()=>void action(()=>show())));if(!beta)controls.append(button('Open a complete copy','recovery-import',()=>input.click()));else {const note=document.createElement('p');note.id='recovery-beta-import-note';note.textContent='Recovery-file uploads are unavailable in family beta. Keep downloaded originals. You can review copies already saved on this device or use the approved cloud and workshop recovery options below. Ask the Jems team for help before clearing this browser.';controls.append(note);}
 const cloud=document.createElement('section'),cloudList=document.createElement('div');cloud.id='jemsCloudRecovery';const cloudTitle=document.createElement('h4');cloudTitle.textContent='Approved cloud copies';const cloudHelp=document.createElement('p');cloudHelp.textContent='Cloud recovery stays off until separately enabled and approved by your guardian. Checking does not upload anything.';const cloudCursors=new Map<string,string|null>();
 const saveCloud=async(archive:RecoveryArchive,includeWorkshop:boolean,access:ParentAccessGrant)=>{
  const transport=recoveryTransport();
  await requireCloudRecovery(transport);
  const checked=includeWorkshop?await copyFamilyWorkshop(archive,access):archive;
  await access.recheck();await uploadCloudRecovery(checked,transport,()=>access.assertCurrent());
 };
 const showCloud=async(reset=true)=>{
  const grant=await requireCloudRecovery(recoveryTransport());
  const currentOwners=currentScope().owners,profiles=beta?grant.profiles.filter(owner=>currentOwners.includes(owner)):[grant.profile];
  if(reset){cloudList.replaceChildren();cloudCursors.clear();}
  let found=0;
  for(const profile of profiles){
   if(cloudCursors.has(profile)&&cloudCursors.get(profile)===null)continue;
   const transport=recoveryTransport(profile),page=await listCloudRecovery(transport,cloudCursors.get(profile));
   cloudCursors.set(profile,page.next);await viewAccess();
   for(const record of page.records){
    const value=record.value as any,label=document.createElement('span');
    if(value.schema==='jems.cloud-recovery.v1'){
     const scope=value.manifest?.scope;
     if(scope?.audience!=='family'||scope.origin!==location.origin||!Array.isArray(scope.owners)||scope.owners.some((owner:string)=>!currentOwners.includes(owner)||!grant.profiles.includes(owner)))continue;
    }
    label.textContent=value.schema==='jems.cloud-recovery.v1'?`${value.manifest.label} · ${new Date(value.manifest.createdAt).toLocaleString()}`:'Automatic cloud recovery copy';
    const row=document.createElement('div');
    row.append(label,button('Review cloud copy','cloud-review-'+profile+'-'+record.id,()=>void action(async access=>{
     const archive=await readCloudRecovery(record.id,currentScope(),transport);
     const snapshot=await decodeCompleteBackup(archive,currentScope());
     if(snapshot.workshop){
      await access.recheck();assertFamilyWorkshop(archive.manifest.scope,access);
      verifyWorkshopInventory(snapshot,await requestGenerated('inventory',{pointId:snapshot.workshop.pointId}),archive.manifest.scope.origin);
     }
     await access.recheck();await currentVault().save(archive);
     status.textContent='Cloud copy checked and saved on this device. Preview it below before restoring.';await show();
    })));cloudList.append(row);found++;
   }
  }
  cloudMore.hidden=profiles.every(profile=>cloudCursors.get(profile)===null);
  status.textContent=found?'Approved cloud copies are listed below.':'No complete cloud copy is available on this page.';
 };
 const cloudMore=button('More cloud copies','recovery-cloud-more',()=>void action(()=>showCloud(false)));cloudMore.hidden=true;
 cloud.append(cloudTitle,cloudHelp,button('Check approved cloud copies','recovery-cloud-check',()=>void action(()=>showCloud())),button(beta?'Save device and workshop to approved cloud':'Save an approved cloud copy','recovery-cloud-save',()=>void action(async access=>{
  await requireCloudRecovery(recoveryTransport());
  const archive=await captureCompleteRecovery(rewards,'Cloud recovery copy');
  status.textContent='Saving approved cloud copy… Keep this page open, or resume from its local Preview.';
  await saveCloud(archive,beta,access);
  status.textContent='Complete cloud copy verified. Your local copy is also safe.';await showCloud();
 })),cloudList,cloudMore);
 const generated=document.createElement('section'),generatedList=document.createElement('div');generated.id='jemsGeneratedRecovery';const generatedTitle=document.createElement('h4');generatedTitle.textContent='Workshop game copies';const generatedHelp=document.createElement('p');generatedHelp.textContent='Keep original artwork and saved versions from your approved workshop. Restoring adds missing versions and keeps your current saved choices.';let generatedCursor:string|null=null,generatedRequestId=crypto.randomUUID(),generatedSource:string|undefined,generatedSourceOrigin:string|undefined;

 const restoreGenerated=async(pointId:string,checksum:string,sourceAudience?:string,sourceOrigin?:string)=>{const key=adultStorageKey('jems-generated-recovery-attempt-v1:'+JSON.stringify([location.origin,(window as any).FG.store.current().id,sourceAudience??'family',sourceOrigin??location.origin,pointId,checksum])),raw=localStorage.getItem(key);const pending=raw?JSON.parse(raw):{attemptId:crypto.randomUUID(),pointId,checksum};if(typeof pending.attemptId!=='string'||!/^[-a-f0-9]{36}$/.test(pending.attemptId)||pending.pointId!==pointId||pending.checksum!==checksum)throw Error('The pending workshop recovery identity is damaged. Keep your original copy.');if(!raw)localStorage.setItem(key,JSON.stringify(pending));const result=await requestGenerated('restore',{...pending,approved:true,...(sourceAudience?{sourceAudience,sourceOrigin}:{})});if(result.attemptId!==pending.attemptId||result.pointId!==pointId||result.checksum!==checksum)throw Error('Workshop recovery has not returned a matching receipt. Check this same copy again before starting another recovery.');localStorage.removeItem(key);return result;};
 const showGenerated=async(reset=true)=>{if(reset){generatedList.replaceChildren();generatedCursor=null;}const page=await requestGenerated('list',{after:generatedCursor??'',...(generatedSource?{sourceAudience:generatedSource,sourceOrigin:generatedSourceOrigin}:{})});generatedCursor=page.next;await viewAccess();for(const copy of page.copies){const row=document.createElement('div'),label=document.createElement('p');label.textContent=`${copy.projects} saved games · ${copy.revisions} versions · ${new Date(copy.createdAt).toLocaleString()}`;row.append(label,button('Preview workshop copy','generated-preview-'+copy.pointId,()=>void action(async()=>{const detail=await requestGenerated('preview',{pointId:copy.pointId,...(generatedSource?{sourceAudience:generatedSource,sourceOrigin:generatedSourceOrigin}:{})});await viewAccess();preview.replaceChildren();const text=document.createElement('p');text.textContent=`${detail.versions} original saved versions. ${detail.games.slice(0,6).map((g:any)=>g.title).join(', ')}${detail.games.length>6?' and more.':'.'} Missing versions will be added. Current saved choices remain.`;preview.append(text,button('Restore workshop games','recovery-generated-restore',()=>void action(async()=>{const restored=await restoreGenerated(copy.pointId,detail.checksum,generatedSource,generatedSourceOrigin);status.textContent=restored.alreadyRestored?'This workshop copy was already restored. Current games were kept.':`${restored.added} saved versions restored. Current games were kept.`;})));preview.hidden=false;})));generatedList.append(row);}generatedMore.hidden=generatedCursor===null;status.textContent=page.copies.length?'Workshop copies are ready to preview.':'No workshop copy is available on this page.';};
 const generatedMore=button('More workshop copies','recovery-generated-more',()=>void action(()=>showGenerated(false)));generatedMore.hidden=true;generated.append(generatedTitle,generatedHelp,button('Check workshop copies','recovery-generated-show',()=>void action(async()=>{generatedSource=undefined;generatedSourceOrigin=undefined;generatedRequestId=crypto.randomUUID();document.getElementById('recovery-generated-save')!.textContent='Save a workshop copy';await showGenerated();})),button('Save a workshop copy','recovery-generated-save',()=>void action(async()=>{status.textContent=generatedSource?'Keeping the approved earlier workshop originals with their source provenance…':'Keeping original workshop games…';await requestGenerated('capture',{requestId:generatedRequestId,...(generatedSource?{sourceAudience:generatedSource,sourceOrigin:generatedSourceOrigin}:{})});generatedRequestId=crypto.randomUUID();await showGenerated();})),button('Review transferred private workshop','recovery-generated-private-show',()=>void action(async()=>{generatedList.replaceChildren();for(const mapping of await transferredAdultMappings()){const row=button('Open earlier private workshop','recovery-generated-source-'+mapping.sourceAudience.slice(6),()=>void action(async()=>{generatedSource=mapping.sourceAudience;generatedSourceOrigin=mapping.sourceOrigin;generatedRequestId=crypto.randomUUID();document.getElementById('recovery-generated-save')!.textContent='Save earlier workshop originals';await showGenerated();}));generatedList.append(row);}status.textContent='Choose the approved earlier private workshop. Restored games are playback-only.';})),generatedList,generatedMore);cloud.append(generated);
 const schedule=document.createElement('label');schedule.style.cssText='display:block;margin-block:16px;font-size:18px';const toggle=document.createElement('input');toggle.type='checkbox';toggle.id='recovery-schedule';schedule.append(toggle,document.createTextNode(' Keep a daily recovery copy while Jems is open'));toggle.onchange=()=>{const enabled=toggle.checked;void action(async access=>{await access.recheck();const scope=currentScope(),vault=new RecoveryVault(scope,()=>{access.assertCurrent();if(currentScope().audience!==scope.audience)throw Error('Recovery workspace changed.');});await vault.setSchedule({enabled,intervalHours:24});status.textContent=enabled?'Daily copies are on for this device. They are never uploaded.':'Daily copies are off.';}).finally(async()=>{try{toggle.checked=(await currentVault().schedule()).enabled;}catch{toggle.checked=false;}});};
 if(import.meta.env.MODE==='storage-preview'){const prepareHelp=document.createElement('p');prepareHelp.textContent='Storage preview: prepare this player’s games, notebook and coding scenes on this device. Your original saved records stay available. This sends nothing to the cloud.';controls.append(prepareHelp,button('Prepare saved work on this device','recovery-prepare-indexed',()=>void action(async()=>{const FG=(window as any).FG;if(!FG.factory?.prepareIndexedWorkspace||!FG.studio?.prepareIndexedNotebook||!FG.creation?.prepareIndexedCreation)throw Error('This preview is still opening. Reopen Saved Work and try again.');status.textContent='Preparing saved work and checking original records…';await FG.factory.prepareIndexedWorkspace();await FG.studio.prepareIndexedNotebook({deferReload:true});await FG.creation.prepareIndexedCreation();status.textContent='Saved work checked. Reopening this device’s prepared library…';location.reload();})));}
 actions.append(controls,schedule,list,more,preview,cloud);if(!beta)actions.append(input);section.append(title,help,status,actions);(anchor.closest('.panel')??anchor.parentElement)?.append(section);
 const scheduled=async()=>{if(busy)return;const vault=currentVault(),settings=await vault.schedule();toggle.checked=settings.enabled;if(settings.enabled&&(!settings.lastCompleted||Date.now()-Date.parse(settings.lastCompleted)>=settings.intervalHours*3600000)){busy=true;actions.disabled=true;try{await captureCompleteRecovery(rewards,'Daily recovery copy');await vault.setSchedule({...settings,lastCompleted:new Date().toISOString()});status.textContent='Daily recovery copy saved on this device.';}finally{busy=false;actions.disabled=false;}}};
 // Defaults off. The timer does no network I/O and makes no expired-record deletions.
 setTimeout(()=>void scheduled().catch(error=>{status.textContent=error.message;}),30000);const timer=setInterval(()=>void scheduled().catch(error=>{status.textContent=error.message;}),60000);window.addEventListener('pagehide',()=>clearInterval(timer),{once:true});
 const privateWorkshop=document.getElementById('recovery-generated-private-show')!;privateWorkshop.hidden=!adultWorkspaceId();
 function clearRecoveryView(){list.replaceChildren();cloudList.replaceChildren();generatedList.replaceChildren();generatedSource=undefined;generatedSourceOrigin=undefined;generatedCursor=null;cloudCursors.clear();document.getElementById('recovery-generated-save')!.textContent='Save a workshop copy';privateShow.hidden=!adultWorkspaceId();privateWorkshop.hidden=!adultWorkspaceId();preview.replaceChildren();preview.hidden=true;status.textContent='';toggle.checked=false;}
 window.addEventListener('factory-profile',()=>{viewEpoch++;clearRecoveryView();});
 window.addEventListener('factory-parent-access',event=>{if(!(event as CustomEvent).detail?.unlocked){viewEpoch++;clearRecoveryView();}});
}
