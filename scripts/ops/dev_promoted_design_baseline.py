#!/usr/bin/env python3
"""Read-only capture and independent recheck of the promoted #292 DEV baseline."""
import argparse
from datetime import datetime, timedelta
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

import dev_runtime_update as update
from dev_contract import valid_image

g = update.environment_github
f = g.dev_feedback
require = update.require
APPLICATION = f.APPROVED_PREDECESSOR
CONTROLLER = '6cb2fae81844001054134e660293149df19aa68d'
ACTOR = 'jems-dev-plan-initiator[bot]'
ACTOR_ID = '362406375'
WORKFLOW_ID = 435399373
PHASES = {'prepare': 'prepared', 'stage': 'stage-verified', 'promote': 'promote-verified'}
OBJECTS = ('prepare-intent', 'manifest', 'prepared', 'stage-intent', 'stage-verified', 'promote-intent', 'promote-verified')


def protected_release(api):
    # Reuse the protected #292, #293 and #295 tree, PR, synchronization and reread checks.
    original, application = f.approved_checkpoint(g, api)
    record, _ = f.approved_control(g, api, CONTROLLER, original, application)
    require(record['base']['sha'] == APPLICATION, 'DEV_BASELINE_CONTROL_CHANGED')


def generations(cloud):
    def generation(name):
        return cloud.receipt_generation(f'{APPLICATION}/{name}.json')
    require(all(generation(name) is None for name in ('rollback-intent', 'rollback-verified')),
            'DEV_BASELINE_RETIRED')
    result = {name: generation(name) for name in OBJECTS}
    require(all(isinstance(value, str) and re.fullmatch(update.GENERATION, value) for value in result.values()),
            'DEV_BASELINE_SEALED_OBJECT_REQUIRED')
    return result


def verify_run(phase, run_id, fetch):
    require(isinstance(run_id, str) and re.fullmatch(update.GENERATION, run_id), 'DEV_BASELINE_RUN_REQUIRED')
    run = fetch('actions/runs/' + run_id)
    require(run.get('id') == int(run_id) and run.get('path') == update.WORKFLOW_PATH
            and run.get('workflow_id') == WORKFLOW_ID and run.get('event') == 'workflow_dispatch'
            and type(run.get('run_attempt')) is int and run['run_attempt'] == 1
            and run.get('head_branch') == 'main' and run.get('head_sha') == CONTROLLER
            and run.get('status') == 'completed' and run.get('conclusion') == 'success'
            and all(run.get(key, {}).get('id') == g.REPOSITORY_ID and
                    run[key].get('full_name') == g.REPOSITORY for key in ('repository', 'head_repository'))
            and all(run.get(key, {}).get('id') == int(ACTOR_ID) and run[key].get('login') == ACTOR
                    for key in ('actor', 'triggering_actor'))
            and run.get('display_title') == f'DEV update {phase} {APPLICATION} on {CONTROLLER}',
            'DEV_BASELINE_ORIGINAL_RUN_CHANGED')
    update.protected.verify_owner_review(run_id, environment=update.ENVIRONMENT)


def live_services(cloud, manifest, previous, receipt):
    services = {}
    for component in update.release.ORDER:
        old, staged = receipt['before'][component], receipt['candidate'][component]
        baseline = update.drawing.revision_name(previous, component)
        changed = previous['images'][component] != manifest['images'][component]
        revision = update.drawing.revision_name(manifest, component) if changed else baseline
        require(old['revision'] == baseline and old['traffic'] == staged['traffic'] == {baseline: 100}
                and staged['revision'] == revision and staged['image'] == manifest['images'][component],
                'DEV_BASELINE_STAGED_REVISION_CHANGED')
        raw = update.release.describe(manifest, cloud, component)
        live = update.release.verify_service(manifest, component, raw)
        direct = update.dev_stage_revision.candidate_revision(cloud, manifest, component, revision)
        version = update.dev_stage_revision.resource_version(raw['metadata'])
        require(raw['status'].get('latestCreatedRevisionName') == live['revision'] == revision
                and raw['spec']['template'].get('metadata', {}).get('name') in (None, revision)
                and live['traffic'] == {revision: 100} and direct == staged['candidateRevision']
                and direct['runtimeSha256'] == live['runtimeSha256']
                and version['uid'] == staged['resourceVersion']['uid'] == old['resourceVersion']['uid']
                and (int(live['generation']) > int(staged['generation']) if changed
                     else live['generation'] == staged['generation']),
                'DEV_BASELINE_CURRENT_SERVICE_CHANGED')
        update.release.verify_access(manifest, cloud, component)
        services[component] = {'revision': revision, 'image': direct['image'], 'runtimeSha256': direct['runtimeSha256'],
                               'uid': version['uid'], 'generation': live['generation'], 'traffic': live['traffic']}
    return services


