# Learning integration contracts

## Ownership

The [workspace standard](../learning/LEARNING_WORKSPACE_STANDARD.md) covers shared presentation, profile bands, model selection and the distinction between access and instructional help.

The host owns learner records, grade eligibility, item selection, exact evaluation, evidence, persistence, question budget, and allowed presentation modes. Games own their ordinary mechanics and run outcome. A new game must integrate with the shared host; it must not implement a parallel learner score or remove math in response to a child prompt.

```mermaid
flowchart TD
  P["Child profile and history"] --> E["Learning engine"]
  C["Curriculum and exact checker"] --> E
  G["Game checkpoint"] --> H["Trusted learning host"]
  E --> H
  H --> A["Question or answer construction"]
  A --> E
  H --> G
```

## Core service

The separate [lifetime rewards layer](../rewards/README.md) can stage a typed engagement receipt for a live, completed host activity immediately before its successful source save. It gives the same 2 gems for independent and supported/corrected completion. It does not change selection, assistance evidence, grade boundaries or learning reports. Shown, unanswered and wrong-only activities do not qualify; old attempt history is not backfilled. Durable pending facts are projected into the scoped reward ledger, then acknowledged; generated games cannot choose the grant.

`src/learning/types.ts` is the canonical contract. `engine.ts` exports the deterministic functions used by the host and tests:

- `ensureLearning(profile, now)` validates/migrates supported state without discarding an unsupported record.
- `selectItem(profile, context)` returns a grade-eligible item with a purpose and actual representation. An injected clock/random source makes scenarios repeatable.
- `beginAttempt(profile, item, context)` establishes one attempt and preserves interrupted prior work.
- `submitAnswer(profile, attemptId, raw, now)` records every valid submission immediately and finishes a correct result. Its result distinguishes malformed input from an incorrect mathematical response.
- `useHint(profile, attemptId, level, now)` records support before any subsequent response.
- `finishAttempt(profile, attemptId, outcome, now)` is idempotent. Unanswered interruptions are not fabricated errors.
- `report(profile, now)` provides explicit evidence states and observations; `validateLearning(value)` protects persisted/imported data.

All mutations must be followed by persistence. The browser adapter wraps these calls with `FG.store.save()`. The activity host also saves immediately after item creation, each response, each help event, and completion/interruption; save failures are shown in the activity.

A `LearningContext` carries `sessionId`, `gameId`, `versionId`, `projectId`, and mode. It contains no game-derived estimate of intelligence or mathematical correctness. Profile ownership is captured when the activity begins; stale callbacks cannot write into another child's active UI.

## Profile settings compatibility

`grade` and `intensity` remain the authoritative fields in the existing v1 profile. An optional boolean `learningSetupComplete` records an explicit successful setup save; older saved profiles without it display a reminder in parent learning settings while retaining their valid grade/difficulty. It is additive metadata: the previous v1 reader accepts extra profile fields. No learning history version, profile ID, child age, project or game version is rewritten. Missing or malformed grades passed to the shared engine return Grade 1 rather than using age or coercing arbitrary values. Invalid grades in persisted family data still follow the existing preserved-data recovery path.

The shared `profileGrade` function is used by both Math and English selection and attempt admission. The existing profile store rejects unsupported grade/difficulty edits before mutating the current profile and rolls back a failed save. Successful edits emit `factory-learning-settings` so the parent form reflects the saved level. `src/learning/profile-setup.ts` refreshes that parent summary and routes its retained open API through guarded parent entry. It does not inject a second editor into the child profile menu. Parent Mode, current owner and active-learning boundaries remain authoritative.

## Activity contract

`mountMathActivity(target, options)` returns `{item, attemptId, dispose}`. Options supply the profile/context, optional explicit item, mode, save callback, completion callback, and optional legacy IDs/challenge behavior.

The mathematical attempt is shared between written and construction views. A constructed quantity/fraction records a visual representation. A correct first response without requested help can be independently solved visual work; it does not prove symbolic fluency. A hint or correction marks assistance. A worked example can return the child to play with outcome `shown`.

The equation-first default includes Grade 1 make-ten and missing-addend items whose authored question supplies the starting quantity and total. Their redundant ten-frame/number-line support stays under Math tools. Disclosing the model marks visual representation on the same attempt and does not manufacture a hint, answer or credit. Unknown visual task families and essential givens retain their normal presentation. The shared Help disclosure contains the existing hint and worked-example actions; merely opening the menu is not a learning interaction.

The completion callback occurs once, after short answer feedback or explicit supported continuation. Disposal cancels that callback and closes open work as interrupted. The host must call disposal when changing games, versions, profiles, or pages. The host should keep navigation available so a child can leave; abandonment is evidence about an unfinished opportunity, not proof of inability.

## Native game contract

`GameInstance` optionally supplies:

```ts
isPlaying(): boolean;
pause(): boolean; // true only after the game reaches a safe frozen state
resume(): void;
```

The original construction, Splash, and Dragon adapters implement it. Games without that capability still use completed-round checkpoints; the host does not invent a safe mid-round pause. In the lifecycle, pause sets the game mount inert and excludes the interval from play duration. Resume is idempotent and cannot revive a disposed instance. Held keys/taps must be cleared by the game where relevant. UI outside the game mount remains usable.

The shell counts visible active play, checks the shared budget, and requests pause at the configured 90-second checkpoint. If pause returns false, it waits for another safe opportunity. After the learning activity, it resumes the same game state. At a round boundary, ordinary next/retry actions remain in control of the existing game lifecycle.

