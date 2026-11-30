import test from 'node:test';
import assert from 'node:assert/strict';
import {backupArtFixture,IndependentSink,SeparateErasureJournal} from './artwork-recovery-fixture';
import {artFixture} from './artwork-copy-fixture';
import {artworkRecoverySchedule,runScheduledArtworkRecovery} from '../server/beta/artwork-recovery';
import {storageConsent} from '../server/beta/continuity';
import {fixtureKey} from './beta-fixture';
import {exportIndependentArtwork,artworkQuarantinePath} from '../server/storage/artwork-recovery';

test('independent scheduling is default-off, requires a separate bucket and does not initialize a provider while disabled',async()=>{
 const x=await backupArtFixture(),schedule=artworkRecoverySchedule(undefined,'live-private');let touched=0;
 assert.equal(schedule.enabled,false);assert.throws(()=>artworkRecoverySchedule({enabled:true,bucket:'live-private'},'live-private'),/CONFIGURATION/);assert.throws(()=>artworkRecoverySchedule({enabled:true,bucket:'separate-private',intervalMs:1},'live-private'),/CONFIGURATION/);
 const result=await runScheduledArtworkRecovery(x.d,x.a.id,schedule,{forFamily:()=>{touched++;throw Error('SHOULD_NOT_RUN');},journal:{current:async()=>{touched++;throw Error('SHOULD_NOT_RUN');},initialize:async()=>{touched++;throw Error('SHOULD_NOT_RUN');}}});assert.equal(result.copied,0);assert.equal(touched,0);
});
test('one scheduled point captures current exact branches, skips unchanged heads and respects its interval',async()=>{
 const x=await backupArtFixture(),first=await x.begin();await x.finish(first);const sink=new IndependentSink(),journal=new SeparateErasureJournal(),backend={forFamily:()=>sink,journal},schedule=artworkRecoverySchedule({enabled:true,bucket:'independent-private',intervalMs:300000},'live-private'),now=Date.now();
 assert.equal((await runScheduledArtworkRecovery(x.d,x.a.id,schedule,backend,now)).copied,1);assert.equal(sink.points.size,1);assert.equal((await runScheduledArtworkRecovery(x.d,x.a.id,schedule,backend,now+300000)).copied,0);
 const changed=structuredClone(first.m);changed.drawings[0].name='A new child choice';const second=await x.begin(changed,first.op);await x.finish(second);
 assert.equal((await runScheduledArtworkRecovery(x.d,x.a.id,schedule,backend,now+1)).copied,0);assert.equal((await runScheduledArtworkRecovery(x.d,x.a.id,schedule,backend,now+300001)).copied,1);assert.equal(sink.points.size,2);
 for(const point of sink.points.values())assert.equal(point.snapshots,1,'Each point contains the current branch, not every historical autosave.');
 const state=await x.d.db.run(tx=>tx.get<any>(x.d.path(x.a.id)+'/metadata/artwork-recovery-schedule'));assert.equal(state.running,undefined);assert.equal(state.receipt.length,64);
});
test('artwork copying alone never authorizes an independent recovery point; withdrawal and quarantine stop the scheduler',async()=>{
 const schedule=artworkRecoverySchedule({enabled:true,bucket:'independent-private'},'live-private'),sink=new IndependentSink(),journal=new SeparateErasureJournal(),backend={forFamily:()=>sink,journal};
 const narrow=await artFixture(),n=await narrow.begin();await narrow.finish(n);assert.equal((await runScheduledArtworkRecovery(narrow.d,narrow.a.id,schedule,backend)).copied,0);await assert.rejects(exportIndependentArtwork(narrow.d,narrow.a.id,[narrow.profile],sink,journal),/BACKUP_SCHEDULE_DENIED/);assert.equal(sink.bytes.size,0);
 const x=await backupArtFixture(),start=await x.begin();await x.finish(start);await storageConsent(x.d,x.a.id,x.cookies,fixtureKey,{notice:x.d.config.continuity!.notice,profiles:[],domains:[],acknowledged:true});assert.equal((await runScheduledArtworkRecovery(x.d,x.a.id,schedule,backend)).copied,0);assert.equal(sink.bytes.size,0);
 const q=await backupArtFixture(),copy=await q.begin();await q.finish(copy);await q.d.db.run(async tx=>tx.set(artworkQuarantinePath(q.d,q.a.id),{schema:'jems.artwork-restore-quarantine.v1',state:'quarantined'}));assert.equal((await runScheduledArtworkRecovery(q.d,q.a.id,schedule,backend)).copied,0);assert.equal(sink.bytes.size,0);
});
test('an unknown independent write remains visibly pending and never auto-replays or invents a receipt',async()=>{
 const x=await backupArtFixture(),start=await x.begin();await x.finish(start);const sink=new IndependentSink();sink.fail=true;const backend={forFamily:()=>sink,journal:new SeparateErasureJournal()},schedule=artworkRecoverySchedule({enabled:true,bucket:'independent-private'},'live-private');
 await assert.rejects(runScheduledArtworkRecovery(x.d,x.a.id,schedule,backend),/INDEPENDENT_SINK_UNAVAILABLE/);assert.equal(sink.points.size,0);assert.equal((await x.d.db.run(tx=>tx.page('factoryBackupSchedules/beta-'+x.a.id+'/activeOperations','',4))).length,1);
 sink.fail=false;const retry=await runScheduledArtworkRecovery(x.d,x.a.id,schedule,backend,Date.now()+2*86400000);assert.deepEqual(retry,{copied:0,pending:true,needsHelp:true});assert.equal(sink.points.size,0);
});
test('a proven pre-write journal failure clears only its unstarted attempt and retries after the bounded delay',async()=>{
 const x=await backupArtFixture(),start=await x.begin();await x.finish(start);const sink=new IndependentSink(),journal=new SeparateErasureJournal(),initialize=journal.initialize.bind(journal);let fail=true;
 journal.initialize=async family=>{if(fail){fail=false;throw Error('SYNTHETIC_JOURNAL_INITIALIZE_UNAVAILABLE');}return initialize(family);};
 const backend={forFamily:()=>sink,journal},schedule=artworkRecoverySchedule({enabled:true,bucket:'independent-private'},'live-private'),now=Date.now();
 await assert.rejects(runScheduledArtworkRecovery(x.d,x.a.id,schedule,backend,now),/SYNTHETIC_JOURNAL_INITIALIZE_UNAVAILABLE/);
 const state=await x.d.db.run(tx=>tx.get<any>(x.d.path(x.a.id)+'/metadata/artwork-recovery-schedule'));assert.equal(state.running,undefined);assert.equal(state.retryAfter,now+60000);assert.equal(sink.bytes.size,0);assert.equal((await x.d.db.run(tx=>tx.page('factoryBackupSchedules/beta-'+x.a.id+'/activeOperations','',4))).length,0);
 assert.deepEqual(await runScheduledArtworkRecovery(x.d,x.a.id,schedule,backend,now+59999),{copied:0,pending:false,needsHelp:true});assert.equal(sink.points.size,0);
 assert.deepEqual(await runScheduledArtworkRecovery(x.d,x.a.id,schedule,backend,now+60000),{copied:1,pending:false,needsHelp:false});assert.equal(sink.points.size,1);
});
