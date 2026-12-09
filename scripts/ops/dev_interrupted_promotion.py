"""Observe an ordinary image-only DEV promotion with an unsealed traffic intent."""
import re

import dev_interrupted_stage as stage
import dev_release as release
from dev_contract import fingerprint, require, service


def service_state(cloud, manifest, previous, component, before, staged, suffix):
    name = service(component)
    original = before['latestCreatedRevision']
    unchanged = previous['images'][component] == manifest['images'][component]
    target = original if unchanged else name + '-' + suffix
    old = before['servingRevisions'][original]
    require(before['service'] == name and before['image'] == previous['images'][component]
            and before['traffic'] == staged['traffic'] == {original: 100} and set(before['servingRevisions']) == {original}
            and before['generation'] == before['resourceVersion']['generation'] and staged['revision'] == target
            and int(staged['generation']) == int(before['generation']) + int(not unchanged)
            and (unchanged or original != target), 'DEV_INTERRUPTED_PROMOTION_STAGE_CHANGED')
    raw = release.describe(manifest, cloud, component)
    identity = release.stage_identity(raw)
    version = identity['resourceVersion']
    require(identity['latestCreatedRevision'] == target and raw['spec']['template'].get('metadata', {}).get('name') in (None, target)
            and version['uid'] == before['resourceVersion']['uid'] and identity['templateSha256'] == before['templateSha256'],
            'DEV_INTERRUPTED_PROMOTION_TEMPLATE_CHANGED')
    observed = release.verify_service(manifest, component, raw)
    require(observed['revision'] in (before['revision'], original, target) and observed['origin'] == staged['origin'] == before['origin']
            and observed['runtimeSha256'] == staged['runtimeSha256'] == before['runtimeSha256']
            and observed['traffic'] in ({original: 100}, {target: 100}), 'DEV_INTERRUPTED_PROMOTION_TRAFFIC_CHANGED')
    release.verify_access(manifest, cloud, component)
    old_live = release.inspect_revision(previous, cloud, component, original, exact_image=True, verify_resolved_digest=True)
    direct = old_live
    if not unchanged:
        direct = release.inspect_revision(manifest, cloud, component, target, exact_image=True, verify_resolved_digest=True)
    require(old == old_live and direct == staged['candidateRevision']
            and direct['runtimeSha256'] == old['runtimeSha256'] == observed['runtimeSha256'],
            'DEV_INTERRUPTED_PROMOTION_REVISION_CHANGED')
    promoted = not unchanged and observed['traffic'] == {target: 100}
    require(int(version['generation']) == int(staged['generation']) + int(promoted),
            'DEV_INTERRUPTED_PROMOTION_GENERATION_CHANGED')
    classification = 'unchanged' if unchanged else 'remaining'
    if promoted:
        classification = 'promoted'
    return {'classification': classification, 'resourceVersion': version, 'templateSha256': identity['templateSha256'],
            'traffic': observed['traffic'], 'servingRevision': direct if promoted else old_live, 'namedRevision': direct}


def reconcile(cloud, request, previous, manifest, descriptor, prefix):
    generations, records, objects, suffix = stage.original_records(cloud, request, manifest, descriptor, prefix, stage.PROMOTION_OBJECTS)
    intent, staged, promote = (records[k] for k in ('stage-intent', 'stage-verified', 'promote-intent'))
    common = {k: v for k, v in intent.items() if k not in ('run', 'status', 'before', 'revisionSuffix')}
    receipt = release.validate_receipt(manifest, staged['receipt'])
    runs = [records['prepared']['run'], intent['run'], promote['run'], request['run']]
    require(all(isinstance(run, str) and re.fullmatch(r'[1-9][0-9]{0,19}', run) for run in runs)
            and list(map(int, runs)) == sorted({int(run) for run in runs})
            and staged == {**common, 'status': 'DEV_UPDATE_STAGED', 'receipt': receipt, 'run': intent['run']}
            and receipt['before'] == intent['before'] and receipt['previousManifestSha256'] == fingerprint(previous)
            and receipt['configChange'] is False and receipt['paidAIVerified'] is False
            and promote == {**common, 'status': 'DEV_UPDATE_PROMOTE_STARTED', 'run': promote['run'],
                            'stageRunId': intent['run'], 'stageSha256': objects['stage-verified']['sha256']},
            'DEV_INTERRUPTED_PROMOTION_ORIGINAL_PHASES_CHANGED')

    def snapshot():
        return {c: service_state(cloud, manifest, previous, c, intent['before'][c], receipt['candidate'][c], suffix)
                for c in release.ORDER}

    services = snapshot()
    classes = [s['classification'] for s in services.values() if s['classification'] != 'unchanged']
    require(classes == sorted(classes, key=lambda c: c == 'remaining'), 'DEV_INTERRUPTED_PROMOTION_WRITE_ORDER_CHANGED')
    require(snapshot() == services and stage.original_inventory(cloud, request['candidate'], stage.PROMOTION_OBJECTS) == generations,
            'DEV_INTERRUPTED_PROMOTION_SNAPSHOT_CHANGED')
    return {'status': 'DEV_INTERRUPTED_PROMOTION_INSPECTED', 'prepareRunId': runs[0], 'stageRunId': runs[1],
            'promoteRunId': runs[2], 'inspectRunId': runs[3], 'objects': objects, 'services': services,
            'retryAuthorized': False, 'runtimeMutations': 0}
