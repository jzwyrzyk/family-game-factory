#!/usr/bin/env python3
"""Trusted-main GitHub adapter for nonproduction previews.

Never imports or executes code from a PR artifact. All repository, workflow,
run, source, current-head and required-check decisions come from authenticated
GitHub metadata. The only downloadable payload is a bounded ZIP containing one
bundle.tgz; bundle.py independently validates that inner data archive.
"""
from __future__ import annotations

import argparse
import hashlib
from itertools import pairwise
import json
import os
from pathlib import Path
import re
import resource
import subprocess
import time
from types import SimpleNamespace
import zipfile
from typing import Any

import ci_evidence
import dev_feedback

REPOSITORY = "jzwyrzyk/family-game-factory"
REPOSITORY_ID = 1458033181
PREFIX = f"repos/{REPOSITORY}"
BUNDLE_WORKFLOW = ".github/workflows/jems-preview-build.yml"
TRIGGER_WORKFLOWS = {
    BUNDLE_WORKFLOW,
    ".github/workflows/test.yml",
    ".github/workflows/documentation.yml",
    ".github/workflows/jems-operations-contracts.yml",
}
CHECK_WORKFLOWS = {
    "browser": ".github/workflows/test.yml",
    "learning": ".github/workflows/test.yml",
    "creative": ".github/workflows/test.yml",
    "private-coach-image": ".github/workflows/test.yml",
    "Jems operations policy": ".github/workflows/jems-operations-contracts.yml",
    "Documentation references": ".github/workflows/documentation.yml",
}
SHA = re.compile(r"[0-9a-f]{40}\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
MAX_ARCHIVE = 512 * 1024 * 1024
MAX_PAGES = 20
COMMENT_MARKER = "<!-- jems-nonproduction-preview:v1 -->"
DIRECTORY_MARKER = "<!-- jems-environment-directory:v1 -->"
# PR #226 receives exactly one hold commit on the reviewed candidate before merge.
DEV_ONLY_MAIN_PARENT = "3da283d718b851e18cbc1dc661c76140d0e8617c"
DEV_ONLY_REVIEWED_HEAD = "a764ca525db4e7b0862a9ea0aab1d174a7825bee"
DEV_ONLY_MERGED_SOURCE = "66daca7047b84ec1815d64519f85c922751087b9"
# The app-only head and blob transitions are reviewed before the hold is installed.
DEV_REPAIR_PR = 267
DEV_REPAIR_BRANCH = "fix/dev-scene-shelf-pagination"
DEV_REPAIR_BASE = "eb1e917b9421434b923caefc89ca7961cdc4e6cf"
DEV_REPAIR_CHECKPOINTS = (
    "24cc6e1d9fb6ca5a1d8d74ddf9221ce96e1f12d2",
    "2e997fab9a5af779356cacb8f9db423f66daee1c",
    "8030b6960404666a410acf68f2bb07bcc025a287",
)
DEV_REPAIR_ORIGINAL_HEAD = DEV_REPAIR_CHECKPOINTS[-1]
DEV_REPAIR_BLOBS = {
    "src/creation/ui.ts": ("f1f5ae1c610a587f1870cef0905f171d8b5d62e2", "0c87f2a5e359b439f84336343b3f0b23d502094d"),
    "tests/storage-creation-ui.cjs": ("dbf0e7c82c2d53f99a099de470c7dcc51852aaf2", "cc787fdc8b2e7a71bfb18bd07571754ee0bcde96"),
    "docs/creation-studio/README.md": ("188492604df1c27390795445042e362e3ced178d", "8fe2b6b3ade8c4c58c2f2be71eaadf71a141bf2a"),
}
DEV_REPAIR_REGISTRY = "5c9a17ae6700907702b9d36ba235552878e33e1d"
# This harness change is an immutable two-file commit on the protected #268 merge.
DEV_PREVIEW_BASE = "9749d9389ade157e85b9cc1f241e5ce1ca9e110b"
DEV_PREVIEW_HEAD = "8322ee79ff4f83aba644693a30ff0458551e9452"
DEV_PREVIEW_BLOBS = {
    "tests/environments/deployed-smoke.cjs": ("d921c028097a95fed797b73f55684b81b8aa43a7", "3c061b5d307ffe314c04d4e228649531b68c2341"),
    "tests/environments/deployed-smoke.test.cjs": ("83bc14c2ccec6e5b0fc3e8d04996d66df4f7860c", "50334f870878b68e7b131fc17d95d8d3b96c286b"),
}
DEV_PREVIEW_VALIDATION = {
    "sourceDigest": "2f47643e61e4f843b8066ecbc918a9fee47b5bfea2406164b6c718d47e5d4cda",
    "reviewedAt": "2026-11-30T20:34:47.610Z",
    "reviewOutcome": "updated",
    "reviewReason": "The deployed preview evidence contract describes authenticated DEV request teardown and its two-request Chromium regression. The established TEST request path retains its existing behavior."
}
DEV_INTEGRATED_VALIDATION = {
    "sourceDigest": "c9241ad8a97e8801f9efe8b8f9e73ceecdd34c3104f72dda363e2f326100833c",
    "reviewedAt": "2026-11-30T20:34:47.617Z",
    "reviewOutcome": "unchanged",
    "reviewReason": "The stored-scene fixture now verifies keyboard pagination with the protected concurrent-request preview tests present. The existing evidence contract already records both verification scopes."
}
# The final #267 review starts with the actual H3 sync onto protected #269.
DEV_NATIVE_BASE = "a25f93d8ae204aacf7cd4c77337c5ec75aba0730"
DEV_SCENE_SYNC = "1af44a63c0f3be13f617934c4b6fc45b12437341"
DEV_NATIVE_HEAD = "cadf3cc7554552c764dddc38267b6a4774d459e1"
DEV_NATIVE_BLOBS = {
    "docs/evidence/README.md": ("167a6d8ba416d9a024d3fbcaaba0779ee485a4e4", "220deff122c7382b685feb8c068056f15779aed3"),
    "docs/homepage/README.md": ("6f2b50a9d89f2c54cd6b22dce79d2c260d82b0c8", "95463bbadfbda82a680418c41cf83a0b23d76e12"),
    "src/factory/ui.ts": ("020c8f3b0bbf08de82faf87bd09454fe6c836e56", "93a57312ea30bad839d93ef41cfbae6b1b6cdb21"),
    "tests/storage-native-ui.cjs": ("a23e77ade46d89876188fbd5db86df93136470e0", "c0e8b2beecad932de4a3845a8403fa007558791f"),
}
DEV_NATIVE_REGISTRY = "d7f5fa12c2245d68da11049b19dc09bce472d9bb"
DEV_NATIVE_AREAS = ("creation", "experience", "validation")
# This unchanged workflow counts failures of both reviewed UI scripts in its named WebKit step.
DEV_NATIVE_WEBKIT = {
    ".github/workflows/trusted-device-security.yml": "c3b9013378b25864bcc7af0930f8f06337b150cd",
    "tests/storage-native-ui.cjs": "c0e8b2beecad932de4a3845a8403fa007558791f",
    "tests/storage-creation-ui.cjs": "cc787fdc8b2e7a71bfb18bd07571754ee0bcde96",
}
# Independent successor to the actual #267 merge. Only its reviewed regular files may change.
DEV_ARTWORK_BASE = "d3d889bbbb742ef493b34ecf3ca7203c9da3de32"
DEV_ARTWORK_PR = 271
DEV_ARTWORK_BRANCH = "fix/dev-artwork-status-navigation"
DEV_ARTWORK_HEAD = "f9c0cfd466d656f4706e5b4c4ebe5df22254f03e"
DEV_ARTWORK_BLOBS = {
    "docs/storage/ARTWORK-CONTINUITY.md": ("122b985e419fb9b58cc5df49dbac00af8d02eeff", "89791b6d74dcbee61d9cd9f57c92945205e3c076"),
    "src/family-beta/artwork-continuity.ts": ("0b558d968fb0742b17fdb6c002af25b4ab6759dd", "b49b01009d3af92f748ef22eadbc2db2b6ef70b8"),
    "tests/artwork-continuity-browser.cjs": ("216d10787fc082422c3650c80983a3bc5df1e7e0", "1fca772b9843fcaea9f661a61821aaa56fda0790"),
    "tests/beta-early-browser.ts": ("14b2a4577d7aec0263986e7d0ee208d2baf59bf8", "45fb167c37c3a2b65e255a0c7ff1aac4caae45a0"),
}
DEV_ARTWORK_REGISTRY = "75ba4fa699e3d9a5cb0e89a20b6d7b25875141a9"
DEV_ARTWORK_AREAS = ("experience", "validation", "storage")

DEV_OFFLINE_CANDIDATE = "05ca43500795fb185ecda9a401574a11deb96ace"
DEV_OFFLINE_BASE = "6ea91eebba9971aef6a745dcab83e9a3e5f3da6c"
DEV_OFFLINE_HEAD = "b2f3607db64f26a53a264b048aaf463909f7764f"
DEV_OFFLINE_PR = 274
DEV_OFFLINE_BRANCH = "ops/dev-offline-navi-qualification"
DEV_OFFLINE_BLOBS = {
    "tests/offline-shell.cjs": ("76e761e5bd24037d1a66c211a3ac88759bdf48b5", "9712ba6621b5bb32846bce608550e30aeeaf3a88"),
}
# The protected #275 tree is the validated baseline for the drawing-save app-only checkpoint.
DEV_DRAWING_BASE = "6c3367b7510ee3b24970b3ab1ecb5d7177d95949"
DEV_DRAWING_INITIAL_HEAD = "ea327526158ee05add1cdc94b472b007fca7ced2"
DEV_DRAWING_RECHECK_HEAD = "9449f4ee33a818e41e5638d3201f68597b279ecc"
DEV_DRAWING_HEAD = "93ca756b233d7bcffe3ded9073419ab954c0030a"
DEV_DRAWING_PR = 276
DEV_DRAWING_BRANCH = "fix/dev-drawing-parent-acceptance"
DEV_DRAWING_BLOBS = {
    "DELIVERY-STATE.md": ("d927f8559b566a29abbd39e8a90979e37731149a", "9c8f990f68a10a62338d0fb59e1344007a2ff18e"),
    "docs/drawings/DRAFT_PROTECTION.md": ("ba1d2d99bd46b64e37351a6e9ab440bea8291bee", "06dd691cc80f69ec95b90c46f48d41263f724704"),
    "docs/family-beta/PARENT-EXPERIENCE.md": ("048ab61a7d931e4ebf8e3a82cfd4026bbb81ac97", "2e6eed1f0825b53b2653b2665b81112e19922748"),
    "src/builder/ui.ts": ("58dec71d5b61d909ea7e794aa29800f478afc96c", "94a60df85daa3d63b88801bab1c71a24dfe32a5c"),
    "src/drawing/paint.ts": ("34dcaa2b4aa77060ca0fc0fb9d5b85be724ff9a4", "5746a34713e194bea81062265466277536103639"),
    "src/drawing/sketch-keep.ts": ("c22fd7fa8331d5fa02b12a12bbadcec081c98dba", "7ef331f2bc54d032cd343a786ee2ddb40c9e2188"),
    "src/parent/center.ts": ("a0c1017960e21d4d3eb7b8c2d1398e05642b00ac", "f9f0a52e0c8cd9903fb96cafd353aa972276621b"),
    "tests/adult-profile-browser.cjs": ("ecd7c462dcb12aa325765bc75c59589931d6b8b1", "314990da2db904e3a354e2e0bb50b21f2f24de88"),
    "tests/parent-center-browser.ts": ("ed4095e85d5510f3244856928b38f399d7c02ad5", "9199ae47c653815d4d781454bb4bc926a73d0c39"),
    "tests/sketch-draft-recovery.cjs": ("2c8172bb47b17e5716da079adbf96349a9745591", "d7e006d36570c23f3b1c5a2b8f0a6ef059e0a1a1"),
    "tests/sketch-keep-storage.cjs": ("5260efbc7401d8e65dbed87a015c2b812b2320f9", "219e68d5154c535046a9360ab8eb74adbc756ce2"),
}
DEV_DRAWING_REGISTRY = "636ff439c66c7fc6c9c67729495c082a78f7cda8"
# Every file changed by the corrective app commit, pinned to its original checkpoint blob.
DEV_DRAWING_INITIAL_FIELDS = {
    "docs/context/registry.json": "db355b968340ee049beb5e9ac53d9833f2d07c80",
    "tests/adult-profile-browser.cjs": "ecd7c462dcb12aa325765bc75c59589931d6b8b1",
    "tests/parent-center-browser.ts": "5414bfb856523cc0ad6203e0d70ed9f379aeaf7e",
}
# The final patch replaces the parent fixture transport and its review evidence.
DEV_DRAWING_RECHECK_FIELDS = {
    "docs/context/registry.json": "7812eda1ca00d15d06260eb1ce66148eb41a8030",
    "tests/parent-center-browser.ts": "1cb567e8846fdd497e67a9028c15c6587a3568a3",
}
# The controls copy the frozen delivery ledger first. Its protected registry row
# therefore also applies unchanged when the application is synchronized.
DEV_DRAWING_AREAS = ("product", "experience", "validation", "parent-reporting", "art-studio", "adult-privacy")
DOC_REGISTRY = "docs/context/registry.json"
DEV_DRAWING_CONTROL_BRANCH = "ops/dev-drawing-save-qualification"
DEV_DRAWING_CONTROL_PATHS = frozenset({
    DOC_REGISTRY, "DELIVERY-STATE.md", "docs/operations/DEV-RUNTIME-UPDATES.md",
    "scripts/environments/github.py", "scripts/ops/dev_runtime_images.py",
    "scripts/ops/dev_runtime_update.py", "scripts/ops/dev_stage_revision.py",
    "scripts/ops/dev_drawing_stage.py", "scripts/ops/test_dev_drawing_stage.py",
    "scripts/ops/test_dev_artwork_repair.py", "scripts/ops/test_dev_repair_qualification.py",
})
# The corrected app-only checkpoint follows its original hosted packaging failure.
DEV_REOPEN_PR = 279
DEV_REOPEN_BRANCH = "fix/dev-artwork-reopen"
DEV_REOPEN_BASE = "d9eba90e4a513c92df3038f3fa2bbbd88f0833b4"
DEV_REOPEN_BASE_TREE = "3db2fec1b2c9f92ac1b596d0077855c2367eb14c"
DEV_REOPEN_PREDECESSOR = "da181678b59aaa522bf20342a326743db97de724"
DEV_REOPEN_DOCS_HEAD = "4dc0760707067ad1676da1b7a7ff2cf03523f649"
DEV_REOPEN_INITIAL_HEAD = "460fddb928c38c9b1530c0a23be8cfc98e74fae7"
DEV_REOPEN_INITIAL_TREE = "767a0e5ab9fdd24458c172796c89be9ebb4fed42"
DEV_REOPEN_HEAD = "0e6d035140c773d76b07e619798324e55bbe9a1f"
DEV_REOPEN_REGISTRY = "8e92b584abc3d1081d7294c16c9cf9c068d0eacf"
# The protected controls already own the delivery row and the same reviewed ledger.
DEV_REOPEN_AREAS = ("product", "services", "validation", "art-studio")
DEV_REOPEN_INTEGRATED_VALIDATION = {
    "reviewedAt": "2026-12-01T18:46:00.000Z",
    "reviewOutcome": "unchanged",
    "reviewReason": "The protected control merge already records the DEV acceptance blockers. The synchronized drawing checks preserve that validation contract.",
}
DEV_REOPEN_CONTROL_BRANCH = "ops/dev-artwork-reopen-qualification"
DEV_REOPEN_CONTROL_PATHS = frozenset({
    DOC_REGISTRY, "DELIVERY-STATE.md", "docs/operations/DEV-RUNTIME-UPDATES.md",
    "scripts/environments/github.py", "scripts/ops/test_dev_reopen_qualification.py",
    "scripts/ops/dev_runtime_images.py", "scripts/ops/dev_runtime_update.py",
    "scripts/ops/dev_drawing_stage.py", "scripts/ops/test_dev_reopen_stage.py",
    "scripts/ops/test_dev_reopen_images.py",
})
DEV_REOPEN_BLOBS = {
    "DELIVERY-STATE.md": ("8c026cf1d17881b6ee910cc70ec74fce3a2b4b13", "4b8d43c905a87212bfc592bd95780da1340ea73d"),
    "docs/drawings/DRAFT_PROTECTION.md": ("06dd691cc80f69ec95b90c46f48d41263f724704", "4d0c5010782b5aeae0f0de5cb8fa3844b858bf1b"),
    "src/drawing/crayon-source.ts": ("9b4e5fb7921377c10ea02260c7f58051c0989ba8", "b192692470236a216c5eb8ef619f27b17a65d0a6"),
    "src/drawing/native-art-replay.ts": ("616ee3a15da08b984133e513fefad085bf29cca2", "f5a639983248a6f8ae75af507448eaa34147816d"),
    "src/drawing/paint.ts": ("5746a34713e194bea81062265466277536103639", "16dd942ea0256c1f3a5346b5649dcd1d68dad07b"),
    "src/drawing/png-replay.ts": ("532f8e01cc589989b0611c89b537a6b9fe5be4e4", "cea3d056e15fa6b86d4d483f53c857be5ccf0141"),
    "src/drawing/sketch-draft-picker.ts": ("74bafaa772eebc02f0c4245d5444353f2e44e184", "c013107a433c65fe0bc1bb14678df8068f58cd03"),
    "src/drawing/sketch-drafts.ts": ("d23bbac4b3ac3366a545bf44fa38aa8d904bfa97", "f06655a6e860ffe5713e294e0fe5df935d15377f"),
    "src/drawing/sketch-keep.ts": ("7ef331f2bc54d032cd343a786ee2ddb40c9e2188", "8642972d49f9a802b660284f648f5356f20d5ed0"),
    "src/drawing/sketch.ts": ("8826e5c999e74ad15dc8d0d0d6de498bd3e187fb", "759b002af79f6884b1eeca332b25ad792eee396a"),
    "src/drawing/studio.ts": ("3f88fcdb2a725f5c3241d5a52dec0b8e642ee136", "a60c59b95474f8f9787eaf22cf02b4af45add33b"),
    "src/drawing/workspace-engine.ts": ("a4d66cdc2dac8a777428714e90062e5c8b63345d", "89dce1188e18aa486d7173540a069b5800887ec1"),
    "tests/crayon-revision-browser.cjs": ("fab5333ea5a3a35ef7d7899e0b4b82011a66d1ed", "1bc793267735306bab83387e604ff643eee94051"),
    "tests/sketch-gpu-replay.cjs": (None, "b8f71c6258b49a3a02999c586b7eb54e76e20140"),
    "tests/sketch-recovery.cjs": ("0fcba7139059d6f36558d726b9d9f27b83bbe567", "72f7f91c56b2e65f76d791c5c8bac0a8885a2ef8"),
}
DEV_ONLY_OPERATION_FILES = frozenset({
    "AGENTS.md", "DELIVERY-STATE.md", "docs/context/registry.json",
    "docs/development/DEV-TEST-PROD.md", "docs/evidence/README.md",
    "scripts/environments/github.py", "scripts/environments/ci_evidence.py",
    "scripts/environments/dev_feedback.py",
    ".github/workflows/jems-operations-contracts.yml",
})


class GitHubError(ValueError):
    """Sanitized public failure; never includes raw API errors or credentials."""


class GitHubHTTPError(GitHubError):
    def __init__(self, code, retry_delay=None):
        super().__init__(code)
        self.retry_delay = retry_delay


class StaticTestHeld(GitHubError):
    """The owner limited this source merge to DEV."""


def positive_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise GitHubError(f"INVALID_{label}")
    return value


def sha(value: Any) -> str:
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise GitHubError("INVALID_SOURCE_SHA")
    return value


class ConditionalJSONReads:
    """Revalidate bounded JSON in memory with GitHub, scoped to one authentication identity."""
    MAX_ENTRIES = 384
    MAX_BYTES = 24 * 1024 * 1024
    MAX_ENTRY = 512 * 1024

    def __init__(self):
        self.identity = None
        self.entries = {}
        self.bytes = 0

    def select(self, token):
        identity = hashlib.sha256(token.encode()).digest() if token else None
        if identity != self.identity:
            self.identity = identity
            self.entries.clear()
            self.bytes = 0
        return self if identity is not None else None

    @staticmethod
    def parts(output):
        headers, boundary, body = output.partition("\n\n")
        lines = headers.splitlines()
        status = re.fullmatch(r"HTTP/\d+(?:\.\d+)? (200|304)(?: [^\r\n]*)?", lines[0]) if lines else None
        tags = [line.partition(":")[2].strip() for line in lines[1:] if line.partition(":")[0].lower() == "etag"]
        if not status or not boundary or len(tags) != 1 or not re.fullmatch(r'(?:W/)?"[A-Fa-f0-9]{32,128}"', tags[0]):
            return None, None, None
        return status.group(1), tags[0], body

    def discard(self, endpoint):
        previous = self.entries.pop(endpoint, None)
        if previous:
            self.bytes -= len(previous[1])

    def remember(self, endpoint, code, tag, body):
        self.discard(endpoint)
        if code != "200" or len(body) > self.MAX_ENTRY:
            return
        payload = body.encode()
        if len(payload) > self.MAX_ENTRY:
            return
        while len(self.entries) >= self.MAX_ENTRIES or self.bytes + len(payload) > self.MAX_BYTES:
            self.discard(next(iter(self.entries)))
        self.entries[endpoint] = (tag, payload)
        self.bytes += len(payload)


class GitHub:
    """Authenticated gh API transport with a fixed repository boundary."""

    retry_unavailable_reads = False

    @staticmethod
    def _endpoint(endpoint: str) -> str:
        if not endpoint.startswith(PREFIX + "/") or any(c in endpoint for c in "\n\r#"):
            raise GitHubError("FOREIGN_API_ENDPOINT")
        exact_compare = re.fullmatch(re.escape(PREFIX) + r"/compare/[a-f0-9]{40}\.\.\.[a-f0-9]{40}", endpoint)
        if (".." in endpoint and not exact_compare) or "://" in endpoint:
            raise GitHubError("INVALID_API_ENDPOINT")
        return endpoint

    @staticmethod
    def _response(output: str, successful: bool) -> Any:
        # gh --include puts the final HTTP status and headers before the JSON. Never
        # pass an error body, URL, arbitrary header or CLI diagnostic to release logs.
        headers, boundary, body = output.partition("\n\n")
        lines = headers.splitlines()
        status = re.fullmatch(r"HTTP/\d+(?:\.\d+)? ([1-5]\d{2})(?: [^\r\n]*)?", lines[0]) if lines else None
        if not status or not boundary:
            raise GitHubError("GITHUB_API_TRANSPORT_FAILED" if not successful else "GITHUB_API_RESPONSE_INVALID")
        code = int(status.group(1))
        if not successful or not 200 <= code < 300:
            check = f"GITHUB_API_HTTP_{code}" if not 200 <= code < 300 else "GITHUB_API_TRANSPORT_FAILED"
            # release_initiator.py must remain independently downloadable. Use its
            # same three numeric response-header bounds for this CLI transport.
            limits = {"x-ratelimit-remaining": 8, "x-ratelimit-reset": 10, "retry-after": 8}
            values = {}
            retry_header = 0
            for line in lines[1:]:
                name, _, value = line.partition(":")
                name = name.lower()
                retry_header += int(name == "retry-after")
                if name in limits and re.fullmatch(rf"[0-9]{{1,{limits[name]}}}", value.strip()):
                    values[name] = int(value)
            if code == 429 or (code == 403 and (values.get("x-ratelimit-remaining") == 0 or "retry-after" in values)):
                check += "_RATE_LIMIT"
            if code in (403, 429, 502, 503, 504) and values.get("x-ratelimit-remaining") == 0 and "x-ratelimit-reset" in values:
                check += "_RESET_" + str(values["x-ratelimit-reset"])
            if "retry-after" in values:
                check += "_RETRY_AFTER_" + str(values["retry-after"])
            delay = values.get("retry-after") if retry_header else 1
            recoverable = code in (502, 503, 504) and values.get("x-ratelimit-remaining") != 0 and retry_header <= 1 and delay in (0, 1, 2, 3)
            raise GitHubHTTPError(check, delay if recoverable else None)
        if len(body) > 16 * 1024 * 1024:
            raise GitHubError("API_RESPONSE_TOO_LARGE")
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            raise GitHubError("GITHUB_API_JSON_INVALID") from None

    def request(self, endpoint: str, method: str = "GET", data: dict | None = None) -> Any:
        command = ["gh", "api", self._endpoint(endpoint), "--hostname", "github.com", "--method", method, "--include"]
        if data is not None:
            command += ["--input", "-"]
        env = {**os.environ, "GH_DEBUG": "", "GH_PROMPT_DISABLED": "1"}
        cache = getattr(self, "conditional_reads", None)
        if cache is not None:
            cache = cache.select(env.get("GH_TOKEN") or env.get("GITHUB_TOKEN"))
        if method != "GET" or data is not None:
            cache = None
        retried = False
        while True:
            prior = cache.entries.get(endpoint) if cache is not None else None
            validator = ["--header", "If-None-Match: " + prior[0]] if prior else []
            try:
                result = subprocess.run(
                    command + validator, input=None if data is None else json.dumps(data),
                    capture_output=True, text=True, timeout=90, env=env,
                )
            except subprocess.TimeoutExpired:
                raise GitHubError("GITHUB_API_TIMEOUT") from None
            except (OSError, UnicodeError):
                raise GitHubError("GITHUB_API_TRANSPORT_FAILED") from None
            try:
                if cache is not None:
                    code, tag, body = cache.parts(result.stdout)
                    # gh can exit 1 for a genuine 304. GitHub may strengthen a weak tag on
                    # this response. Match the quoted opaque value (If-None-Match uses weak
                    # comparison), exact request and credential, and require an empty body.
                    if (prior and code == "304" and result.returncode in (0, 1) and body == ""
                            and tag.removeprefix("W/") == prior[0].removeprefix("W/")):
                        return json.loads(prior[1])
                    cache.discard(endpoint)
                value = self._response(result.stdout, result.returncode == 0)
                if cache is not None:
                    cache.remember(endpoint, code, tag, body)
                return value
            except GitHubHTTPError as error:
                if retried or method != "GET" or data is not None or not self.retry_unavailable_reads or error.retry_delay is None:
                    raise
                retried = True
                time.sleep(error.retry_delay)

    def pages(self, endpoint: str, key: str | None = None) -> list:
        values: list = []
        separator = "&" if "?" in endpoint else "?"
        for page in range(1, MAX_PAGES + 1):
            response = self.request(f"{endpoint}{separator}per_page=100&page={page}")
            rows = response.get(key) if key is not None and isinstance(response, dict) else response
            if not isinstance(rows, list):
                raise GitHubError("INVALID_API_COLLECTION")
            values.extend(rows)
            if len(rows) < 100:
                return values
        raise GitHubError("API_COLLECTION_TRUNCATED")

    def download(self, artifact_id: int, destination: Path) -> None:
        positive_int(artifact_id, "ARTIFACT_ID")
        command = ["gh", "api", f"{PREFIX}/actions/artifacts/{artifact_id}/zip"]
        def bounded_output() -> None:
            # GitHub-hosted Linux runner: stop an oversized response while it is
            # arriving, rather than trusting remote size metadata until EOF.
            resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_ARCHIVE, MAX_ARCHIVE))
        try:
            with destination.open("xb") as output:
                subprocess.run(command, stdout=output, stderr=subprocess.PIPE, check=True,
                               timeout=180, preexec_fn=bounded_output,
                               env={**os.environ, "GH_DEBUG": "", "GH_PROMPT_DISABLED": "1"})
            if destination.stat().st_size > MAX_ARCHIVE:
                raise GitHubError("ARTIFACT_TOO_LARGE")
        except (subprocess.SubprocessError, OSError):
            raise GitHubError("ARTIFACT_DOWNLOAD_FAILED") from None


