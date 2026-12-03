import {test} from 'node:test';import assert from 'node:assert/strict';
import {captureGeneratedRecovery,validateGeneratedRecovery,importGeneratedRecovery} from '../server/storage/generated-recovery';
import {compileArtFixture,pixelGame} from './generated-art-fixtures';
import type {PipelineState} from '../server/pipeline/types';
function state():PipelineState{return {version:1,jobs:[],revisions:[{id:'original',familyId:'family-one',projectId:'project-one',parentId:null,game:compileArtFixture(pixelGame())}],active:{'project-one':'original'},ledgers:{'family-one':{allowance:100,used:3,reserved:2,paidEnabled:false,month:'2026-11'}},audit:[]};}
test('generated recovery contains original raster/source/compiled code and imports without source refs or spending changes',()=>{const original=state(),snapshot=captureGeneratedRecovery(original,'family-one'),game=snapshot.revisions[0].game as any;assert.ok(game.assets.assets[0].data);const destination=state();destination.revisions=[];destination.active={};const accounting=JSON.stringify(destination.ledgers);assert.deepEqual(importGeneratedRecovery(destination,snapshot,'family-one'),{added:1,opened:1,retained:0});assert.deepEqual(destination.revisions,snapshot.revisions);assert.equal(JSON.stringify(destination.ledgers),accounting);assert.deepEqual(importGeneratedRecovery(destination,snapshot,'family-one'),{added:0,opened:0,retained:1});});
test('corrupt original artwork and compiled/source provenance prevent recovery',()=>{const snapshot=captureGeneratedRecovery(state(),'family-one');for(const mutate of [(g:any)=>g.assets.assets[0].data='',(g:any)=>g.compiled.sourceHash='a'.repeat(64),(g:any)=>g.compiled.code+='x',(g:any)=>g.assets.assets[0].provenance.sourceId='changed']){const broken=structuredClone(snapshot);mutate(broken.revisions[0].game);assert.throws(()=>validateGeneratedRecovery(broken,'family-one'));}});
test('family and Adult archives stay separate and meaningful current content never silently overwrites',()=>{const original=state();original.revisions.push({...original.revisions[0],id:'adult-only',projectId:'adult-project',adultPilotProfileId:'adult:private'});original.active['adult-project']='adult-only';const family=captureGeneratedRecovery(original,'family-one'),adult=captureGeneratedRecovery(original,'family-one','adult:private');assert.deepEqual(family.revisions.map(r=>r.id),['original']);assert.deepEqual(adult.revisions.map(r=>r.id),['adult-only']);assert.throws(()=>validateGeneratedRecovery(adult,'family-one'));assert.throws(()=>validateGeneratedRecovery(family,'family-two'));const current=state();current.revisions.push({...current.revisions[0],id:'newer',parentId:'original'});current.active['project-one']='newer';importGeneratedRecovery(current,family,'family-one');assert.equal(current.active['project-one'],'newer');current.revisions[0].name='Conflicting authored original';assert.throws(()=>importGeneratedRecovery(current,family,'family-one'),/IMMUTABLE_CONFLICT/);});

import {mapGeneratedRecovery} from '../server/storage/generated-recovery';
import {JobService} from '../server/pipeline/service';
import {MemoryRepository} from '../server/pipeline/repository';
import {protectedArt} from '../server/beta/game-art-preview';

const maker='0261d24b-1ebe-4108-8583-656507fb9137',sibling='0261d24b-1ebe-4108-8583-656507fb9138';
function artworkState(owner:string,audience?:string){
 const s=state(),source=pixelGame();
 const original={...source,assets:undefined,artRoles:['player'] as ['player'],source:source.source.replace('twoColors','slot_player')};
 const game=compileArtFixture(original);game.compiled!.tests.artSlots=true;
 s.revisions=[{id:'original',familyId:'family-one',projectId:'p1',parentId:null,game,artRoles:['player'],artOwner:owner,artRequestId:'first-build',
   ...(audience?{adultPilotProfileId:audience}:{})}];
 s.revisions.push({...s.revisions[0],id:'later-edition',parentId:'original',artRequestId:'second-build'});
 s.active={p1:'original'};return s;
}
test('restore keeps the selected original edition and enforces the learner on reopen and Keep',async()=>{
 const s=artworkState(maker),before=captureGeneratedRecovery(s,'family-one'),repo=new MemoryRepository();
 await repo.transaction(current=>{importGeneratedRecovery(current,before,'family-one');current.betaArtAccess={enabled:true,owner:maker};return true;});
 const service=new JobService(repo,{kind:'local-rule',available:false,generate:async()=>{throw Error('unused');}},{test:async()=>{}});
 const session={subject:'test-device',familyId:'family-one',role:'designer' as const,expiresAt:Date.now()+30000};
 const list=await service.list(session);assert.deepEqual(list.map(g=>g.id),['original']);
 assert.deepEqual(protectedArt(list[0],maker,'test-nonce'),protectedArt(s.revisions[0],maker,'test-nonce'));
 await service.keep(session,'later-edition');assert.equal((await service.list(session))[0].artRequestId,'second-build');
 await service.undo(session,'later-edition');assert.equal((await service.list(session))[0].artRequestId,'first-build');
 await repo.transaction(current=>{current.betaArtAccess={enabled:true,owner:sibling};return true;});
 await assert.rejects(service.keep(session,'original'),/FORBIDDEN/);assert.deepEqual(await service.list(session),[]);
 await assert.rejects(service.revision(session,'original'),/FORBIDDEN/);
 const mismatched=structuredClone(before);mismatched.revisions[0].artRoles=['vehicle'];assert.throws(()=>validateGeneratedRecovery(mismatched,'family-one'));
 const unattested=structuredClone(before);(unattested.revisions[0].game as any).compiled.tests.artSlots=false;assert.throws(()=>validateGeneratedRecovery(unattested,'family-one'));
});
test('a reviewed Adult mapping preserves role bindings, receipts and sources under its exact target owner',()=>{
 const originalAudience='adult:'+maker,target='adult:'+sibling,source=artworkState(originalAudience,originalAudience);
 const snapshot=captureGeneratedRecovery(source,'family-one',originalAudience);
 assert.throws(()=>importGeneratedRecovery(state(),snapshot,'family-one',target));
 const result=mapGeneratedRecovery(snapshot,'family-one',originalAudience,target,'https://approved.example');
 const recovered=result.snapshot.revisions.find(r=>r.id===result.snapshot.active[result.projectMap.p1])!;
 assert.equal(recovered.id,result.revisionMap.original);assert.equal(recovered.recoveryProvenance?.playbackOnly,true);
 assert.deepEqual(recovered.game,source.revisions[0].game);assert.deepEqual(recovered.artRoles,['player']);
 assert.equal(recovered.artRequestId,'first-build');assert.equal(recovered.artOwner,target);
 assert.throws(()=>protectedArt(recovered,originalAudience));assert.equal(protectedArt(recovered,target)?.requestId,'first-build');
 assert.equal(snapshot.revisions[0].artOwner,originalAudience);
 const alien=structuredClone(snapshot);alien.revisions[0].artOwner=target;
 assert.throws(()=>mapGeneratedRecovery(alien,'family-one',originalAudience,target,'https://approved.example'));
});
