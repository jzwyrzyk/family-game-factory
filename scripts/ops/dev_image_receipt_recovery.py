#!/usr/bin/env python3
"""Verify an already accepted DEV image build and optionally seal its missing receipt."""

import argparse
from datetime import datetime
import json
import os
import re
import sys
import urllib.parse
import urllib.request

import dev_api_enablement as protected
import dev_foundation_admin_setup as admin
import dev_foundation_plan as planner
import dev_runtime_images as runtime
import dev_images as images
from dev_contract import fingerprint, valid_image


TARGET = planner.target(planner.PROJECT_NUMBER)
REPOSITORY_ID = 1458033181
GENERATION = re.compile(r'[1-9][0-9]{0,19}')
BUILD_STATES = runtime.PENDING | {'SUCCESS', 'FAILURE', 'INTERNAL_ERROR', 'TIMEOUT', 'CANCELLED', 'EXPIRED'}
require = planner.require


class RecoveryCloud(protected.Cloud):
    def __init__(self, email, candidate):
        require(re.fullmatch(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}', email)
                and not email.lower().endswith('.gserviceaccount.com'), 'DEV_IMAGE_RECOVERY_ADMIN_LOGIN_REQUIRED')
        super().__init__(TARGET, planner.account_token(email), account=email, receipts=runtime.RECEIPTS)
        self.manifest = {**TARGET, 'sourceSha': candidate}

    def generation(self, name, *, missing=False):
        path = urllib.parse.quote(name, safe='')
        url = f'https://storage.googleapis.com/storage/v1/b/{planner.BUCKET}/o/{path}?fields=bucket,name,generation'
        try:
            item = json.loads(planner.storage_response(self.opener, urllib.request.Request(url, headers=self.headers), 4096))
        except planner.PlanCommandFailure as error:
            if missing and str(error) == 'STORAGE_HTTP_404':
                return None
            raise
        require(item.get('bucket') == planner.BUCKET and item.get('name') == name
                and GENERATION.fullmatch(item.get('generation', '')), 'DEV_IMAGE_RECOVERY_GENERATION_UNAVAILABLE')
        return item['generation']

    def run(self, *args):
        service, operation, *rest = args
        if (service, operation) == ('builds', 'describe'):
            require(len(rest) == 3 and images.UUID.fullmatch(rest[0])
                    and rest[1:] == ['--region', TARGET['region']], 'DEV_IMAGE_RECOVERY_BUILD_OUT_OF_SCOPE')
        else:
            require((service, operation) == ('artifacts', 'docker') and len(rest) == 3 and rest[:2] == ['images', 'describe']
                    and any(valid_image(self.manifest, component, rest[2]) for component in images.COMPONENTS),
                    'DEV_IMAGE_RECOVERY_IMAGE_OUT_OF_SCOPE')
        return self.gcloud(*args)


def original_request(request):
    original = runtime.github(f"actions/runs/{request['run']}")
    title = f"DEV images build {request['candidate']} on {request['source']} with plan {request['planSha256']}"
    require(str(original.get('id')) == request['run'] and original.get('path') == runtime.WORKFLOW_PATH
            and original.get('head_sha') == request['source'] and original.get('head_branch') == 'main'
            and original.get('event') == 'workflow_dispatch' and original.get('run_attempt') == 1
            and original.get('status') == 'completed' and original.get('display_title') == title
            and original.get('repository', {}).get('id') == original.get('head_repository', {}).get('id') == REPOSITORY_ID
            and original.get('actor', {}).get('login') == admin.BOT
            and str(original.get('actor', {}).get('id')) == admin.BOT_ID, 'DEV_IMAGE_RECOVERY_ORIGINAL_RUN_MISMATCH')
    protected.verify_owner_review(request['run'], environment=runtime.ENVIRONMENT)
    created = runtime.plan_creation_time(request, 'build')
    runtime.fetch_candidate(request['candidate'])
    return matching_plan(runtime.plan(TARGET, request, created), request['planSha256'])


