import type {DrawingPiece, Region} from './model';

export interface OutlinePoint {x:number;y:number}
export type ChildPartKind = 'arm'|'leg'|'wing';
export const MAX_PART_OUTLINE_POINTS = 128;
export const MAX_CHILD_PARTS = 8;
const clamp=(n:number,low:number,high:number)=>Math.max(low,Math.min(high,n));

export function outlineArea(points:readonly OutlinePoint[]) {
  return Math.abs(points.reduce((sum,p,index)=>{
    const next=points[(index+1)%points.length];return sum+p.x*next.y-next.x*p.y;
  },0))/2;
}

/** Polygon coordinates are fractions of the immutable source, never screen pixels. */
export function validatePartOutline(value:unknown,region?:Region):OutlinePoint[] {
  if(!Array.isArray(value)||value.length<3||value.length>MAX_PART_OUTLINE_POINTS ||
    value.some(p=>!p||typeof p!=='object'||Object.keys(p).some(key=>key!=='x'&&key!=='y')||
      typeof p.x!=='number'||!Number.isFinite(p.x)||typeof p.y!=='number'||!Number.isFinite(p.y)||
      p.x<0||p.x>1||p.y<0||p.y>1||region&&
      (p.x<region.x-1e-9||p.y<region.y-1e-9||p.x>region.x+region.w+1e-9||p.y>region.y+region.h+1e-9)))
    throw Error('Circle a part of your drawing.');
  const points=value.map(p=>({x:p.x,y:p.y}));
  if(outlineArea(points)<.00001)throw Error('Make the circle a little wider.');
  return points;
}

/** Even/odd fill, shared by the saved layer and on-screen hit testing. */
export function insideOutline(point:OutlinePoint,points:readonly OutlinePoint[]) {
  let inside=false;
  for(let i=0,j=points.length-1;i<points.length;j=i++){
    const a=points[i],b=points[j];
    if((a.y>point.y)!==(b.y>point.y)&&point.x<(b.x-a.x)*(point.y-a.y)/(b.y-a.y)+a.x)inside=!inside;
  }
  return inside;
}

/** Scanline rasterization tests each pixel center with the same even/odd rule.
 * Work is bounded by rows × edges plus filled pixels, rather than every pixel
 * testing all 128 edges on each tablet preview. */
export function outlineMask(points:readonly OutlinePoint[],width:number,height:number,
  region:{x:number;y:number;w:number;h:number}={x:0,y:0,w:1,h:1}):Uint8Array {
  const mask=new Uint8Array(width*height);
  for(let y=0;y<height;y++){
    const at=region.y+(y+.5)/height*region.h,crossings:number[]=[];
    for(let i=0,j=points.length-1;i<points.length;j=i++){
      const a=points[i],b=points[j];
      if((a.y>at)!==(b.y>at))crossings.push((a.x+(at-a.y)*(b.x-a.x)/(b.y-a.y)-region.x)/region.w*width);
    }
    crossings.sort((a,b)=>a-b);
    for(let i=0;i+1<crossings.length;i+=2){
      const start=clamp(Math.ceil(crossings[i]-.5),0,width),end=clamp(Math.ceil(crossings[i+1]-.5),0,width);
      if(end>start)mask.fill(1,y*width+start,y*width+end);
    }
  }
  return mask;
}

export function pieceContains(piece:DrawingPiece,point:OutlinePoint) {
  const r=piece.region;
  if(point.x<r.x||point.x>r.x+r.w||point.y<r.y||point.y>r.y+r.h)return false;
  if(piece.outline)return insideOutline(point,piece.outline);
  return r.shape!=='ellipse'||Math.pow((point.x-r.x-r.w/2)/(r.w/2),2)+Math.pow((point.y-r.y-r.h/2)/(r.h/2),2)<=1;
}

export function rectangleOutline(a:OutlinePoint,b:OutlinePoint):OutlinePoint[] {
  const x=Math.min(a.x,b.x),y=Math.min(a.y,b.y),right=Math.max(a.x,b.x),bottom=Math.max(a.y,b.y);
  return [{x,y},{x:right,y},{x:right,y:bottom},{x,y:bottom}];
}

/** Bounded resampling preserves the closing boundary while ignoring stationary touch jitter. */
export function simplifyOutline(input:readonly OutlinePoint[]):OutlinePoint[] {
  const distinct=input.filter((point,index)=>index===0||Math.hypot(point.x-input[index-1].x,point.y-input[index-1].y)>.001);
  if(distinct.length<=MAX_PART_OUTLINE_POINTS)return distinct.map(point=>({...point}));
  return Array.from({length:MAX_PART_OUTLINE_POINTS},(_,index)=>({...distinct[Math.round(index*(distinct.length-1)/(MAX_PART_OUTLINE_POINTS-1))]}));
}

