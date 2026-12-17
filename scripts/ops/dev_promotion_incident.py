"""Verify the original protected #321 promotion incident. Every operation is read-only."""
from datetime import datetime, timedelta, timezone
import json
import re

from dev_incident_native_logs import read_job_log
import dev_api_enablement as protected
import dev_foundation_plan as planner
import dev_runtime_images as images
import dev_stage_recovery as history
import dev_synthetic_stage_recovery as stage

CONTROLLER = '3cf86e317f79675c01eece7e6c4e624d6970c1a0'
STAGE_RUN = '48152004042'
PROMOTE_RUN = '48168536788'
INSPECT_RUN = '48172382152'
INSPECT_JOB = 147853452915
INSPECT_DIGEST = 'c01614e0a8edfadd38595f25e3960297a58453abd3fd4bd2e828bb21524c17ac'
FORWARD_CONTROLLER = '2ca79124b6ed9a3de9d323db5c892386ca34cca9'
FAILED_FORWARD_RUN = '48204312699'
FAILED_FORWARD_JOB = 147964217893
FAILED_FORWARD_DIGEST = '8ee2a9133fb59917c383051f32cad256882b0f112c073b9d304a8023ef2501d3'
FORWARD_INSPECT_RUN = '48316852906'
FORWARD_INSPECT_JOB = 148348473656
# The later approved #325 inspection independently returned the same serving state.
FORWARD_INSPECT_DIGEST = 'c01614e0a8edfadd38595f25e3960297a58453abd3fd4bd2e828bb21524c17ac'
RUNS = {
    'stage': (STAGE_RUN, 147781291732, 'success', '7fa94a36fc4149369b229580e81d9375db0f86c9ff1f8489c43ff1f59bf4781a'),
    'promote': (PROMOTE_RUN, 147839921119, 'failure', 'a40bc8468260e8aa25c068fab88c536536abb66e06231ade5957a14a200018c6'),
    'inspect': (INSPECT_RUN, INSPECT_JOB, 'success', INSPECT_DIGEST),
}
MARKER = 'promote-recovery-intent'
OBJECTS = {
    'manifest': {'generation': stage.MANIFEST_GENERATION, 'sha256': stage.MANIFEST_SHA},
    'prepare-intent': {'generation': '1796751486855564', 'sha256': '3dcd3f9869f43871fb51c97cf1a34fc5b77ae3c4158ad3cabc6f8a454e5100f0'},
    'prepared': {'generation': '1796751488587612', 'sha256': '4652db8870dce40f8189d6588161845d731c9910aeef99d899598dd06cc35a8a'},
    'stage-intent': {'generation': '1796755260395237', 'sha256': 'b896bdc3bf4669262305c3027e2306775404e2b5c64a81b8f7bd4dd078cf8290'},
    'stage-recovery-intent': {'generation': '1796765742916148', 'sha256': '38f2770d80586dc2bb9390acdf8706befb90d51c07dfbc7c6f6b22a60b01490a'},
    'stage-verified': {'generation': '1796766122621431', 'sha256': 'eedfeda77e5c805bd8ea181f89454c8fd50893091a973da86feb6869d1b15b3a'},
    'promote-intent': {'generation': '1796767159257893', 'sha256': '7eac0b281d59de0b5da2061dd0c2a6bc3965afd9d08b406f9976259891e5f8c5'},
}
require = planner.require


