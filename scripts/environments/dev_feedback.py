"""Exact PR #281 admission and TEST hold; never a general application allowlist."""
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from collections.abc import Callable
import base64
import hashlib
import json
import re


PR = 281
BRANCH = "fix/clearer-practice-and-drawing"
BASE = "e28ea125d4abfa51941d6551628f0e05c32eef47"
BASE_TREE = "1c140f9ee5e646d5d92e446acc1234d5375555fc"
BASE_PR = 285
BASE_BRANCH = "ops/dev-mobile-feedback-qualification"
BASE_PARENT = "d391a0abd103158c9b54d834eea595dfa99039e7"
BASE_HEAD = "1bd2afd75ce53e2d0753b2b7b63a8c7a7e294e22"
CHECKPOINT_PARENT = "596d9fc67073e72b5e2173b2f74fc41a8e97b609"
HEAD = "d770665eb6d86b307324e4f4be89ba79c9818658"
HEAD_TREE = "32f2576f4101d0a9abd657e903b319511e55c18f"
PREVIOUS = "df96ff7c28aa23c39c3436b63ab71fe23daf0325"
CONTROL_BRANCH = "ops/dev-feedback-qualification-successor"
MODULE = "scripts/environments/dev_feedback.py"
REGISTRY = "docs/context/registry.json"
LEDGER = "DELIVERY-STATE.md"
CARRIED_DOCUMENTS = frozenset({
    LEDGER,
    "docs/decisions/2026-12-01-practice-choice-and-minimal-tools.md",
    "docs/decisions/2026-12-01-dev-early-learning-preview.md",
})
REVIEW_FIELDS = ("sourceDigest", "reviewedAt", "reviewOutcome", "reviewReason")
COMBINED_REVIEWS = ("validation", "delivery")
CONTROL_HISTORY_LIMIT = 32
CONTROL_PATHS = frozenset({
    MODULE, REGISTRY, LEDGER, "scripts/ops/test_dev_feedback_qualification.py",
    "docs/operations/DEV-RUNTIME-UPDATES.md", "docs/evidence/README.md",
})


def require(g, condition, reason):
    if not condition:
        raise g.GitHubError("DEV_FEEDBACK_" + reason)


def review_projection(g, registry, areas=COMBINED_REVIEWS):
    """Only current evidence fields may be recomputed for the two combined inputs."""
    result = deepcopy(registry)
    require(g, isinstance(result, dict) and isinstance(result.get("areas"), list), "REGISTRY_UNVERIFIED")
    for area_id in areas:
        rows = [row for row in result["areas"] if isinstance(row, dict) and row.get("id") == area_id]
        require(g, len(rows) == 1, "REGISTRY_UNVERIFIED")
        row = rows[0]
        require(g, isinstance(row.get("sourceDigest"), str) and bool(re.fullmatch(r"[a-f0-9]{64}", row["sourceDigest"]))
                and row.get("reviewOutcome") in ("updated", "unchanged")
                and isinstance(row.get("reviewReason"), str) and 0 < len(row["reviewReason"].strip()) <= 4096,
                "REVIEW_FIELDS_INVALID")
        try:
            g.ci_evidence.timestamp(row.get("reviewedAt"))
        except g.ci_evidence.EvidenceError:
            raise g.GitHubError("DEV_FEEDBACK_REVIEW_FIELDS_INVALID") from None
        for field in REVIEW_FIELDS:
            row.pop(field)
    return result


def registry_matches(g, api, reference, current, areas=COMBINED_REVIEWS):
    try:
        before, after = (g.ci_evidence.policy_json(api, tree, REGISTRY)[0] for tree in (reference, current))
        # Canonical JSON also preserves scalar types: True must never equal policy version 1.
        normalized = [json.dumps(review_projection(g, value, areas), sort_keys=True, separators=(",", ":"))
                      for value in (before, after)]
        require(g, normalized[0] == normalized[1], "REGISTRY_UNVERIFIED")
    except (g.ci_evidence.EvidenceError, ValueError, KeyError, TypeError):
        raise g.GitHubError("DEV_FEEDBACK_REGISTRY_UNVERIFIED") from None


def reviewed_base(g, api):
    """Retain the exact installed #285 hold while corrected app qualification is pending."""
    pr = g._repair_pr(api, BASE_PR, BASE_BRANCH)
    require(g, pr["merge_commit_sha"] == BASE and pr["base"]["sha"] == BASE_PARENT
            and pr["head"]["sha"] == BASE_HEAD
            and g._commit_parents(api, BASE) == [BASE_PARENT, BASE_HEAD]
            and g._commit_parents(api, BASE_HEAD) == [BASE_PARENT]
            and g.ci_evidence.commit(api, BASE)["tree"]["sha"] == BASE_TREE
            and g.ci_evidence.commit(api, BASE_HEAD)["tree"]["sha"] == BASE_TREE,
            "INSTALLED_BASE_UNVERIFIED")
    require(g, g._repair_pr(api, BASE_PR, BASE_BRANCH) == pr, "INSTALLED_BASE_CHANGED")


def checkpoint(g, api):
    require(g, bool(g.SHA.fullmatch(HEAD)) and bool(g.SHA.fullmatch(HEAD_TREE)), "CHECKPOINT_NOT_FROZEN")
    reviewed_base(g, api)
    require(g, g.ci_evidence.commit(api, HEAD)["tree"]["sha"] == HEAD_TREE
            and g._commit_parents(api, HEAD) == [CHECKPOINT_PARENT]
            and g._descends_from(api, HEAD, BASE), "CHECKPOINT_CHANGED")
    before, application = (g._files(api, sha) for sha in (BASE, HEAD))
    changes = g._file_delta(before, application)
    require(g, changes and not (changes.keys() & (CONTROL_PATHS - {REGISTRY} - CARRIED_DOCUMENTS)), "CONTROL_APPLICATION_OVERLAP")
    require(g, all(application.get(path, ())[:2] == ("100644", "blob") for path in CARRIED_DOCUMENTS),
            "CARRIED_DOCUMENT_CHANGED")
    return before, application


def control(g, api, installed, before=None, application=None):
    if before is None or application is None:
        before, application = checkpoint(g, api)
    parents = g._commit_parents(api, installed)
    require(g, len(parents) == 2 and parents[0] == BASE
            and g._commit_parents(api, parents[1]) == [BASE], "CONTROL_PARENTS_UNVERIFIED")
    candidates = [pr for pr in api.pages(f"{g.PREFIX}/commits/{installed}/pulls")
                  if isinstance(pr, dict) and pr.get("merge_commit_sha") == installed
                  and pr.get("head", {}).get("ref") == CONTROL_BRANCH]
    require(g, len(candidates) == 1, "CONTROL_PR_UNVERIFIED")
    pr = g._repair_pr(api, candidates[0].get("number"), CONTROL_BRANCH)
    require(g, pr.get("merge_commit_sha") == installed and pr["base"]["sha"] == BASE
            and pr["head"]["sha"] == parents[1], "CONTROL_PR_UNVERIFIED")
    current = g._files(api, installed)
    changes = g._file_delta(before, current)
    require(g, set(changes) == CONTROL_PATHS and g._files(api, parents[1]) == current
            and all(after is not None and after[:2] == ("100644", "blob") for _, after in changes.values())
            and all(current[path] == application[path] for path in CARRIED_DOCUMENTS), "CONTROL_FILES_UNVERIFIED")
    registry_matches(g, api, before, current)
    require(g, g.reviewed_dev_repair(api, PREVIOUS) and g._descends_from(api, BASE, PREVIOUS), "PREDECESSOR_UNVERIFIED")
    require(g, g._repair_pr(api, pr["number"], CONTROL_BRANCH) == pr, "CONTROL_PR_CHANGED")
    return pr, current


def is_merge(g, api, candidate):
    parents = g._commit_parents(api, candidate)
    return (len(parents) == 2 and g._commit_parents(api, parents[1]) == [HEAD, parents[0]]
            and g._repair_pr(api, PR, BRANCH)["merge_commit_sha"] == candidate)


def verify_merge(g, api, candidate):
    pr = g._repair_pr(api, PR, BRANCH)
    require(g, pr["merge_commit_sha"] == candidate, "RELEASE_PR_CHANGED")
    installed, synced = pr["base"]["sha"], pr["head"]["sha"]
    require(g, g._commit_parents(api, candidate) == [installed, synced]
            and g._commit_parents(api, synced) == [HEAD, installed], "MERGE_PARENTS_UNVERIFIED")
    before, application = checkpoint(g, api)
    control_pr, protected = control(g, api, installed, before, application)
    current = g._files(api, candidate)
    require(g, current == g._files(api, synced), "MERGE_TREE_UNVERIFIED")
    registry_matches(g, api, application, current)
    expected = dict(protected)
    for path, (_, after) in g._file_delta(before, application).items():
        if path == REGISTRY or path in CARRIED_DOCUMENTS:
            continue
        if after is None:
            expected.pop(path, None)
        else:
            expected[path] = after
    expected[REGISTRY] = current[REGISTRY]
    require(g, current == expected, "MERGE_TREE_UNVERIFIED")
    require(g, g._repair_pr(api, PR, BRANCH) == pr
            and g._repair_pr(api, control_pr["number"], CONTROL_BRANCH) == control_pr, "PR_CHANGED")
    return True


def operator_matches(g, api, candidate, source, candidate_files=None, current=None):
    require(g, g._descends_from(api, source, candidate), "OPERATOR_ANCESTRY_UNVERIFIED")
    before, application = checkpoint(g, api)
    owned = g._file_delta(before, application).keys() - {REGISTRY, LEDGER}
    candidate_files = candidate_files if candidate_files is not None else g._files(api, candidate)
    current = current if current is not None else g._files(api, source)
    if candidate_files.get(REGISTRY) != current.get(REGISTRY):
        registry_matches(g, api, candidate_files, current)
    return all(g._dev_only_operation_path(path) and path not in owned
               for path in g._file_delta(candidate_files, current))


def control_continuation(g, api, source, current):
    """Hold bounded operations-only continuation while the application is unmerged."""
    cursor = source
    for _ in range(CONTROL_HISTORY_LIMIT):
        parents = g._commit_parents(api, cursor)
        if len(parents) == 2 and parents[0] == BASE:
            _, protected = control(g, api, cursor)
            return operator_matches(g, api, cursor, source, protected, current)
        if not parents or parents[0] == BASE:
            break
        cursor = parents[0]
    raise g.GitHubError("DEV_FEEDBACK_CONTROL_LINEAGE_UNVERIFIED")


def static_hold(g, api, source, parents, current):
    """Return None for pre-existing paths; malformed attempts stop before TEST."""
    if source == BASE:
        reviewed_base(g, api)
        return True
    attempted = len(parents or ()) == 2 and g._commit_parents(api, parents[1])[:1] == [HEAD]
    if MODULE not in current and "scripts/ops/test_dev_feedback_qualification.py" not in current:
        require(g, not attempted, "CONTROL_FILES_UNVERIFIED")
        return None
    if len(parents or ()) == 2 and parents[0] == BASE:
        control(g, api, source)
        return True
    record = api.request(f"{g.PREFIX}/pulls/{PR}")
    if record.get("state") == "closed" and record.get("merged") is True:
        pr = g._repair_pr(api, PR, BRANCH)
        merged = pr["merge_commit_sha"]
        require(g, not attempted or merged == source, "RELEASE_PR_CHANGED")
        if g._descends_from(api, source, merged):
            verify_merge(g, api, merged)
            return operator_matches(g, api, merged, source, current=current)
    # Do not classify a partially recognized checkpoint as an ordinary TEST push.
    if attempted:
        raise g.GitHubError("DEV_FEEDBACK_RELEASE_PR_CHANGED")
    before, application = checkpoint(g, api)
    anchor = "src/studio/ui.ts"
    if application.get(anchor) != before.get(anchor) and current.get(anchor) == application.get(anchor):
        raise g.GitHubError("DEV_FEEDBACK_RELEASE_UNVERIFIED")
    return control_continuation(g, api, source, current)


# Additive admission for the source-bound storage diagnostic successor. The
# original PR281 constants and verifiers above remain historical authorities.
# The diagnostic checkpoint retains its first failed documentation receipt in
# exact ancestry. Its application merge needs fresh first-push release evidence.
SUCCESSOR_BASE = "969da4ea7a9128709310d57957e6140b952a8b15"
SUCCESSOR_BASE_TREE = "2af9f4f7987d0724fad8575f6d7eb9f3e5513061"
SUCCESSOR_PR = 287
SUCCESSOR_BRANCH = "codex/dev-release-recovery-20261202"
SUCCESSOR_INITIAL_HEAD = "af2885e8798421421e54c05483345d31de343e7e"
SUCCESSOR_INITIAL_TREE = "5a76fafa5ac4874a814f6552dc043de60d4aa90d"
SUCCESSOR_HEAD = "4ccf7786248d622a286b0556a4c7c031b39eeb8e"
SUCCESSOR_TREE = "fd61904c5867e5c0fe498c23967a6fe887e80d11"
SUCCESSOR_CONTROL_BRANCH = "ops/dev-trusted-storage-successor"
SUCCESSOR_CARRIED = frozenset({
    LEDGER, "docs/evidence/README.md",
    "docs/operations/DEV-RELEASE-RECOVERY-2026-12-02.md",
})
SUCCESSOR_APPLICATION_PATHS = frozenset({
    ".github/workflows/trusted-device-security.yml", "tests/storage-native-ui.cjs",
    "ARCHITECTURE-CURRENT.md", "docs/README.md", "docs/drawings/ART_STUDIO.md",
    REGISTRY, *SUCCESSOR_CARRIED,
})
SUCCESSOR_CONTROL_PATHS = frozenset({
    MODULE, "scripts/ops/test_dev_feedback_successor.py", "tests/test_environment_github.py", REGISTRY,
    "docs/operations/DEV-RUNTIME-UPDATES.md", "docs/development/DEV-TEST-PROD.md", *SUCCESSOR_CARRIED,
})

# Keep old entry points independently callable for historical verification. The
# public entry points below dispatch by immutable ancestry, never by a receipt's
# asserted release type, an arbitrary branch, or a mutable application allowlist.
legacy_is_merge = is_merge
legacy_verify_merge = verify_merge
legacy_operator_matches = operator_matches
legacy_static_hold = static_hold


def successor_base(g, api):
    require(g, g.ci_evidence.commit(api, SUCCESSOR_BASE)["tree"]["sha"] == SUCCESSOR_BASE_TREE,
            "SUCCESSOR_BASE_TREE_CHANGED")
    require(g, legacy_verify_merge(g, api, SUCCESSOR_BASE), "SUCCESSOR_BASE_UNVERIFIED")


def successor_checkpoint(g, api):
    require(g, type(SUCCESSOR_PR) is int and SUCCESSOR_PR > PR
            and all(isinstance(value, str) and g.SHA.fullmatch(value) for value in
                    (SUCCESSOR_HEAD, SUCCESSOR_TREE, SUCCESSOR_INITIAL_HEAD, SUCCESSOR_INITIAL_TREE)),
            "SUCCESSOR_CHECKPOINT_NOT_FROZEN")
    successor_base(g, api)
    require(g, g._commit_parents(api, SUCCESSOR_HEAD) == [SUCCESSOR_INITIAL_HEAD]
            and g._commit_parents(api, SUCCESSOR_INITIAL_HEAD) == [SUCCESSOR_BASE]
            and g.ci_evidence.commit(api, SUCCESSOR_INITIAL_HEAD)["tree"]["sha"] == SUCCESSOR_INITIAL_TREE
            and g.ci_evidence.commit(api, SUCCESSOR_HEAD)["tree"]["sha"] == SUCCESSOR_TREE,
            "SUCCESSOR_CHECKPOINT_CHANGED")
    original, application = (g._files(api, sha) for sha in (SUCCESSOR_BASE, SUCCESSOR_HEAD))
    delta = g._file_delta(original, application)
    require(g, set(delta) == SUCCESSOR_APPLICATION_PATHS
            and all(after is not None and after[:2] == ("100644", "blob")
                    and (before is None or before[:2] == ("100644", "blob"))
                    for before, after in delta.values()), "SUCCESSOR_APPLICATION_PATHS_CHANGED")
    require(g, not ((SUCCESSOR_CONTROL_PATHS & SUCCESSOR_APPLICATION_PATHS)
                   - SUCCESSOR_CARRIED - {REGISTRY}), "SUCCESSOR_CONTROL_OVERLAP")
    return original, application


# This admission lives on the protected operations branch. Its immutable tree
# and complete before/after blob digest cover executables, modes and deletions.
DESIGN_BASE = "4db5dbe5347089fab716d08341765c7e79b2ba12"
DESIGN_BASE_TREE = "1d9a3debf3ed8182079af04ab0074e6a58ed9cb6"
DESIGN_BRANCH = "integrate/dev-design-intent"
DESIGN_CONTROL_BRANCH = "prepare/dev-design-intent-release"
DESIGN_CONTROL_PR = 293
DESIGN_CONTROL_CHECKPOINT = "98c0a1a2183214971cdcd07634621c164fa14a2c"
DESIGN_CONTROL_CHECKPOINT_TREE = "82d6a434607c03c7ab55177ef647e371c05c15bf"
DESIGN_INITIAL_CONTROL_PATHS = frozenset({
    MODULE, REGISTRY, "scripts/ops/test_dev_design_qualification.py", "docs/operations/DEV-RUNTIME-UPDATES.md",
})
DESIGN_PR = 292
DESIGN_HEAD = "6de6e61e5b914e15a8819022f0544fc251eca609"
DESIGN_TREE = "bd443e8e367281000cd706e6c4251ae5748919bd"
DESIGN_DELTA = "d2198d320dd2785dbaaf556bfbc8c3220f7c39bcc52d6204e2fbc7db039fb26c"
DESIGN_CONTROL_PATHS = frozenset({
    MODULE, REGISTRY, "scripts/ops/dev_runtime_images.py", "scripts/ops/test_dev_design_qualification.py",
    "scripts/ops/test_dev_feedback_images.py",
    "docs/operations/DEV-RUNTIME-UPDATES.md",
})