def matching_plan(proposal, approved_digest):
    if planner.digest(proposal) == approved_digest:
        return proposal
    # The original app and source archive bytes are unchanged. Older plans
    # omitted BuildKit on the sandbox step, which changes the approved digest.
    services = proposal['builds']['services']
    manifest = {**proposal['target'], 'sourceSha': proposal['candidate']}
    recipe = images.recipe(manifest, services['components'], services['operationId'], sandbox_buildkit=False)
    historical = {**proposal, 'builds': {**proposal['builds'], 'services': {**services, 'recipe': recipe}}}
    require(planner.digest(historical) == approved_digest, 'DEV_IMAGE_RECOVERY_PLAN_MISMATCH')
    return historical


def read_object(cloud, key):
    generation = cloud.generation(key)
    return generation, json.loads(cloud.read(key, generation, 100_000))


def accepted_build(cloud, request, proposal, group):
    candidate = request['candidate']
    manifest = {**TARGET, 'sourceSha': candidate}
    spec = proposal['builds'][group]
    key = f'{runtime.RECEIPTS}{candidate}/{group}/'
    intent_gen, intent = read_object(cloud, key + 'intent.json')
    submit_gen, submitted = read_object(cloud, key + 'submitted.json')
    require(images.validate_receipt(manifest, submitted) == spec['components']
            and intent == {**submitted, 'buildId': None, 'status': 'submission-uncertain'}
            and submitted.get('status') == 'submitted-awaiting-verification'
            and submitted.get('verified') is False and submitted.get('deployed') is False and submitted.get('images') == {}
            and submitted.get('manifestSha256') == fingerprint(manifest)
            and submitted.get('operationId') == spec['operationId']
            and images.recipe(manifest, spec['components'], spec['operationId'],
                              sandbox_buildkit=submitted.get('sandboxBuildKit', False)) == spec['recipe']
            and submitted.get('sourceArchiveSha256') == spec['sourceArchiveSha256']
            and submitted.get('planRunId') == request['planRun'] and submitted.get('planSha256') == request['planSha256']
            and submitted.get('submitRunId') == request['run'], 'DEV_IMAGE_RECOVERY_SUBMISSION_MISMATCH')
    return manifest, submitted, {'intentGeneration': intent_gen, 'submissionGeneration': submit_gen}


