// The paper, tools and history have no profile, persistence or navigation dependencies.
export const width = 900;
export const height = 560;
// Capacity follows editable source size, never a small lifetime count of Fill taps.
// Even incompressible RGBA at the largest sheet size plus this source allowance
// fits beneath the existing 5 MiB image contract, including PNG framing.
export const maxPointsPerMark = 8192;
export const maxPoints = 65536;
export const maxMarks = 1024;
export const maxSheetBytes = 2560 * 1024;
const tools = ['pencil', 'crayon', 'brush', 'marker', 'eraser', 'fill', 'line', 'circle', 'rectangle', 'triangle', 'star', 'stamp'] as const;
export type Tool = typeof tools[number] | 'select';
export type Stamp = 'blue' | 'gold' | 'mint';
export interface Point { x: number; y: number; p?: number }
export interface Mark { tool: Exclude<Tool, 'select'>; color: string; size: number; points: Point[]; stamp?: Stamp }
export interface Sheet { version: 1; orientation?: 'portrait'; transparent: boolean; marks: Mark[] }
export function sheetSize(sheet?: Sheet) {
  return sheet?.orientation === 'portrait' ? {width:560,height:800} : {width,height};
}
const clamp = (n: number, a: number, b: number) => Math.max(a, Math.min(n, b));
const bounded = (v: unknown, min: number, max: number) => typeof v === 'number' && Number.isFinite(v) && v >= min && v <= max;
const freehand = (tool: Tool) => ['pencil', 'crayon', 'brush', 'marker', 'eraser'].includes(tool);
const colors = /^#[a-f0-9]{6}$/i;

function hasOnly(value: unknown, keys: readonly string[]): boolean {
  return !!value && typeof value === 'object' && Object.getPrototypeOf(value) === Object.prototype
    && Object.keys(value).every(key=>keys.includes(key));
}
export function parseSheet(value: unknown): Sheet {
  const sheet = value as Sheet;
  if (!hasOnly(sheet, ['version','orientation','transparent','marks']) || sheet.version !== 1 || (sheet.orientation !== undefined && sheet.orientation !== 'portrait') || typeof sheet.transparent !== 'boolean' || !Array.isArray(sheet.marks) || sheet.marks.length > maxMarks)
    throw Error('This drawing needs a smaller page.');
  const size = sheetSize(sheet);
  let points = 0;
  for (const mark of sheet.marks) {
    if (!hasOnly(mark, ['tool','color','size','points','stamp']) || !tools.includes(mark.tool) || typeof mark.color !== 'string' || !colors.test(mark.color)
      || !bounded(mark.size, 1, 100) || !Array.isArray(mark.points) || !mark.points.length
      || mark.points.length > (freehand(mark.tool) ? maxPointsPerMark : 2)
      || (mark.tool !== 'stamp' && mark.stamp !== undefined)
      || (mark.tool === 'stamp' && !['blue', 'gold', 'mint'].includes(mark.stamp ?? '')))
      throw Error('This mark could not be opened.');
    points += mark.points.length;
    if (points > maxPoints) throw Error('Your drawing has lots of detail and is safe. Save it, or Undo a mark to make room.');
    for (const p of mark.points) if (!hasOnly(p, ['x','y','p']) || !bounded(p.x, 0, size.width) || !bounded(p.y, 0, size.height) || (p.p !== undefined && !bounded(p.p, 0, 1)))
      throw Error('This point is outside the drawing.');
  }
  if (new TextEncoder().encode(JSON.stringify(sheet)).length > maxSheetBytes)
    throw Error('Your drawing has lots of detail and is safe. Save it, or Undo a mark to make room.');
  return sheet;
}

/** Reopening editable marks restores their original order. Prefix lengths let a
 * child undo retained marks without duplicating point arrays or every mark list. */