# The application and caller were developed in parallel on different sides
# of #292. Neither the caller checkpoint nor the application can select main.
APPROVED_PR = 294
APPROVED_BRANCH = "integrate/dev-approved-activation"
APPROVED_HEAD = "ba66ababb5a86ba52f714cf69a3451f71cae863a"
APPROVED_HEAD_PARENT = "e775e69269292354f87ba024fb2f054f3cc7cd4d"
APPROVED_TREE = "f30cbd7d2fd24cd6a64b1269ae2d33ea9ccb6a58"
APPROVED_DELTA = "8139d75857f8f85453bc63ceac5a1a9d98421e6ac33a274d912e35f500df120c"
APPROVED_CONTROL_PR = 295
APPROVED_CONTROL_BRANCH = "prepare/dev-approved-runtime-controller"
APPROVED_PREDECESSOR = "8195a141317c8eb99b38aea1d8fcbc2145c93c50"
APPROVED_PREDECESSOR_TREE = "9f54dc81d61393bd99609ff8932eeb319ec21218"
APPROVED_CONTROL_BASE = "6594fc18b2863440063236dbe9023a784438bcd3"
APPROVED_CONTROL_BASE_TREE = "521de2e91f0d0f519cdbc3d9480a33fe9a003dfb"
APPROVED_CALLER_PARENT = "441fa632afac60a5b3f308dff19cd19490179c73"
APPROVED_CALLER = "8de130c181cabbfd132be0b7d0adfc2dfefa87f1"
APPROVED_CALLER_TREE = "79bcd90b4e075e33c075eef5e0179f810cf6d802"
APPROVED_CALLER_DELTA = "0491bd45e42a638f58a94bc52be541ebb489ebd30146b0e9bfef52b13547aadf"
APPROVED_QUALIFIER = "3d4de9616eedd1574dc7c57995eec32da6f96e2d"
APPROVED_QUALIFIER_TREE = "c005912ab7aea5286d3b7927b5ccf6426c8a8563"
APPROVED_QUALIFIER_PATHS = frozenset({
    MODULE, REGISTRY, "scripts/ops/dev_runtime_images.py", "scripts/ops/test_dev_approved_qualification.py",
    "docs/operations/DEV-RUNTIME-UPDATES.md",
})

APPROVED_RUNTIME_PATHS = frozenset({
    "scripts/ops/dev_runtime_images.py", "scripts/ops/dev_runtime_update.py",
    "scripts/ops/dev_drawing_stage.py", "scripts/ops/test_dev_feedback_stage.py",
})
APPROVED_RUNTIME_FIX_PATHS = APPROVED_QUALIFIER_PATHS | APPROVED_RUNTIME_PATHS
# The protected PR reviews its own verifier. Registry policy is checked independently.
APPROVED_RUNTIME_BLOB_PATHS = APPROVED_RUNTIME_FIX_PATHS - {MODULE, REGISTRY}
APPROVED_RUNTIME_DELTA = "5babd06f8bfa2a29e5ede6387313b2821f6d35e62cc4e09da18d5ce4e26b664d"

# The signed-in native reviews and original #292 jobs are retained in this
# baseline commit. The separately frozen verifier still needs its protected merge.
PROMOTED_BASELINE_CHECKPOINT = "6ba437a86042f659b61ec01bfa621209fe7aa3a0"
PROMOTED_OPERATOR_PR = 301
PROMOTED_OPERATOR_BRANCH = "integrate/dev-promoted-runtime-operator"
PROMOTED_OPERATOR_SOURCE = "a7b7b97e059289bb424d7fb6bf2066ae20289ff2"
PROMOTED_APPLICATION_SYNC = "7fe50fb80fb09dbcac858f7d25c4c0f50c795601"
PROMOTED_BASELINE_RECORD = "ops/release-initiation/dev-approved-design-baseline.json"
PROMOTED_OPERATOR_SEAL = "ops/release-initiation/dev-approved-operator.json"


# Independent CI-only continuation above the protected application whose original
# main push timed out. An enrolled checkpoint can never supply release CI itself.
FORWARD_BASE = "1b4ba48cdb9e2b7c5e98a103f665db9317e30cf6"
FORWARD_BASE_TREE = "ac01dc5d763f578381f4b5faf1bd3ed9557e1db2"
FORWARD_HEAD = "eee9d95130d578f9417f79cf756111a94db22010"
FORWARD_TREE = "d30a63db88cdf45bef4d90f91c16466187c4485f"
FORWARD_PR = 311
FORWARD_BRANCH = "qualification/ci-finalization-294"
PUBLISHED_OPERATOR_SYNC = "e2286d3879575611566c263e1157bdb4ae355205"
PUBLISHED_OPERATOR_TREE = "19274f5e9e2c69892a36cbf40147b0f3a689fc20"
FORWARD_CARRIED = frozenset({".github/workflows/test.yml"})
FORWARD_NATIVE = ".github/workflows/trusted-device-security.yml"
FORWARD_NATIVE_BLOB = "5bce3dc9e7daffaaa4634e12902018fcdf93e18d"
FORWARD_PATHS = frozenset({REGISTRY, ".github/workflows/documentation.yml", ".github/workflows/test.yml",
                           ".github/workflows/jems-visual-review.yml", FORWARD_NATIVE,
                           "docs/evidence/DEVELOPMENT-VELOCITY.md"})


