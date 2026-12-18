# jems documentation map

[Adult-only synthetic DEV retention decision](decisions/2026-12-07-adult-synthetic-dev-retention.md) · [current recovery and commissioning evidence](development/DEV-WORKBENCH.md#december-17-utc--dev-321-serving-verified-provider-source-qualified). Source, publication, serving and funded activation are separate.

[Workstream E game bindings and review evidence](game-art/README.md)

For current release status and the evidence for each gate, start with [delivery state](../DELIVERY-STATE.md). The [persistent DEV workbench](development/DEV-WORKBENCH.md#december-7--isolated-worker-rehearsal) records the separate isolated-worker rehearsal and diagnostic successor. The [November 24 cutover](operations/PRODUCTION_ACTIVATION.md) records the prior household release. Private preview, integrated TEST and production follow the [environment contract](development/DEV-TEST-PROD.md).

Before claiming the full DEV experience is complete, use the
[cross-feature acceptance inventory and executable gap audit](development/DEV-EXPERIENCE-ACCEPTANCE.md). The persistent synthetic family workshop has its own [hosting and acceptance requirements](../infra/nonproduction/family-beta/DEV.md).

The [December 2 DEV recovery](operations/DEV-RELEASE-RECOVERY-2026-12-02.md) records the integrated source's Trusted-family qualification hold, access findings and resumable release sequence.

[Parent experience](family-beta/PARENT-EXPERIENCE.md) · [37-finding review and implementation disposition](family-beta/PARENT-EXPERIENCE-REVIEW.md) · [accepted parent experience decision](decisions/2026-11-28-parent-family-experience.md). These cover parent access, profiles, data copies, support, request follow-through and the child-to-parent handoff.

[Comprehensive family development](family-beta/PRODUCTION-READINESS.md) ·
[36 production acceptance cases](family-beta/PRODUCTION-ACCEPTANCE.md) ·
[development review and evidence limits](family-beta/PRODUCTION-DEVELOPMENT-REVIEW.md) ·
[drawing draft protection](drawings/DRAFT_PROTECTION.md) ·
[exact artwork copies and independent recovery](storage/ARTWORK-CONTINUITY.md) ·
[owner operations and metrics](family-beta/OPERATIONS.md) ·
[myjems.com public release preparation](family-beta/PUBLIC-DOMAIN-RELEASE.md) ·
[dependency security qualification](operations/DEPENDENCY-SECURITY-2026-11-28.md).
These extend the same Parent Center and family authorities; source development
does not establish deployed service, domain or family-trial acceptance.

Private family operating procedures are in the [owner guide](family-beta/OWNER.md) and the [consolidated activation and rollback checklist](family-beta/ACTIVATION.md).

[Private family beta architecture and trust boundaries](family-beta/ARCHITECTURE.md) covers the household baseline, independent family accounts, protected browser delivery, approved entry artwork and the synthetic browser acceptance contract.

[Focused editing, workflow inventory and session handoff](evidence/DEVELOPMENT-VELOCITY.md). CI and validation: [architecture, complete workflow audit, coverage, benchmarks and evidence reuse](evidence/README.md#ci-architecture-and-performance).

The [combined #226 integration](https://github.com/jzwyrzyk/family-game-factory/pull/226), [feedback #281](https://github.com/jzwyrzyk/family-game-factory/pull/281) and [design integration #292](https://github.com/jzwyrzyk/family-game-factory/pull/292) are merged. [Current delivery evidence](../DELIVERY-STATE.md) distinguishes the #292 observed DEV promotion, #294/#301/#311 merged source and later activation gates.

Start with the canonical references below. Feature documents remain the detailed contracts; this index keeps them discoverable without copying all of their content into an engineering handbook.

The current four-experience release is consolidated in [PR134](https://github.com/jzwyrzyk/family-game-factory/pull/134). Its scope combines the Bubble Gum, Mining, Factory and first-learner Coding contracts below with shared navigation, profile settings, reading and Notifications. Source-PR histories are preserved; read delivery state for the current integration gates and release evidence.

The [standalone UI review](ui-review/README.md) packages the real UI for offline acceptance, with synthetic data, a coverage checklist and local findings exports.

## Canonical references

For the current drawing experience, use [Tablet drawing, saving and optional parts](drawings/TABLET_DRAWING.md). It supersedes the older rich toolbar and technical parts workflow while retaining exact original art, recovery and version bindings.

The [Drawing Workspace and connected-activity receipt](creative-universe/DRAWING_WORKSPACE_ACCEPTANCE.md) ties each workstream to its reviewed source, screenshots, offline sandbox and release state.


| Reference | Question it answers | Update when |
| --- | --- | --- |
| [Creative Asset & World Design Standard](creative-universe/STANDARD.md) | How does one child-owned artwork retain identity, versions, movement and roles across activities? | Creative storage, picker, worlds, games or destination support changes |
| [Agent entry point](../AGENTS.md) | What should an assistant read and preserve before answering or developing? | Working method or context-loading rules change |
| [Product doctrine](../PRODUCT-DOCTRINE.md) | Why are we building jems, and what must remain true? | An accepted product principle or tradeoff changes |
| [Current architecture](../ARCHITECTURE-CURRENT.md) | What is implemented, where does it live, and how do boundaries interact? | Components, APIs, storage, trust or version contracts change |
| [Delivery state](../DELIVERY-STATE.md) | What is merged, deployed, activated, verified, or still unknown? | PR disposition, release intent, deployment or acceptance evidence changes |
| [Decision records](decisions/README.md) | Why did we choose this approach? | A consequential choice is accepted, replaced or reversed |
| [Maintenance process](context/MAINTENANCE.md) | Who updates the references, and what catches drift? | Checks, review routing or upkeep changes |
| [Page navigation and recovery](design-system/PAGE_NAVIGATION.md) | How does every page/state open, continue, leave safely and preserve work? | Entry, exit, browser history, dialogs, recovery, access states or navigation evidence changes |

[Child interface: clear at six](brand/CHILD_INTERFACE.md) applies to child copy, readable task surfaces and optional narration. See the [learning readability and voice decision](decisions/2026-11-20-learning-readability-and-narration.md) for the scoped repair and release boundary.

## Choose the task-specific references

| Task | Intent and detailed contracts | Implementation/evidence entry points |
| --- | --- | --- |
| Adult Private premium generation | [Completion and consolidated activation](game-intelligence/premium-benchmark/COMPLETION.md), [artwork prototypes](game-intelligence/premium-benchmark/ARTWORK-PILOT.md), [Model, evidence and budget contract](game-intelligence/PREMIUM-BUILDER.md), [stage-policy decision](decisions/2026-11-23-premium-builder.md) | Private Responses agent, authenticated job admission, isolated gameplay and independent review. The [post-cutover sequence](game-intelligence/PREMIUM-BUILDER.md#post-cutover-activation-and-rollback) covers worker compatibility and recovery. |
| Automated DEV → TEST → PROD | [Authoritative environment method](development/DEV-TEST-PROD.md), [one-time setup](development/SETUP.md), [DEV-first administrator verification](operations/DEV-FIRST-ADMIN-SETUP.md), [persistent private DEV](development/DEV-WORKBENCH.md), [GitHub TEST infrastructure transport](operations/GITHUB-TEST-INFRASTRUCTURE.md), [cost assumptions](development/COSTS.md), [accepted decision](decisions/2026-11-23-dev-test-prod.md) | `scripts/environments/`, `tests/environments/`, `infra/nonproduction/`, nonproduction workflows; private PR previews, permanent TEST and exact approval; deployed completion remains separately evidenced |
| Direct assistant diagnostics and one-time cloud connection | [Assistant access](operations/ASSISTANT_ACCESS.md), [accepted operating decision](decisions/2026-11-20-direct-operations.md) | `scripts/ops/diagnose.py`, `scripts/ops/bootstrap_diagnostics.py`; service/revision metadata through documented managed selectors; effective account and denied-write access require live acceptance |
| Production HTTP request evidence | [Consolidated permanent setup](operations/PERMANENT_CLOUD_SETUP.md), [autonomous triage](operations/AUTONOMOUS_TRIAGE.md), [diagnostic queries and ChatGPT retrieval](operations/PRODUCTION_DIAGNOSTICS.md), [browser setup and privacy proof](operations/PRODUCTION_DIAGNOSTICS_SETUP.md) | Dedicated GitHub workflow, private broker and [strict artifact schema](../ops/request-evidence.schema.json) |
| Operational policy checks and production release access | [Policy foundation](operations/POLICY_FOUNDATION.md), [Phase 2 runbook](operations/PHASE_2.md), [historical setup review](operations/ACTIVATION_REVIEW.md), [current production activation and source sequence](operations/PRODUCTION_ACTIVATION.md), [release continuity](assignment-006/RELEASE-CONTINUITY.md) | `scripts/ops/`, `ops/`, merged publication/rollout workflow definitions; fresh IAM collection and explicit approval of additional activation scope precede enabling the lanes |
| Coach, reliability and storage release control | [Current release assessment](operations/COACH_RELIABILITY_RELEASE_CONTROL.md), [five-component verification and F06 limits](child-continuity/RELIABILITY-2026-11-23.md), [preserved PR87/117 receipts](evidence/pr87-pr117-historical-receipts.md) | Exact source and hosted-check receipts, saved-data and rollback compatibility, blocked Cloud Shell inventory handoff, deployment evidence and remaining operational gates |
| Child creation, conversation and experiments | [Design-coach gold standard](design-coach/GOLD_STANDARD.md), [guided chat and build handoff](decisions/2026-11-20-guided-chat-creation.md), [child journey](child-journey/README.md), [creation release gate](jems-creation/RELEASE_GATE.md) | `src/studio/`, `src/factory/`, `tests/guided-*`, `tests/build-handoff-browser.cjs`, [child acceptance](child-journey/acceptance.md) |
| First creation, contextual hints and purposeful return | [First-creation contract](child-journey/FIRST-CREATION.md), [accepted journey decision](decisions/2026-11-19-first-creation-journey.md), [character-first refinement](decisions/2026-11-20-character-first-navigation.md) | `src/studio/guidance.ts`, `src/studio/guide-card.ts`, notebook preferences, `tests/studio-guidance.test.ts`, `tests/first-creation-journey.cjs`; optional guidance, existing build/save/learning authority |
| Drawings, reusable art and physical characters | [Art Studio](drawings/ART_STUDIO.md), [drawing gold standard](drawings/GOLD_STANDARD.md), [staged program](drawings/PROGRAM.md), [versioned-art decision](decisions/2026-11-19-private-art-studio.md) | `src/drawing/`, `src/assets/`, `src/creation/private-art.ts`, `tests/art-*`, `tests/drawing-*`; original/rig versioning, local scene/Rally use, owner-safe export/restore |
| Editable scenes, visual actions, and computational practice | [Creation Studio contract](creation-studio/README.md), [accepted continuous-creation decision](decisions/0007-creation-and-rebuild-practice.md) | `src/creation/`, `tests/creation-*`, `server/agent/creation-schema.ts`; source adapters, behavioral checks and specific formative history |
| Homepage, favorites and return-to-work continuity | [Homepage](homepage/README.md), [child continuity](child-continuity/README.md) | `src/studio/`, `src/games/`, `tests/homepage-entry.cjs`, `tests/build-continuity.cjs`, `tests/navigation-continuity.cjs`, `tests/navigation-shell.cjs` |
| Bubble Gum object assembly and adventures | [Builder contract](bubble-gum-builders/README.md), [accepted overhaul](decisions/2026-11-22-bubble-gum-assembly.md) | `src/games/bubble-gum-*`, `tests/bubble-gum-*`; new version 3 joins real objects, preserves earlier engines and finishes only after explicit continuation |
| Native gameplay, physical simulation and saved engines | [Game quality](GAME-QUALITY.md), [runtime compatibility](game-quality/STUDIO_COMPATIBILITY.md), [play review](game-quality/PLAY_REVIEW.md) | `src/games/`, `src/quality/`, `src/runtime/`; new Bubble Gum defaults differ from the historical physical-v1 report |
| Jem Factory pattern matching and machine play | [Factory contract](brand/GEM_FACTORY.md), [clearer play decision](decisions/2026-11-22-factory-play-clarity.md) | `src/games/gem-factory*`, `src/runtime/manifests.ts`, `tests/gem-factory*`; physical routing, forgiving cut recovery, two-cycle pattern progression and preserved finishing choices |
| Game archetypes and creative differentiation (research only) | [Archetype engine charter](archetypes/README.md), [Game Intelligence](game-intelligence/README.md) | `src/archetypes/`, `tests/archetype*`; 22 archetype records, 77 proposed mechanics, 88 design-only play patterns and headless prototypes; no production composition engine |
| Optional build-wait game | [Mind Your Jems design and validation](mind-your-jems/README.md), [recovery checkpoint](mind-your-jems/RECOVERY-CHECKPOINT.md) | `src/games/mind-your-jems*`, `public/art/mind-your-jems/`, `public/fonts/fredoka/`, `tests/mind-your-jems*` |
| Generated-game quality, intent and repair | [Game Intelligence](game-intelligence/README.md), [presentation quality](game-intelligence/PRESENTATION-QUALITY.md), [cross-vertical standard](game-intelligence/cross-vertical-standard.md), [merge handoff](game-intelligence/merge-handoff.md) | `server/quality/`, `server/actions/`, `server/sandbox/`; distinct visual styles, captured play, separate review and bounded repair |
| Shared Math and English presentation | [Learning workspace standard](learning/LEARNING_WORKSPACE_STANDARD.md) and [decision](decisions/2026-11-26-unified-learning-workspace.md) | Profile bands, interaction matrices, narration, assistance evidence, trusted themes and review |
| Math | [Math overview](adaptive-math/README.md), [curriculum](adaptive-math/curriculum.md), [integration](adaptive-math/integration.md), [acceptance](adaptive-math/acceptance.md) | `src/learning/`, host integration and learning tests |
| Language Arts | [Language overview](adaptive-language/README.md), [curriculum](adaptive-language/curriculum.md), [integration](adaptive-language/integration.md), [acceptance](adaptive-language/acceptance.md) | `src/language/`, language integration tests |
| Background problem solving and optional reasoning practice | [Formative feature contract](problem-solving/README.md), [standards and assessment comparisons](problem-solving/BENCHMARKS.md), [implementation and acceptance](problem-solving/IMPLEMENTATION.md), [accepted decision](decisions/0011-formative-problem-solving-evidence.md) | `src/problem-solving/`, trusted-host source adapters and `tests/problem-solving-*`; separate context from structured observations and from PR54 independent research |

| Parent progress, evidence and school connections | [Parent reporting contract](parent-progress/README.md), [research and benchmark](parent-progress/RESEARCH.md), [decision](decisions/2026-11-19-parent-evidence-reporting.md) | `src/parent/`, `tests/parent-dashboard*`; reports read the existing subject and creation records |
| Brand and visual experience | [Brand rules](brand/README.md), [approved library v1.2](brand/LIBRARY_V1_2.md), [visual decision](decisions/0009-approved-brand-library-v1-2.md), [Delight contract](brand/JOY_LAYER_RELEASE.md) | `src/brand/art-library.css`, existing brand styles, `public/jems-art/`, `public/fonts/jems/`, current identity URLs and [asset provenance](brand/art-library/README.md); use the supplied approved art |
| Gem Pal species, growth, expressions and character revisions | [Art reference library](pals/art/README.md), [character index](pals/art/character-references.json), [Gem Pal Studio](pals/STUDIO.md), [growth](pals/GROWTH_GUIDE.md), [Brio review](pals/art/characters/brio/README.md) | Package 2.9: 23 original profiles with 46 approved neutrals and 138 expressions; Brio adds two approved neutrals and six in-review expressions. The canonical index preserves exact identities and prior reference history |
| Making levels, evolving characters and achievement popups | [Making-journey contract](brand/GEM_PROGRESS.md), [cosmetic-progress decision](decisions/0008-cosmetic-making-journey.md), [artwork and review images](brand/achievement-art/README.md) | `src/brand/gem-progress.ts`, `src/brand/maker-identity.ts`, `src/brand/journey.ts`, Studio notebook/hooks, `public/jems-journey/`, `tests/gem-progress.test.ts`, `tests/gem-journey-browser.cjs`; cosmetic making evidence, not learning mastery |
| Lifetime gems, rewards and cross-activity milestones | [Rewards contract](rewards/README.md), [lifetime-rewards decision](decisions/0010-lifetime-gems-and-shared-rewards.md) | `src/rewards/`, source outboxes in learning/Studio/Creation, `tests/rewards*`; nonspendable engagement totals, separate maker ranks, local recovery and backup |
| Approved Gem Pal expression artwork and motion pilot | [Versioned expression contract](pals/EXPRESSIONS.md), [implementation decision](decisions/2026-11-20-pal-expression-runtime.md) | `src/pals/artwork.ts`, `src/pals/expressions.ts`, `src/pals/expression-explorer.ts`, `public/jems-pals/`; 21 active original profiles and 168 frames, plus two approved Brio neutrals, 180 ms Wink Base pilot, read-only preview (not saved Pal reassignment) |
| Collectible companions, funny encouragement and playable Pal scenes | [Jem Pals contract](pals/README.md), [companion decision](decisions/0012-pals-from-earned-activity.md), [two-form compatibility](decisions/0013-two-form-pals-and-current-main.md) | `src/pals/`, Creation owned-Pal shortcuts, `tests/pals*`; Nook and Navi starters, lifetime-threshold unlocks, two-form growth and [retired-Pal compatibility](decisions/2026-11-25-journey-cards-and-starter-pals.md) |
| Authentication, reconnect, parent/device operations | [Trusted family devices](auth/TRUSTED_FAMILY_DEVICES.md) | `server/trusted-devices.ts`, `server/sessions.ts`, gateway and paid-admission handlers |
| Temporary adult profile and guardian privacy | [Accepted one-site development decision](decisions/0005-temporary-adult-profile.md), [adult release and removal](adult-pilot/VOICE_RELEASE_AND_UAT.md), [parent privacy](privacy/PARENT_CONSENT_AND_ADULT_PILOT.md), [integration review](privacy/ADULT_CHILD_RELEASE_INTEGRATION.md) | `src/adult-pilot/`, `server/adult-pilot.ts`, `server/privacy/`, `src/builder/privacy.ts`, `tests/adult-*`, `tests/parent-privacy*`; accepted scope and branch implementation are separate from deployment |
| Private coach and speech | [Tap-to-dictate contract](issue-28/PUSH_TO_TALK_MVP.md), [private-service plan](issue-28/CLOUD_RUN_OWNER_PLAN.md), [speech release](issue-28/PRIVATE_SPEECH_RELEASE.md), [security/release](issue-28/SECURE_INFERENCE_AND_RELEASE.md) | `server/coach/`, `src/studio/`, dedicated coach image and deployment scripts |
| Unified games and Notifications | [Consolidation decision](decisions/2026-11-22-unified-game-notifications.md), [My Creations placement](decisions/2026-11-23-retained-games-in-my-creations.md), [Notifications](homepage/NOTIFICATIONS.md), [shared play](homepage/PLAY_VIEW.md) | `src/studio/notifications*`, `catalogue.ts`, shared player and native Mining adapter; one continuation card, owner-scoped unread metadata and explicit recovery |
| Profile level, fitted play and persistent reading | [Accepted repair](decisions/2026-11-21-profile-play-and-reading.md), [play view](homepage/README.md#games-stay-in-view), [read-aloud](speech/READ_ALOUD.md), [natural narration handoff](speech/NATURAL_NARRATION.md) | `src/learning/profile-setup.ts`, `src/studio/play-view.ts`, `src/speech/`, `server/coach/*narration*`; explicit profile settings, trusted host fullscreen, separate default-off TTS |
| Generation, isolation and release | [Current architecture](../ARCHITECTURE-CURRENT.md), [private worker bridge](assignment-004/private-worker-bridge.md), [service images](assignment-006/SERVICE-IMAGES.md), [sandbox GHCR publication](assignment-006/SANDBOX-PUBLISH.md), [delivery state](../DELIVERY-STATE.md) | `server/pipeline/`, `server/actions/`, `server/sandbox/`, `scripts/deployment/`, private worker repository |

### Gem Pal asset review routing

The expression package joins code and asset evidence. Review `public/jems-pals/**` with both the Pal runtime and character-design contracts; the general experience route still covers its public presentation. The exporter belongs to `pal-design`, while the binary verifier and its focused negative tests belong to `pals` and validation. These routes supplement the existing source coverage and retain ordinary fingerprint/link checks. Changes to an approved source pointer, manifest version or export bytes need review against the canonical character index; a passing decoder alone cannot establish a new artwork approval.

## Document classes and evidence

**Normative contracts** describe intended behavior and acceptance requirements. They do not prove deployment or that every requirement has passed. **Current architecture** describes source at its recorded baseline. **Delivery state** records changing external facts with links, SHAs, environment and observation time. **Research** describes hypotheses, experiments and unresolved decisions; being written or merged does not validate an outcome. **Historical reports** remain evidence for their exact original scope.

The [original charter](factory-v2-implementation-charter.md), [Assignment 001 traceability](requirements-traceability.md), [early gap analysis](gap-analysis.md), [Assignment 002](assignment-002/README.md), [owner pilot handoff](assignment-005/OWNER-PILOT.md) and [repair completion report](repair-program/COMPLETION.md) are valuable history. Their old branch statuses, pins and "current live" statements must not be used as today's inventory. Use [delivery state](../DELIVERY-STATE.md) and verify its observation date.

Prefer a link to the detailed contract over a copied version. Add new feature families to this index and to the [review registry](context/registry.json). Keep ephemeral execution logs in scoped evidence directories; preserve decisions and outcomes instead of dumping entire chats into the repository.

## Storage reliability and scalable persistence

[PR166 storage report](storage/README.md) · [complete source inventory](storage/INVENTORY.md) · [migration, retention and activation boundaries](storage/ROLLOUT.md). Integrated local recovery is distinct from the disabled indexed/cloud preparation and remaining application migration.

For private family operations, use the [owner guide](family-beta/OWNER.md) and [privacy review](family-beta/PRIVACY.md).

## Shared frontend design

[Design-system guide](design-system/README.md) documents canonical foundations, component contracts and editing checks. [Migration inventory](design-system/INVENTORY.md) maps actual pages, selected integration candidates, exceptions and pending acceptance. Consult these before introducing a new host header, action, palette or page layout.

[Page navigation and recovery](design-system/PAGE_NAVIGATION.md) defines the reusable page/state contract. The [navigation inventory](design-system/navigation-inventory.json) and [December 2 audit](design-system/navigation-audit-2026-12-02/README.md) retain source findings, observed behavior and unresolved coverage. `review:coverage` and `review:build` include the non-strict declaration checker and its negative tests; the separately invoked `navigation:strict` fails on recorded gaps/blockers. These checks do not establish that all routes work or replace authenticated, device and owner acceptance.
