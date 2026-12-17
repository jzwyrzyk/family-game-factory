#!/usr/bin/env python3
"""Plan, submit once, and verify the isolated DEV candidate image builds."""
from __future__ import annotations

import argparse
from copy import deepcopy
from functools import lru_cache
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
import dev_ordinary_image_source as ordinary
import dev_images as images

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/environments'))
import ci_evidence
import github as environment_github
import dev_source_objects

PR = 226
PROVIDER_READ_OPERATIONS = frozenset({'provider-plan', 'provider-stage', 'provider-promote', 'provider-fund', 'provider-readback'})
# These files execute or authenticate the approved provider phases. The fixed
# build integration may delegate their original #311 check only if each still
# matches the protected #305 operator, including file type and mode.
PROVIDER_OPERATOR_PATHS = (
    '.github/workflows/jems-dev-runtime-update.yml', 'scripts/ops/dev_provider_controller.py',
    'scripts/ops/dev_runtime_update.py', 'scripts/ops/dev_promoted_design_baseline.py',
)
NATIVE_CHECK = {'context': 'auth-contract', 'integration_id': 15368}
NATIVE_WORKFLOW = '.github/workflows/trusted-device-security.yml'
NATIVE_WORKFLOW_ID = 422646577
NATIVE_STORAGE_STEP = 'WebKit transactional storage and complete recovery'
PRIVATE_ENTRY_STEP = 'Chromium and WebKit private entry and responsive acceptance'
ARTWORK_STEP = 'WebKit automatic artwork copies and interrupted outbox'
PARENT_RECOVERY_STEP = 'Parent journeys, guarded backups and privacy request recovery'
DESIGN_ARTWORK_STEP = 'Verify exact native artwork and WebKit derivative replay'
# These reviewed inputs select the newly enrolled device test inside the existing
# WebKit storage step. Its shell aggregates every exit code; there is no per-command artifact.
DESIGN_STORAGE_INPUTS = {
    NATIVE_WORKFLOW: 'f5bbfdbc062447b251d91289427f8cb45f4969e3',
    'tests/beta-generated-recovery.test.ts': '094a9176e9cbcbe966a49a895496904d7ca2e21b',
    'tests/beta-family-cloud-browser.ts': 'eefe23cfa5960cf98ef621cac717072c5405c606',
}
DESIGN_ART_SUITE = 'browser-generated'
DESIGN_ART_COMMANDS = (('node', '--import', 'tsx', 'tests/connected-game-art-browser.cjs'),
                       ('node', '--import', 'tsx', 'tests/art-slot-worker-browser.ts'))
REOPEN_SUITE = 'creation-art'
REOPEN_COMMANDS = (('node', 'tests/sketch-recovery.cjs'), ('node', 'tests/crayon-revision-browser.cjs'))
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


def candidate_record(pr):
    require(isinstance(pr, dict), 'DEV_IMAGE_REVIEW_CANDIDATE_CHANGED')
    head, base = pr.get('head', {}), pr.get('base', {})
    require(type(pr.get('number')) is int and pr['number'] == PR
            and isinstance(head, dict) and isinstance(base, dict)
            and head.get('ref') == 'execution/coordinated-activation' and base.get('ref') == 'main'
            and all(isinstance(value.get('sha'), str) and re.fullmatch(r'[a-f0-9]{40}', value['sha'])
                    and isinstance(value.get('repo'), dict) and value['repo'].get('id') == 1458033181
                    and value['repo'].get('full_name') == planner.REPOSITORY for value in (head, base)),
            'DEV_IMAGE_REVIEW_CANDIDATE_CHANGED')
    return {'state': pr.get('state'), 'draft': pr.get('draft'), 'merged': pr.get('merged'),
            'head': head['sha'], 'base': base['sha'],
            'merge': pr.get('merge_commit_sha') if pr.get('state') == 'closed' else None}


def verify_current(request):
    require(all(isinstance(request.get(key), str) and re.fullmatch(r'[a-f0-9]{40}', request[key])
                for key in ('source', 'candidate')), 'DEV_IMAGE_CANDIDATE_AND_SOURCE_REQUIRED')
    protected.current_main(request['source'])
    current = candidate_record(github(f'pulls/{PR}'))
    if current['state'] == 'open' and current['draft'] is True and current['merged'] is False:
        require(current['head'] == request['candidate'], 'DEV_IMAGE_REVIEW_CANDIDATE_CHANGED')
        kind = 'dev'
    else:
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
        kind = 'release'
    require(candidate_record(github(f'pulls/{PR}')) == current, 'DEV_IMAGE_REVIEW_CANDIDATE_CHANGED')
    protected.current_main(request['source'])
    return kind



