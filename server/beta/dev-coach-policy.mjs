import {createHash} from 'node:crypto';

const required = [
 'APPROVED','PRIVACY_APPROVED','SAFEGUARDS_APPROVED','ZDR_VERIFIED','PRIVATE_EXECUTION_APPROVED',
 'MODEL','MAX_MICRO_USD','INPUT_PRICE','OUTPUT_PRICE','PRICES_REVIEWED','INPUT_CHARS','OUTPUT_TOKENS',
].map(k=>'FACTORY_COACH_'+k);
export function familyCoachEnvironment(value){
 if(!value||Object.keys(value).sort().join()!==required.slice().sort().join()||
  required.some(k=>typeof value[k]!=='string'||value[k].length>100)||
  required.slice(0,5).some(k=>value[k]!=='true'))throw Error('DEV_FAMILY_COACH_POLICY_REQUIRED');
 return Object.fromEntries(required.map(k=>[k,value[k]]));
}
function canonical(value){
 if(Array.isArray(value))return value.map(canonical);
 if(value!==null&&typeof value==='object')return Object.fromEntries(Object.keys(value).sort().map(k=>[k,canonical(value[k])]));
 return value;
}
// Exclude the digest itself. Both binaries and the existing protected financial
// operator calculate this over the same immutable source, limits and provider review.
/** @param {object} allocation @param {object[]} evidence @param {Record<string,string>} environment @param {object} [generation] */
export function familyCoachDigest(allocation,evidence,environment,generation=undefined){
 // The fiscal receipt references the eventual household manifest, which contains
 // this digest for the Coach. The family runtime separately compares that receipt.
 const {policySha256,householdManifestSha256,...authority}=allocation;
 return createHash('sha256').update(JSON.stringify(canonical({purpose:generation?'supervised-dev-family-coach-generation-v1':'supervised-dev-family-coach-v1',...(generation?{generation}:{}),authority,evidence,environment:familyCoachEnvironment(environment)}))).digest('hex');
}
export function familyCoachTermsDigest(environment){
 return createHash('sha256').update(JSON.stringify(canonical(familyCoachEnvironment(environment)))).digest('hex');
}
export function selectedCoachEnvironment(env){
 return Object.fromEntries(required.map(key=>[key,env[key]]));
}
