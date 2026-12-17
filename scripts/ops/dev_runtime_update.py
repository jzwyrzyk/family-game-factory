#!/usr/bin/env python3
"""Protected, image-only updates of the four existing private DEV services.

Manifests and write-ahead records are immutable private objects. This lane never
changes runtime configuration, access, provider flags, stored data or IAM.
Rollback after any promotion intent is deliberately unavailable: image-only
does not prove old readers or authorization behavior remain compatible.
"""
from __future__ import annotations

import argparse
import copy
from functools import partial
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import urllib.parse

import dev_api_enablement as protected
import dev_approved_runtime_baseline as approved
import dev_foundation_plan as planner
import dev_foundation_apply as access
import dev_runtime_images as image_ops
import dev_release as release
import dev_approved_stage_recovery as approved_recovery
import dev_stage_recovery as recovery
import dev_stage_revision
import dev_synthetic_stage_recovery as synthetic_recovery
import dev_interrupted_promotion_completion as forward_promotion
import dev_reserved_promotion_completion as reserved_completion
import dev_drawing_stage as drawing
from dev_contract import account, fingerprint, required_secrets, service, validate

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'environments'))
import ci_evidence
import github as environment_github

ENVIRONMENT = 'jems-dev-runtime-update'
WORKFLOW_PATH = f'.github/workflows/{ENVIRONMENT}.yml'
WORKFLOW = f'{planner.REPOSITORY}/{WORKFLOW_PATH}@refs/heads/main'
ACCOUNT = f'jems-dev-release@{planner.PROJECT}.iam.gserviceaccount.com'
PROVIDER = 'github-dev-runtime-update'
RECEIPTS = 'runtime-updates/'
# The reviewed main push and its later weekly documentation check for merged #226.
DOCUMENTATION_CHECK = {'context': 'Documentation references', 'integration_id': 15368}
DOCUMENTATION_RUNS = ((46427994490, 141879893449, 'push'), (46441156654, 141926224627, 'schedule'))
PHASES = ('prepare', 'stage', 'promote', 'rollback', 'inspect')
SHA = r'[a-f0-9]{40}'
DIGEST = r'[a-f0-9]{64}'
GENERATION = r'[1-9][0-9]{0,19}'
BASE_FIELDS = {'candidate': SHA, 'previousCandidate': SHA,
               'previousManifestKind': r'(?:initial|update)',
               'previousManifestGeneration': GENERATION, 'previousManifestSha256': DIGEST,
               'appImageGeneration': GENERATION, 'serviceImageGeneration': GENERATION}
MANIFEST_FIELDS = {'manifestGeneration': GENERATION, 'manifestSha256': DIGEST}
STAGE_FIELDS = {'stageRunId': GENERATION, 'stageGeneration': GENERATION, 'stageSha256': DIGEST}
FLAGS = ('FACTORY_COACH_APPROVED', 'FACTORY_COACH_AUDIO_APPROVED', 'FACTORY_NARRATION_APPROVED')
RECOVERY_POLICY = ('The nested legacy rollbackSupported field describes configuration compatibility only. '
                   'This protected lane permits retirement only before any promote intent and while all traffic remains at the saved baseline. '
                   'Retirement or an interrupted mutation requires separately reviewed forward completion; ordinary update is not a resume operation.')
require = planner.require


def parse_request(raw, phase):
    require(phase in PHASES and isinstance(raw, str) and len(raw) <= 4096, 'DEV_UPDATE_REQUEST_INVALID')
    try:
        value = json.loads(raw)
    except ValueError:
        raise planner.DevError('DEV_UPDATE_REQUEST_INVALID') from None
    patterns = {**BASE_FIELDS,
                **(MANIFEST_FIELDS if phase not in ('prepare', 'inspect') else {}),
                **(STAGE_FIELDS if phase in ('promote', 'rollback') else {})}
    require(isinstance(value, dict) and set(value) == set(patterns)
            and all(isinstance(value[key], str) and re.fullmatch(pattern, value[key])
                    for key, pattern in patterns.items())
            and value['candidate'] != value['previousCandidate'], 'DEV_UPDATE_EXACT_INPUTS_REQUIRED')
    return value


def context(env):
    protected.require_protected_workflow(env, WORKFLOW, 'DEV_UPDATE')
    actor, actor_id = protected.dispatcher_actor(env, 'DEV_UPDATE')
    source, run, phase = (env.get(key, '') for key in ('DEV_UPDATE_SOURCE', 'GITHUB_RUN_ID', 'DEV_UPDATE_OPERATION'))
    require(re.fullmatch(SHA, source) and source == env.get('GITHUB_SHA') == env.get('GITHUB_WORKFLOW_SHA')
            and re.fullmatch(GENERATION, run), 'DEV_UPDATE_EXACT_SOURCE_REQUIRED')
    request = parse_request(env.get('DEV_UPDATE_REQUEST', ''), phase)
    require(request.get('stageRunId') != run, 'DEV_UPDATE_DISTINCT_STAGE_RUN_REQUIRED')
    return {**request, 'source': source, 'run': run, 'operation': phase,
            'actor': actor, 'actorId': actor_id}


def merged_documentation_checks_pass(api, source):
    prefix = environment_github.PREFIX
    name = DOCUMENTATION_CHECK['context']
    rows = api.pages(f'{prefix}/commits/{source}/check-runs?filter=all&check_name={urllib.parse.quote(name)}',
                     'check_runs')
    # Consume the complete check history. An additional, missing or rerun check
    # cannot be hidden behind the two historical successes.
    by_id = {row.get('id'): row for row in rows}
    if len(rows) != len(DOCUMENTATION_RUNS) or set(by_id) != {job for _, job, _ in DOCUMENTATION_RUNS}:
        return False
    for run_id, job_id, event in DOCUMENTATION_RUNS:
        check = by_id[job_id]
        job = api.request(f'{prefix}/actions/jobs/{job_id}')
        run = api.request(f'{prefix}/actions/runs/{run_id}')
        if (check.get('app', {}).get('id') != DOCUMENTATION_CHECK['integration_id']
                or check.get('details_url') != f'https://github.com/{planner.REPOSITORY}/actions/runs/{run_id}/job/{job_id}'
                or not all(record.get('name') == name and record.get('head_sha') == source
                           and record.get('status') == 'completed' and record.get('conclusion') == 'success'
                           for record in (check, job))
                or job.get('id') != job_id or job.get('run_id') != run_id or job.get('run_attempt') != 1
                or job.get('check_run_url') != f'https://api.github.com/{prefix}/check-runs/{job_id}'
                or run.get('id') != run_id or run.get('event') != event or run.get('head_branch') != 'main'
                or run.get('run_attempt') != 1
                or not environment_github._valid_run(run, source, environment_github.CHECK_WORKFLOWS[name])):
            return False
    return True


# First protected #308 controller results for the observed #311 release. Only
# canonical hashes of the published terminal reports belong in this controller.
PROVIDER_RELEASE_RUNS = {
    'stage': ('47552698358', 145775775130, '240e79e9a6dffc76c14d7fabb5ffe0f150f76eac58bad80c1c48032ca44ffc1e'),
    'promote': ('47556107684', 145786592369, '3b2e3ed813cb04906fa8491d3552372c9aad2d9c31516cbb8711603f50aff868'),
    'inspect': ('47558186822', 145793141658, '2442f98bc8f79169999520e2728df2c344a8984f072fd02a7b077e57d252a8f3'),
}


def verify_provider_release(request):
    feedback = environment_github.dev_feedback
    enrolled = feedback.FORWARD_PROVIDER_CHECKPOINT
    source = approved_recovery.CANDIDATE
    require(isinstance(enrolled, tuple) and len(enrolled) == 8 and enrolled[0] == request['candidate'] == source
            and enrolled[6:] == (feedback.FORWARD_SERVING_CONTROLLER, feedback.FORWARD_PROVIDER_POST_APP_STAGE_HEAD)
            and request['source'] != source and request['operation'] in image_ops.PROVIDER_READ_OPERATIONS,
            'DEV_APPROVED_PROVIDER_RELEASE_STATE_REQUIRED')
    check_provider_release_reports(source, feedback.FORWARD_SERVING_CONTROLLER, PROVIDER_RELEASE_RUNS,
                                   {*approved_recovery.OBJECTS, approved_recovery.INTENT, approved_recovery.APP_INTENT})


