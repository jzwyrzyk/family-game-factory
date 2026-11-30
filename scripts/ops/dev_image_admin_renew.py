#!/usr/bin/env python3
"""Renew only the reviewed conditions from the installed DEV image setup."""

import argparse
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import os
import re
import sys

import b1_admin_bootstrap as bootstrap
import dev_foundation_apply as policies
import dev_foundation_plan as planner
import dev_image_admin_setup as setup


PREVIOUS_EXPIRY = '2026-11-30T00:49:49Z'
RENEWED_EXPIRY = '2026-11-30T02:19:49Z'
TIMESTAMP = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ')
require = planner.require


class Cloud(setup.AdminCloud):
    def __init__(self, email):
        require(re.fullmatch(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}', email)
                and not email.lower().endswith('.gserviceaccount.com'), 'DEV_IMAGE_RENEW_ADMIN_LOGIN_REQUIRED')
        super().__init__(planner.account_token(email))
        self.operator = email

    def raw(self, *args, timeout=90):
        return super().raw(*args, '--account', self.operator, timeout=timeout)


class OriginalWindowView:
    """Reuse the original install checks across an interrupted renewal."""

    def __init__(self, cloud, originals):
        self.cloud, self.originals = cloud, originals

    def get_policy(self, key):
        return self.originals[key]

    def __getattr__(self, name):
        return getattr(self.cloud, name)


def replace_member(policy, member, role, before, after):
    if before == after:
        return policy
    matches = [binding for binding in policy['bindings'] if binding['role'] == role
               and binding.get('condition') == before and member in binding['members']]
    require(len(matches) == 1 and matches[0]['members'].count(member) == 1, 'DEV_IMAGE_RENEW_DUPLICATE_BINDING')
    binding = matches[0]
    binding['members'].remove(member)
    if not binding['members']:
        policy['bindings'].remove(binding)
    merged, _ = bootstrap.add_binding(policy, member, role, after)
    return merged


def versions(key, policy, previous, renewed):
    policies.exact_policy(policy)
    seen = [(member, binding['role'], binding.get('condition')) for binding in policy.get('bindings', [])
            for member in binding['members'] if key == setup.ACCOUNT_POLICY or member in {setup.MEMBER, setup.SUBJECT}]
    require(len(seen) == len(previous) and all(grant in previous + renewed for grant in seen),
            'DEV_IMAGE_RENEW_EXISTING_GRANT_MISMATCH')
    original, updated = deepcopy(policy), deepcopy(policy)
    for old, new in zip(previous, renewed):
        member, role, old_guard = old
        new_guard = new[2]
        matches = [entry for entry in seen if entry in (old, new)]
        require(len(matches) == 1, 'DEV_IMAGE_RENEW_EXISTING_GRANT_MISMATCH')
        current_guard = matches[0][2]
        original = replace_member(original, member, role, current_guard, old_guard)
        updated = replace_member(updated, member, role, current_guard, new_guard)
    return original, updated


