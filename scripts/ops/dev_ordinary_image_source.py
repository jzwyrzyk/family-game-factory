"""Read-only admission for an owner-planned ordinary application on the installed fixed DEV builder."""
from copy import deepcopy
from datetime import timedelta
import json
import re

import dev_api_enablement as protected
import dev_foundation_plan as planner
import dev_images as recipes


# The immutable caller and Docker recipes, dependencies, CI workflows, suites,
# tests, service code, data/recovery, spend and authorization controls are outside
# the ordinary application scope. All other Git paths and modes remain frozen.
GAME_PATH = re.compile(r"src/(?:archetypes|design-system|games)/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*\.(?:js|ts|css)")
UI_STYLE = re.compile(r"src/(?:creation|drawing|language|learning|problem-solving|studio)/[A-Za-z0-9_-]+\.css")
EDITOR_SOURCE = frozenset({
    "src/creation/art-game.ts", "src/creation/engine.ts",
    "src/creation/motion-editor.ts", "src/creation/motion-path.ts", "src/creation/world-editor.ts",
    "src/drawing/animation-editor.ts", "src/drawing/background-editor.ts", "src/drawing/segmentation.ts",
})
REGISTRY = "docs/context/registry.json"
REVIEW_FIELDS = frozenset({"sourceDigest", "reviewedAt", "reviewOutcome", "reviewReason"})
OWNER = {"login": "jzwyrzyk", "id": 356692244}
MARKER = "ownerPlannedOrdinaryDevImage"


def product(path):
    # Share the actual private-service archive scope, including directory entries.
    # Client sources copied by the gateway or preview carry different authority.
    return ((path in EDITOR_SOURCE or bool(GAME_PATH.fullmatch(path) or UI_STYLE.fullmatch(path)))
            and not any(path == entry or path.startswith(entry + "/") for entry in recipes.DEV_SERVICE_SCOPE))


def registry_shape(g, document):
    normalized = deepcopy(document)
    g.ci_evidence.require(isinstance(normalized, dict) and isinstance(normalized.get("areas"), list),
                          "ORDINARY_DEV_REVIEW_REGISTRY_INVALID")
    for area in normalized["areas"]:
        g.ci_evidence.require(isinstance(area, dict) and REVIEW_FIELDS <= set(area)
                              and isinstance(area["sourceDigest"], str) and bool(re.fullmatch("[a-f0-9]{64}", area["sourceDigest"]))
                              and area["reviewOutcome"] in ("updated", "unchanged") and isinstance(area["reviewReason"], str)
                              and 0 < len(area["reviewReason"].strip()) <= 4096, "ORDINARY_DEV_REVIEW_REGISTRY_INVALID")
        g.ci_evidence.timestamp(area["reviewedAt"])
        for field in REVIEW_FIELDS:
            del area[field]
    return json.dumps(normalized, separators=(",", ":"), sort_keys=True)


def changes(g, api, base, candidate, *, reviewed_pr=False):
    before, current = (g._files(api, sha) for sha in (base, candidate))
    delta = g._file_delta(before, current)
    if reviewed_pr:
        g.ci_evidence.require(any(product(path) for path in delta), "ORDINARY_DEV_PRODUCT_CHANGE_REQUIRED")
    for path, (old, new) in delta.items():
        g.ci_evidence.require((product(path) or path == REGISTRY)
                              and all(item is None or item[:2] == ("100644", "blob") for item in (old, new)),
                              "ORDINARY_DEV_FROZEN_POLICY_OR_PATH_CHANGED")
    if REGISTRY in delta:
        original, updated = (g.ci_evidence.policy_json(api, files, REGISTRY)[0] for files in (before, current))
        g.ci_evidence.require(registry_shape(g, original) == registry_shape(g, updated), "ORDINARY_DEV_REGISTRY_POLICY_CHANGED")
    return g.dev_feedback.blob_digest(delta)


