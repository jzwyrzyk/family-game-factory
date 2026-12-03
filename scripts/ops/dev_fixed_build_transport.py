"""Private create-only request transport and independent GitHub reads for the fixed DEV Job."""
import base64
from datetime import timedelta
from functools import lru_cache
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import time
from urllib.parse import quote, urlencode
from urllib.request import Request, build_opener
import zipfile

import dev_runtime_images as images

planner = images.planner
need = planner.require
SHA = r'[a-f0-9]{40}'
DIGEST = r'[a-f0-9]{64}'
ID = r'[1-9][0-9]{0,19}'
MAX_ZIP = 64 * 1024 * 1024
MAX_PLAN = 262144
JOB = 'jems-dev-approved-image-build'
RESOURCE = f'projects/{planner.PROJECT}/locations/us-east5/jobs/{JOB}'
INVOKER = f'jems-dev-build-invoke@{planner.PROJECT}.iam.gserviceaccount.com'
EXECUTOR = f'jems-dev-build-exec@{planner.PROJECT}.iam.gserviceaccount.com'
EXECUTION = JOB + r'-[a-z0-9]{5}'
FIELDS = 'bucket,name,generation,timeCreated,size'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def http(url, limit, *, token=None, data=None, content_type='application/json'):
    headers = {'User-Agent': 'jems-dev-fixed-build', 'Content-Type': content_type}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    return planner.storage_response(build_opener(planner.NoRedirect()), Request(url, data=data, headers=headers), limit)


class Storage:
    def __init__(self, account):
        self.account = account
        self.refresh_at = 0
        self.token = None

    def call(self, url, limit, **kwargs):
        if time.monotonic() >= self.refresh_at:
            self.token = planner.account_token(self.account)
            self.refresh_at = time.monotonic() + 300
        return http(url, limit, token=self.token, **kwargs)

    def object(self, name, query, limit):
        return self.call(f'https://storage.googleapis.com/storage/v1/b/{planner.BUCKET}/o/{quote(name, safe="")}?'
                         + urlencode(query), limit)

    def metadata(self, name):
        try:
            data = json.loads(self.object(name, {'fields': FIELDS}, 4096))
        except planner.PlanCommandFailure as err:
            if str(err) == 'STORAGE_HTTP_404':
                return None
            raise
        need(data.get('bucket') == planner.BUCKET and data.get('name') == name
             and re.fullmatch(ID, data.get('generation', '')), 'FIXED_BUILD_OBJECT_MISMATCH')
        return data

    def contents(self, meta, limit):
        need(re.fullmatch(ID, meta.get('size', '')) and int(meta['size']) <= limit, 'FIXED_BUILD_OBJECT_SIZE')
        raw = self.object(meta['name'], {'alt': 'media', 'generation': meta['generation']}, int(meta['size']))
        need(len(raw) == int(meta['size']), 'FIXED_BUILD_OBJECT_LENGTH')
        return raw

    def create(self, name, raw, content_type):
        # The invoker can only create requests/inputs. A lost reply is terminal for this submission.
        query = urlencode({'uploadType': 'media', 'name': name, 'ifGenerationMatch': '0', 'fields': FIELDS})
        url = f'https://storage.googleapis.com/upload/storage/v1/b/{planner.BUCKET}/o?{query}'
        result = json.loads(self.call(url, 4096, data=raw, content_type=content_type))
        need(result.get('name') == name and result.get('bucket') == planner.BUCKET and
             re.fullmatch(ID, result.get('generation', '')) and result.get('size') == str(len(raw)),
             'FIXED_BUILD_CREATE_READBACK')
        return result


def archive_item(meta):
    need(re.fullmatch(r'sha256:' + DIGEST, meta.get('digest', ''))
         and type(meta.get('id')) is int and meta['id'] > 0
         and type(meta.get('size_in_bytes')) is int and 0 < meta['size_in_bytes'] <= MAX_ZIP
         and meta.get('expired') is False and type(meta['workflow_run'].get('id')) is int, 'FIXED_BUILD_ARTIFACT')
    return {'id': str(meta['id']), 'runId': str(meta['workflow_run']['id']),
            'sha256': meta['digest'][7:], 'size': meta['size_in_bytes']}