class DrawingSourceReads(environment_github.GitHub):
    """Reuse content-addressed Git objects between the repeated source gates of one process."""

    retry_unavailable_reads = True
    OBJECT = re.compile(re.escape(environment_github.PREFIX) + r'/git/(commits|blobs|trees)/([a-f0-9]{40})(\?recursive=1)?')

    def __init__(self, root=ROOT):
        self.root = root

    def _remote(self, endpoint, method='GET', data=None):
        try:
            return super().request(endpoint, method, data)
        except environment_github.GitHubError as error:
            if method != 'GET' or data is not None or not str(error).startswith('GITHUB_API_'):
                raise
            # Only emit a fixed route family. IDs, queries and response bodies can contain private data.
            path = endpoint.removeprefix(environment_github.PREFIX + '/').partition('?')[0].split('/')
            group = path[0] if path[0] in ('branches', 'commits', 'compare', 'pulls', 'environments', 'deployments') else 'repository'
            if len(path) > 1 and path[0] == 'git' and path[1] in ('commits', 'trees', 'blobs'):
                group = 'git_' + path[1]
            elif len(path) > 1 and path[0] == 'actions' and path[1] in ('workflows', 'jobs', 'runs', 'artifacts'):
                group = 'actions_' + path[1]
            check = str(error) + '_READ_' + group.upper()
            if isinstance(error, environment_github.GitHubHTTPError):
                raise environment_github.GitHubHTTPError(check, error.retry_delay) from None
            raise environment_github.GitHubError(check) from None

    @lru_cache(maxsize=192)
    def _object(self, endpoint, collection, oid):
        local = dev_source_objects.read(self.root, collection, oid)
        if local is not None:
            return local
        return self._remote(endpoint)

    def request(self, endpoint, method='GET', data=None):
        match = self.OBJECT.fullmatch(endpoint)
        if method == 'GET' and data is None and match:
            collection, oid, recursive = match.groups()
            if (collection == 'trees') == bool(recursive):
                return deepcopy(self._object(endpoint, collection, oid))
        return self._remote(endpoint, method, data)


_drawing_reads = DrawingSourceReads()
_forward_reads = DrawingSourceReads()
_forward_reads.conditional_reads = environment_github.ConditionalJSONReads()


def source_api(candidate):
    if candidate in (environment_github.DEV_ONLY_MERGED_SOURCE, environment_github.DEV_ARTWORK_BASE,
                     environment_github.DEV_OFFLINE_CANDIDATE):
        return environment_github.GitHub()
    return _drawing_reads

def interrupted_promotion_request(request):
    feedback = environment_github.dev_feedback
    return (request.get('candidate') == feedback.SYNTHETIC_STAGE_RECOVERY_BASE
            and request.get('source') not in (request['candidate'], feedback.INTERRUPTED_PROMOTION_BASE)
            and not (request.get('operation') in PROVIDER_READ_OPERATIONS and feedback.SYNTHETIC_PROVIDER_ENROLLMENT is not None))


def verify_update_candidate(request, api=None, *, provider_preflight=False, fixed_controller=None):
    """Allow the existing #226 inputs and the explicitly reviewed DEV repair merges."""
    candidate, source = request.get('candidate'), request.get('source')
    require(all(isinstance(s, str) and re.fullmatch(r'[a-f0-9]{40}', s) for s in (candidate, source)),
            'DEV_IMAGE_CANDIDATE_AND_SOURCE_REQUIRED')
    if candidate == environment_github.DEV_ONLY_MERGED_SOURCE:
        return verify_current(request)
    g = environment_github
    if candidate == source and g.dev_feedback.SYNTHETIC_DEV_CHECKPOINT is not None:
        reader = api or source_api(candidate)
        if g.dev_feedback.synthetic_dev_release(g, reader, candidate, verify_ci=True):
            require(not provider_preflight and request.get('operation') not in PROVIDER_READ_OPERATIONS
                    and not request.get('servicesRetry') and fixed_controller is None,
                    'DEV_SYNTHETIC_IMAGE_ONLY_ROUTE_REQUIRED')
            protected.current_main(source)
            return 'release'
    if interrupted_promotion_request(request):
        require(request.get('operation') == 'promote' and not provider_preflight
                and not request.get('servicesRetry') and fixed_controller is None
                and g.dev_feedback.interrupted_promotion_controller(
                    g, api or _forward_reads, candidate, source, verify_ci=True),
                'DEV_INTERRUPTED_PROMOTION_CONTROLLER_REQUIRED')
        protected.current_main(source)
        return 'release'
    if candidate == g.dev_feedback.SYNTHETIC_STAGE_RECOVERY_BASE and source != candidate:
        if provider_preflight and g.dev_feedback.SYNTHETIC_PROVIDER_ENROLLMENT is not None:
            require(request.get('operation') in PROVIDER_READ_OPERATIONS and not request.get('servicesRetry')
                    and fixed_controller is None and g.dev_feedback.synthetic_provider_controller(
                        g, api or source_api(candidate), candidate, source, verify_ci=True),
                    'DEV_SYNTHETIC_PROVIDER_CONTROLLER_REQUIRED')
            protected.current_main(source)
            return 'release'
        require(not provider_preflight and request.get('operation') in ('stage', 'promote')
                and not request.get('servicesRetry') and fixed_controller is None
                and g.dev_feedback.synthetic_stage_recovery_controller(
                    g, api or source_api(candidate), candidate, source, verify_ci=True),
                'DEV_SYNTHETIC_STAGE_RECOVERY_CONTROLLER_REQUIRED')
        protected.current_main(source)
        return 'release'
    # The historical draft lane still verifies its original live PR and exact head.
    original = candidate_record(github(f'pulls/{PR}'))
    if original['state'] == 'open':
        return verify_current(request)
    require(original['state'] == 'closed' and original['merged'] is True and original['draft'] is False
            and original['merge'] == environment_github.DEV_ONLY_MERGED_SOURCE, 'DEV_IMAGE_REVIEW_CANDIDATE_CHANGED')
    return reviewed_release(request, api or source_api(candidate), protected.current_main,
                            provider_preflight=provider_preflight, fixed_controller=fixed_controller)


