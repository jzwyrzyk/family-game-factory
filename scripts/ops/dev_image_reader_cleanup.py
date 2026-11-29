#!/usr/bin/env python3
"""Remove the two bootstrap image Reader bindings after verified DEV builds."""

import argparse
from copy import deepcopy
import json
import re
import sys

import dev_foundation_apply as policies
import dev_foundation_plan as planner
import dev_image_admin_setup as setup
import dev_runtime_images as runtime
from dev_contract import valid_image
from dev_images import validate_receipt


READ_ROLE = 'roles/artifactregistry.reader'
TARGET = setup.TARGET
REPOSITORIES = {
    name: (('artifacts', 'repositories'), name, ('--location', TARGET['region']))
    for name in ('jems-dev-images', 'jems-dev-sandbox')
}
require = planner.require


def validate_builds(cloud, candidate, run, plan_sha, generations):
    manifest = {**TARGET, 'sourceSha': candidate}
    plan_runs, build_ids = set(), set()
    for group, components in runtime.GROUPS.items():
        raw = cloud.read(f'{runtime.RECEIPTS}{candidate}/{group}/verified.json', generations[group], 100_000)
        receipt = json.loads(raw)
        require(validate_receipt(manifest, receipt) == components
                and receipt.get('status') == 'build-verified' and receipt.get('verified') is True
                and receipt.get('submitRunId') == run and receipt.get('planSha256') == plan_sha,
                'DEV_IMAGE_CLEANUP_VERIFIED_BUILD_REQUIRED')
        images = receipt.get('images')
        require(isinstance(images, dict) and set(images) == set(components)
                and all(valid_image(manifest, component, images[component]) for component in components),
                'DEV_IMAGE_CLEANUP_VERIFIED_DIGESTS_REQUIRED')
        plan_runs.add(receipt.get('planRunId'))
        build_ids.add(receipt['buildId'])
    require(len(plan_runs) == 1 and all(valid_number(value) and value != run for value in plan_runs)
            and len(build_ids) == len(runtime.GROUPS), 'DEV_IMAGE_CLEANUP_BUILD_RUN_MISMATCH')


def valid_number(value):
    return isinstance(value, str) and bool(re.fullmatch(r'[1-9][0-9]{0,19}', value))


def without_reader(current):
    policies.exact_policy(current)
    policy = deepcopy(current)
    bindings = policy.get('bindings', [])
    matching = [entry for entry in bindings if entry['role'] == READ_ROLE
                and entry.get('condition') is None and setup.MEMBER in entry['members']]
    require(len(matching) <= 1, 'DEV_IMAGE_CLEANUP_DUPLICATE_READER_BINDING')
    if matching:
        entry = matching[0]
        require(entry['members'].count(setup.MEMBER) == 1, 'DEV_IMAGE_CLEANUP_DUPLICATE_READER_BINDING')
        entry['members'].remove(setup.MEMBER)
        if not entry['members']:
            bindings.remove(entry)
    return policy


def cleanup(cloud, candidate, run, plan_sha, generations, approved_sha):
    cloud.verify_target()
    validate_builds(cloud, candidate, run, plan_sha, generations)
    current = {name: cloud.get_policy(key) for name, key in REPOSITORIES.items()}
    updated = {name: without_reader(policy) for name, policy in current.items()}
    changes = [name for name in REPOSITORIES if policies.exact_policy(current[name]) != policies.exact_policy(updated[name])]
    plan = {'target': TARGET, 'candidate': candidate, 'submitRunId': run, 'buildPlanSha256': plan_sha,
            'receiptGenerations': generations, 'member': setup.MEMBER, 'role': READ_ROLE,
            'repositories': list(REPOSITORIES), 'bindingsToRemove': changes,
            'policyFingerprints': {name: planner.digest({**policies.exact_policy(value), 'etag': value['etag']})
                                   for name, value in current.items()}}
    digest = planner.digest(plan)
    if approved_sha is None:
        return {'status': 'DEV_IMAGE_READER_CLEANUP_PLAN', 'planSha256': digest, **plan}
    require(digest == approved_sha, 'DEV_IMAGE_CLEANUP_PLAN_CHANGED')
    for name in changes:
        cloud.set_policy(REPOSITORIES[name], updated[name])
    for name, key in REPOSITORIES.items():
        require(policies.exact_policy(cloud.get_policy(key)) == policies.exact_policy(updated[name]),
                'DEV_IMAGE_CLEANUP_POLICY_READBACK_MISMATCH')
    return {'status': 'DEV_IMAGE_READER_CLEANUP_VERIFIED', 'target': TARGET, 'candidate': candidate,
            'submitRunId': run, 'receiptGenerations': generations, 'planSha256': digest,
            'repositories': list(REPOSITORIES), 'bindingsRemoved': len(changes)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('candidate', 'submit-run', 'build-plan-sha256', 'app-image-generation', 'service-image-generation'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--approve-plan-sha256')
    args = parser.parse_args()
    try:
        generations = {'app': args.app_image_generation, 'services': args.service_image_generation}
        require(re.fullmatch(r'[a-f0-9]{40}', args.candidate)
                and all(valid_number(value) for value in (*generations.values(), args.submit_run))
                and re.fullmatch(r'[a-f0-9]{64}', args.build_plan_sha256)
                and (args.approve_plan_sha256 is None or re.fullmatch(r'[a-f0-9]{64}', args.approve_plan_sha256)),
                'DEV_IMAGE_CLEANUP_EXACT_INPUTS_REQUIRED')
        token = planner.command(['gcloud', 'auth', 'print-access-token', '--quiet']).decode().strip()
        require(bool(token) and len(token.split()) == 1, 'DEV_IMAGE_CLEANUP_ADMIN_LOGIN_REQUIRED')
        result = cleanup(setup.AdminCloud(token), args.candidate, args.submit_run, args.build_plan_sha256,
                         generations, args.approve_plan_sha256)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (planner.DevError, AttributeError, KeyError, ValueError, OSError, TypeError) as error:
        check = str(error)
        print(json.dumps({'status': 'DEV_IMAGE_READER_CLEANUP_STOPPED',
                          'check': check if re.fullmatch(r'[A-Z_0-9]{5,95}', check) else type(error).__name__,
                          'stage': getattr(error, 'stage', None)}, sort_keys=True))
        return 2


if __name__ == '__main__':
    sys.exit(main())