def capture(cloud, target, api, *, fetch=None):
    fetch = fetch or update.image_ops.github
    cloud.verify_target()
    protected_release(api)
    initial = generations(cloud)
    objects, references = {}, {}
    for name, generation in initial.items():
        raw = cloud.read(f'{update.RECEIPTS}{APPLICATION}/{name}.json', generation, 100_000)
        value = json.loads(raw)
        require(isinstance(value, dict) and raw == update.planner.canonical(value), 'DEV_BASELINE_OBJECT_CHANGED')
        objects[name] = value
        references[name] = {'generation': generation, 'sha256': hashlib.sha256(raw).hexdigest()}

    prepared, stage, promoted = (objects[name] for name in PHASES.values())
    runs = {phase: objects[name].get('run') for phase, name in PHASES.items()}
    require(all(isinstance(run, str) for run in runs.values()) and len(set(runs.values())) == len(PHASES), 'DEV_BASELINE_DISTINCT_RUNS_REQUIRED')
    for phase, run_id in runs.items():
        verify_run(phase, run_id, fetch)
    proof = prepared.get('ciEvidence')
    require(update.drawing.qualified(proof, APPLICATION) == update.drawing.DESIGN_PROOF
            and all(row.get('ciEvidence') == proof and row.get('source') == CONTROLLER
                    and row.get('paidAIVerified') is False and row.get('rollbackAfterPromotionAllowed') is False
                    for row in (prepared, stage, promoted)), 'DEV_BASELINE_EVIDENCE_CHANGED')
    base = prepared.get('inputs')
    require(isinstance(base, dict) and base.get('candidate') == APPLICATION, 'DEV_BASELINE_APPLICATION_CHANGED')
    request = {**update.parse_request(json.dumps(base), 'prepare'), 'source': CONTROLLER, 'operation': 'promote',
               'actor': ACTOR, 'actorId': ACTOR_ID, 'run': runs['promote'], 'stageRunId': runs['stage'],
               'stageGeneration': initial['stage-verified'], 'stageSha256': references['stage-verified']['sha256'],
               'manifestGeneration': initial['manifest'], 'manifestSha256': references['manifest']['sha256']}
    previous, manifest, images = update.load_inputs(cloud, target, request)
    update.drawing.verify_baseline_input(request, previous, update.drawing.DESIGN_PROOF)
    update.verify_design_predecessor(cloud, previous)
    update.release.verify_build_receipts(manifest, cloud, images)
    # Includes the original prepare/stage intents, immutable stage generation, manifest and exact CI proof.
    receipt = update.bind_stage(cloud, request, manifest, previous, fetch=fetch, current_proof=proof)
    common = {key: value for key, value in stage.items() if key not in ('status', 'run', 'receipt')}
    intent = {**common, 'run': runs['promote'], 'stageRunId': runs['stage'], 'stageSha256': request['stageSha256']}
    require(objects['promote-intent'] == {**intent, 'status': 'DEV_UPDATE_PROMOTE_STARTED'},
            'DEV_BASELINE_PROMOTION_INTENT_CHANGED')
    services = live_services(cloud, manifest, previous, receipt)
    traffic = {component: state['traffic'] for component, state in services.items()}
    result = update.dev_stage_revision.traffic_result(manifest, 'promote', traffic, 'candidate-serving-awaiting-acceptance')
    require(promoted == {**intent, 'status': 'DEV_UPDATE_PROMOTED', 'result': result},
            'DEV_BASELINE_PROMOTION_RECEIPT_CHANGED')
    protected_release(api)
    for phase, run_id in runs.items():
        verify_run(phase, run_id, fetch)
    require(generations(cloud) == initial and live_services(cloud, manifest, previous, receipt) == services,
            'DEV_BASELINE_CHANGED_DURING_CAPTURE')
    return {'version': 1, 'kind': 'promoted-design-dev-baseline', 'application': APPLICATION, 'controller': CONTROLLER,
            'projectId': manifest['projectId'], 'region': manifest['region'], 'runs': runs,
            'objects': references, 'services': services}