def single_file(data, name, limit):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        rows = archive.infolist()
        need(len(rows) == 1 and rows[0].filename == name
             and ((rows[0].external_attr >> 16) & 0o170000) in (0, 0o100000)
             and 0 < rows[0].file_size <= limit, 'FIXED_BUILD_PLAN_ARCHIVE')
        return archive.read(rows[0])


def plan_document(data):
    return single_file(data, 'dev-image-plan.json', MAX_PLAN)


def slot(now):
    return 'build-job-requests/' + now.strftime('%Y%m%dT%H%MZ.json')


def current_request(store, now, finished=None):
    rows = []
    for offset in range(61):
        item = store.metadata(slot(now - timedelta(minutes=offset)))
        if item is not None:
            created = images.datetime.fromisoformat(item['timeCreated'].replace('Z', '+00:00'))
            need(created <= now + timedelta(minutes=1), 'FIXED_BUILD_OBJECT_FUTURE')
            if now - created < timedelta(hours=1) and (finished is None or not finished(item)):
                rows.append(item)
    need(len(rows) == 1, 'FIXED_BUILD_EXACTLY_ONE_CURRENT_REQUEST_REQUIRED')
    return rows[0]


def git(root, *args):
    process = subprocess.run(['git', '-C', str(root), *args], stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=160)
    need(process.returncode == 0 and len(process.stdout) <= 16 * 1024 * 1024, 'FIXED_BUILD_GIT_OBJECT')
    return process.stdout


class PublicReads(images.environment_github.GitHub):
    """Cloud-only. No GitHub credential or signed download URL crosses the trust boundary."""
    def __init__(self, root):
        self.root = root
        self.ci_item = None
        self.ci_bytes = None

    @lru_cache(maxsize=192)
    def immutable(self, kind, sha):
        need(re.fullmatch(SHA, sha) and git(self.root, 'cat-file', '-t', sha).decode().strip() == kind,
             'FIXED_BUILD_GIT_TYPE')
        if kind == 'blob':
            raw = git(self.root, 'cat-file', 'blob', sha)
            return {'sha': sha, 'encoding': 'base64', 'content': base64.b64encode(raw).decode()}
        if kind == 'tree':
            rows = []
            for record in git(self.root, 'ls-tree', '-r', '-t', '-z', sha).split(b'\0'):
                if record:
                    spec, path = record.split(b'\t', 1)
                    mode, typ, obj = spec.decode().split()
                    rows.append({'mode': mode, 'type': typ, 'sha': obj, 'path': path.decode()})
            return {'sha': sha, 'truncated': False, 'tree': rows}
        headers = git(self.root, 'cat-file', 'commit', sha).split(b'\n\n', 1)[0].splitlines()
        tree = [h[5:].decode() for h in headers if h.startswith(b'tree ')]
        need(len(tree) == 1, 'FIXED_BUILD_GIT_COMMIT')
        return {'sha': sha, 'tree': {'sha': tree[0]}, 'parents':
                [{'sha': h[7:].decode()} for h in headers if h.startswith(b'parent ')]}

    def request(self, endpoint, method='GET', data=None):
        need(method == 'GET' and data is None, 'FIXED_BUILD_READ_ONLY')
        path = self._endpoint(endpoint)
        obj = re.fullmatch(re.escape(images.environment_github.PREFIX) + r'/git/(commits|blobs|trees)/('
                           + SHA + r')(\?recursive=1)?', path)
        if obj and (obj[1] == 'trees') == bool(obj[3]):
            return self.immutable({'commits':'commit','blobs':'blob','trees':'tree'}[obj[1]], obj[2])
        return json.loads(http('https://api.github.com/' + path, 16 * 1024 * 1024))

    def get(self, path):
        return self.request(images.environment_github.PREFIX + '/' + path)

    def current_main(self, source):
        branch = self.get('branches/main')
        need(branch.get('protected') is True and branch.get('commit', {}).get('sha') == source,
             'CURRENT_PROTECTED_MAIN_REQUIRED')

    def download(self, artifact_id, destination):
        need(self.ci_item and str(artifact_id) == self.ci_item['id'] and self.ci_bytes is not None,
             'FIXED_BUILD_FOREIGN_ARCHIVE')
        with Path(destination).open('xb') as out:
            out.write(self.ci_bytes)
