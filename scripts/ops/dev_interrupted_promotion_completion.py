"""Forward-only completion of a protected DEV promotion with a reviewed inspection."""
import re

import dev_foundation_plan as planner
import dev_promotion_incident as incident
import dev_release as release
import dev_runtime_images as images
import dev_stage_revision as revisions
import dev_synthetic_stage_recovery as stage
from dev_contract import service

INTENT = incident.MARKER
REMAINING = ('app',)
require = planner.require


def ordered_remaining(order, targets, baselines, traffic):
    """Return exactly the unpromoted suffix of an ordered, image-only transition."""
    require(set(order) == set(targets) == set(baselines) == set(traffic), 'DEV_FORWARD_SERVICE_SET_CHANGED')
    remaining = []
    for component in order:
        target = {targets[component]: 100}
        baseline = {baselines[component]: 100}
        if traffic[component] == target:
            # A service whose image is unchanged has no write in this sequence.
            require(target == baseline or not remaining, 'DEV_FORWARD_TRAFFIC_ORDER_CHANGED')
        else:
            require(traffic[component] == baseline, 'DEV_FORWARD_TRAFFIC_ALLOCATION_CHANGED')
            remaining.append(component)
    return tuple(remaining)


def reviewed_state(manifest, receipt, report):
    before, candidates = receipt['before'], receipt['candidate']
    services = report['services']
    require(report['status'] == 'DEV_UPDATE_OBSERVED' and report['retryAuthorized'] is False
            and report['candidate'] == stage.CANDIDATE and report['objects'] == incident.OBJECTS
            and report['savedBaseline'] == before and set(services) == set(release.ORDER),
            'DEV_FORWARD_INSPECTION_CHANGED')
    targets, baselines, traffic = {}, {}, {}
    for c in release.ORDER:
        checked, staged = services[c], candidates[c]
        target = stage.name(c)
        baseline = before[c]['revision']
        targets[c], baselines[c] = target, baseline
        version = checked['resourceVersion']
        require(checked['configurationAndAccessVerified'] is True and checked['latestIdentity'] == 'candidate'
                and checked['latestRevision'] == staged['revision'] == target
                and checked['latestImage'] == staged['image'] == manifest['images'][c]
                and target != baseline and staged['traffic'] == before[c]['traffic'] == {baseline: 100}
                and version['uid'] == staged['resourceVersion']['uid'],
                'DEV_FORWARD_INSPECTED_REVISION_CHANGED')
        traffic[c] = {name: row['percent'] for name, row in checked['traffic'].items()}
        is_target = traffic[c] == {target: 100}
        serving = staged['candidateRevision'] if is_target else before[c]['servingRevisions'][baseline]
        identity = 'candidate' if is_target else 'baseline'
        require(checked['traffic'] == {serving['revision']: {**serving, 'identity': identity, 'percent': 100}}
                and int(version['generation']) == int(staged['generation']) + int(is_target),
                'DEV_FORWARD_INSPECTED_TRAFFIC_CHANGED')
    require(ordered_remaining(release.ORDER, targets, baselines, traffic) == REMAINING,
            'DEV_FORWARD_REVIEWED_SUFFIX_CHANGED')
    return targets, traffic


def observe(cloud, manifest, previous, receipt, inspected, expected_traffic, *, moved=()):
    states = {}
    for c in release.ORDER:
        live = revisions.staged_target(cloud, manifest, previous, receipt, c, after_write=True, observe=stage.candidate)
        expected_version = inspected[c]['resourceVersion']
        current_version = live['resourceVersion']
        # Cloud Run can change its opaque status version without changing its
        # service UID or spec generation. Read the named revisions and traffic
        # as well as both stable identity fields on every pass.
        require(live['traffic'] == expected_traffic[c] and current_version['uid'] == expected_version['uid']
                and int(current_version['generation']) == int(expected_version['generation']) + int(c in moved)
                and current_version['generation'] == live['generation'],
                'DEV_FORWARD_LIVE_STATE_CHANGED')
        states[c] = current_version
    return states


