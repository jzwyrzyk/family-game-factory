/** Same-origin family administration. No provider, payment or child-content capture. */
import {collectArtworkPrivacyExport} from '../family-beta/artwork-privacy-export';
export const requestKinds = {
  export: 'Get a copy of our data', deletion: 'Remove retained data', correction: 'Correct a record',
  'guardian-change': 'Update adult access', support: 'Ask for help', safety: 'Report a content concern',
} as const;
export type RequestKind = keyof typeof requestKinds;
export const requestTopics = {
  general: 'Something else', account: 'Access or a device', saving: 'Saving or missing work',
  learning: 'Learning or settings', accessibility: 'Reading, sound or accessibility',
  'inappropriate-content': 'Something concerning', privacy: 'Privacy or personal data',
} as const;
export interface FamilyRequest {
  id: string; reference: string; kind: RequestKind; profileId: string | null;
  topic: keyof typeof requestTopics; message: string; response?: string;
  status: 'received' | 'in-review' | 'awaiting-parent' | 'ready' | 'closed';
  version: number; createdAt: number; updatedAt: number;
  outcome: null | 'fulfilled' | 'not-completed' | 'cancelled'; nextStep: string;
  coverage?: Record<string, 'verified' | 'not-applicable' | 'remaining'> | null;
}
export interface RequestList {
  requests: FamilyRequest[]; profiles: string[]; operatorContact: string;
  parentExpiresAt: number; nextStep: string; next?: string;
}
export class FamilyServiceError extends Error {
  constructor(public code: string, message: string) { super(message); }
}
const messages: Record<string, string> = {
  INVALID_PARENT_ACCESS: 'Parent access has ended. Unlock again to continue.',
  PARENT_REQUIRED: 'Unlock with your parent passphrase to continue.',
  PARENT_UNLOCK_REQUIRED: 'Unlock with your parent passphrase to continue.',
  PARENT_LOCKED: 'Parent access is temporarily locked after several attempts. Try again later or contact jems.',
  UNAUTHENTICATED: 'This device needs to reconnect. Your saved work has not been removed.',
  FAMILY_ACCESS_PAUSED: 'Play is paused. You can still use Privacy requests or contact jems.',
  CURRENT_NOTICE_REQUIRED: 'Review the current family notices before changing play settings.',
  RATE_LIMIT: 'Please wait before trying again. Your draft is still here.',
  REQUEST_LIMIT: 'Several requests are already open. Check their progress before starting another.',
  IDEMPOTENCY_CONFLICT: 'This request changed after an earlier attempt. Check your request history before starting another.',
  REQUEST_OPERATION_REUSED: 'This request changed after an earlier attempt. Check your request history before starting another.',
  REQUEST_VERSION_CONFLICT: 'This request was updated elsewhere. Refresh its history before continuing.',
  INVALID_REQUEST_CURSOR: 'The request list has changed. Refresh it to continue.',
  PRIVACY_CASE_REQUIRED: 'Your data copy needs to be verified and released first. Start a data request below.',
  EXPORT_APPROVAL_REQUIRED: 'Your family copy needs a verified release before download. Start or check your data request, or ask jems to renew an expired download window.',
  EXPORT_NOT_READY: 'Your data copy is not ready yet. Check the request history or contact jems.',
  EXPORT_EXPIRED: 'The download window has ended. Ask jems to release a new copy.',
};
export async function familyRequest<T = any>(path: string, data?: unknown): Promise<T> {
  let response: Response;
  try { response = await fetch(path, {
    method: data === undefined ? 'GET' : 'POST', credentials: 'same-origin', cache: 'no-store', redirect: 'error',
    headers: data === undefined ? {} : {'Content-Type': 'application/json', 'X-Factory-Request': '1'},
    body: data === undefined ? undefined : JSON.stringify(data), signal: AbortSignal.timeout(15_000),
  }); } catch { throw new FamilyServiceError('CONNECTION', 'The connection was interrupted. Your draft is still here. Check your request history before trying again.'); }
  let result: any;
  try { result = await response.json(); } catch { throw new FamilyServiceError('CONNECTION', 'The response was interrupted. Check your request history before submitting again.'); }
  if (!response.ok) {
    const code = typeof result.errorCode === 'string' ? result.errorCode : 'UNAVAILABLE';
    throw new FamilyServiceError(code, messages[code] ?? 'This action could not be completed. Your saved work is unchanged. Try again or contact jems.');
  }
  return result;
}
export const isPrivateFamily = () => document.documentElement.dataset.privateBeta === 'true';
export function safeContact(value: unknown): string {
  return typeof value === 'string' && value.length <= 254 && /^[A-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Z0-9](?:[A-Z0-9.-]*[A-Z0-9])?\.[A-Z]{2,}$/i.test(value) ? value : '';
}
export function saveDownload(name: string, data: string, type: string) {
  const url = URL.createObjectURL(new Blob([data], {type}));
  const link = document.createElement('a'); link.href = url; link.download = name;
  document.body.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1500);
}
/** The approval and its 24-hour release stay authoritative on every paged read. */
export async function prepareFamilyExport() {
  const data = await familyRequest('/entry/export', {});
  for (const kind of ['acknowledgments', 'usage', 'requests', 'request-events']) {
    let after = ''; const values: unknown[] = [];
    do { const page = await familyRequest('/entry/export-receipts', {kind, after}); values.push(...page.rows); after = page.next; } while (after);
    data[kind === 'usage' ? 'monthlyUsage' : kind] = values;
  }
  data.storageMetadata = {};
  for (const kind of ['storage-consents', 'backup-scans', 'backup-schedules', 'backup-operations', 'generated-restores']) {
    let after = ''; const values: unknown[] = [];
    do { const page = await familyRequest('/entry/export-storage-metadata', {kind, after}); values.push(...page.rows); after = page.next; } while (after);
    data.storageMetadata[kind] = values;
  }
  const records: unknown[] = []; let after = '';
  do { const page = await familyRequest('/entry/export-storage', {after}); records.push(...page.rows); after = page.next; } while (after);
  data.storageRecords = records;
  if (!Array.isArray(data.profileIds) || data.profileIds.some((id: unknown) => typeof id !== 'string')) throw new FamilyServiceError('EXPORT_INCOMPLETE', 'The approved family profile list is incomplete. Please ask jems to check this export.');
  data.artwork = await collectArtworkPrivacyExport(familyRequest, data.profileIds);
  try {
    const modulePath = '/entry/export-device.js';
    const {exportFamilyDevice} = await import(/* @vite-ignore */ modulePath);
    data.device = await exportFamilyDevice();
  } catch { data.deviceExportIncomplete = true; }
  const readMe = {
    title: 'Your jems family data copy', preparedAt: new Date().toISOString(),
    scope: 'The approved family server records and this browser only.',
    deviceComplete: !data.deviceExportIncomplete,
    included: ['Family access and processing choices', 'Retained server work and records', 'Support and privacy request history', 'Selected private-copy records', 'Original artwork copies, drafts, transfer records and staged chunks', 'This browser’s readable local inventory'],
    limitations: ['Other browsers and offline tablets are not collected automatically.', 'Provider records and separately retained backups follow the operator’s response and retention schedule.', 'A privacy export is not a guarantee that every game runs outside jems.', 'Keep this private file somewhere you control. It may contain learning responses, nicknames and creative work.'],
    missingDeviceAction: data.deviceExportIncomplete ? 'Keep this browser and ask jems for help recovering its local records. The server portion is still included.' : null,
  };
  // Local capture can be slow: the privacy release must still be current afterwards.
  const currentRelease = (await familyRequest('/entry/export', {})).release;
  if (!data.release || !currentRelease || data.release.id !== currentRelease.id || data.release.approvedAt !== currentRelease.approvedAt || data.release.expiresAt !== currentRelease.expiresAt) {
    throw new FamilyServiceError('EXPORT_CHANGED', 'The approved copy changed while it was being prepared. Check the request history and download the newly released copy.');
  }
  return {readMe, ...data};
}
