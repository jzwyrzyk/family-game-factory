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
from uuid import NAMESPACE_URL, uuid5

import dev_api_enablement as protected
import dev_foundation_plan as planner
import dev_images as images

ROOT = Path(__file__).resolve().parents[2]
PR = 226
ENVIRONMENT = 'jems-dev-runtime-images'
WORKFLOW_PATH = f'.github/workflows/{ENVIRONMENT}.yml'
WORKFLOW = f'{planner.REPOSITORY}/{WORKFLOW_PATH}@refs/heads/main'
ACCOUNT = f'jems-dev-image-submit@{planner.PROJECT}.iam.gserviceaccount.com'
PROVIDER = 'github-dev-runtime-images'
RECEIPTS = 'runtime-images/'
GROUPS = {'app': ['app'], 'services': ['gateway', 'preview', 'coach', 'sandbox']}
PENDING = {'PENDING', 'QUEUED', 'WORKING'}
require = planner.require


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
    return {'source': source, 'candidate': candidate, 'run': run, 'planRun': plan_run, 'planSha256': sha}


def github(path):
    return json.loads(planner.command(['gh', 'api', f'repos/{planner.REPOSITORY}/{path}']))


def verify_current(request):
    protected.current_main(request['source'])
    pr = github(f'pulls/{PR}')
    head, base = pr.get('head', {}), pr.get('base', {})
    require(pr.get('number') == PR and pr.get('state') == 'open' and pr.get('draft') is True
            and head.get('sha') == request['candidate'] and head.get('ref') == 'execution/coordinated-activation'
            and base.get('ref') == 'main' and head.get('repo', {}).get('id') == base.get('repo', {}).get('id') == 1458033181,
            'DEV_IMAGE_REVIEW_CANDIDATE_CHANGED')


def plan_creation_time(request, phase):
    run = github(f"actions/runs/{request['planRun']}")
    require(str(run.get('id')) == request['planRun'] and run.get('path') == WORKFLOW_PATH
            and run.get('head_sha') == request['source'] and run.get('head_branch') == 'main'
            and run.get('event') == 'workflow_dispatch' and run.get('run_attempt') == 1
            and run.get('repository', {}).get('id') == run.get('head_repository', {}).get('id') == 1458033181
            and run.get('actor', {}).get('id') == 356692244 and run.get('actor', {}).get('login') == 'jzwyrzyk'
            and run.get('display_title') == f"DEV images plan {request['candidate']} on {request['source']}"
            and (phase == 'plan' or (run.get('status') == 'completed' and run.get('conclusion') == 'success')),
            'DEV_IMAGE_APPROVED_PLAN_RUN_REQUIRED')
    created = datetime.fromisoformat(run['created_at'].replace('Z', '+00:00'))
    require(created.utcoffset() == timedelta(0), 'DEV_IMAGE_INVALID_PLAN_TIME')
    return created


def fetch_candidate(candidate):
    # Only protected scripts execute on the GitHub runner. Candidate bytes are
    # read directly from Git, without checking out their code or workflows.
    planner.command(['git', 'fetch', '--no-tags', '--depth=1', 'origin', f'refs/pull/{PR}/head'], timeout=180)
    require(planner.command(['git', 'rev-parse', 'FETCH_HEAD']).decode().strip() == candidate,
            'DEV_IMAGE_FETCHED_CANDIDATE_MISMATCH')


def plan(target, request, created, root=ROOT):
    manifest = {**target, 'sourceSha': request['candidate']}
    builds = {}
    for name, selected in GROUPS.items():
        with tempfile.TemporaryDirectory(prefix='jems-dev-image-plan-') as directory:
            _, digest = images.reviewed_archive(root, Path(directory), manifest['sourceSha'], selected)
        operation = str(uuid5(NAMESPACE_URL, f"{planner.REPOSITORY}/{request['source']}/{request['candidate']}/{request['planRun']}/{name}"))
        builds[name] = {'operationId': operation, 'components': selected, 'sourceArchiveSha256': digest,
                        'recipe': images.recipe(manifest, selected, operation)}
    return {'version': 1, 'status': 'DEV_IMAGE_PLAN', 'target': target, 'operatorSource': request['source'],
            'candidate': manifest['sourceSha'], 'planRunId': request['planRun'], 'createdAt': created.isoformat(),
            'reviewBy': (created + timedelta(hours=1)).isoformat(), 'builds': builds}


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


def submit(cloud, proposal, request, *, root=ROOT, verify_source=verify_current, clock=protected.utc_now):
    cloud.verify_target()
    manifest = {**proposal['target'], 'sourceSha': proposal['candidate']}
    pending = {}
    for name, spec in proposal['builds'].items():
        key = f"{proposal['candidate']}/{name}/"
        evidence = {'planRunId': proposal['planRunId'], 'planSha256': request['planSha256'], 'submitRunId': request['run']}
        with planner.plan_stage('submit_' + name):
            def reserve(receipt):
                require(receipt['sourceArchiveSha256'] == spec['sourceArchiveSha256'], 'DEV_IMAGE_ARCHIVE_CHANGED')
                verify_source(request)
                require_fresh(proposal, clock())
                # Append is create-only and reads the exact saved generation
                # before returning. A lost response leaves this intent in place.
                return cloud.append(key + 'intent.json', {**receipt, **evidence})

            def record_response(receipt):
                return cloud.append(key + 'submitted.json', {**receipt, **evidence})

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
                if build.get('status') in PENDING:
                    continue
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
            verify_current(request)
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
                manifest, pending = submit(cloud, proposal, request)
                verified = verify(cloud, manifest, pending)
            print(json.dumps({'status': 'DEV_IMAGES_VERIFIED', 'candidate': request['candidate'],
                              'planSha256': plan_sha, 'builds': verified}, sort_keys=True))
        return 0
    except planner.PlanStageFailure as error:
        receipt = {'status': 'DEV_IMAGES_STOPPED', 'stage': error.stage, 'errorType': error.error_type}
        if error.check:
            receipt['check'] = error.check
        elif error.error_type == 'DevError' and re.fullmatch(r'DEV_IMAGE_[A-Z_]+', str(error)):
            receipt['check'] = str(error)
        print(json.dumps(receipt, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
