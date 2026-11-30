# A complete parent journey for private family beta

**Status:** Accepted. The original November 28 draft/rollout hold is superseded
for combined private DEV review by the owner's November 30 instruction to push
the drawing overhaul, parent experience, family readiness and artwork protection.
TEST, production, external-family and provider activation retain their separate gates.
The original decision and evidence below preserve the scope when written.

**Decision date:** November 28, 2026. **Integration base:** PR [#226](https://github.com/jzwyrzyk/family-game-factory/pull/226), `execution/coordinated-activation`. Implementation began at `632018d1c54501f1e1d392d45bc146cf96cdec2a` and reconciles its current head `22c213304693a2ae78944e7aa2cadf6ba58b7c22`. The intervening nine-file operations/workflow update leaves the application, backend, artwork and build inputs unchanged. The owner asked for benchmarked parent journeys that fit jems as well as the child experience, with a comprehensive PR for review and development and no rollout.

## Context

Family beta already has substantial access, consent, export, recovery and erasure mechanisms. Their entrances, scope language and parent follow-through were fragmented. A parent also needs understandable local learning controls, meaningful download choices, a way to ask for help, and an honest account of what has happened to a request. The [37-finding review](../family-beta/PARENT-EXPERIENCE-REVIEW.md) records the evidence, benchmarks and remaining operational requirements.

## Decision

Use one production **For parents** component in the actual application and the pre-play `/grown-ups` route. Its five task groups are Family, Learning & play, Privacy & data, Account & devices, and Help. Existing learning reports and settings retain their owners and evidence semantics. Shared jems typography, semantic tokens, page headers, context navigation, cards, actions and focus handling provide the visual foundation; the parent layout uses readable adult density.

Parent Mode is a short-lived, explicitly opened authority. Remote actions recheck the live family/device grant. Lock invalidates the server's device-bound parent version as well as local UI proof; late reads/downloads cannot restore the closed view. The local-only build clearly describes a device view that anyone with browser access can confirm. That view never verifies a guardian or substitutes for provider, family or Adult Private permission. The existing Adult Private lifecycle remains a separate development capability. An explicitly started Make together session retains only its existing bounded learner/device/guardian/consent grant when management closes; parents must separately end guidance before leaving the child. This preserves the existing supervised Start → Home/Create journey without retaining full Parent Mode.

Separate four useful copies: original creations, a readable learning summary, a restorable browser backup, and an approved family privacy response. Show scope and omissions. Keep original bytes and the existing backup schema. Family beta continues to disallow unsupported recovery-file uploads and points to the approved recovery route.

Add bounded, family-owned requests for export, deletion, correction, guardian change, help and content concerns. Each has a stable reference, child-or-family scope, idempotent intake, progress, response and next step. Parents intentionally write the short message; the service does not attach drawings, transcripts, screenshots or device credentials automatically. Operator review uses existing IAP, target confirmation and passphrase step-up. An intake status is not erasure. Whole-family fulfillment binds the existing executed privacy case; child-only fulfillment requires the separately verified external workflow and scope evidence. An incomplete or cancelled case says so.

Allow a previously verified, processing-suspended guardian on a still-trusted device to open a purpose-limited request desk without renewing play or optional processing. Revoked/lost-device access uses the configured independent contact route. Final delivery after whole-family deletion uses that verified outside-account contact because the account's request records are erased too.

Give a child a simple **Something is wrong** route: stop playback/read-aloud, preserve work, ask for a grown-up and hand off to the real parent entrance. No child report form or implicit content upload is introduced. Retain direct Practice, Creative Studio, My Art, existing saved games and the current friendly reading controls.

Reloading or switching explorers discards this tab’s Make together bearer, preventing new guided requests from that tab. It does not itself prove immediate cancellation of already submitted server work. Explicit End, device revocation, processing withdrawal and the server expiry check retain their cancellation barriers.

## Consequences and limits

The single verified guardian model remains explicit. Co-parent accounts, subscriptions, schools, international distribution, public sharing and optional analytics are not silently added. The implementation provides a usable workflow; actual guardian verification, a staffed contact, operator identity, retention schedules, provider approval and tested external deletion still require real operating evidence. The source review is not a legal opinion or a launch approval.

The PR is stacked on the current family integration branch so reviewers see this increment. Existing environment automation accepts current PRs targeting `main`; the stacked draft does not authorize or cause a deployment. No workflow trust policy, production configuration, provider switch or release approval is changed. After the owner releases the hold, rebase/reconcile the current integration source and run the existing private DEV/TEST and physical-device acceptance gates.

## Evidence and related contracts

- [Parent experience contract](../family-beta/PARENT-EXPERIENCE.md): journeys, scope, states and acceptance.
- [Review and implementation disposition](../family-beta/PARENT-EXPERIENCE-REVIEW.md): benchmark sources, all 37 findings, actual source evidence and remaining gates.
- [Existing parent reporting](../parent-progress/README.md): evidence, owner isolation and honest learning claims.
- [Family trust boundaries](../family-beta/ARCHITECTURE.md), [privacy inventory](../family-beta/PRIVACY.md), and [owner procedures](../family-beta/OWNER.md).
- [Shared design system](../design-system/README.md), [child interface](../brand/CHILD_INTERFACE.md), [storage recovery](../storage/README.md).
