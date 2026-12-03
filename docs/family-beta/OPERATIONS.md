# Jems Operations

This development increment extends the existing `/manage` surface and
`BetaAdministration`. It adds no account authority, public signup, billing,
analytics vendor integration or permission to invite real families. The review
base is `8aaf38f2943f878f608ee4dc1c4fe12ccaed0aef`, including the existing Parent
Center/request desk and drawing work. Hosted DEV, actual IAP/MFA/ingress,
physical-device and owner acceptance remain separate evidence.

## Console and authority

Six navigation destinations group the existing native entry controls: Overview,
Families, Usage and costs, Saved work, Requests, and Service and access. The
selected private contact reference stays visible. Pending verification and case
states have explicit next steps. Family search uses the existing bounded
directory; its 40 identity-record capacity includes retired identities.

The single exact IAP subject and separate operator passphrase verifier remain
mandatory. Every read/mutation rechecks the existing authority. This increment
does not configure or prove MFA; the deployed identity policy and ingress need
their actual acceptance. There is no new staff role editor, family impersonation
or child-content browser. A parent-authored request remains visible only through
the already-authorized selected-family request desk. It is not copied into
overview, usage, audit or command receipts. Parent choices, independent
verification, feature caps, provider evidence and spending remain distinct gates.

## Reliable commands and interruption

`POST /manage/action` requires the existing action, target, exact confirmation,
operator passphrase and parameters, plus a UUID `commandId` and the server-issued
`expectedVersion`. `/manage/state` supplies platform/create versions;
`/manage/family/<id>` supplies the family version. A family version covers the
relevant account/policy state, not play heartbeats or drawing activity. A request
review still checks its own existing numeric version.

The command receipt and action effects commit atomically. An identical replay
returns the prior outcome before consulting the now-changed target. Changed use
of the same ID is refused. Stale reviewed state receives
`COMMAND_VERSION_CONFLICT`; the operator must refresh/review rather than silently
overwrite it. Deferred writes prevent a refused action from committing partial
workspace effects, and preserve Firestore read-before-write ordering even when
the native transaction callback retries.

`POST /manage/command` accepts `commandId` and the operator passphrase under the
same IAP authority. It returns completed/refused metadata or `not-found`.
**Not-found is not evidence that the original has stopped.** The browser can retry
only the same in-memory command. It stores only command ID/action/target in tab
session storage; parameters, parent text, verification material and passwords
are never persisted there.

After interruption/reload the operator can choose **Cancel only if not committed**.
The same endpoint also accepts `cancelIfMissing:true`, action and target. A
transaction writes a minimal cancellation tombstone only if no receipt exists.
It conflicts with an in-flight original transaction; the original then sees the
tombstone and cannot apply. If the original already committed, the console shows
that result instead. Cancellation is distinct from successful execution.

An invitation secret is returned only with the first successful response. Neither
its command receipt nor general audit stores that secret. A recovered invitation
receipt says that issuance committed but cannot redisplay its code. If the
operator did not receive the code, they deliberately issue a new invitation;
the existing replacement authority invalidates the old code. No command, email
or paid operation is automatically repeated under a new identity.

The recovery dialog keeps the check result or error inside its live status.
Close or Escape returns keyboard focus to **Check pending command** so the
operator can reopen the same receipt. Cancel in the confirmation dialog returns
focus to the original action. The synthetic authenticated operator browser
fixture exercises a lost response, a failed receipt check and recovery under
the original command identity.

### Receipt bounds and the expiry fence

Receipts are bounded metadata, with a source default of 90 days. This is an
operational design default for release privacy review, not a statutory period or
proof of live retention execution. Versions include the UTC-month command epoch.
An expired original therefore retains an old version and cannot become executable
when its receipt/tombstone is removed, even if the target values are otherwise
unchanged. An uncommitted form spanning an epoch change requires fresh review.

`pruneOperatorCommands` scans at most 20 records, remembers its cursor and removes
only expired receipts from older epochs. Authenticated operator requests and the
existing authenticated maintenance route invoke this bounded cleanup.
Calendar-based removal while the console is unused still requires a deployed,
operating schedule and its coverage evidence; adding the source hook does not
activate that schedule. The general security audit has its own approved
access/retention policy.
Do not erase the active replay fence, reuse retired family identities, or weaken
epoch validation to bypass a stale form.

## Operational truth and redaction

`GET /manage/overview` reads server facts from the directory, monthly usage ledger,
request counters and optional copy-health metadata. It does not query child
workspaces to build a cross-family content or activity feed. The existing
`FamilyDirectory.inWorkspace` commit writes `metadata/operations`, containing only
job-state counts and observation time. Missing legacy projections are **unknown**.

The outcome denominator is **retained server jobs in observed family projections**,
with draft/queued/building/testing/ready/failed/cancelled shown separately. It is
not lifetime admissions, actual play, explicit Keep, return, or learning success.
The projection timestamp means a committed workspace update, not child activity.
Counts reconcile to the current retained source; aborted changes cannot advance
the projection. Local activity/Keep/return/learning metrics remain unavailable.

Usage shows the authoritative current UTC-month recorded amount, reservations,
limit and remaining admission capacity. The selected-family view retains its
13-month history and outstanding-work receipts. These are usage-accounting
amounts, not invoice-reconciled provider cost, customer credit or revenue.
**Billing not enabled** remains explicit. No payments or sales graph are invented.

The copy view accepts only the agreed `jems.artwork-health.v1` scalar-count schema:
observation time, covered profile count, snapshots, originals, bytes, pending
count, last verified copy and independent recovery receipt state. Absent/off
configuration is distinguished from unknown observations and actual zero.
No profile IDs, artwork hashes, names, file bytes or child content enter this
projection. A successful copy does not imply a proven independent restore.

`GET /manage/audit` exposes at most 50 recent indexed operator outcomes, including
failed reauthentication, and identifies its limited coverage. Legacy unordered
audit is retained separately. Each new outcome records the actor digest, action,
target, command ID, time and bounded result/error category. Parameters, invitation
codes, passwords, verification references, parent messages and child content do
not enter this read model. Service configuration is not displayed as live health;
provider availability, cleanup coverage, ingress, MFA and restoration need
separate measured evidence.

No browser analytics SDK, PostHog capture, autocapture, replay, screenshots,
console capture, IP enrichment or child-behavior queue is added. Ordinary logs
must continue excluding bodies, tokens, cookies, referrers and query strings.
Parent/subscription rights, consent, billing and learning achievement never depend
on an analytics service.

## Validation and remaining release work

`tests/beta-operator-readiness.test.ts` covers concurrent duplicate commands,
changed-ID reuse, invitation secrecy, stale versions, partial-write refusal,
transaction retries/read ordering, cancellation, replay after receipt expiry,
metadata redaction, missing coverage and HTTP authorization/origin boundaries.
Existing family access, privacy and parent-request tests continue using the real
command envelope through `tests/beta-fixture.ts`.

The existing `operatorBrowser` acceptance exercises the actual production entry
files in Chromium/WebKit, drops committed create/invitation replies, checks the
deliberate replacement flow, reviews an escaped parent-authored request, preserves
deletion-only controls and checks layout/network isolation. Its injected identity
does not establish live IAP, MFA or production readiness.

Before real families: qualify exact deployed identity/ingress, independently
review receipt/audit/request retention and scheduled cleanup, establish support
ownership and response targets, verify provider/guardian evidence and perform the
recovery/stop drills in [ACTIVATION.md](ACTIVATION.md). Public enrollment, expanded
roles, billing and optional product measurement remain separately scoped releases.
