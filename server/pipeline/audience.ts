import {adultPilotAllowed} from '../adult-pilot';
import {requireFamily,type VerifiedSession} from '../contracts/api';
import {assertActiveTrustedDevice} from '../trusted-devices';
import type {PipelineState} from './types';

interface SessionResource {id:string;familyId:string;adultPilotProfileId?:string;adultPilotDeviceId?:string}

/** Shared identity checks for the gateway and the independently authorized signed preview. */
export function requireSessionAudience(state:PipelineState,session:VerifiedSession,resource:SessionResource):void {
 requireFamily(session,resource);
 assertActiveTrustedDevice(state,session);
 const audience=resource.adultPilotProfileId||
  (resource.adultPilotDeviceId?`adult:${resource.adultPilotDeviceId}`:undefined);
 if(audience!==session.adultProfileId)throw Error('FORBIDDEN');
 const adultTagged=audience!==undefined||session.adultSessionId!==undefined||session.adultProfileId!==undefined;
 if(adultTagged&&(session.devTestGrantId!==undefined||!adultPilotAllowed(state,session)))throw Error('FORBIDDEN');
}

/** Original artwork access additionally binds the active learner or verified adult to the immutable revision. */
export function requireResourceAudience(
 state:PipelineState,
 session:VerifiedSession,
 resource:SessionResource&{artRoles?:readonly string[];artOwner?:string;learnerId?:string}
):void {
 requireSessionAudience(state,session,resource);
 if(resource.artRoles){
  const owner=resource.artOwner||resource.learnerId||resource.adultPilotProfileId;
  if(!owner||owner!==(state.betaArtAccess?.enabled?state.betaArtAccess.owner:session.adultProfileId))throw Error('FORBIDDEN');
 }
}
