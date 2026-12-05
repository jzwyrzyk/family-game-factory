"""Complete the single interrupted, zero-traffic DEV stage for the #271 application."""
import re

import dev_api_enablement as protected
import dev_foundation_plan as planner
import dev_release as release
import dev_runtime_images as images
import dev_stage_revision as revisions
from dev_contract import fingerprint, service


CANDIDATE = '05ca43500795fb185ecda9a401574a11deb96ace'
RECOVERY_INTENT = 'stage-recovery-intent'
REQUEST = {
    'candidate': CANDIDATE, 'previousCandidate': '799b5ac031d8f5a19ffd881d8662ea8052e7e348',
    'previousManifestKind': 'initial', 'previousManifestGeneration': '1796018854836929',
    'previousManifestSha256': 'b943015370f5c9839df9cfacba03f7fa769aa69df63c3afed18a1b1a722eb465',
    'appImageGeneration': '1796093221235443', 'serviceImageGeneration': '1796093374928706',
    'manifestGeneration': '1796099212986783',
    'manifestSha256': '46ecab49c4bf356fff8740ca9ff9318a4a7b1b9fde490cb2c1164ad10a8aebcf',
}
OBJECTS = {
    'prepare-intent': ('1796099212350431', '42bd5c2e84b96176c7b48bed21176e3e2b7354898edbc5b7f96c44a1b4bff646'),
    'prepared': ('1796099213640621', '7f3acfaaaa3de879b1644809fb4dd0f56f90bd849c9b92dd5b89c24b5112f46b'),
    'stage-intent': ('1796099808797009', '2755ec7c85dfb395dd58abd89adc074318b6b6b162b34e5ad1e45838fa20f3a4'),
}
RUNS = {'prepare': ('46575190475', 'success'), 'stage': ('46576239416', 'failure'),
        'inspect': ('46577271853', 'success')}
JOBS = {'prepare': 142395808810, 'stage': 142399328135, 'inspect': 142402804291}
WORKFLOW_ID = 435399373
ENVIRONMENT = 'jems-dev-runtime-update'
PREFLIGHT_STEP = 'Verify protected source, owner approval and full candidate CI before authentication'
EXECUTE_STEP = 'Execute one reviewed phase and preserve private write-ahead evidence'
require = planner.require


def path(name):
    return f'{CANDIDATE}/{name}.json'


def exact_request(request):
    require(all(request.get(k) == v for k, v in REQUEST.items()) and request['source'] != CANDIDATE
            and request['run'] not in {rid for rid, _ in RUNS.values()}, 'DEV_RECOVERY_REQUEST_CHANGED')


def historical_runs(request, *, candidate, source, runs, jobs):
    for phase, (run_id, conclusion) in runs.items():
        run = images.github('actions/runs/' + run_id)
        require(str(run.get('id')) == run_id and run.get('workflow_id') == WORKFLOW_ID
                and run.get('path') == f'.github/workflows/{ENVIRONMENT}.yml'
                and run.get('display_title') == f'DEV update {phase} {candidate} on {source}'
                and run.get('head_sha') == source and run.get('head_branch') == 'main'
                and run.get('event') == 'workflow_dispatch' and run.get('run_attempt') == 1
                and run.get('status') == 'completed' and run.get('conclusion') == conclusion
                and run.get('repository', {}).get('id') == run.get('head_repository', {}).get('id') == 1458033181
                and str(run.get('actor', {}).get('id')) == request['actorId']
                and run.get('actor', {}).get('login') == request['actor'], 'DEV_RECOVERY_HISTORICAL_RUN_CHANGED')
        job = images.github('actions/jobs/' + str(jobs[phase]))
        require(job.get('id') == jobs[phase] and str(job.get('run_id')) == run_id and job.get('run_attempt') == 1
                and job.get('head_sha') == source and job.get('name') == 'update'
                and job.get('status') == 'completed' and job.get('conclusion') == conclusion,
                'DEV_RECOVERY_HISTORICAL_JOB_CHANGED')
        for name, result in ((PREFLIGHT_STEP, 'success'), (EXECUTE_STEP, conclusion)):
            steps = [step for step in job.get('steps', []) if step.get('name') == name]
            require(len(steps) == 1 and steps[0].get('status') == 'completed' and steps[0].get('conclusion') == result,
                    'DEV_RECOVERY_HISTORICAL_STEP_CHANGED')
        protected.verify_owner_review(run_id, environment=ENVIRONMENT)