def decision(g, api, request, controller, *, plan_creation_time, now):
    """Select Git objects and native records only. Signing and billing have separate gates."""
    require = planner.require
    source = request.get("candidate")
    f = g.dev_feedback
    require(f.FIXED_CHECKPOINT is not None and isinstance(controller, str) and g.SHA.fullmatch(controller)
            and isinstance(source, str) and g.SHA.fullmatch(source) and request.get("source") == source
            and not request.get("servicesRetry") and f.FORWARD_PROVIDER_CHECKPOINT, "DEV_IMAGE_ORDINARY_FIXED_ROUTE_REQUIRED")
    protected.current_main(source)
    install = g._repair_pr(api, 306, f.FIXED_BRANCH)["merge_commit_sha"]
    # Resolve P from the original, closed, independently reviewed #305/#306
    # graph, never from the proposed application's files or workflow arguments.
    require(source != install and f.fixed_build_controller(g, api, f.FORWARD_PROVIDER_CHECKPOINT[0], install) == controller,
            "DEV_IMAGE_ORDINARY_INSTALLATION_REQUIRED")
    associated = f"{g.PREFIX}/commits/{source}/pulls"

    def identity():
        rows = api.pages(associated)
        require(len(rows) == 1 and isinstance(rows[0], dict) and rows[0].get("merge_commit_sha") == source
                and g.ci_evidence.positive(rows[0].get("number"))
                and isinstance(rows[0].get("head"), dict) and isinstance(rows[0]["head"].get("ref"), str)
                and rows[0]["head"]["ref"] not in ("", "main"), "DEV_IMAGE_ORDINARY_UNIQUE_PR_REQUIRED")
        pr = g._repair_pr(api, rows[0]["number"], rows[0]["head"]["ref"])
        require(pr["merge_commit_sha"] == source, "DEV_IMAGE_ORDINARY_PR_CHANGED")
        return pr["number"], pr["head"]["ref"], pr["head"]["sha"], pr["base"]["sha"], pr["merged_at"]

    real_pr = identity()
    number, branch, head, base, _ = real_pr
    require(g._commit_parents(api, source) == [base, head] and g._descends_from(api, base, install)
            and g._descends_from(api, head, base) and head != base, "DEV_IMAGE_ORDINARY_MERGE_CHANGED")
    tree = g.ci_evidence.commit(api, source)["tree"]["sha"]
    require(tree == g.ci_evidence.commit(api, head)["tree"]["sha"], "DEV_IMAGE_ORDINARY_REVIEW_TREE_CHANGED")
    # Require a genuine application change in this PR, as well as a frozen
    # cumulative trust boundary since installation (including intermediate merges).
    pr_delta = changes(g, api, base, source, reviewed_pr=True)
    full_delta = pr_delta if base == install else changes(g, api, install, source)
    plan_id = request.get("planRun")
    require(isinstance(plan_id, str) and re.fullmatch(r"[1-9][0-9]{0,19}", plan_id)
            and isinstance(request.get("run"), str) and re.fullmatch(r"[1-9][0-9]{0,19}", request["run"]),
            "DEV_IMAGE_ORDINARY_OWNER_PLAN_REQUIRED")
    planning = plan_id == request["run"]
    require((not request.get("planSha256")) if planning else
            (isinstance(request.get("planSha256"), str) and bool(re.fullmatch(r"[0-9a-f]{64}", request["planSha256"]))), "DEV_IMAGE_ORDINARY_PLAN_PHASE_CHANGED")
    run = api.request(f"{g.PREFIX}/actions/runs/{plan_id}")
    require(isinstance(run, dict) and all(isinstance(run.get(key), dict) and all(run[key].get(k) == v for k, v in OWNER.items())
                for key in ("actor", "triggering_actor"))
            and g._same_repository(run.get("repository")) and g._same_repository(run.get("head_repository"))
            and (not planning or run.get("status") == "in_progress"), "DEV_IMAGE_ORDINARY_OWNER_PLAN_REQUIRED")
    created = plan_creation_time(request, "plan" if planning else "build", get=lambda _: run)
    require(created <= now < created + timedelta(hours=1), "DEV_IMAGE_ORDINARY_PLAN_EXPIRED")
    require(identity() == real_pr, "DEV_IMAGE_ORDINARY_PR_CHANGED")
    protected.current_main(source)
    installed_tree = g.ci_evidence.commit(api, install)["tree"]["sha"]
    return {"scope": "ordinary-dev-image-only", "ownerId": OWNER["id"], "planRunId": plan_id,
            "candidate": source, "candidateTree": tree, "pullRequest": number, "headRef": branch, "reviewedHead": head,
            "protectedBase": base, "installedMerge": install, "installedTree": installed_tree, "controllerSource": controller,
            "reviewedDeltaSha256": pr_delta, "installationDeltaSha256": full_delta}
