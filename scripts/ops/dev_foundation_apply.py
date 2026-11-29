#!/usr/bin/env python3
"""Apply the exact privately reviewed DEV resource and IAM proposal."""
from __future__ import annotations

import argparse
import copy
import json
import os
from pathlib import Path
import re
import sys
import tempfile

import dev_api_enablement as protected
import dev_foundation_plan as planner
from b1_admin_bootstrap import add_binding


ENVIRONMENT = 'jems-dev-foundation-apply'
WORKFLOW = f'{planner.REPOSITORY}/.github/workflows/{ENVIRONMENT}.yml@refs/heads/main'
PROVIDER = 'github-dev-foundation-apply'
ACCOUNT = f'jems-dev-bootstrap@{planner.PROJECT}.iam.gserviceaccount.com'
PREFIX = 'DEV_FOUNDATION'
RECEIPTS = 'foundation-apply/'
foundation = planner.foundation
require = planner.require
READ_POLICY_PREFIXES = (
    ('iam', 'service-accounts', 'get-iam-policy'),
    ('projects', 'get-iam-policy'),
    ('secrets', 'versions', 'list'),
)
SECRET_NAMES = {f'jems-dev-{suffix}' for suffix in foundation.SECRETS}


def operations(target, inventory):
    require(inventory.get('missingApis') == [], 'DEV_FOUNDATION_APIS_MUST_BE_ENABLED')
    commands = tuple(tuple(command) for command in foundation.mutations(target, inventory))
    # The identity that binds the release role must have no authority to define it.
    require(not any(cmd[:3] == ('iam', 'roles', 'create') for cmd in commands),
            'DEV_FOUNDATION_RELEASE_ROLE_ADMIN_SETUP_REQUIRED')
    return commands


def verify_plan(raw, target, approval, now):
    proposal, until = protected.verify_plan_envelope(raw, target, approval, now, stage='foundation', prefix=PREFIX)
    reviewed = operations(target, proposal['inventory'])
    descriptor = foundation.Cloud(target)
    require(reviewed and proposal.get('pendingCommands') == [descriptor.command(cmd) for cmd in reviewed],
            'DEV_FOUNDATION_PLAN_COMMAND_MISMATCH')
    return reviewed, until


def reviewed_changes(reviewed, target):
    """Group reviewed IAM additions by target so each policy is changed once."""
    creates = []
    policies = {}
    for cmd in reviewed:
        if 'add-iam-policy-binding' not in cmd[:3]:
            require('create' in cmd[:3], 'DEV_FOUNDATION_UNKNOWN_OPERATION')
            creates.append(cmd)
            continue
        action = cmd.index('add-iam-policy-binding')
        name, member, role = cmd[action + 1], cmd[cmd.index('--member') + 1], cmd[cmd.index('--role') + 1]
        service = cmd[:action]
        flags = ('--location', target['region']) if service == ('artifacts', 'repositories') else ()
        key = (service, name, flags)
        policies.setdefault(key, []).append((member, role))
    return creates, policies


def exact_policy(policy):
    """IAM may reorder policy lists and rotate the etag."""
    require(isinstance(policy, dict) and policy.get('etag'), 'DEV_FOUNDATION_POLICY_ETAG_REQUIRED')
    comparison = {'version': 1, **copy.deepcopy(policy)}
    del comparison['etag']
    for key in ('bindings', 'auditConfigs'):
        values = comparison.get(key, [])
        for value in values:
            if 'members' in value:
                value['members'].sort()
            if 'auditLogConfigs' in value:
                for config in value['auditLogConfigs']:
                    if 'exemptedMembers' in config:
                        config['exemptedMembers'].sort()
                value['auditLogConfigs'].sort(key=planner.canonical)
        comparison[key] = sorted(values, key=planner.canonical)
    require(comparison['version'] == 3 or all(not binding.get('condition') and
            '_withcond_' not in binding['role'] for binding in comparison['bindings']),
            'DEV_FOUNDATION_POLICY_VERSION_REQUIRED')
    return comparison


class Cloud(protected.Cloud):
    def __init__(self, target, token):
        super().__init__(target, token, account=ACCOUNT, receipts=RECEIPTS)
        self.manifest = target

    def run(self, *args):
        # Preserve planner inventory shapes, in particular raw bucket metadata.
        require(any(args[:len(prefix)] == prefix for prefix in (*planner.READ_PREFIXES, *READ_POLICY_PREFIXES)),
                'DEV_FOUNDATION_UNREVIEWED_READ')
        if args == ('storage', 'buckets', 'list'):
            args = (*args, '--raw')
        return self.gcloud(*args)

    def create(self, cmd):
        self.gcloud(*cmd, timeout=420 if cmd[:2] == ('firestore', 'databases') else 160)

    def get_policy(self, key):
        service, name, flags = key
        return self.run(*service, 'get-iam-policy', name, *flags)

    def set_policy(self, key, policy):
        service, name, flags = key
        with tempfile.TemporaryDirectory(prefix='jems-dev-policy-') as path:
            file = Path(path) / 'policy.json'
            file.write_bytes(planner.canonical(policy))
            self.gcloud(*service, 'set-iam-policy', name, str(file), *flags)


