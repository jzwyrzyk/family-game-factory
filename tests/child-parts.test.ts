import assert from 'node:assert/strict';
import {test} from 'node:test';
import {validateAssembly,type DrawingAssembly} from '../src/drawing/model';
import {insideOutline,outlineMask,selectChildPart,validatePartOutline,movePieceOutline,rectangleOutline,type OutlinePoint} from '../src/drawing/part-selection';
import {createDrawingPlayground} from '../src/drawing/playground';

const star=Array.from({length:10},(_,index)=>{const angle=-Math.PI/2+index*Math.PI/5,radius=index%2?.20:.46;return {x:.5+Math.cos(angle)*radius,y:.5+Math.sin(angle)*radius};});
const width=200,height=200,data=new Uint8ClampedArray(width*height*4);
for(let y=0;y<height;y++)for(let x=0;x<width;x++)if(insideOutline({x:(x+.5)/width,y:(y+.5)/height},star))data.set([240,180,50,255],(y*width+x)*4);
const original=data.slice();
const base=():DrawingAssembly=>({schemaVersion:1,sourceId:'star',sourceSha256:'a'.repeat(64),kind:'character',cutoutMode:'selected-parts',revision:1,notes:'',
  pieces:[{id:'body',name:'Star',role:'body',physical:true,parentId:null,region:{x:0,y:0,w:1,h:1,shape:'rect'}}]});
const left=rectangleOutline({x:.02,y:.28},{x:.40,y:.53});
const right=rectangleOutline({x:.60,y:.28},{x:.98,y:.53});

test('connected star points become two separately hinged arms without modifying source pixels',()=>{
  const assembly=base(),image={width,height,data};
  const a=selectChildPart(image,left,'arm',assembly.pieces,'left');assembly.pieces.push(a);
  const b=selectChildPart(image,right,'arm',assembly.pieces,'right');assembly.pieces.push(b);
  assert.equal(a.role,'limb');assert.equal(b.parentId,'body');
  assert.ok(a.pivot!.x>.85,'left arm bends near the body');
  assert.ok(b.pivot!.x<.15,'right arm bends near the body');
  assert.deepEqual(data,original,'part selection reads, never paints, original bytes');
  const checked=validateAssembly(assembly);assert.deepEqual(checked,assembly);
  checked.pieces[1].outline![0].x=0;assert.notEqual(checked.pieces[1].outline![0].x,assembly.pieces[1].outline![0].x);
  const world=createDrawingPlayground(assembly,1);
  try{
    const angles:number[]=[];
    for(let i=0;i<100;i++){world.step(1/60,{go:true});const s=world.snapshot();angles.push(s.parts[1].angle-s.parts[0].angle);}
    assert.ok(Math.max(...angles)-Math.min(...angles)>.2,'real hinge moves arm relative to body');
    assert.equal(world.snapshot().joints.length,2);
  }finally{world.dispose();}
});

test('empty, almost-all, tiny and duplicate region selections leave original design intact',()=>{
  const assembly=base(),image={width,height,data};
  assert.throws(()=>selectChildPart(image,rectangleOutline({x:0,y:0},{x:.1,y:.1}),'arm',assembly.pieces,'empty'),/empty/);
  assert.throws(()=>selectChildPart(image,rectangleOutline({x:0,y:0},{x:1,y:1}),'arm',assembly.pieces,'all'),/Leave a middle/);
  assert.throws(()=>selectChildPart(image,rectangleOutline({x:.1,y:.1},{x:.101,y:.9}),'arm',assembly.pieces,'tiny'),/bigger/);
  assembly.pieces.push(selectChildPart(image,left,'arm',assembly.pieces,'left'));
  assert.throws(()=>selectChildPart(image,left,'arm',assembly.pieces,'again'),/already moves/);
  assert.throws(()=>selectChildPart(image,rectangleOutline({x:.2,y:.3},{x:.65,y:.6}),'arm',assembly.pieces,'overlap'),/crosses a moving part/);
  assert.equal(assembly.pieces.length,2);assert.deepEqual(data,original);
});

test('removing an earlier arm leaves unique plain-language part names',()=>{
  const assembly=base(),image={width,height,data};
  assembly.pieces.push(selectChildPart(image,left,'arm',assembly.pieces,'left'));
  assembly.pieces.push(selectChildPart(image,right,'arm',assembly.pieces,'right'));
  assembly.pieces.splice(1,1);
  const replacement=selectChildPart(image,left,'arm',assembly.pieces,'replacement');
  assert.equal(replacement.name,'Arm 1');assert.equal(assembly.pieces[1].name,'Arm 2');
});

test('untrusted outline data is bounded and source-relative on every assembly read',()=>{
  const assembly=base();assembly.pieces.push(selectChildPart({width,height,data},left,'arm',assembly.pieces,'arm'));
  for(const bad of [[],[{x:0,y:0},{x:1,y:1}],Array(129).fill({x:.1,y:.1}),[{x:0,y:0},{x:1,y:0},{x:NaN,y:1}],
    [{x:0,y:0},{x:1,y:0},{x:1,y:1,secret:'extra'}]]){
    const input=structuredClone(assembly);input.pieces[1].outline=bad as OutlinePoint[];
    assert.throws(()=>validateAssembly(input));
  }
  assert.throws(()=>validatePartOutline([{x:.1,y:.1},{x:.2,y:.2},{x:.3,y:.3}]),/wider/);
  const outside=structuredClone(assembly);outside.pieces[1].outline![0].x=.9;assert.throws(()=>validateAssembly(outside));
  assert.deepEqual(validateAssembly(base()),base(),'legacy designs need no polygon property');
});

test('advanced move and resize keep circled outlines attached and validator-safe',()=>{
  const assembly=base();const piece=selectChildPart({width,height,data},left,'arm',assembly.pieces,'arm'),before={...piece.region};
  const originalOutline=structuredClone(piece.outline!);
  piece.region={...before,x:before.x+.1,w:before.w*.7};movePieceOutline(piece,before);
  assert.equal(piece.outline![0].x,piece.region.x+(originalOutline[0].x-before.x)/before.w*piece.region.w);
  assembly.pieces.push(piece);assert.doesNotThrow(()=>validateAssembly(assembly));
});

test('fast polygon scanlines retain exactly the point-in-outline pixel-center rule',()=>{
  for(const points of [star,left,right,[{x:.02,y:.05},{x:.8,y:.22},{x:.11,y:.89},{x:.48,y:.39}]]){
    for(const region of [{x:0,y:0,w:1,h:1},{x:.1,y:.3,w:.7,h:.4}]){
      const w=83,h=71,mask=outlineMask(points,w,h,region);
      for(let y=0;y<h;y++)for(let x=0;x<w;x++)assert.equal(Boolean(mask[y*w+x]),insideOutline({x:region.x+(x+.5)/w*region.w,y:region.y+(y+.5)/h*region.h},points));
    }
  }
});