def provider_controller_matches(api, candidate, source, current):
    g = environment_github
    feedback = g.dev_feedback
    if feedback.forward_provider_controller(g, api, candidate, source):
        return True
    if feedback.initial_provider_controller(g, api, candidate, source, current, provider_read=True):
        return True
    if feedback.FIXED_PIN not in current or not feedback.fixed_build_controller(g, api, candidate, source):
        return False
    # fixed_build_controller verifies the genuine #305 merge and its entire
    # tree against FIXED_PROVIDER_HEAD before admitting its exact #306 successor.
    original = g._files(api, feedback.FIXED_PROVIDER_HEAD)
    return all(path in original and original[path][:2] == ('100644', 'blob')
               and current.get(path) == original[path] for path in PROVIDER_OPERATOR_PATHS)


def reviewed_release(request, api, current_main, *, provider_preflight=False, fixed_controller=None):
    """Check the installed release set, including its application and operator trees."""
    candidate, source = request['candidate'], request['source']
    current_main(source)
    require(environment_github.reviewed_dev_repair(api, candidate), 'DEV_IMAGE_REVIEWED_REPAIR_REQUIRED')
    if source != candidate:
        require(environment_github._descends_from(api, source, candidate), 'DEV_IMAGE_REPAIR_NOT_IN_HELD_MAIN')
        # Both the old and repaired applications are intentionally held out of TEST.
        # The operator must specifically retain the repaired application, including file modes.
        candidate_files, current = (environment_github._files(api, item) for item in (candidate, source))
        if environment_github.dev_feedback.MODULE in candidate_files:
            feedback = environment_github.dev_feedback
            require(environment_github.is_mobile_feedback_merge(api, candidate), 'DEV_IMAGE_FEEDBACK_OPERATOR_CHANGED_APPLICATION')
            if provider_preflight:
                require(request.get('operation') in PROVIDER_READ_OPERATIONS, 'DEV_PROVIDER_QUALIFICATION_READ_REQUIRED')
            if provider_preflight and candidate == feedback.RUNTIME_HISTORY_APPLICATION:
                matches = provider_controller_matches(api, candidate, source, current)
            elif (candidate == feedback.RUNTIME_HISTORY_APPLICATION and request.get('operation') in ('prepare', 'stage', 'promote')
                    and request.get('previousCandidate') == feedback.APPROVED_PREDECESSOR
                    and request.get('previousManifestKind') == 'update'):
                matches = feedback.runtime_history_controller(environment_github, api, source, current,
                                                             operation=request['operation'])
            else:
                matches = feedback.operator_matches(environment_github, api, candidate, source, candidate_files, current)
            if not matches and provider_preflight and candidate != feedback.RUNTIME_HISTORY_APPLICATION:
                matches = feedback.forward_provider_controller(environment_github, api, candidate, source)
            if not matches and fixed_controller is not None:
                require(isinstance(fixed_controller, str) and re.fullmatch(r'[a-f0-9]{40}', fixed_controller)
                        and not provider_preflight, 'DEV_IMAGE_FIXED_CONTROLLER_REQUIRED')
                matches = feedback.fixed_build_controller(environment_github, api, candidate, source) == fixed_controller
            require(matches, 'DEV_IMAGE_FEEDBACK_OPERATOR_CHANGED_APPLICATION')
            current_main(source)
            return 'release'
        delta = environment_github._file_delta(candidate_files, current)
        # An application repair can own a previously operational document.
        # The later operator must retain every reviewed repair path as well.
        reviewed = environment_github.DEV_REPAIR_BLOBS.keys() | environment_github.DEV_NATIVE_BLOBS.keys()
        if candidate != environment_github.DEV_ARTWORK_BASE:
            reviewed |= environment_github.DEV_ARTWORK_BLOBS.keys()
        reviewed |= environment_github._drawing_product_blobs().keys() | environment_github.DEV_OFFLINE_BLOBS.keys()
        # The eligibility check above accepts only the named releases. Earlier
        # candidates retain their own scope, including the pinned #276 release.
        if candidate not in (environment_github.DEV_ARTWORK_BASE, environment_github.DEV_OFFLINE_CANDIDATE,
                             environment_github.DEV_REOPEN_PREDECESSOR):
            reviewed |= environment_github._reopen_product_blobs().keys()
        if candidate == environment_github.DEV_OFFLINE_CANDIDATE and (
                environment_github.DEV_OFFLINE_BLOBS.keys() & delta.keys()
                or environment_github._offline_merge_attempt(api, environment_github._commit_parents(api, source))):
            require(environment_github.reviewed_offline_operator(api, candidate, source, candidate_files, current),
                    'DEV_IMAGE_OFFLINE_OPERATOR_UNVERIFIED')
        else:
            require(all(environment_github._dev_only_operation_path(path) and path not in reviewed for path in delta),
                    'DEV_IMAGE_REPAIR_OPERATOR_CHANGED_APPLICATION')
    current_main(source)
    return 'release'