def check_provider_release_reports(source, controller, runs, original_objects, *, forward_incident=None):
    import dev_promoted_design_baseline as baseline
    log_reader = baseline.actions_log
    if forward_incident is not None:
        from dev_incident_native_logs import read_provider_job_log, read_provider_stop_log
        log_reader = read_provider_job_log
    reports = {}
    for phase, (run, job_id, digest) in runs.items():
        phase_controller = forward_incident.CONTROLLER if forward_incident and phase == 'stage' else controller
        value, reference, job = baseline.github_report(phase, run, image_ops.github, log_reader,
                                                       release_source=(source, phase_controller))
        preflight = [step for step in job['steps'] if step.get('name') == recovery.PREFLIGHT_STEP]
        require(reference == {'run': run, 'job': str(job_id)} and job['id'] == job_id
                and len(preflight) == 1 and preflight[0].get('status') == 'completed'
                and preflight[0].get('conclusion') == 'success' and planner.digest(value) == digest,
                'DEV_PROVIDER_ORIGINAL_RELEASE_CHANGED')
        reports[phase] = value
    stage, promote, inspection = (reports[phase] for phase in ('stage', 'promote', 'inspect'))
    objects = inspection['objects']
    require(stage['status'] == 'DEV_UPDATE_STAGED' and stage['stageRunId'] == runs['stage'][0]
            and promote['status'] == 'DEV_UPDATE_PROMOTED' and promote['authenticatedJourneysVerified'] is False
            and inspection['status'] == 'DEV_UPDATE_OBSERVED' and inspection['retryAuthorized'] is False
            and set(objects) == {*original_objects, 'stage-verified', 'promote-intent', 'promote-verified'}
            and objects['stage-verified'] == {'generation': stage['stageGeneration'], 'sha256': stage['stageSha256']}
            and objects['promote-verified']['generation'] == promote['receiptGeneration']
            and set(inspection['services']) == set(release.ORDER), 'DEV_PROVIDER_RELEASE_RECEIPTS_CHANGED')
    if forward_incident is not None:
        incident = forward_incident
        reserved = reserved_completion.reserved
        feedback = environment_github.dev_feedback
        require(source == synthetic_recovery.CANDIDATE and runs['stage'] == feedback.SYNTHETIC_PROVIDER_ORIGINAL_STAGE
                and controller == feedback.SYNTHETIC_PROVIDER_FORWARD_CONTROLLER
                and int(runs['inspect'][0]) > int(runs['promote'][0]) > int(feedback.SYNTHETIC_PROVIDER_POST_STOP[0])
                > int(feedback.SYNTHETIC_PROVIDER_STOP[0]) > image_ops.PROVIDER_RECOVERY_RUN
                > feedback.SYNTHETIC_PROVIDER_STOPPED_RUN > int(reserved.INSPECT[0]),
                'DEV_PROVIDER_FORWARD_CONTROLLERS_REQUIRED')
        partial = incident.verified_history()
        failed = incident.terminal('promote', image_ops.github, incident.read_job_log,
                                   controller=reserved.CONTROLLER, record=reserved.FAILED)
        require(failed == {'status': 'DEV_UPDATE_STOPPED', 'stage': 'image_only_update',
                           'check': 'GITHUB_API_HTTP_503_RETRY_AFTER_3_READ_PULLS', 'retryAuthorized': False},
                'DEV_PROVIDER_RESERVED_FAILURE_CHANGED')
        observed = incident.terminal('inspect', image_ops.github, incident.read_job_log,
                                     controller=reserved.CONTROLLER, record=reserved.INSPECT)
        reserved.verify_inspection(partial, observed)
        # terminal() checks the exact controller, bot, owner approval, attempt,
        # execution step and report digest independently for each operation.
        stopped = incident.terminal('promote', image_ops.github, read_provider_stop_log,
                                    controller=controller, record=feedback.SYNTHETIC_PROVIDER_STOP)
        require(stopped == {'status': 'DEV_UPDATE_STOPPED', 'stage': 'image_only_update',
                            'check': 'GitHubError', 'retryAuthorized': False},
                'DEV_PROVIDER_RECOVERY_FAILURE_CHANGED')
        unchanged = incident.terminal('inspect', image_ops.github, read_provider_stop_log,
                                      controller=controller, record=feedback.SYNTHETIC_PROVIDER_POST_STOP)
        require(unchanged == observed, 'DEV_PROVIDER_RECOVERY_OBSERVATION_CHANGED')
        outcome = promote.get('promotionRecovery')
        require(partial.get('status') == 'DEV_UPDATE_OBSERVED' and partial.get('candidate') == source
                and partial.get('retryAuthorized') is False and partial['objects'] == incident.OBJECTS
                and inspection['savedBaseline'] == partial['savedBaseline']
                and all(objects.get(k) == ref for k, ref in incident.OBJECTS.items())
                and objects[incident.MARKER] == reserved.RESERVATION
                and re.fullmatch(GENERATION, objects['promote-verified']['generation'])
                and re.fullmatch(DIGEST, objects['promote-verified']['sha256'])
                and promote.get('receiptSha256') == objects['promote-verified']['sha256']
                and isinstance(outcome, dict) and type(outcome.get('appCommandIssued')) is bool
                and outcome == {'reservation': reserved.RESERVATION, 'inspectRunId': reserved.INSPECT[0],
                                'appCommandIssued': outcome['appCommandIssued']}
                and promote.get('rollbackAfterPromotionAllowed') is False, 'DEV_PROVIDER_FORWARD_HISTORY_CHANGED')
        for component in release.ORDER:
            before = observed['services'][component]
            after = inspection['services'][component]
            original_version, final_version = before['resourceVersion'], after['resourceVersion']
            require(before['latestImage'] == after['latestImage']
                    and original_version['uid'] == final_version['uid']
                    and int(final_version['generation']) == int(original_version['generation']) + int(component == 'app'),
                    'DEV_PROVIDER_FORWARD_SERVING_GENERATION_CHANGED')
    if source == synthetic_recovery.CANDIDATE:
        require(objects['manifest'] == {'generation': synthetic_recovery.MANIFEST_GENERATION,
                                        'sha256': synthetic_recovery.MANIFEST_SHA}
                and objects['stage-intent'] == synthetic_recovery_pin(),
                'DEV_SYNTHETIC_RECOVERY_ORIGINAL_GENERATION_CHANGED')
    for component, live in inspection['services'].items():
        revision = service(component) + '-d' + source[:8] + objects['manifest']['sha256'][:8]
        traffic = live['traffic']
        require(live['configurationAndAccessVerified'] is True and live['latestIdentity'] == 'candidate'
                and live['latestRevision'] == revision and set(traffic) == {revision}
                and traffic[revision]['identity'] == 'candidate' and traffic[revision]['percent'] == 100
                and traffic[revision]['image'] == live['latestImage'], 'DEV_PROVIDER_SERVING_RELEASE_CHANGED')


def verify_reserved_stop(api, request):
    """Only accept the known #327 preflight failure before cloud authentication."""
    prefix = environment_github.PREFIX
    source = environment_github.dev_feedback.REVIEW_REPAIR_BASE
    run_id, job_id = environment_github.dev_feedback.SYNTHETIC_PROVIDER_STOPPED_RUN, 153870670197
    run = api.request(f'{prefix}/actions/runs/{run_id}')
    job = api.request(f'{prefix}/actions/jobs/{job_id}')
    require(int(request['run']) > run_id and run.get('id') == run_id and job.get('id') == job_id
            and job.get('run_id') == run_id and job.get('name') == 'update'
            and run.get('event') == 'workflow_dispatch' and run.get('head_branch') == 'main'
            and run.get('workflow_id') == recovery.WORKFLOW_ID and run.get('path') == WORKFLOW_PATH
            and run.get('display_title') == f"DEV update promote {synthetic_recovery.CANDIDATE} on {source}"
            and all(run.get(k, {}).get('id') == 362406375 for k in ('actor', 'triggering_actor'))
            and all(run.get(k, {}).get('id') == 1458033181 for k in ('repository', 'head_repository'))
            and all(row.get('head_sha') == source and row.get('status') == 'completed'
                    and row.get('run_attempt') == 1 and row.get('conclusion') == 'failure' for row in (run, job)),
            'DEV_RESERVED_PREFLIGHT_RUN_CHANGED')
    for name, result in ((recovery.PREFLIGHT_STEP, 'failure'),
                         ('Run google-github-actions/auth@c200f3691d83b41bf9bbd8638997a462592937ed', 'skipped'),
                         (recovery.EXECUTE_STEP, 'skipped')):
        steps = [s for s in job.get('steps', []) if s.get('name') == name]
        require(len(steps) == 1 and steps[0].get('status') == 'completed'
                and steps[0].get('conclusion') == result, 'DEV_RESERVED_PREFLIGHT_STEP_CHANGED')
    protected.verify_owner_review(str(run_id), environment=ENVIRONMENT)


