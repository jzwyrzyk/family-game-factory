"""Read the named revisions and original immutable records of an ordinary image-only DEV stage."""
import hashlib
import json
import re

import dev_foundation_apply as access
import dev_foundation_plan as planner
import dev_release as release
from dev_contract import fingerprint, require, service


OBJECTS = ('prepare-intent', 'manifest', 'prepared', 'stage-intent')


LATER_RECORDS = ('stage-verified', 'stage-recovery-intent', 'stage-app-completion-intent',
                 'promote-intent', 'promote-verified', 'rollback-intent', 'rollback-verified')


PROMOTION_OBJECTS = (*OBJECTS, 'stage-verified', 'promote-intent')


def original_inventory(cloud, candidate, expected=OBJECTS):
    # GET only the create-only keys used by the reviewed controllers. The private
    # verifier separately requires the exclusive claim and all-controller journal.
    def generation(name):
        return cloud.receipt_generation(candidate + '/' + name + '.json')
    records = {name: generation(name) for name in expected}
    require(all(isinstance(v, str) and re.fullmatch(r'[1-9][0-9]{0,19}', v) for v in records.values())
            and all(generation(key) is None for key in LATER_RECORDS if key not in records), 'DEV_INTERRUPTED_STAGE_OBJECT_INVENTORY_CHANGED')
    return records


def require_absent(cloud, manifest, component, name):
    path = (f"https://run.googleapis.com/v2/projects/{manifest['projectId']}/locations/{manifest['region']}"
            f"/services/{service(component)}/revisions/{name}?fields=name")
    try:
        access.Cloud.iam_request(cloud, path, 'GET')
    except planner.PlanCommandFailure as error:
        if str(error) == 'DEV_IAM_HTTP_404':
            return
        raise
    raise planner.DevError('DEV_INTERRUPTED_STAGE_CANDIDATE_ALREADY_EXISTS')


def service_state(cloud, manifest, previous, component, before, suffix):
    name = service(component)
    baseline = before['latestCreatedRevision']
    original = before['resourceVersion']
    require(before['service'] == name and before['image'] == previous['images'][component]
            and before['generation'] == original['generation'] and before['traffic'] == {baseline: 100}
            and set(before['servingRevisions']) == {baseline}, 'DEV_INTERRUPTED_STAGE_ORIGINAL_BASELINE_REQUIRED')
    raw = release.describe(previous, cloud, component)
    identity = release.stage_identity(raw)
    version = identity['resourceVersion']
    require(version['uid'] == original['uid'] and identity['templateSha256'] == before['templateSha256'],
            'DEV_INTERRUPTED_STAGE_TEMPLATE_CHANGED')
    target = name + '-' + suffix
    require(baseline != target, 'DEV_INTERRUPTED_STAGE_COLLIDING_REVISION')
    current = identity['latestCreatedRevision']
    unchanged = before['image'] == manifest['images'][component]
    require(current == baseline or current == target and not unchanged, 'DEV_INTERRUPTED_STAGE_UNEXPECTED_REVISION')
    require(raw['spec']['template'].get('metadata', {}).get('name') in (None, current),
            'DEV_INTERRUPTED_STAGE_TEMPLATE_CHANGED')
    staged = current != baseline
    expected = manifest if staged else previous
    state = release.verify_service(expected, component, raw)
    require(state['revision'] in (before['revision'], baseline, current) and state['traffic'] == {baseline: 100}
            and state['runtimeSha256'] == before['runtimeSha256'] and state['origin'] == before['origin'],
            'DEV_INTERRUPTED_STAGE_RUNTIME_OR_TRAFFIC_CHANGED')
    release.verify_access(previous, cloud, component)
    old = release.inspect_revision(previous, cloud, component, baseline, exact_image=True, verify_resolved_digest=True)
    require(old == before['servingRevisions'][baseline] and old['runtimeSha256'] == before['runtimeSha256'],
            'DEV_INTERRUPTED_STAGE_SERVING_REVISION_CHANGED')
    if staged:
        require(int(version['generation']) == int(original['generation']) + 1, 'DEV_INTERRUPTED_STAGE_GENERATION_CHANGED')
        direct = release.inspect_revision(manifest, cloud, component, target, exact_image=True, verify_resolved_digest=True)
        require(direct['runtimeSha256'] == old['runtimeSha256'], 'DEV_INTERRUPTED_STAGE_CANDIDATE_RUNTIME_CHANGED')
        classification = 'staged'
    else:
        require(version['generation'] == original['generation'], 'DEV_INTERRUPTED_STAGE_GENERATION_CHANGED')
        require_absent(cloud, manifest, component, target)
        direct = old
        classification = 'unchanged' if unchanged else 'remaining'
    return {'classification': classification, 'resourceVersion': version, 'templateSha256': identity['templateSha256'],
            'traffic': state['traffic'], 'servingRevision': old, 'namedRevision': direct}


