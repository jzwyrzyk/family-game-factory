import type {DrawingCategory} from '../assets/private-drawings';
import {ART_LIMITS, artOwner, artRequest} from './library';
import {readSketch} from './sketch';
import {readCrayonSource} from './crayon-source';

/** One exact PNG and its embedded editable marks form a single checkpoint.
 * id is stable until an explicit Keep/discard; revision is a CAS sequence, not a clock. */
export interface SketchDraft {
  schema: 'jems.sketch-draft.v1';
  id: string;
  owner: string;
  revision: number;
  name: string;
  category: DrawingCategory;
  bytes: ArrayBuffer;
  sha256: string;
  createdAt: string;
  updatedAt: string;
  sourceId?: string;
  sourceSha256?: string;
  /** Absent is the current JSON Sheet; crayon retains the earlier binary codec. */
  sourceKind?: 'crayon';
}
export interface SketchTombstone {
  schema: 'jems.sketch-tombstone.v1';
  id: string;
  owner: string;
  revision: number;
  deletedAt: string;
  reason: 'discarded' | 'kept';
  keptDrawingId?: string;
}
const uuid = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/;
const digest = /^[0-9a-f]{64}$/;
const categories = ['character', 'vehicle', 'prop', 'world', 'other'];
const validDate = (value: unknown) => typeof value === 'string' && value.length <= 30 && Number.isFinite(Date.parse(value));
const prefix = (owner: string) => `sketch-draft:${JSON.stringify(owner)}:`;
const tombstonePrefix = (owner: string) => `sketch-draft-deleted:${JSON.stringify(owner)}:`;
export const sketchDraftKey = (owner: string, id: string) => prefix(owner) + id;
const tombstoneKey = (owner: string, id: string) => tombstonePrefix(owner) + id;
export const sketchDraftSizeKey = (owner: string, id: string) => `sketch-draft-size:${JSON.stringify(owner)}:${id}`;
export const sketchDraftSizeRange = () => IDBKeyRange.bound('sketch-draft-size:', 'sketch-draft-size;');
export const invalidSketchDraft = () => Error('This unfinished drawing needs recovery. Your earlier pictures are safe.');
const range = (start: string) => IDBKeyRange.bound(start, start + '\uffff');

export function validateSketchDraft(record: SketchDraft): SketchDraft {
  if (!record || typeof record !== 'object' || Object.keys(record).some(key => ![
    'schema','id','owner','revision','name','category','bytes','sha256','createdAt','updatedAt','sourceId','sourceSha256','sourceKind',
  ].includes(key))) throw invalidSketchDraft();
  artOwner(record.owner);
  if (record.schema !== 'jems.sketch-draft.v1' || !uuid.test(record.id) || !Number.isSafeInteger(record.revision) || record.revision < 1 ||
      typeof record.name !== 'string' || record.name.length > 60 || !categories.includes(record.category) ||
      !(record.bytes instanceof ArrayBuffer) || record.bytes.byteLength > ART_LIMITS.imageBytes || !digest.test(record.sha256) ||
      !validDate(record.createdAt) || !validDate(record.updatedAt) || (record.sourceId === undefined) !== (record.sourceSha256 === undefined) ||
      record.sourceId !== undefined && (typeof record.sourceId !== 'string' || !/^[A-Za-z0-9_-]{1,100}$/.test(record.sourceId) || !digest.test(record.sourceSha256!)) ||
      record.sourceKind !== undefined && record.sourceKind !== 'crayon') throw invalidSketchDraft();
  if (record.sourceKind === 'crayon'
    ? !record.sourceId || !(readCrayonSource(record.bytes,64) || readCrayonSource(record.bytes,32))
    : !readSketch(record.bytes)) throw invalidSketchDraft();
  return record;
}
export function validateSketchTombstone(record: SketchTombstone): SketchTombstone {
  if (!record || typeof record !== 'object' || Object.keys(record).some(key => ![
    'schema','id','owner','revision','deletedAt','reason','keptDrawingId',
  ].includes(key))) throw invalidSketchDraft();
  artOwner(record.owner);
  if (record.schema !== 'jems.sketch-tombstone.v1' || !uuid.test(record.id) || !Number.isSafeInteger(record.revision) || record.revision < 2 ||
      !validDate(record.deletedAt) || !['discarded','kept'].includes(record.reason) ||
      (record.reason === 'kept') !== Boolean(record.keptDrawingId) || record.keptDrawingId !== undefined && !uuid.test(record.keptDrawingId)) throw invalidSketchDraft();
  return record;
}

export async function readSketchDraftRecord(tx: IDBTransaction, owner: string, id: string): Promise<SketchDraft | undefined> {
  artOwner(owner);
  if (!uuid.test(id)) throw invalidSketchDraft();
  const row = await artRequest(tx.objectStore('meta').get(sketchDraftKey(owner,id)));
  if (!row) return undefined;
  const draft = validateSketchDraft(row.draft);
  if (row.id !== sketchDraftKey(owner,id) || draft.owner !== owner || draft.id !== id) throw invalidSketchDraft();
  return draft;
}
export async function readSketchDraftRecords(tx: IDBTransaction, owner: string): Promise<SketchDraft[]> {
  artOwner(owner);
  const rows = await artRequest(tx.objectStore('meta').getAll(range(prefix(owner))));
  return rows.map(row => {
    const draft = validateSketchDraft(row.draft);
    if (draft.owner !== owner || row.id !== sketchDraftKey(owner,draft.id)) throw invalidSketchDraft();
    return draft;
  });
}
export async function readSketchTombstoneRecords(tx: IDBTransaction, owner: string): Promise<SketchTombstone[]> {
  artOwner(owner);
  const rows = await artRequest(tx.objectStore('meta').getAll(range(tombstonePrefix(owner))));
  return rows.map(row => {
    const tombstone = validateSketchTombstone(row.tombstone);
    if (tombstone.owner !== owner || row.id !== tombstoneKey(owner,tombstone.id)) throw invalidSketchDraft();
    return tombstone;
  });
}
export function putSketchDraftRecord(tx: IDBTransaction, draft: SketchDraft) {
  validateSketchDraft(draft);
  const meta = tx.objectStore('meta');
  meta.put({id:sketchDraftKey(draft.owner,draft.id),draft});
  meta.put({id:sketchDraftSizeKey(draft.owner,draft.id),owner:draft.owner,revisionId:draft.id,size:draft.bytes.byteLength});
}
export function putSketchTombstoneRecord(tx: IDBTransaction, tombstone: SketchTombstone) {
  validateSketchTombstone(tombstone);
  const meta = tx.objectStore('meta');
  meta.put({id:tombstoneKey(tombstone.owner,tombstone.id),tombstone});
  meta.delete(sketchDraftKey(tombstone.owner,tombstone.id));
  meta.delete(sketchDraftSizeKey(tombstone.owner,tombstone.id));
}
/** Keep and draft consumption share the original-image transaction. A failed
 * final add leaves both the preceding draft and interrupted Keep recoverable. */
export async function consumeSketchDraft(tx: IDBTransaction, owner: string, id: string, sha256: string, keptDrawingId: string) {
  const draft = await readSketchDraftRecord(tx,owner,id);
  if (!draft) return;
  if (draft.sha256 !== sha256) throw Error('A newer unfinished drawing is safe. Open it before keeping this version.');
  putSketchTombstoneRecord(tx,{schema:'jems.sketch-tombstone.v1',id,owner,revision:draft.revision+1,
    reason:'kept',keptDrawingId,deletedAt:new Date().toISOString()});
}
