import {pixelsMatchPng} from './png-replay';
import {prepareStamps,renderPaper,sheetSize,type PaperRenderMode,type Sheet} from './workspace-engine';

/** Pages have been captured from both late, whole-page redraws and live
 * incremental strokes. The returned mode must also paint the reopened page. */
export async function matchingPaperRenderMode(bytes:ArrayBuffer,sheet:Sheet):Promise<PaperRenderMode | null> {
  if (sheet.marks.some(mark=>mark.tool==='stamp')) await prepareStamps();
  const {width,height}=sheetSize(sheet);
  for (const mode of ['per-mark','whole-page'] as const) {
    if (await pixelsMatchPng(bytes,width,height,ctx=>renderPaper(ctx,sheet,mode))) return mode;
  }
  return null;
}
