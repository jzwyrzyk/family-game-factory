"""Recovery implementation for the observed interrupted #321 dormant DEV stage.

No CLI or workflow entry point. The caller must qualify a protected operations
successor, pin the original intent from an independent observation, and retain
the DEV-only static hold before enabling this module.
"""
import re

import dev_foundation_plan as planner
import dev_release as release
import dev_stage_revision as revisions
import dev_stage_recovery as recovery
import dev_runtime_images as images
import dev_foundation_apply as access
from dev_contract import fingerprint, service

CANDIDATE = 'ef53c4742bfd30b8f1dc0453ae9ff8cb6f10d58f'
PREVIOUS = 'fea6ad52be801d78852a42770c817cfbd5dd9f00'
MANIFEST_SHA = '0d50c021d44679e4eedae6d9767cee189e7a3f6b7c2a1cc892157950af277cbc'
PREVIOUS_SHA = '89feee8f1dbb92d8287916ff13d373a2d2b52f2523c53988a424a291c6187432'
MANIFEST_GENERATION = '1796751487869961'
RUNS = {'prepare': ('48115208515', 'success'), 'stage': ('48130212029', 'failure')}
JOBS = {'prepare': 147650655635, 'stage': 147704060487}
BASE = {'candidate': CANDIDATE, 'previousCandidate': PREVIOUS,
        'previousManifestKind': 'update', 'previousManifestGeneration': '1796424270155484',
        'previousManifestSha256': PREVIOUS_SHA, 'appImageGeneration': '1796693148526467',
        'serviceImageGeneration': '1796693342932591'}
INTENT = 'stage-recovery-intent'
require = planner.require


def key(name):
    return CANDIDATE + '/' + name + '.json'


def name(component):
    return service(component) + '-d' + CANDIDATE[:8] + MANIFEST_SHA[:8]


def check_request(request, manifest, previous, proof):
    require(request['operation'] in ('stage', 'promote') and request['source'] != CANDIDATE
            and request['run'] not in {v[0] for v in RUNS.values()}
            and all(request.get(k) == v for k, v in BASE.items())
            and request.get('manifestGeneration') == MANIFEST_GENERATION
            and request.get('manifestSha256') == MANIFEST_SHA == fingerprint(manifest)
            and fingerprint(previous) == PREVIOUS_SHA
            and manifest['sourceSha'] == CANDIDATE and previous['sourceSha'] == PREVIOUS
            and isinstance(proof, dict) and proof.get('syntheticPrivacyRelease') == CANDIDATE
            and not release.transition(manifest, previous)
            and all(manifest['images'][c] != previous['images'][c] for c in release.ORDER)
            and not manifest['generationEnabled']
            and manifest['budget'] == {'expiresAt': 1, 'totalMicroUsd': 1,
                    'maxJobMicroUsd': 1, 'maxCoachTurnMicroUsd': 1},
            'DEV_SYNTHETIC_RECOVERY_EXACT_RELEASE_REQUIRED')