def _same_repository(value: Any) -> bool:
    return isinstance(value, dict) and value.get("id") == REPOSITORY_ID and value.get("full_name") == REPOSITORY


def _valid_run(run: Any, source: str, workflow: str | None = None) -> bool:
    return (isinstance(run, dict) and _same_repository(run.get("repository"))
            and _same_repository(run.get("head_repository")) and run.get("head_sha") == source
            and (workflow is None or run.get("path") == workflow)
            and run.get("status") == "completed" and run.get("conclusion") == "success")


def _latest(runs: list) -> dict | None:
    if not runs:
        return None
    for run in runs:
        positive_int(run.get("id"), "RUN_ID")
        positive_int(run.get("run_attempt", 1), "RUN_ATTEMPT")
    return max(runs, key=lambda r: (r["id"], r.get("run_attempt", 1)))


def required_checks(ruleset: dict) -> list[dict]:
    checks = [check for rule in ruleset.get("rules", []) if rule.get("type") == "required_status_checks"
              for check in rule.get("parameters", {}).get("required_status_checks", [])]
    if not checks or any(c.get("context") not in CHECK_WORKFLOWS or c.get("integration_id") != 15368 for c in checks):
        raise GitHubError("INVALID_REQUIRED_CHECK_POLICY")
    return checks


