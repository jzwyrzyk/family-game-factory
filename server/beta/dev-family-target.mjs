// Persistent DEV's existing app, gateway, preview and Coach use separate identities and data.
export const familyDevTarget = Object.freeze({
  projectId: 'jems-jzw-dev',
  projectNumber: '300049441641',
  region: 'us-east5',
  database: 'jems-dev-family',
  artifactBucket: 'jems-jzw-dev-family-artifacts',
  recoveryBucket: 'jems-jzw-dev-family-recovery',
  gateway: 'jems-dev-family-gateway',
  preview: 'jems-dev-family-preview',
  callback: 'jems-dev-family-callback',
  schedulerIdentity: 'jems-dev-family-scheduler@jems-jzw-dev.iam.gserviceaccount.com',
});