def repaired_webkit_step(row, job, run, step_name):
    run_id, job_id = run['id'], row['id']
    api_base = f'https://api.github.com/{environment_github.PREFIX}'
    run_url = f'{api_base}/actions/runs/{run_id}'
    run_page = f'https://github.com/{planner.REPOSITORY}/actions/runs/{run_id}'
    job_page = f'{run_page}/job/{job_id}'
    require(run.get('workflow_id') == NATIVE_WORKFLOW_ID and run.get('url') == run_url
            and run.get('html_url') == run_page and job.get('run_url') == run_url
            and job.get('url') == f'{api_base}/actions/jobs/{job_id}' and job.get('html_url') == job_page
            and row.get('html_url') == job_page and row.get('url') == f'{api_base}/check-runs/{job_id}',
            'DEV_IMAGE_REPAIR_NATIVE_WORKFLOW_CHANGED')
    error = 'DEV_IMAGE_REPAIR_WEBKIT_STORAGE' if step_name == NATIVE_STORAGE_STEP else 'DEV_IMAGE_REPAIR_WEBKIT_STEP'
    steps = [step for step in job.get('steps', []) if step.get('name') == step_name]
    require(len(steps) == 1 and steps[0].get('status') == 'completed' and steps[0].get('conclusion') == 'success'
            and ci_evidence.positive(steps[0].get('number')), error + '_NOT_VERIFIED')
    step = steps[0]
    require(ci_evidence.timestamp(job.get('started_at')) <= ci_evidence.timestamp(step.get('started_at'))
            <= ci_evidence.timestamp(step.get('completed_at')) <= ci_evidence.timestamp(job.get('completed_at')),
            error + '_TIME_INVALID')
    return {'workflowId': NATIVE_WORKFLOW_ID, 'runId': run_id, 'jobId': job_id,
            'stepNumber': step['number'], 'stepName': step_name}


def drawing_regressions(api, run, proof, design):
    """Select release-specific artwork commands from the verified first-push receipt.

    The pinned sketch-recovery entry point awaits the accelerated Chromium regression.
    Re-read the same content-addressed aggregate without scheduling another CI run.
    """
    candidate = proof['testedSha']
    receipt, artifact = ci_evidence.read_receipt(api, run, candidate, candidate, time.time())
    require(isinstance(receipt, dict) and isinstance(artifact, dict)
            and ci_evidence.positive(artifact.get('id')) and artifact['id'] == proof.get('receiptArtifactId')
            and isinstance(artifact.get('digest'), str) and ci_evidence.DIGEST.fullmatch(artifact['digest'])
            and artifact['digest'] == proof.get('receiptArchiveSha256')
            and receipt.get('runId') == proof['runId'] == run['id']
            and type(receipt.get('runAttempt')) is int and receipt['runAttempt'] == 1
            and receipt.get('sourceSha') == candidate
            and isinstance(receipt.get('identity'), dict) and receipt['identity'].get('sourceSha') == candidate
            and isinstance(proof.get('sourceTree'), str) and re.fullmatch(r'[a-f0-9]{40}', proof['sourceTree'])
            and receipt['identity'].get('sourceTree') == proof['sourceTree']
            and isinstance(proof.get('buildSha256'), str) and ci_evidence.DIGEST.fullmatch(proof['buildSha256'])
            and receipt.get('buildSha256') == proof['buildSha256'], 'DEV_IMAGE_REOPEN_RECEIPT_MISMATCH')
    def select(suite, commands, error):
        suites = receipt.get('suites')
        selected = [row for row in suites if isinstance(row, dict) and row.get('id') == suite] if isinstance(suites, list) else []
        require(len(selected) == 1 and selected[0].get('status') == 'success'
                and selected[0].get('sourceSha') == candidate and selected[0].get('buildSha256') == proof['buildSha256']
                and isinstance(selected[0].get('commands'), list), error + '_SUITE_UNVERIFIED')
        for command in commands:
            matches = [item for item in selected[0]['commands'] if isinstance(item, dict) and item.get('command') == list(command)]
            require(len(matches) == 1 and type(matches[0].get('exitCode')) is int and matches[0]['exitCode'] == 0,
                    error + '_COMMAND_UNVERIFIED')
        return {'suiteId': suite, 'commands': [list(command) for command in commands],
                'runId': run['id'], 'receiptArtifactId': artifact['id'], 'receiptArchiveSha256': artifact['digest']}

    result = {'drawingReopenRegressions': select(REOPEN_SUITE, REOPEN_COMMANDS, 'DEV_IMAGE_REOPEN_ART')}
    if design:
        result['designConnectedArt'] = select(DESIGN_ART_SUITE, DESIGN_ART_COMMANDS, 'DEV_IMAGE_DESIGN_ART')
    return result