def complete(cloud, request, manifest, previous, receipts, evidence, *, read_json):
    """Adopt the original intent once and move only the inspected, staged app."""
    require(request['operation'] == 'promote' and request['source'] not in (incident.CONTROLLER, stage.CANDIDATE)
            and request['stageRunId'] == incident.STAGE_RUN and request['stageGeneration'] == incident.OBJECTS['stage-verified']['generation']
            and request['stageSha256'] == incident.OBJECTS['stage-verified']['sha256']
            and all(request.get(k) == v for k, v in stage.BASE.items()), 'DEV_FORWARD_EXACT_REQUEST_REQUIRED')
    proof = evidence['ciEvidence']
    stage.check_request(request, manifest, previous, proof)
    inspection = incident.attest(request)
    records = incident.records(cloud, request, manifest, previous, proof, read_json=read_json)
    receipt = records['stage-verified']['receipt']
    targets, traffic = reviewed_state(manifest, receipt, inspection)
    revisions.traffic_preflight(cloud, manifest, previous, receipt, receipts, verify_source=True)
    images.verify_update_candidate(request)
    inspected = inspection['services']
    versions = observe(cloud, manifest, previous, receipt, inspected, traffic)
    incident.latches(cloud)
    chain = {'originalController': incident.CONTROLLER, 'failedPromoteRunId': incident.PROMOTE_RUN,
             'inspectRunId': incident.INSPECT_RUN, 'inspectionSha256': planner.digest(inspection),
             'objects': incident.OBJECTS}
    reservation = {**evidence, 'status': 'DEV_FORWARD_PROMOTION_STARTED', 'originalPromotion': chain,
                   'expectedTraffic': traffic, 'versions': versions, 'remaining': list(REMAINING)}
    generation = cloud.append(stage.key(INTENT), reservation)
    require(isinstance(generation, str) and re.fullmatch(r'[1-9][0-9]{0,19}', generation),
            'DEV_FORWARD_RESERVATION_REQUIRED')
    reserved = {'generation': generation, 'sha256': planner.digest(reservation)}
    incident.latches(cloud, reservation_generation=generation)
    require(read_json(cloud, 'runtime-updates/' + stage.key(INTENT), generation, reserved['sha256']) == reservation,
            'DEV_FORWARD_RESERVATION_CHANGED')

    def before_write():
        # Cloud.run invokes this after its final potentially expensive protected
        # source recheck and immediately before the fixed traffic command.
        incident.latches(cloud, reservation_generation=generation)
        observe(cloud, manifest, previous, receipt, inspected, traffic)

    for c in REMAINING:
        cloud.run('run', 'services', 'update-traffic', service(c), '--region', manifest['region'],
                  '--to-revisions', targets[c] + '=100', before_forward_write=before_write)
    serving = {c: {target: 100} for c, target in targets.items()}
    observe(cloud, manifest, previous, receipt, inspected, serving, moved=REMAINING)
    images.verify_update_candidate(request)
    final_versions = observe(cloud, manifest, previous, receipt, inspected, serving, moved=REMAINING)
    incident.latches(cloud, reservation_generation=generation)
    result = revisions.traffic_result(manifest, 'promote', serving, 'candidate-serving-awaiting-acceptance')
    recovery = {**chain, 'reservation': reserved, 'completedServices': list(REMAINING), 'finalVersions': final_versions}
    record = {**evidence, 'status': 'DEV_UPDATE_PROMOTED', 'result': result,
              'stageRunId': request['stageRunId'], 'stageSha256': request['stageSha256'], 'promotionRecovery': recovery}
    sealed = cloud.append(stage.key('promote-verified'), record)
    digest = planner.digest(record)
    require(cloud.receipt_generation(stage.key('promote-verified')) == sealed
            and read_json(cloud, 'runtime-updates/' + stage.key('promote-verified'), sealed, digest) == record,
            'DEV_FORWARD_PROMOTION_SEAL_CHANGED')
    return {'status': record['status'], 'candidate': stage.CANDIDATE, 'receiptGeneration': sealed,
            'receiptSha256': digest, 'promotionRecovery': {'reservation': reserved, 'inspectRunId': incident.INSPECT_RUN},
            'rollbackAfterPromotionAllowed': False, 'authenticatedJourneysVerified': False,
            'recoveryPolicy': evidence['recoveryPolicy']}
