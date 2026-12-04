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
    source = build.pinned_source(env)
    native = images.fixed_release_evidence(request, api, source)
    value, _ = build.caller_envelope(request, api, source, ci_proof=native)
    run = get('actions/runs/' + value['artifacts']['ci']['runId'])
    statement = {'version': 1,'release': value,'reviewerId':356692244,'environment':build.ENV,
                 'policySha256':images.planner.digest(native),'ciTree':native['sourceTree'],
                 'ciStarted':run['run_started_at'],'ciCompleted':run['updated_at'],
                 'created':created.isoformat(),'reviewBy':expires.isoformat()}
    # The caller must already have captured the exact native inputs. Minting proof while its
    # protected job is still qualifying the source would consume most of the certificate lifetime.
    while build.utc() < expires:
        jobs = api.pages(f"{images.environment_github.PREFIX}/actions/runs/{request['run']}/attempts/1/jobs", 'jobs')
        ready = [j for j in jobs if j.get('name') == 'build' and j.get('run_id') == int(request['run'])
                 and j.get('run_attempt') == 1 and j.get('head_sha') == request['source']]
        if len(ready) == 1:
            build.need(ready[0].get('status') != 'completed', 'FIXED_BUILD_CALLER_CLOSED')
            steps = [s for s in ready[0].get('steps',[]) if s.get('name') == 'Prepare reviewed inputs for fixed DEV build']
            if len(steps) == 1 and steps[0].get('conclusion') == 'success':
                break
        time.sleep(5)
    images.protected.current_main(request['source'])
    build.verify_run(get, request)
    images.protected.verify_owner_review(request['run'], environment=build.ENV)
    if 'ownerImageDecision' in native:
        build.need(images.ordinary_source_decision(request, api, source) == native['ownerImageDecision'],
                   'FIXED_BUILD_ORDINARY_ENROLLMENT_CHANGED')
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
