"""Forward-complete the observed #311 image stage without changing serving traffic."""
import re

import dev_approved_runtime_baseline as approved
import dev_drawing_stage as drawing
import dev_foundation_apply as access
import dev_foundation_plan as planner
import dev_release as release
import dev_runtime_images as images
import dev_stage_recovery as recovery
from dev_contract import fingerprint, service

CANDIDATE = 'fea6ad52be801d78852a42770c817cfbd5dd9f00'
ORIGINAL_CONTROLLER = 'e71c4e696a6a41a685cd94bc53ba4083348d0856'
RUNS = {'prepare': ('47427363060', 'success'), 'stage': ('47441045445', 'failure'),
        'inspect': ('47449716440', 'success')}
JOBS = {'prepare': 145371295959, 'stage': 145418548226, 'inspect': 145448101800}
# All four private generation/digest pairs from the original protected inspection.
OBJECTS = {
    'prepare-intent': ('1796424269650102', 'ecc1151f59fa2a46b26aa4e11ac4d899d929d7cfbc529be7f96b71cd57c6a9f7'),
    'manifest': ('1796424270155484', '89feee8f1dbb92d8287916ff13d373a2d2b52f2523c53988a424a291c6187432'),
    'prepared': ('1796424270616794', '528fd92834315d536c3a57afc933c6493eba17543d3bdbe889dd63c45f841e37'),
    'stage-intent': ('1796427813400955', '6d42a12a6efd3175d482f31f22ab086013221b2e19a45faa58087c5574210e17'),
}
RECOVERY_CONTROLLER = 'a3dfd931fb3b79abd2c61c1b14c43050876635f0'
RECOVERY_RUNS = {'stage': ('47529349656', 'failure'), 'inspect': ('47531183490', 'success')}
RECOVERY_JOBS = {'stage': 145702844022, 'inspect': 145708510654}
RECOVERY_OBJECT = ('1796480857510566', 'a534b353ca4d533c23b21d71ad861b83a01146ea98e8f0f442ba749bdc0359ee')
FIRST_STAGED = frozenset(('coach', 'preview'))
STAGED_GENERATIONS = {'coach': '12', 'preview': '12', 'gateway': '12'}
APP_INTENT = 'stage-app-completion-intent'
INTENT = recovery.RECOVERY_INTENT
require = planner.require


def key(name):
    return f'{CANDIDATE}/{name}.json'


def incident():
    return {'failedStageRun': RUNS['stage'][0], 'inspectRun': RUNS['inspect'][0],
            'originalStageIntentGeneration': OBJECTS['stage-intent'][0],
            'originalStageIntentSha256': OBJECTS['stage-intent'][1]}


def original(cloud, manifest, evidence, read_json):
    records = {}
    for name, (generation, digest) in OBJECTS.items():
        require(cloud.receipt_generation(key(name)) == generation, 'DEV_FORWARD_ORIGINAL_GENERATION_CHANGED')
        records[name] = read_json(cloud, 'runtime-updates/' + key(name), generation, digest)
    require(records['manifest'] == manifest and evidence['manifestGeneration'] == OBJECTS['manifest'][0]
            and evidence['manifestSha256'] == fingerprint(manifest) == OBJECTS['manifest'][1]
            and evidence['inputs']['candidate'] == CANDIDATE and evidence['inputs']['previousCandidate'] == approved.APPLICATION,
            'DEV_FORWARD_MANIFEST_CHANGED')
    intent = records['stage-intent']
    before = intent.get('before')
    require(isinstance(before, dict) and set(before) == set(release.ORDER), 'DEV_FORWARD_ORIGINAL_BASELINE_CHANGED')
    for component in release.ORDER:
        approved.match_service(component, before[component])
    common = {**evidence, 'source': ORIGINAL_CONTROLLER}
    prepared = {**common, 'run': RUNS['prepare'][0], 'status': 'DEV_UPDATE_PREPARED'}
    started = {k: v for k, v in prepared.items() if k != 'manifestGeneration'}
    suffix = 'd' + CANDIDATE[:8] + evidence['manifestSha256'][:8]
    require(records['prepared'] == prepared and records['prepare-intent'] == {**started, 'status': 'DEV_UPDATE_PREPARE_STARTED'}
            and intent == {**common, 'status': 'DEV_UPDATE_STAGE_STARTED', 'run': RUNS['stage'][0],
                           'revisionSuffix': suffix, 'before': before}, 'DEV_FORWARD_ORIGINAL_INTENT_CHANGED')
    return intent


def verify_origins(cloud, read_json, request):
    # The new zero-traffic revisions legitimately changed latestCreated. Verify
    # the exact historical #292 capture, then separately observe its serving state.
    import dev_promoted_design_baseline as baseline
    reviewed = approved.reviewed()
    api = images.source_api(approved.APPLICATION)
    baseline.protected_release(api)
    baseline.verify_reviewed_references(reviewed, approved.REVIEWED_SHA256, images.github)
    references = reviewed['baseline']['objects']
    require(baseline.generations(cloud) == {k: ref['generation'] for k, ref in references.items()},
            'DEV_FORWARD_PREDECESSOR_OBJECTS_CHANGED')
    for name, ref in references.items():
        read_json(cloud, f'runtime-updates/{approved.APPLICATION}/{name}.json', ref['generation'], ref['sha256'])
    recovery.historical_runs(request, candidate=CANDIDATE, source=ORIGINAL_CONTROLLER, runs=RUNS, jobs=JOBS)