def original_intent(cloud, read_json):
    descriptor = {k: v for k, v in REQUEST.items() if k not in ('manifestGeneration', 'manifestSha256')}
    require(cloud.receipt_generation(path('manifest')) == REQUEST['manifestGeneration'], 'DEV_RECOVERY_MANIFEST_CHANGED')
    stages = {}
    for name, (generation, sha) in OBJECTS.items():
        require(cloud.receipt_generation(path(name)) == generation, 'DEV_RECOVERY_OBJECT_GENERATION_CHANGED')
        value = read_json(cloud, 'runtime-updates/' + path(name), generation, sha)
        require(value.get('source') == CANDIDATE and value.get('inputs') == descriptor
                and value.get('manifestSha256') == REQUEST['manifestSha256']
                and value.get('paidAIVerified') is False and value.get('rollbackAfterPromotionAllowed') is False,
                'DEV_RECOVERY_ORIGINAL_EVIDENCE_CHANGED')
        stages[name] = value
    started, prepared, intent = (stages[n] for n in ('prepare-intent', 'prepared', 'stage-intent'))
    require(started.get('run') == prepared.get('run') == RUNS['prepare'][0]
            and started.get('status') == 'DEV_UPDATE_PREPARE_STARTED' and prepared.get('status') == 'DEV_UPDATE_PREPARED'
            and intent.get('run') == RUNS['stage'][0] and intent.get('status') == 'DEV_UPDATE_STAGE_STARTED'
            and prepared.get('manifestGeneration') == intent.get('manifestGeneration') == REQUEST['manifestGeneration']
            and intent.get('revisionSuffix') == 'd' + CANDIDATE[:8] + REQUEST['manifestSha256'][:8]
            and isinstance(intent.get('before'), dict) and set(intent['before']) == set(release.ORDER),
            'DEV_RECOVERY_ORIGINAL_STAGE_CHANGED')
    return intent


def incident():
    generation, sha = OBJECTS['stage-intent']
    return {'failedStageRun': RUNS['stage'][0], 'inspectRun': RUNS['inspect'][0],
            'originalStageIntentGeneration': generation, 'originalStageIntentSha256': sha}


def stage_latches(cloud, recovery_generation):
    require(cloud.receipt_generation(path(RECOVERY_INTENT)) == recovery_generation
            and all(cloud.receipt_generation(path(name)) is None for name in
                    ('stage-verified', 'promote-intent', 'promote-verified', 'rollback-intent', 'rollback-verified')),
            'DEV_RECOVERY_LATCH_CHANGED')


def stable_state(state):
    # A status-only reconciliation can advance the opaque version. Keep every
    # semantic observation and the underlying service UID/spec generation.
    token = {k: v for k, v in state['resourceVersion'].items() if k not in ('etag', 'resourceVersion')}
    return {**state, 'resourceVersion': token}


