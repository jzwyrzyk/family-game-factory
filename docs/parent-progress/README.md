# Parent progress

**Feature contract — November 19, 2026.** The parent-area source is merged in
[PR65](https://github.com/jzwyrzyk/family-game-factory/pull/65) as `864bee8f9427bce4a8dc0e7df5495e576fd3bcdc`.
The [merge receipt](../../DELIVERY-STATE.md#pr65-parent-reporting--merged) owns release
evidence; source integration does not establish deployment or validated learning outcomes.
The [research and comparison record](RESEARCH.md) explains the design choices;
the [implementation ledger](IMPLEMENTATION.md) records verification and limitations.
The merge preserves prior main `7fa7ff252e277bd9610a11afeca8bf8f1ae13715`
with approved brand library v1.2 and PR57's cosmetic maker journey. Maker levels
remain separate from the learning evidence described here.

When browser history restores the parent screen, the gate waits for the family connection mode to resolve. A disconnected workshop offers the local-device confirmation. A connected family requires its current parent grant. Reports and backup controls stay closed until the applicable check succeeds.

## Purpose and boundaries

Help a parent answer: **What has my child tried? What did they demonstrate? What
help was involved? What would be useful next?** Use concrete examples before broad
conclusions. Keep Math, Language Arts, Computational Thinking, and Problem Solving
separate; their observations are not interchangeable units of a total score.

The implemented [report UI](../../src/parent/ui.ts) remains a read-only reporting layer over existing profile-owned learning and creation records. It adds no assessment engine, LLM grading, account synchronization or school connection. The [Parent Center](../family-beta/PARENT-EXPERIENCE.md) now contains these reports in **Learning & play** and gates viewing, summary download and settings with the current parent-access controller. Remote family access rechecks the real device-bound grant; local confirmation is explicitly a device view, not guardian verification. Existing settings retain their own persistence paths. Closing Parent Mode clears report snapshots and prevents late reads from repopulating them.

## Parent journey

| Section | What it answers | Reporting boundary |
| --- | --- | --- |
| Overview | Recent work, a useful next step, and the four learning areas | Counts describe retained activity; rewards and time played do not establish learning. |
| Skills & progress | Skills seen, support needs, current evidence states, and due reviews | Existing Math/Language states remain authoritative; activity charts are not gain scores. |
| Evidence journal | What task was offered, what happened, what help was recorded, and when | Keep responses, forms, outcomes, and source identity together; no invented examples. |
| School connections | How Jems relates to familiar products and educational frameworks | Related content is not complete curriculum coverage, grade placement, or score equivalence. |
| Learning settings | Existing child learning preferences, reading and companion choices | Reuse current controls; changing a filter does not change the child's learning plan. Family privacy and backup controls are in Privacy & data. |

Skills initially foreground observed work when the selected period contains evidence, with the full catalog available through All skills. Empty histories start with the catalog. Entering a domain makes the same choice for that domain; ordinary refreshes preserve the parent's chosen filter. On narrow screens, learner and period selectors each have a full-width row.

The active profile owns every view. Switching profiles must clear old content and
invalidate stale actions before another profile's evidence appears. Empty and
unavailable states explain what has not been recorded without calling it weakness.
An absent optional provider displays **Not connected**; a failed or malformed
read displays **Records unavailable**, with a recovery notice. Failed sources
contribute no results. Other readable areas remain available, and reporting does
not overwrite the saved data that could not be read.

## Sources of evidence

| Domain | Existing source | Allowed interpretation |
| --- | --- | --- |
| Math | [Learning engine](../../src/learning/engine.ts), [insights](../../src/learning/insights.ts), retained attempts | First response, independent/supported completion, form, hint/retry history, due review, and existing evidence state. |
| Language Arts | [Language engine](../../src/language/engine.ts), retained attempts | Language-skill observations with reading support, objective responses, and open expression kept distinct. |
| Computational Thinking | [Creation workspace](../../src/creation/storage.ts), [authored challenges](../../src/creation/challenges.ts) | Whether a particular saved scene/version matched a stated behavior, with recorded hint use. |
| Problem Solving | Validated host adapter for the Problem Solving observation ledger | Only that feature's reviewed observations; absence remains unavailable, never a fabricated score. |

The [snapshot adapter](../../src/parent/snapshot.ts) normalizes a copy, so opening
the report does not initialize or save learner state. The
[parent model](../../src/parent/model.ts) assembles snapshots after owner
filtering. Math/Language report snapshots and retained attempts must identify the
same selected owner. Creation joins only that owner's projects and revisions. Reports load only when Parent is shown, capture the selected source and discard late results after a profile or filter change. When scenes are explicitly prepared, the asynchronous scene adapter supplies the authoritative snapshot; a failed prepared read is unavailable rather than falling back to stale legacy history. The existing My Powers panel reads only five recent indexed scene checks.
Repeated checks of the same scene/version/goal remain inspectable in history but
are collapsed for overview counts; repeated clicks do not become new examples.

### Problem Solving integration

The shared source in this integration is `FG.problemSolvingEvidence.list()`. The
adapter uses the canonical schema validator and filters to the selected owner.
An absent provider remains **Not connected**; failed reads or malformed data
remain **Records unavailable**. Reading the report creates no parallel ledger and
never repairs or overwrites damaged source data.

Schema-v1 episodes retain authorship, support, elicitation, task version and
exposure. Only authored practice may supply structured observations. The first
relevant response for each skill in a completed episode supplies the descriptive
result; context-only, interrupted, technical-invalid and unobserved work produces
no skill result. Overview and the journal distinguish retained source context
from task-decision observations, including when only context is available.
Ordinary game completion and scene passes do not substitute for useful-test,
interpretation or revision evidence. The report is part of the existing parent
dashboard; its Learning settings tab retains observation clearing, while coordinated family backups live in Privacy & data. My Powers keeps the separate child-facing observation view.

## Evidence language

- **Not enough evidence / still discovering:** an observation limit, not a deficit.
- **Practising with support:** support or correction was recorded; preserve what kind.
- **Observed independently in practice:** the existing Math/Language engine's bounded rule,
  not a guarantee that no unrecorded outside help occurred.
- **Observed again after a break:** only the existing engine's qualifying delayed evidence;
  two sessions or a long play session do not create this state.
- **Scene matched:** a particular saved version passed the authored scene check.
  “No hint recorded” is not “unaided”: starter, copied, adult, or AI help may exist.
- **Applied in another scenario:** a future claim requiring linked, reviewed
  evidence of meaningful context change; this dashboard does not infer it from
  different game names, new artwork, or a standard tag.

The [Math contract](../adaptive-math/README.md) and [Language contract](../adaptive-language/README.md)
define their current thresholds. They are product rules, not standardized
assessment cut scores. Preserve first and final responses separately. Open writing,
shown solutions, skipped/interrupted activities, and missing responses must not
silently become wrong answers. Keep read-aloud visible rather than describing all
support as a hint; its meaning depends on the skill being observed.
The **With recorded support** filter includes hints, retries, worked examples,
and read-aloud even when the activity was not completed. This does not award a
completion. Unknown Problem Solving support/authorship has its own filter and
is not silently classified as either recorded help or independent performance.

## Date ranges, history, and charts

The 7-, 30-, 90-day and all-retained filters operate on **retained dated records**,
using the browser's local calendar days and including today.
They cannot recover older attempt details removed by existing bounded history.
Math/Language skill states and cumulative presentation counts come from their
existing aggregate reports and may include older practice outside the filter.
Label that distinction beside the view; do not make a cumulative state look like
something earned entirely during the selected week.

Counts and charts show recorded practice, independent completions, and supported
work. If an accuracy fraction is shown, its numerator and denominator must be
explicit and exclude missing responses. Adaptive task mix, difficulty, form, and
help can change; aggregate accuracy changes are not evidence of learning gains.
The implemented side-by-side examples pair the newest qualifying result with an
earlier retained example on another date, matching skill, practice tier, and form.
They expose differing help conditions and do not select only improving results.
These are not equated test forms. The first release does not reconstruct
historical skill states or fit growth curves.

## Opportunities and local teacher summary

Next steps draw from due reviews and actual support/unfinished-work observations,
with the underlying evidence accessible. Offer a short practice action and a
parent conversation prompt. No-data states suggest an opportunity to observe,
not remediation. The parent can export a local teacher-conversation summary of
the selected profile and date range, including up to 12 recent evidence examples,
next-step prompts, source references, and scope notes. The implemented export is
a user-initiated `.txt` download, not a PDF/print feature; it sends nothing to a teacher or service.
It is not a complete backup or official school report. Existing backup controls
remain the recovery path for family data.

## Acceptance and follow-up

The focused [model suite](../../tests/parent-dashboard.test.ts) passed **16/16**
tests on this integration working tree on November 19, 2026. It covers response/help timing,
completion semantics, calendar filters, owner isolation, repeated scene checks,
missing and legacy evidence, optional Problem Solving provenance, recommendation
traceability, comparable-example selection, unfinished support filtering, and
the distinction between source absence and read failure. This is deterministic fixture
evidence, not an assessment-validation study or final-head release receipt.

Verify owner isolation, profile-switch clearing, retained-window versus cumulative
labels, hint-before-answer/retry/read-aloud handling, incomplete outcomes, repeated
scene-check collapse, optional-adapter absence/failure, and escaped evidence/export
content. Inspect desktop and narrow layouts, keyboard navigation, empty states,
and preserved settings. Record executed tests and their scope in delivery evidence;
this contract alone does not assert a passing run or observed parent usability.

Later work requires explicit evidence: educator review of mappings, comparable
baseline/follow-up forms, meaningful transfer probes, actual parent comprehension
testing, and research on educational benefit. Account sync, authenticated remote
parent access, automatic digests, school imports, and normed score linking are
separate capabilities, not implied by this dashboard.

Early grade labels follow the shared grade table. Historical math and language skills with recorded evidence remain reportable after the parent lowers a ceiling.

Early listening, vocabulary, phonological awareness and printed-word recognition have different skill IDs. A completed instruction recording is a presentation accommodation. Explicit grown-up reading records a supported completion. The dashboard exposes the declared support in the retained activity, excludes it from first-unaided responses, and keeps interrupted work separate from wrong answers. No automatic inference about adult presence is made.

Shared host presentation now consumes the [central design-system foundations](../design-system/README.md). Existing feature controllers, ownership, saves, original artwork, assessment and rewards remain authoritative; the [migration inventory](../design-system/INVENTORY.md) distinguishes adopted components from pending template work.