def terminal(phase, fetch, log_reader, *, controller, record):
    """Consume exactly one terminal record in the enrolled first-attempt execute step."""
    run_id, job_id, conclusion, digest = record
    run = fetch('actions/runs/' + run_id)
    require(run.get('id') == int(run_id) and run.get('workflow_id') == history.WORKFLOW_ID
            and run.get('path') == f'.github/workflows/{history.ENVIRONMENT}.yml'
            and run.get('display_title') == f'DEV update {phase} {stage.CANDIDATE} on {controller}'
            and run.get('head_sha') == controller and run.get('head_branch') == 'main'
            and run.get('event') == 'workflow_dispatch' and run.get('run_attempt') == 1
            and run.get('status') == 'completed' and run.get('conclusion') == conclusion
            and all(run.get(k, {}).get('id') == 1458033181 and run[k].get('full_name') == planner.REPOSITORY
                    for k in ('repository', 'head_repository'))
            and all(run.get(k, {}).get('id') == 362406375 and run[k].get('login') == 'jems-dev-plan-initiator[bot]'
                    for k in ('actor', 'triggering_actor')), 'DEV_PROMOTION_INCIDENT_RUN_CHANGED')
    protected.verify_owner_review(run_id, environment=history.ENVIRONMENT)
    job = fetch(f'actions/jobs/{job_id}')
    require(job.get('id') == job_id and job.get('run_id') == int(run_id) and job.get('run_attempt') == 1
            and job.get('head_sha') == controller and job.get('name') == 'update'
            and job.get('html_url') == f'https://github.com/{planner.REPOSITORY}/actions/runs/{run_id}/job/{job_id}'
            and job.get('status') == 'completed' and job.get('conclusion') == conclusion,
            'DEV_PROMOTION_INCIDENT_JOB_CHANGED')
    checks = [(history.PREFLIGHT_STEP, 'success')]
    if controller == images.environment_github.dev_feedback.SYNTHETIC_PROVIDER_FORWARD_CONTROLLER:
        checks.append(('Run google-github-actions/auth@c200f3691d83b41bf9bbd8638997a462592937ed', 'success'))
    checks.append((history.EXECUTE_STEP, conclusion))
    for name, result in checks:
        steps = [s for s in job.get('steps', []) if s.get('name') == name]
        require(len(steps) == 1 and steps[0].get('status') == 'completed' and steps[0].get('conclusion') == result,
                'DEV_PROMOTION_INCIDENT_STEP_CHANGED')
    start, end = (datetime.fromisoformat(steps[0][k]) for k in ('started_at', 'completed_at'))
    require(start.tzinfo == end.tzinfo == timezone.utc and start <= end, 'DEV_PROMOTION_INCIDENT_STEP_CHANGED')
    raw = log_reader(job_id)
    require(len(raw) <= 2_000_000, 'DEV_PROMOTION_INCIDENT_LOG_TOO_LARGE')
    reports = []
    commands = 0
    for line in raw.decode('utf-8-sig').splitlines():
        stamp, _, content = line.partition(' ')
        if not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+Z', stamp):
            continue
        # GitHub job step boundaries are rounded down to whole seconds.
        if not start <= datetime.fromisoformat(stamp) < end + timedelta(seconds=1):
            continue
        if content == '##[group]Run python3 scripts/ops/dev_runtime_update.py':
            commands += 1
        if commands == 1 and content.startswith('{'):
            reports.append(json.loads(content))
    require(commands == 1 and len(reports) == 1 and planner.digest(reports[0]) == digest,
            'DEV_PROMOTION_INCIDENT_TERMINAL_CHANGED')
    return reports[0]


def exact_request(request):
    require(all(request.get(k) == v for k, v in stage.BASE.items())
            and request['operation'] == 'promote'
            and request.get('actor') == 'jems-dev-plan-initiator[bot]' and request.get('actorId') == '362406375'
            and re.fullmatch('[a-f0-9]{40}', request['source']) and request['source'] not in (CONTROLLER, FORWARD_CONTROLLER, stage.CANDIDATE)
            and re.fullmatch(r'[1-9][0-9]{0,19}', request['run']) and int(request['run']) > int(FORWARD_INSPECT_RUN)
            and request.get('manifestGeneration') == OBJECTS['manifest']['generation']
            and request.get('manifestSha256') == OBJECTS['manifest']['sha256']
            and request.get('stageRunId') == STAGE_RUN and request.get('stageGeneration') == OBJECTS['stage-verified']['generation']
            and request.get('stageSha256') == OBJECTS['stage-verified']['sha256'], 'DEV_PROMOTION_INCIDENT_REQUEST_CHANGED')


def attest(request, *, fetch=None, log_reader=None):
    exact_request(request)
    return verified_history(fetch=fetch, log_reader=log_reader)