export interface PixelSource {width:number;height:number;data:Uint8ClampedArray}

/** Only new region selection uses this bounded raster. No original pixels are rewritten. */
export function selectChildPart(image:PixelSource,input:readonly OutlinePoint[],kind:ChildPartKind,
  pieces:readonly DrawingPiece[],id:string):DrawingPiece {
  if(pieces.length-1>=MAX_CHILD_PARTS)throw Error('Eight parts can move together. Change one of these parts, or save this version first.');
  const outline=validatePartOutline(simplifyOutline(input)),w=image.width,h=image.height;
  if(!Number.isInteger(w)||!Number.isInteger(h)||w<1||h<1||w>4096||h>4096||image.data.length!==w*h*4)throw Error('Open your drawing again to choose a part.');
  const minX=Math.max(0,Math.floor(Math.min(...outline.map(p=>p.x))*w));
  const minY=Math.max(0,Math.floor(Math.min(...outline.map(p=>p.y))*h));
  const right=Math.min(w,Math.ceil(Math.max(...outline.map(p=>p.x))*w));
  const bottom=Math.min(h,Math.ceil(Math.max(...outline.map(p=>p.y))*h));
  const region:Region={x:minX/w,y:minY/h,w:(right-minX)/w,h:(bottom-minY)/h,shape:'rect'};
  if(region.w<.025||region.h<.025)throw Error('Circle a slightly bigger part.');
  const selected=outlineMask(outline,w,h),occupied=new Uint8Array(w*h);
  let total=0,count=0,remainingX=0,remainingY=0,remaining=0,overlap=0;
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){
    const index=y*w+x;if(image.data[index*4+3]<8){selected[index]=0;continue;}
    const at={x:(x+.5)/w,y:(y+.5)/h};total++;
    if(pieces.slice(1).some(piece=>pieceContains(piece,at))){if(selected[index])overlap++;occupied[index]=1;selected[index]=0;continue;}
    if(selected[index]){count++;}
    else{remainingX+=at.x;remainingY+=at.y;remaining++;}
  }
  if(count<4)throw Error('Circle some of your drawing. That spot is empty or already moves.');
  if(overlap)throw Error('That circle crosses a moving part. Circle a separate part, or remove the old part first.');
  if(!remaining||count/total>.9)throw Error('Choose just an arm, leg or wing. Leave a middle for it to join.');
  let contactX=0,contactY=0,contacts=0;
  for(let y=minY;y<bottom;y++)for(let x=minX;x<right;x++){
    const index=y*w+x;if(!selected[index])continue;
    for(const [dx,dy] of [[-1,0],[1,0],[0,-1],[0,1]]){
      const xx=x+dx,yy=y+dy;if(xx<0||yy<0||xx>=w||yy>=h)continue;
      const other=yy*w+xx;
      if(!selected[other]&&!occupied[other]&&image.data[other*4+3]>=8){contactX+=(x+.5)/w;contactY+=(y+.5)/h;contacts++;break;}
    }
  }
  let hinge:OutlinePoint;
  if(contacts){hinge={x:contactX/contacts,y:contactY/contacts};}
  else{
    const center={x:remainingX/remaining,y:remainingY/remaining};
    hinge=outline.reduce((nearest,point)=>Math.hypot(point.x-center.x,point.y-center.y)<Math.hypot(nearest.x-center.x,nearest.y-center.y)?point:nearest,outline[0]);
  }
  const label=kind==='arm'?'Arm':kind==='leg'?'Leg':'Wing';
  let number=1;while(pieces.some(piece=>piece.name===label+' '+number))number++;
  return {id,name:label+' '+number,role:kind==='wing'?'wing':'limb',physical:true,parentId:pieces[0].id,
    region,outline,pivot:{x:clamp((hinge.x-region.x)/region.w,0,1),y:clamp((hinge.y-region.y)/region.h,0,1)}};
}

/** Legacy advanced move/resize keeps new polygon masks attached to their part. */
export function movePieceOutline(piece:DrawingPiece,before:Region) {
  if(!piece.outline)return;
  const after=piece.region;
  piece.outline=piece.outline.map(point=>({x:clamp(after.x+(point.x-before.x)/before.w*after.w,0,1),
    y:clamp(after.y+(point.y-before.y)/before.h*after.h,0,1)}));
}
