#!/usr/bin/env python3
"""Plan, submit once, and verify the isolated DEV candidate image builds."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from uuid import NAMESPACE_URL, uuid5

import dev_api_enablement as protected
import dev_foundation_plan as planner
import dev_images as images

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/environments'))
import github as environment_github
import ci_evidence

PR = 226
ENVIRONMENT = 'jems-dev-runtime-images'
WORKFLOW_PATH = f'.github/workflows/{ENVIRONMENT}.yml'
WORKFLOW = f'{planner.REPOSITORY}/{WORKFLOW_PATH}@refs/heads/main'
ACCOUNT = f'jems-dev-image-submit@{planner.PROJECT}.iam.gserviceaccount.com'
PROVIDER = 'github-dev-runtime-images'
RECEIPTS = 'runtime-images/'
GROUPS = {'app': ['app'], 'services': ['gateway', 'preview', 'coach', 'sandbox']}
PENDING = {'PENDING', 'QUEUED', 'WORKING'}
TERMINAL_FAILURES = {'FAILURE', 'INTERNAL_ERROR', 'TIMEOUT', 'CANCELLED', 'EXPIRED'}
FAILURE_TYPES = {'PUSH_FAILED', 'PUSH_IMAGE_NOT_FOUND', 'PUSH_NOT_AUTHORIZED',
                 'LOGGING_FAILURE', 'USER_BUILD_STEP', 'FETCH_SOURCE_FAILED'}
RETRY_FIELDS = {
    'runId': r'[1-9][0-9]{0,19}', 'operatorSource': r'[a-f0-9]{40}',
    'planRunId': r'[1-9][0-9]{0,19}', 'planSha256': r'[a-f0-9]{64}',
    'appSubmittedGeneration': r'[1-9][0-9]{0,19}', 'servicesSubmittedGeneration': r'[1-9][0-9]{0,19}',
    'servicesBuildId': images.UUID,
}
require = planner.require


def retry_request(raw):
    if not raw:
        return None
    require(len(raw) <= 1024, 'DEV_IMAGE_BAD_SERVICES_RETRY_INPUT')
    try:
        value = json.loads(raw)
    except ValueError:
        require(False, 'DEV_IMAGE_BAD_SERVICES_RETRY_INPUT')
    require(isinstance(value, dict) and set(value) == set(RETRY_FIELDS)
            and all(isinstance(value[key], str) and re.fullmatch(pattern, value[key])
                    for key, pattern in RETRY_FIELDS.items()), 'DEV_IMAGE_BAD_SERVICES_RETRY_INPUT')
    require(value['runId'] != value['planRunId'], 'DEV_IMAGE_DISTINCT_ORIGINAL_RUNS_REQUIRED')
    return value


def context(env, phase):
    protected.require_protected_workflow(env, WORKFLOW, 'DEV_IMAGE')
    source, candidate, run = (env.get(k, '') for k in ('DEV_IMAGE_SOURCE', 'DEV_IMAGE_CANDIDATE', 'GITHUB_RUN_ID'))
    require(bool(re.fullmatch(r'[a-f0-9]{40}', source)) and source == env.get('GITHUB_SHA') == env.get('GITHUB_WORKFLOW_SHA'),
            'DEV_IMAGE_OPERATOR_SOURCE_MISMATCH')
    require(bool(re.fullmatch(r'[a-f0-9]{40}', candidate)) and bool(re.fullmatch(r'[1-9][0-9]{0,19}', run)),
            'DEV_IMAGE_CANDIDATE_AND_RUN_REQUIRED')
    plan_run, sha = env.get('DEV_IMAGE_PLAN_RUN_ID', ''), env.get('DEV_IMAGE_PLAN_SHA256', '')
    if phase == 'plan':
        require(env.get('GITHUB_ACTOR') == env.get('GITHUB_TRIGGERING_ACTOR') == 'jzwyrzyk'
                and env.get('GITHUB_ACTOR_ID') == '356692244' and not plan_run and not sha,
                'DEV_IMAGE_OWNER_PLAN_REQUIRED')
        plan_run = run
    else:
        protected.dispatcher_actor(env, 'DEV_IMAGE')
        require(bool(re.fullmatch(r'[1-9][0-9]{0,19}', plan_run)) and plan_run != run
                and bool(re.fullmatch(r'[a-f0-9]{64}', sha)), 'DEV_IMAGE_EXACT_PLAN_APPROVAL_REQUIRED')
    request = {'source': source, 'candidate': candidate, 'run': run, 'planRun': plan_run, 'planSha256': sha}
    retry = retry_request(env.get('DEV_IMAGE_SERVICES_RETRY', ''))
    if retry:
        require(not {run, plan_run} & {retry['runId'], retry['planRunId']}, 'DEV_IMAGE_DISTINCT_RETRY_RUNS_REQUIRED')
        request['servicesRetry'] = retry
    return request


def github(path):
    return json.loads(planner.command(['gh', 'api', f'repos/{planner.REPOSITORY}/{path}']))


def candidate_record(pr, number=PR):
    require(isinstance(pr, dict), 'DEV_IMAGE_REVIEW_CANDIDATE_CHANGED')
    head, base = pr.get('head', {}), pr.get('base', {})
    require(type(pr.get('number')) is int and pr['number'] == number
            and isinstance(head, dict) and isinstance(base, dict)
            and isinstance(head.get('ref'), str) and head['ref'] and base.get('ref') == 'main'
            and (number != PR or head['ref'] == 'execution/coordinated-activation')
            and all(isinstance(value.get('sha'), str) and re.fullmatch(r'[a-f0-9]{40}', value['sha'])
                    and isinstance(value.get('repo'), dict) and value['repo'].get('id') == 1458033181
                    and value['repo'].get('full_name') == planner.REPOSITORY for value in (head, base)),
            'DEV_IMAGE_REVIEW_CANDIDATE_CHANGED')
    return {'state': pr.get('state'), 'draft': pr.get('draft'), 'merged': pr.get('merged'),
            'head': head['sha'], 'branch': head['ref'], 'base': base['sha'],
            'merge': pr.get('merge_commit_sha') if pr.get('state') == 'closed' else None}


def verify_merged_identity(request, current):
    require(current['state'] == 'closed' and current['draft'] is False and current['merged'] is True
            and current['merge'] == request['candidate'], 'DEV_IMAGE_REVIEW_CANDIDATE_CHANGED')
    merged = github(f"git/commits/{request['candidate']}")
    head = github(f"git/commits/{current['head']}")
    require(isinstance(merged, dict) and isinstance(head, dict)
            and merged.get('sha') == request['candidate'] and head.get('sha') == current['head']
            and isinstance(merged.get('parents'), list) and all(isinstance(p, dict) for p in merged['parents'])
            and [p.get('sha') for p in merged['parents']] == [current['base'], current['head']]
            and isinstance(merged.get('tree'), dict) and isinstance(head.get('tree'), dict)
            and isinstance(head['tree'].get('sha'), str)
            and re.fullmatch(r'[a-f0-9]{40}', head['tree']['sha'])
            and merged.get('tree', {}).get('sha') == head['tree']['sha'], 'DEV_IMAGE_MERGED_CANDIDATE_MISMATCH')
    comparison = github(f"compare/{request['candidate']}...{request['source']}")
    require(isinstance(comparison, dict) and comparison.get('status') in ('ahead', 'identical')
            and comparison.get('merge_base_commit', {}).get('sha') == request['candidate'],
            'DEV_IMAGE_CANDIDATE_NOT_IN_CURRENT_MAIN')


def verify_current(request):
    require(all(isinstance(request.get(key), str) and re.fullmatch(r'[a-f0-9]{40}', request[key])
                for key in ('source', 'candidate')), 'DEV_IMAGE_CANDIDATE_AND_SOURCE_REQUIRED')
    protected.current_main(request['source'])
    current = candidate_record(github(f'pulls/{PR}'))
    if current['state'] == 'open' and current['draft'] is True and current['merged'] is False:
        require(current['head'] == request['candidate'], 'DEV_IMAGE_REVIEW_CANDIDATE_CHANGED')
        kind = 'dev'
    else:
        verify_merged_identity(request, current)
        kind = 'release'
    require(candidate_record(github(f'pulls/{PR}')) == current, 'DEV_IMAGE_REVIEW_CANDIDATE_CHANGED')
    protected.current_main(request['source'])
    return kind


def current_main_application(request):
    # Keep the historical draft and exact merged #226 paths in their original
    # verifier. Only the live main tip is selectable for later application PRs.
    return (request['candidate'] == request['source']
            and request['candidate'] != environment_github.DEV_ONLY_MERGED_SOURCE)


def associated_pr(candidate):
    rows = github(f'commits/{candidate}/pulls?per_page=2')
    require(isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], dict)
            and rows[0].get('merge_commit_sha') == candidate
            and type(rows[0].get('number')) is int and rows[0]['number'] > 0
            and rows[0]['number'] != PR, 'DEV_IMAGE_UNIQUE_MERGED_PR_REQUIRED')
    return rows[0]['number']


def verify_update_candidate(request):
    if not current_main_application(request):
        return verify_current(request)
    candidate = request['candidate']
    require(isinstance(candidate, str) and re.fullmatch(r'[a-f0-9]{40}', candidate),
            'DEV_IMAGE_CANDIDATE_AND_SOURCE_REQUIRED')
    protected.current_main(candidate)
    number = associated_pr(candidate)
    current = candidate_record(github(f'pulls/{number}'), number)
    verify_merged_identity(request, current)
    # Require forward history from the original reviewed release, or from the
    # previous live candidate when the runtime update descriptor provides it.
    previous = request.get('previousCandidate', environment_github.DEV_ONLY_MERGED_SOURCE)
    require(isinstance(previous, str) and re.fullmatch(r'[a-f0-9]{40}', previous) and previous != candidate,
            'DEV_IMAGE_PRIOR_SOURCE_REQUIRED')
    comparison = github(f'compare/{previous}...{candidate}')
    require(comparison.get('status') == 'ahead' and comparison.get('merge_base_commit', {}).get('sha') == previous,
            'DEV_IMAGE_FORWARD_MERGE_REQUIRED')
    require(associated_pr(candidate) == number and candidate_record(github(f'pulls/{number}'), number) == current,
            'DEV_IMAGE_REVIEW_CANDIDATE_CHANGED')
    protected.current_main(candidate)
    return 'release'


def qualify_image_source(request):
    kind = verify_update_candidate(request)
    if current_main_application(request):
        api = environment_github.GitHub()
        policy = environment_github.required_checks(json.loads((ROOT / 'ops/github-main-ruleset.json').read_text()))
        require(environment_github.required_checks_pass(api, request['candidate'], policy),
                'DEV_IMAGE_REQUIRED_CHECKS_NOT_VERIFIED')
        proof = ci_evidence.verify_full_ci(api, request['candidate'], 'release')
        require(isinstance(proof, dict) and verify_update_candidate(request) == kind,
                'DEV_IMAGE_FULL_CI_NOT_VERIFIED')


def plan_creation_time(request, phase):
    run = github(f"actions/runs/{request['planRun']}")
    suffix = ' services-only retry' if request.get('servicesRetry') else ''
    require(str(run.get('id')) == request['planRun'] and run.get('path') == WORKFLOW_PATH
            and run.get('head_sha') == request['source'] and run.get('head_branch') == 'main'
            and run.get('event') == 'workflow_dispatch' and run.get('run_attempt') == 1
            and run.get('repository', {}).get('id') == run.get('head_repository', {}).get('id') == 1458033181
            and run.get('actor', {}).get('id') == 356692244 and run.get('actor', {}).get('login') == 'jzwyrzyk'
            and run.get('display_title') == f"DEV images plan {request['candidate']} on {request['source']}{suffix}"
            and (phase == 'plan' or (run.get('status') == 'completed' and run.get('conclusion') == 'success')),
            'DEV_IMAGE_APPROVED_PLAN_RUN_REQUIRED')
    created = datetime.fromisoformat(run['created_at'].replace('Z', '+00:00'))
    require(created.utcoffset() == timedelta(0), 'DEV_IMAGE_INVALID_PLAN_TIME')
    return created


def fetch_candidate(candidate):
    # Only protected scripts execute on the GitHub runner. Candidate bytes are
    # read directly from Git, without checking out their code or workflows.
    require(isinstance(candidate, str) and re.fullmatch(r'[a-f0-9]{40}', candidate), 'DEV_IMAGE_CANDIDATE_REQUIRED')
    planner.command(['git', 'fetch', '--no-tags', '--depth=1', 'origin', candidate], timeout=180)
    require(planner.command(['git', 'rev-parse', 'FETCH_HEAD']).decode().strip() == candidate,
            'DEV_IMAGE_FETCHED_CANDIDATE_MISMATCH')


def plan(target, request, created, root=ROOT):
    manifest = {**target, 'sourceSha': request['candidate']}
    retry = request.get('servicesRetry')
    builds = {}
    for name, selected in GROUPS.items():
        if retry and name != 'services':
            continue
        with tempfile.TemporaryDirectory(prefix='jems-dev-image-plan-') as directory:
            _, digest = images.reviewed_archive(root, Path(directory), manifest['sourceSha'], selected)
        operation = str(uuid5(NAMESPACE_URL, f"{planner.REPOSITORY}/{request['source']}/{request['candidate']}/{request['planRun']}/{name}"))
        builds[name] = {'operationId': operation, 'components': selected, 'sourceArchiveSha256': digest,
                        'recipe': images.recipe(manifest, selected, operation)}
    return {'version': 1, 'status': 'DEV_IMAGE_PLAN', 'target': target, 'operatorSource': request['source'],
            'candidate': manifest['sourceSha'], 'planRunId': request['planRun'], 'createdAt': created.isoformat(),
            'reviewBy': (created + timedelta(hours=1)).isoformat(), 'builds': builds,
            **({'servicesRetry': retry} if retry else {})}


def require_fresh(proposal, now):
    require(datetime.fromisoformat(proposal['createdAt']) <= now < datetime.fromisoformat(proposal['reviewBy']),
            'DEV_IMAGE_PLAN_EXPIRED')


class Cloud(protected.Cloud):
    def __init__(self, target, *, account=ACCOUNT, receipts=RECEIPTS):
        super().__init__(target, planner.account_token(account), account=account, receipts=receipts)

    def run(self, *args):
        return self.gcloud(*args)

    def append(self, name, value):
        # Cloud Build can outlast the first token. Use the same verified
        # credential source for each create-only receipt and its readback.
        self.headers['Authorization'] = 'Bearer ' + planner.account_token(self.identity)
        return super().append(name, value)

    def receipt_generation(self, name):
        name = self.receipts + name
        key = urllib.parse.quote(name, safe='')
        url = f'https://storage.googleapis.com/storage/v1/b/{planner.BUCKET}/o/{key}?fields=bucket,name,generation'
        request = urllib.request.Request(url, headers=self.headers)
        try:
            record = json.loads(planner.storage_response(self.opener, request, 4096))
        except planner.PlanCommandFailure as error:
            if str(error) == 'STORAGE_HTTP_404':
                return None
            raise
        require(isinstance(record, dict), 'DEV_IMAGE_BAD_RECOVERY_RECEIPT_GENERATION')
        generation = record.get('generation', '')
        require(record.get('name') == name and record.get('bucket') == planner.BUCKET
                and isinstance(generation, str) and re.fullmatch(r'[1-9][0-9]{0,19}', generation),
                'DEV_IMAGE_BAD_RECOVERY_RECEIPT_GENERATION')
        return generation


def verify_original_run(request):
    retry = request['servicesRetry']
    run = github(f"actions/runs/{retry['runId']}")
    title = (f"DEV images build {request['candidate']} on {retry['operatorSource']} "
             f"with plan {retry['planSha256']}")
    actor = run.get('actor', {})
    require(str(run.get('id')) == retry['runId'] and run.get('path') == WORKFLOW_PATH
            and run.get('head_sha') == retry['operatorSource'] and run.get('head_branch') == 'main'
            and run.get('event') == 'workflow_dispatch' and run.get('run_attempt') == 1
            and run.get('repository', {}).get('id') == run.get('head_repository', {}).get('id') == 1458033181
            and actor.get('id') == 362406375 and actor.get('login') == 'jems-dev-plan-initiator[bot]'
            and run.get('status') == 'completed' and run.get('conclusion') == 'failure'
            and run.get('display_title') == title, 'DEV_IMAGE_EXACT_FAILED_ORIGINAL_RUN_REQUIRED')
    plan_creation_time({'source': retry['operatorSource'], 'planRun': retry['planRunId'],
                        'candidate': request['candidate']}, 'build')
    protected.verify_owner_review(retry['runId'], environment=ENVIRONMENT)


def original_submission(cloud, manifest, retry, group):
    candidate = manifest['sourceSha']
    path = f'{RECEIPTS}{candidate}/{group}/submitted.json'
    receipt = json.loads(cloud.read(path, retry[group + 'SubmittedGeneration'], 100_000))
    operation = str(uuid5(NAMESPACE_URL, f"{planner.REPOSITORY}/{retry['operatorSource']}/{candidate}/{retry['planRunId']}/{group}"))
    require(images.validate_receipt(manifest, receipt) == GROUPS[group] and receipt.get('operationId') == operation
            and receipt.get('submitRunId') == retry['runId'] and receipt.get('planRunId') == retry['planRunId']
            and receipt.get('planSha256') == retry['planSha256'] and receipt.get('verified') is False
            and receipt.get('status') == 'submitted-awaiting-verification' and not receipt.get('images'),
            'DEV_IMAGE_ORIGINAL_SUBMISSION_MISMATCH')
    return receipt


def verify_retry_predecessor(cloud, manifest, retry, root):
    candidate = manifest['sourceSha']
    app_key = f'{candidate}/app/verified.json'
    services_key = f'{candidate}/services/'
    require(cloud.receipt_generation(services_key + 'verified.json') is None
            and cloud.receipt_generation(services_key + 'retry-1/intent.json') is None,
            'DEV_IMAGE_ALREADY_VERIFIED_OR_RETRY_RESERVED')
    original = original_submission(cloud, manifest, retry, 'services')
    require(original['buildId'] == retry['servicesBuildId'], 'DEV_IMAGE_ORIGINAL_BUILD_ID_MISMATCH')
    build = cloud.run('builds', 'describe', original['buildId'], '--region', manifest['region'])
    expected = images.recipe(manifest, GROUPS['services'], original['operationId'],
                             sandbox_buildkit=original.get('sandboxBuildKit', False))
    fields = {'status', 'pullTiming', 'timing', 'exitCode'}
    require(isinstance(build, dict), 'DEV_IMAGE_ORIGINAL_SANDBOX_STEP_FAILURE_REQUIRED')
    steps = build.get('steps', [])
    require(build.get('id') == original['buildId'] and build.get('projectId') == manifest['projectId']
            and build.get('status') == 'FAILURE'
            and all(build.get(key) == expected[key] for key in ('serviceAccount', 'images', 'tags'))
            and isinstance(steps, list) and all(isinstance(step, dict) for step in steps)
            and [{k: v for k, v in step.items() if k not in fields} for step in steps] == expected['steps']
            and [step.get('status') for step in steps] == ['SUCCESS', 'SUCCESS', 'SUCCESS', 'FAILURE'],
            'DEV_IMAGE_ORIGINAL_SANDBOX_STEP_FAILURE_REQUIRED')
    with tempfile.TemporaryDirectory(prefix='jems-dev-original-services-') as directory:
        _, archive_sha = images.reviewed_archive(root, Path(directory), candidate, GROUPS['services'])
    provenance = build.get('sourceProvenance', {})
    resolved = provenance.get('resolvedStorageSource', {})
    declared = build.get('source', {}).get('storageSource', {})
    hashes = provenance.get('fileHashes', {})
    require(archive_sha == original['sourceArchiveSha256']
            and resolved.get('bucket') == manifest['projectId'] + '-build-source'
            and isinstance(resolved.get('object'), str) and resolved['object'].startswith('source/')
            and bool(re.fullmatch(r'[1-9][0-9]*', str(resolved.get('generation', ''))))
            and all(declared.get(key) == resolved.get(key) for key in ('bucket', 'object'))
            and (not declared.get('generation') or str(declared['generation']) == str(resolved['generation']))
            and isinstance(hashes, dict) and len(hashes) == 1
            and any(entry.get('type') == 'SHA256' and images.matches_archive_sha256(entry.get('value'), archive_sha)
                    for entry in next(iter(hashes.values())).get('fileHash', [])),
            'DEV_IMAGE_ORIGINAL_SERVICES_SOURCE_PROVENANCE_REQUIRED')
    app = images.verify_existing_build(manifest, cloud, original_submission(cloud, manifest, retry, 'app'), root)
    generation = cloud.receipt_generation(app_key)
    if generation:
        require(json.loads(cloud.read(RECEIPTS + app_key, generation, 100_000)) == app,
                'DEV_IMAGE_EXISTING_APP_VERIFICATION_MISMATCH')
    else:
        generation = cloud.append(app_key, app)
    return {'buildId': app['buildId'], 'receiptGeneration': generation, 'images': app['images']}


def submit(cloud, proposal, request, *, root=ROOT, verify_source=verify_update_candidate, clock=protected.utc_now):
    cloud.verify_target()
    manifest = {**proposal['target'], 'sourceSha': proposal['candidate']}
    pending = {}
    for name, spec in proposal['builds'].items():
        key = f"{proposal['candidate']}/{name}/"
        evidence = {'planRunId': proposal['planRunId'], 'planSha256': request['planSha256'], 'submitRunId': request['run']}
        retry = proposal.get('servicesRetry')
        attempt_key = key
        if retry:
            require(name == 'services' and spec['components'] == GROUPS['services'], 'DEV_IMAGE_SERVICES_ONLY_RETRY_REQUIRED')
            attempt_key += 'retry-1/'
            evidence['servicesRetry'] = retry
            evidence['originalSubmitRunId'] = retry['runId']
        with planner.plan_stage('submit_' + name):
            def reserve(receipt):
                require(receipt['sourceArchiveSha256'] == spec['sourceArchiveSha256'], 'DEV_IMAGE_ARCHIVE_CHANGED')
                verify_source(request)
                require_fresh(proposal, clock())
                # Append is create-only and reads the exact saved generation
                # before returning. A lost response leaves this intent in place.
                return cloud.append(attempt_key + 'intent.json', {**receipt, **evidence})

            def record_response(receipt):
                return cloud.append(attempt_key + 'submitted.json', {**receipt, **evidence})

            receipt = images.submit_build(manifest, cloud, root, spec['components'], spec['operationId'], reserve, record_response)
            pending[name] = (key, receipt, evidence)
    return manifest, pending


def verify(cloud, manifest, pending, *, root=ROOT, timer=time.monotonic, wait=time.sleep):
    expires = timer() + 38 * 60
    verified = {}
    while pending and timer() < expires:
        for name, (key, receipt, evidence) in list(pending.items()):
            with planner.plan_stage('verify_' + name):
                build = cloud.run('builds', 'describe', receipt['buildId'], '--region', manifest['region'])
                require(isinstance(build, dict) and build.get('id') == receipt['buildId'], 'DEV_IMAGE_BUILD_ID_MISMATCH')
                status = build.get('status')
                require(isinstance(status, str), 'DEV_IMAGE_CLOUD_BUILD_STATUS_UNKNOWN')
                if status in PENDING:
                    continue
                if status != 'SUCCESS':
                    require(status in TERMINAL_FAILURES, 'DEV_IMAGE_CLOUD_BUILD_STATUS_UNKNOWN')
                    failure = build.get('failureInfo')
                    kind = failure.get('type') if isinstance(failure, dict) else None
                    suffix = '_' + kind if isinstance(kind, str) and kind in FAILURE_TYPES else ''
                    require(False, f'DEV_IMAGE_CLOUD_BUILD_{status}{suffix}')
                result = images.verify_existing_build(manifest, cloud, receipt, root)
                generation = cloud.append(key + 'verified.json', {**result, **evidence})
                verified[name] = {'buildId': result['buildId'], 'receiptGeneration': generation, 'images': result['images']}
                del pending[name]
        if pending:
            wait(15)
    require(not pending, 'DEV_IMAGE_BUILD_VERIFICATION_TIMED_OUT')
    return verified


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('plan', 'preflight', 'build'))
    args = parser.parse_args()
    try:
        with planner.plan_stage('protected_image_source'):
            request = context(os.environ, args.phase)
            target = planner.target(os.environ.get('DEV_PROJECT_NUMBER'))
            qualify_image_source(request)
            if request.get('servicesRetry'):
                verify_original_run(request)
            if args.phase != 'plan':
                protected.verify_owner_review(request['run'], environment=ENVIRONMENT)
            created = plan_creation_time(request, args.phase)
            fetch_candidate(request['candidate'])
            proposal = plan(target, request, created)
            plan_sha = planner.digest(proposal)
            if args.phase != 'plan':
                require(plan_sha == request['planSha256'], 'DEV_IMAGE_PLAN_DIGEST_MISMATCH')
                require_fresh(proposal, protected.utc_now())
        if args.phase == 'plan':
            print(json.dumps({**proposal, 'planSha256': plan_sha}, sort_keys=True))
        if args.phase == 'build':
            with planner.plan_stage('image_submit_credentials'):
                planner.credentials(os.environ, target, provider_name=PROVIDER, account=ACCOUNT, mode='image_submit')
                cloud = Cloud(target)
            with planner.plan_stage('image_builds'):
                verified = {}
                if request.get('servicesRetry'):
                    cloud.verify_target()
                    manifest = {**target, 'sourceSha': request['candidate']}
                    with planner.plan_stage('verify_services_retry_predecessor'):
                        verified['app'] = verify_retry_predecessor(cloud, manifest, request['servicesRetry'], ROOT)
                manifest, pending = submit(cloud, proposal, request)
                verified.update(verify(cloud, manifest, pending))
            print(json.dumps({'status': 'DEV_IMAGES_VERIFIED', 'candidate': request['candidate'],
                              'planSha256': plan_sha, 'builds': verified}, sort_keys=True))
        return 0
    except planner.PlanStageFailure as error:
        receipt = {'status': 'DEV_IMAGES_STOPPED', 'stage': error.stage, 'errorType': error.error_type}
        check = error.check or images.PUBLIC_VERIFICATION_CHECKS.get(str(error))
        if check:
            receipt['check'] = check
        elif error.error_type == 'DevError' and re.fullmatch(r'DEV_IMAGE_[A-Z_]+', str(error)):
            receipt['check'] = str(error)
        print(json.dumps(receipt, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