export class PaperHistory {
  private readonly original: Sheet;
  private steps: (Sheet | number)[];
  private cursor: number;
  private current: Sheet;
  constructor(sheet: Sheet = {version:1, transparent:true, marks:[]}) {
    this.original = this.current = parseSheet(sheet);
    this.cursor = sheet.marks.length;
    this.steps = Array.from({length:this.cursor}, (_, index) => index);
    this.steps.push(this.original);
  }
  get sheet() { return this.current; }
  get canUndo() { return this.cursor > 0; }
  get canRedo() { return this.cursor + 1 < this.steps.length; }
  apply(sheet: Sheet) {
    parseSheet(sheet);
    this.steps.splice(this.cursor + 1);
    this.steps.push(sheet);
    if (this.steps.length > 48) this.steps.shift();
    this.cursor = this.steps.length - 1;
    this.current = sheet;
  }
  private move(index: number) {
    const selected = this.steps[index];
    this.cursor = index;
    this.current = typeof selected === 'number'
      ? {...this.original, marks:this.original.marks.slice(0,selected)}
      : selected;
  }
  undo() { if (this.canUndo) this.move(this.cursor-1); }
  redo() { if (this.canRedo) this.move(this.cursor+1); }
}

export { pointerPoint } from './pointer-input';

const stamps = new Map<Stamp, HTMLImageElement>();
let loading: Promise<void> | undefined;
export function prepareStamps(): Promise<void> {
  if (!loading) loading = Promise.all((['blue', 'gold', 'mint'] as const).map(async id => {
    if (stamps.has(id)) return;
    const image = new Image();
    image.src = './jems-art/gem_' + id + '.webp';
    await image.decode();
    stamps.set(id, image);
  })).then(() => {}).catch(error => { loading = undefined; throw error; });
  return loading;
}

function box(mark: Mark) {
  const a = mark.points[0], b = mark.points.at(-1)!;
  if (Math.hypot(b.x - a.x, b.y - a.y) < 2) {
    const radius = Math.max(12, mark.size * 2);
    return { left: a.x - radius, right: a.x + radius, top: a.y - radius, bottom: a.y + radius };
  }
  return { left: Math.min(a.x,b.x), right: Math.max(a.x,b.x), top: Math.min(a.y,b.y), bottom: Math.max(a.y,b.y) };
}
export function markBounds(mark: Mark) {
  if (!freehand(mark.tool)) return box(mark);
  const pad = mark.size / 2;
  let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity;
  for (const p of mark.points) { left = Math.min(left,p.x); top = Math.min(top,p.y); right = Math.max(right,p.x); bottom = Math.max(bottom,p.y); }
  return { left: left-pad, right: right+pad, top: top-pad, bottom: bottom+pad };
}
export function hitMark(sheet: Sheet, p: Point): number {
  for (let i = sheet.marks.length - 1; i >= 0; i--) {
    const mark = sheet.marks[i];
    if (mark.tool === 'fill' || mark.tool === 'eraser') continue;
    const b = markBounds(mark);
    if (p.x >= b.left-5 && p.x <= b.right+5 && p.y >= b.top-5 && p.y <= b.bottom+5) return i;
  }
  return -1;
}
export function transformMark(mark: Mark, dx: number, dy: number, scale = 1, sheet?: Sheet): Mark {
  const {width,height} = sheetSize(sheet);
  const b = markBounds(mark), cx = (b.left+b.right)/2, cy = (b.top+b.bottom)/2;
  scale = clamp(scale, 0.1, Math.min(8, width/Math.max(1,b.right-b.left), height/Math.max(1,b.bottom-b.top)));
  const projected = mark.points.map(p => ({ ...p, x: cx + (p.x-cx)*scale, y: cy + (p.y-cy)*scale }));
  const xs = projected.map(p => p.x), ys = projected.map(p => p.y);
  dx = clamp(dx, -Math.min(...xs), width-Math.max(...xs));
  dy = clamp(dy, -Math.min(...ys), height-Math.max(...ys));
  return { ...mark, size: clamp(mark.size*scale, 1, 100), points: projected.map(p => ({...p,
    x: Math.round(clamp(p.x+dx,0,width)*4)/4, y: Math.round(clamp(p.y+dy,0,height)*4)/4 })) };
}

/** A Fill tap on its current color is not an edit and consumes no history. */
export function fillWouldChange(ctx: CanvasRenderingContext2D, point: Point, color: string): boolean {
  const pixel=ctx.getImageData(clamp(Math.floor(point.x),0,ctx.canvas.width-1),clamp(Math.floor(point.y),0,ctx.canvas.height-1),1,1).data;
  return pixel[3]!==255 || pixel[0]!==parseInt(color.slice(1,3),16) || pixel[1]!==parseInt(color.slice(3,5),16) || pixel[2]!==parseInt(color.slice(5,7),16);
}

