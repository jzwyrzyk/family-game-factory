"""Verify the named, zero-traffic revisions of the interrupted #271 DEV stage."""
import re

import dev_release as release
from dev_contract import fingerprint, require, resource_summary, service


CANDIDATE = '05ca43500795fb185ecda9a401574a11deb96ace'
PREVIOUS = '799b5ac031d8f5a19ffd881d8662ea8052e7e348'
MANIFEST_SHA = '46ecab49c4bf356fff8740ca9ff9318a4a7b1b9fde490cb2c1164ad10a8aebcf'
PREVIOUS_MANIFEST_SHA = 'b943015370f5c9839df9cfacba03f7fa769aa69df63c3afed18a1b1a722eb465'


def candidate_name(manifest, previous, component):
    require(component in release.ORDER and manifest.get('sourceSha') == CANDIDATE
            and previous.get('sourceSha') == PREVIOUS and fingerprint(manifest) == MANIFEST_SHA
            and fingerprint(previous) == PREVIOUS_MANIFEST_SHA, 'DEV_RECOVERY_MANIFEST_CHANGED')
    return service(component) + '-d' + CANDIDATE[:8] + MANIFEST_SHA[:8]


def resource_version(metadata):
    generation = str(metadata.get('generation', ''))
    uid = metadata.get('uid')
    versions = {k: metadata[k] for k in ('resourceVersion', 'etag') if k in metadata}
    require(isinstance(uid, str) and bool(uid) and re.fullmatch(r'[1-9][0-9]*', generation)
            and versions and all(isinstance(v, str) and bool(v) for v in versions.values()),
            'DEV_RECOVERY_RESOURCE_VERSION_REQUIRED')
    return {'uid': uid, 'generation': generation, **versions}


def serving_baseline(cloud, previous, component, before):
    require(before['service'] == service(component) and before['image'] == previous['images'][component]
            and before['traffic'] == {before['revision']: 100}
            and set(before['servingRevisions']) == set(before['traffic']), 'DEV_RECOVERY_BASELINE_CHANGED')
    # During promotion these revisions can be retired. Their native runtime and
    # Ready condition must still agree with the original immutable stage intent.
    for revision, expected in before['servingRevisions'].items():
        actual = release.inspect_revision(previous, cloud, component, revision, exact_image=True)
        require(actual == expected, 'DEV_RECOVERY_SERVING_REVISION_CHANGED')


def baseline_service(cloud, manifest, previous, component, before):
    """Reconcile an untouched service against its snapshot from the original intent."""
    candidate_name(manifest, previous, component)
    raw = release.describe(previous, cloud, component)
    observed = release.verify_service(previous, component, raw)
    require(raw['status'].get('latestCreatedRevisionName') == observed['revision'] == before['revision']
            and all(observed[k] == before[k] for k in ('image', 'service', 'origin', 'runtimeSha256', 'generation', 'traffic')),
            'DEV_RECOVERY_BASELINE_SERVICE_CHANGED')
    release.verify_access(previous, cloud, component)
    serving_baseline(cloud, previous, component, before)
    return {**observed, 'resourceVersion': resource_version(raw['metadata'])}


def candidate_revision(cloud, manifest, component, name):
    raw = cloud.run('run', 'revisions', 'describe', name, '--region', manifest['region'])
    require(isinstance(raw, dict), 'DEV_RECOVERY_CANDIDATE_REVISION_UNAVAILABLE')
    meta, status = raw.get('metadata', {}), raw.get('status', {})
    require(meta.get('name') == name and str(meta.get('namespace')) == manifest['projectNumber']
            and meta.get('labels', {}).get('serving.knative.dev/service') == service(component),
            'DEV_RECOVERY_CANDIDATE_REVISION_IDENTITY_CHANGED')
    ready = [condition.get('status') for condition in status.get('conditions', []) if condition.get('type') == 'Ready']
    require(ready == ['True'], 'DEV_RECOVERY_CANDIDATE_REVISION_NOT_READY')
    image = manifest['images'][component]
    require(status.get('imageDigest') in (image, image.rsplit('@', 1)[1]), 'DEV_RECOVERY_RESOLVED_IMAGE_CHANGED')
    runtime = release.verify_runtime(manifest, component, raw, exact_image=True)
    return {'revision': name, **runtime}


def candidate_service(cloud, manifest, previous, component, before, *, allow_candidate_traffic=False):
    """Build the stage receipt from the directly observed candidate, including when it serves zero traffic."""
    name = candidate_name(manifest, previous, component)
    return named_service(cloud, manifest, previous, component, before, name,
                         allow_candidate_traffic=allow_candidate_traffic)


def named_service(cloud, manifest, previous, component, before, name, *, allow_candidate_traffic=False):
    """Verify a trusted expected revision directly, independently of the serving pointer."""
    raw = release.describe(manifest, cloud, component)
    observed = release.verify_service(manifest, component, raw)
    require(raw['status'].get('latestCreatedRevisionName') == name and observed['revision'] in (before['revision'], name),
            'DEV_RECOVERY_CANDIDATE_SUPERSEDED')
    template_name = raw['spec']['template'].get('metadata', {}).get('name')
    require(template_name is None or template_name == name, 'DEV_RECOVERY_TEMPLATE_REVISION_CHANGED')
    allowed = [before['traffic'], {name: 100}] if allow_candidate_traffic else [before['traffic']]
    require(observed['traffic'] in allowed, 'DEV_RECOVERY_TRAFFIC_CHANGED')
    release.verify_access(manifest, cloud, component)
    serving_baseline(cloud, previous, component, before)
    direct = candidate_revision(cloud, manifest, component, name)
    require(direct['runtimeSha256'] == observed['runtimeSha256'] == before['runtimeSha256'],
            'DEV_RECOVERY_CANDIDATE_RUNTIME_CHANGED')
    # 'revision' in the stage receipt identifies the verified traffic target.
    # Service latestReady is a distinct Cloud Run observation and may still name the baseline.
    return {**observed, 'revision': direct['revision'], 'candidateRevision': direct,
            'resourceVersion': resource_version(raw['metadata'])}


