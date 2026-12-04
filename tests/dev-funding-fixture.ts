const family='dev-synthetic',month=new Date().toISOString().slice(0,7);
export function inputs(){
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
export function fullInputs(){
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

export function familyGenerationReview(){
 return {workerSha:'f'.repeat(40),sandboxSourceSha:'e'.repeat(40),sandboxImageDigest:'sha256:'+'d'.repeat(64),ownerApprovalSha256:'7'.repeat(64),
  githubAppId:'123',githubInstallationId:'456',maxJobMicroUsd:8000,
  approval:{enabled:true,approvalId:'synthetic-family-generation',model:'fixture',inputUsdPerMillion:1,outputUsdPerMillion:1,
   maxInputTokens:2000,maxOutputTokens:1000,priceReviewedOn:new Date().toISOString().slice(0,10)}};
}
