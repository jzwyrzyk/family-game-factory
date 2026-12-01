import {drawingHash, inspectDrawingBytes, saveDrawing, type DrawingCategory} from '../assets/private-drawings';
import {artChanged} from './art-events';
import {ART_LIMITS, artOwner, artRequest, assertArtWrite, withArtTransaction, type ArtGuard, type DrawingMetadata} from './library';
import {artFootprint, checkReservedArtRoom} from './sketch-keep-record';
import {captureSketchPng, readSketch, verifySketchPixels} from './sketch';
import {parseSheet, type PaperRenderMode, type Sheet} from './workspace-engine';
import {captureCrayonPng, verifiedCrayonSource, type CrayonSource} from './crayon-source';
import {
  invalidSketchDraft, putSketchDraftRecord, putSketchTombstoneRecord, readSketchDraftRecord,
  readSketchDraftRecords, readSketchTombstoneRecords, validateSketchDraft, validateSketchTombstone,
  type SketchDraft, type SketchTombstone,
} from './sketch-draft-record';
export {readSketchDraftRecords, readSketchTombstoneRecords, validateSketchDraft, validateSketchTombstone};
export type {SketchDraft, SketchTombstone};

export type PortableSketchDraft = Omit<SketchDraft,'owner'|'bytes'> & {data:string};
export type PortableSketchTombstone = Omit<SketchTombstone,'owner'>;
export interface SketchCheckpoint {
  id: string;
  /** Last acknowledged revision, or zero for a new draft. */
  revision: number;
  name: string;
  category: DrawingCategory;
  sheet: Sheet;
  sourceId?: string;
  sourceSha256?: string;
}
export type CrayonCheckpoint = Omit<SketchCheckpoint,'sheet'> & {crayons:CrayonSource};
const activeOwner = (owner: string) => {
  artOwner(owner);
  const current = typeof window !== 'undefined' ? (window as any).FG?.store?.current?.()?.id : undefined;
  if (current !== undefined && String(current) !== owner) throw Error('Open unfinished art in its own player profile.');
};
async function validFingerprint(draft: SketchDraft) {
  validateSketchDraft(draft);
  if (await drawingHash(draft.bytes) !== draft.sha256) throw invalidSketchDraft();
  return draft;
}
export async function listSketchDrafts(owner: string): Promise<SketchDraft[]> {
  activeOwner(owner);
  const drafts = await withArtTransaction(['meta'],'readonly',tx => readSketchDraftRecords(tx,owner));
  activeOwner(owner);
  return drafts.sort((a,b) => b.updatedAt.localeCompare(a.updatedAt) || a.id.localeCompare(b.id));
}
export async function readSketchDraft(owner: string, id: string): Promise<SketchDraft | null> {
  activeOwner(owner);
  const draft = await withArtTransaction(['meta'],'readonly',tx => readSketchDraftRecord(tx,owner,id));
  if (draft) await validFingerprint(draft);
  activeOwner(owner);
  return draft ?? null;
}
/** A changed renderer may stop editing, but must never replace the exact raster. */
export async function verifySketchDraft(owner: string, id: string): Promise<{draft:SketchDraft;sheet:Sheet;renderMode:PaperRenderMode}> {
  const draft = await readSketchDraft(owner,id);
  if (!draft) throw Error('This unfinished drawing has changed. Open My Art again.');
  if(draft.sourceKind==='crayon')throw Error('Open this drawing with its original crayon tools.');
  const sheet = readSketch(draft.bytes)!;
  const renderMode=await verifySketchPixels(draft.bytes,sheet);
  await withArtTransaction(['drawingMetadata'],'readonly',tx => checkSource(tx,draft));
  activeOwner(owner);
  return {draft,sheet,renderMode};
}
export async function verifyCrayonDraft(owner:string,id:string):Promise<{draft:SketchDraft;crayons:CrayonSource}> {
  const draft=await readSketchDraft(owner,id);
  if(!draft || draft.sourceKind!=='crayon')throw invalidSketchDraft();
  const crayons=await verifiedCrayonSource(draft.bytes);
  await withArtTransaction(['drawingMetadata'],'readonly',tx=>checkSource(tx,draft));
  activeOwner(owner);return {draft,crayons};
}

/** Capture before yielding; async encoding/hashing cannot sample later marks.
 * The prior record remains authoritative until this strict-durability tx completes. */
