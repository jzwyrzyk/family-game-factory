#!/usr/bin/env python3
"""Create the controller's exact OCI build context offline from reviewed Git blobs."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[2]
PARSER_SHA = '495d7466ad3cf674001a217d9b98c77bb5be0f6e898720c3d06d329076a3b2ec'
FILES = {
    'ops/github-main-ruleset.json', 'scripts/ops/fixed-build/witness-sha',
    *('scripts/deployment/' + name + '.py' for name in ('build', 'dev_bootstrap', 'dev_contract', 'dev_images')),
    *('scripts/environments/' + name + '.py' for name in ('ci_evidence', 'dev_feedback', 'github')),
    *('scripts/ops/' + name + '.py' for name in ('dev_api_enablement', 'dev_fixed_build', 'dev_fixed_build_proof', 'dev_fixed_build_transport',
                                                  'dev_foundation_plan', 'dev_ordinary_image_source', 'dev_runtime_images', 'dev_source_objects')),
}
DOCKERFILE = 'scripts/ops/fixed-build/Dockerfile'


def package(root, source, parser, output):
    if not re.fullmatch('[a-f0-9]{40}', source) or hashlib.sha256(parser).hexdigest() != PARSER_SHA:
        raise ValueError('FIXED_BUILD_PACKAGE_INPUT')
    def committed(path):
        return subprocess.check_output(['git', '-C', str(root), 'show', source + ':' + path], stderr=subprocess.DEVNULL)
    content = {'Dockerfile': committed(DOCKERFILE), 'controller/controller-source': (source + '\n').encode(),
               'controller/scripts/ops/dev_build_request.py': parser}
    for path in FILES:
        content['controller/' + path] = committed(path)
    with tarfile.open(fileobj=output, mode='w', format=tarfile.USTAR_FORMAT) as archive:
        for path, data in sorted(content.items()):
            item = tarfile.TarInfo(path)
            item.mode, item.size = 0o644, len(data)
            archive.addfile(item, io.BytesIO(data))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', required=True)
    p.add_argument('--private-parser', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    args = p.parse_args()
    archive = io.BytesIO()
    package(ROOT, args.source, args.private_parser.read_bytes(), archive)
    with args.output.open('xb') as out:
        out.write(archive.getvalue())
    print(json.dumps({'status':'DEV_FIXED_BUILD_CONTEXT_PREPARED','source':args.source,
                      'contextSha256':hashlib.sha256(archive.getvalue()).hexdigest()}))
