# jems product doctrine

Family beta participation belongs to an invited, authorized adult. Children use supervised local profiles. Each family controls its own work and allowance. Provider approval, verified guardian consent, adult development privileges and play-session acknowledgment are separate decisions. Public release requires a further owner decision.

The product owner resolves changes to these principles. The [decision index](docs/decisions/README.md) records accepted decisions and the [detailed doctrine](docs/history/2026-11-26/PRODUCT-DOCTRINE.md) preserves their full scope and source.

## 1. The child owns the idea and the creative judgment

jems removes the difficulty of implementing an idea while preserving the child's work of discovering what the idea should be. The intended result is both an engaging, functioning game and opportunities to notice, imagine, predict, test, explain and choose. AI help must leave meaningful choices with the child.

Support tuning, redesigning the interaction and rethinking the objective. An unusual mechanic must not be quietly replaced by the nearest template. A clear idea can move directly toward implementation; a desire to play ends optional questioning. When help or ideas are requested, provide useful scaffolding and progressively more concrete assistance. Preserve the distinction between the child's original idea, an AI suggestion and the child's adoption of that suggestion.

The [owner-approved coaching standard](docs/design-coach/GOLD_STANDARD.md) is the detailed behavioral contract. A software defect is the system's responsibility, not evidence of a child's poor thinking.

### One creation journey: games, scenes, and problem solving

The owner's November 19, 2026 direction adds child-facing computational practice to the creation experience. A child's game characters and ideas can become editable stories, animations, and behavior rules. Free creation and **watch a scene, then rebuild it** practice share meaningful actions; practice should help children gain control of their own creations. Children can start with a game, a story, or a challenge without a compulsory ladder.

Use demonstrated behavior, predictions, experiments, and revisions as specific formative observations. Allow equivalent working programs. An AI-authored scene, copied solution, or hint-supported attempt must not be counted as independent mastery. Critical thinking and computational thinking are intended capabilities, with no global thinking score or validated growth claim implied by this first implementation. [ADR0007](docs/decisions/0007-creation-and-rebuild-practice.md) records the accepted development direction; the [Creation Studio contract](docs/creation-studio/README.md) distinguishes current source adapters from the broader continuous-project vision.

## 2. Deliver the actual playable experience

The requested player action must produce the intended visible consequence, and the essential payoff must happen. Collection without the requested growth, assembly without the launch, or a changed label without a changed mechanic does not fulfill an idea. Open-ended play can be complete without a manufactured win condition.

A ready experiment must combine correct function with deliberate presentation, responsive controls, visible consequences and appropriate variation or expression. Polish is part of that acceptance floor, not work deferred until after a compile pass has made a game Ready. Keep idea fidelity, game-form fit, technical playability, presentation and observed player experience as separate judgments. Record missing evidence explicitly instead of averaging it into a reassuring score.

Hold pixel art, flat digital 2D, illustration, dimensional art and realistic treatment to equivalent standards of craft in their own styles. Preserve the child's chosen appearance and the identity of saved artwork through unrelated mechanic changes. Gem Factory can set a reference for finish without becoming every game's palette, theme or loop. A simple complete game can meet the standard; an open-ended toy does not need a forced win, and a beautiful static scene does not establish meaningful play.

See the [Game Intelligence standard](docs/game-intelligence/README.md), [presentation and playable quality contract](docs/game-intelligence/PRESENTATION-QUALITY.md), [style-diversity decision](docs/decisions/0006-style-diverse-playable-quality.md) and [cross-vertical review](docs/game-intelligence/cross-vertical-standard.md). Automated checks and model opinions do not establish fun, engagement or educational benefit. Human calibration and observed play remain separate evidence.

## 3. Choose the simplest method that preserves the intent

The premium builder plans the artwork and its playable roles together. Side, top-down, isometric and guided perspective use a bounded 2D canvas. Preserve the chosen view, action and payoff. Ask the creator about an indispensable spatial action the runtime cannot represent. [Artwork-first pilot](docs/game-intelligence/premium-benchmark/ARTWORK-PILOT.md)

Choose a game's form from its actions and consequences. Rendering (2D or true 3D), input, simulation, visual style and goal/free-play mode are independent decisions. A robot does not imply 3D; a launch animation does not imply physical simulation.

