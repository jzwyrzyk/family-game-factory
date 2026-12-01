import {DRAWING_CATEGORIES, drawingHash, saveDrawing, type Drawing, type DrawingCategory} from '../assets/private-drawings';
import {ART_LIMITS, artOwner, artRequest, assertArtWrite, withArtTransaction, type ArtGuard, type DrawingMetadata} from './library';
import {captureSketchPng, readSketch, verifySketchPixels} from './sketch';
import {putSketchTombstoneRecord, readSketchDraftRecord} from './sketch-draft-record';
import {readSketchDraft} from './sketch-drafts';
import {artChanged} from './art-events';
import {parseSheet, sheetSize, type PaperRenderMode, type Sheet} from './workspace-engine';
import {
  pendingSketchRecord, clearSketchRecord, artFootprint, checkReservedArtRoom, invalidSketchKeep,
  sketchKeepKey, sketchSizeKey, sketchSizeRange, sketchUuid, type KeepRecord,
} from './sketch-keep-record';

export interface SketchKeep {
  token: string;
  name: string;
  category: DrawingCategory;
  sheet: Sheet;
  sourceId?: string;
  sourceSha256?: string;
}
async function currentSketchRecord(owner:string) {
  artOwner(owner);
  const current = () => (window as any).FG?.store?.current?.()?.id === owner;
  if (!current()) throw Error('Open My Art for the explorer who owns this page.');
  const record = await withArtTransaction(['meta'], 'readonly', tx => pendingSketchRecord(tx, owner));
  if (!current()) throw Error('The explorer changed. Open My Art again.');
  return record;
}

async function editableKeep(record:KeepRecord): Promise<SketchKeep> {
  const {image} = record, sheet = readSketch(image.bytes);
  if (!sheet || await drawingHash(image.bytes) !== image.sha256) throw invalidSketchKeep();
  return {token: record.token, name: image.name, category: image.category ?? 'other', sheet,
    ...(image.sourceId ? {sourceId: image.sourceId, sourceSha256: image.sourceSha256} : {})};
}

export async function readSketchKeep(owner: string): Promise<SketchKeep | null> {
  const record = await currentSketchRecord(owner);
  return record ? editableKeep(record) : null;
}

export async function verifySketchKeep(owner:string, token:string):Promise<SketchKeep & {renderMode:PaperRenderMode}> {
  const record = await currentSketchRecord(owner);
  if (!record || record.token !== token) throw invalidSketchKeep();
  const keep = await editableKeep(record);
  const renderMode=await verifySketchPixels(record.image.bytes,keep.sheet);
  return {...keep,renderMode};
}

