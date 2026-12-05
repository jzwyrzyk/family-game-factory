"""Trusted, review-bound input for the runtime that follows the promoted design release."""
import json
from pathlib import Path
import re

import dev_foundation_plan as planner

APPLICATION = '8195a141317c8eb99b38aea1d8fcbc2145c93c50'
CONTROLLER = '6cb2fae81844001054134e660293149df19aa68d'
RECORD = Path(__file__).resolve().parents[2] / 'ops/release-initiation/dev-approved-design-baseline.json'
# Set only in a separate protected review of the genuine sealed post-promotion capture.
REVIEWED_SHA256 = 'aaa724ce21b6410c58a48956b0dbc6744509b77aa0de4708709eb5e18ee6b354'
HOLD = 'DEV_APPROVED_PROMOTED_DESIGN_BASELINE_REQUIRED'


def reviewed():
    planner.require(isinstance(REVIEWED_SHA256, str) and re.fullmatch('[a-f0-9]{64}', REVIEWED_SHA256)
                    and RECORD.is_file() and not RECORD.is_symlink() and RECORD.stat().st_size <= 30_000, HOLD)
    value = json.loads(RECORD.read_bytes())
    planner.require(isinstance(value, dict) and set(value) == {'baseline', 'sha256', 'githubJobs'}
                    and value['sha256'] == REVIEWED_SHA256 == planner.digest(value['baseline']), HOLD)
    record = value['baseline']
    planner.require(isinstance(record, dict) and record.get('version') == 1 and record.get('kind') == 'promoted-design-dev-baseline' and record.get('application') == APPLICATION
                    and record.get('controller') == CONTROLLER and record.get('projectId') == planner.PROJECT
                    and record.get('region') == planner.target(planner.PROJECT_NUMBER)['region'], HOLD)
    return value


def verify_capture(cloud, target, api):
    # The capture implementation reuses the runtime controller's sealed phase readers.
    from dev_promoted_design_baseline import capture, verify_reviewed_references
    from dev_runtime_images import github
    expected = reviewed()
    verify_reviewed_references(expected, REVIEWED_SHA256, github)
    actual = capture(cloud, target, api)
    planner.require(planner.canonical(actual) == planner.canonical(expected['baseline']), HOLD)


def manifest_identity():
    reference = reviewed()['baseline']['objects']['manifest']
    return APPLICATION, reference['generation'], reference['sha256']


def service_state(component):
    return reviewed()['baseline']['services'][component]


def match_service(component, state):
    expected = service_state(component)
    observed = {key: state[key] for key in ('revision', 'image', 'runtimeSha256', 'generation', 'traffic')}
    observed['uid'] = state['resourceVersion']['uid']
    planner.require(planner.canonical(observed) == planner.canonical(expected), 'DEV_APPROVED_PREDECESSOR_SERVICE_CHANGED')


def require_receipt(record):
    planner.require(record.get('designBaselineSha256') == reviewed()['sha256'], 'DEV_APPROVED_PREDECESSOR_RECEIPT_CHANGED')