def original(cloud, request, manifest, previous, proof, pin, read_json):
    check_request(request, manifest, previous, proof)
    require(isinstance(pin, dict) and set(pin) == {'generation', 'sha256'}
            and isinstance(pin['generation'], str) and re.fullmatch(r'[1-9][0-9]{0,19}', pin['generation'])
            and isinstance(pin['sha256'], str) and re.fullmatch(r'[a-f0-9]{64}', pin['sha256']),
            'DEV_SYNTHETIC_RECOVERY_INDEPENDENT_INTENT_PIN_REQUIRED')
    recovery.historical_runs(request, candidate=CANDIDATE, source=CANDIDATE, runs=RUNS, jobs=JOBS)
    require(cloud.receipt_generation(key('manifest')) == MANIFEST_GENERATION
            and cloud.receipt_generation(key('stage-intent')) == pin['generation'],
            'DEV_SYNTHETIC_RECOVERY_ORIGINAL_GENERATION_CHANGED')
    def current(record):
        generation = cloud.receipt_generation(key(record))
        require(generation is not None, 'DEV_SYNTHETIC_RECOVERY_PREPARE_REQUIRED')
        return read_json(cloud, 'runtime-updates/' + key(record), generation)
    saved = read_json(cloud, 'runtime-updates/' + key('manifest'), MANIFEST_GENERATION, MANIFEST_SHA)
    require(saved == manifest, 'DEV_SYNTHETIC_RECOVERY_MANIFEST_CHANGED')
    prepared, prepare_intent = current('prepared'), current('prepare-intent')
    intent = read_json(cloud, 'runtime-updates/' + key('stage-intent'), pin['generation'], pin['sha256'])
    require(prepared.get('source') == CANDIDATE and prepared.get('run') == RUNS['prepare'][0]
            and prepared.get('status') == 'DEV_UPDATE_PREPARED' and prepared.get('inputs') == BASE
            and prepared.get('ciEvidence') == proof and prepared.get('paidAIVerified') is False
            and prepared.get('rollbackAfterPromotionAllowed') is False
            and prepared.get('manifestGeneration') == MANIFEST_GENERATION
            and prepared.get('manifestSha256') == MANIFEST_SHA,
            'DEV_SYNTHETIC_RECOVERY_PREPARE_CHANGED')
    require(prepare_intent == {**{k: v for k, v in prepared.items() if k != 'manifestGeneration'},
                               'status': 'DEV_UPDATE_PREPARE_STARTED'},
            'DEV_SYNTHETIC_RECOVERY_PREPARE_INTENT_CHANGED')
    before = intent.get('before')
    suffix = 'd' + CANDIDATE[:8] + MANIFEST_SHA[:8]
    require(isinstance(before, dict) and set(before) == set(release.ORDER)
            and intent == {**prepared, 'run': RUNS['stage'][0], 'status': 'DEV_UPDATE_STAGE_STARTED',
                           'revisionSuffix': suffix, 'before': before},
            'DEV_SYNTHETIC_RECOVERY_STAGE_INTENT_CHANGED')
    for c, state in before.items():
        baseline = service(c) + '-d' + PREVIOUS[:8] + PREVIOUS_SHA[:8]
        require(state['service'] == service(c) and state['revision'] == baseline
                and state['image'] == previous['images'][c] and state['traffic'] == {baseline: 100}
                and state['servingRevisions'] == {baseline: {'revision': baseline,
                    'image': state['image'], 'runtimeSha256': state['runtimeSha256']}}
                and re.fullmatch(r'[1-9][0-9]*', state['generation']),
                'DEV_SYNTHETIC_RECOVERY_BASELINE_CHANGED')
    return intent


def untouched(cloud, previous, component, before):
    raw = release.describe(previous, cloud, component)
    state = release.verify_service(previous, component, raw)
    require(raw['status'].get('latestCreatedRevisionName') == before['revision']
            and all(state[k] == before[k] for k in ('service', 'revision', 'image', 'runtimeSha256',
                                                    'generation', 'origin', 'traffic')),
            'DEV_SYNTHETIC_RECOVERY_UNTOUCHED_SERVICE_CHANGED')
    release.verify_access(previous, cloud, component)
    revisions.serving_baseline(cloud, previous, component, before)
    return {**state, 'resourceVersion': revisions.resource_version(raw['metadata'])}


def candidate(cloud, manifest, previous, component, before, *, allow_candidate_traffic=False):
    observed = revisions.named_service(cloud, manifest, previous, component, before,
                                       name(component), allow_candidate_traffic=allow_candidate_traffic)
    require(int(observed['generation']) > int(before['generation']),
            'DEV_SYNTHETIC_RECOVERY_CANDIDATE_GENERATION_CHANGED')
    return observed


