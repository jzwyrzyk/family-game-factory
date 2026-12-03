import assert from 'node:assert/strict';
import {test} from 'node:test';
import {FixtureDocuments} from '../server/beta/documents';
import {readWorkspace, writeWorkspace} from '../server/pipeline/workspace-state';
import type {PipelineState} from '../server/pipeline/types';
import {setProviderAllowance} from '../scripts/deployment/dev_provider_ledger';
import {validateDevAccess} from '../server/dev-access';
import {devCapacityAvailable,reserveDevSpend} from '../server/dev-test-policy';

const family = 'dev-synthetic';
const month = new Date().toISOString().slice(0,7);
const previousDate = new Date(month + '-01T00:00:00Z');
previousDate.setUTCMonth(previousDate.getUTCMonth()-1);
const previousMonth = previousDate.toISOString().slice(0,7);

function inputs(){
  return {manifestSha256:'b'.repeat(64), devAccess:{
    environment:'development' as const, projectNumber:'300049441641',
    iapAudience:'/projects/300049441641/locations/us-east5/services/jems-dev-app',
    allowedAdults:[{subject:'accounts.google.com:123456789',email:'tester@example.test',operatorConfirmedAdult:true as const}],
    syntheticDataOnly:true as const, syntheticFamilyId:family, syntheticWorkspace:family,
    workerOwner:'fixture-lab',workerOwnerId:'1234567',maxTotalMicroUsd:100000,allowanceExpiresAt:Date.now()+3600000},
    providerEnv:{FACTORY_ENVIRONMENT:'development',FACTORY_ACTIONS_APPROVED:'false',
      FACTORY_COACH_APPROVED:'false',FACTORY_NARRATION_APPROVED:'true',FACTORY_NARRATION_PRIVACY_APPROVED:'true',
      FACTORY_NARRATION_PROVIDER_VERIFIED:'true',FACTORY_NARRATION_PROJECT:'jems-jzw-dev',
      FACTORY_ADULT_PILOT_MODE:'true',FACTORY_ADULT_PILOT_OWNER_APPROVED:'true',FACTORY_ADULT_PILOT_PROFILE_ACCESS_VERIFIED:'true',
      FACTORY_NARRATION_PRICE_PER_MILLION_CHARS:'1000000',FACTORY_NARRATION_MAX_MICRO_USD:'2000',
      FACTORY_NARRATION_PRICES_REVIEWED:new Date().toISOString()}, month,allowance:5000,apply:false};
}
const snapshot=(db:FixtureDocuments)=>db.run(async tx=>(await readWorkspace(tx,family)).state);
const update=(db:FixtureDocuments,change:(state:PipelineState)=>void)=>db.run(async tx=>{
  const ws=await readWorkspace(tx,family);change(ws.state);await writeWorkspace(tx,ws);
});

test('explicit private DEV allowance changes only the synthetic ledger and never creates an invitation or a job',async()=>{
  const db=new FixtureDocuments(), input=inputs();
  const before=await snapshot(db);
  const plan=await setProviderAllowance(input,db);
  assert.equal(plan.status,'DEV_PROVIDER_ALLOWANCE_PLAN');assert.deepEqual(await snapshot(db),before);
  input.apply=true;
  const results=await Promise.all([setProviderAllowance(input,db),setProviderAllowance(input,db)]);
  assert.equal(results[0].status,'DEV_PROVIDER_ALLOWANCE_VERIFIED');assert.deepEqual(results[0],results[1]);
  assert.deepEqual(await snapshot(db),{...before,ledgers:{[family]:{month,allowance:5000,paidEnabled:true,used:0,reserved:0}}});
  await update(db,s=>{s.ledgers[family].paidEnabled=false;});
  await assert.rejects(setProviderAllowance(input,db),/ALLOWANCE_CHANGED/);
  assert.equal((await snapshot(db)).ledgers[family].paidEnabled,false);
});

test('accepts approved chat without generation, narration, dictation or a worker request',async()=>{
  const db=new FixtureDocuments(), input=inputs();
  const providerEnv={...input.providerEnv,FACTORY_NARRATION_APPROVED:'false',FACTORY_COACH_APPROVED:'true',
    FACTORY_COACH_PRIVACY_APPROVED:'true',FACTORY_COACH_SAFEGUARDS_APPROVED:'true',
    FACTORY_COACH_PRIVATE_EXECUTION_APPROVED:'true',FACTORY_COACH_MODEL:'synthetic-model',
    FACTORY_COACH_MAX_MICRO_USD:'2000',FACTORY_COACH_INPUT_PRICE:'100000',
    FACTORY_COACH_OUTPUT_PRICE:'100000',FACTORY_COACH_PRICES_REVIEWED:new Date().toISOString()};
  assert.equal((await setProviderAllowance({...input,providerEnv,apply:true},db)).status,'DEV_PROVIDER_ALLOWANCE_VERIFIED');
  assert.deepEqual((await snapshot(db)).jobs,[]);
});