def reconcile_stage(cloud, request, manifest, previous, receipts, evidence, *, read_json):
    exact_request(request)
    require(request['operation'] == 'stage' and fingerprint(manifest) == REQUEST['manifestSha256']
            and fingerprint(previous) == REQUEST['previousManifestSha256']
            and isinstance(evidence.get('ciEvidence'), dict), 'DEV_RECOVERY_RELEASE_CHANGED')
    stage_latches(cloud, None)
    original = original_intent(cloud, read_json)
    historical_runs(request, candidate=CANDIDATE, source=CANDIDATE, runs=RUNS, jobs=JOBS)
    existing = release.preflight(manifest, cloud, receipts)
    require(all(service(c) in existing for c in release.ORDER), 'DEV_RECOVERY_EXISTING_SERVICES_REQUIRED')
    before = original['before']
    observed = {}
    for component in release.ORDER:
        inspect = revisions.candidate_service if component == 'coach' else revisions.baseline_service
        observed[component] = inspect(cloud, manifest, previous, component, before[component])

    images.verify_update_candidate(request)
    stage_latches(cloud, None)
    reserve = {**evidence, 'status': 'DEV_UPDATE_STAGE_RECOVERY_STARTED', 'incident': incident(),
               'versions': {c: state['resourceVersion'] for c, state in observed.items()}}
    generation = cloud.append(path(RECOVERY_INTENT), reserve)
    for component in release.ORDER:
        if component == 'coach':
            continue
        stage_latches(cloud, generation)
        require(revisions.baseline_service(cloud, manifest, previous, component, before[component]) == observed[component],
                'DEV_RECOVERY_BASELINE_CHANGED_BEFORE_STAGE')
        cloud.run('run', 'services', 'update', service(component), '--region', manifest['region'],
                  '--image', manifest['images'][component], '--no-traffic', '--revision-suffix', original['revisionSuffix'])
        candidate = revisions.candidate_service(cloud, manifest, previous, component, before[component])
        old_version, new_version = observed[component]['resourceVersion'], candidate['resourceVersion']
        require(new_version['uid'] == old_version['uid'] and int(new_version['generation']) > int(old_version['generation']),
                'DEV_RECOVERY_UPDATED_SERVICE_IDENTITY_CHANGED')
        observed[component] = candidate

    for component in release.ORDER:
        current = revisions.candidate_service(cloud, manifest, previous, component, before[component])
        require(stable_state(current) == stable_state(observed[component]), 'DEV_RECOVERY_CANDIDATE_CHANGED_BEFORE_SEAL')
        observed[component] = current
    receipt = release.validate_receipt(manifest, {
        'version': 1, 'environment': 'development', 'projectId': manifest['projectId'],
        'projectNumber': manifest['projectNumber'], 'manifestSha256': fingerprint(manifest), 'sourceSha': CANDIDATE,
        'before': before, 'candidate': observed, 'previousManifestSha256': fingerprint(previous),
        'configChange': False, 'rollbackSupported': True, 'status': 'staged-no-traffic', 'paidAIVerified': False,
        'recovery': 'Exact prior serving revisions may be restored',
    })
    marker = {**incident(), 'recoveryIntentGeneration': generation, 'recoveryIntentSha256': planner.digest(reserve)}
    record = {**evidence, 'status': 'DEV_UPDATE_STAGED', 'receipt': receipt, 'recovery': marker}
    images.verify_update_candidate(request)
    stage_latches(cloud, generation)
    stage_generation = cloud.append(path('stage-verified'), record)
    return {'status': record['status'], 'candidate': CANDIDATE, 'stageRunId': request['run'],
            'stageGeneration': stage_generation, 'stageSha256': planner.digest(record),
            'rollbackAfterPromotionAllowed': False, 'recoveryPolicy': evidence['recoveryPolicy']}


def bind_recovery(cloud, request, record, *, read_json):
    """Bind the new successful stage to the original snapshot before promotion or retirement."""
    exact_request(request)
    marker = record.get('recovery')
    require(request['operation'] in ('promote', 'rollback')
            and (request['operation'] == 'rollback' or record.get('source') == request['source'])
            and record.get('run') == request['stageRunId'] and isinstance(marker, dict)
            and set(marker) == set(incident()) | {'recoveryIntentGeneration', 'recoveryIntentSha256'}
            and all(marker[k] == v for k, v in incident().items()), 'DEV_RECOVERY_STAGE_LINK_CHANGED')
    generation, sha = marker['recoveryIntentGeneration'], marker['recoveryIntentSha256']
    require(isinstance(generation, str) and re.fullmatch(r'[1-9][0-9]{0,19}', generation)
            and isinstance(sha, str) and re.fullmatch(r'[a-f0-9]{64}', sha)
            and cloud.receipt_generation(path(RECOVERY_INTENT)) == generation
            and cloud.receipt_generation(path('stage-verified')) == request['stageGeneration'],
            'DEV_RECOVERY_STAGE_GENERATION_CHANGED')
    original = original_intent(cloud, read_json)
    reserve = read_json(cloud, 'runtime-updates/' + path(RECOVERY_INTENT), generation, sha)
    require(reserve.get('status') == 'DEV_UPDATE_STAGE_RECOVERY_STARTED' and reserve.get('incident') == incident()
            and all(reserve.get(k) == record[k] for k in
                    ('source', 'run', 'inputs', 'manifestGeneration', 'manifestSha256', 'ciEvidence',
                     'rollbackAfterPromotionAllowed', 'paidAIVerified', 'recoveryPolicy'))
            and record['receipt']['before'] == original['before'], 'DEV_RECOVERY_SAVED_BASELINE_CHANGED')