export async function stageSketchKeep(owner: string, keep: SketchKeep, guard: ArtGuard, canvas: HTMLCanvasElement, revision?: number): Promise<Blob> {
  assertArtWrite(owner, guard);
  const sheet = parseSheet(keep.sheet), size = sheetSize(sheet);
  if (!sketchUuid.test(keep.token) || !keep.name.trim() || keep.name.trim() !== keep.name || keep.name.length > 60 ||
      canvas.width !== size.width || canvas.height !== size.height || !DRAWING_CATEGORIES.includes(keep.category) || !sheet.marks.length || Boolean(keep.sourceId) !== Boolean(keep.sourceSha256))
    throw invalidSketchKeep();
  // Save the PNG that autosave acknowledged. Encoding the same picture again can
  // produce different bytes, including when reopening a draft in a later browser.
  const checkpoint = revision ? await readSketchDraft(owner, keep.token) : null;
  const changed = () => Error('This unfinished drawing changed. Reopen it from My Art to save the latest version.');
  if (revision && (!checkpoint || checkpoint.revision !== revision || checkpoint.sourceKind === 'crayon' ||
      checkpoint.sourceId !== keep.sourceId || checkpoint.sourceSha256 !== keep.sourceSha256 ||
      (checkpoint.name.trim() || 'My drawing') !== keep.name || checkpoint.category !== keep.category ||
      JSON.stringify(readSketch(checkpoint.bytes)) !== JSON.stringify(sheet))) throw changed();
  const file = checkpoint ? new Blob([checkpoint.bytes], {type:'image/png'}) : captureSketchPng(canvas,sheet);
  const bytes = checkpoint?.bytes ?? await file.arrayBuffer(), sha256 = checkpoint?.sha256 ?? await drawingHash(bytes);
  return withArtTransaction(['meta', 'drawingMetadata'], 'readwrite', async tx => {
    const prior = await pendingSketchRecord(tx, owner);
    if (prior && prior.token !== keep.token) throw Error('Finish or discard your earlier save before keeping another page.');
    const draft = await readSketchDraftRecord(tx,owner,keep.token);
    if (revision !== undefined && ((draft?.revision ?? 0) !== revision || draft?.sha256 !== checkpoint?.sha256)) throw changed();
    const metadata = tx.objectStore('drawingMetadata');
    const source: DrawingMetadata | undefined = keep.sourceId ? await artRequest(metadata.get(keep.sourceId)) : undefined;
    if (keep.sourceId && (source?.owner !== owner || source.sha256 !== keep.sourceSha256))
      throw Error('The original version needs recovery before this page can be kept.');
    if (prior && prior.image.sourceId !== keep.sourceId) throw invalidSketchKeep();
    const sameSheet = prior && JSON.stringify(readSketch(prior.image.bytes)) === JSON.stringify(sheet);
    if (sameSheet && (!checkpoint || prior.image.sha256 === checkpoint.sha256)) {
      assertArtWrite(owner,guard);
      const category = source?.category ?? keep.category;
      if (prior.image.name !== keep.name || prior.image.category !== category) {
        tx.objectStore('meta').put({...prior, image:{...prior.image, name:keep.name, category}});
      }
      return new Blob([prior.image.bytes], {type:'image/png'});
    }
    const sameImage = prior?.image.sha256 === sha256;
    if (draft && draft.sha256 !== sha256) throw changed();
    const id = sameImage ? prior!.image.id : draft?.id ?? crypto.randomUUID();
    if (await artRequest(metadata.getKey(id))) throw Error('This version is already in My Art. Open it there.');
    const sizes: {id:string;size:number}[] = await artRequest(tx.objectStore('meta').getAll(sketchSizeRange()));
    const total = sizes.reduce((n,row) => n + (row.id === sketchSizeKey(owner) ? 0 : row.size), bytes.byteLength);
    if (!Number.isSafeInteger(total) || total > ART_LIMITS.designBytes)
      throw Error('There is not enough room to protect this save. Finish or discard an earlier save and try again.');
    assertArtWrite(owner, guard);
    const image: Drawing = {id, owner, name: keep.name, mime:'image/png', bytes, sha256,
      createdAt: sameImage ? prior!.image.createdAt : new Date().toISOString(), category:source?.category ?? keep.category,
      ...(source ? {sourceId: source.id, sourceSha256: source.sha256, ...(source.semanticIdentity ? {semanticIdentity: source.semanticIdentity} : {})} : {})};
    tx.objectStore('meta').put({id:sketchKeepKey(owner), token:keep.token, image} satisfies KeepRecord);
    tx.objectStore('meta').put({id:sketchSizeKey(owner),owner,revisionId:id,size:bytes.byteLength});
    const saved: DrawingMetadata[] = await artRequest(metadata.getAll());
    await checkReservedArtRoom(tx,saved.map(artFootprint));
    assertArtWrite(owner,guard);
    return file;
  },{durability:'strict'});
}

/** Finish a previously requested Keep using its captured pixels, even on a browser
 * whose drawing renderer cannot reproduce the earlier editable source. */
export async function finishSketchKeep(owner:string, token:string, guard:ArtGuard):Promise<Drawing> {
  assertArtWrite(owner,guard);
  const record = await currentSketchRecord(owner);
  if (!record || record.token !== token) throw invalidSketchKeep();
  const {image} = record;
  return saveDrawing(owner,image.name,new Blob([image.bytes],{type:'image/png'}),image.sourceId,guard,image.category,token);
}

export async function discardSketchKeep(owner:string, token:string, guard:ArtGuard) {
  assertArtWrite(owner,guard);
  await withArtTransaction(['meta'], 'readwrite', async tx => {
    const record = await pendingSketchRecord(tx,owner);
    if (record && record.token !== token) throw Error('The unfinished save has changed. Open it again.');
    const draft = await readSketchDraftRecord(tx,owner,token);
    assertArtWrite(owner,guard);
    clearSketchRecord(tx,owner);
    if (draft) putSketchTombstoneRecord(tx,{schema:'jems.sketch-tombstone.v1',owner,id:token,revision:draft.revision+1,
      deletedAt:new Date().toISOString(),reason:'discarded'});
  },{durability:'strict'});
  artChanged({owner,kind:'sketch-draft',id:token,operation:'delete'});
}