Use actual physics when weight, contact, balance, momentum, suspension or another physical cause materially determines the requested experience, or when it is an explicit requirement. Preserve verified existing mechanics when editing a saved game. If an essential requirement exceeds the runtime's capabilities, explain the gap or resolve the choice; do not silently substitute an easier experience and claim completion. Reusable game families should support invention rather than confine every idea to the same game.

### Original drawings belong to the child across creations

Drawing and saving must be a complete, approachable journey. The [November 29 tablet-trial decision](docs/decisions/2026-11-29-tablet-drawing.md) requires a minimal Draw/Erase/Fill workspace, visible Undo, zoom, automatic reversible paper cleanup, and optional simple moving parts after Save. A child must not lose the ability to continue a lightly drawn page because of a small fill-action limit. Simplification preserves editable originals, recoverable drafts and the child's authored choices.

A child's drawing is the finished artistic creation. Keeping or importing it preserves the exact original bytes. Never send private art or its rendered captures to a generative model, redraw it, beautify it, synthesize a substitute or change its appearance to match a game. Explicit deterministic preparation saves a traceable derivative. New games use 2D sprites and environments. The same original can play different roles in different adventures, each pinned to the version the child chose. [Creative Asset & World Design Standard](docs/creative-universe/STANDARD.md)

The [Art Studio](docs/drawings/ART_STUDIO.md) is a dedicated place to import or draw pictures, prepare separate derivatives, develop meaningful parts and motion, and reuse chosen versions in games and scenes. Preserve original pixels and the child’s decisions. A saved use pins the chosen image or movement revision; later library edits cannot silently change an earlier adventure. Keep local storage, export/restore and missing-asset recovery explicit. Supported physical and block-scene adapters do not imply arbitrary generated-game compatibility, universal recognition or cloud synchronization. [The accepted decision](docs/decisions/2026-11-19-private-art-studio.md) records this extension.

## 4. Experiments are recoverable; choosing a favorite is explicit

Keep the current playable game and earlier editions safe while a new experiment is built. New alternatives start from the selected main edition unless the child explicitly continues a particular test. Compare, Keep, Undo, copy and return must preserve ownership and provenance. Autosave protects work; it does not select a favorite, publish or silently promote an experiment.

While a build runs, the child can keep playing, make supported local edits and choose optional practice. A ready result must not seize focus, replace a newer decision or interrupt the learning host. Failure, cancellation, disconnection or a stale callback must not destroy the last working version. Report save failures honestly.

The approved family production work protects unfinished artwork before Keep and
offers separately consented, verified family copies and independent recovery.
An upload queue is not a completed copy. Preserve exact original pixels and
editable source, including supported historical formats; never erase the only
copy to make room or regenerate a child's work to make validation pass. About
jems tells the same family story publicly and in the Parent Center. Owner metrics
describe observed operational facts without child-content capture or invented
sales. [Accepted development decision](docs/decisions/2026-11-28-family-production-readiness.md).

A known failed build offers a working explicit retry, including after reopening its saved idea. An uncertain connection offers a status check when the job is known; neither uncertainty nor closing a dialog authorizes another paid build. Recover an already accepted retry before creating another one, and preserve the exact accepted request and owner.

## 5. Conversation, dictation and building have distinct actions

The coach helps understand intentions, examine friction and explore choices. The builder implements the agreed change. The runtime supplies observable evidence and protects versions. Conversation alone must not spend a generation budget or alter a game.

The approved voice interaction is **Speak → finish/transcribe → editable draft → explicit Send to jems → a normal text reply**. Build/Try a change is separate. Hear reply is optional and user initiated. Preserve the draft through cancellation, errors and navigation; late results must not appear in another player's project. Availability and fallback must be truthful.

Read-aloud stays discoverable across child interactions, including saved replies, questions, revealed help and Creator. A speaker requests reading; a microphone requests dictation. The target voice is natural, caring and clearly spoken by a young adult female voice. Hosted narration has separate approval and spending boundaries; choosing a device voice cannot authorize it. [The reading contract](docs/speech/READ_ALOUD.md) records implementation and its device-listening limits.

## 6. Learning belongs to the trusted host and needs honest evidence

