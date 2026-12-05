"""GitHub-signed, single-request evidence from the separately pinned read-only verifier."""
import base64
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, build_opener

import dev_fixed_build_transport as tx

planner = tx.planner
need = planner.require
ISSUER = 'https://token.actions.githubusercontent.com'
WITNESS = '.github/workflows/jems-dev-fixed-build-witness.yml'
CALLER = '.github/workflows/jems-dev-runtime-images.yml'
AUDIENCE = 'urn:jems:dev:verified-build:sha256:'
BOOTSTRAP = 'urn:jems:dev:verify-immutable-workflow'
MAX = 32768


def decode(value):
    need(isinstance(value, str) and re.fullmatch('[A-Za-z0-9_-]+', value), 'FIXED_BUILD_PROOF_ENCODING')
    return base64.urlsafe_b64decode(value + '=' * (-len(value) % 4))


def audience(statement):
    return AUDIENCE + tx.digest(planner.canonical(statement))


def request_oidc(aud):
    parts = urlsplit(os.environ['ACTIONS_ID_TOKEN_REQUEST_URL'])
    need(parts.scheme == 'https' and not parts.username and not parts.password and not parts.fragment and
         parts.hostname and parts.hostname.endswith('.actions.githubusercontent.com'), 'FIXED_BUILD_OIDC_ENDPOINT')
    query = parse_qsl(parts.query, keep_blank_values=True)
    need(not any(key == 'audience' for key, val in query), 'FIXED_BUILD_OIDC_AUDIENCE')
    url = urlunsplit(parts._replace(query=urlencode(query + [('audience', aud)])))
    req = Request(url, headers={'Authorization': 'Bearer ' + os.environ['ACTIONS_ID_TOKEN_REQUEST_TOKEN']})
    compact = json.loads(planner.storage_response(build_opener(planner.NoRedirect()), req, MAX))['value'].split('.')
    need(len(compact) == 3 and all(re.fullmatch('[A-Za-z0-9_-]+', v) for v in compact), 'FIXED_BUILD_OIDC_RESPONSE')
    return compact


def verify_signature(parts, jwks):
    header = tx.images.ci_evidence.parse_json(decode(parts[0]))
    need(header.get('alg') == 'RS256' and header.get('typ','JWT') == 'JWT' and
         set(header) <= {'alg', 'typ', 'kid', 'x5t'} and re.fullmatch('[A-Za-z0-9_-]{1,128}', header.get('kid','')),
         'FIXED_BUILD_PROOF_HEADER')
    keys = [k for k in jwks['keys'] if k.get('kid') == header['kid'] and k.get('kty') == 'RSA'
            and k.get('use', 'sig') == 'sig' and k.get('alg', 'RS256') == 'RS256']
    need(len(keys) == 1 and len(decode(keys[0]['n'])) >= 256, 'FIXED_BUILD_ISSUER_KEY')
    # OpenSSL consumes the standard RSAPublicKey DER encoding of the trusted JWK's public n and e.
    def der(tag, value):
        size = len(value)
        width = (size.bit_length() + 7) // 8
        length = bytes([size]) if size < 128 else bytes([128 + width]) + size.to_bytes(width, 'big')
        return bytes([tag]) + length + value
    def positive(data):
        return der(2, b'\0' + data if data[0] >= 128 else data)
    key = der(48, positive(decode(keys[0]['n'])) + positive(decode(keys[0]['e'])))
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root/'rsa.der').write_bytes(key)
        (root/'signature').write_bytes(decode(parts[2]))
        public = subprocess.run(['openssl','rsa','-RSAPublicKey_in','-inform','DER','-in',str(root/'rsa.der'),
                                 '-pubout','-out',str(root/'pub.pem')], capture_output=True, timeout=10)
        need(public.returncode == 0, 'FIXED_BUILD_ISSUER_KEY')
        verified = subprocess.run(['openssl','dgst','-sha256','-verify',str(root/'pub.pem'),'-signature',
                                   str(root/'signature')], input=(parts[0]+'.'+parts[1]).encode(),
                                  capture_output=True, timeout=10)
        need(verified.returncode == 0, 'FIXED_BUILD_SIGNATURE')


def verify(proof, value, pin, now, jwks):
    need(set(proof) == {'statement','signature'} and re.fullmatch(tx.SHA,pin), 'FIXED_BUILD_NATIVE_WITNESS')
    statement, signature = proof['statement'], proof['signature']
    need(type(signature) is list and len(signature) == 3 and all(isinstance(p,str) for p in signature),
         'FIXED_BUILD_PROOF_STRUCTURE')
    verify_signature(signature, jwks)
    claims = tx.images.ci_evidence.parse_json(decode(signature[1]))
    repo = planner.REPOSITORY
    expected = {'iss':ISSUER,'aud':audience(statement),'sub':f'repo:{repo}:ref:refs/heads/main',
                'repository':repo,'repository_id':'1458033181','repository_owner_id':'356692244',
                'repository_visibility':'public','ref':'refs/heads/main','ref_type':'branch',
                'event_name':'workflow_dispatch','run_id':value['submitRunId'],'run_attempt':'1',
                'runner_environment':'github-hosted','actor':'jems-dev-plan-initiator[bot]','actor_id':'362406375',
                'sha':value['operatorSource'],'workflow_sha':value['operatorSource'],
                'workflow_ref':f'{repo}/{CALLER}@refs/heads/main','job_workflow_ref':f'{repo}/{WITNESS}@{pin}',
                'job_workflow_sha':pin}
    need(all(claims.get(k) == v for k,v in expected.items()) and 'environment' not in claims,
         'FIXED_BUILD_WRONG_VERIFIER')
    epoch = int(now.timestamp())
    need(all(type(claims.get(k)) is int for k in ('iat','exp','nbf')) and claims['nbf'] <= epoch and
         claims['iat'] <= epoch < min(claims['exp'],claims['iat'] + 300) and 0 < claims['exp']-claims['iat'] <= 900,
         'FIXED_BUILD_WITNESS_EXPIRED')
    need(set(statement) == {'version','release','reviewerId','environment','policySha256','created','reviewBy',
                            'ciStarted','ciCompleted','ciTree'} and type(statement['version']) is int and
         statement['version'] == 1 and statement['release'] == value and statement['reviewerId'] == 356692244 and
         statement['environment'] == 'jems-dev-runtime-images' and re.fullmatch(tx.DIGEST,statement['policySha256']) and
         re.fullmatch(tx.SHA,statement['ciTree']), 'FIXED_BUILD_WITNESS_REQUEST_MISMATCH')
    started, deadline = (datetime.fromisoformat(statement[k]) for k in ('created','reviewBy'))
    need(started.utcoffset().total_seconds() == deadline.utcoffset().total_seconds() == 0 and
         (deadline-started).total_seconds() == 3600 and started.timestamp() <= claims['iat'] <= epoch < deadline.timestamp(),
         'FIXED_BUILD_WITNESS_PLAN_DEADLINE')
    return statement


def issuer_keys():
    return json.loads(tx.http(ISSUER+'/.well-known/jwks', 256 * 1024))
