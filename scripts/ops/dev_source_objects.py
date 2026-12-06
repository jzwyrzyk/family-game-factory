"""Read the Git objects a protected DEV checkout already has, without consulting a remote."""
import base64
import hashlib
import os
import re
import subprocess

import github as environment_github

SHA = rb'[0-9a-f]{40}'
MODES = {b'040000': b'tree', b'100644': b'blob', b'100755': b'blob', b'120000': b'blob', b'160000': b'commit'}


def verify_oid(kind, data, expected):
    header = kind + b' ' + str(len(data)).encode() + b'\0'
    if hashlib.sha1(header + data).hexdigest() != expected:
        raise environment_github.GitHubError('DEV_LOCAL_GIT_OBJECT_HASH_MISMATCH')


def verified_tree(listing, oid):
    # ls-tree retains Git's raw name bytes, entry order and modes. Reconstruct and hash
    # every directory, including empty ones, before trusting the recursive result.
    trees = {b'': (oid, bytearray())}
    rows = []
    if listing and not listing.endswith(b'\0'):
        raise environment_github.GitHubError('DEV_LOCAL_GIT_TREE_INCOMPLETE')
    for record in listing.split(b'\0')[:-1]:
        meta, _, path = record.partition(b'\t')
        match = re.fullmatch(rb'([0-7]{6}) (tree|blob|commit) (' + SHA + rb')', meta)
        parent, _, name = path.rpartition(b'/')
        if not name or parent not in trees or not match:
            raise environment_github.GitHubError('DEV_LOCAL_GIT_TREE_INVALID')
        mode, kind, entry = match.groups()
        if MODES.get(mode) != kind:
            raise environment_github.GitHubError('DEV_LOCAL_GIT_TREE_MODE_INVALID')
        entry_oid = entry.decode('ascii')
        trees[parent][1].extend(mode.lstrip(b'0') + b' ' + name + b'\0' + bytes.fromhex(entry_oid))
        if kind == b'tree':
            trees[path] = (entry_oid, bytearray())
        rows.append({'path': path.decode('utf-8'), 'mode': mode.decode(), 'type': kind.decode(), 'sha': entry_oid})
    for tree_oid, raw in trees.values():
        verify_oid(b'tree', raw, tree_oid)
    return {'sha': oid, 'truncated': False, 'tree': rows}


def read(root, collection, oid):
    if collection not in ('trees', 'commits', 'blobs') or not re.fullmatch(SHA, oid.encode('ascii')):
        raise environment_github.GitHubError('DEV_LOCAL_GIT_REFERENCE_INVALID')
    # A partial checkout may lack a historical object. No implicit Git network access,
    # replacement refs, working-tree contents or credentials belong to this reader.
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1', GIT_TERMINAL_PROMPT='0')
    command = ['git', '-C', str(root), '-c', 'protocol.allow=never', '-c', 'core.useReplaceRefs=false']
    if collection == 'trees':
        args = ['ls-tree', '--full-tree', '-r', '-t', '-z', oid]
    else:
        args = ['cat-file', 'commit' if collection == 'commits' else 'blob', oid]
    result = subprocess.run(command + args, env=env, capture_output=True, timeout=30)
    if result.returncode:
        return None
    raw = result.stdout
    if len(raw) > 16 * 1024 * 1024:
        raise environment_github.GitHubError('DEV_LOCAL_GIT_OBJECT_TOO_LARGE')
    if collection == 'trees':
        return verified_tree(raw, oid)
    if collection == 'blobs':
        verify_oid(b'blob', raw, oid)
        return {'sha': oid, 'encoding': 'base64', 'content': base64.b64encode(raw).decode('ascii')}
    verify_oid(b'commit', raw, oid)
    headers = re.match(rb'tree (' + SHA + rb')\n((?:parent ' + SHA + rb'\n)*)', raw)
    if not headers:
        raise environment_github.GitHubError('DEV_LOCAL_GIT_COMMIT_INVALID')
    parents = [line[7:].decode('ascii') for line in headers[2].splitlines()]
    return {'sha': oid, 'tree': {'sha': headers[1].decode('ascii')}, 'parents': [{'sha': sha} for sha in parents]}