FEEDBACK_PROOF = 'mobileFeedbackRelease'
DESIGN_PROOF = 'designIntentRelease'
APPROVED_PROOF = 'approvedApplicationRelease'


def feedback_marker(api, candidate):
    feedback = environment_github.dev_feedback
    release = feedback.matching_release(environment_github, api, candidate)
    if release is not None and release.pr == feedback.DESIGN_PR:
        return DESIGN_PROOF
    if release is not None and (release.pr == feedback.APPROVED_PR or release.head == feedback.FORWARD_HEAD):
        return APPROVED_PROOF
    return FEEDBACK_PROOF


def design_storage_inputs(name, candidate):
    feedback = environment_github.dev_feedback
    if name == APPROVED_PROOF and candidate != feedback.FORWARD_BASE:
        return {**DESIGN_STORAGE_INPUTS, NATIVE_WORKFLOW: feedback.FORWARD_NATIVE_BLOB}
    return DESIGN_STORAGE_INPUTS


# Audit the original application receipt at its first protected staging.
# Only the #329 provider successor can use this evidence. A separate, fresh
# full run on the current controller is always required. The historical
# archive must remain live and match the pinned first push independently.
PROVIDER_RECOVERY_RUN = environment_github.dev_feedback.SYNTHETIC_PROVIDER_RECOVERY_PUSH
PROVIDER_RECOVERY_TREE = '846fad31d3312338b863518023a324466d4fc5b4'
PROVIDER_APPLICATION_RUN = 47941764940
PROVIDER_APPLICATION_ARCHIVE = 16116370055
PROVIDER_APPLICATION_DIGEST = 'sha256:71f9e1383ad50ece1e289e331f927c9724164def82b401f21f17027e5e8976e5'


def provider_application_ci(request, api):
    feedback = environment_github.dev_feedback
    candidate, source = request['candidate'], request['source']
    enrollment = feedback.SYNTHETIC_PROVIDER_ENROLLMENT
    require(request.get('operation') in PROVIDER_READ_OPERATIONS
            and candidate == feedback.SYNTHETIC_STAGE_RECOVERY_BASE and source != candidate
            and isinstance(enrollment, tuple) and len(enrollment) == 7
            and enrollment[0] == feedback.SYNTHETIC_PROVIDER_FORWARD_CONTROLLER
            and enrollment[3] == feedback.SYNTHETIC_PROVIDER_ORIGINAL_STAGE,
            'DEV_PROVIDER_RESERVED_SOURCE_REQUIRED')
    current = ci_evidence.verify_full_ci(api, source, 'release', None,
                                         review_profile_path=ci_evidence.RUNTIME_REVIEW_PROFILE)
    require(current.get('testedSha') == current.get('sourceHeadSha') == source
            and current.get('runAttempt') == 1 and ci_evidence.positive(current.get('runId')),
            'DEV_PROVIDER_CURRENT_CI_REQUIRED')
    # verify_full_ci downloads the unique receipt for this run and verifies
    # its archive digest, source, live expiry, original suites and commands.
    recovery = ci_evidence.verify_full_ci(api, enrollment[0], 'release', None,
                                          review_profile_path=ci_evidence.RUNTIME_REVIEW_PROFILE)
    push = api.request(f'{environment_github.PREFIX}/actions/runs/{PROVIDER_RECOVERY_RUN}')
    require(environment_github._valid_run(push, enrollment[0], ci_evidence.WORKFLOW)
            and push.get('id') == PROVIDER_RECOVERY_RUN and push.get('run_attempt') == 1
            and push.get('event') == 'push' and push.get('head_branch') == 'main'
            and recovery.get('testedSha') == recovery.get('sourceHeadSha') == enrollment[0]
            and recovery.get('sourceTree') == PROVIDER_RECOVERY_TREE
            and recovery.get('runAttempt') == 1 and recovery.get('runId') == PROVIDER_RECOVERY_RUN
            and ci_evidence.positive(recovery.get('receiptArtifactId'))
            and isinstance(recovery.get('receiptArchiveSha256'), str)
            and ci_evidence.DIGEST.fullmatch(recovery['receiptArchiveSha256']),
            'DEV_PROVIDER_RECOVERY_PUSH_CHANGED')
    # The stage is also authenticated against its native terminal report and
    # independent owner review by check_provider_release_reports.
    run_id, job_id, _ = enrollment[3]
    job = api.request(f'{environment_github.PREFIX}/actions/jobs/{job_id}')
    require(job.get('id') == job_id and job.get('run_id') == int(run_id)
            and job.get('head_sha') == feedback.SYNTHETIC_PROVIDER_STAGE_CONTROLLER
            and job.get('run_attempt') == 1 and job.get('conclusion') == 'success'
            and job.get('status') == 'completed' and job.get('name') == 'update',
            'DEV_PROVIDER_ORIGINAL_STAGE_REQUIRED')
    staged_at = ci_evidence.timestamp(job.get('started_at'))
    require(staged_at <= time.time(), 'DEV_PROVIDER_ORIGINAL_STAGE_REQUIRED')
    original = ci_evidence.verify_full_ci(api, candidate, 'release', None, now=staged_at,
                                          review_profile_path=ci_evidence.RUNTIME_REVIEW_PROFILE)
    require(original.get('runId') == PROVIDER_APPLICATION_RUN
            and original.get('receiptArtifactId') == PROVIDER_APPLICATION_ARCHIVE
            and original.get('receiptArchiveSha256') == PROVIDER_APPLICATION_DIGEST,
            'DEV_PROVIDER_ORIGINAL_ARCHIVE_CHANGED')
    artifact = api.request(f'{environment_github.PREFIX}/actions/artifacts/{PROVIDER_APPLICATION_ARCHIVE}')
    require(artifact.get('id') == PROVIDER_APPLICATION_ARCHIVE
            and artifact.get('digest') == PROVIDER_APPLICATION_DIGEST
            and artifact.get('expired') is False and ci_evidence.timestamp(artifact.get('expires_at')) > time.time(),
            'DEV_PROVIDER_ORIGINAL_ARCHIVE_EXPIRED')
    return {**original, 'applicationVerifiedAtStage': run_id, 'providerControllerCI': current,
            'recoveryControllerCI': recovery}