EXEC_STEP = 'Execute one reviewed phase and preserve private write-ahead evidence'
STEP_WAIT_SECONDS = 30 * 60
STEP_POLL_SECONDS = 30


def original_job(phase, run, fetch):
    verify_run(phase, run, fetch)
    page = fetch(f'actions/runs/{run}/attempts/1/jobs?per_page=100')
    jobs = page['jobs']
    require(isinstance(jobs, list) and len(jobs) == page['total_count'] <= 2, 'DEV_BASELINE_JOB_CHANGED')
    matches = [job for job in jobs if job.get('name') == 'update']
    require(len(matches) == 1, 'DEV_BASELINE_JOB_CHANGED')
    job = matches[0]
    require(type(job.get('id')) is int and job['id'] > 0 and job.get('run_id') == int(run)
            and job.get('run_attempt') == 1 and job.get('head_sha') == CONTROLLER
            and job.get('status') == 'completed' and job.get('conclusion') == 'success'
            and job.get('html_url') == f'https://github.com/{g.REPOSITORY}/actions/runs/{run}/job/{job["id"]}',
            'DEV_BASELINE_JOB_CHANGED')
    return job


def reviewed_job(phase, run, fetch, *, step_deadline=None):
    observed = None
    while True:
        job = original_job(phase, run, fetch)
        identity = (job['id'], job['started_at'], job['completed_at'])
        require(observed in (None, identity), 'DEV_BASELINE_JOB_CHANGED')
        rows = job.get('steps')
        require(isinstance(rows, list) and all(isinstance(row, dict) and isinstance(row.get('name'), str)
                                               for row in rows), 'DEV_BASELINE_STEP_CHANGED')
        matches = [row for row in rows if row['name'] == EXEC_STEP]
        require(len(matches) <= 1, 'DEV_BASELINE_STEP_CHANGED')
        if matches:
            step = matches[0]
            status, conclusion = step.get('status'), step.get('conclusion')
            if status == 'completed' and conclusion == 'success':
                if step.get('started_at') is not None and step.get('completed_at') is not None:
                    return job, step
            else:
                require(status in ('pending', 'queued', 'in_progress', 'completed') and conclusion is None,
                        'DEV_BASELINE_STEP_CHANGED')

        # Actions may publish the successful job before all of its native step records.
        require(step_deadline is not None, 'DEV_BASELINE_NATIVE_STEP_PENDING')
        remaining = step_deadline - time.monotonic()
        require(remaining > 0, 'DEV_BASELINE_NATIVE_STEP_INCOMPLETE')
        if observed is None:
            print(json.dumps({'status': 'DEV_BASELINE_WAITING_FOR_NATIVE_STEP', 'phase': phase,
                              'run': run, 'job': job['id']}), file=sys.stderr, flush=True)
        observed = identity
        time.sleep(min(STEP_POLL_SECONDS, remaining))


def github_report(phase, run, fetch, log_reader, *, step_deadline=None):
    job, step = reviewed_job(phase, run, fetch, step_deadline=step_deadline)
    raw = log_reader(job['id'])
    require(len(raw) <= 2_000_000, 'DEV_BASELINE_JOB_LOG_TOO_LARGE')
    start, end = (datetime.fromisoformat(step[key]) for key in ('started_at', 'completed_at'))
    require(start.utcoffset() == end.utcoffset() == timedelta(0) and start <= end, 'DEV_BASELINE_STEP_CHANGED')
    reports = []
    commands = 0
    for line in raw.decode('utf-8-sig').splitlines():
        stamp, _, content = line.partition(' ')
        if not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+Z', stamp):
            continue
        # Job metadata has second precision while the append-only job log has fractional seconds.
        if not start <= datetime.fromisoformat(stamp) < end + timedelta(seconds=1):
            continue
        if content == '##[group]Run python3 scripts/ops/dev_runtime_update.py':
            commands += 1
        if commands == 1 and content.startswith('{'):
            reports.append(json.loads(content))
    require(commands == 1 and len(reports) == 1 and reports[0].get('candidate') == APPLICATION, 'DEV_BASELINE_EXECUTION_REPORT_CHANGED')
    return reports[0], {'run': run, 'job': str(job['id'])}, job