export async function checkpointSketchDraft(owner: string, input: SketchCheckpoint, canvas: HTMLCanvasElement, guard?: ArtGuard): Promise<SketchDraft> {
  assertArtWrite(owner,guard);
  const snapshot = structuredClone(input), sheet = parseSheet(snapshot.sheet);
  const bytes = await captureSketchPng(canvas,sheet).arrayBuffer();
  return commitCheckpoint(owner,snapshot,bytes,undefined,guard);
}
export async function checkpointCrayonDraft(owner:string,input:CrayonCheckpoint,canvas:HTMLCanvasElement,guard?:ArtGuard):Promise<SketchDraft> {
  assertArtWrite(owner,guard);
  const snapshot=structuredClone(input),bytes=await captureCrayonPng(canvas,snapshot.crayons).arrayBuffer();
  return commitCheckpoint(owner,snapshot,bytes,'crayon',guard);
}
async function commitCheckpoint(owner:string,snapshot:Omit<SketchCheckpoint,'sheet'>,bytes:ArrayBuffer,sourceKind:'crayon'|undefined,guard?:ArtGuard):Promise<SketchDraft> {
  if (!Number.isSafeInteger(snapshot.revision) || snapshot.revision < 0) throw invalidSketchDraft();
  const sha256=await drawingHash(bytes);
  assertArtWrite(owner,guard);
  const now = new Date().toISOString();
  const candidate = validateSketchDraft({schema:'jems.sketch-draft.v1',id:snapshot.id,owner,revision:snapshot.revision+1,
    name:snapshot.name,category:snapshot.category,bytes,sha256,createdAt:now,updatedAt:now,
    ...(sourceKind?{sourceKind}:{}),
    ...(snapshot.sourceId ? {sourceId:snapshot.sourceId,sourceSha256:snapshot.sourceSha256} : {})});
  const result = await withArtTransaction(['meta','drawingMetadata'],'readwrite',async tx => {
    const previous = await readSketchDraftRecord(tx,owner,candidate.id);
    if ((previous?.revision ?? 0) !== snapshot.revision || (await readSketchTombstoneRecords(tx,owner)).some(row => row.id === candidate.id))
      throw Error('Another open page changed this drawing. Download this page, then reopen My Art to keep both versions.');
    if (previous && (previous.sourceId !== candidate.sourceId || previous.sourceSha256 !== candidate.sourceSha256 || previous.sourceKind !== candidate.sourceKind)) throw invalidSketchDraft();
    if (await artRequest(tx.objectStore('drawingMetadata').getKey(candidate.id))) throw Error('This picture is already kept. Open it from My Art to draw a new version.');
    await checkSource(tx,candidate);
    candidate.createdAt = previous?.createdAt ?? now;
    assertArtWrite(owner,guard);
    putSketchDraftRecord(tx,candidate);
    await checkSketchDraftRoom(tx);
    assertArtWrite(owner,guard);
    return candidate;
  },{durability:'strict'});
  artChanged({owner,kind:'sketch-draft',id:result.id,revision:result.revision,operation:'save'});
  return result;
}
/** The binary editor keeps the exact acknowledged PNG; it does not re-encode
 * old source or implicitly publish anything while autosaving. */
export async function keepCrayonDraft(owner:string,id:string,revision:number,guard?:ArtGuard) {
  assertArtWrite(owner,guard);
  const draft=await readSketchDraft(owner,id);
  if(!draft || draft.revision!==revision || draft.sourceKind!=='crayon')throw invalidSketchDraft();
  const source=await verifiedCrayonSource(draft.bytes);
  if(!source.strokes.length)throw Error('Draw something before keeping this page.');
  return saveDrawing(owner,draft.name.trim() || 'My drawing',new Blob([draft.bytes],{type:'image/png'}),draft.sourceId,guard,draft.category,undefined,{id,revision});
}
export async function discardSketchDraft(owner: string, id: string, revision: number, guard?: ArtGuard): Promise<void> {
  assertArtWrite(owner,guard);
  const removed = await withArtTransaction(['meta'],'readwrite',async tx => {
    const draft = await readSketchDraftRecord(tx,owner,id);
    if (!draft) return null;
    if (draft.revision !== revision) throw Error('This drawing changed in another page. Open it again before discarding it.');
    assertArtWrite(owner,guard);
    const tombstone: SketchTombstone = {schema:'jems.sketch-tombstone.v1',owner,id,revision:draft.revision+1,
      deletedAt:new Date().toISOString(),reason:'discarded'};
    putSketchTombstoneRecord(tx,tombstone);
    return tombstone;
  },{durability:'strict'});
  if (removed) artChanged({owner,kind:'sketch-draft',id,revision:removed.revision,operation:'delete'});
}

async function checkSource(tx: IDBTransaction, draft: SketchDraft) {
  if (!draft.sourceId) return;
  const source = await artRequest(tx.objectStore('drawingMetadata').get(draft.sourceId)) as DrawingMetadata | undefined;
  if (source?.owner !== draft.owner || source.sha256 !== draft.sourceSha256)
    throw Error('Restore the original picture before opening its unfinished version.');
}
export async function checkSketchDraftRoom(tx: IDBTransaction) {
  const pictures = await artRequest(tx.objectStore('drawingMetadata').getAll()) as DrawingMetadata[];
  await checkReservedArtRoom(tx,pictures.map(artFootprint));
}