def check_provenance(api: GitHub, check: dict, source: str) -> bool:
    """A same-named Actions check from a different workflow cannot satisfy policy.

    PR code remains untrusted even after checks pass. These checks establish
    source eligibility, never cloud authority. Trusted-main deployment serves
    the resulting data under a role-free identity and never runs PR scripts.
    """
    details = check.get("details_url", "")
    if not isinstance(details, str):
        return False
    match = re.fullmatch(r"https://github\.com/" + re.escape(REPOSITORY) + r"/actions/runs/([1-9][0-9]*)/job/([1-9][0-9]*)(?:\?pr=[1-9][0-9]*)?", details)
    if not match:
        return False
    run_id, job_id = map(int, match.groups())
    job = api.request(f"{PREFIX}/actions/jobs/{job_id}")
    if (job.get("id") != job_id or job.get("run_id") != run_id
            or job.get("name") != check.get("name") or job.get("head_sha") != source
            or job.get("status") != "completed" or job.get("conclusion") != "success"
            or job.get("check_run_url") != f"https://api.github.com/{PREFIX}/check-runs/{check.get('id')}"):
        return False
    parent = api.request(f"{PREFIX}/actions/runs/{run_id}")
    return (parent.get("event") in ("push", "pull_request", "workflow_dispatch")
            and _valid_run(parent, source, CHECK_WORKFLOWS.get(check.get("name"))))


def required_checks_pass(api: GitHub, source: str, policy: list[dict]) -> bool:
    checks = api.pages(f"{PREFIX}/commits/{source}/check-runs?filter=all", "check_runs")
    for requirement in policy:
        matching = [c for c in checks if c.get("name") == requirement["context"]
                    and c.get("app", {}).get("id") == requirement["integration_id"]
                    and c.get("head_sha") == source]
        if not matching:
            return False
        # A new failed/in-progress rerun must never be replaced by an old pass.
        current = max(matching, key=lambda c: positive_int(c.get("id"), "CHECK_ID"))
        if current.get("status") != "completed" or current.get("conclusion") != "success":
            return False
        if not check_provenance(api, current, source):
            return False
    return True


def check_source(api: GitHub, source: str, policy: list[dict], kind: str, pr: int | None) -> dict | bool:
    if not required_checks_pass(api, source, policy):
        return False
    try:
        proof = ci_evidence.verify_full_ci(api, source, kind, pr)
        resolved = proof.get("resolutionHeadSha")
        if resolved is not None and not required_checks_pass(api, resolved, policy):
            return False
        return proof
    except (ci_evidence.EvidenceError, OSError, KeyError, TypeError, ValueError):
        # No old branch-push or narrowed-main success can substitute a full receipt.
        return False