def actions_log(job):
    return update.planner.command(['gh', 'api', f'repos/{g.REPOSITORY}/actions/jobs/{job}/logs'])


def observed_services(inspect, references, target):
    services = {}
    require(set(inspect['services']) == set(inspect['savedBaseline']) == set(update.release.ORDER),
            'DEV_BASELINE_INSPECTION_CHANGED')
    for component, live in inspect['services'].items():
        old = inspect['savedBaseline'][component]
        version = live['resourceVersion']
        revision, image = live['latestRevision'], live['latestImage']
        serving = live['traffic'][revision]
        changed = image != old['image']
        identity = 'candidate' if changed else 'baseline'
        prior_name = update.service(component) + '-d' + update.drawing.DESIGN_PREVIOUS[:8] + update.drawing.DESIGN_PREVIOUS_MANIFEST[:8]
        name = (update.service(component) + '-d' + APPLICATION[:8] + references['manifest']['sha256'][:8]
                if changed else prior_name)
        require(live['configurationAndAccessVerified'] is True and live['latestIdentity'] == serving['identity'] == identity
                and set(live['traffic']) == {name} and revision == name and type(serving['percent']) is int
                and serving['percent'] == 100 and serving['image'] == image and valid_image(target, component, image)
                and re.fullmatch(update.DIGEST, serving['runtimeSha256'])
                and old['revision'] == prior_name and old['traffic'] == {prior_name: 100}
                and isinstance(version['uid'], str) and version['uid'] and version['uid'] == old['resourceVersion']['uid']
                and re.fullmatch(update.GENERATION, version['generation'])
                and (int(version['generation']) > int(old['generation']) if changed
                     else version['generation'] == old['generation']), 'DEV_BASELINE_INSPECTION_CHANGED')
        services[component] = {'revision': revision, 'image': image, 'runtimeSha256': serving['runtimeSha256'],
                               'uid': version['uid'], 'generation': version['generation'], 'traffic': {revision: 100}}
    return services


def export_github(runs, api, fetch=None, log_reader=None, *, step_deadline=None):
    fetch = fetch or update.image_ops.github
    log_reader = log_reader or actions_log
    protected_release(api)
    require(set(runs) == set(PHASES) | {'inspect'} and len(set(runs.values())) == 4, 'DEV_BASELINE_DISTINCT_RUNS_REQUIRED')
    reports, provenance = {}, {}
    end = None
    for phase in (*PHASES, 'inspect'):
        row, provenance[phase], job = github_report(phase, runs[phase], fetch, log_reader, step_deadline=step_deadline)
        started, ended = (datetime.fromisoformat(job[key]) for key in ('started_at', 'completed_at'))
        require(started.utcoffset() == ended.utcoffset() == timedelta(0) and started <= ended
                and (end is None or end <= started), 'DEV_BASELINE_PHASE_ORDER_CHANGED')
        end = ended
        reports[phase] = row
    prepared, stage, promoted, inspected = (reports[name] for name in (*PHASES, 'inspect'))
    refs = inspected['objects']
    require(inspected.get('status') == 'DEV_UPDATE_OBSERVED' and inspected.get('retryAuthorized') is False
            and set(refs) == set(OBJECTS)
            and all(set(ref) == {'generation', 'sha256'} and re.fullmatch(update.GENERATION, ref['generation'])
                    and re.fullmatch(update.DIGEST, ref['sha256']) for ref in refs.values()), 'DEV_BASELINE_INSPECTION_CHANGED')
    require(prepared.get('status') == 'DEV_UPDATE_PREPARED'
            and type(prepared.get('runtimeMutations')) is int and prepared['runtimeMutations'] == 0
            and refs['manifest'] == {'generation': prepared['manifestGeneration'], 'sha256': prepared['manifestSha256']}
            and stage.get('status') == 'DEV_UPDATE_STAGED' and stage.get('stageRunId') == runs['stage']
            and stage.get('rollbackAfterPromotionAllowed') is False
            and refs['stage-verified'] == {'generation': stage['stageGeneration'], 'sha256': stage['stageSha256']}
            and promoted.get('status') == 'DEV_UPDATE_PROMOTED' and promoted['receiptGeneration'] == refs['promote-verified']['generation']
            and promoted['rollbackAfterPromotionAllowed'] is False and promoted['authenticatedJourneysVerified'] is False,
            'DEV_BASELINE_SEALED_PHASE_CHANGED')
    target = update.planner.target(update.planner.PROJECT_NUMBER)
    services = observed_services(inspected, refs, target)
    record = {'version': 1, 'kind': 'promoted-design-dev-baseline', 'application': APPLICATION, 'controller': CONTROLLER,
              'projectId': target['projectId'], 'region': target['region'], 'runs': {p: runs[p] for p in PHASES},
              'objects': refs, 'services': services}
    protected_release(api)
    for phase, run in runs.items():
        verify_run(phase, run, fetch)
    return {'baseline': record, 'sha256': update.planner.digest(record), 'githubJobs': provenance}