The child can explore a model or passage, try an answer, revise it and resume play in one shared Math and English workspace. Match the presentation to the child's configured grade and the tools to the selected skill. Preserve the distinction between solving a task using its normal representation and receiving a scaffold that teaches a solution. [Learning workspace standard](docs/learning/LEARNING_WORKSPACE_STANDARD.md)

The parent-selected subject, grade boundary and learning settings travel with the child across games and versions. Game difficulty is separate from learning difficulty. The selected Math or Language Arts host controls activities, answers, assistance and progress; generated code cannot grade the child, bypass checkpoints or award proficiency. Additional practice while waiting is optional and does not replace ordinary required checkpoints.

Optional Practice has its own visible Math and English choice at the parent's selected grade and difficulty. Choosing a practice subject does not rewrite the parent's game subject settings. A child may leave or change that optional activity without answering; retain an interruption honestly rather than inventing an incorrect response or completion. The [December 1 correction](docs/decisions/2026-12-01-practice-choice-and-minimal-tools.md) also makes ordinary numeric Math start with answer entry and collapsed supplementary tools, preserving any representation essential to the question.

Make the current profile's grade and learning difficulty explicit in the parent's learning settings. The ordinary child header shows the current explorer; switching explorers is a disclosed choice and learning configuration is a parent task. An unconfigured child starts conservatively; age or game progress must not infer a higher grade. Stretch varies challenge within the chosen ceiling. Preserve intentionally saved settings and prior learning evidence when introducing a clearer setup flow.

Keep Math and Language Arts evidence distinct. Preserve independent responses, hints, corrections, read-aloud support, interrupted tasks and delayed retrieval as different observations. A grade is a content ceiling, not a diagnosis. A supported answer is not unaided recall; listening is not independent reading; creative writing is not a single right/wrong response.

Computational thinking and active problem solving are intended opportunities, not automatically validated scores. Engineering tests, game performance, clicks and session length do not prove mastery, intelligence, emotions or learning gains. Product thresholds require calibration and appropriate real-use evidence before stronger claims. See [Math](docs/adaptive-math/README.md), [Language Arts](docs/adaptive-language/README.md) and [coaching evidence boundaries](docs/design-coach/GOLD_STANDARD.md).

### Parent reporting follows the evidence

The [parent area](docs/parent-progress/README.md) should help a parent see what happened, inspect the supporting example, and choose a useful next step. Keep Math, Language Arts, Computational Thinking and Problem Solving distinct. Clearly separate recent retained records from accumulated skill history, and observed task performance from standards coverage or validated assessment results. Unknown evidence is not a deficit; recorded help is context for teaching. Explain connections to familiar products and frameworks without converting scores or implying an overall grade level. Recommendations and exports must remain profile-specific and grounded in existing records. See the [parent reporting decision](docs/decisions/2026-11-19-parent-evidence-reporting.md).

## Child destinations and visual standard

The [November 25 modernization decision](docs/decisions/2026-11-25-child-experience-modernization.md) consolidates the child mental model: **My Games → Invent a game → play and improve → My Journey**. **My Art** holds drawings and **Creative Studio** offers Make a scene, Rebuild a scene and Try an experiment. Notifications retains one continuation authority. My Journey gathers Pals, lifetime gems, achievements and maker progression. Children open **Practice** directly from My Games or Menu to practice Math and English at their grown-up's settings. Creative practice also links to the existing scene and experiment flows. [Navigation decision](docs/decisions/2026-11-25-journey-cards-and-starter-pals.md)

**The existing Art Studio establishes the visual quality standard for Jems landing pages.** Preserve its artwork and illustrated character while sharing navy headings, purple emphasis, soft gradients, readable white action cards and purposeful whitespace. A child's ordinary home keeps one hero action, then My Journey / My Art / Creative Studio / Practice, meaningful continuation, Ready to Play jems and My jems. Existing first-character onboarding remains creation-first.

The owner's [December 1 mobile review](docs/decisions/2026-12-01-progressive-child-interface.md) extends the minimum necessary default across child surfaces. Show the current task, essential content, one clear next action and a visible exit. Reveal supplementary tools, help and administration on demand. Shared actions use consistent readable type, borders and a blue-to-purple primary treatment; My Art makes Draw here the first action. Math and English apply the same hierarchy without hiding essential pictures, passages, errors or recovery. A held game control must play the game without invoking text selection.