def qualify_source(request, api=None):
    protected.current_main(request['source'])
    if image_ops.interrupted_promotion_request(request):
        require(request['operation'] in ('promote', 'inspect'), 'DEV_INTERRUPTED_PROMOTION_PHASE_FORBIDDEN')
        api = api or image_ops._forward_reads
    if request['operation'] in ('rollback', 'inspect'):
        # Recovery/observation relies on the previously sealed stage and cannot
        # be stranded by a later PR head or an unrelated failing application CI.
        return None
    # Only the provider caller can request the exact closed control's read-only
    # qualification. Image-only operations retain the normal operator rule.
    provider_read = request['operation'] in image_ops.PROVIDER_READ_OPERATIONS
    if provider_read and request['candidate'] == synthetic_recovery.CANDIDATE:
        api = api or image_ops._forward_reads
    verify = partial(image_ops.verify_update_candidate, provider_preflight=True) if provider_read else image_ops.verify_update_candidate
    kind = verify(request, api)
    require(kind in ('dev', 'release'), 'DEV_UPDATE_SOURCE_KIND_INVALID')
    api = api or image_ops.source_api(request['candidate'])
    if kind == 'release' and request['candidate'] != environment_github.DEV_ONLY_MERGED_SOURCE:
        if (image_ops.interrupted_promotion_request(request)
                and environment_github.dev_feedback.RESERVED_ENROLLMENT is not None
                and environment_github._commit_parents(api, request['source'])[:1] == [environment_github.dev_feedback.REVIEW_REPAIR_BASE]):
            reserved_completion.incident.exact_request(request)
            verify_reserved_stop(api, request)
            return {'syntheticPrivacyRelease': request['candidate'],
                    'reservedControllerCI': reserved_completion.current_controller_proof(request)}
        if provider_read:
            proof = image_ops.repaired_ci(request, api, recheck=verify)
        else:
            proof = image_ops.repaired_ci(request, api)
        if provider_read and request['candidate'] == synthetic_recovery.CANDIDATE:
            enrollment = environment_github.dev_feedback.SYNTHETIC_PROVIDER_ENROLLMENT
            require(enrollment is not None and proof.get('syntheticPrivacyRelease') == request['candidate'],
                    'DEV_SYNTHETIC_PROVIDER_CONTROLLER_REQUIRED')
            runs = dict(zip(('stage', 'promote', 'inspect'), enrollment[3:6], strict=True))
            objects = {'manifest', 'prepare-intent', 'prepared', 'stage-intent', synthetic_recovery.INTENT}
            if len(enrollment) == 7:
                # Reopen the native preflight stop against the subsequent promotion.
                import dev_promotion_incident as incident
                verify_reserved_stop(api, {'run': runs['promote'][0]})
                check_provider_release_reports(request['candidate'], enrollment[0], runs, objects | {incident.MARKER},
                                              forward_incident=incident)
            else:
                check_provider_release_reports(request['candidate'], enrollment[0], runs, objects)
            protected.current_main(request['source'])
        if drawing.APPROVED_PROOF in proof:
            approved.reviewed()
            if request['operation'].startswith('provider-'):
                verify_provider_release(request)
                protected.current_main(request['source'])
        return proof
    rules = json.loads((image_ops.ROOT / 'ops/github-main-ruleset.json').read_text())
    policy = environment_github.required_checks(rules)
    if kind == 'release' and request['candidate'] == environment_github.DEV_ONLY_MERGED_SOURCE:
        require(policy.count(DOCUMENTATION_CHECK) == 1 and merged_documentation_checks_pass(api, request['candidate']),
                'DEV_UPDATE_DOCUMENTATION_PAIR_NOT_VERIFIED')
        policy = [entry for entry in policy if entry != DOCUMENTATION_CHECK]
    require(environment_github.required_checks_pass(api, request['candidate'], policy),
            'DEV_UPDATE_REQUIRED_CHECKS_NOT_VERIFIED')
    proof = ci_evidence.verify_full_ci(api, request['candidate'], kind, image_ops.PR if kind == 'dev' else None,
                                      review_profile_path=ci_evidence.RUNTIME_REVIEW_PROFILE)
    require(isinstance(proof, dict), 'DEV_UPDATE_FULL_CI_NOT_VERIFIED')
    require(image_ops.verify_update_candidate(request, api) == kind, 'DEV_UPDATE_SOURCE_CHANGED_DURING_CI')
    return proof


def read_json(cloud, path, generation, digest=None):
    raw = cloud.read(path, generation, 100_000)
    require(digest is None or hashlib.sha256(raw).hexdigest() == digest, 'DEV_UPDATE_OBJECT_DIGEST_MISMATCH')
    value = json.loads(raw)
    require(isinstance(value, dict), 'DEV_UPDATE_OBJECT_INVALID')
    return value


def load_previous(cloud, target, request):
    prefix = 'runtime-release/' if request['previousManifestKind'] == 'initial' else RECEIPTS
    previous = validate(read_json(cloud, prefix + request['previousCandidate'] + '/manifest.json',
                                 request['previousManifestGeneration'], request['previousManifestSha256']), release=True)
    require(all(previous[key] == value for key, value in target.items())
            and previous['sourceSha'] == request['previousCandidate'], 'DEV_UPDATE_PREVIOUS_TARGET_MISMATCH')
    require(not previous['generationEnabled'] and all(previous['coachEnvironment'].get(flag) in (None, 'false')
            for flag in FLAGS), 'DEV_UPDATE_PAID_CAPABILITIES_MUST_REMAIN_DISABLED')
    return previous


def image_receipts(cloud, request):
    receipts = []
    for group, key in (('app', 'appImageGeneration'), ('services', 'serviceImageGeneration')):
        value = read_json(cloud, f"{image_ops.RECEIPTS}{request['candidate']}/{group}/verified.json", request[key])
        require(value.get('status') == 'build-verified' and value.get('verified') is True
                and value.get('sourceSha') == request['candidate'] and value.get('components') == image_ops.GROUPS[group]
                and isinstance(value.get('images'), dict) and set(value['images']) == set(image_ops.GROUPS[group]),
                'DEV_UPDATE_IMAGE_RECEIPT_MISMATCH')
        receipts.append(value)
    return receipts


def image_only(previous, manifest):
    require({key: value for key, value in previous.items() if key not in ('images', 'sourceSha')} ==
            {key: value for key, value in manifest.items() if key not in ('images', 'sourceSha')},
            'DEV_UPDATE_CONFIGURATION_CHANGE_FORBIDDEN')


def descriptor(request):
    return {key: request[key] for key in BASE_FIELDS}


def load_inputs(cloud, target, request):
    previous = load_previous(cloud, target, request)
    receipts = image_receipts(cloud, request)
    manifest = copy.deepcopy(previous)
    manifest.update(sourceSha=request['candidate'], images={key: value for record in receipts for key, value in record['images'].items()})
    manifest = validate(manifest, release=True)
    image_only(previous, manifest)
    if request['operation'] not in ('prepare', 'inspect'):
        saved = validate(read_json(cloud, RECEIPTS + request['candidate'] + '/manifest.json',
                                  request['manifestGeneration'], request['manifestSha256']), release=True)
        require(saved == manifest, 'DEV_UPDATE_PREPARED_MANIFEST_CHANGED')
    return previous, manifest, receipts


def require_guarded_source(name, candidate, error='DEV_DRAWING_REOPEN_MERGE_REQUIRED'):
    api = image_ops.source_api(candidate)
    if name == drawing.REOPEN_PROOF:
        require(environment_github.is_drawing_reopen_merge(api, candidate), error)
        return
    require(environment_github.is_mobile_feedback_merge(api, candidate), error)
    actual = image_ops.feedback_marker(api, candidate)
    if actual == drawing.APPROVED_PROOF:
        approved.reviewed()
    require(actual == name, 'DEV_DRAWING_RELEASE_EVIDENCE_REQUIRED')


def verify_design_predecessor(cloud, previous):
    """Reconcile the actual owner-reviewed #287 promotion and its immutable private generation."""
    source = drawing.DESIGN_PREVIOUS
    key = source + '/promote-verified.json'
    require(cloud.receipt_generation(key) == drawing.PREVIOUS_PROMOTE_GENERATION,
            'DEV_DESIGN_PREDECESSOR_PROMOTION_GENERATION_CHANGED')
    record = read_json(cloud, RECEIPTS + key, drawing.PREVIOUS_PROMOTE_GENERATION)
    stage_key = source + '/stage-verified.json'
    require(cloud.receipt_generation(stage_key) == drawing.PREVIOUS_STAGE_GENERATION,
            'DEV_DESIGN_PREDECESSOR_STAGE_GENERATION_CHANGED')
    staged = read_json(cloud, RECEIPTS + stage_key, drawing.PREVIOUS_STAGE_GENERATION, drawing.PREVIOUS_STAGE_DIGEST)
    require(staged.get('status') == 'DEV_UPDATE_STAGED' and staged.get('run') == drawing.PREVIOUS_STAGE_RUN
            and staged.get('source') == source and staged.get('inputs') == record.get('inputs')
            and staged.get('manifestGeneration') == drawing.DESIGN_PREVIOUS_GENERATION
            and staged.get('manifestSha256') == drawing.DESIGN_PREVIOUS_MANIFEST,
            'DEV_DESIGN_PREDECESSOR_STAGE_CHANGED')
    receipt = release.validate_receipt(previous, staged.get('receipt'))
    traffic = {c: {drawing.revision_name(previous, c): 100} for c in release.ORDER}
    require(drawing.marker(receipt, source) == drawing.FEEDBACK_PROOF
            and all(receipt['candidate'][c]['revision'] in traffic[c] and
                    receipt['candidate'][c]['revision'] not in receipt['before'][c]['traffic'] and
                    receipt['candidate'][c]['traffic'] == receipt['before'][c]['traffic'] for c in release.ORDER),
            'DEV_DESIGN_PREDECESSOR_STAGED_REVISIONS_CHANGED')
    require(record.get('status') == 'DEV_UPDATE_PROMOTED' and record.get('source') == source
            and record.get('run') == drawing.PREVIOUS_PROMOTE_RUN and isinstance(record.get('inputs'), dict)
            and record['inputs'].get('candidate') == source
            and record.get('manifestGeneration') == drawing.DESIGN_PREVIOUS_GENERATION
            and record.get('manifestSha256') == drawing.DESIGN_PREVIOUS_MANIFEST == fingerprint(previous)
            and record.get('stageRunId') == drawing.PREVIOUS_STAGE_RUN and record.get('stageSha256') == drawing.PREVIOUS_STAGE_DIGEST
            and record.get('rollbackAfterPromotionAllowed') is False and record.get('paidAIVerified') is False
            and drawing.qualified(record.get('ciEvidence'), source) == drawing.FEEDBACK_PROOF
            and record.get('result') == dev_stage_revision.traffic_result(previous, 'promote', traffic, 'candidate-serving-awaiting-acceptance'),
            'DEV_DESIGN_PREDECESSOR_PROMOTION_CHANGED')
    run = image_ops.github('actions/runs/' + drawing.PREVIOUS_PROMOTE_RUN)
    require(str(run.get('id')) == drawing.PREVIOUS_PROMOTE_RUN and run.get('path') == WORKFLOW_PATH
            and run.get('event') == 'workflow_dispatch' and run.get('run_attempt') == 1
            and run.get('head_branch') == 'main' and run.get('head_sha') == source
            and run.get('status') == 'completed' and run.get('conclusion') == 'success'
            and run.get('repository', {}).get('id') == run.get('head_repository', {}).get('id') == 1458033181
            and run.get('actor', {}).get('id') == 362406375 and run.get('actor', {}).get('login') == 'jems-dev-plan-initiator[bot]'
            and run.get('display_title') == f'DEV update promote {source} on {source}',
            'DEV_DESIGN_PREDECESSOR_PROMOTION_RUN_CHANGED')
    protected.verify_owner_review(drawing.PREVIOUS_PROMOTE_RUN, environment=ENVIRONMENT)