/** Prepared import helpers join the caller's art/owner transaction. They never
 * start a nested transaction, drop unrelated drafts, or overwrite a conflict.
 * Caller validates hashes outside tx and performs its lifetime guard before commit. */
export async function writeSketchDraftRecords(tx: IDBTransaction, owner: string, records: SketchDraft[]) {
  artOwner(owner);
  if (new Set(records.map(record => record.id)).size !== records.length) throw invalidSketchDraft();
  const tombstones = new Map((await readSketchTombstoneRecords(tx,owner)).map(row => [row.id,row]));
  for (const draft of records) {
    validateSketchDraft(draft);
    if (draft.owner !== owner || tombstones.has(draft.id)) throw invalidSketchDraft();
    const previous = await readSketchDraftRecord(tx,owner,draft.id);
    if (previous) {
      if (previous.sha256 !== draft.sha256 || previous.name !== draft.name || previous.category !== draft.category ||
          previous.sourceId !== draft.sourceId || previous.sourceSha256 !== draft.sourceSha256)
        throw Error('Two unfinished versions use the same identity. Import a separate copy to keep both drawings.');
      if (previous.revision >= draft.revision) continue;
    }
    if (await artRequest(tx.objectStore('drawingMetadata').getKey(draft.id))) throw Error('This unfinished version is already a kept picture.');
    await checkSource(tx,draft);
    putSketchDraftRecord(tx,draft);
  }
  await checkSketchDraftRoom(tx);
}
export async function writeSketchTombstoneRecords(tx: IDBTransaction, owner: string, records: SketchTombstone[]) {
  artOwner(owner);
  if (new Set(records.map(record => record.id)).size !== records.length) throw invalidSketchDraft();
  const existing = new Map((await readSketchTombstoneRecords(tx,owner)).map(row => [row.id,row]));
  for (const record of records) {
    validateSketchTombstone(record);
    if (record.owner !== owner) throw invalidSketchDraft();
    const prior = existing.get(record.id), draft = await readSketchDraftRecord(tx,owner,record.id);
    if (prior && prior.revision >= record.revision) continue;
    if (draft && draft.revision >= record.revision) throw Error('A newer unfinished drawing must be preserved before restoring this deletion.');
    putSketchTombstoneRecord(tx,record);
  }
}

const encode = (bytes: ArrayBuffer) => {
  const data = new Uint8Array(bytes); let text = '';
  for (let i=0;i<data.length;i+=0x8000) text += String.fromCharCode(...data.subarray(i,i+0x8000));
  return btoa(text);
};
function decode(data: unknown): ArrayBuffer {
  if (typeof data !== 'string' || data.length > 4*Math.ceil(ART_LIMITS.imageBytes/3) || data.length%4 || !/^[A-Za-z0-9+/]*={0,2}$/.test(data)) throw invalidSketchDraft();
  return Uint8Array.from(atob(data),char => char.charCodeAt(0)).buffer;
}
export async function portableSketchDraft(record: SketchDraft): Promise<PortableSketchDraft> {
  await validFingerprint(record);
  const {owner:_owner,bytes,...portable} = record;
  return {...portable,data:encode(bytes)};
}
export async function validatePortableSketchDraft(value: unknown): Promise<PortableSketchDraft> {
  if (!value || typeof value !== 'object' || 'owner' in value || 'bytes' in value) throw invalidSketchDraft();
  const {data,...record} = value as PortableSketchDraft;
  const draft=await validFingerprint({...record,owner:'portable',bytes:decode(data)});
  const size=inspectDrawingBytes(draft.bytes,'image/png');
  // Decode without requiring today's renderer to reproduce yesterday's pixels.
  // A valid exact raster remains portable even when editing must wait for recovery.
  const image=await createImageBitmap(new Blob([draft.bytes],{type:'image/png'}));
  try {if(image.width!==size.width || image.height!==size.height)throw invalidSketchDraft();}
  finally {image.close();}
  return value as PortableSketchDraft;
}
export async function reviveSketchDraft(owner: string, portable: PortableSketchDraft): Promise<SketchDraft> {
  artOwner(owner);
  await validatePortableSketchDraft(portable);
  const {data,...record} = portable;
  return {...record,owner,bytes:decode(data)};
}
export function portableSketchTombstone(record: SketchTombstone): PortableSketchTombstone {
  validateSketchTombstone(record);
  const {owner:_owner,...portable} = record;
  return portable;
}
export function validatePortableSketchTombstone(value: unknown): PortableSketchTombstone {
  if (!value || typeof value !== 'object' || 'owner' in value) throw invalidSketchDraft();
  validateSketchTombstone({...value,owner:'portable'} as SketchTombstone);
  return value as PortableSketchTombstone;
}
export function reviveSketchTombstone(owner: string, portable: PortableSketchTombstone): SketchTombstone {
  artOwner(owner);
  return {...validatePortableSketchTombstone(portable),owner};
}
