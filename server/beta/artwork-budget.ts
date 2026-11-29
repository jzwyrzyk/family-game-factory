import {randomUUID} from 'node:crypto';
import type {Documents} from './documents';
import type {FamilyDirectory} from './store';

/** Private-beta infrastructure limits, independent of model spending. Every
 * gateway instance shares these transactional counters and one family lease.
 * Changing the limits is a reviewed source/configuration release decision. */
export const ARTWORK_RATE_LIMITS=Object.freeze({
  requestsPerMinute:1200,requestsPerDeviceMinute:800,requestsPerDay:20000,requestsPerDeviceDay:12000,
  validationsPerTenMinutes:90,validationsPerDeviceTenMinutes:60,
  validationsPerDay:1200,validationsPerDeviceDay:600,validationLeaseMs:60000,
  attemptsPerObject:8,devices:32,
});
interface Count {window:number;count:number;day:number;daily:number}
interface Budget {schema:'jems.artwork-budget.v1';requests:Count;validations:Count;devices:Record<string,{requests:Count;validations:Count}>;active?:{token:string;profile:string;sha256:string;expiresAt:number}}
const empty=(now:number,span:number):Count=>({window:Math.floor(now/span),count:0,day:Math.floor(now/86400000),daily:0});
function increment(value:Count|undefined,now:number,span:number,limit:number,dailyLimit:number,error:string):Count{
  const next=empty(now,span);if(value?.window===next.window)next.count=value.count;if(value?.day===next.day)next.daily=value.daily;
  if(next.count>=limit||next.daily>=dailyLimit)throw Error(error);next.count++;next.daily++;return next;
}
const path=(d:FamilyDirectory,id:string)=>d.path(id)+'/metadata/artwork-budget';
async function read(d:FamilyDirectory,tx:Documents,id:string,now:number){
  const row=await tx.get<Budget>(path(d,id))??{schema:'jems.artwork-budget.v1' as const,requests:empty(now,60000),validations:empty(now,600000),devices:{}};
  const day=Math.floor(now/86400000);for(const [key,counts] of Object.entries(row.devices))if(counts.requests.day<day&&counts.validations.day<day)delete row.devices[key];return row;
}
function device(row:Budget,id:string,now:number){
  if(!row.devices[id]){if(Object.keys(row.devices).length>=ARTWORK_RATE_LIMITS.devices)throw Error('ARTWORK_RATE_LIMIT');row.devices[id]={requests:empty(now,60000),validations:empty(now,600000)};}return row.devices[id];
}
export async function consumeArtworkRequest(d:FamilyDirectory,tx:Documents,id:string,deviceId:string,now=Date.now()){
  const row=await read(d,tx,id,now),perDevice=device(row,deviceId,now),l=ARTWORK_RATE_LIMITS;
  row.requests=increment(row.requests,now,60000,l.requestsPerMinute,l.requestsPerDay,'ARTWORK_RATE_LIMIT');perDevice.requests=increment(perDevice.requests,now,60000,l.requestsPerDeviceMinute,l.requestsPerDeviceDay,'ARTWORK_RATE_LIMIT');tx.set(path(d,id),row);
}
export async function reserveArtworkValidation(d:FamilyDirectory,tx:Documents,id:string,deviceId:string,profile:string,sha256:string,now=Date.now()){
  const row=await read(d,tx,id,now),l=ARTWORK_RATE_LIMITS;if(row.active&&row.active.expiresAt>now)throw Error('ARTWORK_VALIDATION_BUSY');
  const perDevice=device(row,deviceId,now);row.validations=increment(row.validations,now,600000,l.validationsPerTenMinutes,l.validationsPerDay,'ARTWORK_VALIDATION_RATE_LIMIT');perDevice.validations=increment(perDevice.validations,now,600000,l.validationsPerDeviceTenMinutes,l.validationsPerDeviceDay,'ARTWORK_VALIDATION_RATE_LIMIT');
  const lease={token:randomUUID(),profile,sha256,expiresAt:now+l.validationLeaseMs};row.active=lease;tx.set(path(d,id),row);return lease;
}
export async function releaseArtworkValidation(d:FamilyDirectory,tx:Documents,id:string,token:string){const row=await tx.get<Budget>(path(d,id));if(row?.active?.token===token){delete row.active;tx.set(path(d,id),row);}}