def _commit_parents(api: GitHub, source: str) -> list[str]:
    commit = api.request(f"{PREFIX}/git/commits/{source}")
    if not isinstance(commit, dict) or commit.get("sha") != source:
        raise GitHubError("INVALID_COMMIT_METADATA")
    parents = commit.get("parents")
    if not isinstance(parents, list) or not all(isinstance(parent, dict) for parent in parents):
        raise GitHubError("INVALID_COMMIT_PARENTS")
    return [sha(parent.get("sha")) for parent in parents]


def _dev_only_operation_path(path: str) -> bool:
    # These paths control DEV delivery or its evidence, not application/build
    # inputs. Unknown paths never acquire an operations exemption by suffix.
    return (path in DEV_ONLY_OPERATION_FILES
            or path.startswith(("scripts/ops/", "ops/release-initiation/"))
            or (path.startswith("docs/operations/") and path.endswith(".md"))
            or (path.startswith("tests/test_environment_") and path.endswith(".py"))
            or (path.startswith(".github/workflows/jems-dev-") and path.endswith(".yml")))


def _descends_from(api: GitHub, source: str, ancestor: str) -> bool:
    if source == ancestor:
        return True
    comparison = api.request(f"{PREFIX}/compare/{ancestor}...{source}")
    if not isinstance(comparison, dict) or comparison.get("status") not in ("ahead", "behind", "diverged"):
        raise GitHubError("STATIC_TEST_HOLD_ANCESTRY_UNVERIFIED")
    merge_base = comparison.get("merge_base_commit")
    if not isinstance(merge_base, dict):
        raise GitHubError("STATIC_TEST_HOLD_ANCESTRY_UNVERIFIED")
    ahead = comparison["status"] == "ahead"
    if ahead != (sha(merge_base.get("sha")) == ancestor):
        raise GitHubError("STATIC_TEST_HOLD_ANCESTRY_UNVERIFIED")
    return ahead


def _files(api: GitHub, source: str) -> dict:
    try:
        rows = ci_evidence.tree(api, ci_evidence.commit(api, source))
    except (ci_evidence.EvidenceError, KeyError, TypeError, AttributeError):
        raise GitHubError("STATIC_TEST_HOLD_TREE_UNVERIFIED") from None
    valid = (("040000", "tree"), ("100644", "blob"), ("100755", "blob"),
             ("120000", "blob"), ("160000", "commit"))
    if any(row[:2] not in valid for row in rows.values()):
        raise GitHubError("STATIC_TEST_HOLD_TREE_UNVERIFIED")
    return {path: row for path, row in rows.items() if row[1] != "tree"}


def _file_delta(before: dict, after: dict) -> dict:
    return {path: (before.get(path), after.get(path)) for path in before.keys() | after.keys()
            if before.get(path) != after.get(path)}


def _reviewed_file_delta(blobs: dict) -> dict:
    return {path: (("100644", "blob", old) if old is not None else None, ("100644", "blob", new))
            for path, (old, new) in blobs.items()}


def _application_delta(before: dict, after: dict) -> dict:
    return {path: change for path, change in _file_delta(before, after).items()
            if not _dev_only_operation_path(path)}


def _inherits_reviewed_preview(api: GitHub, source: str) -> bool:
    if not _descends_from(api, source, DEV_PREVIEW_HEAD):
        return False
    if _commit_parents(api, DEV_PREVIEW_HEAD) != [DEV_PREVIEW_BASE]:
        raise GitHubError("DEV_PREVIEW_HARNESS_ANCESTRY_UNVERIFIED")
    return True


def _offline_merge_attempt(api: GitHub, parents: list[str]) -> bool:
    return (len(parents) == 2 and parents[0] == DEV_OFFLINE_BASE
            and _commit_parents(api, parents[1]) == [DEV_OFFLINE_HEAD])


def _offline_application_changes(delta: dict) -> dict:
    owned = DEV_REPAIR_BLOBS.keys() | DEV_NATIVE_BLOBS.keys() | DEV_ARTWORK_BLOBS.keys()
    return {path: change for path, change in delta.items() if path in owned or not _dev_only_operation_path(path)}


def _reviewed_offline_history(api: GitHub, candidate: str, source: str, candidate_files: dict, current: dict) -> bool:
    """Verify the immutable #274 merge and its exact fixture transition through source."""
    expected = _reviewed_file_delta(DEV_OFFLINE_BLOBS)
    if candidate != DEV_OFFLINE_CANDIDATE or _offline_application_changes(_file_delta(candidate_files, current)) != expected:
        return False
    pr = _repair_pr(api, DEV_OFFLINE_PR, DEV_OFFLINE_BRANCH)
    merged, head = pr["merge_commit_sha"], pr["head"]["sha"]
    if (pr["base"]["sha"] != DEV_OFFLINE_BASE or _commit_parents(api, DEV_OFFLINE_HEAD) != [DEV_OFFLINE_BASE]
            or _commit_parents(api, head) != [DEV_OFFLINE_HEAD] or _commit_parents(api, merged) != [DEV_OFFLINE_BASE, head]
            or not _descends_from(api, DEV_OFFLINE_BASE, candidate) or not _descends_from(api, source, merged)):
        raise GitHubError("DEV_OFFLINE_HARNESS_ANCESTRY_UNVERIFIED")
    base, checkpoint, combined = (_files(api, item) for item in (DEV_OFFLINE_BASE, DEV_OFFLINE_HEAD, head))
    controls = _file_delta(checkpoint, combined)
    if (_offline_application_changes(_file_delta(candidate_files, base)) or _file_delta(base, checkpoint) != expected
            or not controls or _offline_application_changes(controls)
            or _files(api, merged) != combined or _offline_application_changes(_file_delta(combined, current))):
        raise GitHubError("DEV_OFFLINE_HARNESS_TREE_UNVERIFIED")
    if _repair_pr(api, DEV_OFFLINE_PR, DEV_OFFLINE_BRANCH) != pr:
        raise GitHubError("DEV_OFFLINE_HARNESS_SOURCE_CHANGED")
    return True


def reviewed_offline_operator(api: GitHub, candidate: str, source: str, candidate_files: dict, current: dict) -> bool:
    if not _reviewed_offline_history(api, candidate, source, candidate_files, current):
        return False
    if api.request(f"{PREFIX}/git/ref/heads/main").get("object", {}).get("sha") != source:
        raise GitHubError("DEV_OFFLINE_HARNESS_SOURCE_CHANGED")
    return True


def _repair_pr(api: GitHub, number: int = DEV_REPAIR_PR, head_ref: str = DEV_REPAIR_BRANCH) -> dict:
    pr = api.request(f"{PREFIX}/pulls/{positive_int(number, 'PR_NUMBER')}")
    if not isinstance(pr, dict) or pr.get("number") != number:
        raise GitHubError("DEV_REPAIR_PR_UNVERIFIED")
    for side, ref in (("base", "main"), ("head", head_ref)):
        branch = pr.get(side)
        if not isinstance(branch, dict) or branch.get("ref") != ref or not _same_repository(branch.get("repo")):
            raise GitHubError("DEV_REPAIR_PR_UNVERIFIED")
        sha(branch.get("sha"))
    if (pr.get("state") != "closed" or pr.get("merged") is not True
            or pr.get("draft") is not False):
        raise GitHubError("DEV_REPAIR_PR_UNVERIFIED")
    try:
        ci_evidence.timestamp(pr.get("merged_at"))
    except ci_evidence.EvidenceError:
        raise GitHubError("DEV_REPAIR_PR_UNVERIFIED") from None
    sha(pr.get("merge_commit_sha"))
    # REST includes current repository-wide activity in each side of a closed
    # PR. Unrelated pushes and issue activity do not change its release review.
    # Keep fresh reads and compare every other PR, repository and owner field.
    record = dict(pr)
    for side in ("base", "head"):
        branch = pr[side]
        repo = {key: value for key, value in branch["repo"].items()
                if key not in ("pushed_at", "open_issues", "open_issues_count")}
        record[side] = {**branch, "repo": repo}
    return record


def _reviewed_registry(api: GitHub, original_base: dict, original: dict, protected_base: dict,
                       preview: bool, area_ids: tuple = ("creation", "validation"), *, reopen: bool = False) -> str:
    # Compose the protected registry with the already reviewed evidence fields in
    # the app-only head. The ordinary docs checker also verifies their digests.
    try:
        before, app, protected = (ci_evidence.policy_json(api, tree, DOC_REGISTRY)[0]
                                  for tree in (original_base, original, protected_base))
        for area_id in area_ids:
            old_area, app_area, target_area = (
                [row for row in registry["areas"] if row["id"] == area_id]
                for registry in (before, app, protected))
            if len(old_area) != 1 or len(app_area) != 1 or len(target_area) != 1:
                raise ValueError
            if preview and area_id == "validation":
                if target_area[0] != {**old_area[0], **DEV_PREVIEW_VALIDATION}:
                    raise ValueError
                target_area[0].update(DEV_INTEGRATED_VALIDATION)
            else:
                if target_area != old_area:
                    raise ValueError
                for field in ("sourceDigest", "reviewedAt", "reviewOutcome", "reviewReason"):
                    target_area[0][field] = app_area[0][field]
                if reopen and area_id == "validation":
                    target_area[0].update(DEV_REOPEN_INTEGRATED_VALIDATION)
        data = (json.dumps(protected, ensure_ascii=False, indent=2) + "\n").encode()
        return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    except (ValueError, KeyError, TypeError, AttributeError):
        raise GitHubError("DEV_REPAIR_REGISTRY_UNVERIFIED") from None


def _app_commit_delta(before: dict, blobs: dict, registry: str) -> dict:
    expected = _reviewed_file_delta(blobs)
    old_registry = before.get(DOC_REGISTRY)
    if not old_registry or old_registry[:2] != ("100644", "blob"):
        raise GitHubError("DEV_REPAIR_REGISTRY_UNVERIFIED")
    expected[DOC_REGISTRY] = (old_registry, ("100644", "blob", registry))
    return expected


def _final_application_delta() -> dict:
    if DEV_REPAIR_BLOBS.keys() & DEV_NATIVE_BLOBS.keys():
        raise GitHubError("DEV_REPAIR_OVERLAP_UNVERIFIED")
    return _reviewed_file_delta({**DEV_REPAIR_BLOBS, **DEV_NATIVE_BLOBS})


