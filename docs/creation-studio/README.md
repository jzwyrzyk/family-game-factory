# Creation Studio: make scenes and rebuild behavior

## Illustrated worlds and your own backgrounds

New free scenes, Pal playgrounds and rebuild stages use bundled illustrations from Mind Your Jems!, Gem Factory and the maker journey. Scene settings offers Waterfall islands, Gem Factory and Garden terrace. The existing classic worlds are still selectable. A saved scene without a world pin keeps its original background.

**Scene settings → Use my artwork** opens the active profile’s image collection. Children can choose any original or edited picture without first categorizing it. A private background starts with **Show whole picture**. **Fill the stage** centers and crops the visible area while preserving aspect ratio. Undo restores the previous choice. In **More tools**, **Picture layer** moves a character or thing in front of or behind the other actors. Their programs follow their stable actor IDs. The stage draws scenery behind them, and recording uses the same canvas. Scenery has no program, hit target, movement or collision behavior.

A scene revision retains an optional `world` with an exact `assetId` and `framing` choice. The bundled catalogue uses a content-specific ID. A new illustration version needs a new ID and path while the old file remains available. Private worlds use the same owner/hash-checked `art:image` references as actors. Scene-art transfers, complete backups, usage checks, and recovery remapping traverse both slots. The local scene editor can keep private worlds. Generated companion validation rejects them.

The clean local build at `d30a36564dbcc736564ac163a1c99f18d8357964` passed 87 Creation tests and 29 art tests. The Chromium world journey selected bundled and synthetic private backgrounds, exercised fit/undo, changed a character’s layer while preserving its program, kept and reopened the scene, rejected an incomplete portable bundle, and imported an exact-image copy. No browser POST was observed. The screenshots show a 1366 × 900 desktop and a 390 × 844 phone viewport. Hosted qualification and physical-device acceptance are separate. [Illustrated stage](evidence/connected-worlds/creation-waterfall-islands.png) · [Phone stage](evidence/connected-worlds/creation-waterfall-phone.png) · [Fixture drawing used as a world](evidence/connected-worlds/creation-pencil-hills.png)

## Creative Studio entrances — November 25, 2026