def app_incident():
    return {**incident(), 'failedRecoveryRun': RECOVERY_RUNS['stage'][0], 'recoveryInspectRun': RECOVERY_RUNS['inspect'][0],
            'recoveryIntentGeneration': RECOVERY_OBJECT[0], 'recoveryIntentSha256': RECOVERY_OBJECT[1]}


def original_recovery(cloud, evidence, before, read_json):
    """Reopen #318's consumed reservation, which preceded its zero-traffic gateway update."""
    generation, digest = RECOVERY_OBJECT
    require(cloud.receipt_generation(key(INTENT)) == generation, 'DEV_FORWARD_CONSUMED_INTENT_CHANGED')
    reserved = read_json(cloud, 'runtime-updates/' + key(INTENT), generation, digest)
    versions = reserved.get('versions')
    require(isinstance(versions, dict) and set(versions) == set(release.ORDER) and
            reserved == {**evidence, 'source': RECOVERY_CONTROLLER, 'run': RECOVERY_RUNS['stage'][0],
                         'status': 'DEV_UPDATE_STAGE_RECOVERY_STARTED', 'incident': incident(), 'versions': versions},
            'DEV_FORWARD_CONSUMED_INTENT_CHANGED')
    for component, version in versions.items():
        prior = before[component]['resourceVersion']
        expected = STAGED_GENERATIONS[component] if component in FIRST_STAGED else prior['generation']
        require(isinstance(version, dict) and version.get('uid') == prior['uid'] and version.get('generation') == expected,
                'DEV_FORWARD_CONSUMED_VERSION_CHANGED')


def latch(cloud, app_generation):
    drawing.stage_latches(cloud, CANDIDATE, OBJECTS['stage-intent'][0])
    require(cloud.receipt_generation(key(INTENT)) == RECOVERY_OBJECT[0], 'DEV_FORWARD_CONSUMED_INTENT_CHANGED')
    require(cloud.receipt_generation(key(APP_INTENT)) == app_generation, 'DEV_FORWARD_APP_ALREADY_STARTED')


def observe(cloud, manifest, previous, before, staged):
    """Bind all live UIDs, named revisions, images, runtime, baseline traffic and desired-state generations."""
    observed = {}
    for component in release.ORDER:
        if component in staged:
            state = drawing.observed_target(cloud, manifest, previous, component, before[component])
            require(state['resourceVersion']['generation'] == staged[component], 'DEV_FORWARD_STAGED_GENERATION_CHANGED')
        else:
            state = drawing.before_stage(cloud, previous, component)
            require(recovery.stable_state(state) == recovery.stable_state(before[component]),
                    'DEV_FORWARD_BASELINE_CHANGED')
        observed[component] = state
    return observed


def require_uncreated_app(cloud, manifest):
    revision = drawing.revision_name(manifest, 'app')
    url = (f"https://run.googleapis.com/v2/projects/{manifest['projectId']}/locations/{manifest['region']}"
           f"/services/{service('app')}/revisions/{revision}?fields=name")
    try:
        access.Cloud.iam_request(cloud, url, 'GET')
    except planner.PlanCommandFailure as error:
        if str(error) == 'DEV_IAM_HTTP_404':
            return
        raise
    raise planner.DevError('DEV_FORWARD_APP_REVISION_ALREADY_EXISTS')


