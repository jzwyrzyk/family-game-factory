#!/usr/bin/env python3
"""Plan/renew the already installed DEV build scope for one bounded window.

Only contract-exact expired predecessor memberships may be removed. Existing
keyless accounts, roles, providers and owner gates must pass readback; this
helper cannot create or broaden them. The default command is read-only.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import os
import re
import sys

import dev_image_admin_setup as setup

require = setup.require
planner = setup.planner
UTC = r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ'


def window(expires_at, now):
    require(isinstance(expires_at, str) and re.fullmatch(UTC, expires_at), 'DEV_IMAGE_RENEWAL_UTC_EXPIRY_REQUIRED')
    require(now + timedelta(hours=1) < datetime.fromisoformat(expires_at) <= now + timedelta(hours=4),
            'DEV_IMAGE_RENEWAL_EXPIRY_OUT_OF_RANGE')


def without_expired(policy, key, expires_at, now):
    setup.policy_tools.exact_policy(policy)
    expected = setup.scope(expires_at)[key]
    updated, removed = deepcopy(policy), []
    for binding in list(updated.get('bindings', [])):
        for member in list(binding['members']):
            if key != setup.ACCOUNT_POLICY and member not in {setup.MEMBER, setup.SUBJECT}:
                continue
            entry = (member, binding['role'], binding.get('condition'))
            if entry in expected:
                continue
            guard = binding.get('condition')
            match = re.match(r"request\.time < timestamp\('(" + UTC + r")'\)",
                             guard.get('expression', '') if isinstance(guard, dict) else '')
            require(match is not None, 'DEV_IMAGE_RENEWAL_UNREVIEWED_PREDECESSOR')
            previous_expiry = match.group(1)
            require(datetime.fromisoformat(previous_expiry) <= now, 'DEV_IMAGE_RENEWAL_PREDECESSOR_STILL_ACTIVE')
            require(entry in setup.scope(previous_expiry)[key], 'DEV_IMAGE_RENEWAL_UNREVIEWED_PREDECESSOR')
            removed.append(entry)
            binding['members'].remove(member)
        if not binding['members']:
            updated['bindings'].remove(binding)
    return updated, removed


class SnapshotCloud:
    """Expose one reviewed policy snapshot to existing setup validation."""
    def __init__(self, cloud, policies):
        self.cloud, self.policies = cloud, policies

    def __getattr__(self, name):
        return getattr(self.cloud, name)

    def get_policy(self, key):
        return deepcopy(self.policies[key])


def read_delta(cloud, condition, expires_at, now):
    current, cleaned, removals = {}, {}, {}
    for key in setup.scope(expires_at):
        current[key] = cloud.get_policy(key)
        cleaned[key], removals[key] = without_expired(current[key], key, expires_at, now)
    missing_roles, missing_account, missing_provider, additions = setup.read_setup(
        SnapshotCloud(cloud, cleaned), condition, expires_at)
    require(not (missing_roles or missing_account or missing_provider), 'DEV_IMAGE_RENEWAL_EXISTING_SETUP_REQUIRED')
    proposed = deepcopy(cleaned)
    for key, values in additions.items():
        for member, role, guard in values:
            proposed[key], _ = setup.bootstrap.add_binding(proposed[key], member, role, guard)
    return current, proposed, removals, additions


def policy_digest(value):
    return planner.digest({**setup.policy_tools.exact_policy(value), 'etag': value['etag']})


def renew(cloud, source, candidate, expires_at, condition, approved_sha=None, *, now=None):
    now = now or datetime.now(timezone.utc)
    window(expires_at, now)
    current, proposed, removals, additions = read_delta(cloud, condition, expires_at, now)
    changes = [key for key in current if setup.policy_tools.exact_policy(current[key]) != setup.policy_tools.exact_policy(proposed[key])]
    plan = {'version': 1, 'target': setup.TARGET, 'operatorSource': source, 'candidate': candidate,
            'expiresAt': expires_at, 'account': setup.runtime.ACCOUNT, 'provider': setup.PROVIDER,
            'providerCondition': condition, 'newPersistentAuthority': False, 'buildSubmitted': False,
            'policies': [{'resource': key[1], 'resourceType': '/'.join(key[0]),
                          'observedSha256': policy_digest(current[key]),
                          'expiredMembershipsToRemove': removals[key], 'grantsToAdd': additions[key]}
                         for key in current],
            'limitation': 'The existing time-bounded build role authorizes DEV builds with the named build account. Exact candidate and recipes remain protected workflow and owner-approval checks.'}
    digest = planner.digest(plan)
    if approved_sha is None:
        return {'status': 'DEV_IMAGE_RENEWAL_PLAN', 'planSha256': digest, **plan}
    require(approved_sha == digest, 'DEV_IMAGE_RENEWAL_PLAN_CHANGED')
    require(setup.github_gate(source) == condition, 'DEV_IMAGE_RENEWAL_GITHUB_SCOPE_CHANGED')
    setup.runtime.qualify_image_source({'source': source, 'candidate': candidate})
    for key in changes:
        fresh = cloud.get_policy(key)
        require(policy_digest(fresh) == policy_digest(current[key]), 'DEV_IMAGE_RENEWAL_POLICY_CHANGED')
        cloud.set_policy(key, proposed[key])
        require(setup.policy_tools.exact_policy(cloud.get_policy(key)) == setup.policy_tools.exact_policy(proposed[key]),
                'DEV_IMAGE_RENEWAL_POLICY_READBACK_FAILED')
    # Read every target and provider again after the additive/expired-only delta.
    remaining_roles, missing_account, missing_provider, remaining = setup.read_setup(cloud, condition, expires_at)
    require(not (remaining_roles or missing_account or missing_provider or any(remaining.values())),
            'DEV_IMAGE_RENEWAL_READBACK_FAILED')
    return {'status': 'DEV_IMAGE_RENEWAL_VERIFIED', 'target': setup.TARGET, 'source': source,
            'candidate': candidate, 'expiresAt': expires_at, 'planSha256': digest,
            'policyChanges': len(changes), 'buildSubmitted': False, 'effectiveBuildAccessVerified': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True)
    parser.add_argument('--candidate', required=True)
    parser.add_argument('--expires-at', required=True)
    parser.add_argument('--approve-plan-sha256')
    args = parser.parse_args()
    try:
        require(os.environ.get('GITHUB_ACTIONS') != 'true'
                and not any(key.startswith(('CLOUDSDK_API_ENDPOINT_OVERRIDES_', 'GOOGLE_ENDPOINT', 'GOOGLE_IMPERSONATE_'))
                            or key in {'GOOGLE_OAUTH_ACCESS_TOKEN', 'GOOGLE_CREDENTIALS', 'CLOUDSDK_AUTH_ACCESS_TOKEN',
                                       'CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE', 'CLOUDSDK_AUTH_IMPERSONATE_SERVICE_ACCOUNT'}
                            for key in os.environ), 'DEV_IMAGE_RENEWAL_TRUSTED_ADMIN_SESSION_REQUIRED')
        require(all(re.fullmatch(r'[a-f0-9]{40}', value) for value in (args.source, args.candidate))
                and (args.approve_plan_sha256 is None or re.fullmatch(r'[a-f0-9]{64}', args.approve_plan_sha256)),
                'DEV_IMAGE_RENEWAL_INPUTS_INVALID')
        require(planner.command(['git', 'rev-parse', 'HEAD']).decode().strip() == args.source
                and not planner.command(['git', 'status', '--porcelain', '--untracked-files=no']),
                'DEV_IMAGE_RENEWAL_CHECKOUT_MISMATCH')
        condition = setup.github_gate(args.source)
        setup.runtime.qualify_image_source({'source': args.source, 'candidate': args.candidate})
        token = planner.command(['gcloud', 'auth', 'print-access-token', '--quiet']).decode().strip()
        require(bool(token) and len(token.split()) == 1, 'DEV_IMAGE_RENEWAL_ADMIN_LOGIN_REQUIRED')
        print(json.dumps(renew(setup.AdminCloud(token), args.source, args.candidate, args.expires_at, condition,
                               args.approve_plan_sha256), sort_keys=True))
        return 0
    except (planner.DevError, setup.bootstrap.Stop, KeyError, ValueError, OSError, TypeError) as error:
        check = str(error)
        print(json.dumps({'status': 'DEV_IMAGE_RENEWAL_STOPPED',
                          'check': check if re.fullmatch(r'[A-Z_0-9]{5,100}', check) else type(error).__name__,
                          'retryAuthorized': False}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