def _verify_repair_merge(api: GitHub, pr: dict, held: dict) -> None:
    merged, base, head = pr["merge_commit_sha"], pr["base"]["sha"], pr["head"]["sha"]
    if (_commit_parents(api, merged) != [base, head] or _commit_parents(api, head) != [DEV_NATIVE_HEAD, base]
            or _commit_parents(api, DEV_NATIVE_HEAD) != [DEV_SCENE_SYNC]
            or _commit_parents(api, DEV_SCENE_SYNC) != [DEV_REPAIR_ORIGINAL_HEAD, DEV_NATIVE_BASE]
            or any(_commit_parents(api, child) != [parent]
                   for parent, child in pairwise((DEV_REPAIR_BASE, *DEV_REPAIR_CHECKPOINTS)))
            or base == DEV_NATIVE_BASE or not _descends_from(api, base, DEV_NATIVE_BASE)
            or not _descends_from(api, DEV_NATIVE_BASE, DEV_REPAIR_BASE)
            or not _descends_from(api, DEV_REPAIR_BASE, DEV_ONLY_MERGED_SOURCE)):
        raise GitHubError("DEV_REPAIR_PARENTS_UNVERIFIED")

    historical_base, original = _files(api, DEV_REPAIR_BASE), _files(api, DEV_REPAIR_ORIGINAL_HEAD)
    if _file_delta(historical_base, original) != _app_commit_delta(historical_base, DEV_REPAIR_BLOBS, DEV_REPAIR_REGISTRY):
        raise GitHubError("DEV_REPAIR_ORIGINAL_TREE_UNVERIFIED")
    preview_base = _files(api, DEV_NATIVE_BASE)
    if (not _inherits_reviewed_preview(api, DEV_NATIVE_BASE)
            or _application_delta(held, preview_base) != _reviewed_file_delta(DEV_PREVIEW_BLOBS)):
        raise GitHubError("DEV_REPAIR_MERGE_BASE_UNVERIFIED")
    scene_sync = _files(api, DEV_SCENE_SYNC)
    scene_registry = _reviewed_registry(api, historical_base, original, preview_base, True)
    if _file_delta(preview_base, scene_sync) != _app_commit_delta(preview_base, DEV_REPAIR_BLOBS, scene_registry):
        raise GitHubError("DEV_REPAIR_SCENE_SYNC_UNVERIFIED")
    native = _files(api, DEV_NATIVE_HEAD)
    if _file_delta(scene_sync, native) != _app_commit_delta(scene_sync, DEV_NATIVE_BLOBS, DEV_NATIVE_REGISTRY):
        raise GitHubError("DEV_REPAIR_NATIVE_TREE_UNVERIFIED")

    base_tree = _files(api, base)
    if _application_delta(preview_base, base_tree):
        raise GitHubError("DEV_REPAIR_MERGE_BASE_UNVERIFIED")
    try:
        if ci_evidence.commit(api, head)["tree"]["sha"] != ci_evidence.commit(api, merged)["tree"]["sha"]:
            raise GitHubError("DEV_REPAIR_MERGE_TREE_UNVERIFIED")
    except (ci_evidence.EvidenceError, KeyError, TypeError, AttributeError):
        raise GitHubError("DEV_REPAIR_MERGE_TREE_UNVERIFIED") from None
    registry = _reviewed_registry(api, preview_base, native, base_tree, False, DEV_NATIVE_AREAS)
    expected = _final_application_delta()
    expected[DOC_REGISTRY] = (base_tree.get(DOC_REGISTRY), ("100644", "blob", registry))
    result = _files(api, merged)
    if (_file_delta(base_tree, result) != expected
            or any(result.get(path) != ("100644", "blob", blob) for path, blob in DEV_NATIVE_WEBKIT.items())):
        raise GitHubError("DEV_REPAIR_MERGE_TREE_UNVERIFIED")
    after = _repair_pr(api)
    if (after["merge_commit_sha"], after["base"]["sha"], after["head"]["sha"]) != (merged, base, head):
        raise GitHubError("DEV_REPAIR_PR_CHANGED")


def _drawing_product_blobs() -> dict:
    # Delivery evidence is pinned in the original checkpoint but may be updated by
    # normal protected operations-only successors, just as it was for #271.
    return {path: change for path, change in DEV_DRAWING_BLOBS.items() if path != "DELIVERY-STATE.md"}


def _drawing_control_pr(api: GitHub, installed: str, head: str, *, reopen: bool = False) -> dict:
    branch = DEV_REOPEN_CONTROL_BRANCH if reopen else DEV_DRAWING_CONTROL_BRANCH
    base = DEV_REOPEN_BASE if reopen else DEV_DRAWING_BASE
    matches = [row for row in api.pages(f"{PREFIX}/commits/{installed}/pulls")
               if row.get("merge_commit_sha") == installed and row.get("head", {}).get("ref") == branch]
    if len(matches) != 1:
        raise GitHubError("DEV_DRAWING_PROTECTED_CONTROL_PR_UNVERIFIED")
    number = positive_int(matches[0].get("number"), "PR_NUMBER")
    pr = _repair_pr(api, number, branch)
    if pr["merge_commit_sha"] != installed or pr["base"]["sha"] != base or pr["head"]["sha"] != head:
        raise GitHubError("DEV_DRAWING_PROTECTED_CONTROL_PR_UNVERIFIED")
    return pr


def _verify_successor_merge(api: GitHub, pr: dict, drawing: bool = False) -> None:
    scope = "DEV_DRAWING" if drawing else "DEV_ARTWORK"
    if drawing:
        original_base, original_head = DEV_DRAWING_BASE, DEV_DRAWING_HEAD
        blobs, registry_blob, areas = DEV_DRAWING_BLOBS, DEV_DRAWING_REGISTRY, DEV_DRAWING_AREAS
        number, branch = DEV_DRAWING_PR, DEV_DRAWING_BRANCH
        checkpoint_parent = DEV_DRAWING_RECHECK_HEAD
    else:
        original_base, original_head = DEV_ARTWORK_BASE, DEV_ARTWORK_HEAD
        blobs, registry_blob, areas = DEV_ARTWORK_BLOBS, DEV_ARTWORK_REGISTRY, DEV_ARTWORK_AREAS
        number, branch = DEV_ARTWORK_PR, DEV_ARTWORK_BRANCH
        checkpoint_parent = original_base
    merged, base, head = pr["merge_commit_sha"], pr["base"]["sha"], pr["head"]["sha"]
    controls = _commit_parents(api, base)
    if (_commit_parents(api, merged) != [base, head] or _commit_parents(api, head) != [original_head, base]
            or _commit_parents(api, original_head) != [checkpoint_parent] or len(controls) != 2
            or controls[0] != original_base or not _descends_from(api, controls[1], original_base)):
        raise GitHubError(f"{scope}_PARENTS_UNVERIFIED")
    if ci_evidence.commit(api, controls[1])["tree"]["sha"] != ci_evidence.commit(api, base)["tree"]["sha"]:
        raise GitHubError(f"{scope}_PROTECTED_BASE_CHANGED")
    previous, checkpoint, protected = (_files(api, commit) for commit in (original_base, original_head, base))
    if _file_delta(previous, checkpoint) != _app_commit_delta(previous, blobs, registry_blob):
        raise GitHubError(f"{scope}_CHECKPOINT_CHANGED")
    owned = DEV_REPAIR_BLOBS.keys() | DEV_NATIVE_BLOBS.keys() | DEV_ARTWORK_BLOBS.keys()
    changes = _file_delta(previous, protected)
    if any(not _dev_only_operation_path(path) or path in owned for path in changes):
        raise GitHubError(f"{scope}_PROTECTED_BASE_CHANGED")
    if drawing:
        initial = _files(api, DEV_DRAWING_INITIAL_HEAD)
        recheck = _files(api, DEV_DRAWING_RECHECK_HEAD)
        # Both failed checkpoints remain individually authenticated history. Only
        # the final exact head may be synchronized onto the installed controls.
        final = {path: (registry_blob if path == DOC_REGISTRY else blobs[path][1])
                 for path in DEV_DRAWING_INITIAL_FIELDS.keys() | DEV_DRAWING_RECHECK_FIELDS.keys()}
        first_patch = {path: (old, DEV_DRAWING_RECHECK_FIELDS.get(path, final[path]))
                       for path, old in DEV_DRAWING_INITIAL_FIELDS.items()}
        last_patch = {path: (old, final[path]) for path, old in DEV_DRAWING_RECHECK_FIELDS.items()}
        if (_commit_parents(api, DEV_DRAWING_INITIAL_HEAD) != [original_base]
                or _commit_parents(api, checkpoint_parent) != [DEV_DRAWING_INITIAL_HEAD]
                or _file_delta(initial, recheck) != _reviewed_file_delta(first_patch)
                or _file_delta(recheck, checkpoint) != _reviewed_file_delta(last_patch)):
            raise GitHubError("DEV_DRAWING_CORRECTIVE_CHECKPOINT_CHANGED")
        control_pr = _drawing_control_pr(api, base, controls[1])
        ledger = "DELIVERY-STATE.md"
        if ledger in blobs and (protected.get(ledger) != checkpoint.get(ledger) or
                                 protected.get(ledger) != ("100644", "blob", blobs[ledger][1])):
            raise GitHubError("DEV_DRAWING_PROTECTED_LEDGER_CHANGED")
        if (not _reviewed_offline_history(api, DEV_OFFLINE_CANDIDATE, original_base,
                                          _files(api, DEV_OFFLINE_CANDIDATE), previous)
                or changes.keys() != DEV_DRAWING_CONTROL_PATHS
                or any(new is None or new[:2] != ("100644", "blob") or
                       (old is not None and old[:2] != ("100644", "blob")) for old, new in changes.values())):
            raise GitHubError("DEV_DRAWING_PROTECTED_BASE_CHANGED")
    registry = _reviewed_registry(api, previous, checkpoint, protected, False, areas)
    expected = _app_commit_delta(protected, _drawing_product_blobs() if drawing else blobs, registry)
    if (ci_evidence.commit(api, head)["tree"]["sha"] != ci_evidence.commit(api, merged)["tree"]["sha"]
            or _file_delta(protected, _files(api, merged)) != expected):
        raise GitHubError(f"{scope}_MERGE_TREE_UNVERIFIED")
    after = _repair_pr(api, number, branch)
    if (after["merge_commit_sha"], after["base"]["sha"], after["head"]["sha"]) != (merged, base, head):
        raise GitHubError(f"{scope}_PR_CHANGED")
    if drawing and _repair_pr(api, control_pr["number"], DEV_DRAWING_CONTROL_BRANCH) != control_pr:
        raise GitHubError("DEV_DRAWING_PROTECTED_CONTROL_PR_CHANGED")


def is_drawing_save_merge(api: GitHub, candidate: str) -> bool:
    """Identify the actual reviewed branch merge after full repaired-release qualification."""
    parents = _commit_parents(api, candidate)
    if len(parents) != 2 or _commit_parents(api, parents[1]) != [DEV_DRAWING_HEAD, parents[0]]:
        return False
    return _repair_pr(api, DEV_DRAWING_PR, DEV_DRAWING_BRANCH)["merge_commit_sha"] == candidate


