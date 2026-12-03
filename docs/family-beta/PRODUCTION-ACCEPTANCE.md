# Family production acceptance

These are release requirements, not a claim that tests or live acceptance have passed. Record exact source/artifact, environment, observation and evidence scope per case. The implementation and source receipt will identify automated coverage separately from operational gates.


| ID | Journey or failure | Required result |
| --- | --- | --- |
| D01 | Root/www entry | Correct brand, HTTPS, canonical navigation and no protected family content |
| D02 | Wrong host or direct service URL | Denied according to the reviewed host/ingress policy |
| D03 | Domain migration interrupted | Source remains recoverable; counts/hashes and owner mapping reconcile on resume |
| D04 | Old tab writes after cutover | One accepted authority; no silent divergent artwork history |
| A01 | Long drawing without Keep | Kill/reopen on actual supported tablets; recover protected draft without rewarding or keeping it |
| A02 | Interrupted Keep | Resume exactly once with exact bytes/IDs and earlier versions intact |
| A03 | Offline two-child drawing | Reopen and later copy without duplication, wrong owner or lost ancestry |
| A04 | Full local/cloud capacity | Honest failure, preserved originals/open work, safe export and retry |
| A05 | Tablet lost or browser cleared | Restore originals/sources from an acknowledged complete family copy or independently verified recovery point; a local-only acknowledgement cannot survive device loss. Exact picture survives renderer mismatch and editing waits for compatible replay. |
| A06 | Concurrent two-device edits | Both versions survive; clock skew cannot silently discard one |
| A07 | Imported file disguised as backup/native art | Denied unless the explicit bounded format/admission contract allows it |
| A08 | Damaged payload or missing reference | Reject damaged payloads or broken references without false success. Additive repair of verified missing originals preserves newer work; conflicting existing immutable originals require explicit review/new-copy recovery. |
| A09 | Archive, deliberate draft removal, and erasure followed by recovery | Archived kept pictures remain exactly recoverable with family copies off. Confirmed Discard removes the unfinished checkpoint and records a tombstone; no Undo/Trash promise. Restore applies the freshest available removal authority, verified whole-family erasure prevents resurrection, and independent recovery stays quarantined until current exclusions and target deletion authority reconcile. No zero-RPO claim for decisions after the last verified checkpoint. |
| A10 | Original pixels in captures/diagnostics | No original or derived private pixels enter model or analytics requests |
| F01 | New invite through first activity | Correct adult/family, understandable pending steps and separate permission decisions |
| F02 | Expired/replaced/reused invite | Useful recovery without duplicate family or unauthorized entry |
| F03 | Sibling switch during job/copy | Result, cost and saved work remain with initiating owner |
| F04 | Parent privilege expires | Protected changes require the appropriate renewed authority |
| F05 | Pre-K build near supervision expiry | Clear warning/renewal/cancel, settled cost and recoverable work |
| F06 | Return after sleep or uncertain request | Status lookup/recovery precedes new paid submission |
| F07 | Decline or stop copies/AI | No denied artwork upload; local drawing/export remains usable; late responses do not reinstate authority |
| F08 | Lost login contact/device | Verified support/recovery route works without exposing child data |
| F09 | One-child removal | Intake and review preserve the selected child and immutable request scope. Child-only fulfillment remains a separately verified manual process covering local/queued/offline copies, independent removal/exclusion records, shared dependencies and sibling preservation; no automatic child-only eraser is claimed. |
| F10 | About/help from entry and Parent Center | Same approved story, appropriate return, accessible controls and no live AI dependency |
| F11 | Suspended family requests export | Verified guardian receives only their approved scoped archive without renewed processing consent; operator cannot browse it |
| F12 | Approved erasure during outstanding work | Restricted executor uses the exact current approved case; operation barriers prevent late recreation and sibling loss |
| O01 | Invite/send/resend repeated | One intended operation; correct recipient/channel and auditable outcome |
| O02 | Actual TEST operator boundary | Enforced MFA/reauth; revoked identities, forged/stale/wrong-audience assertions, direct backend and unauthorized role endpoint calls fail |
| O03 | Usage/cost event duplicated or delayed | Reconciled committed totals; freshness and pending reservations visible |
| O04 | Analytics forbidden-field canary | Child content, artwork and codes cannot reach analytics/logs |
| O05 | Billing not configured | Honest unavailable state; no fabricated sales graph or payment access |
| O06 | Lost-work incident while owner unavailable | Named backup responds with bounded access and verified recovery |
| R01 | Independent artwork recovery and service recovery scope | In a clean isolated environment with source storage inaccessible, recover exact artwork hashes, reference closure and current erasure exclusions within measured targets. The new independent point contains artwork only; the existing complete recovery format and all other service domains require their own recovery evidence before a service-wide claim. |
| R02 | Compatible rollback after new writes | Older reader behavior proven; no destructive schema rollback |
| U01 | Assistive technology and input alternatives | Core parent/child tasks work with keyboard, status announcements, readable controls and non-drag alternatives |
| U02 | Observed family trial | Parents explain permissions/saving/help; children complete intended tasks with recorded appropriate assistance |

For R01 on persistent DEV, the private-family serving and device readback establishes which gateway and preview revisions are serving and whether two current guardian sessions belong to distinct enrolled devices. Keep the readback with the drill setup. To close R01, the attended observer must also bind the source point and consent to the actual destination restore, then reopen the references and verify the original bytes and current erasure exclusions there while the source is inaccessible. [Private-family recovery readback](../../infra/nonproduction/family-beta/DEV.md#read-back-the-private-family-serving-and-device-prerequisites)

Use synthetic adversarial and recovery fixtures for automated checks, then actual iPad/Safari, Android tablet and desktop acceptance for the supported release. Synthetic identity injection does not prove deployed IAP or MFA policy. Core parent entry and recovery should support accessible authentication and password-manager/paste behavior as applicable. Record time to first playable activity separately from time to first generated game. Record counts and assistance rather than presenting a tiny cohort as statistically validated usability or learning benefit.
