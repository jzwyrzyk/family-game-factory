import {isGeneratedGame} from '../agent/generated';
import {validateArtRoles} from '../../src/game-art/roles';
import type {BuiltRevision,Job} from './types';

/** Private notebook receipt and owner live only in the gateway. The worker gets role names. */
export function revisionArtBinding(job:Job){
 if(!job.artRoles)return {};
 const owner=job.learnerId||job.adultPilotProfileId;
 if(!owner||!job.artRequestId)throw Error('ART_SLOT_BINDING_MISMATCH');
 return {artOwner:owner,artRequestId:job.artRequestId,artRoles:job.artRoles};
}

export function revisionArtIdentity(revision:BuiltRevision){
 const {game,artRoles,artOwner,artRequestId}=revision;
 const modelRoles=isGeneratedGame(game)?game.artRoles:undefined;
 if(artRoles===undefined&&modelRoles===undefined&&artOwner===undefined&&artRequestId===undefined)return;
 const ownerId=/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/;
 if(!isGeneratedGame(game)||game.kind!=='generated-module-v2'||game.compiled?.runtimeVersion!=='quality-runtime-v2.1.1'||
    game.compiled.tests.artSlots!==true||typeof artOwner!=='string'||
    !(revision.adultPilotProfileId?revision.adultPilotProfileId===artOwner&&artOwner.startsWith('adult:')&&ownerId.test(artOwner.slice(6)):ownerId.test(artOwner))||
    typeof artRequestId!=='string'||!/^[\w-]{1,100}$/.test(artRequestId))throw Error('ART_SLOT_BINDING_MISMATCH');
 const roles=validateArtRoles(artRoles);
 if(JSON.stringify(roles)!==JSON.stringify(validateArtRoles(modelRoles)))throw Error('ART_SLOT_BINDING_MISMATCH');
 return {owner:artOwner,requestId:artRequestId,roles};
}
