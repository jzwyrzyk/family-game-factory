# Complete DEV experience and evidence gaps

The owner's December 2 direction is to repair the missed experience requirements
and prevent deployment success from being reported as a fully functioning DEV.
This clarifies the existing [product intent](../../PRODUCT-DOCTRINE.md) and
[persistent live-AI DEV requirement](DEV-WORKBENCH.md); it does not authorize
external invitations, change privacy permissions or replace protected release
controls.

## One inventory, distinct kinds of proof

[The executable catalogue](../../scripts/environments/dev-experience.json)
contains 22 required DEV journeys across the household and private-family
surfaces, plus two separately scoped external-family release groups. It links
each journey to its existing implementation/acceptance contract. It is a compact
cross-feature index, not a replacement for the detailed
[36 family production cases](../family-beta/PRODUCTION-ACCEPTANCE.md).

The household route, private-family route, disconnected PR preview and real
device are different evidence scopes. A full DEV experience review must cover
the household and privately configured synthetic-family paths. Missing family
hosting is an open scope requirement, not an instruction to manufacture guardian
consent or redirect a household API to a production family.

| Required distinction | What cannot close it |
| --- | --- |
| Real coach review → Studio Build → play → explicit Keep → reopen | Separate successful coach and direct job/keep API calls |
| Generation, chat, dictation and hosted narration | Funding only chat/read-aloud, or checking HTTP health/configuration flags |
| Pre-K/K supervised AI creation | Early grade selectors and local activities without the server guidance grant |
| Natural audible speech and microphone/cancellation on supported devices | A simulated voice, a viewport screenshot, or Linux browser-engine tests alone |
| Every task/dialog/loading/failure/fullscreen exit and return | A manifest that only registers page IDs |
| Exact originals used in an online generated game | Local scenes, saved art plans, or review-mode sample gameplay |
| Verified native and derivative artwork copies on Safari | A compatibility diagnostic that truthfully reports `unsupported` and preserves local bytes |
| Fresh-device recovery of the promised domains | Local autosave, a downloaded recovery file, or an artwork-only recovery point |
| Source-unavailable independent recovery and safe rollback after new writes | Recovery while the source is still available or pre-write rollback only |
| Repeatable protected operations and current runtime availability | A source-prepared controller, deployed images, or an expired allowance |

Existing local art preservation, parent controls, reports, exact revision pins,
and learning evidence must be retained. An unverified operating journey is not
evidence that its implementation is absent.

## Run and interpret the audit

```sh
python3 scripts/environments/dev_experience.py --check-catalog
python3 scripts/environments/dev_experience.py --markdown
```

The first command validates catalogue structure and source references. Its zero
exit establishes only that check. The second lists missing proof and exits 2.
The [read-only workflow](../../.github/workflows/jems-dev-experience-audit.yml)
runs on relevant PR/main changes, tests the rejection rules, publishes the full
gap table in the job summary, and retains JSON/Markdown audit artifacts. It has
no deployment credential or provider call. Its successful job means the audit
executed, **not** that the listed journeys passed. No live acceptance evidence
is attached by this source-check workflow.

For a concrete release review, the optional `--identity FILE --evidence FILE`
inputs let the same checker identify missing, stale, mismatched, skipped,
unsupported or failed declarations. `--include-external` also includes the two
external-family release groups. The formats are deliberately bounded and reject
unknown fields, duplicate proof records and non-first-attempt references.
Sensitive manifests, identities, receipts, family data and private recordings
must not be committed to the public repository.

The sanitized current identity has these exact fields:

| Field | Required source |
| --- | --- |
| `sourceSha` | Full application commit observed serving |
| `frontendSha256` | Actual served frontend content inventory |
| `deploymentManifestSha256` | Existing immutable DEV manifest fingerprint; binds images, worker, sandbox, numeric secret versions, IAP and budget/configuration |
| `householdConfigurationSha256` | Canonical actual serving readback, including revisions, numeric secret references and capability configuration |
| `familyReleaseIdentitySha256` | Complete independently observed private-family source/frontend/backends/worker/configuration tuple; `null` keeps that surface unqualified |
| `workerSha`, `sandboxSha256` | Actual isolated worker and signed sandbox identities |
| `allowanceExpiresAt` | Reviewed paid allowance expiry in UTC Unix milliseconds; must still be current |

The checker hashes this complete identity. Each candidate proof record contains
`requirement`, `proof`, `result`, `releaseIdentitySha256`, `observedAt` and
`receipt` (`runId`, `runAttempt`, `artifactId`, `archiveSha256`). Proof kinds are
the catalogue's declared categories. Current capability observations expire
after five minutes for this audit; durable journey observations remain bound to
the exact tuple. Any tuple change, including configuration or allowance renewal,
invalidates old declarations. Later reuse needs independently reviewed evidence
rebinding; the checker does not silently carry it forward.

## The trust boundary remains open

This tool verifies shape, declared coverage, equality and time limits. It does
**not** authenticate an artifact or establish that its declared proof kind is
true. Relabelling fixture evidence as live cannot grant acceptance: even a
complete all-success submission returns
`EVIDENCE_REPORTED_NOT_AUTHENTICATED`, exits 3, and always retains
`functionalAcceptanceVerified:false`, `authorizesMutation:false` and the
`authenticated-receipt-adapter-required` blocker. Malformed input exits 1.
`reportedCoverageComplete` is only a statement about the submitted declarations.
Do not consume it as readiness, approval or permission.

The permanent operating successor still must connect an independently protected
DEV evidence producer and authenticated reader. Reuse the existing
[production evidence intake](../../scripts/environments/production_gate.py):
fetch exact successful first-attempt runs/jobs, validate workflow/source policy,
verify artifact metadata and archive bytes, bind real serving readback before
and after the journeys, and verify actual provider settlement/recovery/device
observations. A local JSON file, typed identity or arbitrary URL cannot replace
that provenance. The new audit does not claim this adapter is installed.

Incremental image deployments may succeed while the full experience remains
incomplete. The existing image-only DEV mutator, protected controller pins,
TEST/PROD holds and paid-admission controls retain their current authorities.
Do not remove a disabled flag, loosen exact-original validation or expand a
young child's permissions just to make the audit appear complete.

## Current source gaps requiring closure

At audited main `4db5dbe5347089fab716d08341765c7e79b2ba12`:

- [Funding draft #258](https://github.com/jzwyrzyk/family-game-factory/pull/258)
  prepares only chat/narration allowance and explicitly holds generation and
  dictation. It is not full capability activation.
- Household DEV configuration does not provide the private-family continuity,
  independent recovery or early parent-guided creation surface.
- Native WebKit artwork admission is unresolved. Its diagnostic can pass while
  reporting unsupported copying; the observed native raster also differs from
  trusted Chromium replay. A PNG parser-only change cannot close that result.
- Selected My Art remains blocked from ordinary online game generation pending
  the reviewed delivery and capture-isolation path.
- Full connected Studio, real-device voice/navigation, new-device restoration,
  representative capacity and installed repeatable release automation retain
  their actual operating evidence gates.

The accompanying source corrections address a narrower pair of reproducible
defects: parent help retries a failed save-first exit when the adult explicitly
tries again, and the early-grade experiment shelf explains availability and
offers guarded Make a scene. Their regression evidence does not close the
larger live requirements above.