def blob_digest(delta):
    rows = [[path, before, after] for path, (before, after) in sorted(delta.items())]
    return hashlib.sha256(json.dumps(rows, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def design_checkpoint(g, api):
    require(g, type(DESIGN_PR) is int and DESIGN_PR > SUCCESSOR_PR
            and all(isinstance(value, str) and g.SHA.fullmatch(value) for value in (DESIGN_HEAD, DESIGN_TREE))
            and isinstance(DESIGN_DELTA, str) and re.fullmatch(r"[0-9a-f]{64}", DESIGN_DELTA),
            "DESIGN_CHECKPOINT_NOT_FROZEN")
    require(g, g.ci_evidence.commit(api, DESIGN_BASE)["tree"]["sha"] == DESIGN_BASE_TREE
            and successor_verify_merge(g, api, DESIGN_BASE), "DESIGN_BASE_CHANGED")
    require(g, g._descends_from(api, DESIGN_HEAD, DESIGN_BASE) and DESIGN_HEAD != DESIGN_BASE
            and g.ci_evidence.commit(api, DESIGN_HEAD)["tree"]["sha"] == DESIGN_TREE, "DESIGN_CHECKPOINT_CHANGED")
    before, application = (g._files(api, commit) for commit in (DESIGN_BASE, DESIGN_HEAD))
    delta = g._file_delta(before, application)
    require(g, blob_digest(delta) == DESIGN_DELTA, "DESIGN_APPLICATION_BLOBS_CHANGED")
    # A reviewed application may add tests, build inputs and unprivileged DEV
    # acceptance. It cannot supply this admission, the main controller, the
    # first-attempt verifier, the approval workflows or their authority inputs.
    acceptance_inputs = {
        ".github/workflows/jems-dev-experience-audit.yml", ".github/workflows/service-image-contracts.yml",
        ".github/workflows/trusted-device-security.yml", ".github/workflows/ui-review.yml",
        "scripts/environments/build_plan.py", "scripts/environments/dev-experience.json",
        "scripts/environments/dev_experience.py", "scripts/environments/dev_workshop_evidence.py",
        "scripts/environments/dev_journey_evidence.py",
    }
    protected_files = (DESIGN_CONTROL_PATHS - {REGISTRY}) | {"scripts/deployment/reviewed-dev-runtime-policy.json"}
    require(g, not any(path in protected_files or (path.startswith(("scripts/ops/", "ops/", ".github/workflows/",
                                                                     "scripts/environments/"))
                                                   and path not in acceptance_inputs) for path in delta),
            "DESIGN_AUTHORITY_OVERLAP")
    return before, application


def approved_checkpoint(g, api):
    require(g, g.ci_evidence.commit(api, DESIGN_HEAD)["tree"]["sha"] == DESIGN_TREE
            and g.ci_evidence.commit(api, APPROVED_HEAD)["tree"]["sha"] == APPROVED_TREE
            and g._commit_parents(api, APPROVED_HEAD) == [APPROVED_HEAD_PARENT]
            and g._descends_from(api, APPROVED_HEAD, DESIGN_HEAD), "APPROVED_CHECKPOINT_CHANGED")
    before, application = (g._files(api, sha) for sha in (DESIGN_HEAD, APPROVED_HEAD))
    delta = g._file_delta(before, application)
    require(g, blob_digest(delta) == APPROVED_DELTA, "APPROVED_APPLICATION_BLOBS_CHANGED")
    authority = APPROVED_RUNTIME_FIX_PATHS - {REGISTRY} | {"scripts/deployment/reviewed-dev-runtime-policy.json"}
    require(g, not any(path in authority or path.startswith(("scripts/ops/", "ops/", ".github/workflows/",
                                                             "scripts/environments/")) for path in delta),
            "APPROVED_AUTHORITY_OVERLAP")
    return before, application


@dataclass(frozen=True)
class ExactRelease:
    base: str
    head: str
    pr: int
    branch: str
    control_branch: str
    control_paths: frozenset
    carried: frozenset
    checkpoint: Callable


def storage_release():
    return ExactRelease(SUCCESSOR_BASE, SUCCESSOR_HEAD, SUCCESSOR_PR, SUCCESSOR_BRANCH, SUCCESSOR_CONTROL_BRANCH,
                        SUCCESSOR_CONTROL_PATHS, SUCCESSOR_CARRIED, successor_checkpoint)


def design_release():
    return ExactRelease(DESIGN_BASE, DESIGN_HEAD, DESIGN_PR, DESIGN_BRANCH, DESIGN_CONTROL_BRANCH,
                        DESIGN_CONTROL_PATHS, frozenset(), design_checkpoint)


def approved_release():
    return ExactRelease(DESIGN_HEAD, APPROVED_HEAD, APPROVED_PR, APPROVED_BRANCH, APPROVED_CONTROL_BRANCH,
                        APPROVED_RUNTIME_FIX_PATHS, frozenset(), approved_checkpoint)


def forward_checkpoint(g, api):
    require(g, g._commit_parents(api, FORWARD_HEAD) == [FORWARD_BASE]
            and g.ci_evidence.commit(api, FORWARD_BASE)["tree"]["sha"] == FORWARD_BASE_TREE
            and g.ci_evidence.commit(api, FORWARD_HEAD)["tree"]["sha"] == FORWARD_TREE,
            "CI_CONTINUATION_CHECKPOINT_CHANGED")
    original, application = (g._files(api, sha) for sha in (FORWARD_BASE, FORWARD_HEAD))
    delta = g._file_delta(original, application)
    require(g, set(delta) == FORWARD_PATHS
            and all(before and after and before[:2] == after[:2] == ("100644", "blob")
                    for before, after in delta.values())
            and application[FORWARD_NATIVE] == ("100644", "blob", FORWARD_NATIVE_BLOB),
            "CI_CONTINUATION_FILES_CHANGED")
    registry_matches(g, api, original, application)
    return original, application


def forward_pr_number(g, api, candidate):
    rows = api.pages(f"{g.PREFIX}/commits/{candidate}/pulls")
    require(g, len(rows) == 1 and isinstance(rows[0], dict) and rows[0].get("merge_commit_sha") == candidate
            and type(rows[0].get("number")) is int and rows[0]["number"] == FORWARD_PR, "CI_CONTINUATION_UNIQUE_PR_REQUIRED")
    return rows[0]["number"]


def synchronized_tree(g, api, protected, delta, registry_source, current):
    registry_matches(g, api, registry_source, current)
    expected = dict(protected)
    for path, (_, after) in delta.items():
        if after is None:
            expected.pop(path, None)
        else:
            expected[path] = after
    expected[REGISTRY] = current[REGISTRY]
    require(g, current == expected, "SUCCESSOR_MERGE_TREE_CHANGED")


def approved_control(g, api, installed, original, application):
    design = g._repair_pr(api, DESIGN_PR, DESIGN_BRANCH)
    predecessor = design["merge_commit_sha"]
    design_control = g._repair_pr(api, DESIGN_CONTROL_PR, DESIGN_CONTROL_BRANCH)
    require(g, predecessor == APPROVED_PREDECESSOR
            and g.ci_evidence.commit(api, predecessor)["tree"]["sha"] == APPROVED_PREDECESSOR_TREE
            and design_control["merge_commit_sha"] == design["base"]["sha"]
            and design_control["head"]["sha"] == APPROVED_CONTROL_BASE
            and g.ci_evidence.commit(api, APPROVED_CONTROL_BASE)["tree"]["sha"] == APPROVED_CONTROL_BASE_TREE
            and release_verify_merge(g, api, design_release(), predecessor), "APPROVED_PREDECESSOR_CHANGED")

    record = g._repair_pr(api, APPROVED_CONTROL_PR, APPROVED_CONTROL_BRANCH)
    sync = record["head"]["sha"]
    sync_parents = g._commit_parents(api, sync)
    require(g, record["merge_commit_sha"] == installed and record["base"]["sha"] == predecessor
            and g._commit_parents(api, installed) == [predecessor, sync]
            and len(sync_parents) == 2 and sync_parents[1] == predecessor, "APPROVED_CONTROL_SYNC_CHANGED")
    runtime_fix = sync_parents[0]
    require(g, g._commit_parents(api, runtime_fix) == [APPROVED_QUALIFIER]
            and g.ci_evidence.commit(api, APPROVED_QUALIFIER)["tree"]["sha"] == APPROVED_QUALIFIER_TREE,
            "APPROVED_RUNTIME_FIX_PARENT_CHANGED")
    require(g, g._commit_parents(api, APPROVED_QUALIFIER) == [APPROVED_CALLER]
            and g._commit_parents(api, APPROVED_CALLER) == [APPROVED_CALLER_PARENT]
            and g._commit_parents(api, APPROVED_CALLER_PARENT) == [APPROVED_CONTROL_BASE]
            and g.ci_evidence.commit(api, APPROVED_CALLER)["tree"]["sha"] == APPROVED_CALLER_TREE,
            "APPROVED_CALLER_CHANGED")
    control_base, caller, published, reviewed = (g._files(api, sha) for sha in (
        APPROVED_CONTROL_BASE, APPROVED_CALLER, APPROVED_QUALIFIER, runtime_fix))
    require(g, blob_digest(g._file_delta(control_base, caller)) == APPROVED_CALLER_DELTA, "APPROVED_CALLER_CHANGED")
    qualifier_delta = g._file_delta(caller, published)
    require(g, set(qualifier_delta) == APPROVED_QUALIFIER_PATHS and all(
        after is not None and after[:2] == ("100644", "blob") and (before is None or before[:2] == ("100644", "blob"))
        for before, after in qualifier_delta.values()), "APPROVED_QUALIFIER_FILES_CHANGED")
    registry_matches(g, api, control_base, published)
    fix_delta = g._file_delta(published, reviewed)
    require(g, set(fix_delta) == APPROVED_RUNTIME_FIX_PATHS and all(
        before is not None and after is not None and before[:2] == after[:2] == ("100644", "blob") for before, after in fix_delta.values()),
            "APPROVED_RUNTIME_FIX_FILES_CHANGED")
    require(g, blob_digest({path: fix_delta[path] for path in APPROVED_RUNTIME_BLOB_PATHS}) == APPROVED_RUNTIME_DELTA,
            "APPROVED_RUNTIME_FIX_BLOBS_CHANGED")
    registry_matches(g, api, published, reviewed)
    protected = g._files(api, predecessor)
    control_delta = g._file_delta(control_base, reviewed)
    require(g, all(protected.get(path) == before for path, (before, _) in control_delta.items() if path != REGISTRY)
            and not ((control_delta.keys() & g._file_delta(original, application).keys()) - {REGISTRY}),
            "APPROVED_CONTROL_APPLICATION_OVERLAP")
    current = g._files(api, installed)
    require(g, g.ci_evidence.commit(api, installed)["tree"]["sha"] == g.ci_evidence.commit(api, sync)["tree"]["sha"]
            and current == g._files(api, sync), "APPROVED_CONTROL_SYNC_CHANGED")
    synchronized_tree(g, api, protected, control_delta, protected, current)
    require(g, g._repair_pr(api, APPROVED_CONTROL_PR, APPROVED_CONTROL_BRANCH) == record
            and g._repair_pr(api, DESIGN_PR, DESIGN_BRANCH) == design
            and g._repair_pr(api, DESIGN_CONTROL_PR, DESIGN_CONTROL_BRANCH) == design_control,
            "APPROVED_CONTROL_PR_CHANGED")
    return record, current


def release_control(g, api, release, installed, original=None, application=None):
    if original is None or application is None:
        original, application = release.checkpoint(g, api)
    if release.head == FORWARD_HEAD:
        protected = g._files(api, installed)
        require(g, release_verify_merge(g, api, approved_release(), FORWARD_BASE)
                and promoted_operator_matches(g, api, FORWARD_BASE, installed, protected),
                "CI_CONTINUATION_CONTROLLER_UNVERIFIED")
        return g._repair_pr(api, PROMOTED_OPERATOR_PR, PROMOTED_OPERATOR_BRANCH), protected
    if release.control_branch == APPROVED_CONTROL_BRANCH:
        return approved_control(g, api, installed, original, application)
    parents = g._commit_parents(api, installed)
    require(g, len(parents) == 2 and parents[0] == release.base, "SUCCESSOR_CONTROL_PARENTS_CHANGED")
    design = release.control_branch == DESIGN_CONTROL_BRANCH
    expected_parent = DESIGN_CONTROL_CHECKPOINT if design else release.base
    require(g, g._commit_parents(api, parents[1]) == [expected_parent], "SUCCESSOR_CONTROL_PARENTS_CHANGED")
    if design:
        require(g, g._commit_parents(api, expected_parent) == [release.base]
                and g.ci_evidence.commit(api, expected_parent)["tree"]["sha"] == DESIGN_CONTROL_CHECKPOINT_TREE,
                "DESIGN_CONTROL_CHECKPOINT_CHANGED")
        first = g._files(api, expected_parent)
        initial_delta = g._file_delta(original, first)
        require(g, set(initial_delta) == DESIGN_INITIAL_CONTROL_PATHS
                and all(after is not None and after[:2] == ("100644", "blob")
                        and (before is None or before[:2] == ("100644", "blob"))
                        for before, after in initial_delta.values()), "DESIGN_CONTROL_CHECKPOINT_FILES_CHANGED")
        registry_matches(g, api, original, first)
    candidates = [pr for pr in api.pages(f"{g.PREFIX}/commits/{installed}/pulls")
                  if isinstance(pr, dict) and pr.get("merge_commit_sha") == installed
                  and pr.get("head", {}).get("ref") == release.control_branch]
    require(g, len(candidates) == 1, "SUCCESSOR_CONTROL_PR_UNVERIFIED")
    record = g._repair_pr(api, candidates[0].get("number"), release.control_branch)
    require(g, (not design or record["number"] == DESIGN_CONTROL_PR)
            and record["number"] != release.pr and record["base"]["sha"] == release.base
            and record["head"]["sha"] == parents[1] and record["merge_commit_sha"] == installed,
            "SUCCESSOR_CONTROL_PR_UNVERIFIED")
    current = g._files(api, installed)
    delta = g._file_delta(original, current)
    require(g, set(delta) == release.control_paths and current == g._files(api, parents[1])
            and all(after is not None and after[:2] == ("100644", "blob")
                    and (before is None or before[:2] == ("100644", "blob"))
                    for before, after in delta.values())
            and all(current[path] == application[path] for path in release.carried),
            "SUCCESSOR_CONTROL_FILES_CHANGED")
    registry_matches(g, api, original, current)
    require(g, g._repair_pr(api, record["number"], release.control_branch) == record,
            "SUCCESSOR_CONTROL_PR_CHANGED")
    return record, current


def release_shape(g, api, release, candidate):
    parents = g._commit_parents(api, candidate)
    return (len(parents) == 2 and g._commit_parents(api, parents[1])[:1] == [release.head])


def release_verify_merge(g, api, release, candidate, checkpoint=None):
    record = g._repair_pr(api, release.pr, release.branch)
    installed, sync = record["base"]["sha"], record["head"]["sha"]
    require(g, record["merge_commit_sha"] == candidate
            and g._commit_parents(api, candidate) == [installed, sync]
            and g._commit_parents(api, sync) == [release.head, installed],
            "SUCCESSOR_MERGE_PARENTS_CHANGED")
    original, application = checkpoint if checkpoint is not None else release.checkpoint(g, api)
    control_record, protected = release_control(g, api, release, installed, original, application)
    current = g._files(api, candidate)
    require(g, current == g._files(api, sync), "SUCCESSOR_MERGE_TREE_CHANGED")
    delta = g._file_delta(original, application)
    if release.control_branch == APPROVED_CONTROL_BRANCH or release.head == FORWARD_HEAD:
        require(g, g.ci_evidence.commit(api, candidate)["tree"]["sha"] == g.ci_evidence.commit(api, sync)["tree"]["sha"]
                and all(protected.get(path) == (after if path in release.carried else before)
                        for path, (before, after) in delta.items() if path != REGISTRY),
                "APPROVED_APPLICATION_SYNC_CHANGED")
    synchronized_tree(g, api, protected, delta, application, current)
    if release.head == FORWARD_HEAD:
        require(g, forward_pr_number(g, api, candidate) == release.pr, "CI_CONTINUATION_PR_CHANGED")
    require(g, g._repair_pr(api, release.pr, release.branch) == record
            and g._repair_pr(api, control_record["number"], release.control_branch) == control_record,
            "SUCCESSOR_PR_CHANGED")
    return True


def promoted_operator_matches(g, api, candidate, source, current):
    """Admit only the closed #301 merge, directly above the closed #294 merge."""
    if not isinstance(PROMOTED_BASELINE_CHECKPOINT, str) or not g.SHA.fullmatch(PROMOTED_BASELINE_CHECKPOINT):
        return False
    if PROMOTED_OPERATOR_SEAL not in current:
        return False
    seal, _ = g.ci_evidence.policy_json(api, current, PROMOTED_OPERATOR_SEAL)
    require(g, isinstance(seal, dict) and set(seal) == {"checkpoint"}
            and isinstance(seal["checkpoint"], str) and g.SHA.fullmatch(seal["checkpoint"]),
            "PROMOTED_OPERATOR_SEAL_CHANGED")
    qualified = seal["checkpoint"]
    application = g._repair_pr(api, APPROVED_PR, APPROVED_BRANCH)
    operator = g._repair_pr(api, PROMOTED_OPERATOR_PR, PROMOTED_OPERATOR_BRANCH)
    sealed = operator["head"]["sha"]
    published = PUBLISHED_OPERATOR_SYNC
    require(g, application["merge_commit_sha"] == candidate and application["head"]["sha"] == PROMOTED_APPLICATION_SYNC
            and operator["base"]["sha"] == candidate and operator["merge_commit_sha"] == source
            and g._commit_parents(api, source) == [candidate, sealed]
            and g._commit_parents(api, sealed) == [qualified]
            and g._commit_parents(api, qualified) == [published], "PROMOTED_OPERATOR_MERGE_CHANGED")
    published_parents = g._commit_parents(api, published)
    require(g, len(published_parents) == 2 and published_parents[1] == candidate
            and g.ci_evidence.commit(api, published)["tree"]["sha"] == PUBLISHED_OPERATOR_TREE,
            "PROMOTED_OPERATOR_CHECKPOINT_CHANGED")
    enrolled = published_parents[0]
    previous = g._files(api, published)
    original_seal, _ = g.ci_evidence.policy_json(api, previous, PROMOTED_OPERATOR_SEAL)
    require(g, isinstance(original_seal, dict) and set(original_seal) == {"checkpoint"}
            and isinstance(original_seal["checkpoint"], str) and g.SHA.fullmatch(original_seal["checkpoint"]),
            "PROMOTED_OPERATOR_SEAL_CHANGED")
    original = original_seal["checkpoint"]
    require(g, g._commit_parents(api, enrolled) == [original]
            and g._commit_parents(api, original) == [PROMOTED_BASELINE_CHECKPOINT]
            and g._commit_parents(api, PROMOTED_BASELINE_CHECKPOINT) == [PROMOTED_OPERATOR_SOURCE],
            "PROMOTED_OPERATOR_CHECKPOINT_CHANGED")
    reviewed, baseline, verifier, frozen, continuation = (g._files(api, sha) for sha in (
        PROMOTED_OPERATOR_SOURCE, PROMOTED_BASELINE_CHECKPOINT, original, enrolled, qualified))
    baseline_paths = {"scripts/ops/dev_approved_runtime_baseline.py", PROMOTED_BASELINE_RECORD}
    original_paths = {MODULE, "scripts/ops/test_dev_promoted_operator.py", "scripts/ops/test_dev_feedback_stage.py",
                      "docs/operations/DEV-RUNTIME-UPDATES.md"}
    continuation_paths = original_paths | FORWARD_CARRIED | {
        "scripts/ops/dev_runtime_images.py", "scripts/ops/dev_drawing_stage.py",
        "scripts/ops/test_dev_approved_runtime_baseline.py", "scripts/ops/test_dev_approved_qualification.py"}
    for before, after, paths in ((reviewed, baseline, baseline_paths), (baseline, verifier, original_paths),
                                 (verifier, frozen, {PROMOTED_OPERATOR_SEAL}), (previous, continuation, continuation_paths),
                                 (continuation, current, {PROMOTED_OPERATOR_SEAL})):
        delta = g._file_delta(before, after)
        require(g, delta.keys() - {REGISTRY} == paths
                and all(new and new[:2] == ("100644", "blob") and (not old or old[:2] == ("100644", "blob"))
                        for old, new in delta.values()), "PROMOTED_OPERATOR_CHECKPOINT_FILES_CHANGED")
        if before.get(REGISTRY) != after.get(REGISTRY):
            registry_matches(g, api, before, after)
    _, ci_files = forward_checkpoint(g, api)
    require(g, all(continuation[path] == ci_files[path] for path in FORWARD_CARRIED),
            "PROMOTED_OPERATOR_CARRIED_WORKFLOW_CHANGED")
    require(g, PROMOTED_BASELINE_RECORD not in reviewed and PROMOTED_OPERATOR_SEAL not in verifier
            and frozen == previous and current == g._files(api, sealed)
            and g.ci_evidence.commit(api, enrolled)["tree"]["sha"] == PUBLISHED_OPERATOR_TREE
            and g.ci_evidence.commit(api, sealed)["tree"]["sha"] == g.ci_evidence.commit(api, source)["tree"]["sha"],
            "PROMOTED_OPERATOR_TREE_CHANGED")
    require(g, g._repair_pr(api, APPROVED_PR, APPROVED_BRANCH) == application
            and g._repair_pr(api, PROMOTED_OPERATOR_PR, PROMOTED_OPERATOR_BRANCH) == operator,
            "PROMOTED_OPERATOR_PR_CHANGED")
    return True


# Only the runtime repair directly following the #311 application can consume its builds.
RUNTIME_HISTORY_APPLICATION = "fea6ad52be801d78852a42770c817cfbd5dd9f00"
RUNTIME_HISTORY_TREE = "60664c04c7743bd569265924f2af7364e53d7563"
RUNTIME_HISTORY_BRANCH = "repair/dev-311-runtime-source"
RUNTIME_HISTORY_SEAL = "ops/release-initiation/dev-runtime-history-controller.json"
RUNTIME_HISTORY_BLOBS = {
    "scripts/ops/dev_runtime_images.py": "4963d8d795c084c8b3a0d864901a04806b560c46",
    "scripts/ops/test_dev_runtime_history_controller.py": "e96c8fee50148e654eba0ee616b67f0700da17bf",
    "scripts/ops/dev_runtime_update.py": "622b15f416666bad3315ce2da1d41cb8a23e752e",
    "scripts/ops/test_dev_runtime_update.py": "dae000baa857e62c197f2b73cadbd430a5819745",
}
RUNTIME_HISTORY_PATHS = frozenset({
    MODULE, "docs/operations/DEV-RUNTIME-UPDATES.md", *RUNTIME_HISTORY_BLOBS,
})


# Existing #300 carries only the shared historical PR reader, its tests and guide.
READBACK_BASE = "e71c4e696a6a41a685cd94bc53ba4083348d0856"
READBACK_ORIGINAL = "a694eaa58e9ba119c8fed8c4001ec53270c5c918"
READBACK_INTEGRATION = "5aa8214a11c2525b17f76636863708c9c11a21aa"
READBACK_BRANCH = "fix/dev-readback-repo-counters"
READBACK_SEAL = "ops/release-initiation/dev-runtime-readback-controller.json"
READBACK_BLOBS = {
    "scripts/environments/ci_evidence.py": "665c64cf5517794687fc05a8ddc3339b8e15ef4e",
    "scripts/ops/dev_runtime_images.py": "0abd399bb6df17e31a9f5033d3d4cfa48a1088f2",
    "scripts/ops/test_dev_runtime_readback_controller.py": "861d8531cd8f4b0d85b06338c6f3f2ad641ce21a",
}
READBACK_IMPLEMENTATION = {MODULE, "docs/operations/DEV-RUNTIME-UPDATES.md", *READBACK_BLOBS}


# The partial stage was observed after this immutable, already sealed #300 tree.
# Keep that implementation and review history as the parent of the recovery change.
READBACK_BEFORE_RECOVERY = "6bf56b4299b4175cafa1758d32bce1673c35ee7a"
# Original PR #300 and its Actions association record this earlier main SHA.
READBACK_RECORDED_BASE = "6cb2fae81844001054134e660293149df19aa68d"
READBACK_RECOVERY_BLOBS = {
    "scripts/environments/ci_evidence.py": "fc106293025b948e72739c716567af70fc82dadb",
    "scripts/ops/dev_runtime_update.py": "5fa2e2d0af8cf8d0d92271d6f35febe91ed36140",
    "scripts/ops/dev_stage_recovery.py": "73b27bab0cd4df53a8643b7ed2898d7acc8861d6",
    "scripts/ops/dev_approved_stage_recovery.py": "ffe0437fcd305d6a187bb999d2ef7a44c7882558",
    "scripts/ops/test_dev_approved_stage_recovery.py": "243a90c84ac849ffa95fe076a8a6e073801df8cf",
    "scripts/ops/test_dev_readback_recovery_source.py": "45216401a74ceeaa65479a73ff5a2af46453fbd8",
}
READBACK_RECOVERY_PATHS = {MODULE, "docs/operations/DEV-RUNTIME-UPDATES.md", *READBACK_RECOVERY_BLOBS}


# Only the reserved DEV recovery checks these exact historical PRs as of
# their original protected merges. The current PR and push still use UTC now.
RESERVED_HISTORY = {
    300: ("37ccdfaa1c409becd1123a0d2f0f9a9ae8439d0a", "3a02c2da6eab136430b973218067b7a35ca5a769", "2026-12-05T03:06:29Z", 47470059325, 15910839807, "sha256:cc8cccd7580ce95727c406a8ce5b21910e80d5870d7625c34b323eca5c88ddee"),
    318: ("ad1a3d9d6f36e8a592dec240fe3fc72360e8ea75", "a3dfd931fb3b79abd2c61c1b14c43050876635f0", "2026-12-05T12:10:05Z", 47472074252, 15912875777, "sha256:7a720fcd9a598a93c15fd37eb353d30efa67c1bd76145985601cf42df6028b18"),
    308: ("cb4ad936f4619e7d9043334fcbdb3cc79d0a7c91", "d35031bc4ac18b77bb7f4dfcee58cf15916c624e", "2026-12-05T18:03:07Z", 47549853082, 15945538744, "sha256:e94ed538235b1d26b7ffcc19ba4145795226a36836d98ae72c1afe693fda6d3a"),
}


class _ReservedArchive:
    """Read-only adapter scoped to the already merged #327 predecessor."""
    def __init__(self, api):
        self.request = api.request
        self.pages = api.pages
        self.download = api.download


def _review_clock(g, api, pr, head, run, artifacts, now):
    if not isinstance(api, _ReservedArchive) or pr.get("number") not in RESERVED_HISTORY:
        return now
    ci = g.ci_evidence
    pin = RESERVED_HISTORY[pr["number"]]
    records = [a for a in artifacts if a.get("id") == pin[4]]
    require(g, (head, pr.get("merge_commit_sha"), pr.get("merged_at"), run.get("id")) == pin[:4]
            and len(records) == 1 and records[0].get("digest") == pin[5]
            and str(records[0].get("name", "")).startswith("arcade-validation-")
            and records[0].get("expired") is False and ci.timestamp(records[0].get("expires_at")) > now
            and ci.timestamp(pr["merged_at"]) <= now, "RESERVED_ARCHIVE_CHANGED")
    return ci.timestamp(pr["merged_at"])


def original_readback_ci(g, api, pr, head, tested_tree, trusted, current, reviewed_bases):
    ci = g.ci_evidence
    path = f"{g.PREFIX}/actions/workflows/test.yml/runs?event=pull_request&head_sha={head}"
    def original_run():
        runs = api.pages(path, "workflow_runs")
        require(g, len(runs) == 1 and runs[0].get("event") == "pull_request"
                and runs[0].get("run_attempt") == 1 and ci.positive(runs[0].get("id")), "READBACK_ORIGINAL_CI_REQUIRED")
        return runs[0]
    run = original_run()
    require(g, ci.timestamp(run.get("updated_at")) <= ci.timestamp(pr["merged_at"]), "READBACK_PREMERGE_CI_REQUIRED")
    artifacts = api.pages(f"{g.PREFIX}/actions/runs/{run['id']}/artifacts", "artifacts")
    names = [a.get("name") for a in artifacts if isinstance(a.get("name"), str)
             and a["name"].startswith("arcade-validation-")]
    match = re.fullmatch(r"arcade-validation-([0-9a-f]{40})-1", names[0]) if len(names) == 1 else None
    require(g, match is not None, "READBACK_ORIGINAL_RECEIPT_REQUIRED")
    tested = ci.commit(api, match[1])
    require(g, [p.get("sha") for p in tested.get("parents", [])] == [reviewed_bases[0], head]
            and tested["tree"]["sha"] == tested_tree, "READBACK_TESTED_MERGE_CHANGED")
    suites, manifest = ci.required_suites(api, trusted, current)
    options = {"closed_merge": True}
    if len(reviewed_bases) > 1:
        options["reviewed_bases"] = reviewed_bases
    clock = _review_clock(g, api, pr, head, run, artifacts, datetime.now(timezone.utc).timestamp())
    proof = ci.verify_run(api, run, head, tested, pr, suites, manifest, clock, **options)
    if isinstance(api, _ReservedArchive) and pr["number"] in RESERVED_HISTORY:
        pin = RESERVED_HISTORY[pr["number"]]
        require(g, (proof["receiptArtifactId"], proof["receiptArchiveSha256"]) == pin[4:],
                "RESERVED_ARCHIVE_CHANGED")
    fresh = original_run()
    fields = ("id", "event", "run_attempt", "head_sha", "head_branch", "status", "conclusion", "path",
              "run_started_at", "updated_at", "pull_requests")
    require(g, all(fresh.get(k) == run.get(k) for k in fields)
            and all(ci.same_repo(fresh.get(k)) for k in ("repository", "head_repository")),
            "READBACK_ORIGINAL_CI_CHANGED")


def readback_controller(g, api, source, head, current, operation):
    if operation not in (None, "stage", "promote"):
        return False
    parents = g._commit_parents(api, head)
    require(g, len(parents) == 1, "READBACK_CONTROLLER_PARENTS_CHANGED")
    checkpoint = parents[0]
    lineage = g._commit_parents(api, checkpoint)
    recovery = lineage == [READBACK_BEFORE_RECOVERY]
    reviewed_bases = (READBACK_BASE, READBACK_RECORDED_BASE) if recovery else (READBACK_BASE,)

    def closed_review():
        pr = g._repair_pr(api, 300, READBACK_BRANCH)
        require(g, pr["merge_commit_sha"] == source and pr["base"]["sha"] in reviewed_bases
                and pr["head"]["sha"] == head, "READBACK_PR_CHANGED")
        for revision in (source, head):
            linked = api.pages(f"{g.PREFIX}/commits/{revision}/pulls")
            require(g, len(linked) == 1 and linked[0].get("number") == 300
                    and linked[0].get("merge_commit_sha") == source
                    and linked[0].get("head", {}).get("sha") == head, "READBACK_UNIQUE_PR_REQUIRED")
        return pr

    pr = closed_review()
    tree = g.ci_evidence.commit(api, head)["tree"]["sha"]
    merged = g.ci_evidence.commit(api, source)
    require(g, [p.get("sha") for p in merged.get("parents", [])] == [READBACK_BASE, head]
            and merged["tree"]["sha"] == tree, "READBACK_CONTROLLER_TREE_CHANGED")
    baseline = g._files(api, READBACK_BASE)
    if recovery:
        # The prior seal and all its ancestors are identified by this immutable commit.
        reference = g._files(api, READBACK_BEFORE_RECOVERY)
        paths, blobs = READBACK_RECOVERY_PATHS, READBACK_RECOVERY_BLOBS
    else:
        require(g, lineage == [READBACK_INTEGRATION]
                and g._commit_parents(api, READBACK_INTEGRATION) == [READBACK_BASE, READBACK_ORIGINAL],
                "READBACK_CONTROLLER_PARENTS_CHANGED")
        reference = g._files(api, READBACK_INTEGRATION)
        if baseline.get(REGISTRY) != reference.get(REGISTRY):
            registry_matches(g, api, baseline, reference)
        paths, blobs = READBACK_IMPLEMENTATION, READBACK_BLOBS

    implementation = g._files(api, checkpoint)
    changes = g._file_delta(reference, implementation)
    require(g, changes.keys() - {REGISTRY} == paths
            and all(new and new[:2] == ("100644", "blob") and (not old or old[:2] == new[:2])
                    for old, new in changes.values())
            and all(implementation[path][2] == digest for path, digest in blobs.items()),
            "READBACK_CONTROLLER_PATHS_CHANGED")
    seal = g._file_delta(implementation, current)
    require(g, seal.keys() - {REGISTRY} == {READBACK_SEAL}
            and current.get(READBACK_SEAL, ())[:2] == ("100644", "blob")
            and g.ci_evidence.policy_json(api, current, READBACK_SEAL)[0] == {"checkpoint": checkpoint},
            "READBACK_CONTROLLER_SEAL_CHANGED")
    for old, new in ((reference, implementation), (implementation, current)):
        if old.get(REGISTRY) != new.get(REGISTRY):
            registry_matches(g, api, old, new)
    if operation is not None:
        original_readback_ci(g, api, pr, head, tree, baseline, current, reviewed_bases)
    require(g, closed_review() == pr, "READBACK_PR_CHANGED")
    return True


# The parent of the review-check repair is the protected merge of #300. Its
# independently verified PR and native archive remain the release authority.
DOCUMENTATION_BASE = "3a02c2da6eab136430b973218067b7a35ca5a769"
DOCUMENTATION_BASE_HEAD = "37ccdfaa1c409becd1123a0d2f0f9a9ae8439d0a"
DOCUMENTATION_BRANCH = "fix/dev-protected-documentation-range"
DOCUMENTATION_TEST = "scripts/ops/test_dev_documentation_continuation.py"
DOCUMENTATION_PROSE = {"docs/context/MAINTENANCE.md", "docs/operations/DEV-RUNTIME-UPDATES.md"}
DOCUMENTATION_CHECKER = {"scripts/check-docs.mjs": "e8146e70b25d530ee4d1ccf2664a616513ecb162",
                         "scripts/tests/check-docs.test.mjs": "febe353fea34eb0bcacb5e082e8a78858a9de654"}
DOCUMENTATION_CHANGES = {MODULE, DOCUMENTATION_TEST, REGISTRY, *DOCUMENTATION_CHECKER, *DOCUMENTATION_PROSE}
DOCUMENTATION_REVIEWS = (*COMBINED_REVIEWS, "context")


def documentation_review(g, api, source, base, head, branch=None):
    linked = api.pages(f"{g.PREFIX}/commits/{source}/pulls")
    require(g, len(linked) == 1 and type(linked[0].get("number")) is int
            and linked[0].get("merge_commit_sha") == source and linked[0].get("head", {}).get("sha") == head,
            "DOCUMENTATION_MERGE_UNVERIFIED")
    name = linked[0].get("head", {}).get("ref")
    require(g, isinstance(name, str) and name and (branch is None or name == branch), "DOCUMENTATION_BRANCH_CHANGED")
    pr = g._repair_pr(api, linked[0]["number"], name)
    recorded = pr["base"]["sha"]
    require(g, (recorded == base or (branch is None and g._descends_from(api, base, recorded)))
            and pr["head"]["sha"] == head and pr["merge_commit_sha"] == source
            and g.ci_evidence.commit(api, head)["tree"]["sha"] == g.ci_evidence.commit(api, source)["tree"]["sha"],
            "DOCUMENTATION_MERGE_TREE_CHANGED")
    return pr


def protected_documentation_passed(g, api, source):
    # Weekly reviews can attach another identically named check to the same SHA.
    # The immutable merge is qualified by its own native push workflow.
    workflow = g.CHECK_WORKFLOWS["Documentation references"]
    runs = api.pages(f"{g.PREFIX}/actions/workflows/{workflow.rsplit('/', 1)[-1]}/runs?event=push&head_sha={source}", "workflow_runs")
    if len(runs) != 1:
        return False
    run = runs[0]
    if not (g._valid_run(run, source, workflow) and run.get("workflow_id") == 423412887
            and run.get("event") == "push" and run.get("head_branch") == "main" and run.get("run_attempt") == 1
            and g.ci_evidence.positive(run.get("id"))):
        return False
    jobs = api.pages(f"{g.PREFIX}/actions/runs/{run['id']}/attempts/1/jobs", "jobs")
    matches = [job for job in jobs if job.get("name") == "Documentation references"]
    if len(matches) != 1:
        return False
    job = matches[0]
    checks = [s for s in job.get("steps", []) if s.get("name") == "Check reference integrity and reviewed source"]
    return (job.get("run_id") == run["id"] and job.get("run_attempt") == 1 and job.get("head_sha") == source
            and job.get("status") == "completed" and job.get("conclusion") == "success"
            and len(checks) == 1 and checks[0].get("status") == "completed" and checks[0].get("conclusion") == "success")


def documentation_continuation(g, api, source, current, operation):
    if operation not in (None, "stage", "promote"):
        return False
    cursor, files = source, current
    for _ in range(CONTROL_HISTORY_LIMIT):
        parents = g._commit_parents(api, cursor)
        require(g, len(parents) == 2, "DOCUMENTATION_MERGE_PARENTS_CHANGED")
        base, head = parents
        before = g._files(api, base)
        delta = g._file_delta(before, files)
        require(g, delta and all(new and new[:2] == ("100644", "blob") and (old is None or old[:2] == new[:2])
                                 for old, new in delta.values()), "DOCUMENTATION_FILES_CHANGED")
        if REGISTRY in delta:
            registry_matches(g, api, before, files, DOCUMENTATION_REVIEWS)
        if base == DOCUMENTATION_BASE:
            require(g, set(delta) == DOCUMENTATION_CHANGES and g._commit_parents(api, head) == [base]
                    and all(files[path][2] == blob for path, blob in DOCUMENTATION_CHECKER.items()),
                    "DOCUMENTATION_REPAIR_CHANGED")
            pr = documentation_review(g, api, cursor, base, head, DOCUMENTATION_BRANCH)
            require(g, g._commit_parents(api, base) == [READBACK_BASE, DOCUMENTATION_BASE_HEAD]
                    and readback_controller(g, api, base, DOCUMENTATION_BASE_HEAD, before, operation),
                    "DOCUMENTATION_ORIGINAL_CONTROLLER_CHANGED")
            if operation is not None:
                tree = g.ci_evidence.commit(api, head)["tree"]["sha"]
                original_readback_ci(g, api, pr, head, tree, before, files, (base,))
                require(g, protected_documentation_passed(g, api, source),
                        "DOCUMENTATION_PROTECTED_CHECK_REQUIRED")
            require(g, documentation_review(g, api, cursor, base, head, DOCUMENTATION_BRANCH) == pr,
                    "DOCUMENTATION_REVIEW_CHANGED")
            return True
        # Every intervening protected merge must carry only review metadata or
        # prose. A later revert cannot erase a prior executable change.
        require(g, set(delta) <= DOCUMENTATION_PROSE | {LEDGER, REGISTRY}, "DOCUMENTATION_ONLY_REQUIRED")
        documentation_review(g, api, cursor, base, head)
        cursor, files = base, before
    raise g.GitHubError("DEV_FEEDBACK_DOCUMENTATION_LINEAGE_UNVERIFIED")


SOURCE_READ_BASE = "a3dfd931fb3b79abd2c61c1b14c43050876635f0"
SOURCE_READ_DRAFT = "bd5571b3eadb4df6462ac97a399e82d4c11590ed"
SOURCE_READ_INTEGRATION = "2beb945c876dd362b77bc595e332f08b5f63cd74"
SOURCE_READ_REVIEWED = "f2824099a777b09bec5430b7ebbd310e8e0c6f1d"
SOURCE_READ_APP_IMPLEMENTATION = "33e892354aeaa7b44287ce02d5ea126f1d38b82b"
SOURCE_READ_APP_REVIEWED = "349932f05e45c29faf33334d71fb3abbc9119601"
SOURCE_READ_CHECKPOINT = "e115a50a5a42ede578b03373ab97ba16663b0dc6"
SOURCE_READ_BRANCH = "repair/dev-source-object-reads"
SOURCE_READ_TEST = "scripts/ops/test_dev_source_read_continuation.py"


def source_read_continuation(g, api, source, current, operation):
    """Qualify the exact reviewed app-only stage on the protected #318 base."""
    if operation not in (None, "stage", "promote"):
        return False
    parents = g._commit_parents(api, source)
    require(g, len(parents) == 2 and parents[0] == SOURCE_READ_BASE
            and g._commit_parents(api, parents[1]) == [SOURCE_READ_CHECKPOINT]
            and g._commit_parents(api, SOURCE_READ_CHECKPOINT) == [SOURCE_READ_APP_REVIEWED]
            and g._commit_parents(api, SOURCE_READ_APP_REVIEWED) == [SOURCE_READ_APP_IMPLEMENTATION]
            and g._commit_parents(api, SOURCE_READ_APP_IMPLEMENTATION) == [SOURCE_READ_REVIEWED]
            and g._commit_parents(api, SOURCE_READ_REVIEWED) == [SOURCE_READ_INTEGRATION]
            and g._commit_parents(api, SOURCE_READ_INTEGRATION) == [SOURCE_READ_DRAFT, SOURCE_READ_BASE],
            "SOURCE_READ_MERGE_PARENTS_CHANGED")
    head = parents[1]
    checkpoint = g._files(api, SOURCE_READ_CHECKPOINT)
    delta = g._file_delta(checkpoint, current)
    require(g, set(delta) == {MODULE, SOURCE_READ_TEST, REGISTRY, "docs/operations/DEV-RUNTIME-UPDATES.md"}
            and all(new and new[:2] == ("100644", "blob") and (old is None or old[:2] == new[:2])
                    for old, new in delta.values()), "SOURCE_READ_CHECKPOINT_CHANGED")
    registry_matches(g, api, checkpoint, current)
    base = g._files(api, SOURCE_READ_BASE)
    def reviewed():
        pr = documentation_review(g, api, source, SOURCE_READ_BASE, head)
        require(g, pr.get("number") == 308 and pr["head"]["ref"] == SOURCE_READ_BRANCH,
                "SOURCE_READ_REVIEW_CHANGED")
        return pr
    pr = reviewed()
    require(g, documentation_continuation(g, api, SOURCE_READ_BASE, base, operation), "SOURCE_READ_PREDECESSOR_CHANGED")
    if operation is not None:
        tree = g.ci_evidence.commit(api, head)["tree"]["sha"]
        original_readback_ci(g, api, pr, head, tree, base, current, (SOURCE_READ_BASE,))
        require(g, protected_documentation_passed(g, api, source), "SOURCE_READ_PROTECTED_CHECK_REQUIRED")
    require(g, reviewed() == pr, "SOURCE_READ_REVIEW_CHANGED")
    return True


def runtime_history_controller(g, api, source, current, *, operation=None):
    """Verify the exact acquisition fix, its reviewed protected merge and the unmodified application."""
    application = RUNTIME_HISTORY_APPLICATION
    if SOURCE_READ_TEST in current:
        return source_read_continuation(g, api, source, current, operation)
    if DOCUMENTATION_TEST in current:
        return documentation_continuation(g, api, source, current, operation)
    parents = g._commit_parents(api, source)
    if len(parents) == 2 and parents[0] == READBACK_BASE:
        return readback_controller(g, api, source, parents[1], current, operation)
    if len(parents) != 2 or parents[0] != application:
        return False
    linked = api.pages(f"{g.PREFIX}/commits/{source}/pulls")
    require(g, len(linked) == 1 and isinstance(linked[0], dict) and linked[0].get("merge_commit_sha") == source
            and type(linked[0].get("number")) is int, "RUNTIME_HISTORY_UNIQUE_PR_REQUIRED")
    number, sealed = linked[0]["number"], parents[1]

    def verify_pr():
        pr = g._repair_pr(api, number, RUNTIME_HISTORY_BRANCH)
        require(g, pr["merge_commit_sha"] == source and pr["base"]["sha"] == application
                and pr["head"]["sha"] == sealed, "RUNTIME_HISTORY_PR_CHANGED")

    verify_pr()
    lineage = g._commit_parents(api, sealed)
    require(g, len(lineage) == 1 and g._descends_from(api, lineage[0], application)
            and g.ci_evidence.commit(api, application)["tree"]["sha"] == RUNTIME_HISTORY_TREE
            and g.ci_evidence.commit(api, sealed)["tree"]["sha"] == g.ci_evidence.commit(api, source)["tree"]["sha"],
            "RUNTIME_HISTORY_GRAPH_CHANGED")
    core = lineage[0]
    original, prepared = (g._files(api, sha) for sha in (application, core))
    delta = g._file_delta(original, prepared)
    require(g, delta.keys() - {REGISTRY} == RUNTIME_HISTORY_PATHS
            and all(after and after[:2] == ("100644", "blob") and (not before or before[:2] == after[:2])
                    for before, after in delta.values())
            and all(prepared[path][2] == digest for path, digest in RUNTIME_HISTORY_BLOBS.items()),
            "RUNTIME_HISTORY_CORE_CHANGED")
    seal_delta = g._file_delta(prepared, current)
    require(g, seal_delta.keys() - {REGISTRY} == {RUNTIME_HISTORY_SEAL}
            and RUNTIME_HISTORY_SEAL not in prepared and current[RUNTIME_HISTORY_SEAL][:2] == ("100644", "blob"),
            "RUNTIME_HISTORY_SEAL_CHANGED")
    checkpoint, _ = g.ci_evidence.policy_json(api, current, RUNTIME_HISTORY_SEAL)
    require(g, checkpoint == {"checkpoint": core}, "RUNTIME_HISTORY_SEAL_CHANGED")
    for previous, following in ((original, prepared), (prepared, current)):
        if previous.get(REGISTRY) != following.get(REGISTRY):
            registry_matches(g, api, previous, following)
    verify_pr()
    return True


# An operator checkpoint is enrolled by the protected review AFTER the genuine
# application and normalized operator sync exist. Never initialize with a projected SHA.
# Application, tree, operator sync, sync tree, and separately protected runtime bases.
FORWARD_PROVIDER_CHECKPOINT = ('fea6ad52be801d78852a42770c817cfbd5dd9f00', '60664c04c7743bd569265924f2af7364e53d7563', '5febd2de0226f1c24e97566977360baa2b7ccde7', '58c8f4cd17e6ac9b6d1a6f88b8559bf0552c495a', 'e71c4e696a6a41a685cd94bc53ba4083348d0856', 'a3dfd931fb3b79abd2c61c1b14c43050876635f0', 'd35031bc4ac18b77bb7f4dfcee58cf15916c624e', '350a76f0586697e105270d35506f5cb0f6db645a')
FORWARD_PROVIDER_READ_BLOBS = {
    "scripts/ops/dev_runtime_images.py": "119bf547c90d19867bf829b6bba389d22fe65b77",
    "scripts/ops/dev_runtime_update.py": "5785251e5f55b8827db04ac06fbed40d22152618",
}
# These are the reviewed heads of #317 and #305 before the post-repair synchronization.
FORWARD_PROVIDER_RUNTIME_PR = 317
FORWARD_PROVIDER_RUNTIME_HEAD = "add7d63c69b27599e8223fa23200f4fad1a9b3ac"
FORWARD_PROVIDER_PRE_REPAIR_HEAD = "17413ae2e417d57019057b121f7c4db82c5914c3"
FORWARD_PROVIDER_POST_REPAIR_READ_BLOBS = {
    "scripts/ops/dev_runtime_images.py": "fa3ec6356c1776c1cb7211836c59a8f385b74609",
    "scripts/ops/dev_runtime_update.py": "595ac9265f7eb2462d7a4ff0c7f384e7c98b7bfd",
}
FORWARD_PROVIDER_POST_HISTORY_HEAD = "40841c7f481f14dc5bd95dae2de7085fefaf16e9"
FORWARD_PROVIDER_RECOVERY_READ_BLOBS = {
    "scripts/ops/dev_runtime_images.py": "86536c7e2808489d68b2da0ba552c2e485b484ac",
    "scripts/ops/dev_runtime_update.py": "58f01474cad95fc8853e75700704a247df37e3da",
}
FORWARD_PROVIDER_POST_RECOVERY_HEAD = "a6181710f5dcd07ff2829c61af7b5e5934b98486"
FORWARD_PROVIDER_APP_STAGE_READ_BLOBS = {
    "scripts/ops/dev_runtime_images.py": "d4e7970c5c04b58ea34f4e7c80bee22f78ffa1bb",
    "scripts/ops/dev_runtime_update.py": "2e37d11c4745c87163bbd4c4c6e2657ef5a91942",
}
FORWARD_SERVING_CONTROLLER = "d35031bc4ac18b77bb7f4dfcee58cf15916c624e"
FORWARD_PROVIDER_POST_APP_STAGE_HEAD = "350a76f0586697e105270d35506f5cb0f6db645a"
FORWARD_PROVIDER_SERVING_READ_BLOBS = {
    "scripts/ops/dev_runtime_images.py": "57bfdbdd8682ca9da8edbb36058e6ccc5383328b",
    "scripts/ops/dev_runtime_update.py": "5c3914b22afa0f44612d25082064234327b80876",
    "scripts/ops/dev_promoted_design_baseline.py": "2b4eaabee32856642138a3e65ea20fa44605a9cf",
}
FORWARD_PROVIDER_PR = 305
FORWARD_PROVIDER_BRANCH = "prepare/dev-provider-worker-handoff-controller"
FORWARD_PROVIDER_HEAD = "f8e5834495593f3e8c1abf01c1a0a7fead5c612a"


def forward_provider_controller(g, api, candidate, source):
    """Verify the #305 successor for static TEST hold and provider evidence reads."""
    enrollment = FORWARD_PROVIDER_CHECKPOINT
    if enrollment is None:
        return False
    require(g, isinstance(enrollment, tuple) and len(enrollment) in (4, 5, 6, 7, 8)
            and all(isinstance(item, str) and g.SHA.fullmatch(item) for item in enrollment),
            "FORWARD_OPERATOR_ENROLLMENT_INVALID")
    application, application_tree, prepared, prepared_tree = enrollment[:4]
    if candidate != application:
        return False
    initial = g._repair_pr(api, FORWARD_PR, FORWARD_BRANCH)
    record = g._repair_pr(api, FORWARD_PROVIDER_PR, FORWARD_PROVIDER_BRANCH)
    if record["merge_commit_sha"] != source:
        return False
    linked = api.pages(f"{g.PREFIX}/commits/{source}/pulls")
    require(g, len(linked) == 1 and isinstance(linked[0], dict) and linked[0].get("number") == FORWARD_PROVIDER_PR
            and linked[0].get("merge_commit_sha") == source, "FORWARD_OPERATOR_PR_CHANGED")
    base, previous_head, read_blobs = application, FORWARD_PROVIDER_HEAD, FORWARD_PROVIDER_READ_BLOBS
    if len(enrollment) >= 5:
        base = enrollment[4]
        runtime = g._repair_pr(api, FORWARD_PROVIDER_RUNTIME_PR, RUNTIME_HISTORY_BRANCH)
        require(g, runtime["merge_commit_sha"] == base and runtime["base"]["sha"] == application
                and runtime["head"]["sha"] == FORWARD_PROVIDER_RUNTIME_HEAD
                and runtime_history_controller(g, api, base, g._files(api, base)), "FORWARD_OPERATOR_RUNTIME_BASE_CHANGED")
        previous_head, read_blobs = FORWARD_PROVIDER_PRE_REPAIR_HEAD, FORWARD_PROVIDER_POST_REPAIR_READ_BLOBS
    recorded_bases = {base}
    if len(enrollment) >= 6:
        # GitHub can retain the PR's previous main SHA in its base metadata. Its
        # actual merge parent, synchronized parent and both complete trees are checked below.
        require(g, base == READBACK_BASE, "FORWARD_OPERATOR_RUNTIME_BASE_CHANGED")
        base = enrollment[5]
        files = g._files(api, base)
        require(g, DOCUMENTATION_TEST in files and documentation_continuation(g, api, base, files, None)
                and protected_documentation_passed(g, api, base), "FORWARD_OPERATOR_RECOVERY_BASE_CHANGED")
        recorded_bases.add(base)
        previous_head, read_blobs = FORWARD_PROVIDER_POST_HISTORY_HEAD, FORWARD_PROVIDER_RECOVERY_READ_BLOBS
    if len(enrollment) >= 7:
        require(g, base == SOURCE_READ_BASE, "FORWARD_OPERATOR_RECOVERY_BASE_CHANGED")
        base = enrollment[6]
        files = g._files(api, base)
        # Verify the recovery controller’s original CI and protected push before accepting its code.
        require(g, SOURCE_READ_TEST in files and source_read_continuation(g, api, base, files, "stage"),
                "FORWARD_OPERATOR_APP_STAGE_BASE_CHANGED")
        recorded_bases.add(base)
        previous_head, read_blobs = FORWARD_PROVIDER_POST_RECOVERY_HEAD, FORWARD_PROVIDER_APP_STAGE_READ_BLOBS
    prepared_parents = [previous_head, base]
    retained = {}
    if len(enrollment) == 8:
        require(g, base == FORWARD_SERVING_CONTROLLER and enrollment[7] == FORWARD_PROVIDER_POST_APP_STAGE_HEAD,
                "FORWARD_OPERATOR_SERVING_BASE_CHANGED")
        # The predecessor already contains the protected #308 merge. Preserve its
        # original registration and seal while the same PR adds the serving gate.
        prepared_parents = [FORWARD_PROVIDER_POST_APP_STAGE_HEAD]
        retained[PROMOTED_OPERATOR_SEAL] = g._files(api, prepared_parents[0])[PROMOTED_OPERATOR_SEAL]
        read_blobs = FORWARD_PROVIDER_SERVING_READ_BLOBS
    sealed = record["head"]["sha"]
    seal_parent = g._commit_parents(api, sealed)
    require(g, len(seal_parent) == 1 and initial["merge_commit_sha"] == application
            and record["base"]["sha"] in recorded_bases and g._commit_parents(api, source) == [base, sealed]
            and g.ci_evidence.commit(api, application)["tree"]["sha"] == application_tree
            and g.ci_evidence.commit(api, source)["tree"]["sha"] == g.ci_evidence.commit(api, sealed)["tree"]["sha"],
            "FORWARD_OPERATOR_MERGE_CHANGED")
    enrolled = seal_parent[0]
    require(g, g._commit_parents(api, enrolled) == [prepared]
            and g._commit_parents(api, prepared) == prepared_parents
            and g.ci_evidence.commit(api, prepared)["tree"]["sha"] == prepared_tree,
            "FORWARD_OPERATOR_CHECKPOINT_CHANGED")
    release = matching_release(g, api, application)
    require(g, release is not None and release.head == FORWARD_HEAD
            and release_verify_merge(g, api, release, application), "FORWARD_OPERATOR_APPLICATION_CHANGED")
    before, qualified, current = (g._files(api, sha) for sha in (prepared, enrolled, sealed))
    base_files = g._files(api, base)
    provider = "scripts/ops/dev_provider_controller.py"
    delta = g._file_delta(base_files, before)
    require(g, provider in delta and before.get(provider) == g._files(api, FORWARD_PROVIDER_HEAD).get(provider)
            and all(before.get(path) == ("100644", "blob", digest) for path, digest in read_blobs.items())
            and all(before.get(path) == value for path, value in retained.items())
            and set(delta) <= {MODULE, REGISTRY, provider, *retained, "scripts/ops/test_dev_promoted_operator.py",
                               "docs/operations/DEV-RUNTIME-UPDATES.md", *read_blobs}
            and all(old and new and old[:2] == new[:2] == ("100644", "blob") for old, new in delta.values()),
            "FORWARD_OPERATOR_APPLICATION_FILES_CHANGED")
    if REGISTRY in delta:
        registry_matches(g, api, base_files, before)
    # Prepare all source, tests and documentation in the reviewed prior checkpoint.
    # The registration adds only the non-self-referential sync identity to this verifier;
    # the seal then records the independent native PR's exact reviewed commit.
    for start, end, only in ((before, qualified, MODULE), (qualified, current, PROMOTED_OPERATOR_SEAL)):
        delta = g._file_delta(start, end)
        require(g, delta.keys() - {REGISTRY} == {only} and all(
            old and new and old[:2] == new[:2] == ("100644", "blob") for old, new in delta.values()),
            "FORWARD_OPERATOR_FILES_CHANGED")
        if REGISTRY in delta:
            registry_matches(g, api, start, end)
    old_sha = before[MODULE][2]
    blob = api.request(f"{g.PREFIX}/git/blobs/{old_sha}")
    require(g, isinstance(blob, dict) and blob.get("sha") == old_sha and blob.get("encoding") == "base64"
            and isinstance(blob.get("content"), str) and len(blob["content"]) < 200000, "FORWARD_OPERATOR_SOURCE_CHANGED")
    try:
        previous_bytes = base64.b64decode("".join(blob["content"].split()), validate=True)
    except ValueError:
        raise g.GitHubError("DEV_FEEDBACK_FORWARD_OPERATOR_SOURCE_CHANGED") from None
    def git_blob(content):
        return hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()
    empty = b"\nFORWARD_PROVIDER_CHECKPOINT = None\n"
    registered = ("\nFORWARD_PROVIDER_CHECKPOINT = " + repr(enrollment) + "\n").encode()
    require(g, git_blob(previous_bytes) == old_sha and previous_bytes.count(empty) == 1
            and git_blob(previous_bytes.replace(empty, registered)) == qualified[MODULE][2],
            "FORWARD_OPERATOR_SOURCE_CHANGED")
    seal, _ = g.ci_evidence.policy_json(api, current, PROMOTED_OPERATOR_SEAL)
    require(g, seal == {"checkpoint": enrolled} and current == g._files(api, source),
            "FORWARD_OPERATOR_SEAL_CHANGED")
    require(g, g._repair_pr(api, FORWARD_PR, FORWARD_BRANCH) == initial
            and g._repair_pr(api, FORWARD_PROVIDER_PR, FORWARD_PROVIDER_BRANCH) == record,
            "FORWARD_OPERATOR_PR_CHANGED")
    return True


# Register only the reviewed #306 synchronization after it exists. The next commit
# makes the immutable reusable workflow, then its child binds the two caller pins.
FIXED_CHECKPOINT = ('b6922fafc1aaf411e0cd7e41773e243bb74dfb15', '86018b06afbe65ca783350ea1f40e280348cea95')
FIXED_PREVIOUS = "e153ffbdeac0e3de4d16a80019903c8b981ebba0"
FIXED_PROVIDER_HEAD = "a3a662f3cd28288fd538eb1f09e3186c31e6f8f6"
FIXED_OLD_SIGNER = "2cd5a3a37d58eb5e704c2834915b5cb2ecf4faa9"
FIXED_BRANCH = "prepare/dev-fixed-build-caller"
FIXED_CALLER = ".github/workflows/jems-dev-runtime-images.yml"
FIXED_PIN = "scripts/ops/fixed-build/witness-sha"


def fixed_pin_change(g, api, before, after, path, old, new):
    entry = before.get(path)
    require(g, entry and entry[:2] == ("100644", "blob"), "FIXED_PIN_SOURCE_CHANGED")
    obj = api.request(f"{g.PREFIX}/git/blobs/{entry[2]}")
    require(g, obj.get("sha") == entry[2] and obj.get("encoding") == "base64"
            and isinstance(obj.get("content"), str) and len(obj["content"]) <= 200000, "FIXED_PIN_SOURCE_CHANGED")
    raw = base64.b64decode("".join(obj["content"].split()), validate=True)
    def blob(data):
        return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    require(g, blob(raw) == entry[2] and raw.count(old) == 1
            and after.get(path) == ("100644", "blob", blob(raw.replace(old, new))), "FIXED_PIN_CHANGE_UNVERIFIED")


def fixed_build_controller(g, api, candidate, source):
    """Return the immutable OCI source for the original normal #306 merge only."""
    if FIXED_CHECKPOINT is None or candidate != FORWARD_PROVIDER_CHECKPOINT[0]:
        return None
    baseline, tree = FIXED_CHECKPOINT
    provider = g._repair_pr(api, FORWARD_PROVIDER_PR, FORWARD_PROVIDER_BRANCH)
    base = provider["merge_commit_sha"]
    if source == base:
        return None
    pr = g._repair_pr(api, 306, FIXED_BRANCH)
    if source != pr["merge_commit_sha"]:
        return None
    sync = pr["head"]["sha"]
    linked = api.pages(f"{g.PREFIX}/commits/{source}/pulls")
    require(g, len(linked) == 1 and linked[0].get("number") == 306 and linked[0].get("merge_commit_sha") == source
            and pr["base"]["sha"] == base and provider["head"]["sha"] == FIXED_PROVIDER_HEAD
            and forward_provider_controller(g, api, candidate, base), "FIXED_PREDECESSOR_UNVERIFIED")
    def parents(sha):
        return g._commit_parents(api, sha)
    def tree_of(sha):
        return g.ci_evidence.commit(api, sha)["tree"]["sha"]
    sync_parents = parents(sync)
    require(g, parents(source) == [base, sync] and len(sync_parents) == 2 and sync_parents[1] == base,
            "FIXED_PROTECTED_MERGE_CHANGED")
    controller = sync_parents[0]
    first = parents(controller)
    require(g, len(first) == 1 and parents(first[0]) == [baseline]
            and parents(baseline) == [FIXED_PREVIOUS]
            and tree_of(baseline) == tree and tree_of(source) == tree_of(sync) == tree_of(controller),
            "FIXED_REVIEWED_LINEAGE_CHANGED")
    signer = first[0]
    before, signed, pinned = (g._files(api, sha) for sha in (baseline, signer, controller))
    for start, end, paths in ((before, signed, {MODULE}), (signed, pinned, {FIXED_CALLER, FIXED_PIN})):
        delta = g._file_delta(start, end)
        require(g, delta.keys() - {REGISTRY} == paths, "FIXED_REVIEWED_FILES_CHANGED")
        if REGISTRY in delta:
            registry_matches(g, api, start, end)
    fixed_pin_change(g, api, before, signed, MODULE, b"\nFIXED_CHECKPOINT = None\n",
                     ("\nFIXED_CHECKPOINT = " + repr(FIXED_CHECKPOINT) + "\n").encode())
    fixed_pin_change(g, api, signed, pinned, FIXED_CALLER, ("@"+FIXED_OLD_SIGNER+"\n").encode(),
                     ("@"+signer+"\n").encode())
    fixed_pin_change(g, api, signed, pinned, FIXED_PIN, (FIXED_OLD_SIGNER+"\n").encode(), (signer+"\n").encode())
    require(g, g._repair_pr(api, 306, FIXED_BRANCH) == pr
            and g._repair_pr(api, FORWARD_PROVIDER_PR, FORWARD_PROVIDER_BRANCH) == provider,
            "FIXED_PROTECTED_RECORD_CHANGED")
    return controller


# One specifically reviewed successor of #306 for initial paid commissioning.
# The registration commit changes only this marker and documentation review.
INITIAL_PROVIDER_CHECKPOINT = ('df6e66c57285c3d612604ee2814b29523d95745d', '72da4d0b04b57737620512b51773a599706c2676')
INITIAL_PROVIDER_BASE = "4f0d14a87a12a1c3e2611f37f43995345137848a"
INITIAL_PROVIDER_FIXED_SOURCE = "8c1c94177a44394348f83e0af376764dc90a2619"
INITIAL_PROVIDER_PR = 320
INITIAL_PROVIDER_BRANCH = "repair/dev-initial-provider-budget"
INITIAL_PROVIDER_PATHS = frozenset({
    MODULE, REGISTRY, "docs/operations/DEV-RUNTIME-UPDATES.md",
    "scripts/deployment/dev_release.py", "scripts/deployment/dev_contract.py", "scripts/deployment/dev_config.py",
    "scripts/ops/dev_provider_controller.py",
    "scripts/ops/test_dev_provider_controller.py", "scripts/ops/dev_runtime_images.py",
    "scripts/ops/test_dev_promoted_operator.py",
})


def initial_provider_controller(g, api, candidate, source, current, *, provider_read=False):
    """Admit the exact reviewed #320 merge, never an ordinary application update."""
    enrollment = INITIAL_PROVIDER_CHECKPOINT
    if enrollment is None or candidate != RUNTIME_HISTORY_APPLICATION or source == INITIAL_PROVIDER_BASE:
        return False
    parents = g._commit_parents(api, source)
    if len(parents) != 2 or parents[0] != INITIAL_PROVIDER_BASE:
        return False
    require(g, isinstance(enrollment, tuple) and len(enrollment) == 2
            and all(g.SHA.fullmatch(v) for v in enrollment), "INITIAL_PROVIDER_ENROLLMENT_INVALID")
    checkpoint, checkpoint_tree = enrollment
    record = g._repair_pr(api, INITIAL_PROVIDER_PR, INITIAL_PROVIDER_BRANCH)
    head = record["head"]["sha"]
    require(g, record.get("merge_commit_sha") == source and record["base"]["sha"] == INITIAL_PROVIDER_BASE
            and parents == [INITIAL_PROVIDER_BASE, head]
            and record.get("merged_by", {}).get("id") == 356692244,
            "INITIAL_PROVIDER_PROTECTED_MERGE_REQUIRED")
    linked = api.pages(f"{g.PREFIX}/commits/{source}/pulls")
    require(g, len(linked) == 1 and linked[0].get("number") == INITIAL_PROVIDER_PR
            and linked[0].get("merge_commit_sha") == source, "INITIAL_PROVIDER_UNIQUE_PR_REQUIRED")
    require(g, fixed_build_controller(g, api, candidate, INITIAL_PROVIDER_BASE) == INITIAL_PROVIDER_FIXED_SOURCE
            and g._descends_from(api, checkpoint, INITIAL_PROVIDER_BASE)
            and g.ci_evidence.commit(api, checkpoint)["tree"]["sha"] == checkpoint_tree,
            "INITIAL_PROVIDER_CHECKPOINT_REQUIRED")
    # The final review stamp may be a separate, registry-only commit. The
    # registration itself must be a single child of the immutable checkpoint.
    registered = head
    ancestry = g._commit_parents(api, head)
    require(g, len(ancestry) == 1, "INITIAL_PROVIDER_REGISTRATION_REQUIRED")
    if ancestry[0] != checkpoint:
        registered = ancestry[0]
        require(g, g._commit_parents(api, registered) == [checkpoint],
                "INITIAL_PROVIDER_REGISTRATION_REQUIRED")
        review_delta = g._file_delta(g._files(api, registered), g._files(api, head))
        require(g, set(review_delta) == {REGISTRY}, "INITIAL_PROVIDER_FINAL_REVIEW_FILES_CHANGED")
        registry_matches(g, api, g._files(api, registered), g._files(api, head), areas=("delivery",))
    base, prepared, sealed = (g._files(api, v) for v in (INITIAL_PROVIDER_BASE, checkpoint, head))
    delta = g._file_delta(base, prepared)
    require(g, set(delta) == INITIAL_PROVIDER_PATHS and
            all(old and new and old[:2] == new[:2] == ("100644", "blob")
                for old, new in delta.values()), "INITIAL_PROVIDER_PREPARED_FILES_CHANGED")
    registry_matches(g, api, base, prepared, areas=("delivery",))
    qualified = g._files(api, registered)
    require(g, set(g._file_delta(prepared, qualified)) - {REGISTRY} == {MODULE},
            "INITIAL_PROVIDER_REGISTRATION_FILES_CHANGED")
    if prepared[REGISTRY] != qualified[REGISTRY]:
        registry_matches(g, api, prepared, qualified, areas=("delivery",))
    fixed_pin_change(g, api, prepared, qualified, MODULE, b"\nINITIAL_PROVIDER_CHECKPOINT = None\n",
                     ("\nINITIAL_PROVIDER_CHECKPOINT = " + repr(enrollment) + "\n").encode())
    require(g, sealed == current == g._files(api, source)
            and g.ci_evidence.commit(api, head)["tree"]["sha"] == g.ci_evidence.commit(api, source)["tree"]["sha"],
            "INITIAL_PROVIDER_REVIEWED_TREE_REQUIRED")
    if provider_read:
        # The controller cannot authorize itself merely by appearing on main.
        # Verify its original PR receipt and a native protected documentation push.
        original_readback_ci(g, api, record, head, g.ci_evidence.commit(api, head)["tree"]["sha"],
                             base, sealed, (INITIAL_PROVIDER_BASE,))
        require(g, protected_documentation_passed(g, api, source),
                "INITIAL_PROVIDER_PROTECTED_CHECK_REQUIRED")
    require(g, g._repair_pr(api, INITIAL_PROVIDER_PR, INITIAL_PROVIDER_BRANCH) == record,
            "INITIAL_PROVIDER_PR_CHANGED")
    return True


# One exact dormant image successor. Its paid provider configuration is a
# separate, later installation; this enrollment cannot fund or enable AI.
SYNTHETIC_DEV_CHECKPOINT = ('481920c5cb674528aa51dc293e4cec49f0ef5e89', '1f5e866787026e7360aed617728db87ca7b5bd61')
SYNTHETIC_DEV_BASE = "c920ace17cbaeae70d358fd21d3c3db95604e692"
SYNTHETIC_DEV_PR = 321
SYNTHETIC_DEV_BRANCH = "repair/dev-synthetic-premium-privacy"
SYNTHETIC_DEV_REVIEWS = ("delivery", "services", "generation", "validation")
SYNTHETIC_DEV_PATHS = frozenset({
    MODULE, REGISTRY, "ARCHITECTURE-CURRENT.md", "docs/operations/DEV-RUNTIME-UPDATES.md",
    "server/actions/coordinator.ts", "server/actions/worker-cli.ts", "server/agent/model-policy.ts",
    "server/agent/openai.ts", "server/agent/premium-privacy.ts", "server/gateway.ts",
    "server/pipeline/premium-policy.ts", "server/pipeline/service.ts", "tests/premium-model-policy.test.ts",
    "scripts/ops/dev_runtime_images.py", "scripts/ops/dev_runtime_update.py",
    "scripts/ops/test_dev_synthetic_release.py", "scripts/ops/test_dev_repair_qualification.py",
})


def synthetic_dev_release(g, api, source, current=None, *, verify_ci=False):
    enrollment = SYNTHETIC_DEV_CHECKPOINT
    if enrollment is None or source == SYNTHETIC_DEV_BASE:
        return False
    parents = g._commit_parents(api, source)
    if len(parents) != 2 or parents[0] != SYNTHETIC_DEV_BASE:
        return False
    require(g, isinstance(enrollment, tuple) and len(enrollment) == 2
            and all(g.SHA.fullmatch(v) for v in enrollment), "SYNTHETIC_DEV_ENROLLMENT_INVALID")
    checkpoint, checkpoint_tree = enrollment
    record = g._repair_pr(api, SYNTHETIC_DEV_PR, SYNTHETIC_DEV_BRANCH)
    head = record["head"]["sha"]
    require(g, record["merge_commit_sha"] == source and record["base"]["sha"] == SYNTHETIC_DEV_BASE
            and parents == [SYNTHETIC_DEV_BASE, head]
            and record.get("merged_by", {}).get("id") == 356692244,
            "SYNTHETIC_DEV_OWNER_MERGE_REQUIRED")
    linked = api.pages(f"{g.PREFIX}/commits/{source}/pulls")
    require(g, len(linked) == 1 and linked[0].get("number") == SYNTHETIC_DEV_PR
            and linked[0].get("merge_commit_sha") == source, "SYNTHETIC_DEV_UNIQUE_PR_REQUIRED")
    before = g._files(api, SYNTHETIC_DEV_BASE)
    require(g, initial_provider_controller(g, api, RUNTIME_HISTORY_APPLICATION, SYNTHETIC_DEV_BASE, before)
            and g._descends_from(api, checkpoint, SYNTHETIC_DEV_BASE)
            and g.ci_evidence.commit(api, checkpoint)["tree"]["sha"] == checkpoint_tree,
            "SYNTHETIC_DEV_CHECKPOINT_REQUIRED")
    parent = g._commit_parents(api, head)
    require(g, len(parent) == 1, "SYNTHETIC_DEV_REGISTRATION_REQUIRED")
    registered = head
    if parent != [checkpoint]:
        registered = parent[0]
        require(g, g._commit_parents(api, registered) == [checkpoint],
                "SYNTHETIC_DEV_REGISTRATION_REQUIRED")
        require(g, set(g._file_delta(g._files(api, registered), g._files(api, head))) == {REGISTRY},
                "SYNTHETIC_DEV_FINAL_REVIEW_FILES_CHANGED")
    prepared, qualified, sealed = (g._files(api, v) for v in (checkpoint, registered, head))
    delta = g._file_delta(before, prepared)
    require(g, set(delta) == SYNTHETIC_DEV_PATHS and all(
            new and new[:2] == ("100644", "blob") and
            (old is None and path in ("server/agent/premium-privacy.ts", "scripts/ops/test_dev_synthetic_release.py")
             or old is not None and old[:2] == new[:2])
            for path, (old, new) in delta.items()), "SYNTHETIC_DEV_PREPARED_FILES_CHANGED")
    for left, right in ((before, prepared), (prepared, qualified), (qualified, sealed)):
        if left[REGISTRY] != right[REGISTRY]:
            registry_matches(g, api, left, right, areas=SYNTHETIC_DEV_REVIEWS)
    require(g, set(g._file_delta(prepared, qualified)) - {REGISTRY} == {MODULE},
            "SYNTHETIC_DEV_REGISTRATION_FILES_CHANGED")
    fixed_pin_change(g, api, prepared, qualified, MODULE, b"\nSYNTHETIC_DEV_CHECKPOINT = None\n",
                     ("\nSYNTHETIC_DEV_CHECKPOINT = " + repr(enrollment) + "\n").encode())
    merged = g._files(api, source)
    require(g, sealed == merged and (current is None or current == merged)
            and g.ci_evidence.commit(api, head)["tree"]["sha"] == g.ci_evidence.commit(api, source)["tree"]["sha"],
            "SYNTHETIC_DEV_REVIEWED_TREE_REQUIRED")
    if verify_ci:
        original_readback_ci(g, api, record, head, g.ci_evidence.commit(api, head)["tree"]["sha"],
                             before, sealed, (SYNTHETIC_DEV_BASE,))
        require(g, protected_documentation_passed(g, api, source),
                "SYNTHETIC_DEV_PROTECTED_CHECK_REQUIRED")
    require(g, g._repair_pr(api, SYNTHETIC_DEV_PR, SYNTHETIC_DEV_BRANCH) == record, "SYNTHETIC_DEV_PR_CHANGED")
    return True


# The exact #321 recovery operator is inert until a separately reviewed
# registration pins the prepared checkpoint/tree and independent original intent.
SYNTHETIC_STAGE_RECOVERY_CHECKPOINT = ('fbeede109efb00c1b2eedc8b66c836cf2d513256', 'f4a5a269cf2ae2aed618d035a5864845263935ea', '1796755260395237', 'b896bdc3bf4669262305c3027e2306775404e2b5c64a81b8f7bd4dd078cf8290')
SYNTHETIC_STAGE_RECOVERY_BASE = "ef53c4742bfd30b8f1dc0453ae9ff8cb6f10d58f"
SYNTHETIC_STAGE_RECOVERY_PR = 324
SYNTHETIC_STAGE_RECOVERY_BRANCH = "repair/dev-stage-failure-diagnostics"
SYNTHETIC_STAGE_RECOVERY_PATHS = frozenset({
    MODULE, "scripts/ops/dev_runtime_update.py", "scripts/ops/dev_runtime_images.py",
    "scripts/ops/dev_synthetic_stage_recovery.py", "scripts/ops/test_dev_synthetic_stage_recovery.py",
    "scripts/ops/test_dev_runtime_update.py", "scripts/ops/test_dev_synthetic_recovery_source.py",
    "docs/operations/DEV-RUNTIME-UPDATES.md", "DELIVERY-STATE.md",
})


def synthetic_stage_recovery_controller(g, api, candidate, source, current=None, *, verify_ci=False):
    enrollment = SYNTHETIC_STAGE_RECOVERY_CHECKPOINT
    if enrollment is None or candidate != SYNTHETIC_STAGE_RECOVERY_BASE or source == candidate:
        return False
    parents = g._commit_parents(api, source)
    if len(parents) != 2 or parents[0] != candidate:
        return False
    require(g, isinstance(enrollment, tuple) and len(enrollment) == 4
            and all(isinstance(v, str) for v in enrollment)
            and all(g.SHA.fullmatch(v) for v in enrollment[:2])
            and re.fullmatch(r"[1-9][0-9]{0,19}", enrollment[2])
            and re.fullmatch(r"[a-f0-9]{64}", enrollment[3]), "SYNTHETIC_STAGE_RECOVERY_ENROLLMENT_INVALID")
    checkpoint, tree, generation, digest = enrollment
    record = g._repair_pr(api, SYNTHETIC_STAGE_RECOVERY_PR, SYNTHETIC_STAGE_RECOVERY_BRANCH)
    head = record["head"]["sha"]
    require(g, record["merge_commit_sha"] == source and record["base"]["sha"] == candidate
            and parents == [candidate, head] and record.get("merged_by", {}).get("id") == 356692244,
            "SYNTHETIC_STAGE_RECOVERY_OWNER_MERGE_REQUIRED")
    linked = api.pages(f"{g.PREFIX}/commits/{source}/pulls")
    require(g, len(linked) == 1 and linked[0].get("number") == SYNTHETIC_STAGE_RECOVERY_PR
            and linked[0].get("merge_commit_sha") == source, "SYNTHETIC_STAGE_RECOVERY_UNIQUE_PR_REQUIRED")
    require(g, synthetic_dev_release(g, api, candidate, verify_ci=verify_ci)
            and g._descends_from(api, checkpoint, candidate)
            and g.ci_evidence.commit(api, checkpoint)["tree"]["sha"] == tree,
            "SYNTHETIC_STAGE_RECOVERY_CHECKPOINT_REQUIRED")
    ancestry = g._commit_parents(api, head)
    require(g, len(ancestry) == 1, "SYNTHETIC_STAGE_RECOVERY_REGISTRATION_REQUIRED")
    registered = head
    if ancestry != [checkpoint]:
        registered = ancestry[0]
        require(g, g._commit_parents(api, registered) == [checkpoint]
                and set(g._file_delta(g._files(api, registered), g._files(api, head))) == {REGISTRY},
                "SYNTHETIC_STAGE_RECOVERY_REGISTRATION_REQUIRED")
    base, prepared, qualified, sealed = (g._files(api, v) for v in (candidate, checkpoint, registered, head))
    delta = g._file_delta(base, prepared)
    require(g, set(delta) - {REGISTRY} == SYNTHETIC_STAGE_RECOVERY_PATHS
            and all(new and new[:2] == ("100644", "blob")
                    and (old is None or old[:2] == new[:2]) for old, new in delta.values()),
            "SYNTHETIC_STAGE_RECOVERY_FILES_CHANGED")
    for left, right in ((base, prepared), (prepared, qualified), (qualified, sealed)):
        if left[REGISTRY] != right[REGISTRY]:
            registry_matches(g, api, left, right, areas=("delivery",))
    require(g, set(g._file_delta(prepared, qualified)) - {REGISTRY} == {MODULE},
            "SYNTHETIC_STAGE_RECOVERY_REGISTRATION_FILES_CHANGED")
    fixed_pin_change(g, api, prepared, qualified, MODULE, b"\nSYNTHETIC_STAGE_RECOVERY_CHECKPOINT = None\n",
                     ("\nSYNTHETIC_STAGE_RECOVERY_CHECKPOINT = " + repr(enrollment) + "\n").encode())
    merged = g._files(api, source)
    require(g, merged == sealed and (current is None or current == merged)
            and g.ci_evidence.commit(api, head)["tree"]["sha"] == g.ci_evidence.commit(api, source)["tree"]["sha"],
            "SYNTHETIC_STAGE_RECOVERY_REVIEWED_TREE_REQUIRED")
    if verify_ci:
        original_readback_ci(g, api, record, head, g.ci_evidence.commit(api, head)["tree"]["sha"],
                             base, sealed, (candidate,))
        require(g, protected_documentation_passed(g, api, source), "SYNTHETIC_STAGE_RECOVERY_PROTECTED_CHECK_REQUIRED")
    require(g, g._repair_pr(api, SYNTHETIC_STAGE_RECOVERY_PR, SYNTHETIC_STAGE_RECOVERY_BRANCH) == record,
            "SYNTHETIC_STAGE_RECOVERY_PR_CHANGED")
    return True


# The separate registration follows the actual protected recovery and the three
# original successful phase reports. It cannot be derived from the proposed
# renderer or from an unsigned runtime request.
SYNTHETIC_PROVIDER_ENROLLMENT = ('2be9950cb74460f54d90570b6800670862738561', '7fb8af6e00ca161c8f04db1edf16d5b51a4addb8', '1904753b4558eb28c2568afa6fcb4eb3d9c163fe', ('48152004042', 147781291732, '7fa94a36fc4149369b229580e81d9375db0f86c9ff1f8489c43ff1f59bf4781a'), ('49953307200', 153970296383, 'd111a7512160e3ee6e7c360fe93c7b0ce9d52e0b59c24ed73cc12d9e51ab27bc'), ('49957391649', 153983903509, 'aef7ddb1350dbed3408cf15316b200a1ea721209b5de7946bd0792f5c6f26070'), '3cf86e317f79675c01eece7e6c4e624d6970c1a0')
SYNTHETIC_PROVIDER_STAGE_CONTROLLER = "3cf86e317f79675c01eece7e6c4e624d6970c1a0"
SYNTHETIC_PROVIDER_FORWARD_CONTROLLER = "2be9950cb74460f54d90570b6800670862738561"
SYNTHETIC_PROVIDER_FORWARD_HEAD = "7fd05fff17540b11d3570676520e9ddd4414e060"
SYNTHETIC_PROVIDER_STOPPED_RUN = 49924227893
SYNTHETIC_PROVIDER_RECOVERY_PUSH = 49927947916
SYNTHETIC_PROVIDER_STOP = ("49930582913", 153892774781, "failure",
                           "d4bb593bc09f2d062548bcb00102883b3283072adaf1eb4228abcb3f551a6a4c")
SYNTHETIC_PROVIDER_POST_STOP = ("49932589212", 153899778426, "success",
                                "e9b180e87364f00d194aa49ec2c7c45be49dd3f1060b33abcb214717488d6342")
SYNTHETIC_PROVIDER_ORIGINAL_STAGE = ("48152004042", 147781291732, "7fa94a36fc4149369b229580e81d9375db0f86c9ff1f8489c43ff1f59bf4781a")
SYNTHETIC_PROVIDER_BRANCH = "repair/dev-synthetic-premium-renderer"
SYNTHETIC_PROVIDER_PATHS = frozenset({
    MODULE, REGISTRY, LEDGER, "docs/operations/DEV-RUNTIME-UPDATES.md",
    "scripts/deployment/dev_config.py", "scripts/deployment/dev_release.py",
    "scripts/ops/dev_provider_controller.py", "scripts/ops/test_dev_provider_controller.py",
    "scripts/ops/dev_runtime_images.py", "scripts/ops/dev_runtime_update.py",
    "scripts/deployment/test_dev_stack.py", "scripts/ops/test_dev_stage_recovery.py",
    "scripts/ops/test_dev_synthetic_stage_recovery.py",
    "scripts/ops/test_dev_synthetic_provider_source.py",
    "scripts/ops/dev_promotion_incident.py", "scripts/ops/dev_incident_native_logs.py",
    "tests/test_environment_synthetic_premium_renderer.py",
})


PROVIDER_HISTORY_BASE = "ea05897db26b4af4240aec21e8794048eb7fef8f"
PROVIDER_HISTORY_ENROLLMENT = (331, 'fix/dev-322-provider-history', '2451393759cf035e28bd7ab3fd9fa5cc3ab9c76a', '941e933dd775935ee6230978e800c98652257f73')
PROVIDER_HISTORY_PATHS = frozenset({
    MODULE, REGISTRY, LEDGER, "docs/operations/DEV-RUNTIME-UPDATES.md",
    "scripts/ops/dev_runtime_images.py", "scripts/ops/test_dev_synthetic_provider_source.py",
    "scripts/ops/test_dev_provider_history_source.py",
})


def _provider_history_review(g, api, candidate, source, head, current, verify_ci):
    """Only the registered #331 child of the protected #322 renderer can replay its history."""
    base, pin = PROVIDER_HISTORY_BASE, PROVIDER_HISTORY_ENROLLMENT
    require(g, isinstance(pin, tuple) and len(pin) == 4 and type(pin[0]) is int
            and pin[:2] == (331, "fix/dev-322-provider-history")
            and all(isinstance(v, str) and g.SHA.fullmatch(v) for v in pin[2:]),
            "PROVIDER_HISTORY_ENROLLMENT_REQUIRED")
    number, branch, checkpoint, tree = pin
    record = documentation_review(g, api, source, base, head, branch)
    require(g, record["number"] == number and record.get("user", {}).get("id") == 356692244
            and record.get("merged_by", {}).get("id") == 356692244, "PROVIDER_HISTORY_OWNER_MERGE_REQUIRED")
    linked = api.pages(f"{g.PREFIX}/commits/{head}/pulls")
    require(g, len(linked) == 1 and linked[0].get("number") == number
            and linked[0].get("merge_commit_sha") == source and linked[0].get("head", {}).get("sha") == head,
            "PROVIDER_HISTORY_UNIQUE_PR_REQUIRED")
    require(g, g._commit_parents(api, head) == [checkpoint]
            and g.ci_evidence.commit(api, checkpoint)["tree"]["sha"] == tree
            and g._descends_from(api, checkpoint, base), "PROVIDER_HISTORY_CHECKPOINT_REQUIRED")
    before, prepared, sealed = (g._files(api, sha) for sha in (base, checkpoint, head))
    # Reopen #322 with its own unmodified tree and every original evidence check.
    require(g, g._commit_parents(api, base) == [SYNTHETIC_PROVIDER_FORWARD_CONTROLLER,
                                              "1475fc5d54cabc75b217d7f89e3da3b99d8afcdb"]
            and synthetic_provider_controller(g, api, candidate, base, before, verify_ci=verify_ci),
            "PROVIDER_HISTORY_RENDERER_REQUIRED")
    delta = g._file_delta(before, prepared)
    require(g, set(delta) == PROVIDER_HISTORY_PATHS
            and all(new and new[:2] == ("100644", "blob") and (old is None or old[:2] == new[:2])
                    for old, new in delta.values())
            and set(g._file_delta(prepared, sealed)) - {REGISTRY} == {MODULE}
            and sealed == g._files(api, source) and (current is None or current == sealed),
            "PROVIDER_HISTORY_SCOPE_CHANGED")
    for left, right in ((before, prepared), (prepared, sealed)):
        if left[REGISTRY] != right[REGISTRY]:
            registry_matches(g, api, left, right, areas=("delivery", "validation"))
    fixed_pin_change(g, api, prepared, sealed, MODULE, b"\nPROVIDER_HISTORY_ENROLLMENT = None\n",
                     ("\nPROVIDER_HISTORY_ENROLLMENT = " + repr(pin) + "\n").encode())
    if verify_ci:
        original_readback_ci(g, api, record, head, g.ci_evidence.commit(api, head)["tree"]["sha"],
                             before, sealed, (base,))
        require(g, protected_documentation_passed(g, api, source), "PROVIDER_HISTORY_PUSH_REQUIRED")
    require(g, documentation_review(g, api, source, base, head, branch) == record,
            "PROVIDER_HISTORY_MERGE_CHANGED")
    return True


def synthetic_provider_controller(g, api, candidate, source, current=None, *, verify_ci=False):
    """Admit only the registered renderer following the verified recovery."""
    enrollment = SYNTHETIC_PROVIDER_ENROLLMENT
    if enrollment is None or candidate != SYNTHETIC_STAGE_RECOVERY_BASE or source == candidate:
        return False
    require(g, isinstance(enrollment, tuple) and len(enrollment) in (6, 7)
            and all(isinstance(v, str) and g.SHA.fullmatch(v) for v in enrollment[:3])
            and all(isinstance(row, tuple) and len(row) == 3 and isinstance(row[0], str)
                    and re.fullmatch(r"[1-9][0-9]{0,19}", row[0]) and g.ci_evidence.positive(row[1])
                    and isinstance(row[2], str) and re.fullmatch(r"[a-f0-9]{64}", row[2]) for row in enrollment[3:6])
            and len({r[0] for r in enrollment[3:6]}) == len({r[1] for r in enrollment[3:6]}) == 3,
            "SYNTHETIC_PROVIDER_ENROLLMENT_INVALID")
    base, checkpoint, tree = enrollment[:3]
    parents = g._commit_parents(api, source)
    if len(enrollment) == 7 and len(parents) == 2 and parents[0] == PROVIDER_HISTORY_BASE:
        return _provider_history_review(g, api, candidate, source, parents[1], current, verify_ci)
    if len(parents) != 2 or parents[0] != base:
        return False
    head = parents[1]
    record = documentation_review(g, api, source, base, head, SYNTHETIC_PROVIDER_BRANCH)
    predecessor = synthetic_stage_recovery_controller
    if len(enrollment) == 7:
        # Reopen the exact #329 review, #327 controller and reserved #326
        # history. A preflight failure cannot substitute for a promotion.
        predecessor = interrupted_promotion_controller
        require(g, base == SYNTHETIC_PROVIDER_FORWARD_CONTROLLER
                and enrollment[6] == SYNTHETIC_PROVIDER_STAGE_CONTROLLER
                and enrollment[3] == SYNTHETIC_PROVIDER_ORIGINAL_STAGE
                and int(enrollment[5][0]) > int(enrollment[4][0]) > int(SYNTHETIC_PROVIDER_POST_STOP[0])
                > int(SYNTHETIC_PROVIDER_STOP[0]) > SYNTHETIC_PROVIDER_RECOVERY_PUSH > SYNTHETIC_PROVIDER_STOPPED_RUN
                and g._commit_parents(api, base) == [REVIEW_REPAIR_BASE, SYNTHETIC_PROVIDER_FORWARD_HEAD],
                "SYNTHETIC_PROVIDER_FORWARD_CONTROLLER_REQUIRED")
    require(g, record["number"] == 322 and record.get("merged_by", {}).get("id") == 356692244
            and predecessor(g, api, candidate, base, verify_ci=verify_ci)
            and g._descends_from(api, checkpoint, base)
            and g.ci_evidence.commit(api, checkpoint)["tree"]["sha"] == tree,
            "SYNTHETIC_PROVIDER_PROTECTED_MERGES_REQUIRED")
    before, prepared, sealed = (g._files(api, sha) for sha in (base, checkpoint, head))
    merged = g._files(api, source)
    require(g, g._commit_parents(api, head) == [checkpoint] and sealed == merged
            and (current is None or current == merged), "SYNTHETIC_PROVIDER_REGISTERED_TREE_REQUIRED")
    delta = g._file_delta(before, prepared)
    require(g, {MODULE, "scripts/deployment/dev_config.py", "scripts/ops/dev_provider_controller.py",
                "scripts/ops/test_dev_synthetic_provider_source.py"} <= set(delta) <= SYNTHETIC_PROVIDER_PATHS
            and all(new and new[:2] == ("100644", "blob")
                    and (not old or old[:2] == new[:2]) for old, new in delta.values())
            and set(g._file_delta(prepared, sealed)) - {REGISTRY} == {MODULE},
            "SYNTHETIC_PROVIDER_SCOPE_CHANGED")
    for previous, following in ((before, prepared), (prepared, sealed)):
        if previous[REGISTRY] != following[REGISTRY]:
            registry_matches(g, api, previous, following, areas=("delivery", "validation"))
    fixed_pin_change(g, api, prepared, sealed, MODULE, b"\nSYNTHETIC_PROVIDER_ENROLLMENT = None\n",
                     ("\nSYNTHETIC_PROVIDER_ENROLLMENT = " + repr(enrollment) + "\n").encode())
    if verify_ci:
        original_readback_ci(g, api, record, head, g.ci_evidence.commit(api, head)["tree"]["sha"],
                             before, sealed, (base,))
        require(g, protected_documentation_passed(g, api, source), "SYNTHETIC_PROVIDER_PUSH_REQUIRED")
    require(g, documentation_review(g, api, source, base, head, SYNTHETIC_PROVIDER_BRANCH) == record,
            "SYNTHETIC_PROVIDER_MERGE_CHANGED")
    return True


# The forward writer binds the cloud objects. Only the registered operations
# tree can consume those objects under the protected runtime environment.
INTERRUPTED_PROMOTION_CHECKPOINT = ('73eda7bd80eedc4802901e668692779565e44997', '80e83365222cdf7e8bdce438acfab7b7339e9315')
INTERRUPTED_PROMOTION_BASE = "3cf86e317f79675c01eece7e6c4e624d6970c1a0"
INTERRUPTED_PROMOTION_PR = 325
INTERRUPTED_PROMOTION_BRANCH = "repair/dev-interrupted-promotion"
INTERRUPTED_PROMOTION_PATHS = frozenset({
    "scripts/environments/github.py", "scripts/ops/test_dev_synthetic_recovery_source.py",
    MODULE, LEDGER, "docs/operations/DEV-RUNTIME-UPDATES.md",
    "scripts/ops/dev_runtime_update.py", "scripts/ops/dev_runtime_images.py",
    "scripts/ops/dev_interrupted_promotion_completion.py", "scripts/ops/test_dev_interrupted_promotion_completion.py",
    "scripts/ops/dev_promotion_incident.py", "scripts/ops/test_dev_promotion_incident.py",
    "scripts/ops/test_dev_forward_runtime.py", "scripts/ops/test_dev_forward_promotion_source.py",
    "scripts/ops/test_dev_synthetic_stage_recovery.py",
})


# Register (owner-reviewed PR number, head branch, prepared commit, prepared tree)
# only after the post-failure protected observation and native reader are verified.
FORWARD_READER_BASE = "2ca79124b6ed9a3de9d323db5c892386ca34cca9"
FORWARD_READER_ENROLLMENT = (326, 'repair/dev-forward-history-reader', 'e05ba2f284aab4c57dff5594fdd35555cbd65eca', '4255177b7644ea31a34daf341b2fa638ecf647e1')
FORWARD_READER_REQUIRED = frozenset({
    MODULE, LEDGER, "docs/operations/DEV-RUNTIME-UPDATES.md",
    "scripts/ops/dev_promotion_incident.py", "scripts/ops/test_dev_promotion_incident.py",
    "scripts/ops/test_dev_forward_reader_source.py",
})
FORWARD_READER_NATIVE_FILES = frozenset({
    "scripts/ops/dev_incident_native_logs.py", "scripts/ops/test_dev_incident_native_logs.py",
})
# These three diagnostic-only blobs are a single optional change. In particular
# the update entry point can gain no other command or mutation behavior.
FORWARD_READER_DIAGNOSTICS = {
    "scripts/ops/dev_foundation_plan.py": "ca122256778a093db7eebc3f7f10dc793b48a4ed",
    "scripts/ops/dev_runtime_update.py": "94f21b61d08f1de0af7c571b39e2a01c0f48ad69",
    "scripts/ops/test_dev_runtime_update.py": "a085057b9ef9fe97a966d2d6b0d78a9c757c1346",
}


def forward_reader_files_match(delta):
    changed = set(delta) - {REGISTRY}
    if changed & FORWARD_READER_DIAGNOSTICS.keys():
        if any(delta.get(path, (None, None))[1] != ("100644", "blob", sha)
               for path, sha in FORWARD_READER_DIAGNOSTICS.items()):
            return False
        changed -= FORWARD_READER_DIAGNOSTICS.keys()
    return changed in (FORWARD_READER_REQUIRED, FORWARD_READER_REQUIRED | FORWARD_READER_NATIVE_FILES)


def forward_contracts_passed(g, api, pr):
    """Reopen the first native jobs which discover this controller's regression tests."""
    head = pr["head"]["sha"]
    expected = (
        ("jems-operations-contracts.yml", 425691400, "Jems operations policy",
         "Run python3 -m unittest discover -s scripts/ops -p 'test_*.py' -v"),
        ("jems-environment-contracts.yml", 428584117, "contracts",
         "Run python3 -m unittest discover -s tests -p 'test_environment_*.py'"),
    )
    for filename, workflow_id, name, command in expected:
        route = f"{g.PREFIX}/actions/workflows/{filename}/runs?event=pull_request&head_sha={head}"
        runs = api.pages(route, "workflow_runs")
        if len(runs) != 1:
            return False
        run = runs[0]
        if not (g._valid_run(run, head, ".github/workflows/" + filename)
                and run.get("event") == "pull_request" and run.get("head_branch") == pr["head"]["ref"]
                and run.get("workflow_id") == workflow_id and run.get("run_attempt") == 1
                and g.ci_evidence.positive(run.get("id"))
                and g.ci_evidence.timestamp(run.get("updated_at")) <= g.ci_evidence.timestamp(pr["merged_at"])):
            return False
        jobs = api.pages(f"{g.PREFIX}/actions/runs/{run['id']}/attempts/1/jobs", "jobs")
        matched = [job for job in jobs if job.get("name") == name]
        if len(matched) != 1:
            return False
        job = matched[0]
        steps = [step for step in job.get("steps", []) if step.get("name") == command]
        if not (job.get("run_id") == run["id"] and job.get("run_attempt") == 1 and job.get("head_sha") == head
                and job.get("status") == "completed" and job.get("conclusion") == "success" and len(steps) == 1
                and steps[0].get("status") == "completed" and steps[0].get("conclusion") == "success"):
            return False
    return True


RESERVED_BASE = "1abb33d7c4af932ea185f178e66e0964b9a1f447"
RESERVED_ENROLLMENT = (327, 'fix/dev-321-reserved-promotion-evidence', '60c07736331f8e6a5c223a222b7a0ea007178fb6', '0b578bec07c81214817f1b3cb2f6fa8c8af63e51')
RESERVED_PATHS = frozenset({
    "scripts/ops/test_dev_reserved_promotion.py",
    "scripts/ops/test_dev_source_objects.py",
    "scripts/environments/github.py",
    MODULE,
    "scripts/ops/dev_reserved_promotion.py",
    "scripts/ops/dev_promotion_incident.py",
    "scripts/ops/dev_incident_native_logs.py",
    "scripts/ops/test_dev_incident_native_logs.py",
    "scripts/ops/dev_reserved_promotion_completion.py",
    "scripts/ops/dev_runtime_update.py",
    "scripts/ops/test_dev_reserved_promotion_completion.py",
    "docs/operations/DEV-RUNTIME-UPDATES.md",
})


def _reserved_predecessor(g, api, candidate, source, current, *, verify_ci):
    # Fixed predecessor has already run under protection. Verify its exact
    # review/tree chain here. The executor authenticates the native runs and
    # pinned historical evidence separately from the successor's fresh CI.
    return source == RESERVED_BASE and interrupted_promotion_controller(
        g, api, candidate, source, current, verify_ci=False)


REVIEW_REPAIR_BASE = "8d480c85de2274b19599605ae178be7d1e82ab99"
REVIEW_REPAIR_ENROLLMENT = (329, 'fix/dev-reserved-review-history', 'a00f676d682b7359809c91dbbfdbb8556f1e70e7', 'd07cd82f7f4b5d0e9e2d9ac098f1bd74650701f5')
REVIEW_REPAIR_PATHS = frozenset({
    MODULE, "scripts/ops/dev_runtime_update.py", "scripts/ops/test_dev_reserved_review.py",
    "docs/operations/DEV-RUNTIME-UPDATES.md",
})


def _review_repair_predecessor(g, api, candidate, source, current, *, verify_ci):
    return source == REVIEW_REPAIR_BASE and interrupted_promotion_controller(
        g, _ReservedArchive(api), candidate, source, current, verify_ci=verify_ci)


def interrupted_promotion_controller(g, api, candidate, source, current=None, *, verify_ci=False):
    """Qualify the exact forward-only successor of the controller which staged the images."""
    if candidate != SYNTHETIC_STAGE_RECOVERY_BASE or source in (candidate, INTERRUPTED_PROMOTION_BASE):
        return False
    parents = g._commit_parents(api, source)
    if len(parents) != 2:
        return False
    if parents[0] == REVIEW_REPAIR_BASE:
        pin = REVIEW_REPAIR_ENROLLMENT
        require(g, isinstance(pin, tuple) and len(pin) == 4
                and pin[:2] == (329, "fix/dev-reserved-review-history")
                and all(isinstance(v, str) and g.SHA.fullmatch(v) for v in pin[2:]),
                "RESERVED_REVIEW_ENROLLMENT_REQUIRED")
        return _registered_promotion_review(
            g, api, candidate, source, parents, current, verify_ci,
            review=PromotionReview(pin[0], pin[1], "REVIEW_REPAIR_ENROLLMENT", pin),
            files_match=lambda delta: set(delta) - {REGISTRY} == REVIEW_REPAIR_PATHS,
            predecessor=_review_repair_predecessor)
    if parents[0] == RESERVED_BASE:
        pin = RESERVED_ENROLLMENT
        require(g, isinstance(pin, tuple) and len(pin) == 4
                and pin[:2] == (327, "fix/dev-321-reserved-promotion-evidence")
                and all(isinstance(v, str) and g.SHA.fullmatch(v) for v in pin[2:]),
                "RESERVED_PROMOTION_ENROLLMENT_REQUIRED")
        return _registered_promotion_review(
            g, api, candidate, source, parents, current, verify_ci,
            review=PromotionReview(pin[0], pin[1], "RESERVED_ENROLLMENT", pin),
            files_match=lambda delta: set(delta) - {REGISTRY} == RESERVED_PATHS,
            predecessor=_reserved_predecessor)
    if parents[0] == FORWARD_READER_BASE:
        enrollment = FORWARD_READER_ENROLLMENT
        require(g, isinstance(enrollment, tuple) and len(enrollment) == 4
                and g.ci_evidence.positive(enrollment[0])
                and isinstance(enrollment[1], str) and bool(enrollment[1].strip())
                and all(isinstance(v, str) and g.SHA.fullmatch(v) for v in enrollment[2:]),
                "FORWARD_READER_ENROLLMENT_REQUIRED")
        number, branch = enrollment[:2]
        return _registered_promotion_review(
            g, api, candidate, source, parents, current, verify_ci,
            review=PromotionReview(number, branch, "FORWARD_READER_ENROLLMENT", enrollment),
            files_match=forward_reader_files_match, predecessor=_original_promotion_controller)
    return _original_promotion_controller(g, api, candidate, source, current, verify_ci=verify_ci, parents=parents)


def _original_promotion_controller(g, api, candidate, source, current, *, verify_ci, parents=None):
    parents = g._commit_parents(api, source) if parents is None else parents
    if len(parents) != 2 or parents[0] != INTERRUPTED_PROMOTION_BASE:
        return False
    enrollment = INTERRUPTED_PROMOTION_CHECKPOINT
    require(g, isinstance(enrollment, tuple) and len(enrollment) == 2
            and all(isinstance(v, str) and g.SHA.fullmatch(v) for v in enrollment),
            "INTERRUPTED_PROMOTION_ENROLLMENT_REQUIRED")
    return _registered_promotion_review(
        g, api, candidate, source, parents, current, verify_ci,
        review=PromotionReview(INTERRUPTED_PROMOTION_PR, INTERRUPTED_PROMOTION_BRANCH,
                               "INTERRUPTED_PROMOTION_CHECKPOINT", enrollment),
        files_match=lambda delta: set(delta) - {REGISTRY} == INTERRUPTED_PROMOTION_PATHS,
        predecessor=synthetic_stage_recovery_controller)


@dataclass(frozen=True)
class PromotionReview:
    number: int
    branch: str
    pin: str
    enrollment: tuple


def _registered_promotion_review(g, api, candidate, source, parents, current, verify_ci, *, review, files_match,
                                 predecessor):
    base_sha, head = parents
    checkpoint, tree = review.enrollment[-2:]

    def closed_review():
        record = g._repair_pr(api, review.number, review.branch)
        require(g, record["merge_commit_sha"] == source and record["base"]["sha"] == parents[0]
                and record["head"]["sha"] == parents[1] and record.get("user", {}).get("id") == 356692244
                and record.get("merged_by", {}).get("id") == 356692244, "INTERRUPTED_PROMOTION_OWNER_MERGE_REQUIRED")
        return record
    record = closed_review()
    for commit in (source, head):
        linked = api.pages(f"{g.PREFIX}/commits/{commit}/pulls")
        require(g, len(linked) == 1 and linked[0].get("number") == review.number
                and linked[0].get("merge_commit_sha") == source and linked[0].get("head", {}).get("sha") == head,
                "INTERRUPTED_PROMOTION_UNIQUE_PR_REQUIRED")
    base, prepared, sealed = (g._files(api, sha) for sha in (base_sha, checkpoint, head))
    require(g, g.ci_evidence.commit(api, checkpoint)["tree"]["sha"] == tree
            and predecessor(g, api, candidate, base_sha, base, verify_ci=verify_ci),
            "INTERRUPTED_PROMOTION_STAGED_SOURCE_REQUIRED")
    cursor = checkpoint
    for _ in range(CONTROL_HISTORY_LIMIT):
        ancestry = g._commit_parents(api, cursor)
        require(g, len(ancestry) == 1, "INTERRUPTED_PROMOTION_CHECKPOINT_LINEAGE_CHANGED")
        cursor = ancestry[0]
        if cursor == base_sha:
            break
    else:
        require(g, False, "INTERRUPTED_PROMOTION_CHECKPOINT_LINEAGE_CHANGED")
    delta = g._file_delta(base, prepared)
    require(g, files_match(delta)
            and all(new and new[:2] == ("100644", "blob") and (old is None or old[:2] == new[:2])
                    for old, new in delta.values()), "INTERRUPTED_PROMOTION_PREPARED_FILES_CHANGED")
    parent = g._commit_parents(api, head)
    require(g, len(parent) == 1, "INTERRUPTED_PROMOTION_REGISTRATION_REQUIRED")
    qualified = sealed
    if parent[0] != checkpoint:
        registered = parent[0]
        qualified = g._files(api, registered)
        require(g, g._commit_parents(api, registered) == [checkpoint]
                and set(g._file_delta(qualified, sealed)) == {REGISTRY}, "INTERRUPTED_PROMOTION_REGISTRATION_REQUIRED")
    for left, right in ((base, prepared), (prepared, qualified), (qualified, sealed)):
        if left[REGISTRY] != right[REGISTRY]:
            registry_matches(g, api, left, right, areas=("delivery",))
    require(g, set(g._file_delta(prepared, qualified)) - {REGISTRY} == {MODULE},
            "INTERRUPTED_PROMOTION_REGISTRATION_FILES_CHANGED")
    fixed_pin_change(g, api, prepared, qualified, MODULE, f"\n{review.pin} = None\n".encode(),
                     f"\n{review.pin} = {review.enrollment!r}\n".encode())
    tested_tree = g.ci_evidence.commit(api, head)["tree"]["sha"]
    require(g, g.ci_evidence.commit(api, source)["tree"]["sha"] == tested_tree
            and (current is None or current == sealed), "INTERRUPTED_PROMOTION_REVIEWED_TREE_REQUIRED")
    if verify_ci:
        original_readback_ci(g, api, record, head, tested_tree, base, sealed, (base_sha,))
        require(g, forward_contracts_passed(g, api, record), "INTERRUPTED_PROMOTION_CONTRACTS_REQUIRED")
        require(g, protected_documentation_passed(g, api, source), "INTERRUPTED_PROMOTION_PROTECTED_CHECK_REQUIRED")
    require(g, closed_review() == record, "INTERRUPTED_PROMOTION_PR_CHANGED")
    return True


def release_operator_matches(g, api, release, candidate, source, candidate_files=None, current=None, checkpoint=None):
    if release.head == FORWARD_HEAD:
        return source == candidate
    require(g, g._descends_from(api, source, candidate), "SUCCESSOR_OPERATOR_ANCESTRY_CHANGED")
    candidate_files = candidate_files if candidate_files is not None else g._files(api, candidate)
    current = current if current is not None else g._files(api, source)
    if candidate_files.get(REGISTRY) != current.get(REGISTRY):
        registry_matches(g, api, candidate_files, current)
    # Every frozen diagnostic/application document is owned by the successor,
    # even when its general pathname is otherwise operational.
    before, application = checkpoint if checkpoint is not None else (g._files(api, sha) for sha in (release.base, release.head))
    owned = g._file_delta(before, application).keys() - {REGISTRY, LEDGER}
    if release.control_branch == APPROVED_CONTROL_BRANCH:
        owned |= g._file_delta(g._files(api, DESIGN_BASE), before).keys() - {REGISTRY, LEDGER}
        caller_delta = g._file_delta(g._files(api, APPROVED_CONTROL_BASE), g._files(api, APPROVED_CALLER))
        owned |= {path for path in caller_delta.keys() | APPROVED_RUNTIME_FIX_PATHS
                  if path.startswith(("scripts/", ".github/workflows/"))}
    ordinary = all(g._dev_only_operation_path(path) and path not in owned
                   for path in g._file_delta(candidate_files, current))
    return ordinary or (release.pr == APPROVED_PR and promoted_operator_matches(g, api, candidate, source, current))


def release_static_hold(g, api, release, source, current):
    """The approved recovery lineage cannot fall through into ordinary TEST."""
    checkpoint = release.checkpoint(g, api)
    original, application = checkpoint
    if g._descends_from(api, source, release.head):
        record = g._repair_pr(api, release.pr, release.branch)
        merged = record["merge_commit_sha"]
        release_verify_merge(g, api, release, merged, checkpoint)
        require(g, release_operator_matches(g, api, release, merged, source, current=current, checkpoint=checkpoint),
                "SUCCESSOR_OPERATOR_CHANGED_APPLICATION")
        return True
    base = (g._repair_pr(api, DESIGN_PR, DESIGN_BRANCH)["merge_commit_sha"]
            if release.control_branch == APPROVED_CONTROL_BRANCH else release.base)
    cursor = source
    for _ in range(CONTROL_HISTORY_LIMIT):
        lineage = g._commit_parents(api, cursor)
        if len(lineage) == 2 and lineage[0] == base:
            _, protected = release_control(g, api, release, cursor, original, application)
            require(g, release_operator_matches(g, api, release, cursor, source, protected, current, checkpoint),
                    "SUCCESSOR_CONTROL_CHANGED_APPLICATION")
            return True
        if not lineage or lineage[0] == base:
            break
        cursor = lineage[0]
    raise g.GitHubError("DEV_FEEDBACK_SUCCESSOR_CONTROL_LINEAGE_UNVERIFIED")


# Historical module callers and release receipts continue to bind #287 alone.
def successor_control(g, api, installed, original=None, application=None):
    return release_control(g, api, storage_release(), installed, original, application)


def successor_shape(g, api, candidate):
    return release_shape(g, api, storage_release(), candidate)


def successor_verify_merge(g, api, candidate):
    return release_verify_merge(g, api, storage_release(), candidate)


def successor_operator_matches(g, api, candidate, source, candidate_files=None, current=None):
    return release_operator_matches(g, api, storage_release(), candidate, source, candidate_files, current)


def successor_static_hold(g, api, source, parents, current):
    return release_static_hold(g, api, storage_release(), source, current)


def matching_release(g, api, candidate):
    parents = g._commit_parents(api, candidate)
    if len(parents) == 2:
        sync = g._commit_parents(api, parents[1])
        if sync:
            if sync[0] == FORWARD_HEAD:
                return ExactRelease(FORWARD_BASE, FORWARD_HEAD, forward_pr_number(g, api, candidate), FORWARD_BRANCH,
                                    PROMOTED_OPERATOR_BRANCH, frozenset(), FORWARD_CARRIED, forward_checkpoint)
            for release in (approved_release(), design_release(), storage_release()):
                if sync[0] == release.head:
                    return release
    return None


def is_merge(g, api, candidate):
    release = matching_release(g, api, candidate)
    if release:
        return g._repair_pr(api, release.pr, release.branch)["merge_commit_sha"] == candidate
    return legacy_is_merge(g, api, candidate)


def verify_merge(g, api, candidate):
    release = matching_release(g, api, candidate)
    if release:
        return release_verify_merge(g, api, release, candidate)
    return legacy_verify_merge(g, api, candidate)


def operator_matches(g, api, candidate, source, candidate_files=None, current=None):
    release = matching_release(g, api, candidate)
    if release:
        return release_operator_matches(g, api, release, candidate, source, candidate_files, current)
    return legacy_operator_matches(g, api, candidate, source, candidate_files, current)


def static_hold(g, api, source, parents, current):
    if parents and (parents[0] == PROVIDER_HISTORY_BASE or
                    (SYNTHETIC_PROVIDER_ENROLLMENT is not None and parents[0] == SYNTHETIC_PROVIDER_ENROLLMENT[0])):
        require(g, synthetic_provider_controller(g, api, SYNTHETIC_STAGE_RECOVERY_BASE, source, current),
                "SYNTHETIC_PROVIDER_STATIC_HOLD_UNVERIFIED")
        return True
    if parents and parents[0] in (INTERRUPTED_PROMOTION_BASE, FORWARD_READER_BASE, RESERVED_BASE, REVIEW_REPAIR_BASE):
        require(g, interrupted_promotion_controller(g, api, SYNTHETIC_STAGE_RECOVERY_BASE, source, current),
                "INTERRUPTED_PROMOTION_STATIC_HOLD_UNVERIFIED")
        return True
    if parents and parents[0] == SYNTHETIC_STAGE_RECOVERY_BASE:
        require(g, synthetic_stage_recovery_controller(g, api, SYNTHETIC_STAGE_RECOVERY_BASE, source, current),
                "SYNTHETIC_STAGE_RECOVERY_STATIC_HOLD_UNVERIFIED")
        return True
    if SYNTHETIC_DEV_CHECKPOINT is not None and parents and parents[0] == SYNTHETIC_DEV_BASE:
        require(g, synthetic_dev_release(g, api, source, current), "SYNTHETIC_DEV_STATIC_HOLD_UNVERIFIED")
        return True
    if current.get(FORWARD_NATIVE) == ("100644", "blob", FORWARD_NATIVE_BLOB):
        release = matching_release(g, api, source)
        provider_seal_changed = (release is None and len(parents) == 2 and PROMOTED_OPERATOR_SEAL in current
                                 and current[PROMOTED_OPERATOR_SEAL] != g._files(api, parents[0]).get(PROMOTED_OPERATOR_SEAL))
        # A fixed caller carries the older #308 seal too. Its own protected
        # merge must reach the stricter fixed_build_controller check below.
        if release is None and FIXED_PIN not in current and not provider_seal_changed and runtime_history_controller(g, api, source, current):
            source = RUNTIME_HISTORY_APPLICATION
            release = matching_release(g, api, source)
            require(g, release is not None and release.head == FORWARD_HEAD, "CI_CONTINUATION_STATIC_HOLD_UNVERIFIED")
        if release is not None:
            # Every separately registered DEV application has its own protected
            # graph, even if its native workflow blob is shared with an older one.
            return release_verify_merge(g, api, release, source)
        record = g._repair_pr(api, FORWARD_PR, FORWARD_BRANCH)
        require(g, forward_provider_controller(g, api, record["merge_commit_sha"], source)
                or fixed_build_controller(g, api, record["merge_commit_sha"], source)
                or initial_provider_controller(g, api, record["merge_commit_sha"], source, current),
                "CI_CONTINUATION_STATIC_HOLD_UNVERIFIED")
        return True
    if source != SUCCESSOR_BASE and g._descends_from(api, source, SUCCESSOR_BASE):
        if source != DESIGN_BASE and g._descends_from(api, source, DESIGN_BASE):
            if g._descends_from(api, source, APPROVED_CALLER) or g._descends_from(api, source, APPROVED_HEAD):
                return release_static_hold(g, api, approved_release(), source, current)
            return release_static_hold(g, api, design_release(), source, current)
        return successor_static_hold(g, api, source, parents, current)
    return legacy_static_hold(g, api, source, parents, current)
