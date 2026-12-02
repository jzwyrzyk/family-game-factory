#!/usr/bin/env python3
"""Route the observed slow Ubuntu runner mirror without changing package trust."""
import json
import os
from pathlib import Path
import re
import stat
import tempfile


SLOW_MIRROR = "http://us-west-2.ec2.archive.ubuntu.com/ubuntu"
PRIMARY_ARCHIVE = "https://archive.ubuntu.com/ubuntu"
ARCHIVE_KEYRING = "/usr/share/keyrings/ubuntu-archive-keyring.gpg"
SOURCES = Path("/etc/apt/sources.list.d/ubuntu.sources")


def route_sources(content):
    """Change only an exact URI token in a signed Ubuntu deb822 source stanza."""
    parts = re.split(r"(\r?\n[ \t]*\r?\n)", content)
    changed = 0
    for index in range(0, len(parts), 2):
        stanza = parts[index]
        lines = stanza.splitlines(keepends=True)
        for line_index, line in enumerate(lines):
            if not line.startswith("URIs:"):
                continue
            match = re.compile(r"(?<!\S)" + re.escape(SLOW_MIRROR) + r"/?(?=\s|$)")
            if not match.search(line):
                continue
            keys = re.findall(r"^Signed-By:[ \t]*(\S+)[ \t]*$", stanza, re.MULTILINE)
            if keys != [ARCHIVE_KEYRING] or re.search(
                    r"^(?:Trusted|Allow-Insecure|Allow-Weak|Allow-Downgrade-To-Insecure):[ \t]*yes\b",
                    stanza, re.MULTILINE | re.IGNORECASE):
                raise ValueError("UBUNTU_BROWSER_ARCHIVE_TRUST_CHANGED")
            lines[line_index], count = match.subn(PRIMARY_ARCHIVE, line)
            changed += count
        parts[index] = "".join(lines)
    return "".join(parts), changed


def prepare(source=SOURCES, os_release=Path("/etc/os-release")):
    release = dict(line.split("=", 1) for line in os_release.read_text().splitlines()
                   if "=" in line and not line.startswith("#"))
    if (release.get("ID", "").strip('"'), release.get("VERSION_ID", "").strip('"')) != ("ubuntu", "24.04"):
        raise ValueError("UBUNTU_BROWSER_RUNNER_VERSION_CHANGED")
    if source.is_symlink() or not stat.S_ISREG(source.stat().st_mode):
        raise ValueError("UBUNTU_BROWSER_REGULAR_SOURCE_REQUIRED")
    original = source.read_text()
    updated, changed = route_sources(original)
    if changed:
        mode = stat.S_IMODE(source.stat().st_mode)
        with tempfile.NamedTemporaryFile(mode="w", dir=source.parent, delete=False) as output:
            temporary = Path(output.name)
            try:
                os.chmod(temporary, mode)
                output.write(updated)
                output.flush()
                os.fsync(output.fileno())
                os.replace(temporary, source)
            finally:
                temporary.unlink(missing_ok=True)
    return {"status": "UBUNTU_BROWSER_MIRROR_READY", "changedUriCount": changed}


if __name__ == "__main__":
    print(json.dumps(prepare()))
