## Intent and resulting behavior

<!-- What user need or defect does this address? Link the request/issue and relevant doctrine, feature contract or decision. Explain what actually changes for the user. -->

## Implementation and integration

<!-- Summarize the approach, important tradeoff and affected components. Identify overlapping/stacked PRs, base/source SHA, compatibility or saved-data implications. Preserve newer merged behavior when reconciling old branches. -->

For a creative asset change, identify the original-byte authority, pinned revisions, cleanup on owner change and the rendered evidence. An art-delivery change also needs an independent review of worker access and model-facing captures before activation.

For changes to paid DEV admissions, link the tests for the same spending window across month rollover, retry, family transfer and game edits. For a worker callback, include the denied wrong-job and closed-grant cases. Keep account details, private provider terms and family receipts in the private operational record.

## Evidence

<!-- For creative asset and world changes, list affected workstreams and shared-module owners. Bind each applicable assertion to an exact source, synthetic screenshot or playback capture, integrity/restore test and negative owner or generated-game boundary test. Identify prior-reader rollback compatibility and unresolved independent release gates. -->

| Claim / acceptance criterion | Check or observation | Exact SHA / run / artifact | Result and limits |
| --- | --- | --- | --- |
| | | | |

<!-- For CI changes, record exact base/head/tested-merge identities, selection reasons, full versus reused versus shadow scope, original-command coverage, first-attempt failures/retries, wall time including queue, runner minutes and artifact retention. A green draft is not protected-main activation. Follow docs/evidence/README.md#ci-architecture-and-performance; executable narrowing needs proven dependency coverage and unknown/shared/security-sensitive changes stay full. -->

<!-- Include relevant negative/recovery cases. Distinguish mocks/fixtures, real providers, real devices, visual review and observed play/learning evidence. Unrun checks and remaining gaps belong here. -->

<!-- For child-facing UI, apply docs/brand/CHILD_INTERFACE.md: remove redundant copy, retain 18px labels / 20px task text, verify actual-surface contrast at phone sizes and in help/error states, and preserve explicit friendly narration and cancellation. State observed coverage, not a site-wide claim from one screenshot. -->

<!-- Learning changes use docs/learning/LEARNING_WORKSPACE_STANDARD.md. Identify the skill family, profile band, response serialization and evidence impact. Link a rendered child interaction, accessible tap/keyboard route and a retry/help/return case. Report which delivery gates and real-device observations remain open. -->

### Page navigation and recovery

<!-- For new or changed UI, follow docs/design-system/PAGE_NAVIGATION.md. Link the affected page/state records, including applicable role/grade/flag variants. Mark each applicable check only after observing the behavior; explain not-applicable cases and list untested states in the evidence table. Documentation-only changes may state not applicable. This checklist is not a claim that a comprehensive automated gate exists. -->

- Page/state records and applicable role/grade/flag matrix:
- [ ] Normal entry, meaningful onward action and every offered Back/Close/Cancel/Done action reach their declared result.
- [ ] Browser Back/Forward, refresh and supported direct entry preserve context or provide a working fallback.
- [ ] Unsaved work, save failure, leave/reopen and profile changes preserve the correct owner's content and existing guards.
- [ ] Dialog dismissal, keyboard focus/return and scrolling work; touch exits remain reachable with 48px child targets at affected sizes.
- [ ] Applicable fullscreen/embedded, loading/error/offline, denied and expired-session states retain a safe exit and truthful recovery.
- [ ] Exact-source behavioral evidence and remaining untested conditions are recorded; no unresolved P0/P1 navigation finding remains in the affected journey.

## Preview and acceptance

<!-- Follow docs/development/DEV-TEST-PROD.md. Applicable application changes need an interactive private DEV preview; documentation-only changes may state not applicable. Automated status must bind the current PR head and actual deployment receipt. A merged PR is not necessarily deployed. -->

- DEV preview URL, deployment status and exact deployed source:
- Affected user journeys and suggested manual acceptance steps:
- Before/after screenshots, when relevant:
- Owner visual/interactive acceptance and exact reviewed source, or pending:
- Companion worker or operations changes, their protected revision, installation state and dependency order (when applicable):
- Authenticated observation scope, exact serving identity, and original failed attempts or missing device/provider evidence:
- Known limitations and integration readiness:
- Full DEV experience audit and remaining proof by surface (see `docs/development/DEV-EXPERIENCE-ACCEPTANCE.md`; source-check success is not functional acceptance):
- TEST release identity / included changes / deployed UAT evidence, when available:
- Remaining production approval, deployment verification or recovery evidence:

<!-- Keep mocked-provider, real-provider, real-device and owner acceptance separate. Any relevant source/artifact/configuration change invalidates prior release approval. Never paste secrets, private transcripts or family data into this public PR. -->

## Documentation review

<!-- Run npm run docs:check. Inspect each affected area; update its documents or record a specific no-impact reason with npm run docs:review -- <area> --outcome updated|unchanged --reason "...". Commit the registry change. A generic checkbox or fresh timestamp is not a review. -->

- References consulted:
- Documents / decision records changed:
- Areas reviewed; rationale for any unchanged documents:
- Documentation-check result:

## Delivery and follow-up

<!-- State implemented/merged/deployed/activated/verified separately. Link an existing rollout/rollback plan only when this PR affects a release. Describe remaining work, owner/dependency and current release scope; future research does not automatically ship. Reuse existing authorization instead of requesting it again. -->

- For DEV operational changes, record current qualification status and remaining approvals. Keep enrollment and detailed evidence private.

- Current disposition and remaining acceptance:
- Deployment/configuration/worker-pin implications, if any:
- Follow-up issue(s), if needed:

<!-- Before reporting a merge, release, activation or rollback, update DELIVERY-STATE.md with the exact evidence and observation time. Never commit credentials, child content or private consent records. -->

<!-- Host UI: identify the existing feature owner, archetype and reused design-system components/tokens. Explain legitimate specialist exceptions, run design:check/design:test and relevant rendered checks, and report actual pages migrated. Library/gallery existence alone is not migration completion. See docs/design-system/README.md. -->
