import {randomUUID} from 'node:crypto';
import {revisionArtIdentity} from '../pipeline/art-binding';
import {gameArtSlot} from '../../src/game-art/roles';
import type {ProtectedGameArt} from '../../src/game-art/edition';
import {isGeneratedGame} from '../agent/generated';
import type {BuiltRevision} from '../pipeline/types';
import type {PipelineState} from '../pipeline/types';
import {prepareGeneratedV2,renderClientDocument} from '../sandbox/preview-v2.cjs';
import {artViewer} from './game-art-viewer.cjs';
import {previewContentDigest} from './preview-form';

export function protectedArt(revision:BuiltRevision,owner:unknown,nonce=randomUUID() as string):ProtectedGameArt|undefined {
 const binding=revisionArtIdentity(revision);
 if(!binding)return;
 if(binding.owner!==owner)throw Error('ART_PREVIEW_FORBIDDEN');
 return {...binding,nonce,digest:previewContentDigest(revision)};
}
// Called only within the authenticated gateway repository's write transaction.
export function consumeArtLaunch(state:PipelineState,art:ProtectedGameArt,expires:number,now=Date.now()){
 const recent=(state.spentArtLaunches??[]).filter(item=>item.expires>now);
 if(expires<=now||recent.length>=256||recent.some(item=>item.nonce===art.nonce))throw Error('FORBIDDEN');
 state.spentArtLaunches=[...recent,{nonce:art.nonce,expires}];
}
export function unspentArtLaunch(state:PipelineState,art:ProtectedGameArt){
 if(state.spentArtLaunches?.some(item=>item.nonce===art.nonce))throw Error('FORBIDDEN');
}
export function claimToken(body:unknown){
 const b=body as {grant?:unknown};
 if(!b||Object.keys(b).join(',')!=='grant'||typeof b.grant!=='string'||b.grant.length>3000)throw Error('FORBIDDEN');
 return b.grant;
}
export function renderArtPreview(r:BuiltRevision,art:ProtectedGameArt,channel:string,origin:string,expiresAt:number){
 if(!isGeneratedGame(r.game)||r.game.kind!=='generated-module-v2')throw Error('ART_PREVIEW_FORBIDDEN');
 const {client,config}=prepareGeneratedV2(r.game,r.id,channel);
 const slots=art.roles.map(gameArtSlot);
 if(!slots.every(id=>config.assets?.some((asset:{id:string})=>asset.id===id)))throw Error('ART_SLOT_UNAVAILABLE');
 const parameters=[config,{slots,nonce:art.nonce,digest:art.digest,origin,expiresAt}];
 const script=client+'\n('+artViewer.toString()+')(FactoryClient,'+parameters.map(p=>JSON.stringify(p).replace(/</g,'\\u003c')).join(',')+');';
 return renderClientDocument(r.game,script,true);
}
