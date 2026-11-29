"""Private state and bounded command helpers for the integrated TEST operator."""

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import uuid


class Stop(Exception):
    """Only a fixed code leaves the process."""


def need(ok, code):
    if not ok:
        raise Stop(code)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(data):
    return sha(json.dumps(data, sort_keys=True, separators=(',', ':')).encode())


def read_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            need(key not in result, 'JSON_DUPLICATE_KEY')
            result[key] = value
        return result
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def private_path(path, directory=False):
    path = Path(os.path.abspath(Path(path).expanduser()))
    need(not any(p.is_symlink() for p in (path, *path.parents)), 'UNSAFE_SYMLINK')
    need(path.exists(), 'STATE_DIRECTORY_MISSING' if directory else 'EVIDENCE_FILE_MISSING')
    st = path.stat()
    need(st.st_uid == os.getuid() and not st.st_mode & 0o077, 'PRIVATE_PERMISSIONS_REQUIRED')
    need(stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode) and st.st_nlink == 1,
         'UNSAFE_FILE_TYPE')
    return path


def write_new(path, data):
    data = data if isinstance(data, bytes) else (json.dumps(data, sort_keys=True, indent=2) + '\n').encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def failure_codes(text):
    """Classify actual errors; never return provider prose or arbitrary identifiers."""
    codes = []
    if re.search(r'display.?name', text, re.I) and re.search(r'32|too long|length|exceed', text, re.I):
        codes.append('WIF_DISPLAY_NAME_LIMIT')
    if 'roles/iap.serviceAgent' in text and re.search(r'not supported|does not exist|invalid|not found', text, re.I):
        codes.append('IAP_PROJECT_ROLE_INVALID')
    if re.search(r'quota.project|user.project|SERVICE_USAGE_DENIED|serviceusage.services.use', text, re.I):
        codes.append('ADC_QUOTA_PROJECT_REQUIRED_OR_DENIED')
    for code in ('INVALID_ARGUMENT', 'ABORTED', 'PERMISSION_DENIED', 'UNAUTHENTICATED',
                 'ALREADY_EXISTS', 'FAILED_PRECONDITION', 'SERVICE_DISABLED', 'RESOURCE_EXHAUSTED'):
        if re.search(r'\b' + code + r'\b', text): codes.append(code)
    if re.search(r'concurrent policy changes|etag|concurrent modification', text, re.I):
        codes.append('IAM_POLICY_CONTENTION')
    return sorted(set(codes))


def command(args, cwd=None, phase='COMMAND', folder=None, ok=(0,)):
    try:
        result = subprocess.run(args, cwd=cwd, capture_output=True, timeout=900,
                                stdin=subprocess.DEVNULL, check=False)
    except subprocess.TimeoutExpired:
        raise Stop(phase + '_TIMEOUT_UNCERTAIN') from None
    except OSError:
        raise Stop(phase + '_UNAVAILABLE') from None
    if result.returncode not in ok:
        codes = failure_codes(result.stderr.decode(errors='replace') + result.stdout.decode(errors='replace'))
        if folder:
            # Hash raw output for correlation, retain only fixed diagnostics.
            write_new(folder / ('failure-' + uuid.uuid4().hex + '.json'), {
                'phase': phase, 'exit_code': result.returncode, 'codes': codes,
                'stdout_sha256': sha(result.stdout), 'stderr_sha256': sha(result.stderr)})
        specific = next((c for c in ('WIF_DISPLAY_NAME_LIMIT', 'IAP_PROJECT_ROLE_INVALID',
                        'ADC_QUOTA_PROJECT_REQUIRED_OR_DENIED', 'IAM_POLICY_CONTENTION') if c in codes), None)
        raise Stop(specific or (codes[0] if codes else phase + '_FAILED'))
    return result.stdout
