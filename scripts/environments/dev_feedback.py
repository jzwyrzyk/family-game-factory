"""Exact PR #281 admission and TEST hold; never a general application allowlist."""
from copy import deepcopy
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


def review_projection(g, registry):
    """Only current evidence fields may be recomputed for the two combined inputs."""
    result = deepcopy(registry)
    require(g, isinstance(result, dict) and isinstance(result.get("areas"), list), "REGISTRY_UNVERIFIED")
    for area_id in COMBINED_REVIEWS:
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


def registry_matches(g, api, reference, current):
    try:
        before, after = (g.ci_evidence.policy_json(api, tree, REGISTRY)[0] for tree in (reference, current))
        # Canonical JSON also preserves scalar types: True must never equal policy version 1.
        normalized = [json.dumps(review_projection(g, value), sort_keys=True, separators=(",", ":"))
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


def successor_control(g, api, installed, original=None, application=None):
    if original is None or application is None:
        original, application = successor_checkpoint(g, api)
    parents = g._commit_parents(api, installed)
    require(g, len(parents) == 2 and parents[0] == SUCCESSOR_BASE
            and g._commit_parents(api, parents[1]) == [SUCCESSOR_BASE],
            "SUCCESSOR_CONTROL_PARENTS_CHANGED")
    candidates = [pr for pr in api.pages(f"{g.PREFIX}/commits/{installed}/pulls")
                  if isinstance(pr, dict) and pr.get("merge_commit_sha") == installed
                  and pr.get("head", {}).get("ref") == SUCCESSOR_CONTROL_BRANCH]
    require(g, len(candidates) == 1, "SUCCESSOR_CONTROL_PR_UNVERIFIED")
    record = g._repair_pr(api, candidates[0].get("number"), SUCCESSOR_CONTROL_BRANCH)
    require(g, record["number"] != SUCCESSOR_PR and record["base"]["sha"] == SUCCESSOR_BASE
            and record["head"]["sha"] == parents[1] and record["merge_commit_sha"] == installed,
            "SUCCESSOR_CONTROL_PR_UNVERIFIED")
    current = g._files(api, installed)
    delta = g._file_delta(original, current)
    require(g, set(delta) == SUCCESSOR_CONTROL_PATHS and current == g._files(api, parents[1])
            and all(after is not None and after[:2] == ("100644", "blob")
                    and (before is None or before[:2] == ("100644", "blob"))
                    for before, after in delta.values())
            and all(current[path] == application[path] for path in SUCCESSOR_CARRIED),
            "SUCCESSOR_CONTROL_FILES_CHANGED")
    registry_matches(g, api, original, current)
    require(g, g._repair_pr(api, record["number"], SUCCESSOR_CONTROL_BRANCH) == record,
            "SUCCESSOR_CONTROL_PR_CHANGED")
    return record, current


def successor_shape(g, api, candidate):
    parents = g._commit_parents(api, candidate)
    return (len(parents) == 2 and g._commit_parents(api, parents[1])[:1] == [SUCCESSOR_HEAD])


def successor_verify_merge(g, api, candidate):
    record = g._repair_pr(api, SUCCESSOR_PR, SUCCESSOR_BRANCH)
    installed, sync = record["base"]["sha"], record["head"]["sha"]
    require(g, record["merge_commit_sha"] == candidate
            and g._commit_parents(api, candidate) == [installed, sync]
            and g._commit_parents(api, sync) == [SUCCESSOR_HEAD, installed],
            "SUCCESSOR_MERGE_PARENTS_CHANGED")
    original, application = successor_checkpoint(g, api)
    control_record, protected = successor_control(g, api, installed, original, application)
    current = g._files(api, candidate)
    require(g, current == g._files(api, sync), "SUCCESSOR_MERGE_TREE_CHANGED")
    registry_matches(g, api, application, current)
    expected = dict(protected)
    for path, (_, after) in g._file_delta(original, application).items():
        if path != REGISTRY:
            expected[path] = after
    expected[REGISTRY] = current[REGISTRY]
    require(g, current == expected, "SUCCESSOR_MERGE_TREE_CHANGED")
    require(g, g._repair_pr(api, SUCCESSOR_PR, SUCCESSOR_BRANCH) == record
            and g._repair_pr(api, control_record["number"], SUCCESSOR_CONTROL_BRANCH) == control_record,
            "SUCCESSOR_PR_CHANGED")
    return True


def successor_operator_matches(g, api, candidate, source, candidate_files=None, current=None):
    require(g, g._descends_from(api, source, candidate), "SUCCESSOR_OPERATOR_ANCESTRY_CHANGED")
    candidate_files = candidate_files if candidate_files is not None else g._files(api, candidate)
    current = current if current is not None else g._files(api, source)
    if candidate_files.get(REGISTRY) != current.get(REGISTRY):
        registry_matches(g, api, candidate_files, current)
    # Every frozen diagnostic/application document is owned by the successor,
    # even when its general pathname is otherwise operational.
    owned = SUCCESSOR_APPLICATION_PATHS - {REGISTRY, LEDGER}
    return all(g._dev_only_operation_path(path) and path not in owned
               for path in g._file_delta(candidate_files, current))


def successor_static_hold(g, api, source, parents, current):
    """The approved recovery lineage cannot fall through into ordinary TEST."""
    original, application = successor_checkpoint(g, api)
    if g._descends_from(api, source, SUCCESSOR_HEAD):
        record = g._repair_pr(api, SUCCESSOR_PR, SUCCESSOR_BRANCH)
        merged = record["merge_commit_sha"]
        successor_verify_merge(g, api, merged)
        require(g, successor_operator_matches(g, api, merged, source, current=current),
                "SUCCESSOR_OPERATOR_CHANGED_APPLICATION")
        return True
    cursor = source
    for _ in range(CONTROL_HISTORY_LIMIT):
        lineage = g._commit_parents(api, cursor)
        if len(lineage) == 2 and lineage[0] == SUCCESSOR_BASE:
            _, protected = successor_control(g, api, cursor, original, application)
            require(g, successor_operator_matches(g, api, cursor, source, protected, current),
                    "SUCCESSOR_CONTROL_CHANGED_APPLICATION")
            return True
        if not lineage or lineage[0] == SUCCESSOR_BASE:
            break
        cursor = lineage[0]
    raise g.GitHubError("DEV_FEEDBACK_SUCCESSOR_CONTROL_LINEAGE_UNVERIFIED")


def is_merge(g, api, candidate):
    if successor_shape(g, api, candidate):
        return g._repair_pr(api, SUCCESSOR_PR, SUCCESSOR_BRANCH)["merge_commit_sha"] == candidate
    return legacy_is_merge(g, api, candidate)


def verify_merge(g, api, candidate):
    if successor_shape(g, api, candidate):
        return successor_verify_merge(g, api, candidate)
    return legacy_verify_merge(g, api, candidate)


def operator_matches(g, api, candidate, source, candidate_files=None, current=None):
    if successor_shape(g, api, candidate):
        return successor_operator_matches(g, api, candidate, source, candidate_files, current)
    return legacy_operator_matches(g, api, candidate, source, candidate_files, current)


def static_hold(g, api, source, parents, current):
    if source != SUCCESSOR_BASE and g._descends_from(api, source, SUCCESSOR_BASE):
        return successor_static_hold(g, api, source, parents, current)
    return legacy_static_hold(g, api, source, parents, current)