def verify_baseline(previous, cloud, *, drawing_release=False):
    existing = release.preflight(previous, cloud, verify_source=False)
    require(all(service(component) in existing for component in release.ORDER), 'DEV_UPDATE_EXISTING_SERVICES_REQUIRED')
    for component in release.ORDER:
        if drawing_release:
            drawing.before_stage(cloud, previous, component)
            continue
        state = release.verify_service(previous, component, release.describe(previous, cloud, component))
        release.verify_access(previous, cloud, component)
        for revision in state['traffic']:
            release.inspect_revision(previous, cloud, component, revision, exact_image=True)


def synthetic_recovery_pin():
    enrollment = environment_github.dev_feedback.SYNTHETIC_STAGE_RECOVERY_CHECKPOINT
    require(isinstance(enrollment, tuple) and len(enrollment) == 4,
            'DEV_SYNTHETIC_RECOVERY_NOT_ENROLLED')
    return {'generation': enrollment[2], 'sha256': enrollment[3]}


def is_synthetic_recovery(request):
    return (request['candidate'] == synthetic_recovery.CANDIDATE
            and request['source'] != request['candidate'])


def bind_stage(cloud, request, manifest, previous, fetch=None, *, current_proof=None):
    fetch = fetch or image_ops.github
    path = request['candidate'] + '/stage-verified.json'
    record = read_json(cloud, RECEIPTS + path, request['stageGeneration'], request['stageSha256'])
    require(record.get('status') == 'DEV_UPDATE_STAGED' and record.get('inputs') == descriptor(request)
            and record.get('run') == request['stageRunId'] and record.get('manifestGeneration') == request['manifestGeneration']
            and record.get('manifestSha256') == request['manifestSha256']
            and record.get('rollbackAfterPromotionAllowed') is False, 'DEV_UPDATE_STAGE_BINDING_MISMATCH')
    run = fetch('actions/runs/' + request['stageRunId'])
    require(str(run.get('id')) == request['stageRunId'] and run.get('path') == WORKFLOW_PATH
            and run.get('head_sha') == record.get('source') and run.get('head_branch') == 'main'
            and run.get('event') == 'workflow_dispatch' and run.get('run_attempt') == 1
            and run.get('status') == 'completed' and run.get('conclusion') == 'success'
            and run.get('repository', {}).get('id') == run.get('head_repository', {}).get('id') == 1458033181
            and str(run.get('actor', {}).get('id')) == request['actorId']
            and run.get('actor', {}).get('login') == request['actor']
            and run.get('display_title') == f"DEV update stage {request['candidate']} on {record['source']}",
            'DEV_UPDATE_SUCCESSFUL_STAGE_RUN_REQUIRED')
    protected.verify_owner_review(request['stageRunId'], environment=ENVIRONMENT)
    if request['candidate'] == recovery.CANDIDATE:
        recovery.bind_recovery(cloud, request, record, read_json=read_json)
    receipt = release.validate_receipt(manifest, record.get('receipt'))
    synthetic = isinstance(record.get('ciEvidence'), dict) and record['ciEvidence'].get('syntheticPrivacyRelease') == request['candidate']
    if is_synthetic_recovery(request):
        require(synthetic and 'syntheticRecovery' in record,
                'DEV_SYNTHETIC_RECOVERY_PROMOTION_EVIDENCE_CHANGED')
    if synthetic:
        require(request['operation'] == 'promote' and current_proof == record['ciEvidence']
                and run.get('head_sha') == request['source'], 'DEV_SYNTHETIC_STAGE_PROOF_CHANGED')
        bind_reopen_prepare(cloud, request, manifest, current_proof)
        if is_synthetic_recovery(request):
            synthetic_recovery.bind(cloud, request, manifest, previous, record, current_proof,
                                    pin=synthetic_recovery_pin(), read_json=read_json)
        else:
            require('syntheticRecovery' not in record, 'DEV_SYNTHETIC_STAGE_PROOF_CHANGED')
    drawing_stage = drawing.qualified(record.get('ciEvidence'), request['candidate'])
    require(drawing.marker(receipt, request['candidate']) == drawing_stage,
            'DEV_DRAWING_STAGE_PROVENANCE_CHANGED')
    if drawing_stage in drawing.GUARDED_PROOFS:
        if drawing_stage == drawing.APPROVED_PROOF:
            approved.require_receipt(record)
        require(request['operation'] == 'rollback' or record['ciEvidence'] == current_proof,
                'DEV_DRAWING_STAGE_PROVENANCE_CHANGED')
        bind_reopen_prepare(cloud, request, manifest, record['ciEvidence'])
        for component in release.ORDER:
            before = receipt['before'][component]
            name = drawing.baseline_revision(previous, component)
            if drawing_stage == drawing.APPROVED_PROOF:
                approved.match_service(component, before)
            require(before['revision'] == name and before['traffic'] == {name: 100},
                    'DEV_DRAWING_SERVING_BASELINE_CHANGED')
    if request['candidate'] == approved_recovery.CANDIDATE:
        require(drawing_stage == drawing.APPROVED_PROOF, 'DEV_DRAWING_RELEASE_EVIDENCE_REQUIRED')
        approved_recovery.bind(cloud, request, manifest, record, read_json=read_json)
    elif drawing_stage:
        drawing.bind_intent(cloud, request, record, manifest, read_json=read_json)
    require(receipt['previousManifestSha256'] == fingerprint(previous) and receipt['configChange'] is False,
            'DEV_UPDATE_STAGE_BASELINE_MISMATCH')
    return receipt


def bind_reopen_prepare(cloud, request, manifest, proof):
    key = request['candidate'] + '/'
    def read_current(name):
        path = key + name + '.json'
        generation = cloud.receipt_generation(path)
        require(generation is not None, 'DEV_DRAWING_PREPARE_EVIDENCE_REQUIRED')
        return read_json(cloud, RECEIPTS + path, generation)
    prepared = read_current('prepared')
    if drawing.marker(proof, request['candidate']) == drawing.APPROVED_PROOF:
        approved.require_receipt(prepared)
    require(prepared.get('status') == 'DEV_UPDATE_PREPARED' and prepared.get('inputs') == descriptor(request)
            and prepared.get('ciEvidence') == proof and prepared.get('rollbackAfterPromotionAllowed') is False
            and prepared.get('manifestGeneration') == cloud.receipt_generation(key + 'manifest.json') == request['manifestGeneration']
            and prepared.get('manifestSha256') == fingerprint(manifest) == request['manifestSha256'],
            'DEV_DRAWING_PREPARED_MANIFEST_CHANGED')
    intent = {k: v for k, v in prepared.items() if k != 'manifestGeneration'}
    require(read_current('prepare-intent') == {**intent, 'status': 'DEV_UPDATE_PREPARE_STARTED'},
            'DEV_DRAWING_PREPARE_INTENT_CHANGED')


