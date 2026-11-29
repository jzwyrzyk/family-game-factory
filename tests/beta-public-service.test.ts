import test from 'node:test';
import assert from 'node:assert/strict';
import {publicServicePlan, type PublicServiceInput} from '../scripts/beta/prepare-public-service';

const fixture = (): PublicServiceInput => ({version: 1, project: 'family-game-factory-jzw', projectNumber: '123456789012', region: 'us-central1',
  image: 'us-central1-docker.pkg.dev/family-game-factory-jzw/synthetic/jems-public-front-door@sha256:' + 'a'.repeat(64),
  serviceAccount: 'jems-public-site@family-game-factory-jzw.iam.gserviceaccount.com', source: 'b'.repeat(40), manifestSha256: 'c'.repeat(64)});

test('public preparation cannot select a private runtime or deploy a mutable image', () => {
  for (const change of [
    {serviceAccount: 'gateway@family-game-factory-jzw.iam.gserviceaccount.com'},
    {image: fixture().image.replace(/@sha256:.+/, ':latest')},
    {image: fixture().image.replace('/jems-public-front-door@', '/gateway@')},
    {project: 'other-project'}, {projectNumber: ''}, {region: 'us-central1;anything'},
    {source: 'main'}, {manifestSha256: 'missing'}, {env: [{name: 'SECRET', value: 'unsafe'}]},
  ]) assert.throws(() => publicServicePlan({...fixture(), ...change} as any), /EXACT_PUBLIC_SERVICE_INPUT_REQUIRED/);
});

test('public manifest is bounded, credential-free and prepared without treating inputs as deployed proof', () => {
  const result = publicServicePlan(fixture());
  assert.equal(result.applied, false); assert.equal(result.readyToRelease, false);
  assert.equal(result.service.metadata.name, 'jems-public-front-door');
  assert.equal(result.service.metadata.annotations['run.googleapis.com/default-url-disabled'], 'true');
  assert.equal(result.service.metadata.annotations['run.googleapis.com/ingress'], 'internal-and-cloud-load-balancing');
  assert.equal(result.service.spec.template.spec.containerConcurrency, 32);
  assert.equal(result.service.spec.template.spec.containers[0].image, fixture().image);
  assert.equal('env' in result.service.spec.template.spec.containers[0], false);
  assert.equal('volumes' in result.service.spec.template.spec, false);
  assert.match(result.requiredEvidence.join(' '), /no project, folder, organization or resource grants/);
  assert.match(result.requiredEvidence.join(' '), /unchanged private IAP/);
});