Historical remixes that use the older simplified rule adapters have completed-round checkpoints. They do not claim a mid-round pause capability until that adapter implements one.

## Generated-preview protocol

The trusted preview renderer encloses validated generated code in the existing isolated worker. The parent document never evaluates generated module source. Existing CSP, output bounds, restricted draw commands, worker limits, and authentication remain in force.

Renderer → parent:

```ts
{
  type: 'factory-preview',
  channel: string,
  artifactId: string,
  event: 'ready' | 'round-complete' | 'math-checkpoint',
  roundId: number,
  // round-complete only:
  won?: boolean,
  score?: number,
  // math-checkpoint only:
  checkpointId?: number
}
```

Parent → renderer:

```ts
{
  type: 'factory-learning',
  channel: string,
  artifactId: string,
  action: 'connect' | 'pause' | 'resume'
}
```

The bridge validates exact `event.source === frame.contentWindow`, channel, artifact, active child, event type, integer bounds, and duplicate event identity. A fresh frame instance contributes a nonce to the host checkpoint key. Reloaded/replayed rounds therefore remain separate opportunities while duplicate messages from one round do not add credit.

`connect` negotiates the host lifecycle without exposing any profile or item. Isolated renderer smoke tests can still exercise a standalone preview. In the actual app, the bridge connects on frame load and renderer ready, and requires incrementing round IDs for learning events. A stale renderer without the required protocol is paused with an update message instead of silently becoming a math-free preview. Frontend and trusted renderer changes must therefore be deployed together after review.

While connected, a round result locks replay until the host handles the eligible learning opportunity. The host may immediately resume if the shared question budget is exhausted. During a mid-game math checkpoint the worker stops stepping; the watchdog does not report a false hung-worker error while deliberately paused. Inputs are cleared; resuming resets the watchdog's time origin. The wrapper also avoids simulation progress in a hidden document.

Only the trusted host can decide whether a learning opportunity is eligible and whether its answer is correct. Generated worker output cannot report `math-complete`, supply an answer, award learning credit, remove a checkpoint, or modify the child's selected grade.

The bridge and game must be disposed on navigation/profile change. A remote result callback is deferred until learning completes, so the game-design reflection does not obscure the question.

## Adding a skill or game

For a new skill: add one canonical skill with bounded grade/standards/prerequisites; implement exact parameterized items, actual representation, three graduated hints and worked explanation; extend the independent answer oracle and source-aligned coverage catalog. A standards label alone is not a complete implementation.

For a new game: choose a stable project key, pass version/session provenance, wire completed-round checkpoints, implement real safe pause if mid-play learning is desired, and dispose cleanly. Math-mode preferences may be stored per game; evidence remains per child. Forking a game may copy its mode preference but must never clone or reset the child's learning history.

For a bespoke in-world mathematical action: submit the same `MathItem`/attempt through the shared engine, record the actual visual/choice representation, expose equivalent hints and supported continuation, and prevent the game's speed or motor-control result from being graded as mathematical knowledge. Use a new adapter rather than a second mastery model.

The grade scope comes from the shared six-value profile table. Admission and response handling recheck the active ceiling, including stale saved items. Existing Grades 1–4 profiles keep their original learning progression.

### Shared learning workspace

The Math controller mounts the shared presentation in `src/learning/workspace/shell.ts`. The child's profile grade sets the presentation band, while the selected item keeps its own grade and assessment contract. The host supplies the optional exit action and trusted game ID. A local allowlist selects counter artwork. The Pal host supplies only an owned portrait for the active owner and form. Feedback and hints can change its expression.

The number pad edits the ordinary answer field and starts collapsed, retaining native number entry until opened. Finishing uses the existing checked submission. Blank scratch paper supports touch, pen, mouse, keyboard, undo and redo within one open activity. Paper and number-pad interactions create no assessment or storage events. Interrupting or completing the activity disposes its controls.

The host selects a manipulative by skill, givens, response kind and original representation. An answer model serializes the child's construction into the existing checker. An exploration model keeps the original question and answer controls. An authored visual checkpoint may offer its matching model. Symbolic checkpoints retain symbolic entry and can open a scaffold through the recorded hint pathway. Hints, wrong answers and worked examples still follow the attempt's existing evidence rules.

The workspace includes editable frames, integer and fractional number lines, place-value exchanges, fraction bars and circles, arrays, coin groups, rulers, clocks, chart marks and shape/angle exploration. Switches between typing and building use the same attempt. Numeric model defaults require the child to make an edit or deliberately select zero before submitting. All six grades and deterministic generated responses are exercised by the learning suites.

Ordinary written entry is the default. Optional models mount on first opening **Math tools** and keep their edits while collapsed. Explicit text-complete arithmetic skill/operation pairs also put redundant static pictures inside that disclosure and begin with the actual symbolic or story form, including authored-visual checkpoints. Essential counting/fraction stimuli, clocks, charts, shape inspection and early tasks retain their givens immediately. The engine's `useVisualModel` records a newly disclosed picture or model on the existing open attempt, preserving item/fact identity and all prior responses. Unopened tools do not imply visual work, and closing a model does not erase its use. Optional Practice may choose either subject and may leave unanswered; this does not change the saved game subject or the compulsory checkpoint budget. [Owner decision](../decisions/2026-12-01-practice-choice-and-minimal-tools.md).