def observe_services(cloud, target, request, *, reopen=False, baseline=None, objects=None):
    previous = load_previous(cloud, target, request)
    if reopen:
        name = drawing.predecessor_marker(request['previousCandidate'])
        drawing.verify_baseline_input(request, previous, name)
        if name == drawing.DESIGN_PROOF:
            verify_design_predecessor(cloud, previous)
    generation = cloud.receipt_generation(request['candidate'] + '/manifest.json')
    manifest = None
    if generation is not None:
        manifest = validate(read_json(cloud, RECEIPTS + request['candidate'] + '/manifest.json', generation), release=True)
        image_only(previous, manifest)
        require(manifest['sourceSha'] == request['candidate'], 'DEV_UPDATE_OBSERVED_MANIFEST_MISMATCH')
    recovery_inspect = is_synthetic_recovery(request)
    if recovery_inspect:
        require(isinstance(baseline, dict) and set(baseline) == set(release.ORDER)
                and generation == synthetic_recovery.MANIFEST_GENERATION and manifest is not None and fingerprint(manifest) == synthetic_recovery.MANIFEST_SHA
                and fingerprint(previous) == synthetic_recovery.PREVIOUS_SHA,
                'DEV_SYNTHETIC_RECOVERY_EXACT_RELEASE_REQUIRED')
    services = {}
    for component in release.ORDER:
        try:
            raw = release.describe(previous, cloud, component)
            if reopen:
                before = baseline.get(component) if isinstance(baseline, dict) else None
                services[component] = drawing.inspect_service(cloud, manifest, previous, component, before, raw, objects)
                continue
            if recovery_inspect:
                services[component] = synthetic_recovery.inspect_service(cloud, manifest, previous, component,
                                                                          baseline[component], raw, objects)
                continue
            observed = release.verify_service(previous, component, raw, exact_image=False)
            release.verify_access(previous, cloud, component)
            def identity(image):
                return ('baseline' if image == previous['images'][component] else
                        'candidate' if manifest and image == manifest['images'][component] else 'unknown')
            traffic = {}
            for revision, percent in observed['traffic'].items():
                evidence = release.inspect_revision(previous, cloud, component, revision)
                traffic[revision] = {'percent': percent, 'image': evidence['image'], 'identity': identity(evidence['image']),
                                     'runtimeSha256': evidence['runtimeSha256']}
            services[component] = {'configurationAndAccessVerified': True, 'latestRevision': observed['revision'],
                                   'latestImage': observed['image'], 'latestIdentity': identity(observed['image']),
                                   'traffic': traffic}
        except planner.PLAN_ERRORS as error:
            services[component] = {'configurationAndAccessVerified': False, 'errorType': type(error).__name__}
            if recovery_inspect:
                services[component]['check'] = failure_report(error)['check']
    return services


def execute(cloud, target, request, proof=None):
    # Provider preflight can read the verified #321 history. Only the separate
    # provider controller may execute those phases, even after registration.
    if request['candidate'] == synthetic_recovery.CANDIDATE:
        require(request['operation'] not in image_ops.PROVIDER_READ_OPERATIONS,
                'DEV_INTERRUPTED_PROMOTION_PHASE_FORBIDDEN')
    cloud.verify_target()
    key = request['candidate'] + '/'
    phase = request['operation']
    forward = image_ops.interrupted_promotion_request(request)
    if forward:
        require(phase in ('promote', 'inspect'), 'DEV_INTERRUPTED_PROMOTION_PHASE_FORBIDDEN')
    if phase == 'inspect':
        objects = {}
        baseline = None
        expected_proof = drawing.predecessor_marker(request['previousCandidate'])
        reopen = expected_proof is not None
        if reopen:
            require_guarded_source(expected_proof, request['candidate'])
        names = ('prepare-intent', 'manifest', 'prepared', 'stage-intent', 'stage-verified',
                 'promote-intent', 'promote-verified', 'rollback-intent', 'rollback-verified')
        if request['candidate'] in (recovery.CANDIDATE, approved_recovery.CANDIDATE):
            names += (recovery.RECOVERY_INTENT,)
        if is_synthetic_recovery(request):
            names += (synthetic_recovery.INTENT,)
        if forward:
            names += (forward_promotion.INTENT,)
        if request['candidate'] == approved_recovery.CANDIDATE:
            names += (approved_recovery.APP_INTENT,)
        for name in names:
            generation = cloud.receipt_generation(key + name + '.json')
            if generation is not None:
                digest = None
                if name == 'stage-intent' and is_synthetic_recovery(request):
                    pin = synthetic_recovery_pin()
                    require(generation == pin['generation'], 'DEV_SYNTHETIC_RECOVERY_ORIGINAL_GENERATION_CHANGED')
                    digest = pin['sha256']
                value = read_json(cloud, RECEIPTS + key + name + '.json', generation, digest)
                objects[name] = {'generation': generation, 'sha256': planner.digest(value)}
                if name != 'manifest' and (reopen or drawing.marker(value.get('ciEvidence'), request['candidate']) in drawing.GUARDED_PROOFS):
                    require(reopen and value.get('inputs') == descriptor(request), 'DEV_UPDATE_OBSERVED_INTENT_MISMATCH')
                    if expected_proof == drawing.APPROVED_PROOF:
                        approved.require_receipt(value)
                    if not name.startswith('rollback-'):
                        require(drawing.qualified(value.get('ciEvidence'), request['candidate']) == expected_proof,
                                'DEV_DRAWING_RELEASE_EVIDENCE_REQUIRED')
                if name == 'stage-intent':
                    require(value.get('inputs') == descriptor(request), 'DEV_UPDATE_OBSERVED_INTENT_MISMATCH')
                    baseline = value.get('before')
                    if reopen:
                        require(value.get('status') == 'DEV_UPDATE_STAGE_STARTED' and isinstance(baseline, dict)
                                and set(baseline) == set(release.ORDER), 'DEV_DRAWING_STAGE_INTENT_CHANGED')
        return {'status': 'DEV_UPDATE_OBSERVED', 'candidate': request['candidate'], 'objects': objects,
                'savedBaseline': baseline, 'services': observe_services(cloud, target, request, reopen=reopen, baseline=baseline, objects=objects),
                'retryAuthorized': False,
                'recovery': RECOVERY_POLICY}
    previous, manifest, receipts = load_inputs(cloud, target, request)
    drawing_release = drawing.qualified(proof, request['candidate'])
    synthetic = isinstance(proof, dict) and proof.get('syntheticPrivacyRelease') == request['candidate']
    if is_synthetic_recovery(request):
        require(synthetic and phase in ('stage', 'promote'), 'DEV_SYNTHETIC_RECOVERY_EXACT_RELEASE_REQUIRED')
    if synthetic:
        require(request['operation'] in ('prepare', 'stage', 'promote')
                and (request['source'] == request['candidate'] or
                     (request['operation'] in ('stage', 'promote') and is_synthetic_recovery(request)))
                and request['previousCandidate'] == synthetic_recovery.PREVIOUS
                and request['previousManifestKind'] == 'update'
                and request['previousManifestGeneration'] == '1796424270155484'
                and request['previousManifestSha256'] == fingerprint(previous) == synthetic_recovery.PREVIOUS_SHA
                and previous['budget'] == {'expiresAt': 1, 'totalMicroUsd': 1,
                    'maxJobMicroUsd': 1, 'maxCoachTurnMicroUsd': 1}
                and not manifest['generationEnabled']
                and manifest['coachEnvironment'].get('FACTORY_PREMIUM_BUILDER_APPROVED') in (None, 'false'),
                'DEV_SYNTHETIC_DORMANT_BASELINE_REQUIRED')
        if phase == 'stage':
            bind_reopen_prepare(cloud, request, manifest, proof)
    expected_proof = drawing.predecessor_marker(request['previousCandidate'])
    forward_stage = phase == 'stage' and request['candidate'] == approved_recovery.CANDIDATE
    if forward_stage:
        require(drawing_release == drawing.APPROVED_PROOF, 'DEV_DRAWING_RELEASE_EVIDENCE_REQUIRED')
    if drawing_release == drawing.APPROVED_PROOF:
        approved.reviewed()
        if phase in ('prepare', 'stage') and not forward_stage:
            approved.verify_capture(cloud, target, image_ops.source_api(approved.APPLICATION))
    if phase != 'rollback' and (expected_proof or drawing_release in drawing.GUARDED_PROOFS):
        require(drawing_release in drawing.GUARDED_PROOFS,
                'DEV_DRAWING_RELEASE_EVIDENCE_REQUIRED')
        require_guarded_source(drawing_release, request['candidate'])
    if drawing_release:
        drawing.verify_baseline_input(request, previous, drawing_release)
        if drawing_release == drawing.DESIGN_PROOF:
            verify_design_predecessor(cloud, previous)
        if drawing_release in drawing.GUARDED_PROOFS and phase == 'stage':
            bind_reopen_prepare(cloud, request, manifest, proof)
    elif phase != 'rollback' and request['previousCandidate'] == dev_stage_revision.CANDIDATE:
        # An incomplete proof of the new release must never choose the historical stage/traffic behavior.
        require(not environment_github.is_drawing_save_merge(environment_github.GitHub(), request['candidate']),
                'DEV_DRAWING_RELEASE_EVIDENCE_REQUIRED')
    evidence = {'source': request['source'], 'run': request['run'], 'inputs': descriptor(request),
                'ciEvidence': proof, 'rollbackAfterPromotionAllowed': False,
                'recoveryPolicy': RECOVERY_POLICY, 'paidAIVerified': False}
    if drawing_release == drawing.APPROVED_PROOF or (phase == 'rollback' and expected_proof == drawing.APPROVED_PROOF):
        evidence['designBaselineSha256'] = approved.reviewed()['sha256']
    if phase == 'prepare':
        verify_baseline(previous, cloud, drawing_release=drawing_release)
        release.verify_build_receipts(manifest, cloud, receipts)
        image_ops.verify_update_candidate(request)
        cloud.append(key + 'prepare-intent.json', {**evidence, 'status': 'DEV_UPDATE_PREPARE_STARTED',
                                                 'manifestSha256': fingerprint(manifest)})
        generation = cloud.append(key + 'manifest.json', manifest)
        cloud.append(key + 'prepared.json', {**evidence, 'status': 'DEV_UPDATE_PREPARED',
                                            'manifestGeneration': generation, 'manifestSha256': fingerprint(manifest)})
        return {'status': 'DEV_UPDATE_PREPARED', 'candidate': request['candidate'],
                'manifestGeneration': generation, 'manifestSha256': fingerprint(manifest),
                'runtimeMutations': 0}
    evidence.update(manifestGeneration=request['manifestGeneration'], manifestSha256=request['manifestSha256'])
    if forward:
        require(synthetic and not drawing_release, 'DEV_SYNTHETIC_RECOVERY_EXACT_RELEASE_REQUIRED')
        if 'reservedControllerCI' in proof:
            return reserved_completion.complete(cloud, request, manifest, previous, receipts, evidence, read_json=read_json)
        return forward_promotion.complete(cloud, request, manifest, previous, receipts, evidence, read_json=read_json)
    if phase == 'stage':
        if synthetic and is_synthetic_recovery(request):
            return synthetic_recovery.complete(cloud, request, manifest, previous, receipts, evidence,
                                               pin=synthetic_recovery_pin(), read_json=read_json)
        if forward_stage:
            return approved_recovery.complete(cloud, request, manifest, previous, receipts, evidence, read_json=read_json)
        if request['candidate'] == recovery.CANDIDATE:
            return recovery.reconcile_stage(cloud, request, manifest, previous, receipts, evidence, read_json=read_json)
        def reserve(snapshot):
            image_ops.verify_update_candidate(request)
            return cloud.append(key + 'stage-intent.json', {**evidence, 'status': 'DEV_UPDATE_STAGE_STARTED', **snapshot})
        if drawing_release:
            receipt = drawing.stage(manifest, cloud, previous, receipts, reserve=reserve, proof=drawing_release)
            image_ops.verify_update_candidate(request)
        else:
            receipt = release.stage(manifest, cloud, previous, receipts, reserve=reserve)
        record = {**evidence, 'status': 'DEV_UPDATE_STAGED', 'receipt': receipt}
        generation = cloud.append(key + 'stage-verified.json', record)
        return {'status': record['status'], 'candidate': request['candidate'], 'stageRunId': request['run'],
                'stageGeneration': generation, 'stageSha256': planner.digest(record),
                'rollbackAfterPromotionAllowed': False, 'recoveryPolicy': RECOVERY_POLICY}
    receipt = bind_stage(cloud, request, manifest, previous, current_proof=proof)
    stage_marker = drawing.marker(receipt, request['candidate'])
    if phase == 'rollback' and (stage_marker or expected_proof or request['previousCandidate'] == dev_stage_revision.CANDIDATE):
        api = environment_github.GitHub()
        if expected_proof or stage_marker in drawing.GUARDED_PROOFS:
            drawing_release = expected_proof or stage_marker
            require(drawing_release == stage_marker, 'DEV_DRAWING_STAGE_SOURCE_CHANGED')
            require_guarded_source(drawing_release, request['candidate'], 'DEV_DRAWING_STAGE_SOURCE_CHANGED')
        elif environment_github.is_drawing_save_merge(api, request['candidate']):
            drawing_release = drawing.PROOF
        if drawing_release:
            require(environment_github.reviewed_dev_repair(api, request['candidate']), 'DEV_DRAWING_RETIREMENT_UNVERIFIED')
            drawing.verify_baseline_input(request, previous, drawing_release)
            if drawing_release == drawing.DESIGN_PROOF:
                verify_design_predecessor(cloud, previous)
    require(drawing_release == stage_marker, 'DEV_DRAWING_STAGE_SOURCE_CHANGED')
    require(cloud.receipt_generation(key + 'rollback-intent.json') is None, 'DEV_UPDATE_STAGE_ALREADY_RETIRED')
    if phase == 'rollback':
        require(cloud.receipt_generation(key + 'promote-intent.json') is None,
                'DEV_UPDATE_POST_PROMOTION_ROLLBACK_FORBIDDEN')
        for component in release.ORDER:
            observed = release.verify_service(manifest, component, release.describe(manifest, cloud, component))
            require(observed['traffic'] == receipt['before'][component]['traffic'],
                    'DEV_UPDATE_TRAFFIC_CHANGED_REQUIRES_FORWARD_RECOVERY')
    else:
        image_ops.verify_update_candidate(request)
    # This create-only latch blocks a repeated or uncertain partial traffic transition.
    def reserve_traffic():
        cloud.append(key + phase + '-intent.json', {**evidence, 'status': 'DEV_UPDATE_' + phase.upper() + '_STARTED',
                                                   'stageRunId': request['stageRunId'], 'stageSha256': request['stageSha256']})
    if synthetic and is_synthetic_recovery(request):
        require(phase == 'promote', 'DEV_SYNTHETIC_RECOVERY_PROMOTION_ONLY')
        result = dev_stage_revision.promote(cloud, manifest, previous, receipt, receipts,
                                           observe=synthetic_recovery.candidate, reserve=reserve_traffic,
                                           verify_generations=True)
    elif drawing_release or request['candidate'] == recovery.CANDIDATE:
        if not drawing_release:
            reserve_traffic()
        operation = dev_stage_revision.promote if phase == 'promote' else dev_stage_revision.retire
        observer = {'observe': drawing.observed_target, 'reserve': reserve_traffic} if drawing_release else {}
        if drawing_release and phase == 'promote':
            observer['verify_generations'] = True
        result = operation(cloud, manifest, previous, receipt, receipts, **observer)
    else:
        reserve_traffic()
        result = release.traffic(manifest, cloud, receipt, phase == 'rollback',
                                 previous=previous if synthetic else None, receipts=receipts)
    if drawing_release or is_synthetic_recovery(request):
        if phase == 'promote':
            image_ops.verify_update_candidate(request)
        else:
            protected.current_main(request['source'])
    record = {**evidence, 'status': 'DEV_UPDATE_' + ('PROMOTED' if phase == 'promote' else 'STAGE_RETIRED'),
              'result': result, 'stageRunId': request['stageRunId'], 'stageSha256': request['stageSha256']}
    generation = cloud.append(key + phase + '-verified.json', record)
    return {'status': record['status'], 'candidate': request['candidate'], 'receiptGeneration': generation,
            'rollbackAfterPromotionAllowed': False, 'authenticatedJourneysVerified': False,
            'recoveryPolicy': RECOVERY_POLICY}