def renew(cloud, source, condition, expiry, approved_sha, *, verify_gate=setup.github_gate):
    previous, renewed = setup.scope(PREVIOUS_EXPIRY), setup.scope(expiry)
    current = {key: cloud.get_policy(key) for key in previous}
    originals, updates = {}, {}
    for key in previous:
        originals[key], updates[key] = versions(key, current[key], previous[key], renewed[key])
    roles, no_account, no_provider, missing = setup.read_setup(OriginalWindowView(cloud, originals), condition, PREVIOUS_EXPIRY)
    require(not (roles or no_account or no_provider or any(missing.values())), 'DEV_IMAGE_RENEW_FULL_PRIOR_SETUP_REQUIRED')
    changes = [key for key in previous if any(guard is not None for _, _, guard in previous[key])
               and policies.exact_policy(current[key]) != policies.exact_policy(updates[key])]
    proposed = {'target': setup.TARGET, 'operatorSource': source, 'expiresAt': expiry, 'previouslyExpiredAt': PREVIOUS_EXPIRY,
                'policiesToUpdate': [key[1] for key in changes],
                'policyFingerprints': {key[1]: planner.digest({**policies.exact_policy(policy), 'etag': policy['etag']})
                                       for key, policy in current.items()}}
    digest = planner.digest(proposed)
    if approved_sha is None:
        return {'status': 'DEV_IMAGE_RENEW_PLAN', 'planSha256': digest, **proposed}
    require(digest == approved_sha, 'DEV_IMAGE_RENEW_PLAN_CHANGED')
    require(verify_gate(source) == condition, 'DEV_IMAGE_RENEW_GATE_CHANGED')
    for key in changes:
        cloud.set_policy(key, updates[key])
        require(policies.exact_policy(cloud.get_policy(key)) == policies.exact_policy(updates[key]),
                'DEV_IMAGE_RENEW_POLICY_READBACK_MISMATCH')
    for key in previous:
        require(policies.exact_policy(cloud.get_policy(key)) == policies.exact_policy(updates[key]),
                'DEV_IMAGE_RENEW_POLICY_READBACK_MISMATCH')
    roles, no_account, no_provider, missing = setup.read_setup(cloud, condition, expiry)
    require(not (roles or no_account or no_provider or any(missing.values())), 'DEV_IMAGE_RENEW_SCOPE_READBACK_FAILED')
    return {'status': 'DEV_IMAGE_RENEW_VERIFIED', 'planSha256': digest, 'target': setup.TARGET,
            'expiresAt': expiry, 'policiesUpdated': len(changes), 'buildSubmitted': False}


def require_window(expiry, now):
    end = datetime.fromisoformat(RENEWED_EXPIRY)
    require(expiry == RENEWED_EXPIRY and datetime.fromisoformat(PREVIOUS_EXPIRY) <= now
            and now + timedelta(hours=1) < end <= now + timedelta(hours=4),
            'DEV_IMAGE_RENEW_EXPIRY_OUT_OF_RANGE')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--account', required=True)
    parser.add_argument('--source', required=True)
    parser.add_argument('--expires-at', required=True)
    parser.add_argument('--approve-plan-sha256')
    args = parser.parse_args()
    try:
        require(os.environ.get('GITHUB_ACTIONS') != 'true'
                and not any(key.startswith(('CLOUDSDK_API_ENDPOINT_OVERRIDES_', 'GOOGLE_ENDPOINT', 'GOOGLE_IMPERSONATE_'))
                            or key in {'GOOGLE_OAUTH_ACCESS_TOKEN', 'GOOGLE_CREDENTIALS', 'CLOUDSDK_AUTH_ACCESS_TOKEN',
                                       'CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE', 'CLOUDSDK_AUTH_IMPERSONATE_SERVICE_ACCOUNT'}
                            for key in os.environ), 'DEV_IMAGE_RENEW_TRUSTED_ADMIN_SESSION_REQUIRED')
        require(re.fullmatch(r'[a-f0-9]{40}', args.source) and TIMESTAMP.fullmatch(args.expires_at)
                and (args.approve_plan_sha256 is None or re.fullmatch(r'[a-f0-9]{64}', args.approve_plan_sha256)),
                'DEV_IMAGE_RENEW_EXACT_INPUTS_REQUIRED')
        require_window(args.expires_at, datetime.now(timezone.utc))
        condition = setup.github_gate(args.source)
        result = renew(Cloud(args.account), args.source, condition, args.expires_at, args.approve_plan_sha256)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (planner.DevError, bootstrap.Stop, AttributeError, KeyError, OSError, TypeError, ValueError) as error:
        check = str(error)
        print(json.dumps({'status': 'DEV_IMAGE_RENEW_STOPPED',
                          'check': check if re.fullmatch(r'[A-Z_0-9]{5,95}', check) else type(error).__name__,
                          'stage': getattr(error, 'stage', None)}, sort_keys=True))
        return 2


if __name__ == '__main__':
    sys.exit(main())