test('preserves admitted usage and outstanding reservations across repeats and an explicitly authorized new month',async()=>{
  for(const oldMonth of [month, previousMonth]){
    const db=new FixtureDocuments(), input={...inputs(),apply:true};
    const old={month:oldMonth,allowance:4800,paidEnabled:false,used:1500,reserved:400};
    await update(db,s=>{s.ledgers[family]=old;s.devSpend={admittedMicroUsd:2300};});
    await setProviderAllowance(input,db);await setProviderAllowance(input,db);
    const after=await snapshot(db);
    assert.equal(after.ledgers[family].used,oldMonth===month?1500:0);
    assert.equal(after.ledgers[family].reserved,400);assert.equal(after.devSpend?.admittedMicroUsd,2300);
    const record=await db.run(tx=>tx.get<{previous:typeof old}>('factoryWorkspaces/'+family+'/providerAllowances/'+month+'-'+input.manifestSha256));
    assert.deepEqual(record?.previous,old);
  }
});

test('rejects off-scope, expired, underfunded, conflicting and unverified configurations before any write',async()=>{
  const db=new FixtureDocuments(), base=inputs();
  const env=(overrides:NodeJS.ProcessEnv)=>({...base,providerEnv:{...base.providerEnv,...overrides}});
  const invalid=[{...base,allowance:100001},{...base,month:previousMonth},
    {...base,devAccess:{...base.devAccess,projectNumber:'1054529152893'}},
    {...base,devAccess:{...base.devAccess,allowedAdults:[],syntheticFamilyId:'dev-other'}},
    {...base,devAccess:{...base.devAccess,allowanceExpiresAt:Date.now()-1}},
    env({FACTORY_NARRATION_PROVIDER_VERIFIED:'false'}),env({FACTORY_NARRATION_PROJECT:'someone-else'}),
    env({FACTORY_COACH_AUDIO_APPROVED:'true'}),env({FACTORY_ACTIONS_APPROVED:'true'}),env({FACTORY_NARRATION_APPROVED:'false'}),
    env({FACTORY_COACH_APPROVED:'true'}),env({FACTORY_ENVIRONMENT:'production'})];
  for(const input of invalid)await assert.rejects(setProviderAllowance({...input,apply:true},db));
  assert.deepEqual((await snapshot(db)).ledgers,{});
  for(const paidEnabled of [true,false]){
    await update(db,s=>{s.ledgers[family]={month,allowance:4000,paidEnabled,used:100,reserved:110};});
    await assert.rejects(setProviderAllowance({...base,apply:true},db),/RECONCILIATION/);
  }
  assert.equal((await snapshot(db)).ledgers[family].reserved,110);
});


function fullInputs(){
  const base=inputs(), windowStart=Date.now();
  const providerEnv={...base.providerEnv,FACTORY_ACTIONS_APPROVED:'true',FACTORY_COACH_APPROVED:'true',
    FACTORY_COACH_PRIVACY_APPROVED:'true',FACTORY_COACH_SAFEGUARDS_APPROVED:'true',
    FACTORY_COACH_PRIVATE_EXECUTION_APPROVED:'true',FACTORY_COACH_MODEL:'fixture-model',
    FACTORY_COACH_MAX_MICRO_USD:'2000',FACTORY_COACH_INPUT_PRICE:'100000',FACTORY_COACH_OUTPUT_PRICE:'100000',
    FACTORY_COACH_PRICES_REVIEWED:new Date().toISOString(),
    FACTORY_COACH_AUDIO_APPROVED:'true',FACTORY_COACH_AUDIO_PRIVACY_APPROVED:'true',
    FACTORY_COACH_AUDIO_PROVIDER_VERIFIED:'true',FACTORY_COACH_AUDIO_PROJECT:'jems-jzw-dev',
    FACTORY_COACH_AUDIO_MAX_MICRO_USD:'2000',FACTORY_COACH_AUDIO_PRICES_REVIEWED:new Date().toISOString()};
  return {...base,providerEnv,capabilities:'full-synthetic-ai',apply:true,windowStart,
    devAccess:{...base.devAccess, maxTotalMicroUsd:25_000_000,allowanceExpiresAt:windowStart+30*86400000}};
}