class Cloud(image_ops.Cloud):
    def __init__(self, target, request):
        super().__init__(target, account=ACCOUNT, receipts=RECEIPTS)
        self.request = request

    def verify_effective_access(self):
        # Read-only permission probes are an early diagnostic; actual metadata,
        # source, image and mutation readbacks remain mandatory independently.
        for component in release.ORDER:
            endpoint = (f"https://run.googleapis.com/v2/projects/{self.target['projectId']}/locations/"
                        f"{self.target['region']}/services/{service(component)}:testIamPermissions")
            needed = {'run.services.get', 'run.services.getIamPolicy', 'run.services.update'}
            denied = {'run.services.delete', 'run.services.setIamPolicy'}
            result = access.Cloud.iam_request(self, endpoint, 'POST', {'permissions': sorted(needed | denied)})
            require(set(result.get('permissions', [])) == needed, 'DEV_UPDATE_EFFECTIVE_SERVICE_ACCESS_MISMATCH')
            endpoint = (f"https://iam.googleapis.com/v1/projects/{self.target['projectId']}/serviceAccounts/"
                        f"{account(self.target, component)}:testIamPermissions")
            result = access.Cloud.iam_request(self, endpoint, 'POST',
                                              {'permissions': ['iam.serviceAccounts.actAs', 'iam.serviceAccounts.getAccessToken']})
            require(set(result.get('permissions', [])) == {'iam.serviceAccounts.actAs'},
                    'DEV_UPDATE_EFFECTIVE_RUNTIME_IDENTITY_ACCESS_MISMATCH')
        previous = load_previous(self, self.target, self.request)
        for suffix in required_secrets(previous):
            endpoint = (f"https://secretmanager.googleapis.com/v1/projects/{self.target['projectNumber']}/"
                        f"secrets/jems-dev-{suffix}:testIamPermissions")
            needed = {'secretmanager.versions.get'}
            denied = {'secretmanager.versions.access', 'secretmanager.versions.add', 'secretmanager.secrets.setIamPolicy'}
            result = access.Cloud.iam_request(self, endpoint, 'POST', {'permissions': sorted(needed | denied)})
            require(set(result.get('permissions', [])) == needed, 'DEV_UPDATE_EFFECTIVE_SECRET_ACCESS_MISMATCH')
        endpoint = f"https://cloudresourcemanager.googleapis.com/v3/projects/{self.target['projectNumber']}:testIamPermissions"
        needed = {'resourcemanager.projects.get'}
        denied = {'resourcemanager.projects.setIamPolicy', 'cloudbuild.builds.create', 'run.services.create',
                  'iam.serviceAccounts.setIamPolicy', 'secretmanager.versions.access'}
        result = access.Cloud.iam_request(self, endpoint, 'POST', {'permissions': sorted(needed | denied)})
        require(set(result.get('permissions', [])) == needed, 'DEV_UPDATE_EFFECTIVE_PROJECT_ACCESS_MISMATCH')
        # The public API has bucket context only. It cannot prove conditional
        # object-prefix permissions. Exact policy review, generation-pinned
        # reads and create-if-absent writes supply that separate evidence.
        needed = {'storage.buckets.get'}
        denied = {'storage.buckets.setIamPolicy', 'storage.buckets.update', 'storage.buckets.delete',
                  'storage.objects.delete', 'storage.objects.update'}
        query = urllib.parse.urlencode([('permissions', permission) for permission in sorted(needed | denied)])
        endpoint = f'https://storage.googleapis.com/storage/v1/b/{planner.BUCKET}/iam/testPermissions?{query}'
        result = access.Cloud.iam_request(self, endpoint, 'GET')
        require(set(result.get('permissions', [])) == needed, 'DEV_UPDATE_EFFECTIVE_BUCKET_ACCESS_MISMATCH')

    def append(self, name, value):
        if image_ops.interrupted_promotion_request(self.request):
            require(self.request['operation'] == 'promote'
                    and name in (synthetic_recovery.key(forward_promotion.INTENT), synthetic_recovery.key('promote-verified')),
                    'DEV_INTERRUPTED_PROMOTION_RECEIPT_FORBIDDEN')
        return super().append(name, value)

    def run(self, *args, before_forward_write=None):
        forward = image_ops.interrupted_promotion_request(self.request)
        if before_forward_write is not None:
            require(forward and args[:3] == ('run', 'services', 'update-traffic'),
                    'DEV_INTERRUPTED_PROMOTION_MUTATION_FORBIDDEN')
        if args[:3] in (('run', 'services', 'update'), ('run', 'services', 'update-traffic')):
            if forward:
                require(callable(before_forward_write) and self.request['operation'] == 'promote'
                        and args == ('run', 'services', 'update-traffic', service('app'), '--region', self.target['region'],
                                     '--to-revisions', synthetic_recovery.name('app') + '=100'),
                        'DEV_INTERRUPTED_PROMOTION_MUTATION_FORBIDDEN')
            require(args[3] in {service(c) for c in release.ORDER}, 'DEV_UPDATE_MUTATION_TARGET_FORBIDDEN')
            require(self.request['operation'] in ('stage', 'promote'), 'DEV_UPDATE_MUTATION_PHASE_FORBIDDEN')
            if args[2] == 'update':
                require(self.request['operation'] == 'stage' and len(args) == 11
                        and args[4:7] == ('--region', self.target['region'], '--image')
                        and args[8:10] == ('--no-traffic', '--revision-suffix'), 'DEV_UPDATE_IMAGE_ONLY_COMMAND_REQUIRED')
            else:
                require(self.request['operation'] == 'promote' and len(args) == 8
                        and args[4:7] == ('--region', self.target['region'], '--to-revisions'),
                        'DEV_UPDATE_TRAFFIC_ONLY_COMMAND_REQUIRED')
            image_ops.verify_update_candidate(self.request)
            if forward:
                before_forward_write()
        else:
            allowed = (('projects', 'describe'), ('iam', 'service-accounts', 'describe'),
                       ('iam', 'service-accounts', 'keys', 'list'), ('run', 'services', 'list'),
                       ('run', 'services', 'describe'), ('run', 'services', 'get-iam-policy'),
                       ('run', 'revisions', 'describe'), ('iap', 'web', 'get-iam-policy'),
                       ('secrets', 'versions', 'describe'), ('artifacts', 'docker', 'images', 'describe'),
                       ('builds', 'describe'))
            require(any(args[:len(prefix)] == prefix for prefix in allowed), 'DEV_UPDATE_CLOUD_COMMAND_FORBIDDEN')
        return super().run(*args)