interface FillRegion {
  width:number; height:number; paint:number; mask:Uint8Array; boundary:Set<number>; layer:HTMLCanvasElement;
}
const fillRegions=new WeakMap<CanvasRenderingContext2D,FillRegion>();

function flood(ctx: CanvasRenderingContext2D, point: Point, color: string, useCache=false) {
  const w=ctx.canvas.width,h=ctx.canvas.height;
  const seed=clamp(Math.floor(point.y),0,h-1)*w+clamp(Math.floor(point.x),0,w-1);
  const rgba=new Uint8Array([parseInt(color.slice(1,3),16),parseInt(color.slice(3,5),16),parseInt(color.slice(5,7),16),255]);
  const paint=new Uint32Array(rgba.buffer)[0],cached=useCache?fillRegions.get(ctx):undefined;
  // Recoloring the same closed area should not replay a flood for every tap.
  // A replacement can merge with neighboring pixels of that replacement color:
  // boundary membership forces a fresh flood on the following operation then.
  if(cached && cached.width===w && cached.height===h && cached.mask[seed] && !cached.boundary.has(cached.paint)){
    if(cached.paint===paint)return;
    const patch=cached.layer.getContext('2d')!;
    patch.globalCompositeOperation='source-in';patch.fillStyle=color;patch.fillRect(0,0,w,h);
    ctx.save();ctx.resetTransform();ctx.globalAlpha=1;ctx.globalCompositeOperation='source-over';ctx.drawImage(cached.layer,0,0);ctx.restore();
    cached.paint=paint;return;
  }
  const image=ctx.getImageData(0,0,w,h),pixels=new Uint32Array(image.data.buffer),target=pixels[seed];
  if(paint===target)return;
  const stack=new Uint32Array(pixels.length),mask=new Uint8Array(pixels.length),boundary=new Set<number>();
  let end=0;
  const visit=(pos:number)=>{
    if(mask[pos])return;
    if(pixels[pos]===target){mask[pos]=1;pixels[pos]=paint;stack[end++]=pos;}
    else boundary.add(pixels[pos]);
  };
  visit(seed);
  while(end){
    const pos=stack[--end],x=pos%w;
    if(x>0)visit(pos-1);if(x<w-1)visit(pos+1);if(pos>=w)visit(pos-w);if(pos<pixels.length-w)visit(pos+w);
  }
  ctx.putImageData(image,0,0);
  if(!useCache){fillRegions.delete(ctx);return;}
  const layer=document.createElement('canvas');layer.width=w;layer.height=h;
  const patch=layer.getContext('2d')!,region=patch.createImageData(w,h),regionPixels=new Uint32Array(region.data.buffer);
  for(let index=0;index<mask.length;index++)if(mask[index])regionPixels[index]=paint;
  patch.putImageData(region,0,0);
  fillRegions.set(ctx,{width:w,height:h,paint,mask,boundary,layer});
}

function inkWidth(mark: Mark, p: Point) {
  const factor = mark.tool === 'pencil' ? 0.38 : mark.tool === 'brush' ? 1.35 : 1;
  return Math.max(1,mark.size * factor * (p.p === undefined ? 1 : 0.34 + p.p));
}
function drawStroke(ctx: CanvasRenderingContext2D, mark: Mark) {
  const pts = mark.points;
  ctx.lineCap = mark.tool === 'marker' ? 'square' : 'round';
  ctx.lineJoin = 'round';
  const dot = (p: Point, r: number) => { ctx.beginPath(); ctx.arc(p.x,p.y,r,0,2*Math.PI); ctx.fill(); };
  if (mark.tool === 'marker') ctx.globalAlpha = 0.58;
  if (mark.tool === 'crayon') ctx.globalAlpha = 0.80;
  const uniform = pts.every(p=>p.p===pts[0].p);
  if (pts.length === 1) dot(pts[0],inkWidth(mark,pts[0])/2);
  else if (uniform) {
    ctx.lineWidth = inkWidth(mark,pts[0]);
    ctx.beginPath(); ctx.moveTo(pts[0].x,pts[0].y);
    for (let i=1;i<pts.length;i++) ctx.lineTo(pts[i].x,pts[i].y);
    ctx.stroke();
  } else {
    for (let i=1;i<pts.length;i++) {
      ctx.lineWidth = (inkWidth(mark,pts[i-1])+inkWidth(mark,pts[i]))/2;
      ctx.beginPath(); ctx.moveTo(pts[i-1].x,pts[i-1].y); ctx.lineTo(pts[i].x,pts[i].y); ctx.stroke();
    }
  }
  if (mark.tool === 'crayon') {
    // Stable flecks follow the hand-drawn path. Reopening never randomizes a mark.
    ctx.globalAlpha = 0.3;
    for (let i=0;i<pts.length;i++) {
      const p=pts[i], offset=inkWidth(mark,p)*0.52;
      dot({x:p.x+Math.cos(i*7.3)*offset,y:p.y+Math.sin(i*7.3)*offset},Math.max(0.6,offset*0.15));
    }
  }
}