The landing page follows My Art: **Make it. Make it move.**, a [scene-and-code illustration](../brand/README.md#creative-studio), three action cards and My scenes. **Make a scene** reveals existing worlds and optional characters/Pals/art; **Rebuild a scene** opens existing deterministic challenges; **Try an experiment** opens authored reasoning practice and returns here. Scene files belong beside saved scenes. A first visit offers a skippable arrow-and-Play introduction using the real interpreter and a quiet, matching backdrop. The live dragon and gem remain visible while the child tries their code. The exercise makes no project or evidence write. **Read this to me** plays the introduction's instructions or its completed attempt feedback, including on devices without a voice. `studio-intro` lives in existing owner-scoped guidance. First steps, More tools, checks, hints, Keep, draft recovery and program semantics are unchanged. See the [modernization decision](../decisions/2026-11-25-child-experience-modernization.md). Earlier placement descriptions below are historical where they differ.

The same approved scene-and-code art identifies the open **Anything you imagine**
starter and the coding/experiment links in Practice. Specific dragon, buckets and
robot starter covers remain tied to their own scene content. The gem-gate
experiment uses the approved gem chest instead of the retired generic workbench;
its predictions, tests and rendered gate continue to describe the authored task.

**Status:** merged in [PR62](https://github.com/jzwyrzyk/family-game-factory/pull/62) as [`c4ce21be410e7fccb16922c4711f4c4172edbc7e`](https://github.com/jzwyrzyk/family-game-factory/commit/c4ce21be410e7fccb16922c4711f4c4172edbc7e), November 19, 2026. This document describes source behavior and its acceptance contract; the merge does not establish deployment, real-device acceptance, or educational efficacy.

**Decision:** [ADR0007 — One creation experience with free scenes and rebuild practice](../decisions/0007-creation-and-rebuild-practice.md). The owner expanded the earlier discussion into an explicit development request during the November 18–19, 2026 session: keep one Jems experience, reuse the child's game characters and ideas, offer editable scenes/actions, and provide a separate practice entrance where children rebuild demonstrated behavior.

**Art Studio support:** merged [PR23](https://github.com/jzwyrzyk/family-game-factory/pull/23) adds private original drawings and exact saved cutout versions to local scenes. The section below describes that source behavior; the [acceptance record](ACCEPTANCE.md) and [delivery state](../../DELIVERY-STATE.md) retain its development checks and subsequent merge receipt separately from the earlier PR62 merge. First-creation guidance is now combined with this merged source; delivery evidence distinguishes that integration's local and hosted checks from the earlier receipts.

**First-learner UI candidate:** the owner's [November 22 refinement](../decisions/2026-11-22-first-learner-coding.md) introduced **First steps** and optional fuller controls. The November 25 workspace correction updates their layout. It is stacked on PR125 source `1340d041145ffba4322ccb8262188b7cf2c7b6c4`, preserving shared reading, profile and play-view behavior. This candidate is separate from the historical merges above; current verification and release status belongs in the [acceptance record](ACCEPTANCE.md) and delivery state.

## Product purpose and boundaries

The child can create a moving scene, give characters dialogue, and make an interaction respond to taps or messages. **Make your own** and **Rebuild a scene** use the same project language, editor, renderer, and interpreter. Practice therefore teaches actions that remain useful when the child returns to their own creation.

The scene is an owned, recoverable project. A checked challenge is an observation about a particular scene under specified inputs. It is not a general computational-thinking score, critical-thinking score, grade placement, or independent assessment. The [child-owned coaching standard](../design-coach/GOLD_STANDARD.md) still governs meaningful choice, optional reflection, and the difference between an AI suggestion and the child's original idea.

Checks run when the child chooses **Check my scene**. Stored attempts contain the project/revision/challenge identity, pass result, hint use and timestamp; detailed subchecks and runtime traces provide immediate feedback but are not stored as a learner model. Editing, playing and ordinary conversation do not automatically create challenge-assessment records. The five challenges are selected by the child; there is no adaptive computational-thinking scheduler or combined Math/English/Creation problem-solving estimate. The parent and My Powers panels show recent specific checks, not a general ability score.

The separate [formative problem-solving feature](../problem-solving/README.md) observes newly saved checks through trusted-host adapters and can retain short check context in its own owner-scoped ledger. This does not change the original Creation attempt schema or promote scene success, absent hints or block provenance into an APS competence result. The new feature's authored reasoning practice supplies its own structured opportunities; the five Creation challenges remain child-selected, finite behavior checks.

The first source adapters cover the existing Dragon, Buckets, and Robot games. They create a **new editable scene pinned to the selected source game revision**. Dragon artwork comes from the bundled original images; bucket and robot actors use reviewed local vector representations of those games' characters. Selected known source settings inform initial scene behavior. This adapter does not import combat, physics, every game rule, arbitrary generated JavaScript, or a complete original game engine. Returning to the source game preserves it; editing the scene does not silently rewrite it. Other native games, including Gem Factory, retain their own play experience and do not acquire an adapter merely by appearing in the game shelf. An unsupported Animate & code action reports its limitation in the visible Studio; the separate free-creation entrance remains available.

## Source map

| File | Responsibility |
| --- | --- |
| [model.ts](../../src/creation/model.ts) | Versioned scene schema, block types, references, provenance, and strict structural validation |
| [engine.ts](../../src/creation/engine.ts) | Deterministic data interpreter, actor state, inputs, timing, execution budgets, and trace |
| [projects.ts](../../src/creation/projects.ts) | Trusted asset catalogue, strict opaque private-art reference format, starter scenes, source-revision adapters, and bundled-only generated-manifest import boundary |
| [stage.ts](../../src/creation/stage.ts) | Canvas rendering and pointer hit testing for bundled artwork and owner-checked private pixels; explicit unavailable-art placeholders |
| [private-art.ts](../../src/creation/private-art.ts) | Owner/hash-checked image and saved-cutout resolution, bounded view cache, and portable scene-with-art export/import |
| [ui.ts](../../src/creation/ui.ts) | Free creation and challenge entrances, First steps and fuller controls, actor/script/block editing, fitted playback, readable scene output, local history, learning-host integration, and supported video capture |
| [storage.ts](../../src/creation/storage.ts) | Owner-scoped projects, immutable revisions, kept pointer, draft recovery, copies, and local practice attempts |
| [progress.ts](../../src/creation/progress.ts) | Current-profile recent checks in My Powers and Parent Controls, with support history and checked-version identity |
| [challenges.ts](../../src/creation/challenges.ts) | Public practice targets, separate starter scenes, declared test inputs, and behavioral checks |

These are trusted application modules. They do not give generated code authority over parent-selected learning, profile ownership, remote credentials, the worker, or private previews. The [current architecture](../../ARCHITECTURE-CURRENT.md) retains those existing boundaries.

## The editable project

`jems.creation.v1` stores a title, stage dimensions/background, characters, programs, numeric variables, and optional source provenance. A character has a stable ID, name, asset reference, initial position, size, and visibility. Each program belongs to a character and begins on **Play**, a **tap on that character**, or a **named signal**.

Blocks contain data rather than executable source:

| Family | Supported behavior |
| --- | --- |
| Movement | Move to an x/y destination or by a relative distance; jump with a visible arc; dance with a rotation animation |
| Story | Say text in a speech bubble, wait, show, or hide |
| Control | Repeat a bounded group; choose an if/otherwise branch |
| State | Set or change a declared numeric variable |
| Events | Send a named signal to matching handlers |
| Conditions | Compare a variable, compare the current character's x/y position, or test contact with another visible character |

There is one matching handler per character/trigger combination. Actors may reuse the same asset ID without sharing position or program state. Block IDs are unique throughout a project, so an execution trace can identify the block the editor highlights.

Validation rejects unknown fields, missing actor or variable references, duplicate IDs, ambiguous absolute/relative moves, nonfinite values, unsupported triggers/actions, excessive nesting, and oversized programs. Local scenes accept the bundled catalogue or the strict opaque private-art references described below. A separate trusted resolver checks actual ownership, source bytes and version hashes before showing private pixels. The generated-manifest entry point remains bundled-only. Saved scenes cannot introduce source code, a remote asset URL, a signed capability, or an arbitrary HTML payload.

Provenance can retain `sourceKind`, `sourceProjectId`, `sourceRevisionId`, `sourceSessionId`, and `sourceGameId`, with the project's creation origin. Blocks can record `child`, `starter`, or `assisted` origin. This is transparent local history, not independently authenticated authorship. Importing a file or adopting a helper's content must not turn it into evidence of unaided child performance.

## Your art in moving scenes

**My Art → selected picture → Use in Creative Studio** creates a new editable scene with the selected original drawing or saved cutout design. Immediately after Save, this action is under **More choices**; saving the drawing is complete without starting a scene. The [tablet drawing contract](../drawings/TABLET_DRAWING.md) defines that simplified entry and optional moving-parts editor. The visible starter hop and tap-to-hop blocks are marked as starter actions. The child can change them, add dialogue, create rules, keep an edition, and record the resulting canvas video through the existing controls. **Characters & things → Add → My art** adds artwork to an existing scene; the same saved art version can appear in multiple scenes. **Art Studio** links appear in the picker, the scene's source row, and the scene shelf.

Adding private artwork to a game-derived scene preserves both source relationships. The source row shows the exact-art-version label and **Art Studio** action alongside **Back to my game**. Scene changes remain in the scene, and the return action opens its original game without rewriting that game's saved source.

The asset reference is `art:image:<drawingId>:<sourceSha256>` for an original or `art:rig:<rigId>:<assemblySha256>` for a saved cutout. This exact namespace supports source IDs up to 100 characters, matching identity-preserving art restoration; ordinary project, actor, block and variable IDs retain their existing 160-character limit. The latter reference hashes the validated assembly, including its original drawing identity and fingerprint. Saving another drawing design does not update existing scene references. Scene editions, copies and drafts retain their chosen reference. Archiving artwork preserves these uses; hard deletion checks retained sources rather than trusting a potentially stale usage index.

The browser resolves references only against the active profile. It checks the immutable version and recomputes the original byte fingerprint before decoding. Decoding is bounded to the supported image dimensions and a 512-pixel display surface; the original bytes remain untouched. The cache is limited to 32 images and cleared on view/profile changes. Late image results cannot create a scene or fill another profile's thumbnail. No private-art URL, image bytes, family identifier, provider request or upload is added to generated-game manifests.

A saved rig supplies its **composited cutout artwork as one scene actor**. Overlapping masks use the maximum alpha capped by the original alpha, with RGB taken from the original pixels, so duplicate translucent layers do not darken the artwork. Scene blocks move, rotate, show, hide or speak for that actor. Independently simulated wheel rotation, hinge motion and suspension continue in Drawing Lab and the supported physical game adapter. Moving the scene actor does not claim to reproduce the rig's independent physics or import the complete source game.

Missing, changed or foreign art is visibly unavailable. Jems does not replace it with a stock gem and call that a successful import. Play and video preparation wait for the selected private artwork; the editable scene remains available for recovery. Existing learning checkpoints, challenge rules, assistance history and reward policy remain in the trusted host. Uploading art, saving a design or adding a character does not by itself mint gems or establish learning proficiency.

### Portable scenes with their artwork

**Download editable scene** exports ordinary bundled-art scenes as the existing JSON format. A scene that uses private artwork instead exports `jems.scene-art.v1`: its editable scene plus a private art bundle containing the required originals and exact saved rig lineage. The download includes the image bytes the user explicitly chose to export; it is a private file, not a publication.

**Open a scene file** validates the whole scene and art bundle, including each reference hash, before importing art. The art store adds all imported originals and rig versions in one transaction, assigning new IDs in the selected profile. The scene importer remaps its references and recomputes rig hashes for those new source identities, then saves a separate scene with assisted import provenance. Other profiles and existing scenes are unchanged. If the subsequent scene save fails, the imported artwork remains available in Art Studio and the message explains that the scene was not saved. Invalid, incomplete or mismatched bundles make no art writes.

Scene files with art use the shared 64 MiB transfer limit; ordinary scene-only JSON retains its 500 KB input limit. Legacy family progress backups retain scene references separately from private image storage. Parent complete recovery copies include original art and the active scene authority; the separate art bundle and scene-with-art downloads remain compatible. A legacy progress JSON alone does not promise a complete art transfer.

## Interpreter contract

The interpreter does not use `eval`, random values, browser timers, network requests, or arbitrary game source. It advances on a fixed **10 ms logical tick**; elapsed real time is accumulated so splitting an advance into different browser frame sizes does not change the simulation. A duration that is not a tick multiple completes on the next tick. An omitted move duration is 500 ms.

- `start()` resets the scene to its saved initial state, dispatches start handlers, and processes immediate actions at time zero.
- `advance(ms)` advances playback while unpaused. Explicit advances continue the clock after all scripts finish; this lets a practice probe schedule a later tap.
- `pause()` stops playback time. Taps during a pause are not queued for replay when the scene resumes.
- `step(ms)` deliberately advances a paused scene while retaining its paused state.
- `tap(actorId)` dispatches that visible character's handler. A completed scene can respond to another tap.
- `reset()` clears transient effects, variables, trace, and execution counters back to the saved beginning.

Actors execute concurrently. A new trigger for a character replaces that character's current program, clearing its temporary speech/jump/dance effect; it does not create competing motion writers. Named signals are broadcast to matching programs in authored order. Events are handled before the sender proceeds to its next instruction.

Snapshots provide character positions, visibility, speech, rotation in degrees, jump offset, variables, active block IDs, logical time, status, counters, and a bounded trace. **A jump offset is negative upward; the rendered position is `y + jumpOffset`.** The trace includes action starts/completions, inputs, events, interruption, and limit stops. It is an engineering/observation trace, not a learning score.

The current limits are 16 characters, 48 programs, 300 blocks, nesting depth 6, 24 variables, and a repeat count up to 50. Each timed action is at most 10 seconds; a run is bounded by 120 seconds, 4,000 executed instructions, and 256 dispatched events. Repeating messages and deeply repeated zero-duration instructions therefore stop with an explicit reason. A limit stop is a runtime outcome, not evidence of a child's poor reasoning.

## Free creation and practice

Free creation offers Dragon, Buckets, Robot, and blank starters, actor placement, backgrounds, scripts, nested block groups, variables, preview, pause, step, and reset. Blocks can be inserted with a tap and reordered with buttons; drag reordering is an additional input method. Children can keep versions or continue an experiment without promoting it.

### First steps and More tools

**First steps** is the default presentation. The fitted workspace shares its width equally between stage and code on desktop and landscape tablets. Portrait tablets give the stage 35% and code 65% of the available rows. At widths up to 700 CSS pixels or heights up to 600 CSS pixels, a scene opens in Code. The Code and Play buttons switch views of the same project. The stage’s Play button runs the program. Watch, Check and a due learning activity bring their stage into view.

All six First steps actions appear first in the code pane. Adding a block reveals its selected editor. Children can swipe the whole pane to reach a long sequence, use the reorder and remove buttons, or choose an insertion point to return to the palette. On compact screens, Characters & tools contains character selection, scene settings and the More tools switch. My Games, My scenes, playback, Try tap, Undo, Keep and Full screen remain available. Fullscreen keeps the exit and trusted learning overlay inside the same workspace. An unavailable or refused browser fullscreen request uses a truthfully labeled expanded view.

The initial action palette is **Move, Jump, Say, Dance, Wait and Repeat**; the **Ready for three gems** condition exercise also exposes **If**. The ordered program stays visible, and playback highlights its executing block. Selecting a block reveals its controls rather than expanding every parameter simultaneously. Movement uses **Direction** and numeric **Steps**, preserving exact distances such as the existing 120-step tap exercise. Jump and time choices retain an honest Custom option for saved values that do not match a preset. Opening the simpler view does not snap values or convert absolute, diagonal or nested actions.

**On Play** and **On tap** select that character's matching program, creating an empty program only when one does not exist. They do not rewrite the other program's trigger or actions. **More tools** and scene settings reveal exact coordinates/timing, variables, extra scripts and signals. Existing arbitrary programs remain inspectable and editable through the fuller controls. The view choice is presentation state; it introduces no change to `jems.creation.v1`, no migration, and no new authority over the interpreter or saved work.

The stage's speech and counters have readable DOM output as well as their visual canvas representation, so scaling the canvas does not make essential content unreadable on a phone. Reading remains optional and stoppable through the shared narration controls. Keep the current action, content and recovery state legible at the [child-interface targets](../brand/CHILD_INTERFACE.md#readability-holds-on-phones).

Practice keeps a compact brief, Watch and Check beside the task. Help contains the longer requirements and existing recorded hint. Check feedback appears adjacent to the stage and receives focus without scrolling the page away. The target remains a separate preview, and the same bounded evaluator accepts equivalent working programs. A new layout does not change challenge inputs, timing tolerances, checked-version records, hint attribution or rewards.

The home entrance follows the Ready to Play game shelf so a complete playable choice remains in the first mobile viewport. The same **Create & code** route is available through **Menu → Make**, with its existing guarded handler.

**My scenes** appears below both **Make your own** and **Rebuild a scene**, so stories and saved challenge attempts remain reachable without remembering the mode that created them. A challenge card opens the current player's most recently active scene for that challenge; saved edits, recoverable drafts and recorded checks determine recency. **Start a new scene** is a separate action that preserves earlier attempts. Returning to a challenge or changing tabs does not create a duplicate or grant a reward. The trusted host can call `FG.creation.openChallenges()` to enter the challenge shelf through the same learning and navigation guards as the main entrance.

**Open a scene file** is available directly on the shelf as well as in the editor's **More scene tools** menu. It validates the scene and available bundled or private artwork, then creates one new owner-scoped project with assisted import provenance; no throwaway project is required. Private scene-with-art packages follow the portable flow above. Importing from an editor saves a pending ordinary revision without choosing Keep. Unresolved recovery still requires **Resume my draft** or **Use saved version** first, and a late file read cannot open after the player or visible Creation view changes.

The target preview is a separate project. Watching it does not insert its program into the child's editable scene. Practice deliberately exposes the goal and optional hint; these are public learning activities, not protected assessment items.

### Owned Pal playgrounds and free-scene insertion

The [My Pals extension](../pals/README.md) adds owned-companion starter cards and **Add your Pal** to free creation; its integration status is separate from the original Creation Studio release above. A Pal starter is a real editable scene: its start greeting and tap-triggered jump, dance and joke run in the existing interpreter. The tap script is selected for editing; Play and Keep remain explicit. [The Pal scene adapter](../../src/pals/creation.ts) supplies `starter` provenance rather than independent coding credit. New character uses resolve the approved catalogue and earned form through versioned scene bindings; original blue, mint and coral token assets remain available for legacy saved references.

Adding a Pal gives it an independent actor/script identity and preserves the scene's existing actors, programs, pinned source-game references and private-art image/rig/hash bindings. A mixed scene retains Art Studio and Back to my game. Passive Pal progress refreshes do not dismiss an active actor/art choice. Draft recovery, source-writing guards, local capacity limits and owner checks remain in force. The UI offers only the current profile's owned Pals, rechecking ownership when used. Pal tools are absent from rebuild challenges, and the insertion handler rejects a challenge; children can add a Pal to the free **Make it my own** copy after completing the exercise.

The public scene asset IDs are `pal-glim`, `pal-kip` and `pal-riff`; these remain the original token assets. New approved-character uses have explicit `pal-{slug}-{form}-{assetVersion}` bindings for the earned form at insertion. Growth or a different active Pal never silently replaces art in a saved scene. A validated imported scene can retain these assets without owning the associated collectible. Scene JSON and creative backups never grant collection ownership, adventures or gems. Starting or editing a Pal scene makes no provider request, starts no automatic build and awards no progress merely for inserting or playing the supplied blocks. This is local playable-scene use, not automatic insertion into every native/generated game's mechanics. [Pal creation tests](../../tests/pals-creation.test.ts) cover behavior, preservation and this creative-content boundary.

The first-learner candidate prepares a cached, bounded Pal render surface after the approved image loads. Border-connected cream paper receives transparent alpha; retained foreground pixels keep their original RGB values. The source image, approved manifest and saved actor reference remain unchanged. This scene-only compositing adds no generated character image or replacement artwork file, and does not redesign collection portraits. Cache lifetime follows the active scene and its disposal/profile boundaries. Loading and unavailable-art states remain explicit. All supported Base/Grown portraits require inspection against contrasting backgrounds to catch pale-anatomy loss, residual paper and edge artifacts; a successful decoder alone does not establish artwork quality.

### Exact current behavioral probes

The evaluator creates fresh bounded engine runs and samples snapshots every **50 ms**. Position checks generally allow **14 stage units**. Required original actors/assets and starting positions must remain present, and other scene landmarks must stay visible in place during the observation. The route, bounce, and cheer programs must finish within their windows; a correct prefix followed by unfinished instructions is insufficient. A final pose alone does not establish the demonstrated route or event response.

| Challenge | Inputs and observation window | What the evaluator checks |
| --- | --- | --- |
| Robot's gem route | No taps; 6,000 ms | Travel from `(150,320)` to `(150,120)`, then `(600,120)`, then `(600,320)` in order. Each segment must have visible intermediate motion and the robot must finish at the bucket. |
| Three dragon bounces | No taps; 5,000 ms | Three visible upward excursions in place, each rising at least 32 units; ground returns and a short rest between excursions; finish on the ground. Both repeated groups and separately written equivalent motion can satisfy the behavior. |
| One tap, one step | Three runs of 4,600 ms: no taps; taps at 800/2,400 ms; taps at 1,400/3,200 ms | Stay still before taps, move 120 units right per tap with visible motion, finish each response within 750 ms, and avoid extra automatic movement. |
| Fix the early cheer | No taps; 5,000 ms | Visible travel to the bucket, followed by “Hooray!” at the destination across at least four samples. Feedback asks for 200 ms of visible speech. An early cheer or only the correct final position does not pass. |
| Ready for three gems | Eight 2,200 ms runs: a no-tap run and a tapped run for each injected `gems` value 0, 2, 3, 5; taps at 700 ms for 0/3 and 1,200 ms for 2/5 | No answer without a tap. Say “More” for 0/2 and “Ready” for 3/5 across at least four samples within 750 ms of the tap; feedback asks for 200 ms of visible speech. Preserve the injected gem count in all runs. |

These probes compare behavior, not a secret exact block sequence, program text, or number of loops. Their finite cases and tolerances are explicit: passing does not prove equivalence for every conceivable input. They support feedback on the stated exercise. They do not establish normed proficiency, transfer to new contexts, or causation of a learning gain.

The result reports `kind: formative`, `source: bounded-scene-runs`, `independentAssessment: false`, and `generalThinkingScore: null`. General assistance is not inferred. The local attempt record stores the checked revision, challenge, outcome, and whether this interface's hint was used; a false hint flag does not establish that no adult, AI, or external help occurred.

## Learning, ownership, and recovery

The [first-creation guidance](../child-journey/FIRST-CREATION.md) adds optional inline scene and practice tips through callbacks supplied by Studio. Dismissals are saved in the current player's existing Studio notebook; they do not mark the challenge's assessed hint as used or create learning evidence. Unresolved recovery takes priority over tips, and tip controls cannot move focus out of an active required learning activity. The persistent source label explains that changes stay in the scene, alongside the existing **Back to my game** action. A scene copied from saved scene work is described as such instead of being mislabeled as a game conversion.

After a successful challenge check, the already-authored extension is displayed beside **Make it my own**. That action retains its existing copy-to-free-scene behavior and provenance; the guidance does not write changes back into the source game or introduce a new challenge/evaluator.

The existing Math/Language learning host retains subject, grade, checkpoint selection, answer handling, and progress. Scene playback and instructional interactions must honor an active host activity; the interpreter cannot mark the activity correct or dismiss it. [Math integration](../adaptive-math/integration.md) and [Language integration](../adaptive-language/integration.md) remain the relevant learning contracts.

A due checkpoint opens the shared learning workspace in a native dialog inside the fitted editor, including fullscreen. It focuses the question and keeps keyboard and pointer input inside the activity. Completion returns focus to the scene control that opened it, or the canvas when that control is unavailable. Leaving through Back to Games saves pending scene edits and uses the existing interruption policy. [Learning workspace standard](../learning/LEARNING_WORKSPACE_STANDARD.md)

The ordinary-build local key is `family-game-factory-creation-v1`, schema `jems.creation.workspace.v1`. The explicitly selected storage-preview can prepare the [indexed scene authority](../../src/storage/indexed-creation.ts) through the actual Creation Studio. Migration retains exact legacy bytes and activates only after verified completion. The library and retained versions page in groups of 24. Opening or refreshing My scenes withdraws the previous cards while the current profile’s first page loads. More scenes appends the complete next page with one activation. Keyboard activation moves focus to the first newly added scene if the child is still on More scenes when loading finishes. The surrounding scene buttons remain in their usual Tab order. Recent progress reads five indexed checks. Scene edits, autosave, Keep, copy and challenge evidence await committed writes, with immutable revisions, CAS and profile fences. Normal builds do not activate this migration from a saved marker. Storage keeps owner-scoped project entries, immutable revisions, a separately selected kept revision, recoverable drafts, and bounded attempt records. An autosave protects an experiment; it does not choose a favorite. Editing uses an expected base revision to reject stale writes. A saved source reference cannot be rewritten through an ordinary edit.

The [shared Rewards extension](../rewards/README.md) adds an optional `rewardOutbox` to this same schema. A durably saved passing challenge check queues 8 engagement gems once per owner/challenge ID; hints do not reduce the reward. Rechecking, copying or using another revision cannot earn the same challenge grant twice. The record remains a specific formative observation, with no new mastery score. The source write and pending fact commit together; ledger projection and acknowledgement recover independently. Reading/restoring earlier attempts does not backfill rewards. The origin-wide source-writing guard prevents concurrent tabs from overwriting the synchronous source document.

When an unfinished draft is recovered, the child must choose **Resume my draft** or **Use saved version** before editing, keeping, copying, checking, playing, importing, or selecting history. Pending recovery never silently replaces the draft with edits to the older saved scene. Navigation and family backup export preserve the unresolved draft.

Profile changes must stop playback, discard active input/capture callbacks, and prevent a late result from entering another profile. Adult development uses the existing dynamic profile storage namespace. This is local ownership separation, not an encryption or cloud-sync claim. Storage failures and unsupported backups must retain the last valid data and report the problem. Existing family backup/reset integration must include this key explicitly; adding a scene store does not make the original drawings or remote games automatically synchronized.

Supported browsers can record the scene canvas for up to 15 seconds and download a video. This is a local recording of rendered frames, with speech bubbles and no recorded audio. Codec/container support is detected; a fallback editable JSON scene remains available. This is not a promise of offline rendering, audio synthesis, MP4 support on every device, or an identical recording on every browser. Leaving, switching profiles, or cancelling a recording must stop its stream and suppress stale download callbacks.

## Generated-game companion manifests

`createProjectFromStudio(session, revision, manifest)` has an explicit manifest import path. A supplied scene is validated against the same language and bundled asset allowlist, receives a fresh scene identity, and retains source references. Without a valid manifest, an unsupported/generated game must explain that it has no editable scene rather than pretending its JavaScript was translated.

For native games without a scene adapter, the game toolbar offers **Start a separate scene** and opens the free-creation shelf. It does not create a scene or modify the source game before the child selects a starter. Dragon, Buckets and Robot retain **Animate & code** and their source-linked scenes. A generated game is checked for its actual companion manifest; an absent manifest opens the separate-scene shelf with an explicit explanation.

A generator's optional companion scene is a separate data artifact, not executable authority and not proof that its actions reproduce the source game. The branch implements this transport through the existing private generator and accepted revision path:

- [generated.ts](../../server/agent/generated.ts) accepts optional `GeneratedGame.creationManifest`; a null/absent value remains compatible with older games. Its validator strips invented source provenance and attributes the whole supplied program to assisted creation, then enforces a **32,000-byte UTF-8 limit on the normalized scene**. An accepted manifest can be validated repeatedly without attribution making it exceed the limit. Test publication must retain the same reviewed manifest rather than replacing or dropping it.
- [creation-schema.ts](../../server/agent/creation-schema.ts) provides a closed provider schema and the companion instructions used by [openai.ts](../../server/agent/openai.ts). The provider may return null. Its initial subset uses the bundled asset catalogue, an 800×450 stage, and `score`/`counter` variables; local editing supports the broader validated language. Before reading the key or contacting the provider for **source generation**, the adapter selects a request without optional companion data if companion overhead would exceed the existing input or remaining-spend cap. Both modes preserve the full game source, child intent, preflight, presentation brief, approved-art metadata, playthrough contract and bounded repair feedback. Repair also retains the required desktop/tablet capture evidence. Both modes count schema bytes; fallback makes no extra request and never reuses a stale companion on the changed game. If the game-only request still exceeds a cap, it fails closed. The separately required planning, approved-art and quality-review stages from [the merged quality contract](../game-intelligence/PRESENTATION-QUALITY.md) remain intact; this is not a one-call claim for the whole build.
- [DockerArtifactGate](../../server/sandbox/docker-gate.ts) holds the normalized companion in trusted host state. The validated executable game, approved assets, production plan, suggested playthrough, separately authored intent plan and capture-quality option reach the sandbox under the existing quality contract. The companion does not enter sandbox stdin. After validating the source/compiled/runtime/art/plan/playthrough attestations, the gate reattaches the original companion and validates requested quality evidence; sandbox output cannot supply a replacement scene. This preserves the merged quality runtime and resource limits without making scene metadata consume the executable test payload.
- `GET /v1/revisions/:id/creation` in [the existing pipeline handler](../../server/pipeline/http.ts) returns `{revisionId, projectId, manifest}` with `manifest: null` for legacy/noncompanion revisions. It reuses `service.revision` family/device/adult-audience checks and the API's no-store response policy. It does not return source, compiled code, or preview capabilities.
- [BuilderClient.creationManifest](../../src/builder/client.ts) checks the requested revision, validates the data again, and rejects a late result after disconnection/profile change. The UI must retain its own current-session check before opening the new scene.

The gateway and preview container builds include the trusted scene validators and catalogue dependencies. This does not update an immutable generated-game runtime archive or change the worker's selected application source by itself. No new provider call, browser model key, alternative build route, arbitrary asset URL, or live worker deployment is implied. [Generated-companion tests](../../tests/creation-generated.test.ts) exercise synthetic transport, publication, authorized retrieval, and stale-callback cases; they do not establish that a live provider reliably authors useful companion scenes.

## Verification and future work

The desktop and tablet storage journey holds the first saved-scene read after the introduction closes. It checks that the previous page’s controls are unavailable until the new page is ready, then shows all 30 distinct scenes with one pagination click. After saving a copy and reloading, it activates More scenes with Enter and verifies that focus reaches the first new named scene button, with forward and backward keyboard traversal through its neighbors. It also verifies 52 retained versions, autosave, Keep and exact original storage bytes. [Prepared scene browser test](../../tests/storage-creation-ui.cjs)

Focused validation lives in [engine tests](../../tests/creation-engine.test.ts), [storage tests](../../tests/creation-storage.test.ts), [challenge tests](../../tests/creation-challenges.test.ts), [private-art contracts](../../tests/creation-private-art.test.ts), [private-art browser journeys](../../tests/creation-private-art-browser.cjs), [generated-companion tests](../../tests/creation-generated.test.ts), and [generation-budget tests](../../tests/creation-generation-budget.test.ts). The engine cases exercise actual trajectories and timing, event loops and execution bounds, pauses and interruption, reference validation, and immutable snapshots. Challenge cases must include successful alternatives and misleading final-state/order/input cases. Storage cases must include cross-owner denial, stale edits, failed writes, damaged imports, source pins, explicit Keep, and draft recovery. Private-art checks exercise exact original/rig references, reuse, real scene playback/video, portable import, corrupt-reference rejection, profile isolation and late-decode cancellation. Generation cases cover normalized byte limits, companion-free sandbox transport with unchanged art/quality contracts, unchanged trusted companion publication, optional-overhead fallback, and pre-key source-generation input/spending denial without additional provider calls.

Run `npm run build`, `npm run test:creation`, `npm run test:creation-browser`, and `npm run docs:check` for a release candidate. The browser command includes both the authoring journey and family recovery checks; [acceptance evidence](ACCEPTANCE.md) distinguishes their observations from release acceptance. Record the exact candidate and results in the normal delivery evidence. Source tests do not establish actual tablet reliability, a real child's enjoyment, secure live provider operation, or educational validity.

The accepted longer-term direction is a more continuous project model across games, scenes, conversation, and visual rules. This implementation does not include arbitrary code-to-block conversion, two-way editing of every generated game, a multitrack film editor, independent rig joints inside the block interpreter, a full Scratch-compatible environment, or independent computational-thinking/active-problem-solving assessment. Private art is available to the trusted local scene renderer; this does not install a private-upload registry in arbitrary generated games. New scene actions and adapters should extend meaningful child control while preserving existing games and source provenance.

## Reference principles

- [Jems child-owned design coaching](../design-coach/GOLD_STANDARD.md): meaningful child decisions, optional reflection, recoverable experiments, and honest learning claims.
- [Harvard Creative Computing](https://creativecomputing.gse.harvard.edu/guide/): creative projects and computational practices; this reference does not validate the Jems exercises.
- [Blockly custom blocks](https://docs.blockly.com/guides/create-custom-blocks/overview/), [serialization](https://docs.blockly.com/guides/configure/serialization/), and [execution scope](https://docs.blockly.com/guides/app-integration/run-code/): background for future editor-library decisions. V1 uses Jems action cards and its own bounded interpreter, not Blockly or a Scratch fork.
- [Scratch editor repository](https://github.com/scratchfoundation/scratch-editor): an example of separate editor, runtime, rendering, and asset components. Do not assume that integrating a visual editor also supplies a Jems game runtime or measurement system.

## Branding and creator navigation integration (PR57)

The compact shell keeps Create primary, with Create & code under Menu → Make and My journey under Menu → Your world. Leaving a visible scene for the chat creator saves a pending scene version without choosing Keep, then uses the normal page transition to stop scene playback, recording and the checkpoint clock. An active learning checkpoint blocks this navigation before a blank chat project can be created. Scene ownership, saved versions and backup records remain unchanged. The production-browser suite covers running scene → Create → My journey, stopped simulation, scene reopening, draft preservation, direct shelf import, shared saved-scene discovery, explicit challenge continuation/new attempts and profile isolation.

## Optional read-aloud

Creation Studio keeps a speaker control available above the shelf and scene workspace. An explicit tap reads the current directions, the selected rebuild challenge and revealed hint, or visible scene-check feedback. The character picker has its own accessible speaker control while its dialog is open. The next tap stops reading; changing scene, editing, opening a learning checkpoint, leaving or switching players stops pending and active narration. No speech starts automatically, and reading directions does not add a hint or award learning evidence. See the [shared read-aloud contract](../speech/READ_ALOUD.md) for natural/device voice selection and actual-playback evidence boundaries.

The [Pal scene rendering contract](PAL_SCENE_RENDERING.md) records the exact image scope, reviewed negative-space openings, immutable source boundary, and compositing evidence.

## Early graphical coding

First steps gives each direction a tap-to-add arrow. Every arrow inserts an ordinary relative move with the original interpreter's duration, distance and revision semantics. Sequence blocks show their direction. Grade 2 and above keep labels alongside the command symbols. More tools exposes exact values on every profile. The responsive stage and workspace come from #175.

| Grade | Concept / activity | Developmental reference | Support level | Evidence |
|---|---|---|---|---|
| Pre-K | One step right, correct the direction | CSTA 2026 EK-PRO-TR-07 | Introduced | A bounded run follows the target direction and stops |
| Kindergarten | Follow a two-leg path and repeat it in a second scene | Michigan 1A-AP-10, CSTA 2026 EK-PRO-PD-04 | Practiced | Ordered visible movement and stationary landmarks |
| Kindergarten | Repetition and taps | Michigan 1A-AP-10, CAL ScratchJr event and motion activities | Partially supported | Bounce and tap schedules checked on the saved version |
| Grade 1 | Longer routes and repair | CSTA 2026 E1-PRO-PD-04 and E1-PRO-TR-07 | Practiced | Saved-version behavior and recorded hint use |

The introductory sequence starts with one step, follows with correcting a direction, and introduces turning before transfer to the meadow. These are suggested prerequisites. Children can also experiment freely. A passing trace cannot establish a prediction the child never supplied. The parent report describes what the version did.

Sources reviewed November 25, 2026 include the [2026 CSTA PK–12 edition](https://csteachers.org/2026-csta-pk-12-computer-science-standards/), [Michigan's adopted K–12 CS standards](https://www.michigan.gov/mde/services/academic-standards/michigan-k-12-computer-science-standards) and [Boston College's Coding as Another Language Kindergarten ScratchJr curriculum](https://sites.bc.edu/codingasanotherlanguage/curricula/scratchjr-curricula/kindergarten-scratchjr/). The CSTA 2026 edition has grade-specific identifiers. Michigan's state framework retains its adopted K–2 identifiers.

On the four early directional challenges, **Predict a move** accepts an optional tap before checking a specific scene. The bounded evaluator samples the first visible displacement. Equal diagonal movement, a hidden actor or an execution limit yields no directional observation. Changing the scene invalidates the pending choice. The saved check can contain a pair of direction labels for the parent. A correct scene or a Run click alone contributes no prediction response.

### World versions and placements

The four illustrated starters share the versioned artwork used by the player and thumbnails. The world settings retain the static whole-stage art slot and also support a separately selectable drawing backdrop with its own visibility and framing. A child can mix props from different worlds, duplicate a placement, change its layer and move it with the keyboard or the stage handle. Layer changes change the paint order within a plane and preserve the order used by simultaneous scripts.

Use this world creates an independent project from the exact kept version inside the creation store transaction. The copy keeps its pinned artwork, actor IDs, programs and placement settings. Both the local and IndexedDB authorities check the owner and kept version before copying.

[Creative Universe compatibility and local playback](../creative-universe/CONSOLIDATION.md)

Shared host presentation now consumes the [central design-system foundations](../design-system/README.md). Existing feature controllers, ownership, saves, original artwork, assessment and rewards remain authoritative; the [migration inventory](../design-system/INVENTORY.md) distinguishes adopted components from pending template work.

## Draft recovery when leaving a scene

Each successful scene edit saves a draft. **My Games**, **My scenes** and **Back to my game** normally save a version before leaving. If that write fails, Creative Studio checks the current owner, base version and complete draft against the working scene. When they match, the child may leave and use **Resume my draft** on return. A missing or different draft keeps the scene open. The learning exit follows the same rule without crediting the interrupted activity. **Keep** still requires a saved version.

Version saving during an exit has an **eight-second recovery deadline**. This is a UI policy, not a promise about storage speed or cancellation. After rejection or that deadline, verification of the existing saved draft or exact saved version has its own **four-second deadline**. An exact stored version permits the ordinary exit. An exact draft offers the existing explicit leave-with-draft choice. Cancel leaves the scene open for editing. If the saved copy cannot be verified, the pending state ends with a visible message and the same exit can be retried; no unknown copy is called saved and no draft is discarded automatically.

The original write keeps its identity until it settles. Each version write captures the scene, owner, entry and view; the indexed store rechecks that identity after its asynchronous snapshot reads and before submitting the write. The existing project-row version check protects newer drafts during the remaining transaction work. A timed-out save therefore cannot pair an old scene with a newer draft and clear that draft after the child continues editing. Leaving with a verified copy releases only the departed view's selection; reentry loads the stored version/draft instead of awaiting that old view's pending write again. A late success or rejection cannot reopen the scene, move focus, select **Keep**, or replay a paid action.

The prepared-scene browser journey includes desktop and phone fault injection for canceled departure with newer edits, explicit departure and exact draft reentry, a second stalled reconciliation read, and browser Back/Forward after a committed version's acknowledgment is delayed. The separate indexed-store regression holds a read before the original save's snapshot, commits a newer autosave, and verifies that the stale version is rejected while the newer draft, head and kept pointer remain intact. These are synthetic local checks; authenticated DEV, real devices and a fault inside the required learning overlay retain their separate acceptance requirements. [Exit regression](../../tests/helpers/creation-exit.cjs) · [Scene storage regression](../../tests/storage-creation-browser.cjs)

Closing **Draw a path** or pressing Escape asks before discarding a changed path, name or speed. While a submit is in progress, the exit explains how to check the blocks before another attempt. The host checks that the path editor is open before a queued change starts.
