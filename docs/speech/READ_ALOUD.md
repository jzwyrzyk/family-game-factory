# Child read-aloud

The November 21, 2026 owner request extends read-aloud across child interactions and asks for a sensible, caring young adult female voice. A speaker with **Read this to me** means listening; the separate microphone means dictation. Neither reading nor dictation sends a conversation or builds a game automatically.

Notifications uses the same speaker control on every current item. Unchanged polling preserves an active reader or gesture-required Play reading. Starting private dictation cancels global reading before microphone permission and immediately before recording, after the existing scope check. Saved-reply and current-question readers refuse to start while local/private dictation is active. A late permission result for a former profile releases its stream without cancelling the new profile's reader.

A second tap on **Cancel microphone** abandons a pending private microphone permission request. If the browser later supplies a stream, the adapter immediately releases its tracks. Leaving the page or backgrounding it also cancels on-device recognition; returning to the same project keeps the previous reply available for an explicit read. Dictation preserves the typed draft when the combined text exceeds the composer limit and tells the child how to try again.

## Shared behavior

`src/speech/read-aloud-control.ts` supplies a visible control, a **Stop reading** state, a short unavailable notice and the common narrator. The control remains discoverable when voices are absent; missing browser support does not remove the written text or pretend audio started.

The shared narrator cancels pending voice discovery, availability checks, synthesis requests and playback on a replacement read, navigation, profile changes, page hiding or disposal. If a mobile browser requires another tap after downloading audio, **Play reading** resumes the same transient audio without another synthesis request or charge. A device voice denied after asynchronous status/voice discovery likewise retains the selected text for a gesture-bound retry, without another network request. Natural audio object URLs are revoked on completion or cancellation. A stale result cannot begin playing in another child’s context. A refused natural synthesis is not retried or silently replayed through another provider.

| Surface | Content read |
| --- | --- |
| Chat | The selected saved helper message; the persistent composer button reads the most recent reply, including after reopening a conversation |
| Math | Current question and displayed choices; separate control for the revealed hint or worked example |
| English | Current passage, question and displayed choices; separate control for revealed help |
| Game help | The actual native/generated host instructions and controls shown in Help |
| Idea Workshop | Current authored reasoning directions and any already revealed hint, with the same Read / Stop / Play recovery and actual-start access-support rule |
| Creation Studio | Persistent reading toolbar for current directions, scene challenge, visible hint or scene-check feedback; a control remains available inside the character picker |
| Grown-ups | Explicit Jems voice preview with displayed natural/device mode; separate preview and selection of an eligible installed device backup voice |

Math question narration supplies access to the wording without computing or revealing an answer and does not add a mathematical hint. English has a neutral direction reader and an explicit Read with me path for assessed material. Record listening support for the latter at actual playback. Early device-only prompt delivery follows the existing completion and grown-up fallback rules. Narrating an already revealed hint does not remove the hint’s assistance history. Creator directions do not award learning credit.

## Voice policy and limits

When configured, the narrator checks the existing private narration route’s status before sending any text. The optional natural-voice service is a separate runtime capability, off until its server approval and provider settings are enabled. Its authenticated transport and server rules remain authoritative; a client voice preference cannot authorize it.

The automatic local backup uses known female English voices with `localService=true`, prefers variants identified as natural/enhanced/premium, and preserves the voice’s original pitch. Automatic selection excludes known legacy robotic voices such as Zira. A grown-up may explicitly preview and select an installed local English voice, including basic or generically named device voices that the automatic policy cannot identify. Remote voices and voices with unknown locality remain excluded even when a preference names them. The browser provides no standardized gender, quality, age or emotion metadata; names are selection hints, not proof of voice quality.

**Reading voice** in Grown-ups stores the selected local fallback voice only on that browser. It has no child content, adds no profile migration, and does not change learning difficulty. The device-voice preview is strictly device-only; **Preview Jems voice** uses the same status-gated route as child read-aloud and reports the actual selected mode. An installed voice disappearing falls back to an eligible automatic voice, with a notice in the settings panel; without one, the grown-up chooses an available local voice. The December 1 correction names the actual automatic voice, shows an explicit selection prompt when only opt-in voices exist, and explains when the browser reports no local English voices. Device Preview stays unavailable until there is a usable selection, and delayed voice discovery refreshes that state without playing audio. A failed Jems preview distinguishes unavailable natural narration from a device playback failure; it never enables or retries a paid capability.

The natural route accepts at most 2,000 characters and 4,000 UTF-8 bytes in one explicit read. Longer content is read completely with an eligible device voice; the client does not truncate it or turn one tap into several metered requests. If no eligible voice exists, it reports unavailability and leaves the text visible.

Creative Studio embeds two short recordings for its fixed welcome and starter chooser. They play on an explicit tap, including in a disconnected preview or on a device without an installed voice. The regular web build, standalone UI review and protected family coding bundle use the same clips. When a Pre-K or Kindergarten child reads scene instructions, the character picker or the World editor, the reader uses the current profile’s device-only policy. If the device has no eligible voice for those words, the controls show the grown-up reading fallback. Recordings were synthesized locally from authored text using Kokoro 82M v1.0 ONNX (revision `1939ad2a8e416c0acfeecc08a694d14ef25f2231`, Apache-2.0), the `af_heart` voice and `kokoro-js` 1.2.1. [Model provenance](https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/tree/1939ad2a8e416c0acfeecc08a694d14ef25f2231)

## Validation boundary

Narrator units cover explicit start/stop, delayed voice discovery, quality ordering, local-only preview, status-before-text, late/cancelled results, actual media-start evidence, object URL cleanup and no replay after failure. Math/English browser cases cover the rendered controls, ordinary keyboard order and evidence behavior. Production browser/physical-device acceptance and a listening review of the intended natural voice remain separate from synthetic audio tests.

Early activities select device-only prompt narration after browser activation. Replay, stop and mute use the existing lifecycle. Playback completion opens the answer interaction. A grown-up can read the displayed instruction if playback fails and explicitly record support. Early printed target words and answer choices stay out of the narration text.
