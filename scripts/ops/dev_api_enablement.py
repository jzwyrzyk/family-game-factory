#!/usr/bin/env python3
"""Apply a reviewed API-only DEV plan from its protected GitHub workflow."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import re
import sys
import urllib.parse
import urllib.request

import dev_foundation_plan as planner


ENVIRONMENT = 'jems-dev-api-enablement'
WORKFLOW = f'{planner.REPOSITORY}/.github/workflows/{ENVIRONMENT}.yml@refs/heads/main'
PROVIDER = 'github-dev-api-enablement'
ACCOUNT = f'jems-dev-api-enable@{planner.PROJECT}.iam.gserviceaccount.com'
RECEIPTS = 'api-enablement/'


def require_protected_workflow(env, workflow, prefix):
    planner.require(env.get('GITHUB_ACTIONS') == 'true' and env.get('GITHUB_REPOSITORY') == planner.REPOSITORY
                    and env.get('GITHUB_REPOSITORY_ID') == '1458033181'
                    and env.get('GITHUB_REPOSITORY_OWNER_ID') == '356692244'
                    and env.get('GITHUB_REF') == 'refs/heads/main' and env.get('GITHUB_REF_PROTECTED') == 'true'
                    and env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch' and env.get('GITHUB_RUN_ATTEMPT') == '1'
                    and env.get('GITHUB_WORKFLOW_REF') == workflow, f'PROTECTED_{prefix}_WORKFLOW_REQUIRED')


def dispatcher_actor(env, prefix):
    actor = env.get(f'{prefix}_DISPATCHER_LOGIN', '')
    actor_id = env.get(f'{prefix}_DISPATCHER_ID', '')
    planner.require(re.fullmatch(r'[a-z0-9][a-z0-9-]*\[bot\]', actor) and actor != 'github-actions[bot]'
                    and re.fullmatch(r'[1-9][0-9]*', actor_id) and actor_id not in {'356692244', '41898282'}
                    and env.get('GITHUB_ACTOR') == env.get('GITHUB_TRIGGERING_ACTOR') == actor
                    and env.get('GITHUB_ACTOR_ID') == actor_id, f'PINNED_{prefix}_DISPATCHER_REQUIRED')
    return actor, actor_id


def inputs(env, *, workflow=WORKFLOW, prefix='DEV_API'):
    require = planner.require
    require_protected_workflow(env, workflow, prefix)
    actor, actor_id = dispatcher_actor(env, prefix)
    source = env.get(f'{prefix}_SOURCE', '')
    require(re.fullmatch(r'[a-f0-9]{40}', source)
            and source == env.get('GITHUB_SHA') == env.get('GITHUB_WORKFLOW_SHA'), f'EXACT_{prefix}_SOURCE_REQUIRED')
    approval = {'source': source, 'planRunId': env.get(f'{prefix}_PLAN_RUN_ID', ''),
                'objectGeneration': env.get(f'{prefix}_PLAN_GENERATION', ''),
                'planSha256': env.get(f'{prefix}_PLAN_SHA256', ''), 'applyRunId': env.get('GITHUB_RUN_ID', '')}
    require(all(re.fullmatch(r'[1-9][0-9]{0,19}', approval[k]) for k in ('planRunId', 'objectGeneration', 'applyRunId'))
            and approval['planRunId'] != approval['applyRunId']
            and re.fullmatch(r'[a-f0-9]{64}', approval['planSha256']), f'EXACT_{prefix}_PLAN_APPROVAL_REQUIRED')
    return planner.target(env.get('DEV_PROJECT_NUMBER')), approval, actor, actor_id


def current_main(source):
    branch = json.loads(planner.command(['gh', 'api', f'repos/{planner.REPOSITORY}/branches/main']))
    planner.require(branch.get('protected') is True and branch.get('commit', {}).get('sha') == source,
                    'CURRENT_PROTECTED_MAIN_REQUIRED')


def verify_planner_run(approval, actor, actor_id):
    path = f"repos/{planner.REPOSITORY}/actions/runs/{approval['planRunId']}"
    run = json.loads(planner.command(['gh', 'api', path]))
    planner.require(str(run.get('id')) == approval['planRunId']
                    and run.get('path') == '.github/workflows/jems-dev-foundation-plan.yml'
                    and run.get('head_sha') == approval['source'] and run.get('head_branch') == 'main'
                    and run.get('event') == 'workflow_dispatch' and run.get('run_attempt') == 1
                    and run.get('status') == 'completed' and run.get('conclusion') == 'success'
                    and run.get('repository', {}).get('id') == 1458033181
                    and run.get('head_repository', {}).get('id') == 1458033181
                    and run.get('actor', {}).get('login') == actor
                    and str(run.get('actor', {}).get('id')) == actor_id, 'EXACT_SUCCESSFUL_DEV_PLAN_RUN_REQUIRED')


def verify_owner_review(run_id, *, environment=ENVIRONMENT):
    path = f'repos/{planner.REPOSITORY}/actions/runs/{run_id}/approvals'
    reviews = json.loads(planner.command(['gh', 'api', path]))
    require_owner_review(reviews, environment)


def require_owner_review(reviews, environment):
    planner.require(isinstance(reviews, list) and any(
        isinstance(review, dict) and review.get('state') == 'approved'
        and isinstance(review.get('user'), dict) and review['user'].get('id') == 356692244
        and isinstance(review.get('environments'), list) and len(review['environments']) == 1
        and isinstance(review['environments'][0], dict) and review['environments'][0].get('name') == environment
        for review in reviews), 'EXACT_DEV_API_OWNER_REVIEW_REQUIRED')


def verify_plan_envelope(raw, target, approval, now, *, stage, prefix):
    require = planner.require
    require(hashlib.sha256(raw).hexdigest() == approval['planSha256'], f'{prefix}_PLAN_DIGEST_MISMATCH')
    plan = json.loads(raw)
    require(isinstance(plan, dict) and planner.canonical(plan) == raw and plan.get('version') == 1
            and plan.get('kind') == 'dev-foundation-proposal' and plan.get('target') == target
            and plan.get('operatorSource') == approval['source'] and plan.get('runId') == approval['planRunId']
            and plan.get('stage') == stage and plan.get('infrastructureMutations') == 0
            and plan.get('applySupported') is False and plan.get('paidAIActivated') is False,
            f'{prefix}_ONLY_PLAN_REQUIRED')
    created, until = (datetime.fromisoformat(plan[key]) for key in ('createdAt', 'reviewBy'))
    require(created.utcoffset() == until.utcoffset() == timedelta(0)
            and until - created == timedelta(hours=1) and created <= now < until, f'{prefix}_PLAN_EXPIRED_OR_INVALID')
    inventory = plan.get('inventory')
    require(isinstance(inventory, dict) and planner.digest(inventory) == plan.get('inventorySha256'),
            f'{prefix}_INVENTORY_REQUIRED')
    return plan, until


def verify_plan(raw, target, approval, now):
    require = planner.require
    plan, until = verify_plan_envelope(raw, target, approval, now, stage='api-enablement', prefix='DEV_API')
    inventory = plan['inventory']
    require(set(inventory) == {'missingApis'}, 'DEV_API_INVENTORY_REQUIRED')
    services = inventory['missingApis']
    require(isinstance(services, list) and services
            and all(isinstance(name, str) and name in planner.foundation.APIS for name in services)
            and services == sorted(set(services)), 'DEV_API_ALLOWLIST_REQUIRED')
    # Verify that the plan describes exactly this batch. Its command is never executed.
    expected = planner.foundation.Cloud(target).command(['services', 'enable', *services])
    require(plan.get('pendingCommands') == [expected], 'DEV_API_PLAN_COMMAND_MISMATCH')
    return services, until


class Cloud:
    def __init__(self, target, token, *, account=ACCOUNT, receipts=RECEIPTS):
        self.target = target
        self.identity = account
        self.receipts = receipts
        self.headers = {'Authorization': 'Bearer ' + token}
        self.opener = urllib.request.build_opener(planner.NoRedirect())

    def gcloud(self, *args, timeout=160):
        return json.loads(planner.command(['gcloud', *args, '--project', planner.PROJECT,
                                          '--billing-project', planner.PROJECT, '--account', self.identity,
                                          '--format=json', '--quiet'], timeout=timeout) or b'null')

    def verify_target(self):
        project = self.gcloud('projects', 'describe', planner.PROJECT)
        planner.require(isinstance(project, dict), 'DEV_API_PROJECT_IDENTITY_MISMATCH')
        labels = project.get('labels', {})
        planner.require(project.get('projectId') == planner.PROJECT
                        and str(project.get('projectNumber')) == self.target['projectNumber']
                        and project.get('lifecycleState') == 'ACTIVE' and isinstance(labels, dict)
                        and labels.get('environment') == 'development'
                        and labels.get('application') == 'jems', 'DEV_API_PROJECT_IDENTITY_MISMATCH')
        metadata = self.gcloud('storage', 'buckets', 'describe', 'gs://' + planner.BUCKET, '--raw')
        planner.require(isinstance(metadata, dict), 'PRIVATE_DEV_PLAN_BUCKET_REQUIRED')
        iam = metadata.get('iamConfiguration', {})
        planner.require(str(metadata.get('project_number', metadata.get('projectNumber'))) == self.target['projectNumber']
                        and str(metadata.get('location', '')).lower() == self.target['region']
                        and metadata.get('uniform_bucket_level_access', iam.get('uniformBucketLevelAccess', {}).get('enabled')) is True
                        and metadata.get('public_access_prevention', iam.get('publicAccessPrevention')) == 'enforced',
                        'PRIVATE_DEV_PLAN_BUCKET_REQUIRED')

    def read(self, name, generation, limit):
        path = urllib.parse.quote(name, safe='')
        url = f'https://storage.googleapis.com/storage/v1/b/{planner.BUCKET}/o/{path}?alt=media&generation={generation}'
        return planner.storage_response(self.opener, urllib.request.Request(url, headers=self.headers), limit)

    def append(self, name, value):
        key = self.receipts + name
        raw = planner.canonical(value)
        query = urllib.parse.urlencode({'uploadType': 'media', 'name': key, 'ifGenerationMatch': '0', 'fields': 'bucket,name,generation'})
        url = f'https://storage.googleapis.com/upload/storage/v1/b/{planner.BUCKET}/o?{query}'
        headers = {**self.headers, 'Content-Type': 'application/json'}
        request = urllib.request.Request(url, headers=headers, data=raw, method='POST')
        record = json.loads(planner.storage_response(self.opener, request, 4096))
        planner.require(isinstance(record, dict), 'DEV_API_RECEIPT_READBACK_FAILED')
        generation = record.get('generation', '')
        planner.require(record.get('bucket') == planner.BUCKET and record.get('name') == key
                        and isinstance(generation, str) and re.fullmatch(r'[1-9][0-9]*', generation)
                        and self.read(key, generation, len(raw)) == raw, 'DEV_API_RECEIPT_READBACK_FAILED')
        return generation

    def missing_apis(self):
        enabled = self.gcloud('services', 'list', '--enabled')
        planner.require(isinstance(enabled, list) and all(isinstance(item, dict)
                        and isinstance(item.get('config'), dict) and isinstance(item['config'].get('name'), str)
                        for item in enabled), 'DEV_API_INVENTORY_UNAVAILABLE')
        return sorted(set(planner.foundation.APIS) - {item['config']['name'] for item in enabled})

    def enable(self, services):
        self.gcloud('services', 'enable', *services)


def utc_now():
    return datetime.now(timezone.utc)


def apply(cloud, target, approval, clock=utc_now, check_source=current_main):
    run = approval['planRunId']
    with planner.plan_stage('api_plan_verification'):
        cloud.verify_target()
        raw = cloud.read(f'foundation/{run}/plan.json', approval['objectGeneration'], 64 * 1024)
        services, expiry = verify_plan(raw, target, approval, clock())
        planner.require(cloud.missing_apis() == services, 'DEV_API_INVENTORY_CHANGED')
        check_source(approval['source'])
        planner.require(clock() < expiry, 'DEV_API_PLAN_EXPIRED_OR_INVALID')
    # One write-ahead record for this DEV bootstrap phase. If the job is lost
    # after this point, every later run fails until an administrator reconciles it.
    with planner.plan_stage('api_write_ahead'):
        started = {**approval, 'status': 'API_ENABLEMENT_STARTED', 'target': target,
                   'inventorySha256': planner.digest({'missingApis': services})}
        started_generation = cloud.append('started.json', started)
    with planner.plan_stage('api_enablement'):
        planner.require(clock() < expiry, 'DEV_API_PLAN_EXPIRED_OR_INVALID')
        cloud.enable(services)
    with planner.plan_stage('api_enablement_readback'):
        planner.require(cloud.missing_apis() == [], 'DEV_API_READBACK_INCOMPLETE')
        generation = cloud.append('verified.json', {**started, 'status': 'API_ENABLEMENT_VERIFIED',
                                                     'startedGeneration': started_generation})
    return {'status': 'API_ENABLEMENT_VERIFIED', **approval, 'enabledCount': len(services),
            'receiptGeneration': generation}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preflight', action='store_true')
    args = parser.parse_args()
    try:
        with planner.plan_stage('protected_api_source'):
            target, approval, actor, actor_id = inputs(os.environ)
            current_main(approval['source'])
            verify_planner_run(approval, actor, actor_id)
            verify_owner_review(approval['applyRunId'])
        if args.preflight:
            return 0
        with planner.plan_stage('api_executor_credentials'):
            planner.credentials(os.environ, target, provider_name=PROVIDER, account=ACCOUNT, mode='api_executor')
            cloud = Cloud(target, planner.account_token(ACCOUNT))
        print(json.dumps(apply(cloud, target, approval), sort_keys=True))
        return 0
    except planner.PlanStageFailure as error:
        receipt = {'status': 'DEV_API_ENABLEMENT_STOPPED', 'stage': error.stage, 'errorType': error.error_type}
        if error.check:
            receipt['check'] = error.check
        elif error.error_type == 'DevError' and re.fullmatch(r'DEV_API_[A-Z_]+', str(error)):
            receipt['check'] = str(error)
        print(json.dumps(receipt, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
