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