def traffic_preflight(cloud, manifest, previous, receipt, receipts, *, verify_source):
    release.validate_receipt(manifest, receipt)
    require(receipt['previousManifestSha256'] == fingerprint(previous) and receipt['configChange'] is False,
            'DEV_RECOVERY_PROMOTION_BASELINE_CHANGED')
    inventory = release.preflight(manifest, cloud, receipts, verify_source=verify_source)
    require(all(service(c) in inventory for c in release.ORDER), 'DEV_RECOVERY_SERVICES_REQUIRED')


def staged_target(cloud, manifest, previous, receipt, component, *, after_write=False, observe=candidate_service):
    staged = receipt['candidate'][component]
    before = receipt['before'][component]
    current = observe(cloud, manifest, previous, component, before, allow_candidate_traffic=after_write)
    require(current['revision'] == staged['revision'] and current['candidateRevision'] == staged['candidateRevision']
            and current['image'] == staged['image'] and current['runtimeSha256'] == staged['runtimeSha256']
            and current['resourceVersion']['uid'] == staged['resourceVersion']['uid'],
            'DEV_RECOVERY_STAGED_REVISION_CHANGED')
    if not after_write:
        # Status updates may advance resourceVersion without changing the service's spec.
        require(current['generation'] == staged['generation'], 'DEV_RECOVERY_STAGED_GENERATION_CHANGED')
    return current


def traffic_result(manifest, mode, targets, status):
    return {**resource_summary(manifest), 'mode': mode, 'traffic': targets, 'status': status,
            'adultLoginVerified': False, 'paidAIVerified': False,
            'limitation': 'Cloud metadata verification is not authenticated browser/provider acceptance'}


def promote(cloud, manifest, previous, receipt, receipts, *, observe=candidate_service, reserve=None, verify_generations=False):
    """Promote the recovered stage with the original build, service, revision, and traffic checks."""
    traffic_preflight(cloud, manifest, previous, receipt, receipts, verify_source=True)

    def verify(component, *, after_write=False):
        return staged_target(cloud, manifest, previous, receipt, component, after_write=after_write, observe=observe)

    # Check every target before the first traffic write, then again immediately before its own write.
    originals = {c: verify(c) for c in release.ORDER}
    if reserve is not None:
        reserve()
    targets, generations = {}, {}
    for component in release.ORDER:
        current = verify(component)
        require(current['resourceVersion'] == originals[component]['resourceVersion'],
                'DEV_RECOVERY_SERVICE_VERSION_CHANGED')
        name = current['revision']
        targets[component] = {name: 100}
        changed = current['traffic'] != targets[component]
        if changed:
            cloud.run('run', 'services', 'update-traffic', service(component), '--region', manifest['region'],
                      '--to-revisions', name + '=100')
        confirmed = verify(component, after_write=True)
        require(confirmed['traffic'] == targets[component], 'DEV_RECOVERY_PROMOTION_READBACK_CHANGED')
        if verify_generations:
            prior = int(current['generation'])
            generations[component] = int(confirmed['generation'])
            require(generations[component] > prior if changed else generations[component] == prior,
                    'DEV_DRAWING_TRAFFIC_GENERATION_UNVERIFIED')
    # A previously verified service may have changed while later components were promoted.
    for component in release.ORDER:
        final = verify(component, after_write=True)
        require(final['traffic'] == targets[component], 'DEV_RECOVERY_FINAL_TRAFFIC_CHANGED')
        if verify_generations:
            require(int(final['generation']) == generations[component], 'DEV_DRAWING_FINAL_SPEC_GENERATION_CHANGED')
    return traffic_result(manifest, 'promote', targets, 'candidate-serving-awaiting-acceptance')


def retire(cloud, manifest, previous, receipt, receipts, *, observe=candidate_service, reserve=None):
    """Retire a verified zero-traffic stage only while all traffic still serves its saved baseline."""
    def unpromoted():
        require(all(cloud.receipt_generation(manifest['sourceSha'] + '/' + name + '.json') is None
                    for name in ('promote-intent', 'promote-verified')), 'DEV_UPDATE_POST_PROMOTION_ROLLBACK_FORBIDDEN')

    unpromoted()
    traffic_preflight(cloud, manifest, previous, receipt, receipts, verify_source=False)
    observed = {c: staged_target(cloud, manifest, previous, receipt, c, observe=observe) for c in release.ORDER}
    if reserve is not None:
        reserve()
    for component in release.ORDER:
        require(staged_target(cloud, manifest, previous, receipt, component, observe=observe) == observed[component],
                'DEV_RECOVERY_RETIREMENT_READBACK_CHANGED')
    unpromoted()
    targets = {c: observed[c]['traffic'] for c in release.ORDER}
    return {**traffic_result(manifest, 'rollback', targets, 'prior-traffic-restored'), 'runtimeMutations': 0}
