"""Recover the exact reserved #321 DEV promotion after a new protected review.

Not a CLI or dispatch route. The caller must be admitted as an exact current
protected successor and keep the ordinary release freshness gate unchanged.
No new reservation, image build, change to provider policy or rollback.
"""
import dev_interrupted_promotion_completion as forward
import dev_promotion_incident as incident
import dev_reserved_promotion as reserved
import dev_runtime_images as images
import dev_synthetic_stage_recovery as stage
from dev_contract import service

require = forward.require
planner = forward.planner
revisions = forward.revisions
release = forward.release


def current_controller_proof(request):
    """Authenticate the new controller's own fresh full CI, never the old candidate's age."""
    require(images.verify_update_candidate(request) == 'release',
            'DEV_RESERVED_CONTROLLER_UNVERIFIED')
    ci = images.ci_evidence
    proof = ci.verify_full_ci(images._forward_reads, request['source'], 'release', None,
                              review_profile_path=ci.RUNTIME_REVIEW_PROFILE)
    require(isinstance(proof, dict) and proof.get('sourceHeadSha') == proof.get('testedSha') == request['source']
            and proof.get('runAttempt') == 1 and ci.positive(proof.get('runId')),
            'DEV_RESERVED_CONTROLLER_CI_UNVERIFIED')
    require(images.verify_update_candidate(request) == 'release',
            'DEV_RESERVED_CONTROLLER_UNVERIFIED')
    return proof


def complete(cloud, request, manifest, previous, receipts, evidence, *, read_json):
    """Reuse the pinned intent, move at most the app, and seal only verified final traffic."""
    inspection, reservation = reserved.authenticate(cloud, request, read_json=read_json)
    proof = current_controller_proof(request)
    require(evidence['ciEvidence'].get('reservedControllerCI') == proof,
            'DEV_RESERVED_CONTROLLER_CI_CHANGED')
    historical = reservation['ciEvidence']
    stage.check_request(request, manifest, previous, historical)
    ref = dict(reserved.RESERVATION)
    generation = ref['generation']
    records = incident.records(cloud, request, manifest, previous, historical, read_json=read_json,
                               reservation_generation=generation)
    receipt = records['stage-verified']['receipt']
    targets, prior_traffic = forward.reviewed_state(manifest, receipt, inspection)
    inspected = inspection['services']
    final_traffic = {c: {target: 100} for c, target in targets.items()}
    revisions.traffic_preflight(cloud, manifest, previous, receipt, receipts, verify_source=True)

    def latch():
        incident.latches(cloud, reservation_generation=generation)
        require(read_json(cloud, 'runtime-updates/' + stage.key(incident.MARKER), generation,
                          ref['sha256']) == reservation, 'DEV_RESERVED_RECORD_CHANGED')
        incident.latches(cloud, reservation_generation=generation)

    def observe(traffic, moved=()):
        return forward.observe(cloud, manifest, previous, receipt, inspected, traffic, moved=moved)

    latch()
    # Choose only the two valid states. An unknown error is never a reason to
    # retry a command. The stable UID/generation and named image are verified for
    # every component, including the app, in both alternatives.
    app = revisions.staged_target(cloud, manifest, previous, receipt, 'app',
                                  after_write=True, observe=stage.candidate)
    if app['traffic'] == prior_traffic['app']:
        observe(prior_traffic)

        def before_write():
            latch()
            observe(prior_traffic)

        cloud.run('run', 'services', 'update-traffic', service('app'), '--region', manifest['region'],
                  '--to-revisions', targets['app'] + '=100', before_forward_write=before_write)
        command_issued = True
    else:
        require(app['traffic'] == final_traffic['app'], 'DEV_RESERVED_APP_TRAFFIC_CHANGED')
        observe(final_traffic, moved=forward.REMAINING)
        command_issued = False

    observe(final_traffic, moved=forward.REMAINING)
    require(current_controller_proof(request) == proof, 'DEV_RESERVED_CONTROLLER_CI_CHANGED')
    versions = observe(final_traffic, moved=forward.REMAINING)
    latch()
    result = revisions.traffic_result(manifest, 'promote', final_traffic, 'candidate-serving-awaiting-acceptance')
    recovery = {**reservation['originalPromotion'], 'reservation': ref, 'completedServices': list(forward.REMAINING),
                'finalVersions': versions, 'reservedPromotionRunId': reserved.FAILED[0],
                'reservedInspectionRunId': reserved.INSPECT[0], 'appCommandIssued': command_issued,
                'controllerCI': proof}
    record = {**evidence, 'source': request['source'], 'run': request['run'],
              'inputs': stage.BASE, 'manifestGeneration': stage.MANIFEST_GENERATION,
              'manifestSha256': stage.MANIFEST_SHA, 'ciEvidence': historical, 'paidAIVerified': False,
              'rollbackAfterPromotionAllowed': False, 'status': 'DEV_UPDATE_PROMOTED', 'result': result,
              'stageRunId': request['stageRunId'], 'stageSha256': request['stageSha256'],
              'promotionRecovery': recovery}
    sealed = cloud.append(stage.key('promote-verified'), record)
    digest = planner.digest(record)
    require(cloud.receipt_generation(stage.key('promote-verified')) == sealed
            and read_json(cloud, 'runtime-updates/' + stage.key('promote-verified'), sealed, digest) == record,
            'DEV_RESERVED_PROMOTION_SEAL_CHANGED')
    return {'status': record['status'], 'candidate': stage.CANDIDATE, 'receiptGeneration': sealed,
            'receiptSha256': digest, 'promotionRecovery': {'reservation': ref, 'inspectRunId': reserved.INSPECT[0],
                                                           'appCommandIssued': command_issued},
            'rollbackAfterPromotionAllowed': False, 'authenticatedJourneysVerified': False,
            'recoveryPolicy': evidence['recoveryPolicy']}
