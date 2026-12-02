# Make the existing early grades selectable in DEV review

**Status:** Accepted for DEV implementation, December 1, 2026 (America/New_York). Exact-source publication and observed acceptance remain separate.

## Source and problem

During the already authorized DEV review, the owner reported that the earlier Pre-K work was absent from the grade selector. The six-grade curriculum, parent-selected grade, early activity renderers and restricted creation handoff are already implemented. The ordinary application build deliberately omits early grades from both selectors and rejects them in the profile store. The current DEV builders selected that ordinary build, so the feature was unavailable for the intended review.

## Decision

Use the existing `early-preview` build mode in two explicitly nonproduction routes: the isolated, private same-repository PR preview and the persistent DEV app image recipe. This makes Pre-K and Kindergarten available through the actual parent controls and the same profile store, without inventing a URL bypass or a second grade selector.

The PR builder selects this mode only on its existing admitted pull-request path. Its main-push path retains the ordinary application build. The DEV image recipe is separate from TEST and production recipes. The existing parent/profile guards, exact saved-grade behavior, early creation handoff and server-bound guided-creation authorization remain authoritative. No server flag, hosted provider, spending allowance, audience or family participation is activated by selecting a frontend build mode.

The preview is for the authorized adult and synthetic-profile review described by the [early-learning verification contract](../evidence/early-learning/README.md). The [November 25 decision](2026-11-25-early-learning.md) continues to hold ordinary TEST and production selection and imports. An ordinary build must preserve held early-grade data without erasing it or silently changing its grade.

## Publication boundaries

The isolated preview retains its credential-free candidate build and trusted private publisher. Keep the existing CI writer, package and lockfile policy, exact source/artifact verification and private access controls. A new package script is unnecessary: the existing typecheck and Vite named-mode command provide the required build.

The persistent DEV image change is prepared source. It requires the existing exact-candidate qualification, immutable image and deployment receipts before the stable DEV address can be described as updated. This decision does not widen or replace the protected release verifier. A private PR preview does not establish that the stable DEV service has changed.

## Alternatives and acceptance

Adding only dropdown options would leave the profile store rejecting those grades. Removing the shared grade guard would extend the change into ordinary builds. A separate standalone review already offers all six grades, but does not exercise the actual DEV grade selection path. Selecting the existing mode in the two DEV builders provides that path within the intended environment.

Verify the compiled DEV application exposes and persists all six parent-selected grades, rejects stale/unauthorized profile actions, preserves sibling history, mounts early Math and English, and retains the restricted creation handoff. Keep ordinary-build rejection and recovery coverage. Verify the PR build selection and unchanged CI policy projection. Existing synthetic early journeys supply browser evidence; target-device speech, physical interaction, curriculum/art review, real-child participation and production acceptance keep their separate evidence requirements.