def is_drawing_reopen_merge(api: GitHub, candidate: str) -> bool:
    parents = _commit_parents(api, candidate)
    if len(parents) != 2 or _commit_parents(api, parents[1]) != [DEV_REOPEN_HEAD, parents[0]]:
        return False
    pr = _repair_pr(api, DEV_REOPEN_PR, DEV_REOPEN_BRANCH)
    return pr["merge_commit_sha"] == candidate and parents == [pr["base"]["sha"], pr["head"]["sha"]]


def _reopen_product_blobs() -> dict:
    return {path: change for path, change in DEV_REOPEN_BLOBS.items() if path != "DELIVERY-STATE.md"}


def _reopen_controls(api: GitHub, installed: str, original: dict, protected: dict) -> dict:
    parents = _commit_parents(api, installed)
    if (_commit_parents(api, DEV_REOPEN_BASE) != [DEV_REOPEN_PREDECESSOR, DEV_REOPEN_DOCS_HEAD]
            or _commit_parents(api, DEV_REOPEN_DOCS_HEAD) != [DEV_REOPEN_PREDECESSOR]
            or any(ci_evidence.commit(api, sha)["tree"]["sha"] != DEV_REOPEN_BASE_TREE
                   for sha in (DEV_REOPEN_DOCS_HEAD, DEV_REOPEN_BASE))
            or len(parents) != 2 or parents[0] != DEV_REOPEN_BASE or not _descends_from(api, parents[1], DEV_REOPEN_BASE)
            or ci_evidence.commit(api, parents[1])["tree"]["sha"] != ci_evidence.commit(api, installed)["tree"]["sha"]):
        raise GitHubError("DEV_REOPEN_CONTROL_PARENTS_UNVERIFIED")
    control = _drawing_control_pr(api, installed, parents[1], reopen=True)
    changes = _file_delta(original, protected)
    ledger = "DELIVERY-STATE.md"
    if (changes.keys() != DEV_REOPEN_CONTROL_PATHS
            or changes[ledger] != _reviewed_file_delta({ledger: DEV_REOPEN_BLOBS[ledger]})[ledger]
            or any(new is None or new[:2] != ("100644", "blob")
                   or (old is not None and old[:2] != ("100644", "blob")) for old, new in changes.values())):
        raise GitHubError("DEV_REOPEN_CONTROL_FILES_UNVERIFIED")
    return control


def _verify_reopen_merge(api: GitHub, pr: dict) -> None:
    merged, installed, sync = pr["merge_commit_sha"], pr["base"]["sha"], pr["head"]["sha"]
    if (_commit_parents(api, merged) != [installed, sync] or _commit_parents(api, sync) != [DEV_REOPEN_HEAD, installed]
            or _commit_parents(api, DEV_REOPEN_HEAD) != [DEV_REOPEN_INITIAL_HEAD]
            or _commit_parents(api, DEV_REOPEN_INITIAL_HEAD) != [DEV_REOPEN_BASE]
            or ci_evidence.commit(api, DEV_REOPEN_INITIAL_HEAD)["tree"]["sha"] != DEV_REOPEN_INITIAL_TREE):
        raise GitHubError("DEV_REOPEN_PARENTS_UNVERIFIED")
    original, checkpoint, protected = (_files(api, commit) for commit in (DEV_REOPEN_BASE, DEV_REOPEN_HEAD, installed))
    if _file_delta(original, checkpoint) != _app_commit_delta(original, DEV_REOPEN_BLOBS, DEV_REOPEN_REGISTRY):
        raise GitHubError("DEV_REOPEN_CHECKPOINT_CHANGED")
    control = _reopen_controls(api, installed, original, protected)
    registry = _reviewed_registry(api, original, checkpoint, protected, False, DEV_REOPEN_AREAS, reopen=True)
    if (ci_evidence.commit(api, sync)["tree"]["sha"] != ci_evidence.commit(api, merged)["tree"]["sha"]
            or _file_delta(protected, _files(api, merged)) != _app_commit_delta(protected, _reopen_product_blobs(), registry)):
        raise GitHubError("DEV_REOPEN_MERGE_TREE_UNVERIFIED")
    if (_repair_pr(api, DEV_REOPEN_PR, DEV_REOPEN_BRANCH) != pr
            or _repair_pr(api, control["number"], DEV_REOPEN_CONTROL_BRANCH) != control):
        raise GitHubError("DEV_REOPEN_PR_CHANGED")


def reviewed_dev_repair(api: GitHub, candidate: str) -> bool:
    """Verify one of the explicitly reviewed, merged DEV applications before release CI."""
    previous = _repair_pr(api)
    if previous["merge_commit_sha"] == sha(candidate):
        _verify_repair_merge(api, previous, _files(api, DEV_ONLY_MERGED_SOURCE))
        return True
    if previous["merge_commit_sha"] != DEV_ARTWORK_BASE:
        return False
    artwork = _repair_pr(api, DEV_ARTWORK_PR, DEV_ARTWORK_BRANCH)
    drawing = artwork["merge_commit_sha"] != candidate
    if drawing and artwork["merge_commit_sha"] != DEV_OFFLINE_CANDIDATE:
        return False
    reopen = drawing and not is_drawing_save_merge(api, candidate)
    if reopen and not is_drawing_reopen_merge(api, candidate):
        return is_mobile_feedback_merge(api, candidate) and dev_feedback.verify_merge(SimpleNamespace(**globals()), api, candidate)
    _verify_repair_merge(api, previous, _files(api, DEV_ONLY_MERGED_SOURCE))
    _verify_successor_merge(api, artwork)
    if drawing:
        pr = _repair_pr(api, DEV_DRAWING_PR, DEV_DRAWING_BRANCH)
        if pr["merge_commit_sha"] != (DEV_REOPEN_PREDECESSOR if reopen else candidate):
            raise GitHubError("DEV_DRAWING_PR_CHANGED")
        _verify_successor_merge(api, pr, drawing=True)
    if reopen:
        record = _repair_pr(api, DEV_REOPEN_PR, DEV_REOPEN_BRANCH)
        if record["merge_commit_sha"] != candidate:
            raise GitHubError("DEV_REOPEN_PR_CHANGED")
        _verify_reopen_merge(api, record)
    return True


def is_mobile_feedback_merge(api: GitHub, candidate: str) -> bool:
    return dev_feedback.MODULE in _files(api, candidate) and dev_feedback.is_merge(SimpleNamespace(**globals()), api, candidate)


def _has_repair_parents(api: GitHub, source: str) -> bool:
    parents = _commit_parents(api, source)
    if len(parents) != 2:
        return False
    base, head = parents
    checkpoints = (*DEV_REPAIR_CHECKPOINTS, DEV_SCENE_SYNC, DEV_NATIVE_HEAD, DEV_ARTWORK_HEAD)
    if head in checkpoints:
        return True
    if base == DEV_ONLY_MERGED_SOURCE:
        return False
    synced = _commit_parents(api, head)
    return len(synced) == 2 and synced[0] in checkpoints and synced[1] == base


def _dev_only_followup(api: GitHub, source: str, parents: list[str] | None = None) -> bool:
    if source == DEV_ONLY_MERGED_SOURCE:
        return True
    if not _descends_from(api, source, DEV_ONLY_MERGED_SOURCE):
        return False
    held, current = _files(api, DEV_ONLY_MERGED_SOURCE), _files(api, source)
    feedback = dev_feedback.static_hold(SimpleNamespace(**globals()), api, source, parents, current)
    if feedback is not None:
        return feedback
    application = _application_delta(held, current)
    if not application:
        return True
    # Recognize the exact intended merge before PR metadata can lag or an unexpected
    # tree can enter the ordinary static TEST classification.
    save_heads = {DEV_DRAWING_INITIAL_HEAD, DEV_DRAWING_RECHECK_HEAD, DEV_DRAWING_HEAD}
    reopen_heads = {DEV_REOPEN_INITIAL_HEAD, DEV_REOPEN_HEAD}
    linked = set()
    if parents and len(parents) == 2:
        base, head = parents
        linked.add(head)
        if base != DEV_ONLY_MERGED_SOURCE and head not in save_heads | reopen_heads:
            linked.update(_commit_parents(api, head))
        if base == DEV_REOPEN_BASE and not linked & reopen_heads:
            ledger = "DELIVERY-STATE.md"
            if (current.get(ledger) == ("100644", "blob", DEV_REOPEN_BLOBS[ledger][1])
                    or "scripts/ops/test_dev_reopen_qualification.py" in current):
                control = _reopen_controls(api, source, _files(api, base), current)
                if (not reviewed_dev_repair(api, DEV_REOPEN_PREDECESSOR)
                        or _repair_pr(api, control["number"], DEV_REOPEN_CONTROL_BRANCH) != control):
                    raise GitHubError("DEV_REOPEN_CONTROL_PR_CHANGED")
                return True
    for heads, base, blobs, number, branch in (
            (reopen_heads, DEV_REOPEN_BASE, _reopen_product_blobs(), DEV_REOPEN_PR, DEV_REOPEN_BRANCH),
            (save_heads, DEV_DRAWING_BASE, _drawing_product_blobs(), DEV_DRAWING_PR, DEV_DRAWING_BRANCH)):
        attempted = bool(linked & heads)
        if not attempted:
            if not blobs or any(current.get(path) != ("100644", "blob", after) for path, (_, after) in blobs.items()):
                continue
            if _offline_application_changes(_file_delta(_files(api, base), current)) != _reviewed_file_delta(blobs):
                continue
        pr = _repair_pr(api, number, branch)
        merged = pr["merge_commit_sha"]
        if ((attempted and merged != source) or not reviewed_dev_repair(api, merged)
                or not _descends_from(api, source, merged)
                or _offline_application_changes(_file_delta(_files(api, merged), current))
                or _repair_pr(api, number, branch) != pr):
            raise GitHubError("DEV_DRAWING_RELEASE_UNVERIFIED")
        return True
    expected_offline = _reviewed_file_delta(DEV_OFFLINE_BLOBS)
    attempt = parents is not None and _offline_merge_attempt(api, parents)
    if attempt or expected_offline.items() <= application.items():
        candidate_files = _files(api, DEV_OFFLINE_CANDIDATE)
        # A malformed or not-yet-visible #274 protected merge must stop before TEST.
        # A later, genuinely different application still uses ordinary classification.
        if attempt or _offline_application_changes(_file_delta(candidate_files, current)) == expected_offline:
            if (not reviewed_dev_repair(api, DEV_OFFLINE_CANDIDATE)
                    or not reviewed_offline_operator(api, DEV_OFFLINE_CANDIDATE, source, candidate_files, current)):
                raise GitHubError("DEV_OFFLINE_HARNESS_UNVERIFIED")
            return True
    final = {path: change for path, change in _final_application_delta().items() if not _dev_only_operation_path(path)}
    preview_delta = _reviewed_file_delta(DEV_PREVIEW_BLOBS)
    if preview_delta.items() <= application.items():
        other = {path: change for path, change in application.items() if path not in preview_delta}
        if _inherits_reviewed_preview(api, source):
            application = other
        elif not other or other in (_reviewed_file_delta(DEV_REPAIR_BLOBS), final):
            raise GitHubError("DEV_PREVIEW_HARNESS_ANCESTRY_UNVERIFIED")
    if not application:
        return True
    if application == _reviewed_file_delta(DEV_REPAIR_BLOBS):
        # The previous failing scene-only version stays outside TEST; it cannot qualify for release.
        return True
    artwork = _reviewed_file_delta(DEV_ARTWORK_BLOBS)
    if artwork.keys() & application.keys():
        previous = _files(api, DEV_ARTWORK_BASE)
        reviewed = {p: change for p, change in artwork.items() if not _dev_only_operation_path(p)}
        if _application_delta(previous, current) == reviewed:
            if not _descends_from(api, source, DEV_ARTWORK_BASE):
                raise GitHubError("DEV_ARTWORK_DESCENT_UNVERIFIED")
            record = _repair_pr(api, DEV_ARTWORK_PR, DEV_ARTWORK_BRANCH)
            merged = record["merge_commit_sha"]
            if not reviewed_dev_repair(api, merged) or not _descends_from(api, source, merged):
                raise GitHubError("DEV_ARTWORK_DESCENT_UNVERIFIED")
            return True
    if application != final:
        # A sync of the exact app branch onto the installed operations base
        # must never send unexpected sources to TEST, even before PR readback.
        parents = _commit_parents(api, source)
        if (len(parents) == 2 and parents[0] == DEV_PREVIEW_BASE
                and _inherits_reviewed_preview(api, parents[1])):
            raise GitHubError("DEV_PREVIEW_HARNESS_TREE_UNVERIFIED")
        if _has_repair_parents(api, source):
            raise GitHubError("DEV_REPAIR_MERGE_TREE_UNVERIFIED")
        if application.keys() == DEV_REPAIR_BLOBS.keys():
            return any(application == _application_delta(held, _files(api, checkpoint))
                       for checkpoint in DEV_REPAIR_CHECKPOINTS[:-1])
        return False
    # Exact repair bytes are never routed to TEST during a GitHub metadata lag.
    pr = _repair_pr(api)
    _verify_repair_merge(api, pr, held)
    if not _descends_from(api, source, pr["merge_commit_sha"]):
        raise GitHubError("DEV_REPAIR_DESCENT_UNVERIFIED")
    return True


