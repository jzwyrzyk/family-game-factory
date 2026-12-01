import {prepareStamps,renderPaper,sheetSize,type PaperRenderMode,type Sheet} from './workspace-engine';

/** PNG source metadata is editable only if rendering it reproduces the
 * selected PNG's decoded pixels exactly in this browser. */
export async function pixelsMatchPng(bytes:ArrayBuffer, width:number, height:number,
  render:(ctx:CanvasRenderingContext2D)=>void):Promise<boolean> {
  const paper=document.createElement('canvas');
  const comparison=document.createElement('canvas');
  let original:ImageBitmap | undefined;
  let replay:ImageBitmap | undefined;
  try {
    original=await createImageBitmap(new Blob([bytes],{type:'image/png'}));
    if (original.width!==width || original.height!==height) return false;
    paper.width=comparison.width=width;
    paper.height=comparison.height=height;
    // Match the editor's ordinary drawing surface. A frequent-read context
    // can select a different path rasterizer and change antialiased edges.
    const ctx=paper.getContext('2d');
    const reader=comparison.getContext('2d',{willReadFrequently:true});
    if (!ctx || !reader) return false;
    render(ctx);
    // Both images must cross the PNG boundary: raw canvas readback can round
    // a translucent edge differently from the same canvas saved as a PNG.
    const png=await new Promise<Blob | null>(resolve=>paper.toBlob(resolve,'image/png'));
    if (!png) return false;
    replay=await createImageBitmap(png);
    reader.drawImage(original,0,0);
    const expected=reader.getImageData(0,0,width,height).data;
    reader.clearRect(0,0,width,height);
    reader.drawImage(replay,0,0);
    const actual=reader.getImageData(0,0,width,height).data;
    return expected.every((channel,index)=>channel===actual[index]);
  } finally {
    original?.close(); replay?.close();
    paper.width=paper.height=comparison.width=comparison.height=1;
  }
}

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