# Public workflow reports must not emit raw exceptions, provider payloads,
# private manifests, or credentials. Map only known constant checks.
SAFE_RUNTIME_FAILURES = {
    'DEV image differs from reviewed digest': 'DEV_UPDATE_IMAGE_DIGEST_MISMATCH',
    'DEV prior revision no longer ready': 'DEV_UPDATE_PRIOR_REVISION_NOT_READY',
    'DEV service not ready': 'DEV_UPDATE_SERVICE_NOT_READY',
    'DEV reconciliation is incomplete': 'DEV_UPDATE_RECONCILIATION_INCOMPLETE',
    'DEV service changed while staging': 'DEV_UPDATE_SERVICE_CHANGED_DURING_STAGE',
    'DEV traffic changed while staging': 'DEV_UPDATE_TRAFFIC_CHANGED_DURING_STAGE',
    'DEV config drift: exact expected environment required': 'DEV_UPDATE_ENVIRONMENT_DRIFT',
    'DEV mounted secret/version drift': 'DEV_UPDATE_SECRET_REFERENCE_DRIFT',
    'DEV prior configuration differs; explicit previous manifest required': 'DEV_UPDATE_BASELINE_CONFIG_CHANGED',
    'Concrete ready DEV revision required': 'DEV_UPDATE_READY_REVISION_MISSING',
    'DEV revision identity mismatch': 'DEV_UPDATE_REVISION_IDENTITY_MISMATCH',
    'DEV runtime image must be an isolated immutable digest': 'DEV_UPDATE_RUNTIME_DIGEST_INVALID',
    'DEV_DRAWING_PREPARED_MANIFEST_CHANGED': 'DEV_DRAWING_PREPARED_MANIFEST_CHANGED',
    'DEV_DRAWING_PREPARE_INTENT_CHANGED': 'DEV_DRAWING_PREPARE_INTENT_CHANGED',
    'DEV_DRAWING_PREPARE_EVIDENCE_REQUIRED': 'DEV_DRAWING_PREPARE_EVIDENCE_REQUIRED',
    'DEV_SYNTHETIC_DORMANT_BASELINE_REQUIRED': 'DEV_SYNTHETIC_DORMANT_BASELINE_REQUIRED',
    'DEV_UPDATE_EFFECTIVE_SERVICE_ACCESS_MISMATCH': 'DEV_UPDATE_EFFECTIVE_SERVICE_ACCESS_MISMATCH',
    'DEV_UPDATE_EFFECTIVE_RUNTIME_IDENTITY_ACCESS_MISMATCH': 'DEV_UPDATE_EFFECTIVE_RUNTIME_IDENTITY_ACCESS_MISMATCH',
    'DEV_UPDATE_EFFECTIVE_SECRET_ACCESS_MISMATCH': 'DEV_UPDATE_EFFECTIVE_SECRET_ACCESS_MISMATCH',
    'DEV_UPDATE_EFFECTIVE_PROJECT_ACCESS_MISMATCH': 'DEV_UPDATE_EFFECTIVE_PROJECT_ACCESS_MISMATCH',
    'DEV_UPDATE_EFFECTIVE_BUCKET_ACCESS_MISMATCH': 'DEV_UPDATE_EFFECTIVE_BUCKET_ACCESS_MISMATCH',
}