def _current_target(api: GitHub, source: str) -> tuple[str, int | None]:
    main = api.request(f"{PREFIX}/git/ref/heads/main")
    if main.get("object", {}).get("sha") == source:
        parents = _commit_parents(api, source)
        if len(parents) == 2 and parents[0] == DEV_ONLY_MAIN_PARENT:
            if _commit_parents(api, parents[1]) == [DEV_ONLY_REVIEWED_HEAD]:
                raise StaticTestHeld("STATIC_TEST_HELD_FOR_DEV_ONLY_MERGE")
        if _dev_only_followup(api, source, parents):
            raise StaticTestHeld("STATIC_TEST_HELD_FOR_DEV_ONLY_MERGE")
        return "test", None
    candidates = api.pages(f"{PREFIX}/commits/{source}/pulls")
    current = [p for p in candidates if p.get("state") == "open"
               and p.get("head", {}).get("sha") == source
               and _same_repository(p.get("head", {}).get("repo"))
               and _same_repository(p.get("base", {}).get("repo"))
               and p.get("base", {}).get("ref") == "main"]
    if len(current) != 1:
        raise GitHubError("NO_UNIQUE_CURRENT_PR")
    return "dev", positive_int(current[0].get("number"), "PR_NUMBER")


def current_target(api: GitHub, candidate: dict) -> bool:
    """Call immediately before cloud mutation and again before success reporting."""
    try:
        return _current_target(api, sha(candidate.get("sourceSha"))) == (candidate.get("environment"), candidate.get("prNumber"))
    except GitHubError:
        return False


def _artifact(api: GitHub, run: dict, source: str) -> dict:
    artifacts = api.pages(f"{PREFIX}/actions/runs/{run['id']}/artifacts", "artifacts")
    matching = [a for a in artifacts if a.get("name") == "jems-site-bundle"]
    if not matching:
        raise GitHubError("NO_DEPLOYABLE_BUNDLE")
    if len(matching) != 1:
        raise GitHubError("NO_UNIQUE_BUNDLE_ARTIFACT")
    artifact = matching[0]
    positive_int(artifact.get("id"), "ARTIFACT_ID")
    size = positive_int(artifact.get("size_in_bytes"), "ARTIFACT_SIZE")
    metadata = artifact.get("workflow_run", {})
    if (artifact.get("expired") is not False or size > MAX_ARCHIVE
            or metadata.get("id") != run["id"] or metadata.get("head_sha") != source
            or metadata.get("head_repository_id") != REPOSITORY_ID
            or metadata.get("repository_id") != REPOSITORY_ID):
        raise GitHubError("ARTIFACT_PROVENANCE_MISMATCH")
    digest = artifact.get("digest")
    if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise GitHubError("MISSING_ARTIFACT_DIGEST")
    return artifact


def extract_artifact(archive: Path, destination: Path, expected_digest: str) -> str:
    if archive.stat().st_size > MAX_ARCHIVE:
        raise GitHubError("ARTIFACT_TOO_LARGE")
    with archive.open("rb") as file:
        actual_digest = "sha256:" + hashlib.file_digest(file, "sha256").hexdigest()
    if expected_digest != actual_digest:
        raise GitHubError("ARTIFACT_DIGEST_MISMATCH")
    try:
        with zipfile.ZipFile(archive) as payload:
            entries = payload.infolist()
            if len(entries) != 1 or entries[0].filename != "bundle.tgz" or entries[0].is_dir():
                raise GitHubError("INVALID_ARTIFACT_ENVELOPE")
            entry = entries[0]
            if entry.file_size <= 0 or entry.file_size > MAX_ARCHIVE or (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise GitHubError("INVALID_ARTIFACT_ENTRY")
            if destination.exists():
                raise GitHubError("ARTIFACT_DESTINATION_EXISTS")
            digest = hashlib.sha256()
            total = 0
            with payload.open(entry) as src, destination.open("xb") as out:
                while chunk := src.read(1024 * 1024):
                    total += len(chunk)
                    if total > MAX_ARCHIVE:
                        raise GitHubError("ARTIFACT_TOO_LARGE")
                    digest.update(chunk)
                    out.write(chunk)
            if total != entry.file_size:
                raise GitHubError("ARTIFACT_SIZE_MISMATCH")
            return digest.hexdigest()
    except (zipfile.BadZipFile, RuntimeError, OSError):
        raise GitHubError("INVALID_ARTIFACT_ARCHIVE") from None


def choose_candidate(api: GitHub, run_id: int, policy: list[dict], download_dir: Path | None = None) -> dict:
    """Return a fail-closed candidate; downloads happen only after eligibility."""
    positive_int(run_id, "RUN_ID")
    trigger = api.request(f"{PREFIX}/actions/runs/{run_id}")
    source = sha(trigger.get("head_sha"))
    if trigger.get("path") not in TRIGGER_WORKFLOWS or not _valid_run(trigger, source):
        return {"eligible": False, "reason": "UNTRUSTED_OR_UNSUCCESSFUL_TRIGGER"}
    try:
        environment, pr = _current_target(api, source)
    except StaticTestHeld as held:
        return {"eligible": False, "reason": str(held)}
    except GitHubError:
        return {"eligible": False, "reason": "SOURCE_NO_LONGER_CURRENT"}
    ci_proof = check_source(api, source, policy, environment, pr)
    if not ci_proof:
        return {"eligible": False, "reason": "REQUIRED_CHECKS_PENDING_OR_FAILED"}
    event = "push" if environment == "test" else "pull_request"
    runs = api.pages(f"{PREFIX}/actions/workflows/jems-preview-build.yml/runs?head_sha={source}&event={event}", "workflow_runs")
    current = _latest(runs)
    if current is None or current.get("event") != event or not _valid_run(current, source, BUNDLE_WORKFLOW):
        return {"eligible": False, "reason": "BUNDLE_PENDING_OR_FAILED"}
    if environment == "test" and current.get("head_branch") != "main":
        raise GitHubError("TEST_BUNDLE_NOT_MAIN")
    if environment == "dev" and not any(p.get("number") == pr and p.get("head", {}).get("sha") == source for p in current.get("pull_requests", [])):
        raise GitHubError("BUNDLE_PR_MISMATCH")
    try:
        artifact = _artifact(api, current, source)
    except GitHubError as error:
        if str(error) == "NO_DEPLOYABLE_BUNDLE":
            return {"eligible": False, "reason": "NO_DEPLOYABLE_BUNDLE"}
        raise
    candidate = {"eligible": True, "environment": environment, "prNumber": pr,
                 "sourceSha": source, "runId": current["id"], "artifactId": artifact["id"],
                 "artifactDigest": artifact["digest"], "ciEvidence": ci_proof}
    if download_dir is not None:
        download_dir.mkdir(parents=True, exist_ok=True)
        archive = download_dir / f"artifact-{artifact['id']}.zip"
        bundle = download_dir / "bundle.tgz"
        api.download(artifact["id"], archive)
        candidate["bundleSha256"] = extract_artifact(archive, bundle, artifact["digest"])
        candidate["bundlePath"] = str(bundle.resolve())
        archive.unlink()
        # Re-read immutable artifact metadata; deletion/replacement/expiry is not ignored.
        refreshed = _artifact(api, current, source)
        if refreshed["id"] != artifact["id"] or refreshed["digest"] != artifact["digest"]:
            raise GitHubError("ARTIFACT_CHANGED_DURING_DOWNLOAD")
    if not current_target(api, candidate):
        return {"eligible": False, "reason": "SOURCE_CHANGED_DURING_VALIDATION"}
    return candidate


def _safe_url(value: Any) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"https://jems-(?:dev-pr-[1-9][0-9]*|test)-[a-z0-9-]+\.(?:[a-z0-9-]+\.)?run\.app/?", value):
        raise GitHubError("INVALID_NONPRODUCTION_URL")
    return value.rstrip("/")