def verify_reviewed_references(report, expected_digest, fetch):
    require(set(report) == {'baseline', 'sha256', 'githubJobs'} and
            report['sha256'] == expected_digest == update.planner.digest(report['baseline']) and
            set(report['githubJobs']) == set(PHASES) | {'inspect'}, 'DEV_REVIEWED_BASELINE_CHANGED')
    # Logs may have expired following protected review. The original run, job, approval and
    # sealed receipt readbacks remain independently verifiable without a historical log download.
    for phase, ref in report['githubJobs'].items():
        job, _ = reviewed_job(phase, ref['run'], fetch)
        require(ref == {'run': ref['run'], 'job': str(job['id'])} and
                (phase == 'inspect' or ref['run'] == report['baseline']['runs'][phase]),
                'DEV_REVIEWED_BASELINE_CHANGED')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    export = actions.add_parser('export', help='Read four original GitHub Actions runs and their protected inspection.')
    for phase in (*PHASES, 'inspect'):
        export.add_argument('--' + phase, required=True, help='Original successful protected workflow run ID')
    verify = actions.add_parser('verify', help='Compare the reviewed export to fresh sealed objects and live DEV services.')
    verify.add_argument('reviewed', type=Path)
    verify.add_argument('--sha256', required=True, help='Baseline SHA-256 frozen in the separately reviewed control.')
    args = parser.parse_args()
    try:
        api = update.image_ops.source_api(APPLICATION)
        if args.action == 'export':
            report = export_github({p: getattr(args, p) for p in (*PHASES, 'inspect')}, api,
                                   step_deadline=time.monotonic() + STEP_WAIT_SECONDS)
        else:
            require(args.reviewed.stat().st_size <= 30_000, 'DEV_REVIEWED_BASELINE_CHANGED')
            reviewed = json.loads(args.reviewed.read_bytes())
            verify_reviewed_references(reviewed, args.sha256, update.image_ops.github)
            report = reviewed
            target = update.planner.target(os.environ.get('DEV_PROJECT_NUMBER'))
            update.planner.credentials(os.environ, target, provider_name=update.PROVIDER, account=update.ACCOUNT,
                                       mode='runtime_update')
            actual = capture(update.Cloud(target, {'operation': 'inspect'}), target, api)
            require(update.planner.canonical(report['baseline']) == update.planner.canonical(actual), 'DEV_REVIEWED_BASELINE_CHANGED')
        print(json.dumps(report, sort_keys=True))
        return 0
    except (g.GitHubError, update.ci_evidence.EvidenceError, *update.planner.PLAN_ERRORS) as error:
        check = str(error)
        print(json.dumps({'status': 'DEV_PROMOTION_BASELINE_UNVERIFIED',
                          'check': check if re.fullmatch(r'[A-Z_0-9]{5,100}', check) else type(error).__name__}),
              file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