test('full synthetic funding requires explicit four-capability scope and current dictation approval',async()=>{
  const db=new FixtureDocuments(), full=fullInputs(), {providerEnv}=full;
  await assert.rejects(setProviderAllowance({...full,capabilities:undefined},db),/SCOPE_REQUIRED/);
  for(const override of [{FACTORY_COACH_AUDIO_PROVIDER_VERIFIED:'false'},{FACTORY_COACH_AUDIO_PROJECT:'other-dev'},
    {FACTORY_COACH_AUDIO_PRICES_REVIEWED:'2000-01-01'},{FACTORY_COACH_AUDIO_APPROVED:'false'},
    {FACTORY_NARRATION_APPROVED:'false'},{FACTORY_ACTIONS_APPROVED:'false'}]){
    await assert.rejects(setProviderAllowance({...full,providerEnv:{...providerEnv,...override}},db));
  }
  assert.deepEqual((await snapshot(db)).ledgers,{});
  assert.equal((await setProviderAllowance(full,db)).status,'DEV_PROVIDER_ALLOWANCE_VERIFIED');
  assert.deepEqual((await snapshot(db)).jobs,[]);
});

test('first full cutover waits for every prior allocation and rejects a missing retained window on replay',async()=>{
  const full=fullInputs(),db=new FixtureDocuments();
  await update(db,s=>{s.devSpend={admittedMicroUsd:50,familyAllocation:'prior-family-window'};});
  await assert.rejects(setProviderAllowance(full,db),/CUTOVER_BUSY/);
  await update(db,s=>{delete s.devSpend!.familyAllocation;
    s.ledgers[family]={used:5,reserved:20,month,allowance:5000,paidEnabled:false};});
  await assert.rejects(setProviderAllowance(full,db),/CUTOVER_BUSY/);
  await update(db,s=>{s.ledgers[family].reserved=0;});
  const result=await setProviderAllowance(full,db);
  assert.equal(result.admittedMicroUsd,50);
  await update(db,s=>{delete s.devSpend!.approvedWindow;});
  await assert.rejects(setProviderAllowance(full,db),/APPROVED_WINDOW_CHANGED/);
});

test('one protected 30-day window survives UTC month rollover, changed config and repeated funding',async t=>{
  const start=Date.parse('2026-12-15T12:00:00Z');
  t.mock.timers.enable({apis:['Date'],now:start});
  const full={...fullInputs(),month:'2026-12',allowance:25_000_000};
  const scope={projectId:'jems-jzw-dev',workspace:family,familyId:family,artifactBucket:'jems-jzw-dev-artifacts',iapService:'jems-dev-app'} as const;
  const policy=validateDevAccess(full.devAccess,scope,full.providerEnv);
  const db=new FixtureDocuments();
  assert.equal(devCapacityAvailable(await snapshot(db),policy,1),false);
  for(const windowStart of [undefined,start-1,start+1]){
    await assert.rejects(setProviderAllowance({...full,windowStart},db),/APPROVED_WINDOW_REQUIRED/);
  }
  await setProviderAllowance(full,db);
  await update(db,s=>reserveDevSpend(s,policy,24_000_000));
  t.mock.timers.setTime(Date.parse('2027-01-01T00:00:00Z'));
  const january={...full,month:'2027-01'};
  await setProviderAllowance(january,db);
  const fresh=await setProviderAllowance({...january,apply:false},db);
  assert.deepEqual(fresh,{status:'DEV_PROVIDER_ALLOWANCE_VERIFIED',month:'2027-01',allowance:25_000_000,
    capabilities:'full-synthetic-ai',manifestSha256:full.manifestSha256,
    window:{startsAt:start,expiresAt:full.devAccess.allowanceExpiresAt,totalMicroUsd:25_000_000},
    admittedMicroUsd:24_000_000,remainingMicroUsd:1_000_000,used:0,reserved:0,familyAllocationActive:false});
  const state=await snapshot(db);
  assert.equal(state.devSpend?.admittedMicroUsd,24_000_000);
  assert.equal(devCapacityAvailable(state,policy,1_000_000),true);
  assert.equal(devCapacityAvailable(state,policy,1_000_001),false);
  const extended={...january,windowStart:start+86400000,devAccess:{...full.devAccess,allowanceExpiresAt:policy.allowanceExpiresAt+86400000}};
  await assert.rejects(setProviderAllowance(extended,db),/APPROVED_WINDOW_CHANGED/);
  await assert.rejects(setProviderAllowance({...january,devAccess:{...full.devAccess,maxTotalMicroUsd:25_000_001}},db),/APPROVED_WINDOW_REQUIRED/);
  const drifted=validateDevAccess({...extended.devAccess,maxTotalMicroUsd:50_000_000},scope,full.providerEnv);
  assert.equal(devCapacityAvailable(state,drifted,1_000_001),false);
  t.mock.timers.setTime(policy.allowanceExpiresAt);
  assert.equal(devCapacityAvailable(state,drifted,1),false);
  await assert.rejects(setProviderAllowance(january,db),/ALLOWANCE_WINDOW_REQUIRED/);
  await assert.rejects(setProviderAllowance(extended,db),/APPROVED_WINDOW_CHANGED/);
});
