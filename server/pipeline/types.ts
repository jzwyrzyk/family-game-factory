import type {GameArtRole} from '../../src/game-art/roles';
import type {GuidedProvenance} from '../beta/guidance';
import type {PremiumPolicyPin,PremiumUsage} from './premium-policy';
import type {CoachReceipt} from '../coach/service';
import type {FamilyCoachConsent} from '../coach/consent';
import type {ParentPrivacyChoice} from '../privacy/parent-consent';
import type {AdultPilotPermit,AdultPilotSession} from '../adult-pilot';
import type {DevTestGrant,DevSpend} from '../dev-test-policy';
import type {AudioReceipt} from '../coach/speech';
import type {NarrationReceipt} from '../coach/narration';
import type {TrustedDevice,FamilyParentAuth} from '../trusted-devices';
import type {Invitation} from '../sessions';
import type {ActionExecution} from '../actions/coordinator';
import type { GeneratedGame } from '../agent/generated';
import type {FunctionalGameContract} from '../quality/functional-game-contract';
import type {GameQualityEvidence,GameQualityReview} from '../quality/game-quality';
export type JobStatus = 'draft'|'queued'|'building'|'testing'|'ready'|'failed'|'cancelled';
export interface StarGame { kind:'star-catcher-v1'; target:number; seconds:number }
export type PlayableGame = StarGame | GeneratedGame;
export type CandidateArtifact = {format:'declarative-v1';game:StarGame}|{format:'generated-source-v1';game:GeneratedGame};
export interface GameArtWorkerPin {sourceSha:string;workerSha:string;sandboxImage:string;sandboxSourceSha?:string}
export interface AgentInput {
  gameManifest:{id:string;allowedMechanics:readonly string[]}; baseRevision:{id:string;game?:PlayableGame;config?:Record<string,number|boolean>;sourceGame?:string;projectId?:string};
  artRoles?:GameArtRole[]; artWorker?:GameArtWorkerPin; childIntent:string; allowedCapabilities:readonly string[]; budget:{maxUnits:number;timeoutMs:number}; signal:AbortSignal;
}
export interface AgentAdapter {
  available:boolean;
  readonly testFixture?:boolean;
  kind:'local-rule'|'mock'|'codex-subscription'|'metered-api';
  repair?(input:AgentInput,previous:GeneratedGame,diagnostics:string,context?:{qualityEvidence?:GameQualityEvidence}):Promise<{candidate:CandidateArtifact;usageUnits:number}>;
  review?(input:AgentInput,game:GeneratedGame,evidence:GameQualityEvidence):Promise<{review:GameQualityReview;usageUnits:number}>;
  generate(input:AgentInput):Promise<{candidate:CandidateArtifact;usageUnits:number}>;
}
export interface BuildRequest { artRoles?:GameArtRole[]; gameId:string; baseRevisionId:string|null; prompt:string; clientRequestId:string; retryOf?:string }
export interface Job extends BuildRequest {
 devFamilyAuthority?:{policySha256:string;playDigest:string;deviceId:string;choiceId:string};
 testExecution?:import('../actions/test-execution').TestExecution & {workerSha:string};
 /** Beta-only server attribution; client BuildRequest cannot supply these fields. */
 learnerId?:string;
 artRequestId?:string;
 artWorker?:GameArtWorkerPin;
 guidedCreation?:GuidedProvenance;
 /** Server-owned acceptance policy. Public submissions cannot set or disable it. */
 qualityRequired?:'game-quality-v1';
 /** Pinned at transactional admission. Absence preserves the legacy worker contract. */
 premiumPolicy?:PremiumPolicyPin;
 premiumUsage?:PremiumUsage;
 /** Saved edits and explicit retries admit one complete pass at a time. */
 premiumEditCeilingMicroUsd?:number;
 execution?:ActionExecution;
  /** Internal-only, independently authored and source-validated O5 probe;
   * BuildRequest rejects this field from clients, so it is never user-supplied.
   * Disabled for ordinary public submissions unless a trusted server process
   * explicitly attaches an approved contract.
   */
  independentIntentPlan?:FunctionalGameContract;
  adultPilotDeviceId?:string;
  /** Internal authorization and audience; never accepted in a BuildRequest. */
  adultPilotSessionId?:string;
  adultPilotProfileId?:string;
  /** Separate DEV provenance; never accepted from client request JSON. */
  devTestGrantId?:string;devTestDeviceId?:string;devTestPolicyId?:string;
  id:string;familyId:string;status:JobStatus;adapter:'mock'|'metered-api'|'codex-subscription'|'local-rule';
  maxUnits:number;usedUnits:number;attempts?:number;phase?:string;revisionId?:string;errorCode?:string;retryCount:number;
}
export interface RecoveryProvenance {sourceOrigin:string;sourceAudience:string;sourceRevisionId:string;sourceProjectId:string;sourceHash:string;playbackOnly:true}
export interface BuiltRevision { artRoles?:GameArtRole[]; artOwner?:string; artRequestId?:string; id:string;familyId:string;parentId:string|null;game:PlayableGame|null;projectId:string;sourceGame?:string;config?:Record<string,number|boolean>;name?:string;sourceRevisionId?:string;copyRequestId?:string;adapter?:string;adultPilotProfileId?:string;recoveryProvenance?:RecoveryProvenance;devTestPolicyId?:string }
export interface AuditEvent {
 jobId:string;familyId:string;status:JobStatus;at:string;code?:string;
 /** Allowance accounting only; never request, response or recording content. */
 usage?:{kind:'coach'|'audio'|'narration';month:string;reservedMicroUsd:number;usedMicroUsd:number;outcome:'settled'|'interrupted'};
}
export interface Ledger { allowance:number;used:number;reserved:number;paidEnabled:boolean;month:string }
export interface PipelineState { spentArtLaunches?:{nonce:string;expires:number}[]; /** Transaction-local family artwork capability and authenticated learner. */ betaArtAccess?:{enabled:boolean;owner?:string}; devTestGrants?:DevTestGrant[];devSpend?:DevSpend; platformSpendingStopped?:boolean; /** Computed by the beta repository on every read. Never persisted. */ betaScopes?:Record<'conversation'|'generation'|'remoteSpeech',boolean>; narrationReceipts?:NarrationReceipt[]; parentPrivacyChoices?:ParentPrivacyChoice[]; adultPilotPermits?:AdultPilotPermit[]; adultPilotSessions?:AdultPilotSession[]; coachReceipts?:CoachReceipt[]; audioReceipts?:AudioReceipt[]; coachConsent?:FamilyCoachConsent[]; invitations?:Invitation[]; devices?:TrustedDevice[]; parentAuth?:Record<string,FamilyParentAuth>; version:1;jobs:Job[];revisions:BuiltRevision[];active:Record<string,string>;ledgers:Record<string,Ledger>;audit:AuditEvent[] }
export interface Repository { transaction<T>(update:(state:PipelineState)=>T):Promise<T>; snapshot():Promise<PipelineState> }