def inspect_service(cloud, manifest, previous, component, before, raw, objects):
    baseline = before['revision']
    if raw['status'].get('latestCreatedRevisionName') == baseline:
        require('stage-verified' not in objects, 'DEV_RECOVERY_CANDIDATE_SUPERSEDED')
        state = untouched(cloud, previous, component, before)
        observed = before['servingRevisions']
        identity = 'baseline'
    else:
        state = candidate(cloud, manifest, previous, component, before,
                          allow_candidate_traffic='promote-intent' in objects)
        if 'promote-verified' in objects:
            require(state['traffic'] == {state['revision']: 100}, 'DEV_RECOVERY_FINAL_TRAFFIC_CHANGED')
        observed = {**before['servingRevisions'], state['revision']: state['candidateRevision']}
        identity = 'candidate'
    return {'configurationAndAccessVerified': True, 'latestRevision': state['revision'],
            'latestImage': state['image'], 'latestIdentity': identity, 'resourceVersion': state['resourceVersion'],
            'traffic': {revision: {**observed[revision], 'percent': percent,
                                   'identity': 'baseline' if revision == baseline else 'candidate'}
                        for revision, percent in state['traffic'].items()}}


def assert_absent(cloud, manifest, component):
    url = (f"https://run.googleapis.com/v2/projects/{manifest['projectId']}/locations/{manifest['region']}"
           f"/services/{service(component)}/revisions/{name(component)}?fields=name")
    try:
        access.Cloud.iam_request(cloud, url, 'GET')
    except planner.PlanCommandFailure as exc:
        if str(exc) == 'DEV_IAM_HTTP_404':
            return
        raise
    raise planner.DevError('DEV_SYNTHETIC_RECOVERY_UNEXPECTED_CANDIDATE_EXISTS')


def latches(cloud, pin, generation):
    require(cloud.receipt_generation(key('stage-intent')) == pin['generation']
            and cloud.receipt_generation(key(INTENT)) == generation
            and all(cloud.receipt_generation(key(n)) is None for n in
                    ('stage-verified', 'promote-intent', 'promote-verified', 'rollback-intent', 'rollback-verified')),
            'DEV_SYNTHETIC_RECOVERY_LATCH_CHANGED')


def complete(cloud, request, manifest, previous, receipts, evidence, *, pin, read_json):
    """Recover only the witnessed coach-only stage; never modify traffic."""
    require(request['operation'] == 'stage', 'DEV_SYNTHETIC_RECOVERY_STAGE_ONLY')
    proof = evidence['ciEvidence']
    intent = original(cloud, request, manifest, previous, proof, pin, read_json)
    before = intent['before']
    latches(cloud, pin, None)
    existing = release.preflight(manifest, cloud, receipts)
    require(all(service(c) in existing for c in release.ORDER), 'DEV_SYNTHETIC_RECOVERY_SERVICES_REQUIRED')
    observed = {'coach': candidate(cloud, manifest, previous, 'coach', before['coach'])}
    remaining = tuple(c for c in release.ORDER if c != 'coach')
    for c in remaining:
        observed[c] = untouched(cloud, previous, c, before[c])
        assert_absent(cloud, manifest, c)
    images.verify_update_candidate(request)
    latches(cloud, pin, None)
    reservation = {**evidence, 'status': 'DEV_SYNTHETIC_RECOVERY_STARTED',
                   'originalStageIntent': pin, 'originalFailedRun': RUNS['stage'][0],
                   'versions': {c: state['resourceVersion'] for c, state in observed.items()}}
    gen = cloud.append(key(INTENT), reservation)
    require(isinstance(gen, str) and re.fullmatch(r'[1-9][0-9]{0,19}', gen),
            'DEV_SYNTHETIC_RECOVERY_RESERVATION_REQUIRED')
    for c in remaining:
        latches(cloud, pin, gen)
        require(recovery.stable_state(untouched(cloud, previous, c, before[c])) ==
                recovery.stable_state(observed[c]), 'DEV_SYNTHETIC_RECOVERY_BASELINE_CHANGED_BEFORE_WRITE')
        assert_absent(cloud, manifest, c)
        old_uid = observed[c]['resourceVersion']['uid']
        cloud.run('run', 'services', 'update', service(c), '--region', manifest['region'],
                  '--image', manifest['images'][c], '--no-traffic', '--revision-suffix', intent['revisionSuffix'])
        observed[c] = candidate(cloud, manifest, previous, c, before[c])
        require(observed[c]['resourceVersion']['uid'] == old_uid, 'DEV_SYNTHETIC_RECOVERY_SERVICE_REPLACED')
    for c in release.ORDER:
        final = candidate(cloud, manifest, previous, c, before[c])
        require(recovery.stable_state(final) == recovery.stable_state(observed[c]),
                'DEV_SYNTHETIC_RECOVERY_CANDIDATE_CHANGED_BEFORE_SEAL')
        observed[c] = final
    receipt = release.validate_receipt(manifest, {
        'version': 1, 'environment': 'development', 'projectId': manifest['projectId'],
        'projectNumber': manifest['projectNumber'], 'sourceSha': CANDIDATE,
        'manifestSha256': MANIFEST_SHA, 'previousManifestSha256': PREVIOUS_SHA,
        'before': before, 'candidate': observed, 'configChange': False, 'rollbackSupported': True,
        'status': 'staged-no-traffic', 'paidAIVerified': False, 'recovery': 'Reviewed forward recovery required'})
    record = {**evidence, 'status': 'DEV_UPDATE_STAGED', 'receipt': receipt,
              'syntheticRecovery': {'originalStageIntent': pin, 'generation': gen,
                                    'sha256': planner.digest(reservation)}}
    images.verify_update_candidate(request)
    latches(cloud, pin, gen)
    stage_gen = cloud.append(key('stage-verified'), record)
    return {'status': 'DEV_UPDATE_STAGED', 'candidate': CANDIDATE, 'stageRunId': request['run'],
            'stageGeneration': stage_gen, 'stageSha256': planner.digest(record),
            'rollbackAfterPromotionAllowed': False, 'recoveryPolicy': evidence['recoveryPolicy']}


