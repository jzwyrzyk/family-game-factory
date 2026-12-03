#!/usr/bin/env python3
"""Independently verify one active native release and issue only a request-bound proof."""
from datetime import timedelta
import json
import os
from pathlib import Path
import sys
import time

import dev_fixed_build as build
import dev_fixed_build_proof as proof

images = build.images


def witness(env):
    api = images.source_api(env['DEV_IMAGE_CANDIDATE'])
    get = lambda path: api.request(images.environment_github.PREFIX + '/' + path)
    request = {'source':env['GITHUB_SHA'], 'run':env['GITHUB_RUN_ID'], 'candidate':env['DEV_IMAGE_CANDIDATE'],
               'planRun':env['DEV_IMAGE_PLAN_RUN_ID'], 'planSha256':env['DEV_IMAGE_PLAN_SHA256']}
    build.need(env['DEV_IMAGE_SOURCE'] == request['source'] and env['GITHUB_ACTOR'] == env['GITHUB_TRIGGERING_ACTOR']
               == build.BOT['login'] and env['GITHUB_ACTOR_ID'] == str(build.BOT['id']) and
               env['GITHUB_RUN_ATTEMPT'] == '1' and env['GITHUB_REF'] == 'refs/heads/main' and
               env['GITHUB_EVENT_NAME'] == 'workflow_dispatch', 'FIXED_BUILD_WITNESS_CONTEXT')
    created = images.plan_creation_time(request, 'build', get=get)
    expires = created + timedelta(hours=1)
    while build.utc() < expires:
        status = get('actions/runs/' + request['run'])
        build.need(status['status'] in ('queued','waiting','in_progress','pending','requested'), 'FIXED_BUILD_RUN_CLOSED')
        reviews = get('actions/runs/' + request['run'] + '/approvals')
        if reviews:
            images.protected.require_owner_review(reviews, build.ENV)
            break
        time.sleep(15)
    build.need(build.utc() < expires, 'FIXED_BUILD_PLAN_EXPIRED')
    images.protected.current_main(request['source'])
    build.verify_run(get, request)
    build.need(images.verify_update_candidate(request, api) == 'release', 'FIXED_BUILD_WITNESS_RELEASE')
    native = images.repaired_ci(request, api)
    source = build.pinned_source(env)
    value, _ = build.caller_envelope(request, api, source, ci_proof=native)
    run = get('actions/runs/' + value['artifacts']['ci']['runId'])
    statement = {'version': 1,'release': value,'reviewerId':356692244,'environment':build.ENV,
                 'policySha256':images.planner.digest(native),'ciTree':native['sourceTree'],
                 'ciStarted':run['run_started_at'],'ciCompleted':run['updated_at'],
                 'created':created.isoformat(),'reviewBy':expires.isoformat()}
    images.protected.current_main(request['source'])
    build.verify_run(get, request)
    images.protected.verify_owner_review(request['run'], environment=build.ENV)
    build.need(build.utc() < expires,'FIXED_BUILD_PLAN_EXPIRED')
    signature = proof.request_oidc(proof.audience(statement))
    destination = Path(env['RUNNER_TEMP']) / 'dev-fixed-build-witness.json'
    with destination.open('x') as out:
        json.dump({'statement':statement,'signature':signature},out,separators=(',',':'))
    print('Recorded the independent native review and immutable release proof.')


if __name__ == '__main__':
    try:
        witness(os.environ)
    except Exception:
        sys.exit('FIXED_BUILD_NATIVE_WITNESS_FAILED')