def original_records(cloud, request, manifest, descriptor, prefix, expected):
    generations = original_inventory(cloud, request['candidate'], expected)
    records, objects = {}, {}
    for key, generation in generations.items():
        raw = cloud.read(prefix + key + '.json', generation, 100000)
        record = json.loads(raw)
        require(raw == planner.canonical(record), 'DEV_INTERRUPTED_STAGE_NONCANONICAL_ORIGINAL')
        records[key] = record
        objects[key] = {'generation': generation, 'sha256': hashlib.sha256(raw).hexdigest()}
    intent = records['stage-intent']
    suffix = 'd' + request['candidate'][:8] + fingerprint(manifest)[:8]
    common = {k: intent[k] for k in ('source', 'inputs', 'ciEvidence', 'recoveryPolicy', 'rollbackAfterPromotionAllowed', 'paidAIVerified')}
    prepare = records['prepare-intent']
    require(records['manifest'] == manifest and common['source'] == request['candidate'] == request['source']
            and common['inputs'] == descriptor and common['ciEvidence'] and common['paidAIVerified'] is False
            and common['rollbackAfterPromotionAllowed'] is False and intent['revisionSuffix'] == suffix
            and set(intent['before']) == set(release.ORDER), 'DEV_INTERRUPTED_STAGE_INTENT_CHANGED')
    bound = {**common, 'manifestSha256': fingerprint(manifest)}
    require(prepare == {**bound, 'status': 'DEV_UPDATE_PREPARE_STARTED', 'run': prepare['run']}
            and records['prepared'] == {**bound, 'status': 'DEV_UPDATE_PREPARED', 'run': prepare['run'],
                                        'manifestGeneration': generations['manifest']}
            and intent == {**bound, 'status': 'DEV_UPDATE_STAGE_STARTED', 'run': intent['run'],
                           'manifestGeneration': generations['manifest'], 'revisionSuffix': suffix, 'before': intent['before']}
            and len({prepare['run'], intent['run'], request['run']}) == 3, 'DEV_INTERRUPTED_STAGE_ORIGINAL_PHASES_CHANGED')
    return generations, records, objects, suffix


def reconcile(cloud, request, previous, manifest, descriptor, prefix):
    generations, records, objects, suffix = original_records(cloud, request, manifest, descriptor, prefix, OBJECTS)
    prepare, intent = records['prepare-intent'], records['stage-intent']
    def snapshot():
        return {c: service_state(cloud, manifest, previous, c, intent['before'][c], suffix) for c in release.ORDER}
    services = snapshot()
    classes = [row['classification'] for row in services.values() if row['classification'] != 'unchanged']
    require(classes == sorted(classes, key=lambda value: value == 'remaining'), 'DEV_INTERRUPTED_STAGE_WRITE_ORDER_CHANGED')
    require(snapshot() == services and original_inventory(cloud, request['candidate']) == generations,
            'DEV_INTERRUPTED_STAGE_SNAPSHOT_CHANGED')
    return {'status': 'DEV_INTERRUPTED_STAGE_INSPECTED', 'prepareRunId': prepare['run'], 'stageRunId': intent['run'],
            'inspectRunId': request['run'], 'objects': objects, 'services': services,
            'retryAuthorized': False, 'runtimeMutations': 0}
