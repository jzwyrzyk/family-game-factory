"""Fresh named-revision DEV stages for the individually qualified drawing repairs."""
import re

import dev_approved_runtime_baseline as approved
import dev_release as release
import dev_runtime_images as images
import dev_stage_revision as revisions
from dev_contract import fingerprint, require, service


BASE_GENERATION = '1796099212986783'
PROOF = 'drawingSaveRelease'
REOPEN_PROOF = 'drawingReopenRelease'
FEEDBACK_PROOF = images.FEEDBACK_PROOF
DESIGN_PROOF = images.DESIGN_PROOF
APPROVED_PROOF = images.APPROVED_PROOF
GUARDED_PROOFS = (REOPEN_PROOF, FEEDBACK_PROOF, DESIGN_PROOF, APPROVED_PROOF)
PROOFS = (PROOF, *GUARDED_PROOFS)
REOPEN_PREVIOUS = 'da181678b59aaa522bf20342a326743db97de724'
REOPEN_PREVIOUS_GENERATION = '1796140435626022'
REOPEN_PREVIOUS_MANIFEST = '074e67d24d8be06b02a6301e631cbde6d506d419deccd9cf82fab656e838cf4a'
FEEDBACK_PREVIOUS = 'df96ff7c28aa23c39c3436b63ab71fe23daf0325'
FEEDBACK_PREVIOUS_GENERATION = '1796164463981564'
FEEDBACK_PREVIOUS_MANIFEST = '60dd5b7f0198568efb287fbba4a63e1195dcbce085b909ef16c401c2633c8307'
DESIGN_PREVIOUS = '4db5dbe5347089fab716d08341765c7e79b2ba12'
DESIGN_PREVIOUS_GENERATION = '1796235941433601'
DESIGN_PREVIOUS_MANIFEST = '2e9eecc591958f8105206d6e5351e0f6dfad6da13828b4ff2c148e6426556d0e'
PREVIOUS_PROMOTE_RUN = '46959783097'
PREVIOUS_PROMOTE_GENERATION = '1796243564182081'
PREVIOUS_STAGE_RUN = '46940761662'
PREVIOUS_STAGE_GENERATION = '1796239592727003'
PREVIOUS_STAGE_DIGEST = '9572d548b38625989c574e8861b44d4f6953c2f10115d8141002bae10a3165a4'


def predecessor_marker(previous):
    return {REOPEN_PREVIOUS: REOPEN_PROOF, FEEDBACK_PREVIOUS: FEEDBACK_PROOF,
            DESIGN_PREVIOUS: DESIGN_PROOF, approved.APPLICATION: APPROVED_PROOF}.get(previous)


def marker(evidence, candidate):
    names = [key for key in PROOFS if isinstance(evidence, dict) and key in evidence]
    if not names:
        return None
    require(len(names) == 1 and evidence[names[0]] == candidate, 'DEV_DRAWING_RELEASE_EVIDENCE_CHANGED')
    return names[0]


def qualified(proof, candidate):
    name = marker(proof, candidate)
    if name:
        require(proof.get('sourceHeadSha') == proof.get('testedSha') == candidate
                and type(proof.get('runAttempt')) is int and proof['runAttempt'] == 1,
                'DEV_DRAWING_RELEASE_EVIDENCE_CHANGED')
    if name in GUARDED_PROOFS:
        regressions = proof.get('drawingReopenRegressions')
        require(isinstance(regressions, dict) and regressions.get('suiteId') == images.REOPEN_SUITE
                and all(images.ci_evidence.positive(proof.get(k)) for k in ('runId', 'receiptArtifactId'))
                and isinstance(proof.get('receiptArchiveSha256'), str)
                and images.ci_evidence.DIGEST.fullmatch(proof['receiptArchiveSha256'])
                and all(k in regressions and regressions[k] == proof.get(k)
                        for k in ('runId', 'receiptArtifactId', 'receiptArchiveSha256'))
                and regressions.get('commands') == [list(command) for command in images.REOPEN_COMMANDS],
                'DEV_DRAWING_REOPEN_REGRESSIONS_REQUIRED')
    if name in (DESIGN_PROOF, APPROVED_PROOF):
        native = proof.get('nativeWebKitStorage')
        art = proof.get('designOriginalArtworkWebKit')
        require(isinstance(native, dict) and native.get('workflowId') == images.NATIVE_WORKFLOW_ID
                and native.get('stepName') == images.NATIVE_STORAGE_STEP
                and all(images.ci_evidence.positive(native.get(k)) for k in ('runId', 'jobId', 'stepNumber'))
                and isinstance(art, dict) and art.get('stepName') == images.DESIGN_ARTWORK_STEP
                and all(art.get(k) == native[k] for k in ('workflowId', 'runId', 'jobId'))
                and images.ci_evidence.positive(art.get('stepNumber')) and art['stepNumber'] != native['stepNumber']
                and proof.get('designTwoDeviceWebKit') == {**native, 'selectedInputs': images.design_storage_inputs(name, candidate)}
                and proof.get('designConnectedArt') == {**regressions, 'suiteId': images.DESIGN_ART_SUITE,
                                                        'commands': [list(cmd) for cmd in images.DESIGN_ART_COMMANDS]},
                'DEV_DESIGN_FIRST_PUSH_EVIDENCE_REQUIRED')
    return name


