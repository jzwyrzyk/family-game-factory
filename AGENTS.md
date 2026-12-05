# Working on jems

This is the entry point for people and coding assistants working in this repository. The product is **jems**; the repository retains the Family Game Factory name.

## Start with the right context

At the start of a new task, after a handoff, or after losing conversation context:

1. Read [PRODUCT-DOCTRINE.md](PRODUCT-DOCTRINE.md) for intent and non-negotiables, [ARCHITECTURE-CURRENT.md](ARCHITECTURE-CURRENT.md) for implemented boundaries, and [DELIVERY-STATE.md](DELIVERY-STATE.md) for dated evidence and active work.
   Stop at the first `<details>` in each root reference. Its remaining sections route old inbound links into the dated archive. For a shell read use `sed '/^<details>/,$d' FILE`. Use the feature table in the index to load only the relevant contract.
2. Use [docs/README.md](docs/README.md) to read the feature contracts and [decision records](docs/decisions/README.md) relevant to this task. Read the actual code and tests before changing behavior. Do not load every historical assignment as current instructions.
3. Verify the current branch, working tree, base/main SHA, related open PRs and dependencies. Work from an isolated branch; preserve concurrent work. For a continued task, inspect what changed since the last verified SHA instead of restarting the entire audit.
4. Establish the requested outcome, applicable invariants, integration points and acceptance evidence. A user-approved plan or release scope is not evidence that its implementation or deployment succeeded.

For child-facing copy, layout, learning cards or spoken output, read [Child interface: clear at six](docs/brand/CHILD_INTERFACE.md). Keep fewer words, readable type, actual-surface contrast and friendly explicit narration; inspect composed mobile help/error states.

For Gem Pal concepts, Base/Grown forms, expressions, art quality, or continuity, start with [Gem Pal Studio](docs/pals/STUDIO.md) and the [repository skill](skills/gem-pal-studio/SKILL.md). Resolve the current character-reference index and exact selected form before image work; do not infer art approval or runtime integration from the method.

For a substantive project answer, consult the applicable references before reasoning from memory. For a development task, apply the same references to implementation, validation and handoff. If repository or live-service access is unavailable, identify the missing evidence and qualify only the affected claims.

## Authority and conflicting evidence

- Current explicit user instructions and existing session authorization determine task scope. Do not invent another approval step for work already authorized. A historical document's old instruction to keep a former PR in draft does not override a later explicit approval.
- Product doctrine and accepted decisions describe intended behavior. Executable source describes implemented behavior. Delivery evidence describes a particular build, environment and observation time. None substitutes for the others.
- A conflict is a documentation or implementation issue to reconcile, not permission to quietly redefine the intent. Record material changes to accepted intent in a decision record with the supporting request/issue/PR.
- Existing assignment reports, test artifacts and release handoffs are historical evidence. Preserve their original scope; link a superseding source instead of rewriting history.
- Do not describe a draft as merged, a merge as deployed, deployment as paid activation, or fixture CI as live-provider/device/child acceptance. Unknown is a valid state. Verify volatile state again before release claims.

## Direct operations within the approved task

For diagnostics, merges or releases, use the authenticated execution tools already available before asking the owner to relay terminal commands. Follow [Direct diagnostic access](docs/operations/ASSISTANT_ACCESS.md) for connection setup and limits. Within the owner's authorized scope, investigate routine failures, prepare permitted fixes and verify the outcome. For a larger in-scope change, give a brief heads-up and continue; do not turn each command into a new approval request. A request to prepare or review work does not authorize a merge, deployment or expanded access; preserve explicit holds. Engage the owner for initial authentication or an actual decision about expanded authority/trust, spending, destructive production data, sensitive-data exposure or product direction. Bring a diagnosis and recommended action when escalating. A configured/merged script is not evidence of a working cloud connection.

