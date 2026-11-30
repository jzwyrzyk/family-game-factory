/** Operator commands share the existing directory authority. Receipts contain
 * bounded outcomes only: never passphrases, invitation secrets or case text. */
import type {Documents} from './documents';
import type {FamilyDirectory} from './store';
import type {Family,Policy} from './model';
import {uuid} from './model';
import {digest,exact} from './access';

export const operatorActions=['platform','create','invite','recover','revoke-invite','verify','policy','suspend','revoke','resume','storage-domains','approve-art','withdraw','verify-consent','revoke-device','release-export','confirm-deletion','request-export','request-deletion','review-request'] as const;
export type OperatorAction=typeof operatorActions[number];
export interface OperatorCommand {commandId:string;expectedVersion:string;action:OperatorAction;target:string;confirm:string;passphrase:string;params:unknown}
export interface CommandReceipt {
 version:1;commandId:string;actor:string;action:OperatorAction;target:string;fingerprint:string|null;at:number;epoch:string;expiresAt:number;
 status:'completed'|'refused';errorCode:string|null;result:{familyId?:string;origin?:string;expiresAt?:number;purpose?:string};
 invitationIssued:boolean;
}
export const operatorRefusals=new Set(['COMMAND_CANCELLED','COMMAND_VERSION_CONFLICT','INVALID_REQUEST','INVALID_CONTACT_REFERENCE','INVALID_AMOUNT','HOUSEHOLD_MAPPING_REQUIRED','BETA_CAPACITY','FAMILY_UNAVAILABLE','INVALID_FAMILY','INVALID_LIFECYCLE','INVITATIONS_PAUSED','DELETION_PENDING','FEATURE_RELEASE_REQUIRED','STORAGE_POLICY_REQUIRED','VERIFICATION_REQUIRED','RESERVATIONS_PENDING','REQUEST_PENDING','REQUEST_VERSION_CONFLICT','RECEIPT_REUSED','NOT_FOUND','FORBIDDEN','INVALID_CHOICE','CURRENT_NOTICE_REQUIRED','CONSENT_REQUIRED']);
function canonical(value:unknown):string {
 if(value===null||typeof value!=='object')return JSON.stringify(value)??'null';
 if(Array.isArray(value))return '['+value.map(canonical).join(',')+']';
 return '{'+Object.entries(value).sort(([a],[b])=>a.localeCompare(b)).map(([key,item])=>JSON.stringify(key)+':'+canonical(item)).join(',')+'}';
}
export function parseOperatorCommand(input:unknown):OperatorCommand {
 exact(input,['commandId','expectedVersion','action','target','confirm','passphrase','params']);
 if(!uuid(input.commandId)||typeof input.expectedVersion!=='string'||!/^[a-f0-9]{64}$/.test(input.expectedVersion))throw Error('COMMAND_IDENTITY_REQUIRED');
 if(!operatorActions.includes(input.action as OperatorAction)||typeof input.target!=='string')throw Error('INVALID_REQUEST');
 if(input.action==='create'?input.target!=='new':input.action==='platform'?input.target!=='platform':!uuid(input.target))throw Error('INVALID_REQUEST');
 if(input.confirm!==input.action+' '+input.target||typeof input.passphrase!=='string'||input.passphrase.length<12||input.passphrase.length>128)throw Error('CONFIRMATION_REQUIRED');
 return input as unknown as OperatorCommand;
}
export const commandFingerprint=(c:OperatorCommand)=>digest(canonical([c.action,c.target,c.expectedVersion,c.params]));
export const commandPath=(d:FamilyDirectory,subject:string,id:string)=>d.root+'/operatorCommands/'+digest(subject)+'-'+id;
export const commandEpoch=(now:number)=>new Date(now).toISOString().slice(0,7);
// Operational metadata default, not a statutory period. The release privacy
// review and a verified scheduled sweep remain necessary before real families.
export const commandReceiptLifetime=90*86400000;
export function familyVersion(f:Family,p:Policy,epoch:string){
 // Play heartbeats and drawing progress must not invalidate an unrelated policy
 // form. Case review separately checks its own immutable ID and numeric version.
 return digest(canonical(['operator-family-v1',epoch,p,{id:f.id,status:f.status,guardian:f.guardian,
  capabilities:f.capabilities,allowance:f.allowance,paused:f.paused,generationPaused:f.generationPaused,
  invitation:f.invitation??null,request:f.request??null,approvedArt:f.approvedArt??[],storageDomains:f.storageDomains??[]} ]));
}
export function platformVersion(p:Policy,epoch:string){return digest(canonical(['operator-platform-v1',epoch,p]));}
export function directoryVersion(ids:string[],epoch:string){return digest(canonical(['operator-directory-v1',epoch,ids]));}
/** Bounded sweep, safe to call from the existing reviewed scheduler as well as
 * an authenticated operator request. Never erase a current-epoch replay fence. */