def verify_empty_secret_containers(cloud, names):
    for name in sorted(names):
        require(cloud.run('secrets', 'versions', 'list', name, '--limit=1') == [],
                'DEV_FOUNDATION_SECRET_CONTAINER_NOT_EMPTY')


def apply(cloud, target, approval, *, clock=protected.utc_now, check_source=protected.current_main):
    with planner.plan_stage('foundation_plan_verification'):
        cloud.verify_target()
        run_id = approval['planRunId']
        raw = cloud.read(f'foundation/{run_id}/plan.json', approval['objectGeneration'], 1024 * 1024)
        reviewed, expiry = verify_plan(raw, target, approval, clock())
        live = foundation.inventory(target, cloud)
        require(operations(target, live) == reviewed, 'DEV_FOUNDATION_INVENTORY_CHANGED')
        foundation.validate_resource_policies(target, cloud, live)
        present_secrets = {resource['name'].rsplit('/', 1)[-1] for resource in live['secrets']}
        verify_empty_secret_containers(cloud, present_secrets & SECRET_NAMES)
        creates, policies = reviewed_changes(reviewed, target)
        check_source(approval['source'])
        require(clock() < expiry, 'DEV_FOUNDATION_PLAN_EXPIRED_OR_INVALID')
    started = {**approval, 'status': 'DEV_FOUNDATION_STARTED', 'target': target,
               'operationCount': len(reviewed), 'operationsSha256': planner.digest(reviewed)}
    with planner.plan_stage('foundation_write_ahead'):
        # A run-wide create-only record blocks a second executor even if dispatch or acknowledgement is uncertain.
        started_generation = cloud.append('started.json', started)

    for index, cmd in enumerate(creates, 1):
        with planner.plan_stage(f'foundation_create_{index}'):
            require(clock() < expiry, 'DEV_FOUNDATION_PLAN_EXPIRED_OR_INVALID')
            cloud.create(cmd)

    with planner.plan_stage('foundation_secret_metadata'):
        verify_empty_secret_containers(cloud, SECRET_NAMES)

    applied_grants = 0
    for index, (key, additions) in enumerate(policies.items(), 1):
        with planner.plan_stage(f'foundation_policy_{index}'):
            require(clock() < expiry, 'DEV_FOUNDATION_PLAN_EXPIRED_OR_INVALID')
            current = cloud.get_policy(key)
            previous = exact_policy(current)
            updated = current
            changed_count = 0
            for member, role in additions:
                updated, changed = add_binding(updated, member, role)
                changed_count += int(changed)
            expected = exact_policy(updated)
            if expected != previous:
                cloud.set_policy(key, updated)
                require(exact_policy(cloud.get_policy(key)) == expected, 'DEV_FOUNDATION_POLICY_READBACK_MISMATCH')
                applied_grants += changed_count

    with planner.plan_stage('foundation_readback'):
        final = foundation.inventory(target, cloud)
        foundation.validate_resource_policies(target, cloud, final, complete=True)
        remaining_creates, _ = reviewed_changes(operations(target, final), target)
        require(not remaining_creates, 'DEV_FOUNDATION_RESOURCES_INCOMPLETE')
        for key, additions in policies.items():
            current = cloud.get_policy(key)
            exact_policy(current)
            for member, role in additions:
                require(any(binding.get('role') == role and not binding.get('condition')
                            and member in binding.get('members', []) for binding in current.get('bindings', [])),
                        'DEV_FOUNDATION_GRANT_MISSING')
        receipt = {**started, 'status': 'DEV_FOUNDATION_VERIFIED', 'createdCount': len(creates),
                   'addedGrantCount': applied_grants, 'startedGeneration': started_generation}
        generation = cloud.append('verified.json', receipt)
    return {**receipt, 'receiptGeneration': generation}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preflight', action='store_true')
    args = parser.parse_args()
    try:
        with planner.plan_stage('protected_foundation_source'):
            target, approval, actor, actor_id = protected.inputs(os.environ, workflow=WORKFLOW, prefix=PREFIX)
            protected.current_main(approval['source'])
            protected.verify_planner_run(approval, actor, actor_id)
            protected.verify_owner_review(approval['applyRunId'], environment=ENVIRONMENT)
        if args.preflight:
            return 0
        with planner.plan_stage('foundation_executor_credentials'):
            planner.credentials(os.environ, target, provider_name=PROVIDER, account=ACCOUNT, mode='foundation_executor')
            cloud = Cloud(target, planner.account_token(ACCOUNT))
        print(json.dumps(apply(cloud, target, approval), sort_keys=True))
        return 0
    except planner.PlanStageFailure as error:
        receipt = {'status': 'DEV_FOUNDATION_STOPPED', 'stage': error.stage, 'errorType': error.error_type}
        if error.check:
            receipt['check'] = error.check
        elif error.error_type == 'DevError' and re.fullmatch(r'DEV_FOUNDATION_[A-Z_]+', str(error)):
            receipt['check'] = str(error)
        print(json.dumps(receipt, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