def recover(cloud, request, proposal, group, approved_sha):
    cloud.verify_target()
    manifest, submitted, generations = accepted_build(cloud, request, proposal, group)
    build_id = submitted['buildId']
    build = cloud.run('builds', 'describe', build_id, '--region', TARGET['region'])
    require(build.get('id') == build_id and build.get('projectId') == TARGET['projectId']
            and build.get('status') in BUILD_STATES, 'DEV_IMAGE_RECOVERY_BUILD_MISMATCH')
    # An expired plan prevents a new submission. An accepted build must still
    # have been created within that original, reviewed submission window.
    birth = datetime.fromisoformat(build['createTime'].replace('Z', '+00:00'))
    require(datetime.fromisoformat(proposal['createdAt']) <= birth < datetime.fromisoformat(proposal['reviewBy']),
            'DEV_IMAGE_RECOVERY_BUILD_OUTSIDE_REVIEW_WINDOW')
    report = {'target': TARGET, 'candidate': request['candidate'], 'submitRunId': request['run'], 'group': group,
              'buildPlanSha256': request['planSha256'], 'buildId': build_id, 'cloudBuildStatus': build['status'], **generations}
    if build['status'] != 'SUCCESS':
        require(approved_sha is None, 'DEV_IMAGE_RECOVERY_SUCCESS_REQUIRED')
        failure_type = build.get('failureInfo', {}).get('type', '')
        if isinstance(failure_type, str) and re.fullmatch(r'[A-Z_]{1,48}', failure_type):
            report['cloudBuildFailureType'] = failure_type
        report['failedStepIndexes'] = [index for index, step in enumerate(build.get('steps', []))
                                       if step.get('status') in {'FAILURE', 'TIMEOUT', 'CANCELLED'}]
        return {'status': 'DEV_IMAGE_RECOVERY_BUILD_STATUS', **report}

    verified = images.verify_existing_build(manifest, cloud, submitted, verify_operator=lambda _, client: client.verify_target())
    report['images'] = verified['images']
    destination = f"{request['candidate']}/{group}/verified.json"
    qualified_key = runtime.RECEIPTS + destination
    generation = cloud.generation(qualified_key, missing=True)
    if generation:
        require(cloud.read(qualified_key, generation, 100_000) == planner.canonical(verified),
                'DEV_IMAGE_RECOVERY_EXISTING_RECEIPT_MISMATCH')
        return {'status': 'DEV_IMAGE_RECEIPT_ALREADY_VERIFIED', **report, 'receiptGeneration': generation}
    digest = planner.digest({**report, 'receiptSha256': planner.digest(verified)})
    if approved_sha is None:
        return {'status': 'DEV_IMAGE_RECEIPT_RECOVERY_PLAN', **report, 'planSha256': digest}
    require(approved_sha == digest, 'DEV_IMAGE_RECOVERY_APPROVED_DIGEST_CHANGED')
    generation = cloud.append(destination, verified)
    return {'status': 'DEV_IMAGE_RECEIPT_RECOVERY_VERIFIED', **report, 'receiptGeneration': generation}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('account', 'source', 'candidate', 'submit-run', 'plan-run', 'build-plan-sha256'):
        parser.add_argument('--' + flag, required=True)
    parser.add_argument('--group', required=True, choices=runtime.GROUPS)
    parser.add_argument('--approve-plan-sha256')
    args = parser.parse_args()
    try:
        require(os.environ.get('GITHUB_ACTIONS') != 'true'
                and not any(key.startswith(('CLOUDSDK_API_ENDPOINT_OVERRIDES_', 'GOOGLE_ENDPOINT', 'GOOGLE_IMPERSONATE_'))
                            or key in {'GOOGLE_OAUTH_ACCESS_TOKEN', 'GOOGLE_CREDENTIALS', 'CLOUDSDK_AUTH_ACCESS_TOKEN',
                                       'CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE', 'CLOUDSDK_AUTH_IMPERSONATE_SERVICE_ACCOUNT'}
                            for key in os.environ), 'DEV_IMAGE_RECOVERY_TRUSTED_ADMIN_SESSION_REQUIRED')
        require(re.fullmatch(r'[a-f0-9]{40}', args.source) and re.fullmatch(r'[a-f0-9]{40}', args.candidate)
                and GENERATION.fullmatch(args.plan_run) and GENERATION.fullmatch(args.submit_run) and args.plan_run != args.submit_run
                and images.HASH.fullmatch(args.build_plan_sha256)
                and (args.approve_plan_sha256 is None or images.HASH.fullmatch(args.approve_plan_sha256)),
                'DEV_IMAGE_RECOVERY_EXACT_INPUTS_REQUIRED')
        request = {'source': args.source, 'candidate': args.candidate, 'run': args.submit_run,
                   'planRun': args.plan_run, 'planSha256': args.build_plan_sha256}
        proposal = original_request(request)
        result = recover(RecoveryCloud(args.account, args.candidate), request, proposal, args.group, args.approve_plan_sha256)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (planner.DevError, AttributeError, KeyError, OSError, TypeError, ValueError) as error:
        check = str(error)
        print(json.dumps({'status': 'DEV_IMAGE_RECEIPT_RECOVERY_STOPPED',
                          'check': check if re.fullmatch(r'[A-Z_0-9]{5,95}', check) else type(error).__name__}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