def synthetic_source_matches(request, api, *, provider_history):
    """Reopen the same protected history used by the original source gate."""
    g = environment_github
    feedback = g.dev_feedback
    candidate, source = request['candidate'], request['source']
    operation = request.get('operation')
    if feedback.SYNTHETIC_DEV_CHECKPOINT is None or candidate != feedback.SYNTHETIC_STAGE_RECOVERY_BASE:
        return False
    if provider_history:
        # The registered controller verifies #321 through #329 and #324. Reopening
        # #321 separately would apply the current CI window to the three pinned
        # historical reviews outside their reserved archive context.
        return (operation in PROVIDER_READ_OPERATIONS and source != candidate
                and feedback.synthetic_provider_controller(g, api, candidate, source))
    return (feedback.synthetic_dev_release(g, api, candidate)
            and (candidate == source or feedback.synthetic_stage_recovery_controller(g, api, candidate, source)
                 or (operation == 'promote' and feedback.interrupted_promotion_controller(g, api, candidate, source))
                 or (operation in PROVIDER_READ_OPERATIONS
                     and feedback.synthetic_provider_controller(g, api, candidate, source))))


def repaired_ci(request, api, *, recheck=None, ordinary_decision=None):
    """Tie every required check, release-specific WebKit step and full receipt to first-attempt main pushes."""
    candidate = request['candidate']
    feedback = environment_github.dev_feedback
    enrollment = feedback.SYNTHETIC_PROVIDER_ENROLLMENT
    provider_history = (request.get('operation') in PROVIDER_READ_OPERATIONS
                        and candidate == feedback.SYNTHETIC_STAGE_RECOVERY_BASE
                        and isinstance(enrollment, tuple) and len(enrollment) == 7 and recheck is not None)
    if provider_history:
        proof = provider_application_ci(request, api)
    else:
        proof = ci_evidence.verify_full_ci(api, candidate, 'release', None,
                                          review_profile_path=ci_evidence.RUNTIME_REVIEW_PROFILE)
    require(isinstance(proof, dict) and proof.get('sourceHeadSha') == proof.get('testedSha') == candidate
            and proof.get('runAttempt') == 1 and ci_evidence.positive(proof.get('runId')),
            'DEV_IMAGE_REPAIR_FULL_CI_NOT_VERIFIED')
    policy = environment_github.required_checks(json.loads((ROOT / 'ops/github-main-ruleset.json').read_text()))
    require({p['context'] for p in policy} == set(environment_github.CHECK_WORKFLOWS),
            'DEV_IMAGE_REPAIR_CHECK_POLICY_CHANGED')
    prefix = environment_github.PREFIX
    rows = api.pages(f'{prefix}/commits/{candidate}/check-runs?filter=all', 'check_runs')
    workflow_runs = {}
    native = None
    for requirement in [*policy, NATIVE_CHECK]:
        name = requirement['context']
        matches = [r for r in rows if r.get('name') == name and r.get('head_sha') == candidate
                   and r.get('app', {}).get('id') == requirement['integration_id']]
        require(matches, 'DEV_IMAGE_REPAIR_REQUIRED_CHECK_MISSING')
        row = max(matches, key=lambda r: environment_github.positive_int(r.get('id'), 'CHECK_ID'))
        require(row.get('status') == 'completed' and row.get('conclusion') == 'success'
                and environment_github.check_provenance(api, row, candidate), 'DEV_IMAGE_REPAIR_REQUIRED_CHECK_UNVERIFIED')
        job = api.request(f"{prefix}/actions/jobs/{row['id']}")
        run_id = job.get('run_id')
        require(ci_evidence.positive(run_id) and job.get('run_attempt') == 1 and job.get('id') == row['id']
                and row['details_url'] == f"https://github.com/{planner.REPOSITORY}/actions/runs/{run_id}/job/{row['id']}",
                'DEV_IMAGE_REPAIR_FIRST_PUSH_REQUIRED')
        workflow = NATIVE_WORKFLOW if requirement == NATIVE_CHECK else environment_github.CHECK_WORKFLOWS[name]
        if workflow not in workflow_runs:
            run = api.request(f'{prefix}/actions/runs/{run_id}')
            require(run.get('id') == run_id and run.get('event') == 'push' and run.get('head_branch') == 'main'
                    and run.get('run_attempt') == 1 and environment_github._valid_run(run, candidate, workflow),
                    'DEV_IMAGE_REPAIR_FIRST_PUSH_REQUIRED')
            workflow_runs[workflow] = run
        current = workflow_runs[workflow]
        require(current['id'] == run_id, 'DEV_IMAGE_REPAIR_CHECK_RUN_MISMATCH')
        if requirement == NATIVE_CHECK:
            native = row, job, current
            proof = {**proof, 'nativeWebKitStorage': repaired_webkit_step(row, job, current, NATIVE_STORAGE_STEP)}
            if candidate != environment_github.DEV_ARTWORK_BASE:
                proof['privateEntryWebKit'] = repaired_webkit_step(row, job, current, PRIVATE_ENTRY_STEP)
                proof['artworkContinuityWebKit'] = repaired_webkit_step(row, job, current, ARTWORK_STEP)
                if candidate != environment_github.DEV_OFFLINE_CANDIDATE:
                    proof['drawingParentJourneys'] = repaired_webkit_step(row, job, current, PARENT_RECOVERY_STEP)
    require(workflow_runs[ci_evidence.WORKFLOW]['id'] == proof['runId'], 'DEV_IMAGE_REPAIR_CI_PUSH_MISMATCH')
    require((recheck or verify_update_candidate)(request, api) == 'release', 'DEV_IMAGE_REPAIR_CHANGED_DURING_CI')
    if candidate in (environment_github.DEV_ARTWORK_BASE, environment_github.DEV_OFFLINE_CANDIDATE):
        return proof
    if ordinary_decision is None and environment_github.is_drawing_save_merge(api, candidate):
        proof['drawingSaveRelease'] = candidate
        return proof
    require(ci_evidence.positive(proof.get('receiptArtifactId')), 'DEV_IMAGE_DRAWING_MERGE_UNVERIFIED')
    g = environment_github
    if synthetic_source_matches(request, api, provider_history=provider_history):
        require(ordinary_decision is None, 'DEV_SYNTHETIC_RELEASE_ROUTE_CHANGED')
        proof['syntheticPrivacyRelease'] = candidate
        proof.update(synthetic_runtime_checks(api, candidate, proof, native))
        return proof
    if ordinary_decision is not None:
        require(ordinary_decision['candidate'] == candidate == request['source']
                and ordinary_decision['candidateTree'] == proof.get('sourceTree'), 'DEV_IMAGE_ORDINARY_SOURCE_CHANGED')
        name = ordinary.MARKER
        proof['ownerImageDecision'] = ordinary_decision
    elif environment_github.is_drawing_reopen_merge(api, candidate):
        name = 'drawingReopenRelease'
    else:
        require(environment_github.is_mobile_feedback_merge(api, candidate), 'DEV_IMAGE_DRAWING_MERGE_UNVERIFIED')
        name = feedback_marker(api, candidate)
    design = name in (DESIGN_PROOF, APPROVED_PROOF, ordinary.MARKER)
    if design:
        files = environment_github._files(api, candidate)
        inputs = design_storage_inputs(APPROVED_PROOF if name == ordinary.MARKER else name, candidate)
        require(all(files.get(path) == ('100644', 'blob', sha) for path, sha in inputs.items()),
                'DEV_IMAGE_DESIGN_STORAGE_SELECTION_CHANGED')
        proof['designOriginalArtworkWebKit'] = repaired_webkit_step(*native, DESIGN_ARTWORK_STEP)
        proof['designTwoDeviceWebKit'] = {**proof['nativeWebKitStorage'], 'selectedInputs': dict(inputs)}
    proof.update(drawing_regressions(api, workflow_runs[ci_evidence.WORKFLOW], proof, design))
    proof[name] = candidate
    return proof


