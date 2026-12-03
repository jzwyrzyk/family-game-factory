import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {firestoreStore, type AtomicStore} from '../../server/beta/documents';
import {validateDevAccess, type DevAccessConfig} from '../../server/dev-access';
import type {DevSpend} from '../../server/dev-test-policy';
import {coachConfig} from '../../server/coach/http';
import {approved} from '../../server/coach/service';
import {speechApproved, speechConfig} from '../../server/coach/speech';
import {narrationApproved, narrationConfig} from '../../server/coach/narration';
import {readWorkspace, writeSerializedWorkspace} from '../../server/pipeline/workspace-state';
import {databaseFor} from '../../server/storage/database';
import {GcsPrivateArtifacts, type PrivateArtifacts} from '../../server/storage/artifacts';

const projectId = 'jems-jzw-dev', family = 'dev-synthetic';
const scope = {projectId, workspace: family, familyId: family, artifactBucket: projectId + '-artifacts', iapService: 'jems-dev-app'} as const;

type Input = {manifestSha256: string; devAccess: DevAccessConfig; providerEnv: NodeJS.ProcessEnv;
  capabilities?: string; month: string; allowance: number; apply: boolean; windowStart?:number|null};
const nonnegative = (value: number) => Number.isSafeInteger(value) && value >= 0;

