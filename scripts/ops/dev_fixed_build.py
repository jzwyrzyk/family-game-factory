#!/usr/bin/env python3
"""Submit one approved DEV request or run its independently qualified, fixed Cloud Run Job."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
import time
import sys

import dev_fixed_build_proof as witness
import dev_fixed_build_transport as transport
import dev_runtime_images as images

planner = images.planner
need = planner.require
ENV = images.ENVIRONMENT
EXEC = transport.EXECUTION
SOURCE = 'JEMS_BUILD_CONTROLLER_SOURCE'
BOT = {'id': 362406375, 'login': 'jems-dev-plan-initiator[bot]'}
PARSER_SHA256 = '495d7466ad3cf674001a217d9b98c77bb5be0f6e898720c3d06d329076a3b2ec'
TARGET = {'projectId': planner.PROJECT, 'projectNumber': planner.PROJECT_NUMBER, 'region': 'us-east5'}


def utc():
    return datetime.now(timezone.utc)


def pinned_source(env):
    source = env.get(SOURCE, '')
    need(re.fullmatch(transport.SHA, source), 'FIXED_BUILD_CONTROLLER_PIN_REQUIRED')
    return source


def input_key(run, kind):
    need(re.fullmatch(transport.ID, run) and kind in ('ci', 'plan'), 'FIXED_BUILD_INPUT')
    return f'build-job-inputs/{run}/{kind}.zip'


def result_key(run):
    need(re.fullmatch(transport.ID, run), 'FIXED_BUILD_RESULT')
    return f'build-job-results/{run}.json'


def caller_envelope(request, api, source, *, ci_proof=None):
    proof = ci_proof or images.ci_evidence.verify_full_ci(api, request['candidate'], 'release', None,
                                              review_profile_path=images.ci_evidence.RUNTIME_REVIEW_PROFILE)
    ci = api.request(f"{images.environment_github.PREFIX}/actions/artifacts/{proof['receiptArtifactId']}")
    rows = api.pages(f"{images.environment_github.PREFIX}/actions/runs/{request['planRun']}/artifacts", 'artifacts')
    plans = [row for row in rows if row.get('name') == 'dev-image-plan-' + request['planRun']]
    need(len(plans) == 1 and str(ci['workflow_run']['id']) == str(proof['runId'])
         and str(plans[0]['workflow_run']['id']) == request['planRun'], 'FIXED_BUILD_AUTHENTIC_ARCHIVES')
    entries, raw = {}, {}
    for kind, meta in [('plan', plans[0]), ('ci', ci)]:
        entry = transport.archive_item(meta)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'receipt.zip'
            api.download(meta['id'], path)
            raw[kind] = path.read_bytes()
        need(transport.digest(raw[kind]) == entry['sha256'] and len(raw[kind]) == entry['size'],
             'FIXED_BUILD_ARTIFACT_CHANGED')
        entries[kind] = entry
    proposal = images.ci_evidence.parse_json(transport.plan_document(raw['plan']))
    plan_hash = proposal.pop('planSha256')
    need(plan_hash == request['planSha256'] == planner.digest(proposal) and proposal['target'] == TARGET and
         proposal['operatorSource'] == request['source'] and proposal['candidate'] == request['candidate'] and
         proposal['planRunId'] == request['planRun'] and set(proposal['builds']) == set(images.GROUPS),
         'FIXED_BUILD_PLAN_CHANGED')
    images.require_fresh(proposal, utc())
    return {'version': 1, 'controllerSource': source, 'operatorSource': request['source'],
            'candidate': request['candidate'], 'planRunId': request['planRun'], 'submitRunId': request['run'],
            'planSha256': plan_hash, 'artifacts': entries}, raw


def submit_request(store, value, raw, attestation, clock=utc):
    store.create('build-job-inputs/' + value['submitRunId'] + '/witness.json',
                 planner.canonical(attestation), 'application/json')
    for kind in ('plan', 'ci'):
        store.create(input_key(value['submitRunId'], kind), raw[kind], 'application/zip')
    now = clock()
    key = transport.slot(now)
    record = store.create(key, planner.canonical(value), 'application/json')
    created = datetime.fromisoformat(record['timeCreated'].replace('Z', '+00:00'))
    need(transport.slot(created) == key, 'FIXED_BUILD_SLOT_BOUNDARY')
    # The job receives no argument, environment, account or resource override.
    response = json.loads(store.call(f'https://run.googleapis.com/v2/{transport.RESOURCE}:run', 65536, data=b'{}'))
    execution = response.get('metadata', {}).get('name', '')
    locations = [transport.RESOURCE, transport.RESOURCE.replace(planner.PROJECT, planner.PROJECT_NUMBER)]
    prefix = next((loc + '/executions/' for loc in locations if execution.startswith(loc + '/executions/')), None)
    need(prefix and re.fullmatch(EXEC, execution[len(prefix):]), 'FIXED_BUILD_EXECUTION_ID_UNVERIFIED')
    return {'execution': execution[len(prefix):], 'requestGeneration': record['generation']}


def caller(operation, env):
    request = images.context(env, 'build')
    need(not request.get('servicesRetry'), 'FIXED_BUILD_RETRY_REQUIRES_RECONCILIATION')
    source = pinned_source(env)
    root = Path(env['RUNNER_TEMP']) / 'dev-fixed-image-inputs'
    if operation == 'prepare':
        root.mkdir(mode=0o700)
        images.protected.current_main(request['source'])
        images.protected.verify_owner_review(request['run'], environment=ENV)
        value, raw = caller_envelope(request, images.environment_github.GitHub(), source)
        (root/'request.json').write_bytes(planner.canonical(value))
        for kind, data in raw.items():
            (root/(kind+'.zip')).write_bytes(data)
        return
    planner.credentials(env, TARGET, pool='jems-dev-build-invoke', provider_name='github-approved-image-build',
                        account=transport.INVOKER, mode='fixed_image_invoke')
    store = transport.Storage(transport.INVOKER)
    path = Path(env['RUNNER_TEMP']) / 'dev-fixed-image-execution.json'
    if operation == 'invoke':
        images.protected.current_main(request['source'])
        images.protected.verify_owner_review(request['run'], environment=ENV)
        value = images.ci_evidence.parse_json((root/'request.json').read_bytes())
        identity = {'operatorSource':'source','candidate':'candidate','submitRunId':'run',
                    'planRunId':'planRun','planSha256':'planSha256'}
        need(value['controllerSource'] == source and all(value[k] == request[v] for k,v in identity.items()),
             'FIXED_BUILD_PREPARED_REQUEST_CHANGED')
        raw = {kind: (root/(kind+'.zip')).read_bytes() for kind in ('ci','plan')}
        need(all(transport.digest(data) == value['artifacts'][kind]['sha256'] and
                 len(data) == value['artifacts'][kind]['size'] for kind,data in raw.items()),
             'FIXED_BUILD_PREPARED_ARCHIVE_CHANGED')
        stamp = fetch_witness(images.environment_github.GitHub(), value)
        with path.open('x') as log:
            json.dump(submit_request(store, value, raw, stamp), log)
        return
    expected = json.loads(path.read_bytes())
    deadline = time.monotonic() + 44 * 60
    key = result_key(request['run'])
    while time.monotonic() < deadline:
        meta = store.metadata(key)
        if meta:
            result = images.ci_evidence.parse_json(store.contents(meta, 16384))
            verify_result(result, request, source, expected)
            print(json.dumps({'status': 'DEV_IMAGES_VERIFIED', 'candidate': request['candidate'],
                              'planSha256': request['planSha256'], 'builds': result['builds']}, sort_keys=True))
            print('DEV_FIXED_BUILD_VERIFIED ' + planner.canonical(
                {'execution': expected['execution'], 'planSha256': request['planSha256']}).decode())
            return
        time.sleep(10)
    raise ValueError('FIXED_BUILD_RESULT_NOT_AVAILABLE')


def verify_result(result, request, source, expected):
    need(set(expected) == {'execution', 'requestGeneration'} and re.fullmatch(EXEC, expected['execution'])
         and re.fullmatch(transport.ID, expected['requestGeneration']), 'FIXED_BUILD_EXECUTION_MISMATCH')
    identity = {'status': 'DEV_FIXED_IMAGES_VERIFIED', 'controllerSource': source, 'operatorSource': request['source'],
                'candidate': request['candidate'], 'submitRunId': request['run'], 'planSha256': request['planSha256'],
                'planRunId': request['planRun'], **expected}
    need(set(result) == set(identity) | {'builds'} and all(result.get(k) == v for k, v in identity.items())
         and isinstance(result['builds'], dict) and set(result['builds']) == set(images.GROUPS),
         'FIXED_BUILD_RESULT_MISMATCH')
    ids, generations = set(), set()
    for name, group in images.GROUPS.items():
        row = result['builds'][name]
        need(set(row) == {'buildId', 'receiptGeneration', 'images'} and re.fullmatch(images.images.UUID, row['buildId'])
             and re.fullmatch(transport.ID, row['receiptGeneration']) and set(row['images']) == set(group)
             and all(images.images.valid_image(TARGET, k, v) for k, v in row['images'].items()), 'FIXED_BUILD_IMAGES')
        ids.add(row['buildId'])
        generations.add(row['receiptGeneration'])
    need(len(ids) == len(generations) == 2, 'FIXED_BUILD_GROUPS_MUST_BE_DISTINCT')


def pinned_request(store, parser, source, now):
    def read(meta):
        return parser.request(store.contents(meta, parser.MAX_REQUEST_BYTES), meta, controller_source=source, now=now)

    def finished(meta):
        value = read(meta)
        result = store.metadata(result_key(value['submitRunId']))
        if result is None:
            return False
        row = images.ci_evidence.parse_json(store.contents(result, 16384))
        request = {'source':value['operatorSource'],'candidate':value['candidate'],'run':value['submitRunId'],
                   'planRun':value['planRunId'],'planSha256':value['planSha256']}
        verify_result(row, request, source, {'execution':row.get('execution'),'requestGeneration':meta['generation']})
        return True

    meta = transport.current_request(store, now, finished)
    return meta, read(meta)


def load_archives(store, api, value, parser):
    data = {}
    for kind, item in value['artifacts'].items():
        obj = store.metadata(input_key(value['submitRunId'], kind))
        need(obj is not None, 'FIXED_BUILD_INPUT_MISSING')
        raw = store.contents(obj, transport.MAX_ZIP)
        meta = api.get('actions/artifacts/' + item['id'])
        sha = value['operatorSource'] if kind == 'plan' else value['candidate']
        parser.artifact(raw, item, meta, source=sha)
        name = 'dev-image-plan-' + value['planRunId'] if kind == 'plan' else 'arcade-validation-' + sha + '-1'
        need(meta.get('name') == name, 'FIXED_BUILD_ARTIFACT_NAME')
        data[kind] = raw
    return transport.plan_document(data['plan']), data['ci']


def verify_run(get, request):
    run = get('actions/runs/' + request['run'])
    title = f"DEV images build {request['candidate']} on {request['source']} with plan {request['planSha256']}"
    need(str(run.get('id')) == request['run'] and run.get('path') == images.WORKFLOW_PATH and
         run.get('event') == 'workflow_dispatch' and run.get('run_attempt') == 1 and
         run.get('head_branch') == 'main' and run.get('head_sha') == request['source'] and
         run.get('status') == 'in_progress' and run.get('display_title') == title and
         all(all(run.get(key, {}).get(k) == v for k,v in BOT.items()) for key in ('actor','triggering_actor')) and
         all(run.get(key, {}).get('id') == 1458033181 for key in ('repository','head_repository')),
         'FIXED_BUILD_ACTIVE_PROTECTED_DISPATCH_REQUIRED')


def witness_pin():
    value = (images.ROOT / 'scripts/ops/fixed-build/witness-sha').read_text().strip()
    need(re.fullmatch(transport.SHA, value), 'FIXED_BUILD_WITNESS_PIN')
    return value


def fetch_witness(api, value):
    run = value['submitRunId']
    created = images.plan_creation_time({'source':value['operatorSource'], 'candidate':value['candidate'],
                                        'planRun':value['planRunId']}, 'build')
    while utc() < created + images.timedelta(hours=1):
        rows = api.pages(f'{images.environment_github.PREFIX}/actions/runs/{run}/artifacts', 'artifacts')
        selected = [x for x in rows if x.get('name') == 'dev-fixed-build-witness-' + run]
        if not selected:
            time.sleep(5)
            continue
        need(len(selected) == 1, 'FIXED_BUILD_UNIQUE_WITNESS_REQUIRED')
        meta = selected[0]
        item = transport.archive_item(meta)
        binding = meta['workflow_run']
        need(binding.get('head_sha') == value['operatorSource'] and binding.get('head_branch') == 'main'
             and binding.get('repository_id') == binding.get('head_repository_id') == 1458033181 and
             item['runId'] == run and item['size'] <= witness.MAX, 'FIXED_BUILD_WITNESS_ARTIFACT_BINDING')
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/'witness.zip'
            api.download(meta['id'], file)
            zipped = file.read_bytes()
        need(len(zipped) == item['size'] and transport.digest(zipped) == item['sha256'], 'FIXED_BUILD_WITNESS_ARCHIVE')
        raw = transport.single_file(zipped, 'dev-fixed-build-witness.json', witness.MAX)
        stamp = images.ci_evidence.parse_json(raw)
        witness.verify(stamp, value, witness_pin(), utc(), witness.issuer_keys())
        return stamp
    raise ValueError('FIXED_BUILD_NATIVE_WITNESS_TIMED_OUT')


def validate_ci(api, value, statement, ci_archive):
    ci = images.ci_evidence
    raw = transport.single_file(ci_archive, 'validation-evidence.json', ci.MAX_RECEIPT)
    receipt = ci.parse_json(raw)
    candidate = ci.commit(api, value['candidate'])
    # A current-main application cannot supply its own CI policy. The installed
    # controller was already fetched as a Git object from its immutable image pin.
    policy_source = value['controllerSource'] if value['candidate'] == value['operatorSource'] else value['operatorSource']
    trusted = ci.commit(api, policy_source)
    suites, manifest = ci.required_suites(api, ci.tree(api, trusted), ci.tree(api, candidate))
    need(candidate['tree']['sha'] == statement['ciTree'], 'FIXED_BUILD_WITNESS_TREE')
    ci.verify_receipt_contents(receipt, candidate, suites, manifest, int(value['artifacts']['ci']['runId']),
                               ci.timestamp(statement['ciStarted']), ci.timestamp(statement['ciCompleted']))


def execute(parser, store, root, source, execution):
    meta, value = pinned_request(store, parser, source, utc())
    request = {'source': value['operatorSource'], 'candidate': value['candidate'], 'run': value['submitRunId'],
               'planRun': value['planRunId'], 'planSha256': value['planSha256']}
    api = transport.PublicReads(root)
    proof_key = 'build-job-inputs/' + request['run'] + '/witness.json'
    signed = store.metadata(proof_key)
    need(signed is not None, 'FIXED_BUILD_NATIVE_WITNESS_REQUIRED')
    stamp = images.ci_evidence.parse_json(store.contents(signed, witness.MAX))
    keys, pin = witness.issuer_keys(), witness_pin()

    def revalidate(req):
        # The native verifier independently checked protected source, the exact CI ZIP, both source
        # trees, native WebKit, the actual reviewer and this request. The same signed admission and
        # the live run and main must still be valid before *each* immutable build-group claim.
        witness.verify(stamp, value, pin, utc(), keys)
        selected, _ = pinned_request(store, parser, source, utc())
        need(selected['generation'] == meta['generation'] and selected['name'] == meta['name'],
             'FIXED_BUILD_ADMISSION_CHANGED')
        api.current_main(req['source'])
        verify_run(api.get, req)
        return witness.verify(stamp, value, pin, utc(), keys)

    statement = revalidate(request)
    # Git objects are data. Never check out or execute a candidate. A single shallow fetch
    # brings all three exact trees without fetching historical releases or each blob separately.
    transport.git(root, 'init', '-q')
    transport.git(root, 'remote', 'add', 'origin', 'https://github.com/' + planner.REPOSITORY + '.git')
    sources = list(dict.fromkeys([request['source'], request['candidate'], source]))
    transport.git(root, 'fetch', '--no-tags', '--depth=1', 'origin', *sources)
    workflow = images.WORKFLOW_PATH
    need(transport.git(root, 'rev-parse', source + ':' + workflow) ==
         transport.git(root, 'rev-parse', request['source'] + ':' + workflow), 'FIXED_BUILD_CALLER_WORKFLOW_CHANGED')
    plan_bytes, ci_bytes = load_archives(store, api, value, parser)
    transported = parser.plan(plan_bytes, value, meta, now=utc())
    validate_ci(api, value, statement, ci_bytes)
    created = datetime.fromisoformat(statement['created'])
    reproduced = images.plan(TARGET, request, created, root)
    need(transported == reproduced and planner.digest(reproduced) == request['planSha256'] and
         reproduced['reviewBy'] == statement['reviewBy'], 'FIXED_BUILD_RECIPE_CHANGED')
    images.require_fresh(reproduced, utc())
    cloud = images.Cloud(TARGET, account=transport.EXECUTOR)
    admission = {'execution': execution, 'requestGeneration': meta['generation'], 'witnessPin': pin,
                 'witnessGeneration': signed['generation'], 'witnessSha256': planner.digest(stamp)}
    manifest, pending = images.submit(cloud, reproduced, request, root=root, verify_source=revalidate,
                                      fixed_admission=admission)
    verified = images.verify(cloud, manifest, pending, root=root)
    identity = {'execution': execution, 'requestGeneration': meta['generation']}
    result = {'status': 'DEV_FIXED_IMAGES_VERIFIED', 'controllerSource': source, 'operatorSource': request['source'],
              'candidate': request['candidate'], 'submitRunId': request['run'], 'planRunId': request['planRun'],
              'planSha256': request['planSha256'], **identity, 'builds': verified}
    verify_result(result, request, source, identity)
    raw = planner.canonical(result)
    written = store.create(result_key(request['run']), raw, 'application/json')
    need(store.contents(written, len(raw)) == raw, 'FIXED_BUILD_RESULT_READBACK')


def worker(env):
    source = pinned_source(env)
    execution = env.get('CLOUD_RUN_EXECUTION', '')
    need(env.get('CLOUD_RUN_JOB') == transport.JOB and re.fullmatch(EXEC, execution)
         and env.get('CLOUD_RUN_TASK_INDEX') == env.get('CLOUD_RUN_TASK_ATTEMPT') == '0'
         and env.get('CLOUD_RUN_TASK_COUNT') == '1' and (images.ROOT / 'controller-source').read_text().strip() == source,
         'FIXED_BUILD_INSTALLED_TASK_REQUIRED')
    need(not any(key in env for key in ('GH_TOKEN','GITHUB_TOKEN','GOOGLE_APPLICATION_CREDENTIALS',
                                        'CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE','CLOUDSDK_AUTH_ACCESS_TOKEN',
                                        'CLOUDSDK_AUTH_IMPERSONATE_SERVICE_ACCOUNT')), 'FIXED_BUILD_AMBIENT_IDENTITY_REQUIRED')
    need(planner.command(['gcloud','auth','list','--filter=status:ACTIVE','--format=value(account)']).decode().strip()
         == transport.EXECUTOR, 'FIXED_BUILD_EXECUTOR_ACCOUNT')
    parser_path = Path(__file__).with_name('dev_build_request.py')
    need(transport.digest(parser_path.read_bytes()) == PARSER_SHA256, 'FIXED_BUILD_PARSER_CHANGED')
    import dev_build_request as parser
    with tempfile.TemporaryDirectory(prefix='jems-fixed-build-') as root:
        execute(parser, transport.Storage(transport.EXECUTOR), Path(root), source, execution)


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('operation', choices=('prepare','invoke','verify','execute'))
    operation = args.parse_args().operation
    try:
        if operation == 'execute':
            worker(os.environ)
        else:
            caller(operation, os.environ)
    except Exception as exc:
        # Provider errors, API payloads, Cloud responses and credentials never enter the public run log.
        message = str(exc)
        print(message if re.fullmatch('[A-Z][A-Z0-9_]{1,96}', message) else 'FIXED_BUILD_VALIDATION_OR_TRANSPORT_FAILURE',
              file=sys.stderr)
        sys.exit(1)
