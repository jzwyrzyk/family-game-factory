#!/usr/bin/env python3
"""Create the first four private DEV services from the reviewed immutable inputs."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys

import dev_api_enablement as protected
import dev_foundation_plan as planner
import dev_runtime_images as image_ops
from dev_contract import validate
from dev_release import create, verify_installed


ENVIRONMENT = 'jems-dev-runtime-create'
WORKFLOW = f'{planner.REPOSITORY}/.github/workflows/{ENVIRONMENT}.yml@refs/heads/main'
ACCOUNT = f'jems-dev-runtime-create@{planner.PROJECT}.iam.gserviceaccount.com'
PROVIDER = 'github-dev-runtime-create'
RECEIPTS = 'runtime-release/'
FLAGS = ('FACTORY_COACH_APPROVED', 'FACTORY_COACH_AUDIO_APPROVED', 'FACTORY_NARRATION_APPROVED')
require = planner.require


def context(env):
    protected.require_protected_workflow(env, WORKFLOW, 'DEV_CREATE')
    protected.dispatcher_actor(env, 'DEV_CREATE')
    names = {
        'source': 'DEV_CREATE_SOURCE', 'candidate': 'DEV_CREATE_CANDIDATE', 'run': 'GITHUB_RUN_ID',
        'manifestGeneration': 'DEV_CREATE_MANIFEST_GENERATION', 'manifestSha256': 'DEV_CREATE_MANIFEST_SHA256',
        'appImageGeneration': 'DEV_CREATE_APP_IMAGE_GENERATION', 'serviceImageGeneration': 'DEV_CREATE_SERVICE_IMAGE_GENERATION',
    }
    values = {key: env.get(name, '') for key, name in names.items()}
    require(all(re.fullmatch(r'[a-f0-9]{40}', values[k]) for k in ('source', 'candidate'))
            and values['source'] == env.get('GITHUB_SHA') == env.get('GITHUB_WORKFLOW_SHA')
            and re.fullmatch(r'[a-f0-9]{64}', values['manifestSha256'])
            and all(re.fullmatch(r'[1-9][0-9]{0,19}', values[k]) for k in
                    ('run', 'manifestGeneration', 'appImageGeneration', 'serviceImageGeneration')),
            'DEV_CREATE_EXACT_INPUTS_REQUIRED')
    return values


def load_inputs(cloud, target, request):
    candidate = request['candidate']
    raw = cloud.read(f'{RECEIPTS}{candidate}/manifest.json', request['manifestGeneration'], 100_000)
    require(hashlib.sha256(raw).hexdigest() == request['manifestSha256'], 'DEV_CREATE_MANIFEST_DIGEST_MISMATCH')
    manifest = validate(json.loads(raw), release=True)
    require(all(manifest[k] == v for k, v in target.items()) and manifest['sourceSha'] == candidate,
            'DEV_CREATE_MANIFEST_TARGET_MISMATCH')
    require(not manifest['generationEnabled'] and all(manifest['coachEnvironment'].get(flag) in (None, 'false') for flag in FLAGS),
            'DEV_CREATE_REQUIRES_PAID_CAPABILITIES_DISABLED')
    receipts = []
    for name, generations in (('app', 'appImageGeneration'), ('services', 'serviceImageGeneration')):
        receipt = json.loads(cloud.read(f'{image_ops.RECEIPTS}{candidate}/{name}/verified.json', request[generations], 100_000))
        require(receipt.get('status') == 'build-verified' and receipt.get('verified') is True and receipt.get('sourceSha') == candidate
                and receipt.get('components') == image_ops.GROUPS[name], 'DEV_CREATE_IMAGE_RECEIPT_MISMATCH')
        receipts.append(receipt)
    return manifest, receipts


def install(cloud, target, request, *, verify_operator=None):
    cloud.verify_target()
    manifest, receipts = load_inputs(cloud, target, request)
    key = request['candidate'] + '/initial-'

    def reserve():
        image_ops.verify_current(request)
        cloud.append(key + 'intent.json', {**request, 'status': 'DEV_CREATE_STARTED', 'target': target})

    identity_check = {} if verify_operator is None else {'verify_operator': verify_operator}
    result = create(manifest, cloud, receipts, reserve=reserve, **identity_check)
    record = {'status': 'DEV_CREATE_VERIFIED', 'candidate': request['candidate'], 'run': request['run'],
              'manifestSha256': request['manifestSha256'], 'target': target, 'services': result['services'],
              'adultLoginVerified': False, 'paidAIVerified': False}
    generation = cloud.append(key + 'verified.json', record)
    return {'status': record['status'], 'candidate': record['candidate'], 'manifestSha256': record['manifestSha256'],
            'receiptGeneration': generation, 'readyServices': sorted(result['services'])}


def readback(cloud, target, request):
    cloud.verify_target()
    manifest, receipts = load_inputs(cloud, target, request)
    services = verify_installed(manifest, cloud, receipts)
    image_ops.verify_current(request)
    record = {'status': 'DEV_CREATE_READBACK_VERIFIED', 'candidate': request['candidate'], 'run': request['run'],
              'manifestSha256': request['manifestSha256'], 'target': target, 'services': services,
              'adultLoginVerified': False, 'paidAIVerified': False}
    generation = cloud.append(request['candidate'] + '/protected-verified.json', record)
    return {'status': record['status'], 'candidate': request['candidate'], 'manifestSha256': request['manifestSha256'],
            'receiptGeneration': generation, 'readyServices': sorted(services)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preflight', action='store_true')
    args = parser.parse_args()
    try:
        with planner.plan_stage('protected_runtime_source'):
            request = context(os.environ)
            target = planner.target(os.environ.get('DEV_PROJECT_NUMBER'))
            image_ops.verify_current(request)
            protected.verify_owner_review(request['run'], environment=ENVIRONMENT)
            image_ops.fetch_candidate(request['candidate'])
        if args.preflight:
            return 0
        with planner.plan_stage('runtime_credentials'):
            planner.credentials(os.environ, target, provider_name=PROVIDER, account=ACCOUNT, mode='runtime_create')
            cloud = image_ops.Cloud(target, account=ACCOUNT, receipts=RECEIPTS)
        with planner.plan_stage('initial_dev_services'):
            result = readback(cloud, target, request)
        print(json.dumps(result, sort_keys=True))
        return 0
    except planner.PlanStageFailure as error:
        result = {'status': 'DEV_CREATE_STOPPED', 'stage': error.stage, 'errorType': error.error_type}
        if error.check:
            result['check'] = error.check
        elif error.error_type == 'DevError' and re.fullmatch(r'DEV_(CREATE|IMAGE)_[A-Z_]+', str(error)):
            result['check'] = str(error)
        print(json.dumps(result, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