## 7. The experience must work across devices and retain its identity

Follow [Child interface: clear at six](docs/brand/CHILD_INTERFACE.md): remove redundant reading load, keep visible child labels at least 18px and main instructions at 20px, and check foreground/background contrast in the actual composed task and its help/error states. Question screens lead with the actual question; assessment interpretation belongs in parent reporting. Optional reading uses a deliberately chosen warm female local voice with truthful availability and immediate cancellation. Device audio quality remains a separate acceptance check.

Tablet/touch use and desktop/keyboard/mouse use are first-class product targets. Controls, layouts, voice recovery, focus, pause/resume and saved versions need evidence on the intended devices. A desktop screenshot or simulated mobile viewport does not establish actual tablet reliability. Preserve readable text, accessible targets, keyboard operation and reduced-motion behavior.

The brand is lowercase **jems**. Preserve the approved gem/wrench mark and wordmark; use the supplied assets and documented palette rather than inventing a replacement logo. The host's supporting characters, banners and rewards should form a coherent visual family. Child-created game worlds can have distinct styles; host brand consistency must not flatten their creative choices into one house look. Keep learning and grown-up surfaces calm and legible. Do not describe reconstructed assets as certified masters without the required visual review. See [brand standards](docs/brand/README.md) and [journey acceptance](docs/child-journey/acceptance.md).

The making journey uses a bright white illustrated page, short labels, and two equally capable character choices that evolve across **Gem Maker → Gem Cutter → Gem Polisher → Gem Master**. Once chosen, only that player’s human maker appears in the host’s profile, banners, journey cards and earned celebrations. Before selection, use neutral gem imagery outside the explicit two-character chooser. Changing the character must update those surfaces without resetting work, changing earned ranks or replaying rewards. Gem Pals, the separate Gem brand helper and children’s own game artwork retain their identities. The choices are cosmetic; do not label or store gender. Show the earned level separately from previews of future artwork. Popups celebrate a durably saved making transition without blocking play, taking focus, or replaying on reload/profile changes.

Making progress comes from saved child-authored design evidence, real experiments, the child's linked reflection, and explicit Keep of that same experiment. It is separate from learning assessment, game scores and provider activity. The initial Gem Master rule is three distinct polished projects, an implementation threshold rather than a calibrated measure of ability. Retained work remains the authority for maker rank: archives preserve evidence, while erasing required evidence removes its dependent credit. See the [detailed evidence contract](docs/brand/GEM_PROGRESS.md) and [making-journey decision](docs/decisions/0008-cosmetic-making-journey.md).

The shared [Rewards experience](docs/rewards/README.md) adds nonspendable lifetime gems from trusted, durably saved learning completions, qualifying developed games, scene challenges and documented milestones. The same completion reward applies with appropriate assistance; do not incentivize avoiding help or claim that gems measure proficiency. Gems cannot buy the four maker ranks, and there is no additional XP level. Use one stable receipt per qualifying fact, recoverable source outboxes, explicit backup/reset semantics and isolated family/adult records. No automatic historical backfill, streak pressure, rankings, shop or cloud balance is introduced. Previously committed gems survive removal of individual source evidence; explicit profile/family erasure and backup replacement remain separate actions.

### Companions make progress useful and playful

[Jem Pals](docs/pals/README.md) provide an earned collection, visible growth, short funny reactions and characters children can immediately use in editable scenes. Navi and Nook offer equally useful free starter choices; the approved roster becomes available at transparent lifetime-gem targets. The [current roster decision](docs/decisions/2026-11-25-journey-cards-and-starter-pals.md) retires Luma and Zippa and preserves the existing art and progression of the 22 active Pals. Collecting does not spend gems. Growth follows completed activities while that Pal is taken along, with no reward for tapping a portrait, waiting or keeping the app open. There are exactly two forms, Base and Grown. [The compatibility policy](docs/decisions/0013-two-form-pals-and-current-main.md) preserves the first earned transition at five adventures and all original receipts; it does not infer a numerical threshold from artwork approval.

