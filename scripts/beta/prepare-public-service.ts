import {createHash} from 'node:crypto';
import {mkdir, readFile, readdir, writeFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';

export interface PublicServiceInput {
  version: 1;
  project: 'family-game-factory-jzw';
  projectNumber: string;
  region: string;
  image: string;
  serviceAccount: 'jems-public-site@family-game-factory-jzw.iam.gserviceaccount.com';
  source: string;
  manifestSha256: string;
}

/** Prepare only the dedicated public service. No CLI, IAM, network or DNS calls. */
export function publicServicePlan(input: PublicServiceInput) {
  if (!input || Object.keys(input).sort().join() !== ['version', 'project', 'projectNumber', 'region', 'image', 'serviceAccount', 'source', 'manifestSha256'].sort().join() ||
      input.version !== 1 || input.project !== 'family-game-factory-jzw' || !/^[1-9][0-9]{5,19}$/.test(input.projectNumber) ||
      !/^[a-z]+-[a-z]+[1-9]$/.test(input.region) || input.serviceAccount !== 'jems-public-site@family-game-factory-jzw.iam.gserviceaccount.com' ||
      !new RegExp('^' + input.region + '-docker\\.pkg\\.dev/family-game-factory-jzw/[a-z][a-z0-9-]*/jems-public-front-door@sha256:[a-f0-9]{64}$').test(input.image) ||
      !/^[a-f0-9]{40}$/.test(input.source) || !/^[a-f0-9]{64}$/.test(input.manifestSha256)) throw Error('EXACT_PUBLIC_SERVICE_INPUT_REQUIRED');
  const service = {apiVersion: 'serving.knative.dev/v1', kind: 'Service', metadata: {
    name: 'jems-public-front-door', namespace: input.projectNumber,
    labels: {'cloud.googleapis.com/location': input.region, 'jems-surface': 'public-front-door'},
    annotations: {
      'run.googleapis.com/ingress': 'internal-and-cloud-load-balancing',
      'run.googleapis.com/default-url-disabled': 'true',
      // Only this new static service is public. No private service is modified.
      'run.googleapis.com/invoker-iam-disabled': 'true',
      'run.googleapis.com/minScale': '0', 'run.googleapis.com/maxScale': '3',
    }}, spec: {template: {metadata: {annotations: {'autoscaling.knative.dev/minScale': '0', 'autoscaling.knative.dev/maxScale': '3', 'run.googleapis.com/cpu-throttling': 'true'}},
      spec: {serviceAccountName: input.serviceAccount, timeoutSeconds: 15, containerConcurrency: 32,
        containers: [{image: input.image, ports: [{containerPort: 8080}], resources: {limits: {cpu: '1', memory: '256Mi'}}}]}},
      traffic: [{latestRevision: true, percent: 100}]}};
  return {version: 1, status: 'PREPARED_NOT_APPLIED', applied: false, readyToRelease: false,
    inputDigest: createHash('sha256').update(JSON.stringify(input)).digest('hex'),
    provenance: {source: input.source, manifestSha256: input.manifestSha256, image: input.image}, service,
    requiredEvidence: [
      'Exact clean-source bundle, final image digest, vulnerability review and container startup check',
      'New dedicated service identity with no project, folder, organization or resource grants and no impersonation path',
      'Reviewed serverless NEG/backend, public-only load balancer route and edge request limits',
      'Readback of ingress, disabled default URL and unchanged private IAP/invoker policies',
      'Redacted platform request logging policy and approved retention; application logging emits no request data',
      'Root/www browser, unknown host and private-route denial tests on the actual route',
      'Owner approval for the exact deployment and domain release',
    ]};
}

async function main() {
  const [config, output, ...extra] = process.argv.slice(2);
  if (!config || !output || extra.length) throw Error('Supply the reviewed service input JSON and an empty output directory.');
  const plan = publicServicePlan(JSON.parse(await readFile(config, 'utf8')));
  await mkdir(output, {recursive: true}); if ((await readdir(output)).length) throw Error('PUBLIC_SERVICE_OUTPUT_MUST_BE_EMPTY');
  await writeFile(output + '/public-service.json', JSON.stringify(plan.service, null, 2) + '\n', {flag: 'wx'});
  await writeFile(output + '/public-service-preparation.json', JSON.stringify(plan, null, 2) + '\n', {flag: 'wx'});
  console.log(JSON.stringify({status: plan.status, inputDigest: plan.inputDigest, applied: false}));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) main().catch(error => {console.error(error.message); process.exitCode = 1;});