def synthetic_runtime_checks(api, candidate, proof, native):
    """Require the original protected push for server-specific checks as well as Arcade."""
    g = environment_github
    results = {}
    policies = {
        'game-intelligence-contracts.yml': {'contract', 'sandbox-build'},
        'service-image-contracts.yml': {'service-images'},
    }
    for workflow, names in policies.items():
        runs = api.pages(f'{g.PREFIX}/actions/workflows/{workflow}/runs?event=push&head_sha={candidate}', 'workflow_runs')
        require(len(runs) == 1, 'DEV_SYNTHETIC_ORIGINAL_RUNTIME_CI_REQUIRED')
        run = runs[0]
        require(run.get('event') == 'push' and run.get('head_branch') == 'main' and run.get('run_attempt') == 1
                and g._valid_run(run, candidate, '.github/workflows/' + workflow)
                and ci_evidence.positive(run.get('id')), 'DEV_SYNTHETIC_ORIGINAL_RUNTIME_CI_REQUIRED')
        jobs = api.pages(f"{g.PREFIX}/actions/runs/{run['id']}/attempts/1/jobs", 'jobs')
        require(len(jobs) == len(names) and {j.get('name') for j in jobs} == names
                and all(j.get('status') == 'completed' and j.get('conclusion') == 'success'
                        and j.get('run_attempt') == 1 and j.get('head_sha') == candidate
                        and j.get('run_id') == run['id'] and ci_evidence.positive(j.get('id'))
                        for j in jobs), 'DEV_SYNTHETIC_RUNTIME_JOBS_REQUIRED')
        results[workflow] = {'runId': run['id'], 'jobs': {j['name']: j['id'] for j in jobs}}
    files = g._files(api, candidate)
    inputs = design_storage_inputs(APPROVED_PROOF, candidate)
    require(all(files.get(path) == ('100644', 'blob', sha) for path, sha in inputs.items()),
            'DEV_IMAGE_DESIGN_STORAGE_SELECTION_CHANGED')
    return {'syntheticRuntimeChecks': results, 'designOriginalArtworkWebKit': repaired_webkit_step(*native, DESIGN_ARTWORK_STEP),
            'designTwoDeviceWebKit': {**proof['nativeWebKitStorage'], 'selectedInputs': dict(inputs)},
            **drawing_regressions(api, api.request(f"{g.PREFIX}/actions/runs/{proof['runId']}"), proof, True)}