def complete(cloud, request, manifest, previous, receipts, evidence, *, read_json):
    require(request['operation'] == 'stage' and request['source'] not in (CANDIDATE, ORIGINAL_CONTROLLER, RECOVERY_CONTROLLER)
            and request['run'] not in {rid for rid, _ in (*RUNS.values(), *RECOVERY_RUNS.values())}
            and drawing.qualified(evidence['ciEvidence'], CANDIDATE) == drawing.APPROVED_PROOF,
            'DEV_FORWARD_SEPARATE_QUALIFIED_STAGE_REQUIRED')
    require(not release.transition(manifest, previous)
            and all(manifest['images'][c] != previous['images'][c] for c in release.ORDER),
            'DEV_FORWARD_EXPECTED_IMAGE_TRANSITION_REQUIRED')
    existing = release.preflight(manifest, cloud, receipts)
    require(all(service(c) in existing for c in release.ORDER), 'DEV_FORWARD_EXISTING_SERVICES_REQUIRED')
    intent = original(cloud, manifest, evidence, read_json)
    verify_origins(cloud, read_json, request)
    recovery.historical_runs(request, candidate=CANDIDATE, source=RECOVERY_CONTROLLER, runs=RECOVERY_RUNS, jobs=RECOVERY_JOBS)
    before = intent['before']
    original_recovery(cloud, evidence, before, read_json)
    staged = dict(STAGED_GENERATIONS)
    latch(cloud, None)
    initial = observe(cloud, manifest, previous, before, staged)
    reservation = {**evidence, 'status': 'DEV_UPDATE_APP_COMPLETION_STARTED', 'incident': app_incident(),
                   'versions': {c: state['resourceVersion'] for c, state in initial.items()}}
    images.verify_update_candidate(request)
    latch(cloud, None)
    require_uncreated_app(cloud, manifest)
    generation = cloud.append(key(APP_INTENT), reservation)
    require(isinstance(generation, str) and re.fullmatch(r'[1-9][0-9]{0,19}', generation), 'DEV_FORWARD_INTENT_REQUIRED')
    latch(cloud, generation)
    observe(cloud, manifest, previous, before, staged)
    require_uncreated_app(cloud, manifest)
    cloud.run('run', 'services', 'update', service('app'), '--region', manifest['region'],
              '--image', manifest['images']['app'], '--no-traffic', '--revision-suffix', intent['revisionSuffix'])
    current = drawing.observed_target(cloud, manifest, previous, 'app', before['app'])
    staged['app'] = current['resourceVersion']['generation']
    final = observe(cloud, manifest, previous, before, staged)
    receipt = release.validate_receipt(manifest, {
        'version': 1, 'environment': 'development', 'projectId': manifest['projectId'], 'projectNumber': manifest['projectNumber'],
        'sourceSha': CANDIDATE, 'manifestSha256': fingerprint(manifest), 'previousManifestSha256': fingerprint(previous),
        'before': before, 'candidate': final, 'configChange': False, 'rollbackSupported': True,
        'status': 'staged-no-traffic', 'paidAIVerified': False, 'recovery': 'Exact prior serving revisions may be restored',
        drawing.APPROVED_PROOF: CANDIDATE, 'stageIntentGeneration': OBJECTS['stage-intent'][0]})
    marker = {**app_incident(), 'appIntentGeneration': generation, 'appIntentSha256': planner.digest(reservation)}
    record = {**evidence, 'status': 'DEV_UPDATE_STAGED', 'receipt': receipt, 'recovery': marker}
    images.verify_update_candidate(request)
    latch(cloud, generation)
    stage_generation = cloud.append(key('stage-verified'), record)
    return {'status': record['status'], 'candidate': CANDIDATE, 'stageRunId': request['run'],
            'stageGeneration': stage_generation, 'stageSha256': planner.digest(record),
            'rollbackAfterPromotionAllowed': False, 'recoveryPolicy': evidence['recoveryPolicy']}


def bind(cloud, request, manifest, record, *, read_json):
    """Link the successful protected stage to both historical interruptions and the one-time app completion."""
    common = {k: v for k, v in record.items() if k not in ('status', 'receipt', 'recovery')}
    require(common.get('source') not in (CANDIDATE, ORIGINAL_CONTROLLER, RECOVERY_CONTROLLER) and common.get('run') == request['stageRunId']
            and (request['operation'] == 'rollback' or common['source'] == request['source']),
            'DEV_FORWARD_STAGE_SOURCE_CHANGED')
    intent = original(cloud, manifest, common, read_json)
    marker = record.get('recovery')
    original_recovery(cloud, common, intent['before'], read_json)
    generation = cloud.receipt_generation(key(APP_INTENT))
    require(isinstance(marker, dict) and isinstance(generation, str)
            and re.fullmatch(r'[1-9][0-9]{0,19}', generation)
            and cloud.receipt_generation(key('stage-verified')) == request['stageGeneration'],
            'DEV_FORWARD_RECOVERY_LINK_REQUIRED')
    digest = marker.get('appIntentSha256')
    require(isinstance(digest, str) and re.fullmatch(r'[0-9a-f]{64}', digest), 'DEV_FORWARD_RECEIPT_LINK_CHANGED')
    reserved = read_json(cloud, 'runtime-updates/' + key(APP_INTENT), generation, digest)
    require(marker == {**app_incident(), 'appIntentGeneration': generation, 'appIntentSha256': planner.digest(reserved)}
            and record['receipt'].get('stageIntentGeneration') == OBJECTS['stage-intent'][0]
            and intent['before'] == record['receipt']['before'], 'DEV_FORWARD_RECEIPT_LINK_CHANGED')
    versions = reserved.get('versions')
    require(isinstance(versions, dict) and set(versions) == set(release.ORDER)
            and reserved == {**common, 'status': 'DEV_UPDATE_APP_COMPLETION_STARTED', 'incident': app_incident(), 'versions': versions},
            'DEV_FORWARD_RECOVERY_INTENT_CHANGED')
    for component in release.ORDER:
        before = intent['before'][component]['resourceVersion']
        staged = record['receipt']['candidate'][component]['resourceVersion']
        require(versions[component]['uid'] == staged['uid'] == before['uid']
                and versions[component]['generation'] == STAGED_GENERATIONS.get(component, before['generation'])
                and (staged['generation'] == versions[component]['generation'] if component in STAGED_GENERATIONS
                     else int(staged['generation']) > int(versions[component]['generation'])), 'DEV_FORWARD_VERSION_LINK_CHANGED')