def bind(cloud, request, manifest, previous, record, proof, *, pin, read_json):
    """Verify the recovered stage and its one-time reservation before traffic moves."""
    require(request['operation'] == 'promote' and record.get('source') == request['source']
            and record.get('run') == request['stageRunId'] and record.get('ciEvidence') == proof,
            'DEV_SYNTHETIC_RECOVERY_PROMOTION_SOURCE_CHANGED')
    intent = original(cloud, request, manifest, previous, proof, pin, read_json)
    marker = record.get('syntheticRecovery')
    require(isinstance(marker, dict) and set(marker) == {'originalStageIntent', 'generation', 'sha256'}
            and marker['originalStageIntent'] == pin and isinstance(marker['generation'], str)
            and re.fullmatch(r'[1-9][0-9]{0,19}', marker['generation'])
            and isinstance(marker['sha256'], str) and re.fullmatch(r'[a-f0-9]{64}', marker['sha256'])
            and cloud.receipt_generation(key(INTENT)) == marker['generation']
            and cloud.receipt_generation(key('stage-verified')) == request['stageGeneration'],
            'DEV_SYNTHETIC_RECOVERY_PROMOTION_RESERVATION_CHANGED')
    saved = read_json(cloud, 'runtime-updates/' + key(INTENT), marker['generation'], marker['sha256'])
    require(saved.get('status') == 'DEV_SYNTHETIC_RECOVERY_STARTED'
            and saved.get('originalStageIntent') == pin and saved.get('originalFailedRun') == RUNS['stage'][0]
            and all(saved.get(k) == record.get(k) for k in
                    ('source', 'run', 'inputs', 'manifestGeneration', 'manifestSha256', 'ciEvidence',
                     'rollbackAfterPromotionAllowed', 'paidAIVerified', 'recoveryPolicy'))
            and record['receipt']['before'] == intent['before']
            and isinstance(saved.get('versions'), dict) and set(saved['versions']) == set(release.ORDER),
            'DEV_SYNTHETIC_RECOVERY_PROMOTION_EVIDENCE_CHANGED')
    for c in release.ORDER:
        version = saved['versions'][c]
        current = record['receipt']['candidate'][c]['resourceVersion']
        require(version['uid'] == current['uid'] and
                (version['generation'] == current['generation'] if c == 'coach'
                 else int(current['generation']) > int(version['generation'])),
                'DEV_SYNTHETIC_RECOVERY_PROMOTION_VERSION_CHANGED')