def verified_history(*, fetch=None, log_reader=None):
    """Authenticate both stopped promotions and their separate protected observations."""
    require(FORWARD_INSPECT_DIGEST and re.fullmatch('[a-f0-9]{64}', FORWARD_INSPECT_DIGEST),
            'DEV_PROMOTION_INCIDENT_OBSERVATION_CHANGED')
    fetch = fetch or images.github
    log_reader = log_reader or read_job_log
    reports = {phase: terminal(phase, fetch, log_reader, controller=CONTROLLER, record=record)
               for phase, record in RUNS.items()}
    staged, failed, inspected = (reports[phase] for phase in ('stage', 'promote', 'inspect'))
    require(staged['status'] == 'DEV_UPDATE_STAGED' and staged['candidate'] == stage.CANDIDATE
            and staged['rollbackAfterPromotionAllowed'] is False and staged['stageRunId'] == STAGE_RUN
            and {'generation': staged['stageGeneration'], 'sha256': staged['stageSha256']} == OBJECTS['stage-verified']
            and failed == {'status': 'DEV_UPDATE_STOPPED', 'stage': 'image_only_update', 'check': 'GitHubHTTPError',
                           'retryAuthorized': False}
            and inspected['status'] == 'DEV_UPDATE_OBSERVED' and inspected['candidate'] == stage.CANDIDATE
            and inspected['objects'] == OBJECTS and inspected['retryAuthorized'] is False
            and set(inspected['services']) == set(inspected['savedBaseline']) == set(stage.release.ORDER),
            'DEV_PROMOTION_INCIDENT_OBSERVATION_CHANGED')
    for component, live in inspected['services'].items():
        old = inspected['savedBaseline'][component]
        target = stage.name(component)
        promoted = component != 'app'
        serving = target if promoted else old['revision']
        require(live['configurationAndAccessVerified'] is True and live['latestIdentity'] == 'candidate'
                and live['latestRevision'] == target and old['traffic'] == {old['revision']: 100}
                and live['traffic'] == {serving: {'percent': 100, 'revision': serving, 'image': live['latestImage'] if promoted else old['image'],
                    'runtimeSha256': old['runtimeSha256'], 'identity': 'candidate' if promoted else 'baseline'}},
                'DEV_PROMOTION_INCIDENT_TRAFFIC_CHANGED')
    failed_forward = terminal('promote', fetch, log_reader, controller=FORWARD_CONTROLLER,
                              record=(FAILED_FORWARD_RUN, FAILED_FORWARD_JOB, 'failure', FAILED_FORWARD_DIGEST))
    require(failed_forward == {'status': 'DEV_UPDATE_STOPPED', 'stage': 'image_only_update', 'check': 'COMMAND_FAILED',
                               'retryAuthorized': False}, 'DEV_PROMOTION_INCIDENT_TERMINAL_CHANGED')
    fresh = terminal('inspect', fetch, log_reader, controller=FORWARD_CONTROLLER,
                     record=(FORWARD_INSPECT_RUN, FORWARD_INSPECT_JOB, 'success', FORWARD_INSPECT_DIGEST))
    require(stable_inspection(fresh) == stable_inspection(inspected), 'DEV_PROMOTION_INCIDENT_OBSERVATION_CHANGED')
    # Existing receipt provenance names the original inspection and hashes its exact report.
    return inspected


def stable_inspection(report):
    # Status-only updates can change Cloud Run's opaque resourceVersion. Retain UID,
    # specification generation, every named revision and all original transaction objects.
    services = {}
    for name, service in report['services'].items():
        version = service['resourceVersion']
        require(isinstance(version.get('resourceVersion'), str) and version['resourceVersion'],
                'DEV_PROMOTION_INCIDENT_OBSERVATION_CHANGED')
        services[name] = {**service, 'resourceVersion': {k: v for k, v in version.items() if k != 'resourceVersion'}}
    return {**report, 'services': services}


def latches(cloud, *, reservation_generation=None):
    expected = {k: ref['generation'] for k, ref in OBJECTS.items()}
    expected.update({MARKER: reservation_generation, 'promote-verified': None, 'rollback-intent': None,
                     'rollback-verified': None})
    require(all(cloud.receipt_generation(stage.key(k)) == generation for k, generation in expected.items()),
            'DEV_PROMOTION_INCIDENT_LATCH_CHANGED')


def records(cloud, request, manifest, previous, proof, *, read_json, reservation_generation=None):
    exact_request(request)
    latches(cloud, reservation_generation=reservation_generation)
    rows = {k: read_json(cloud, 'runtime-updates/' + stage.key(k), ref['generation'], ref['sha256'])
            for k, ref in OBJECTS.items()}
    sealed = rows['stage-verified']
    require(rows['manifest'] == manifest and sealed.get('status') == 'DEV_UPDATE_STAGED'
            and sealed.get('inputs') == stage.BASE and sealed.get('paidAIVerified') is False
            and sealed.get('rollbackAfterPromotionAllowed') is False and sealed.get('manifestGeneration') == stage.MANIFEST_GENERATION
            and sealed.get('manifestSha256') == stage.MANIFEST_SHA and sealed.get('syntheticRecovery') == {
                'originalStageIntent': OBJECTS['stage-intent'], **OBJECTS['stage-recovery-intent']},
            'DEV_PROMOTION_INCIDENT_STAGE_CHANGED')
    # Authenticate the predecessor's transaction as it actually ran. Its stage and
    # promotion source stay bound to #324 even though the new writer runs on its own source.
    original = {**request, 'source': CONTROLLER, 'run': PROMOTE_RUN}
    stage.bind(cloud, original, manifest, previous, sealed, proof, pin=OBJECTS['stage-intent'], read_json=read_json)
    stage.release.validate_receipt(manifest, sealed['receipt'])
    common = {k: v for k, v in sealed.items() if k not in ('status', 'run', 'receipt', 'syntheticRecovery')}
    require(rows['promote-intent'] == {**common, 'run': PROMOTE_RUN, 'status': 'DEV_UPDATE_PROMOTE_STARTED',
                'stageRunId': STAGE_RUN, 'stageSha256': OBJECTS['stage-verified']['sha256']},
            'DEV_PROMOTION_INCIDENT_INTENT_CHANGED')
    latches(cloud, reservation_generation=reservation_generation)
    return rows