# Only these reviewed fixed messages may leave private runtime diagnostics.
SAFE_RECOVERY_CHECKS = {
    'DEV_DRAWING_FINAL_SPEC_GENERATION_CHANGED',
    'DEV_DRAWING_TRAFFIC_GENERATION_UNVERIFIED',
    'DEV_RECOVERY_BASELINE_CHANGED',
    'DEV_RECOVERY_BASELINE_SERVICE_CHANGED',
    'DEV_RECOVERY_CANDIDATE_REVISION_IDENTITY_CHANGED',
    'DEV_RECOVERY_CANDIDATE_REVISION_NOT_READY',
    'DEV_RECOVERY_CANDIDATE_REVISION_UNAVAILABLE',
    'DEV_RECOVERY_CANDIDATE_RUNTIME_CHANGED',
    'DEV_RECOVERY_CANDIDATE_SUPERSEDED',
    'DEV_RECOVERY_FINAL_TRAFFIC_CHANGED',
    'DEV_RECOVERY_HISTORICAL_JOB_CHANGED',
    'DEV_RECOVERY_HISTORICAL_RUN_CHANGED',
    'DEV_RECOVERY_HISTORICAL_STEP_CHANGED',
    'DEV_RECOVERY_MANIFEST_CHANGED',
    'DEV_RECOVERY_PROMOTION_BASELINE_CHANGED',
    'DEV_RECOVERY_PROMOTION_READBACK_CHANGED',
    'DEV_RECOVERY_RESOLVED_IMAGE_CHANGED',
    'DEV_RECOVERY_RESOURCE_VERSION_REQUIRED',
    'DEV_RECOVERY_RETIREMENT_READBACK_CHANGED',
    'DEV_RECOVERY_SERVICES_REQUIRED',
    'DEV_RECOVERY_SERVICE_VERSION_CHANGED',
    'DEV_RECOVERY_SERVING_REVISION_CHANGED',
    'DEV_RECOVERY_STAGED_GENERATION_CHANGED',
    'DEV_RECOVERY_STAGED_REVISION_CHANGED',
    'DEV_RECOVERY_TEMPLATE_REVISION_CHANGED',
    'DEV_RECOVERY_TRAFFIC_CHANGED',
    'DEV_SYNTHETIC_RECOVERY_BASELINE_CHANGED',
    'DEV_SYNTHETIC_RECOVERY_BASELINE_CHANGED_BEFORE_WRITE',
    'DEV_SYNTHETIC_RECOVERY_CANDIDATE_CHANGED_BEFORE_SEAL',
    'DEV_SYNTHETIC_RECOVERY_CANDIDATE_GENERATION_CHANGED',
    'DEV_SYNTHETIC_RECOVERY_EXACT_RELEASE_REQUIRED',
    'DEV_SYNTHETIC_RECOVERY_INDEPENDENT_INTENT_PIN_REQUIRED',
    'DEV_SYNTHETIC_RECOVERY_LATCH_CHANGED',
    'DEV_SYNTHETIC_RECOVERY_MANIFEST_CHANGED',
    'DEV_SYNTHETIC_RECOVERY_NOT_ENROLLED',
    'DEV_SYNTHETIC_RECOVERY_ORIGINAL_GENERATION_CHANGED',
    'DEV_SYNTHETIC_RECOVERY_PREPARE_CHANGED',
    'DEV_SYNTHETIC_RECOVERY_PREPARE_INTENT_CHANGED',
    'DEV_SYNTHETIC_RECOVERY_PREPARE_REQUIRED',
    'DEV_SYNTHETIC_RECOVERY_PROMOTION_EVIDENCE_CHANGED',
    'DEV_SYNTHETIC_RECOVERY_PROMOTION_RESERVATION_CHANGED',
    'DEV_SYNTHETIC_RECOVERY_PROMOTION_SOURCE_CHANGED',
    'DEV_SYNTHETIC_RECOVERY_PROMOTION_VERSION_CHANGED',
    'DEV_SYNTHETIC_RECOVERY_RESERVATION_REQUIRED',
    'DEV_SYNTHETIC_RECOVERY_SERVICES_REQUIRED',
    'DEV_SYNTHETIC_RECOVERY_SERVICE_REPLACED',
    'DEV_SYNTHETIC_RECOVERY_STAGE_INTENT_CHANGED',
    'DEV_SYNTHETIC_RECOVERY_STAGE_ONLY',
    'DEV_SYNTHETIC_RECOVERY_UNEXPECTED_CANDIDATE_EXISTS',
    'DEV_SYNTHETIC_RECOVERY_UNTOUCHED_SERVICE_CHANGED',
    'DEV_SYNTHETIC_STAGE_PROOF_CHANGED',
    'DEV_SYNTHETIC_STAGE_RECOVERY_CONTROLLER_REQUIRED',
    'DEV_UPDATE_OBJECT_DIGEST_MISMATCH',
    'DEV_PROMOTION_INCIDENT_INTENT_CHANGED',
    'DEV_PROMOTION_INCIDENT_JOB_CHANGED',
    'DEV_PROMOTION_INCIDENT_LATCH_CHANGED',
    'DEV_PROMOTION_INCIDENT_LOG_TOO_LARGE',
    'DEV_PROMOTION_INCIDENT_OBSERVATION_CHANGED',
    'DEV_PROMOTION_INCIDENT_REQUEST_CHANGED',
    'DEV_PROMOTION_INCIDENT_RUN_CHANGED',
    'DEV_PROMOTION_INCIDENT_STAGE_CHANGED',
    'DEV_PROMOTION_INCIDENT_STEP_CHANGED',
    'DEV_PROMOTION_INCIDENT_TERMINAL_CHANGED',
    'DEV_PROMOTION_INCIDENT_TRAFFIC_CHANGED',
    'INTERRUPTED_PROMOTION_CHECKPOINT_LINEAGE_CHANGED',
    'INTERRUPTED_PROMOTION_ENROLLMENT_REQUIRED',
    'INTERRUPTED_PROMOTION_OWNER_MERGE_REQUIRED',
    'INTERRUPTED_PROMOTION_PREPARED_FILES_CHANGED',
    'INTERRUPTED_PROMOTION_PROTECTED_CHECK_REQUIRED',
    'INTERRUPTED_PROMOTION_PR_CHANGED',
    'INTERRUPTED_PROMOTION_REGISTRATION_FILES_CHANGED',
    'INTERRUPTED_PROMOTION_REGISTRATION_REQUIRED',
    'INTERRUPTED_PROMOTION_REVIEWED_TREE_REQUIRED',
    'INTERRUPTED_PROMOTION_STAGED_SOURCE_REQUIRED',
    'INTERRUPTED_PROMOTION_STATIC_HOLD_UNVERIFIED',
    'INTERRUPTED_PROMOTION_UNIQUE_PR_REQUIRED',
    'INTERRUPTED_PROMOTION_CONTRACTS_REQUIRED',
    'DEV_FORWARD_EXACT_REQUEST_REQUIRED',
    'DEV_FORWARD_INSPECTED_REVISION_CHANGED',
    'DEV_FORWARD_INSPECTED_TRAFFIC_CHANGED',
    'DEV_FORWARD_INSPECTION_CHANGED',
    'DEV_FORWARD_LIVE_STATE_CHANGED',
    'DEV_FORWARD_PROMOTION_SEAL_CHANGED',
    'DEV_FORWARD_RESERVATION_CHANGED',
    'DEV_FORWARD_RESERVATION_REQUIRED',
    'DEV_FORWARD_REVIEWED_SUFFIX_CHANGED',
    'DEV_FORWARD_SERVICE_SET_CHANGED',
    'DEV_FORWARD_TRAFFIC_ALLOCATION_CHANGED',
    'DEV_FORWARD_TRAFFIC_ORDER_CHANGED',
    'DEV_INTERRUPTED_PROMOTION_CONTROLLER_REQUIRED',
    'DEV_INTERRUPTED_PROMOTION_PHASE_FORBIDDEN',
    'DEV_INTERRUPTED_PROMOTION_MUTATION_FORBIDDEN',
    'DEV_INTERRUPTED_PROMOTION_RECEIPT_FORBIDDEN',
}


SAFE_GITHUB_READ_CHECK = re.compile(
    r'GITHUB_API_(?:HTTP_[1-5][0-9]{2}(?:_RATE_LIMIT)?(?:_RESET_[0-9]{1,10})?'
    r'(?:_RETRY_AFTER_[0-9]{1,8})?|TRANSPORT_FAILED|RESPONSE_INVALID|JSON_INVALID|TIMEOUT)'
    r'(?:_READ_(?:BRANCHES|COMMITS|COMPARE|PULLS|ENVIRONMENTS|DEPLOYMENTS|REPOSITORY|'
    r'GIT_(?:COMMITS|TREES|BLOBS)|ACTIONS_(?:WORKFLOWS|JOBS|RUNS|ARTIFACTS)))?'
)


def failure_report(error):
    if isinstance(error, planner.PlanStageFailure):
        # The outer planner intentionally discards arbitrary exception text from
        # its safe check. Recover only exact reviewed static messages here.
        check = error.check or SAFE_RUNTIME_FAILURES.get(str(error))
        error_type = error.error_type
    else:
        check = getattr(error, 'check', None) or SAFE_RUNTIME_FAILURES.get(str(error))
        error_type = type(error).__name__
    if check is None and str(error) in ('CI_RUN_EXPIRED', 'CI_ARTIFACT_PROVENANCE_MISMATCH',
            'CI_RECEIPT_ARTIFACT_CHANGED', 'DEV_RESERVED_PREFLIGHT_STEP_CHANGED',
            'DEV_RESERVED_PREFLIGHT_RUN_CHANGED', 'DEV_FEEDBACK_RESERVED_ARCHIVE_CHANGED'):
        check = str(error)
    if check is None and str(error) in SAFE_RECOVERY_CHECKS:
        check = str(error)
    if check is None and error_type in ('GitHubError', 'GitHubHTTPError') and SAFE_GITHUB_READ_CHECK.fullmatch(str(error)):
        check = str(error)
    # Retain the prior transport's redaction rule for already-safe categories.
    check = check if isinstance(check, str) and re.fullmatch(r'[A-Z_0-9]{5,100}', check) else error_type
    report = {'status': 'DEV_UPDATE_STOPPED', 'stage': getattr(error, 'stage', None),
              'check': check, 'retryAuthorized': False}
    if (isinstance(error, planner.PlanStageFailure) and error.stage == 'image_only_update'
            and isinstance(error.command_operation, str) and error.command_operation in planner.RUNTIME_COMMAND_LABELS):
        report['command'] = error.command_operation
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preflight', action='store_true')
    args = parser.parse_args()
    try:
        with planner.plan_stage('protected_update_source'):
            request = context(os.environ)
            target = planner.target(os.environ.get('DEV_PROJECT_NUMBER'))
            protected.verify_owner_review(request['run'], environment=ENVIRONMENT)
            proof = qualify_source(request)
            if request['operation'] not in ('rollback', 'inspect'):
                image_ops.fetch_candidate(request['candidate'])
            if request['operation'] in ('prepare', 'stage') and drawing.APPROVED_PROOF in proof:
                # The baseline recheck reproduces the earlier build's archives from its exact Git blobs.
                image_ops.fetch_candidate(approved.APPLICATION)
        if args.preflight:
            return 0
        with planner.plan_stage('update_credentials'):
            planner.credentials(os.environ, target, provider_name=PROVIDER, account=ACCOUNT, mode='runtime_update')
            cloud = Cloud(target, request)
        with planner.plan_stage('image_only_update'):
            if request['operation'] not in ('rollback', 'inspect'):
                with planner.plan_stage('update_effective_access'):
                    cloud.verify_effective_access()
            result = execute(cloud, target, request, proof)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (planner.PlanStageFailure, *planner.PLAN_ERRORS, ci_evidence.EvidenceError, environment_github.GitHubError) as error:
        print(json.dumps(failure_report(error)), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