export async function setProviderAllowance(input: Input, store: AtomicStore, artifacts?: PrivateArtifacts) {
  const env = input.providerEnv;
  const policy = validateDevAccess(input.devAccess, scope, env);
  const capabilities = input.capabilities ?? 'chat-read-aloud';
  const full = capabilities === 'full-synthetic-ai';
  const chat = env.FACTORY_COACH_APPROVED === 'true';
  const narration = env.FACTORY_NARRATION_APPROVED === 'true';
  const dictation = env.FACTORY_COACH_AUDIO_APPROVED === 'true';
  if (policy.projectNumber !== '300049441641' ||
      policy.iapAudience !== '/projects/300049441641/locations/us-east5/services/jems-dev-app' ||
      (!full && capabilities !== 'chat-read-aloud') || env.FACTORY_ACTIONS_APPROVED !== String(full) ||
      dictation !== full || (full && (!chat || !narration)) ||
      !/^[0-9a-f]{64}$/.test(input.manifestSha256) || typeof input.apply !== 'boolean' || !/^\d{4}-(?:0[1-9]|1[0-2])$/.test(input.month) ||
      !nonnegative(input.allowance) || input.allowance < 1 || input.allowance > policy.maxTotalMicroUsd) {
    throw Error('DEV_PROVIDER_SCOPE_REQUIRED');
  }
  if ((dictation && (!speechApproved(speechConfig(env)) || env.FACTORY_COACH_AUDIO_PROJECT !== projectId)) ||
      (!chat && !narration) || (chat && !approved(coachConfig(env))) ||
      (narration && (!narrationApproved(narrationConfig(env)) || env.FACTORY_NARRATION_PROJECT !== projectId))) {
    throw Error('DEV_PROVIDER_CONFIGURATION_REQUIRED');
  }
  const receiptPath = 'factoryWorkspaces/' + family + '/providerAllowances/' + input.month + '-' + input.manifestSha256;
  const windowPath = 'factoryWorkspaces/' + family + '/providerAllowances/full-synthetic-ai-window-v1';
  const window = full ? {startsAt:input.windowStart!, expiresAt:policy.allowanceExpiresAt, totalMicroUsd:policy.maxTotalMicroUsd} : undefined;
  if (window && (!nonnegative(window.startsAt) || window.expiresAt-window.startsAt!==30*86400000 ||
      window.totalMicroUsd>25_000_000)) throw Error('DEV_APPROVED_WINDOW_REQUIRED');
  return store.run(async tx => {
    const prior = await tx.get<{manifestSha256: string; allowance: number; capabilities?: string}>(receiptPath);
    const receiptWindow = full ? await tx.get<NonNullable<DevSpend['approvedWindow']>>(windowPath) : undefined;
    const loaded = await readWorkspace(tx, family, artifacts);
    const now = new Date();
    if (input.month !== now.toISOString().slice(0, 7) || now.getTime() >= policy.allowanceExpiresAt) throw Error('DEV_ALLOWANCE_WINDOW_REQUIRED');
    const state = loaded.state, old = state.ledgers[family];
    if (window) {
      const installed=state.devSpend?.approvedWindow;
      const sameWindow=(value:typeof window|undefined|null)=>value?.startsAt===window.startsAt &&
        value.expiresAt===window.expiresAt && value.totalMicroUsd===window.totalMicroUsd;
      if (now.getTime()<window.startsAt || (!!receiptWindow!==!!installed) ||
          (receiptWindow && (!sameWindow(receiptWindow)||!sameWindow(installed))) || (prior && !receiptWindow))
        throw Error('DEV_APPROVED_WINDOW_CHANGED');
      if (!receiptWindow && (state.devSpend?.familyAllocation || (old?.reserved??0)!==0 ||
          state.jobs.some(j=>['draft','queued','building','testing'].includes(j.status)) ||
          [state.coachReceipts,state.audioReceipts,state.narrationReceipts].some(receipts=>receipts?.some(r=>r.state==='running'))))
        throw Error('DEV_ALLOWANCE_CUTOVER_BUSY');
    }
    if (Object.keys(state.ledgers).some(id => id !== family) || state.platformSpendingStopped ||
        (old && (!nonnegative(old.used) || !nonnegative(old.reserved) || !nonnegative(old.allowance) ||
          !/^\d{4}-(?:0[1-9]|1[0-2])$/.test(old.month) || old.month > input.month))) throw Error('DEV_LEDGER_STATE_REQUIRED');
    const confirmed = old?.month === input.month && old.paidEnabled && old.allowance === input.allowance;
    if (prior && (prior.manifestSha256 !== input.manifestSha256 || prior.allowance !== input.allowance ||
        (prior.capabilities ?? 'chat-read-aloud') !== capabilities || !confirmed)) throw Error('DEV_REVIEWED_ALLOWANCE_CHANGED');
    // A month change archives the old counters in the receipt. Its outstanding
    // reservations carry forward. The lifetime admission counter is never reset.
    const used = old?.month === input.month ? old.used : 0, reserved = old?.reserved ?? 0;
    if ((old?.paidEnabled && old.month === input.month && !confirmed) || used + reserved > input.allowance ||
        (state.devSpend && (!nonnegative(state.devSpend.admittedMicroUsd) || state.devSpend.admittedMicroUsd < (old?.used ?? 0) + reserved)) ||
        (!state.devSpend && (old?.used || reserved || state.jobs.some(j => j.maxUnits > 0) ||
          state.coachReceipts?.length || state.audioReceipts?.length || state.narrationReceipts?.length))) throw Error('DEV_LEDGER_RECONCILIATION_REQUIRED');
    const admittedMicroUsd=state.devSpend?.admittedMicroUsd??0;
    if (window&&admittedMicroUsd>window.totalMicroUsd) throw Error('DEV_LEDGER_RECONCILIATION_REQUIRED');
    const windowEvidence=window?{window,manifestSha256:input.manifestSha256,capabilities,admittedMicroUsd,
      remainingMicroUsd:window.totalMicroUsd-admittedMicroUsd,used,reserved,familyAllocationActive:!!state.devSpend?.familyAllocation}:{};
    const verified={status:'DEV_PROVIDER_ALLOWANCE_VERIFIED',month:input.month,allowance:input.allowance,...windowEvidence};
    if (prior) return verified;
    if (!input.apply) return {status: 'DEV_PROVIDER_ALLOWANCE_PLAN', month: input.month, allowance: input.allowance, used, reserved,...windowEvidence};
    // Keep previously encoded artifact references byte-for-byte. No GCS write.
    const encoded = loaded.originalParts.length ? JSON.parse(loaded.originalParts.join('')) : state;
    encoded.ledgers[family] = {month: input.month, allowance: input.allowance, used, reserved, paidEnabled: true};
    if (window && !receiptWindow) {
      encoded.devSpend={...encoded.devSpend, admittedMicroUsd:encoded.devSpend?.admittedMicroUsd??0, approvedWindow:window};
      tx.create(windowPath,window);
    }
    writeSerializedWorkspace(tx, loaded, JSON.stringify(encoded));
    tx.create(receiptPath, {capabilities, manifestSha256: input.manifestSha256, month: input.month, allowance: input.allowance, previous: old ?? null});
    return verified;
  }, !input.apply);
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  (async () => {
    const input: Input = JSON.parse(readFileSync(0, 'utf8'));
    const db = databaseFor(scope);
    try {
      const store = firestoreStore(db), artifacts = new GcsPrivateArtifacts(scope.artifactBucket, family);
      let result = await setProviderAllowance(input, store, artifacts);
      if (input.apply) {
        result = await setProviderAllowance({...input, apply:false}, store, artifacts);
        if (result.status !== 'DEV_PROVIDER_ALLOWANCE_VERIFIED') throw Error('DEV_ALLOWANCE_READBACK_REQUIRED');
      }
      console.log(JSON.stringify(result));
    } finally { await db.terminate(); }
  })().catch((error: unknown) => {
    const reason = error instanceof Error && /^DEV_[A-Z_]{1,70}$/.test(error.message)
      ? error.message : 'DEV_ALLOWANCE_STORAGE_OR_INPUT_UNAVAILABLE';
    console.error(JSON.stringify({status:'DEV_PROVIDER_ALLOWANCE_STOPPED',reason}));
    process.exitCode = 2;
  });
}