def validate_receipt(receipt: dict) -> dict:
    source = sha(receipt.get("sourceSha"))
    environment = receipt.get("environment")
    pr = receipt.get("prNumber", receipt.get("pr"))
    if environment == "dev":
        positive_int(pr, "PR_NUMBER")
    elif environment != "test" or pr is not None:
        raise GitHubError("INVALID_ENVIRONMENT_RECEIPT")
    if receipt.get("status") != "deployed":
        raise GitHubError("UNVERIFIED_DEPLOYMENT_RECEIPT")
    digest = receipt.get("bundleSha256")
    if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
        raise GitHubError("INVALID_BUNDLE_DIGEST")
    url = _safe_url(receipt.get("url"))
    expected_name = f"jems-dev-pr-{pr}" if pr is not None else "jems-test"
    if receipt.get("service") != expected_name or not url.startswith(f"https://{expected_name}-"):
        raise GitHubError("DEPLOYMENT_SERVICE_MISMATCH")
    return {"environment": environment, "prNumber": pr, "sourceSha": source, "url": url,
            "service": expected_name, "bundleSha256": digest, "status": "deployed"}


def report(api: GitHub, receipt: dict) -> dict:
    """Only the trusted deployment job may supply a successful cloud receipt."""
    data = validate_receipt(receipt)
    if not current_target(api, data):
        raise GitHubError("SOURCE_CHANGED_BEFORE_REPORTING")
    environment_name = f"dev-pr-{data['prNumber']}" if data["environment"] == "dev" else "test"
    deployment = api.request(f"{PREFIX}/deployments", "POST", {
        "ref": data["sourceSha"], "auto_merge": False, "required_contexts": [],
        "environment": environment_name, "transient_environment": data["environment"] == "dev",
        "production_environment": False, "description": "Private Jems nonproduction fixture website",
        "payload": {"jemsEnvironmentVersion": 1, "bundleSha256": data["bundleSha256"], "service": data["service"]},
    })
    deployment_id = positive_int(deployment.get("id"), "DEPLOYMENT_ID")
    api.request(f"{PREFIX}/deployments/{deployment_id}/statuses", "POST", {
        "state": "success", "environment_url": data["url"], "auto_inactive": True,
        "description": "Fixture site deployed; owner review and complete TEST acceptance remain pending",
    })
    if data["prNumber"] is not None:
        body = (f"{COMMENT_MARKER}\n### DEV preview available\n\n"
                f"[Open private preview]({data['url']}) · Source `{data['sourceSha']}`\n\n"
                "Deterministic disconnected site. Check the affected journeys and screenshots listed in this PR. "
                "Owner visual acceptance is pending; this is not production deployment or live-AI acceptance.\n")
        comments = api.pages(f"{PREFIX}/issues/{data['prNumber']}/comments")
        owned = [c for c in comments if c.get("user", {}).get("login") == "github-actions[bot]"
                 and c.get("body", "").startswith(COMMENT_MARKER)]
        if len(owned) > 1:
            raise GitHubError("DUPLICATE_PREVIEW_COMMENTS")
        if owned:
            api.request(f"{PREFIX}/issues/comments/{positive_int(owned[0].get('id'), 'COMMENT_ID')}", "PATCH", {"body": body})
        else:
            api.request(f"{PREFIX}/issues/{data['prNumber']}/comments", "POST", {"body": body})
    return {**data, "deploymentId": deployment_id, "ownerReview": "pending", "production": "not_deployed"}


def inventory(api: GitHub) -> dict:
    deployments = api.pages(f"{PREFIX}/deployments")
    seen: set[str] = set()
    entries: list[dict] = []
    for deployment in sorted(deployments, key=lambda d: positive_int(d.get("id"), "DEPLOYMENT_ID"), reverse=True):
        name = deployment.get("environment", "")
        if not isinstance(name, str) or not re.fullmatch(r"dev-pr-[1-9][0-9]*|test", name) or name in seen:
            continue
        payload = deployment.get("payload", {})
        expected_service = "jems-test" if name == "test" else "jems-" + name
        if (not isinstance(payload, dict) or payload.get("jemsEnvironmentVersion") != 1
                or payload.get("service") != expected_service or deployment.get("production_environment") is not False):
            continue
        seen.add(name)
        statuses = api.pages(f"{PREFIX}/deployments/{deployment['id']}/statuses")
        status = max(statuses, key=lambda s: positive_int(s.get("id"), "STATUS_ID")) if statuses else {}
        row = {"environment": name, "sourceSha": sha(deployment.get("sha")),
               "state": status.get("state", "unknown"), "deploymentId": deployment["id"]}
        if row["state"] == "success":
            row["url"] = _safe_url(status.get("environment_url"))
        entries.append(row)
    return {"version": 1, "environments": entries, "production": {"status": "not_observed"}}


def retire(api: GitHub, receipt: dict) -> dict:
    """Retire GitHub links only after cloud.py proved each DEV service absent."""
    if receipt.get("status") != "cleanup_verified" or not isinstance(receipt.get("deleted"), list):
        raise GitHubError("UNVERIFIED_CLEANUP_RECEIPT")
    deleted = receipt["deleted"]
    if len(deleted) > 100:
        raise GitHubError("CLEANUP_RECEIPT_TOO_LARGE")
    seen: set[int] = set()
    for row in deleted:
        if not isinstance(row, dict):
            raise GitHubError("INVALID_CLEANUP_ENTRY")
        pr = positive_int(row.get("pr"), "PR_NUMBER")
        if row.get("service") != f"jems-dev-pr-{pr}" or row.get("reason") not in ("closed", "expired") or pr in seen:
            raise GitHubError("INVALID_CLEANUP_ENTRY")
        seen.add(pr)
    deployments = api.pages(f"{PREFIX}/deployments") if deleted else []
    retired: list[int] = []
    for row in deleted:
        for deployment in deployments:
            payload = deployment.get("payload", {})
            if (deployment.get("environment") == f"dev-pr-{row['pr']}"
                    and deployment.get("production_environment") is False
                    and isinstance(payload, dict) and payload.get("jemsEnvironmentVersion") == 1
                    and payload.get("service") == row["service"]):
                identifier = positive_int(deployment.get("id"), "DEPLOYMENT_ID")
                api.request(f"{PREFIX}/deployments/{identifier}/statuses", "POST", {
                    "state": "inactive", "description": f"DEV preview removed: {row['reason']}; cloud absence verified",
                    "auto_inactive": False,
                })
                retired.append(identifier)
        comments = api.pages(f"{PREFIX}/issues/{row['pr']}/comments")
        owned = [c for c in comments if c.get("user", {}).get("login") == "github-actions[bot]"
                 and c.get("body", "").startswith(COMMENT_MARKER)]
        if len(owned) > 1:
            raise GitHubError("DUPLICATE_PREVIEW_COMMENTS")
        if owned:
            api.request(f"{PREFIX}/issues/comments/{positive_int(owned[0].get('id'), 'COMMENT_ID')}", "PATCH", {
                "body": f"{COMMENT_MARKER}\n### DEV preview removed\n\nThe temporary site was removed because its PR is {row['reason']}. No production deployment is implied.\n",
            })
    return {"status": "retired", "deploymentIds": retired}


def directory(api: GitHub, issue_number: int) -> dict:
    positive_int(issue_number, "DIRECTORY_ISSUE")
    issue = api.request(f"{PREFIX}/issues/{issue_number}")
    if "pull_request" in issue or not issue.get("body", "").startswith(DIRECTORY_MARKER):
        raise GitHubError("DIRECTORY_ISSUE_NOT_OPTED_IN")
    data = inventory(api)
    lines = [DIRECTORY_MARKER, "# Jems environment directory", "", "Private sites require their nonproduction IAP sign-in.", "",
             "| Environment | Available website | Status |", "| --- | --- | --- |"]
    for row in data["environments"]:
        link = f"[Open]({row['url']})" if row.get("url") else "Unavailable"
        state = "Awaiting owner review (fixture site)" if row["state"] == "success" else row["state"]
        if not isinstance(state, str) or not re.fullmatch(r"[A-Za-z ()-]+", state):
            state = "Unknown"
        lines.append(f"| {row['environment']} | {link} | {state} |")
    if not data["environments"]:
        lines.append("| DEV / TEST | Not deployed | Setup pending |")
    lines += ["", "[Production website](https://jzwyrzyk.github.io/family-game-factory/) — production release status is not inferred from merges or nonproduction deployments.",
              "[Current release evidence](https://github.com/jzwyrzyk/family-game-factory/blob/main/DELIVERY-STATE.md)",
              "", "Complete TEST journeys, live-provider acceptance and exact-release production approval are separate gates."]
    api.request(f"{PREFIX}/issues/{issue_number}", "PATCH", {"body": "\n".join(lines) + "\n"})
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    candidate = commands.add_parser("choose-candidate")
    candidate.add_argument("--run-id", type=int, required=True)
    candidate.add_argument("--out", type=Path, required=True)
    candidate.add_argument("--download-dir", type=Path)
    candidate.add_argument("--ruleset", type=Path, default=Path("ops/github-main-ruleset.json"))
    verify = commands.add_parser("check-current")
    verify.add_argument("--candidate", type=Path, required=True)
    listing = commands.add_parser("inventory")
    listing.add_argument("--out", type=Path, required=True)
    reporting = commands.add_parser("report")
    reporting.add_argument("--receipt", type=Path, required=True)
    reporting.add_argument("--directory-issue", type=int)
    retiring = commands.add_parser("retire")
    retiring.add_argument("--receipt", type=Path, required=True)
    retiring.add_argument("--directory-issue", type=int)
    refresh = commands.add_parser("directory")
    refresh.add_argument("--directory-issue", type=int, required=True)
    args = parser.parse_args()
    api = GitHub()
    try:
        if args.command == "choose-candidate":
            result = choose_candidate(api, args.run_id, required_checks(json.loads(args.ruleset.read_text())), args.download_dir)
        elif args.command == "check-current":
            if not current_target(api, json.loads(args.candidate.read_text())):
                raise GitHubError("SOURCE_NO_LONGER_CURRENT")
            result = {"current": True}
        elif args.command == "inventory":
            result = inventory(api)
        elif args.command == "directory":
            result = directory(api, args.directory_issue)
        elif args.command == "retire":
            result = retire(api, json.loads(args.receipt.read_text()))
            if args.directory_issue:
                directory(api, args.directory_issue)
        else:
            result = report(api, json.loads(args.receipt.read_text()))
            if args.directory_issue:
                directory(api, args.directory_issue)
        if hasattr(args, "out"):
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result))
        return 0
    except (GitHubError, OSError, json.JSONDecodeError) as error:
        print(json.dumps({"error": str(error) if isinstance(error, GitHubError) else "INVALID_LOCAL_INPUT", "eligible": False}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
