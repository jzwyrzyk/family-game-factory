import {validateGameArt,type GameArtPlan,type GameArtPin} from './bindings';
import {validateArtRoles,type GameArtRole} from './roles';

export type ProtectedGameArt = {owner:string;requestId:string;roles:GameArtRole[];digest:string;nonce:string};
export function checkProtectedArt(value:unknown):ProtectedGameArt {
  const p=value as ProtectedGameArt;
  if (!p || Object.keys(p).sort().join(',')!=='digest,nonce,owner,requestId,roles' ||
      typeof p.owner!=='string' || !p.owner || p.owner.length>120 || typeof p.requestId!=='string' || !/^[\w-]{1,100}$/.test(p.requestId) ||
      typeof p.digest!=='string' || !/^[a-f0-9]{64}$/.test(p.digest) || typeof p.nonce!=='string' || !/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(p.nonce)) throw Error('Private preview unavailable.');
  return {...p,roles:validateArtRoles(p.roles)};
}
export function captureArtEdition(plan:GameArtPlan,pins:GameArtPin[],api:string,requestId:string) {
  if (JSON.stringify(pins)!==JSON.stringify(plan.pins)) throw Error('Your game pictures changed. Choose Build again.');
  if (plan.editions?.some(e=>e.requestId===requestId)) throw Error('Check the earlier build before starting another.');
  plan.editions??=[];
  if (plan.editions.length>=128) throw Error('This idea has 128 saved picture editions. Make a copy to build another.');
  plan.editions.push({requestId,api,job:null,revision:null,pins:structuredClone(pins)});
  validateGameArt(plan);
}
export function artEdition(plan:GameArtPlan|undefined,api:string,revision:string,owner:string,art?:Omit<ProtectedGameArt,'nonce'>) {
  const edition=plan?.editions?.find(e=>e.api===api&&e.revision===revision);
  if (!edition&&!art) return null;
  if (!edition || !art || art.owner!==owner || edition.requestId!==art.requestId || edition.digest!==undefined&&edition.digest!==art.digest ||
      JSON.stringify(edition.pins.map(p=>p.role).sort())!==JSON.stringify(art.roles))
    throw Error('Restore this game and its original pictures in this explorer’s workshop to play.');
  return edition;
}
