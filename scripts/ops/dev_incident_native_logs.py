"""Read the enrolled DEV incident job logs from GitHub's native Actions endpoint."""
import http.client
import os
import re
import urllib.error
import urllib.parse
import urllib.request

import dev_foundation_plan as planner


ENROLLED_JOBS = frozenset({147781291732, 147839921119, 147853452915, 147964217893, 148348473656, 148440328468, 148543151061})
MAX_LOG_BYTES = 2_000_000
MAX_REDIRECTS = 3
TIMEOUT_SECONDS = 15


class NativeRedirect(urllib.request.HTTPRedirectHandler):
    """Return redirects without letting urllib build or send the next request."""

    def http_error_302(self, req, fp, code, msg, headers):
        return fp

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


def storage_url(location):
    if not location or len(location) > 16_384 or not all(32 < ord(char) < 127 for char in location):
        return False
    try:
        parts = urllib.parse.urlsplit(location)
        host = parts.hostname or ''
    except ValueError:
        return False
    return bool(parts.scheme == 'https' and parts.netloc == host and not parts.fragment and bool(parts.path)
            and (host == 'objects.githubusercontent.com'
                 or re.fullmatch(r'(?:[a-z0-9-]+\.)+actions\.githubusercontent\.com', host)
                 or re.fullmatch(r'[a-z0-9]+\.blob\.core\.windows\.net', host)))


def read_job_log(job_id: int) -> bytes:
    """Authenticate only the initial GitHub API GET; bound all subsequent reads."""
    return _read_enrolled_job(job_id, ENROLLED_JOBS)


def read_provider_stop_log(job_id: int) -> bytes:
    """Only the two fixed #329 history jobs in the reserved provider path."""
    import dev_runtime_images as images
    feedback = images.environment_github.dev_feedback
    enrollment = feedback.SYNTHETIC_PROVIDER_ENROLLMENT
    if (not isinstance(enrollment, tuple) or len(enrollment) != 7
            or enrollment[0] != feedback.SYNTHETIC_PROVIDER_FORWARD_CONTROLLER):
        raise planner.PlanCommandFailure('DEV_INCIDENT_LOG_JOB_UNENROLLED')
    return _read_enrolled_job(job_id, {feedback.SYNTHETIC_PROVIDER_STOP[1], feedback.SYNTHETIC_PROVIDER_POST_STOP[1]})


def read_provider_job_log(job_id: int) -> bytes:
    """Read only the original stage and final two jobs in the registered provider source."""
    import dev_runtime_images as images
    enrollment = images.environment_github.dev_feedback.SYNTHETIC_PROVIDER_ENROLLMENT
    if not isinstance(enrollment, tuple) or len(enrollment) != 7:
        raise planner.PlanCommandFailure('DEV_INCIDENT_LOG_JOB_UNENROLLED')
    rows = enrollment[3:6]
    if not all(isinstance(row, tuple) and len(row) == 3 and type(row[1]) is int and row[1] > 0 for row in rows):
        raise planner.PlanCommandFailure('DEV_INCIDENT_LOG_JOB_UNENROLLED')
    return _read_enrolled_job(job_id, {row[1] for row in rows})


def _read_enrolled_job(job_id, enrolled_jobs):
    if type(job_id) is not int or job_id not in enrolled_jobs:
        raise planner.PlanCommandFailure('DEV_INCIDENT_LOG_JOB_UNENROLLED')
    token = os.environ.get('GH_TOKEN', '')
    if not re.fullmatch(r'[A-Za-z0-9._~+/=-]{1,16384}', token):
        raise planner.PlanCommandFailure('DEV_INCIDENT_LOG_TOKEN_INVALID')
    opener = urllib.request.build_opener(NativeRedirect())
    url = f'https://api.github.com/repos/{planner.REPOSITORY}/actions/jobs/{job_id}/logs'
    for hop in range(MAX_REDIRECTS + 1):
        family = 'STORAGE' if hop else 'API'
        headers = {'User-Agent': 'jems-dev-incident-readback'}
        if hop == 0:
            headers.update({'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
                            'X-GitHub-Api-Version': '2022-11-28'})
        try:
            request = urllib.request.Request(url, headers=headers)
            try:
                response = opener.open(request, timeout=TIMEOUT_SECONDS)
            except urllib.error.HTTPError as error:
                response = error
            with response:
                if response.status in (301, 302, 303, 307, 308):
                    if hop == MAX_REDIRECTS:
                        raise planner.PlanCommandFailure('DEV_INCIDENT_LOG_REDIRECT_LIMIT')
                    location = response.headers.get('Location', '')
                    if not storage_url(location):
                        raise planner.PlanCommandFailure('DEV_INCIDENT_LOG_REDIRECT_INVALID')
                    url = location
                    continue
                if response.status != 200:
                    status = response.status if type(response.status) is int and 100 <= response.status <= 599 else 'ERROR'
                    raise planner.PlanCommandFailure(f'DEV_INCIDENT_LOG_{family}_HTTP_{status}')
                data = response.read(MAX_LOG_BYTES + 1)
                if len(data) > MAX_LOG_BYTES:
                    raise planner.PlanCommandFailure('DEV_INCIDENT_LOG_TOO_LARGE')
                return data
        except (OSError, ValueError, http.client.HTTPException):
            raise planner.PlanCommandFailure(f'DEV_INCIDENT_LOG_{family}_TRANSPORT') from None
