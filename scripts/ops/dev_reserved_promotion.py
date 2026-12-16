"""Read-only evidence for the #326 reserved but unsealed DEV promotion.

No dispatch, traffic write, receipt append, or retry authorization. The next
protected recovery executor must independently qualify its source and CI, use
a fresh live readback and preserve the original reservation.
"""
import dev_promotion_incident as incident
import dev_foundation_plan as planner
import dev_synthetic_stage_recovery as stage

CONTROLLER = '1abb33d7c4af932ea185f178e66e0964b9a1f447'
FAILED = ('48342434713', 148440328468, 'failure', 'd5f79df5ea3d94530a4e48d61b80d5344dfb16e8605d8db5cc3fba25be7ae4e2')
INSPECT = ('48371066342', 148543151061, 'success', 'e9b180e87364f00d194aa49ec2c7c45be49dd3f1060b33abcb214717488d6342')
RESERVATION = {'generation': '1796839826437746',
               'sha256': '33cf184664bad88b7b2a149b5fbfc48d25b0e60a6802ac9f498b89c184224613'}
require = planner.require


def verify_inspection(original, fresh):
    """The new inspection must differ only by the reserved object and opaque status versions."""
    require(fresh.get('objects') == {**incident.OBJECTS, incident.MARKER: RESERVATION},
            'DEV_RESERVED_INSPECTION_OBJECTS_CHANGED')
    require(incident.stable_inspection({**fresh, 'objects': incident.OBJECTS})
            == incident.stable_inspection(original), 'DEV_RESERVED_INSPECTION_STATE_CHANGED')


def verify_reservation(original, reservation):
    """Bind the pinned immutable record to the previous executor and original observation."""
    services = original['services']
    traffic = {c: {k: row['percent'] for k, row in s['traffic'].items()} for c, s in services.items()}
    chain = {'originalController': incident.CONTROLLER, 'failedPromoteRunId': incident.PROMOTE_RUN,
             'inspectRunId': incident.INSPECT_RUN, 'inspectionSha256': planner.digest(original),
             'objects': incident.OBJECTS}
    require(reservation.get('status') == 'DEV_FORWARD_PROMOTION_STARTED'
            and reservation.get('source') == CONTROLLER and reservation.get('run') == FAILED[0]
            and reservation.get('inputs') == stage.BASE
            and reservation.get('manifestGeneration') == stage.MANIFEST_GENERATION
            and reservation.get('manifestSha256') == stage.MANIFEST_SHA
            and reservation.get('rollbackAfterPromotionAllowed') is False
            and reservation.get('paidAIVerified') is False
            and isinstance(reservation.get('ciEvidence'), dict)
            and reservation.get('originalPromotion') == chain
            and reservation.get('expectedTraffic') == traffic
            and reservation.get('remaining') == ['app'], 'DEV_RESERVED_RECORD_CHANGED')
    versions = reservation.get('versions')
    require(isinstance(versions, dict) and set(versions) == set(services), 'DEV_RESERVED_VERSION_CHANGED')
    for c, version in versions.items():
        observed = services[c]['resourceVersion']
        require(isinstance(version, dict) and set(version) == set(observed)
                and version.get('uid') == observed['uid'] and version.get('generation') == observed['generation']
                and isinstance(version.get('resourceVersion'), str) and version['resourceVersion'],
                'DEV_RESERVED_VERSION_CHANGED')


def authenticate(cloud, request, *, read_json, fetch=None, log_reader=None):
    """Return the authenticated observation and pinned reservation; grant no write."""
    incident.exact_request(request)
    require(int(request['run']) > int(INSPECT[0]) and request['source'] != CONTROLLER,
            'DEV_RESERVED_SUCCESSOR_REQUIRED')
    original = incident.attest(request, fetch=fetch, log_reader=log_reader)
    fetch = fetch or incident.images.github
    log_reader = log_reader or incident.read_job_log
    failed = incident.terminal('promote', fetch, log_reader, controller=CONTROLLER, record=FAILED)
    require(failed == {'status': 'DEV_UPDATE_STOPPED', 'stage': 'image_only_update',
                       'check': 'GITHUB_API_HTTP_503_RETRY_AFTER_3_READ_PULLS', 'retryAuthorized': False},
            'DEV_RESERVED_FAILED_RUN_CHANGED')
    fresh = incident.terminal('inspect', fetch, log_reader, controller=CONTROLLER, record=INSPECT)
    verify_inspection(original, fresh)
    incident.latches(cloud, reservation_generation=RESERVATION['generation'])
    reservation = read_json(cloud, 'runtime-updates/' + stage.key(incident.MARKER),
                            RESERVATION['generation'], RESERVATION['sha256'])
    verify_reservation(original, reservation)
    incident.latches(cloud, reservation_generation=RESERVATION['generation'])
    return original, reservation


def attest(cloud, request, *, read_json, fetch=None, log_reader=None):
    """Authenticate historical evidence without granting a write or renewing old CI."""
    authenticate(cloud, request, read_json=read_json, fetch=fetch, log_reader=log_reader)
    return {'status': 'DEV_RESERVED_PROMOTION_EVIDENCE_VERIFIED', 'candidate': stage.CANDIDATE,
            'reservation': dict(RESERVATION), 'inspectionRunId': INSPECT[0],
            'retryAuthorized': False, 'runtimeMutations': 0}