Use clear goals, anticipation, expressive personalities and creative utility to encourage return visits. Avoid paid luck, subscription pressure, disappearing companions, care chores, lost-progress threats and guilt about taking breaks. A funny line should respond to something the child did, stay brief, and never ridicule a mistake or claim the Pal needs the child emotionally. Parent controls can hide appearances and encouragement without reducing earned growth.

Pals remain separate from the Gem brand helper and the Spark/Nova maker choices. A Pal can delegate to an existing host hint, retaining recorded assistance; it cannot grade answers, award currency, bypass a checkpoint or become an unbounded AI relationship. Editable Pal starter programs retain their starter attribution and do not prove independent coding ability. Use approved character artwork in the actual selection, collection, earned forms and new scenes. Original gem-token scene references remain readable for existing creations.

### Gem Pal character design

The [Gem Pal Studio method](docs/pals/STUDIO.md) governs companion artwork: invent purposeful gem anatomy from useful inspirations, give the Base a complete identity, and develop one recognizable Grown form through meaningful changes in structure or movement. The current art scope is two total forms and one transition; it is separate from the four maker ranks and any runtime earning thresholds. Preserve exact selected references across edits, one character per individual profile, and form-specific anatomy during expressions. Art approval, expression approval, animation compatibility and in-game acceptance remain distinct. [The accepted method](docs/decisions/2026-11-19-gem-pal-studio.md) makes this reusable in repository work; it does not establish that a companion collection or final art is integrated.

## 8. Truth, privacy and ownership are part of the product

The [December 7 adult-only synthetic DEV decision](docs/decisions/2026-12-07-adult-synthetic-dev-retention.md) permits standard provider retention solely for fabricated content in isolated DEV, subject to exact adult authorization and financial activation. No real child/family data is permitted in that exception; existing TEST and PROD premium ZDR and family protections remain unchanged.

Distinguish available local behavior, a real accepted remote job, an unavailable service and an unknown network outcome. Show grounded progress, never a fictitious ETA, generated game, saved result or successful deployment. A merge, image build, deployed service, activated capability and successful end-to-end journey are different facts.

Preserve deterministic identity, authorization, spending, isolation and version controls while improving convenience. Keep family data, transcripts, recordings, drawings, credentials and signed private URLs out of public repository examples and logs. Do not invent consent or provider privacy approval. A new feature, brand change or research result does not itself authorize unrelated data processing, spending or public sharing. Existing applicable owner authorization must be carried forward accurately.

For the accepted temporary development scope, the adult profile lives on the existing site and its authenticated switch makes approved AI tools available directly. Keep a permanent **Menu → Grown-ups → Private parent session** entry that explains missing connection, disabled testing, required approval or current access. Its visibility grants no authority. Keep adult test work separate from child profiles and retain server authorization; a profile label is not evidence of consent or age. Conversation, game building and dictation each report their actual availability. [ADR0005](docs/decisions/0005-temporary-adult-profile.md) records the owner's one-site requirement, temporary scope and removal condition. It does not change the child's Send, Build, Keep or learning contracts.

## 9. Fast development requires visible acceptance and stable release

The owner should develop Jems as a product without administering its infrastructure. Follow [DEV → TEST → PROD](docs/development/DEV-TEST-PROD.md): independent private PR previews, one permanent integrated TEST website, and exact tested-release approval before the existing controlled production promotion. Ordinary merges do not imply production deployment. Keep synthetic and real-provider evidence, automated results, owner visual judgment, observed play and learning effectiveness distinct.

## Changing this doctrine

Update the affected principle and its linked detailed contract in the same PR as a material behavior change. Record a consequential choice and its source in [a decision record](docs/decisions/README.md). Distinguish an owner decision, a research hypothesis and an implementation observation. Automated maintenance may flag conflicts and stale evidence; it must not silently rewrite product intent or turn a proposal into an accepted decision.

## Pre-K through Grade 4

Parents explicitly select Pre-K, Kindergarten or Grades 1–4. Pre-K and Kindergarten use illustrated, audio-led play and local visual coding. Creating an AI game requires a grown-up handoff and separately authorized family processing. The child's selected grade sets a learning ceiling across subjects and Stretch. Reading access, game difficulty, adult access and provider permissions each retain their own controls.