export function renderMark(ctx: CanvasRenderingContext2D, mark: Mark, transparent = true, cacheFill = false) {
  if (mark.tool === 'fill') { flood(ctx, mark.points[0], mark.color, cacheFill); return; }
  fillRegions.delete(ctx);
  ctx.save();
  try {
    ctx.fillStyle = ctx.strokeStyle = mark.color;
    if (mark.tool === 'eraser') {
      if (transparent) ctx.globalCompositeOperation = 'destination-out';
      else ctx.fillStyle = ctx.strokeStyle = '#ffffff';
    }
    if (freehand(mark.tool)) { drawStroke(ctx,mark); return; }
    const a = mark.points[0], b = mark.points.at(-1)!, bounds = box(mark);
    const w = bounds.right-bounds.left, h = bounds.bottom-bounds.top;
    const cx = bounds.left+w/2, cy = bounds.top+h/2;
    ctx.lineCap = 'round'; ctx.lineJoin = 'round'; ctx.lineWidth = mark.size;
    ctx.beginPath();
    switch (mark.tool) {
      case 'line': ctx.moveTo(a.x,a.y); ctx.lineTo(b.x,b.y); break;
      case 'circle': ctx.ellipse(cx,cy,w/2,h/2,0,0,Math.PI*2); break;
      case 'rectangle': ctx.rect(bounds.left,bounds.top,w,h); break;
      case 'triangle': ctx.moveTo(cx,bounds.top); ctx.lineTo(bounds.right,bounds.bottom); ctx.lineTo(bounds.left,bounds.bottom); ctx.closePath(); break;
      case 'star':
        for (let i=0;i<10;i++) {
          const angle = -Math.PI/2+i*Math.PI/5, scale = i%2 ? 0.43 : 1;
          const x = cx+Math.cos(angle)*w/2*scale, y = cy+Math.sin(angle)*h/2*scale;
          if (i===0) ctx.moveTo(x,y); else ctx.lineTo(x,y);
        }
        ctx.closePath(); break;
      case 'stamp': {
        const stamp = mark.stamp && stamps.get(mark.stamp);
        if (!stamp) throw Error('Open the gem stamps before using this page.');
        const scale = Math.min(w/stamp.naturalWidth, h/stamp.naturalHeight);
        const sw = stamp.naturalWidth*scale, sh = stamp.naturalHeight*scale;
        ctx.drawImage(stamp,cx-sw/2,cy-sh/2,sw,sh); return;
      }
    }
    ctx.stroke();
  } finally { ctx.restore(); }
}
export type PaperRenderMode = 'per-mark' | 'whole-page';

export function renderPaper(ctx: CanvasRenderingContext2D, sheet: Sheet, mode: PaperRenderMode = 'whole-page') {
  fillRegions.delete(ctx);
  const {width,height} = sheetSize(sheet);
  ctx.clearRect(0,0,width,height);
  if (!sheet.transparent) { ctx.fillStyle = '#ffffff'; ctx.fillRect(0,0,width,height); }
  // While drawing, the editor presents its backing canvas between marks.
  // Some accelerated rasterizers draw different edge samples if several
  // strokes are submitted together. A one-pixel copy marks the same boundary.
  let presentation:CanvasRenderingContext2D | null=null;
  if (mode==='per-mark' && sheet.marks.length) {
    const sample=document.createElement('canvas');
    sample.width=sample.height=1;
    presentation=sample.getContext('2d');
    if (!presentation) throw Error('The drawing surface could not open.');
  }
  for (const mark of sheet.marks) {
    if (presentation) {
      presentation.clearRect(0,0,1,1);
      presentation.drawImage(ctx.canvas,0,0,1,1,0,0,1,1);
    }
    renderMark(ctx,mark,sheet.transparent,true);
  }
}