export async function pruneOperatorCommands(d:FamilyDirectory,tx:Documents,now:number){
 const index=d.root+'/metadata/operator-command-sweep',cursor=await tx.get<{after:string}>(index);
 const rows=await tx.page<CommandReceipt>(d.root+'/operatorCommands',cursor?.after??'',20),epoch=commandEpoch(now);
 for(const row of rows)if(row.value.version===1&&Number.isSafeInteger(row.value.expiresAt)&&row.value.expiresAt<=now&&
  /^\d{4}-\d{2}$/.test(row.value.epoch)&&row.value.epoch<epoch)tx.delete(d.root+'/operatorCommands/'+row.id);
 tx.set(index,{after:rows.length===20?rows.at(-1)!.id:'',checkedAt:now});
}
export function publicCommand(receipt:CommandReceipt,replayed=true){
 return {commandId:receipt.commandId,action:receipt.action,target:receipt.target,status:receipt.status,at:receipt.at,
  errorCode:receipt.errorCode,replayed,...safeCommandResult(receipt.result),invitationUnavailable:receipt.invitationIssued&&replayed};
}
export function safeCommandResult(result:Record<string,unknown>):CommandReceipt['result']{
 const safe:CommandReceipt['result']={};
 if(uuid(result.familyId))safe.familyId=result.familyId;
 if(typeof result.origin==='string'&&/^https:\/\/f-[a-f0-9-]+\.[a-z0-9.-]+$/.test(result.origin))safe.origin=result.origin;
 if(typeof result.expiresAt==='number'&&Number.isSafeInteger(result.expiresAt))safe.expiresAt=result.expiresAt;
 if(result.purpose==='new-family'||result.purpose==='recovery')safe.purpose=result.purpose;
 return safe;
}
/** Defer all writes until the action succeeds. This also keeps Firestore's
 * read-before-write rule when a workspace command reads several projections.
 * A refused action may commit its receipt without committing partial effects. */
export function stagedDocuments(base:Documents){
 const writes=new Map<string,{kind:'set'|'create';value:unknown}|{kind:'delete'}>();
 const tx:Documents={
  async get<T>(path:string){const own=writes.get(path);return own?own.kind==='delete'?undefined:structuredClone(own.value) as T:base.get<T>(path);},
  async page<T>(path:string,after:string,limit:number){
   if([...writes.keys()].some(key=>key.startsWith(path+'/')))throw Error('OPERATOR_STAGED_QUERY');
   return base.page<T>(path,after,limit);
  },
  set:(path,value)=>writes.set(path,{kind:'set',value:structuredClone(value)}),
  create:(path,value)=>{if(writes.has(path))throw Error('ALREADY_EXISTS');writes.set(path,{kind:'create',value:structuredClone(value)});},
  delete:path=>{writes.set(path,{kind:'delete'});}
 };
 return {tx,commit(){for(const [path,write] of writes){if(write.kind==='delete')base.delete(path);else base[write.kind](path,write.value);}}};
}
