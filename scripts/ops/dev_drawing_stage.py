"""Fresh image-only DEV stage for the reviewed drawing repair from the promoted #271 baseline."""
import re

import dev_release as release
import dev_stage_revision as revisions
from dev_contract import fingerprint, require, service


BASE_GENERATION = '1796099212986783'
PROOF = 'drawingSaveRelease'


def qualified(proof, candidate):
    if not isinstance(proof, dict) or PROOF not in proof:
        return False
    require(proof[PROOF] == candidate and proof.get('sourceHeadSha') == proof.get('testedSha') == candidate
            and proof.get('runAttempt') == 1, 'DEV_DRAWING_RELEASE_EVIDENCE_CHANGED')
    return True


def verify_baseline_input(request, previous):
    require(request['previousCandidate'] == previous['sourceSha'] == revisions.CANDIDATE
            and request['previousManifestKind'] == 'update'
            and request['previousManifestGeneration'] == BASE_GENERATION
            and request['previousManifestSha256'] == fingerprint(previous) == revisions.MANIFEST_SHA,
            'DEV_DRAWING_PREVIOUS_MANIFEST_CHANGED')


def revision_name(manifest, component):
    return service(component) + '-d' + manifest['sourceSha'][:8] + fingerprint(manifest)[:8]


def before_stage(cloud, previous, component):
    """All four original #271 revisions served at 100% after the reviewed promotion."""
    raw = release.describe(previous, cloud, component)
    observed = release.verify_service(previous, component, raw)
    name = revision_name(previous, component)
    require(raw['status'].get('latestCreatedRevisionName') == observed['revision'] == name
            and observed['traffic'] == {name: 100}, 'DEV_DRAWING_SERVING_BASELINE_CHANGED')
    template_name = raw['spec']['template'].get('metadata', {}).get('name')
    require(template_name in (None, name), 'DEV_DRAWING_BASELINE_TEMPLATE_CHANGED')
    release.verify_access(previous, cloud, component)
    direct = revisions.candidate_revision(cloud, previous, component, name)
    require(direct['runtimeSha256'] == observed['runtimeSha256'], 'DEV_DRAWING_BASELINE_RUNTIME_CHANGED')
    return {**observed, 'resourceVersion': revisions.resource_version(raw['metadata']),
            'servingRevisions': {name: direct}}


def observed_target(cloud, manifest, previous, component, before, *, allow_candidate_traffic=False):
    unchanged = manifest['images'][component] == previous['images'][component]
    name = before['revision'] if unchanged else revision_name(manifest, component)
    current = revisions.named_service(cloud, manifest, previous, component, before, name,
                                      allow_candidate_traffic=allow_candidate_traffic)
    old_version = before['resourceVersion']
    version = current['resourceVersion']
    require(version['uid'] == old_version['uid'], 'DEV_DRAWING_SERVICE_IDENTITY_CHANGED')
    # ObjectMeta.generation identifies desired state. Its sequence may have gaps.
    baseline_generation = int(old_version['generation'])
    current_generation = int(version['generation'])
    require(current_generation == baseline_generation if unchanged else current_generation > baseline_generation,
            'DEV_DRAWING_UNVERIFIED_SPEC_GENERATION')
    return current


def stage_latches(cloud, candidate, generation):
    def current(name):
        return cloud.receipt_generation(candidate + '/' + name + '.json')
    require(current('stage-intent') == generation and all(current(name) is None for name in
            ('stage-verified', 'promote-intent', 'promote-verified', 'rollback-intent', 'rollback-verified')),
            'DEV_DRAWING_STAGE_LATCH_CHANGED')


def bind_intent(cloud, request, record, manifest, *, read_json):
    receipt = record['receipt']
    generation = receipt.get('stageIntentGeneration')
    key = request['candidate'] + '/stage-intent.json'
    require(isinstance(generation, str) and re.fullmatch(r'[1-9][0-9]{0,19}', generation)
            and cloud.receipt_generation(key) == generation, 'DEV_DRAWING_STAGE_INTENT_GENERATION_CHANGED')
    intent = read_json(cloud, 'runtime-updates/' + key, generation)
    common = {key: value for key, value in record.items() if key not in ('status', 'receipt')}
    require(intent == {**common, 'status': 'DEV_UPDATE_STAGE_STARTED', 'before': receipt['before'],
                       'revisionSuffix': 'd' + manifest['sourceSha'][:8] + fingerprint(manifest)[:8]},
            'DEV_DRAWING_STAGE_INTENT_CHANGED')


def stage(manifest, cloud, previous, receipts, *, reserve):
    require(not release.transition(manifest, previous), 'DEV_DRAWING_IMAGE_ONLY_REQUIRED')
    inventory = release.preflight(manifest, cloud, receipts)
    require(all(service(c) in inventory for c in release.ORDER), 'DEV_DRAWING_EXISTING_SERVICES_REQUIRED')
    candidate = manifest['sourceSha']
    stage_latches(cloud, candidate, None)
    before = {c: before_stage(cloud, previous, c) for c in release.ORDER}
    suffix = 'd' + manifest['sourceSha'][:8] + fingerprint(manifest)[:8]
    generation = reserve({'before': before, 'revisionSuffix': suffix})
    require(isinstance(generation, str) and re.fullmatch(r'[1-9][0-9]{0,19}', generation),
            'DEV_DRAWING_STAGE_INTENT_GENERATION_REQUIRED')
    staged = {}
    for component in release.ORDER:
        stage_latches(cloud, candidate, generation)
        require(before_stage(cloud, previous, component) == before[component],
                'DEV_DRAWING_BASELINE_CHANGED_BEFORE_STAGE')
        image = manifest['images'][component]
        if image != before[component]['image']:
            cloud.run('run', 'services', 'update', service(component), '--region', manifest['region'],
                      '--image', image, '--no-traffic', '--revision-suffix', suffix)
        staged[component] = observed_target(cloud, manifest, previous, component, before[component])
    for component in release.ORDER:
        fresh = observed_target(cloud, manifest, previous, component, before[component])
        # Cloud Run may reconcile status while later components stage. Spec generation, UID,
        # cloud revision identity, runtime, access and traffic must still match.
        require(all(fresh[k] == value for k, value in staged[component].items() if k != 'resourceVersion'),
                'DEV_DRAWING_STAGED_SERVICE_CHANGED')
        staged[component] = fresh
    stage_latches(cloud, candidate, generation)
    return release.validate_receipt(manifest, {
        'version': 1, 'environment': 'development', 'projectId': manifest['projectId'],
        'projectNumber': manifest['projectNumber'], 'sourceSha': manifest['sourceSha'],
        'manifestSha256': fingerprint(manifest), 'previousManifestSha256': fingerprint(previous),
        'before': before, 'candidate': staged, 'configChange': False, 'rollbackSupported': True,
        'status': 'staged-no-traffic', 'paidAIVerified': False,
        'recovery': 'Exact prior serving revisions may be restored', PROOF: candidate,
        'stageIntentGeneration': generation,
    })