def verify_baseline_input(request, previous, name):
    expected = {PROOF: (revisions.CANDIDATE, BASE_GENERATION, revisions.MANIFEST_SHA),
                REOPEN_PROOF: (REOPEN_PREVIOUS, REOPEN_PREVIOUS_GENERATION, REOPEN_PREVIOUS_MANIFEST),
                FEEDBACK_PROOF: (FEEDBACK_PREVIOUS, FEEDBACK_PREVIOUS_GENERATION, FEEDBACK_PREVIOUS_MANIFEST),
                DESIGN_PROOF: (DESIGN_PREVIOUS, DESIGN_PREVIOUS_GENERATION, DESIGN_PREVIOUS_MANIFEST)}.get(name)
    if name == APPROVED_PROOF:
        expected = approved.manifest_identity()
    require(expected is not None and request['previousManifestKind'] == 'update'
            and (request['previousCandidate'], request['previousManifestGeneration'],
                 request['previousManifestSha256']) == expected
            and (previous['sourceSha'], fingerprint(previous)) == (expected[0], expected[2]),
            'DEV_DRAWING_PREVIOUS_MANIFEST_CHANGED')


def revision_name(manifest, component):
    return service(component) + '-d' + manifest['sourceSha'][:8] + fingerprint(manifest)[:8]


def baseline_revision(previous, component):
    if previous['sourceSha'] == approved.APPLICATION:
        return approved.service_state(component)['revision']
    return revision_name(previous, component)


def before_stage(cloud, previous, component):
    """All four named predecessor revisions must still serve their full traffic."""
    raw = release.describe(previous, cloud, component)
    observed = release.verify_service(previous, component, raw)
    name = baseline_revision(previous, component)
    require(raw['status'].get('latestCreatedRevisionName') == observed['revision'] == name
            and observed['traffic'] == {name: 100}, 'DEV_DRAWING_SERVING_BASELINE_CHANGED')
    template_name = raw['spec']['template'].get('metadata', {}).get('name')
    require(template_name in (None, name), 'DEV_DRAWING_BASELINE_TEMPLATE_CHANGED')
    release.verify_access(previous, cloud, component)
    direct = revisions.candidate_revision(cloud, previous, component, name)
    require(direct['runtimeSha256'] == observed['runtimeSha256'], 'DEV_DRAWING_BASELINE_RUNTIME_CHANGED')
    state = {**observed, 'resourceVersion': revisions.resource_version(raw['metadata']), 'servingRevisions': {name: direct}}
    if previous['sourceSha'] == approved.APPLICATION:
        approved.match_service(component, state)
    return state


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


def inspect_service(cloud, manifest, previous, component, before, raw, objects):
    """Distinguish an untouched predecessor from a named stage, including during a partial update."""
    original = baseline_revision(previous, component)
    if raw['status'].get('latestCreatedRevisionName') == original:
        if 'stage-verified' in objects:
            require(manifest is not None and manifest['images'][component] == previous['images'][component],
                    'DEV_RECOVERY_CANDIDATE_SUPERSEDED')
        state = before_stage(cloud, previous, component)
        if before is not None:
            require(isinstance(before, dict) and before.get('resourceVersion', {}).get('uid') == state['resourceVersion']['uid']
                    and all(before.get(k) == state[k] for k in ('revision', 'generation', 'traffic', 'runtimeSha256')),
                    'DEV_DRAWING_BASELINE_CHANGED_BEFORE_STAGE')
        identity = 'baseline'
        revisions_by_name = state['servingRevisions']
    else:
        require(manifest is not None and isinstance(before, dict) and before.get('revision') == original
                and before.get('traffic') == {original: 100}, 'DEV_DRAWING_STAGE_INTENT_REQUIRED')
        state = observed_target(cloud, manifest, previous, component, before, allow_candidate_traffic='promote-intent' in objects)
        if 'promote-verified' in objects:
            require(state['traffic'] == {state['revision']: 100}, 'DEV_RECOVERY_FINAL_TRAFFIC_CHANGED')
        identity = 'candidate'
        revisions_by_name = {**before['servingRevisions'], state['revision']: state['candidateRevision']}
    traffic = {name: {'percent': percent, 'image': revisions_by_name[name]['image'],
                      'identity': 'baseline' if name == original else 'candidate',
                      'runtimeSha256': revisions_by_name[name]['runtimeSha256']} for name, percent in state['traffic'].items()}
    return {'configurationAndAccessVerified': True, 'latestRevision': state['revision'], 'latestImage': state['image'],
            'latestIdentity': identity, 'resourceVersion': state['resourceVersion'], 'traffic': traffic}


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


def stage(manifest, cloud, previous, receipts, *, reserve, proof):
    require(proof in PROOFS, 'DEV_DRAWING_RELEASE_EVIDENCE_REQUIRED')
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
        'recovery': 'Exact prior serving revisions may be restored', proof: candidate,
        'stageIntentGeneration': generation,
    })