For a new diagnostic/development session, use the canonical SDK/source preflight in
[Assistant access](docs/operations/ASSISTANT_ACCESS.md#canonical-sdk-preflight--november-26-2026).
Direct managed identity qualification is currently blocked and is not a prerequisite
for the independent GitHub operations or nonproduction setup lanes. Use source-only
preflight (`diagnostic_preflight.py --expected-source FULL_REVIEWED_SHA --source-only`)
while that blocker persists; do not retry denied authentication endpoints.
Select the actual managed GCP alias (`GCP` in the verified connection), verify the
reviewed checkout and effective account, and keep unavailable access distinct from
permission denial. Never copy credentials, make managed directories writable or use
an owner ADC/CLI fallback to bypass a missing connection.

## DEV → TEST → PROD

Read [the environment contract](docs/development/DEV-TEST-PROD.md) for development, previews, integration, UAT and release work. It supersedes earlier standalone DEV/staging proposals while preserving useful source and historical evidence. Applicable application PRs need an interactive private DEV preview; changes to visible behavior need owner visual/interactive acceptance. Documentation-only work does not require a preview. Approved integration enters permanent TEST after CI. Production approval binds the exact tested source, frontend/backend artifacts, worker/runtime identities and applicable configuration; deployment verification is separate from merge and CI.

Require an authenticated operations receipt for the current serving release before reporting permanent DEV access complete. Keep enrollment, privilege details and original access evidence private.

Use GitHub Actions and scoped identities for routine operations. Never make Cloud Shell an ordinary owner prerequisite for previews, release, diagnostics, recovery or cleanup. Preserve the active production cutover and existing release-intent controller. Additional privilege or spending needs a concrete reviewed setup decision; routine implementation within existing authorization does not need repeated confirmation. Missing deployed TEST, live-provider, device or owner acceptance must remain explicit.

For a funded DEV change, test the approved window across UTC month boundaries, repeated installation, concurrent family and household requests, and edit or retry of an existing game. Check the remaining lifetime and game-lineage limits after each operation. Keep the approval record and provider evidence in the private operational repository. A worker callback must prove its assigned job and attempt before receiving information about a family job. Exercise a wrong audience, another job and a closed grant through the actual callback handler.

Before calling DEV fully functioning or the intended experience complete, review
the [cross-feature experience inventory](docs/development/DEV-EXPERIENCE-ACCEPTANCE.md)
and run `python3 scripts/environments/dev_experience.py --markdown`. Carry every
applicable missing proof into the release report with its surface and exact
candidate. This command is an unverified gap audit: exit 2 means incomplete;
even a fully reported submission exits 3 and cannot authenticate acceptance.
Its CI success must never be presented as live readiness. Real closure requires
the protected receipt path and observed provider, recovery and device journeys.

For a change spanning the application, generation worker and DEV operations, identify the single application integration branch, fetch the current heads, and record which private dependencies supply code, which are installed and which require owner action. Keep worker credentials and operational evidence in their private repositories. Exercise the normal user entry with failure, retry, refresh and an owner/profile change wherever a new save or remote call crosses those boundaries.

The persistent DEV static workshop can use an independently authorized keyless observer on a protected workflow. Keep its scope limited to the reviewed static journey. Family sessions, parent actions, live paid behavior, audible speech and physical-device observations require their own applicable evidence. Record the original failure and each subsequent attempt separately.

## Invariants to preserve

The [doctrine](PRODUCT-DOCTRINE.md) and feature contracts provide the detail. In particular:

- The child owns the idea, experiments and explicit **Keep** decision. Coaching, local editing, generation and public publishing are distinct actions. Unsupported changes stay honest and recoverable.
- Preserve existing games, child-authored drawings, profile boundaries, immutable revisions, undo/fork history, runtime compatibility and parent backups. An older feature branch must not overwrite newer behavior when integrated.
- Keep game difficulty separate from host-owned Math/Language learning. Observed counts, assisted evidence, independent evidence and educational efficacy are different claims.
- Keep browser/gateway/preview free of model secrets. The private generation worker and separately approved private coach have different credential boundaries. Preserve trusted-device checks, transactional spending admission and no automatic replay of uncertain paid POSTs.
- Prefer the simplest game form that preserves the requested actions and consequences. Passing compilation or rendering a themed scene does not establish playable intent fidelity.
- Preserve approved jems assets and touch/mouse/keyboard usability. Real device, visual, gameplay and learning evidence have separate limits.

## Editing and integration

Run `npm run check:changed` while editing. It includes committed branch changes, staged and unstaged edits, and untracked files relative to the merge base with `origin/main`. Use `-- --plan` to inspect the selection or `-- --domain coding` to add a journey. Inspect the actual UI on affected devices or viewports and iterate locally. A candidate checkpoint earns a hosted prospective-merge run and owner-review packet. Recheck the integrated tree against the current base and all required contexts. Release retains its exact-source, artifact, configuration and acceptance gates.

Inspect related open PRs before branching. Record the shared contract, its single implementation owner, the dependency SHA and the selected integration PR in the PR description. Keep independent work in separate branches. When two alternatives implement the same foundation, reconcile their diffs in one selected route and preserve unique work from each. Link earlier receipts with their exact source and scope. Recompute proof when an input changes. Existing branches should merge current main into a checkpoint branch, resolve CI and registry changes alongside their feature changes, run focused checks, then qualify the resulting prospective merge.

## Make the change and its references agree

1. Read the affected source, feature contract and relevant decisions; identify overlap with other PRs before editing shared files.
2. Implement the requested change and meaningful validation. Use the relevant existing suites in `package.json`; broaden validation only for a concrete integration risk or required gate.
3. Update the appropriate canonical/feature documents in the same PR. Record why an important choice was made, which alternatives were actually considered, and what would cause reconsideration. Do not invent a decision history.
4. Run `npm run docs:check`. For each affected area, inspect its actual diff, correct the documents or record a specific no-impact rationale with `npm run docs:review -- <area> --outcome updated|unchanged --reason "..."`. Run the check again. Never refresh review records merely to turn a check green.
5. Complete the [PR template](.github/PULL_REQUEST_TEMPLATE.md), including integration, evidence, documentation and remaining release implications. Use exact source SHAs and scoped evidence; keep secrets, private transcripts and child data out of this public repository.

After merge, deployment, activation, rollback or observed acceptance, refresh the affected entries in [DELIVERY-STATE.md](DELIVERY-STATE.md) through the [maintenance process](docs/context/MAINTENANCE.md). Record failures and unknowns as well as successes. Do not silently expand a future research PR into the current release.

## What these instructions can and cannot do

Repository-aware assistants can load this file as their entry point. Ordinary chats do not necessarily read GitHub automatically. [ChatGPT Project instructions](docs/context/CHATGPT-PROJECT-INSTRUCTIONS.md) provide the matching retrieval rule. The checks establish reference coverage and recorded review, not automatic semantic correctness or production readiness.

## Shared frontend presentation

Before changing host UI, read [the design-system guide](docs/design-system/README.md) and [migration inventory](docs/design-system/INVENTORY.md). Identify the feature owner and current archetype; reuse production templates, components and semantic tokens. Apply general owner feedback in the shared layer before patching individual pages. Preserve guarded callbacks, original artwork and existing specialist controls. Run focused design contracts and inspect the actual rendered product; the gallery alone does not establish integration or owner acceptance.

Apply [Page navigation and recovery](docs/design-system/PAGE_NAVIGATION.md) to every new or changed page and interaction state. Declare entry, onward action, safe back/exit, work preservation and recovery for the applicable role/grade/feature-flag states. Verify the actual resulting behavior, including browser history/direct entry, dialogs, fullscreen and unavailable services; a visible button alone is not evidence. Keep child exits reachable with 48px targets, preserve existing guards and report untested states explicitly. The candidate's `review:coverage` gate validates declarations; it does not establish complete behavioral coverage, deployed enforcement or release acceptance.