def ordinary_source_decision(request, api, controller):
    return ordinary.decision(environment_github, api, request, controller,
                             plan_creation_time=plan_creation_time, now=protected.utc_now())


def fixed_release_evidence(request, api, controller):
    require(isinstance(controller, str) and bool(re.fullmatch(r'[a-f0-9]{40}', controller)),
            'DEV_IMAGE_FIXED_CONTROLLER_REQUIRED')
    candidate = request['candidate']
    use_ordinary = (request['source'] == candidate and candidate != environment_github.DEV_ONLY_MERGED_SOURCE
                    and not environment_github.reviewed_dev_repair(api, candidate))
    if use_ordinary:
        enrollment = ordinary_source_decision(request, api, controller)
        def recheck(req, reader):
            require(ordinary_source_decision(req, reader, controller) == enrollment, 'DEV_IMAGE_ORDINARY_SOURCE_CHANGED')
            return 'release'
        return repaired_ci(request, api, recheck=recheck, ordinary_decision=enrollment)

    def recheck(req, reader):
        return verify_update_candidate(req, reader, fixed_controller=controller)
    require(recheck(request, api) == 'release', 'FIXED_BUILD_WITNESS_RELEASE')
    return repaired_ci(request, api, recheck=recheck)


def qualify_image_source(request, api=None, *, fixed_controller=None):
    if fixed_controller is not None and request['candidate'] != environment_github.DEV_ONLY_MERGED_SOURCE:
        fixed_release_evidence(request, api or source_api(request['candidate']), fixed_controller)
        return 'release'
    kind = verify_update_candidate(request, api)
    if kind == 'release' and request['candidate'] != environment_github.DEV_ONLY_MERGED_SOURCE:
        repaired_ci(request, api or source_api(request['candidate']))
    return kind


def plan_creation_time(request, phase, *, get=None):
    run = (get or github)(f"actions/runs/{request['planRun']}")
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


def submit(cloud, proposal, request, *, root=ROOT, verify_source=qualify_image_source, clock=protected.utc_now,
           fixed_admission=None):
    cloud.verify_target()
    manifest = {**proposal['target'], 'sourceSha': proposal['candidate']}
    pending = {}
    for name, spec in proposal['builds'].items():
        key = f"{proposal['candidate']}/{name}/"
        evidence = {'planRunId': proposal['planRunId'], 'planSha256': request['planSha256'], 'submitRunId': request['run']}
        if fixed_admission is not None:
            evidence['fixedBuildAdmission'] = fixed_admission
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
            fixed_controller = os.environ.get('JEMS_BUILD_CONTROLLER_SOURCE') if args.phase in ('plan', 'preflight') else None
            qualify_image_source(request, fixed_controller=fixed_controller or None)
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
