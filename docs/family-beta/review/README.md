# Synthetic parent experience review

These five Chromium captures document the November 28, 2026 parent/account/privacy/support draft. The four Parent Center images are byte-identical copies from the final Chromium run on built runtime source `1a4c6e705e1fa8a1ef272dc81216a8b64781d332`. The operator image retains its separately recorded earlier run from the implementation worktree based on PR #226 source `632018d1c54501f1e1d392d45bc146cf96cdec2a`; its operator source was unchanged in the final runtime. They use synthetic profiles, requests, original artwork and operator references. `operator@example.invalid` is a deliberately non-deliverable fixture address. No real child's information, guardian credential, device proof or live support record is included.

The images show actual application controls. The parent journey uses the built generic/private-family applications and a real in-memory family backend with fixture TLS transport. The operator journey uses the existing management console with synthetic IAP identity and operator-passphrase checks. Neither fixture represents deployed family acceptance or a working external support mailbox.

| Capture | View and review purpose |
| --- | --- |
| [Family on phone](family-phone.png) | 390×844 viewport, full page. A readable shared header, five parent sections, child-specific controls and one-guardian explanation. |
| [Privacy and data on desktop](privacy-desktop.png) | 1280×900 viewport, full page. Distinct creation/summary/recovery/account data choices, full-width recovery disclosure, family-wide processing scope and request history. |
| [Request history and remaining scope](request-history.png) | Actual request-history element at desktop width. A child-scoped case is closed **without completion**, with the synthetic operator response and remaining-device coverage visible. |
| [Child concern and adult handoff](child-concern.png) | 1280×900 viewport, full page. Safe exit, short computer-helper explanation, device-only read-aloud and a For parents handoff. This action sends no report or child content. |
| [Operator review](operator-request-review.png) | Actual expanded request card in a 768×1024 viewport. Parent-visible response, opaque evidence reference, six coverage categories and explicit outcome controls. The unsafe-looking text is a literal escaping fixture. |

## Reproduction and limits

Committed machine-readable receipts preserve the observed scope:

- [Parent Center in Chromium](parent-center-chromium.json) and [Parent Center in WebKit](parent-center-webkit.json): four stages each, built application source `1a4c6e705e1fa8a1ef272dc81216a8b64781d332`.
- [Standalone smoke](standalone-smoke.json) and [standalone integration](standalone-integration.json): source checkpoint `c0253960eba7c3bfb68a90bf7d0a82dcc5862b71`, 16 page destinations, four viewports, no recorded overflow, browser exception or external request; real synthetic coding, art and parent/device interactions. These two receipts alone do not represent the separate learning zoom/fullscreen or design-system checks.

The operation/review-tool changes from the application checkpoint to the standalone checkpoint do not change `src`, `server`, `public`, the entry HTML, Vite configuration or the family build script. The final PR identifies its test/documentation checkpoint separately; compare material inputs before reusing a receipt.

### Other executed validation

| Check | Observed result and scope |
| --- | --- |
| Application units | 707 passed against the parent runtime. Includes access expiry/revocation, backup inventory and retained application contracts. |
| Family backend contracts | 73 passed, including scoped requests, operator outcomes, approved export identity and preserved bounded Make together grants after parent management locks. |
| Existing parent reports | Passed empty/read-only/keyboard cases and desktop, tablet, phone and 320px views; preserves filters, original evidence, summaries, settings, sibling separation and reload. |
| Learning integration | All 12 journeys passed after changing obsolete parent-entry fixtures. The raw damaged-record export still preserves exact original bytes after Parent Mode opens. |
| Existing browser consumers | Focused learning/profile/readability, homepage, journeys, live remix, rewards, Pals, brand, creation recovery, privacy, Adult and storage checks passed. Their existing assertions are retained; new access controls are exercised through the real parent entry or explicitly isolated transport fixtures. |
| Family entry and history | Chromium and WebKit entry/Back stages passed. The targeted receipt is explicitly partial; it does not claim all family-browser stages ran in this invocation. |
| CI and documentation contracts | 122 CI-policy tests and 18 documentation-checker tests passed. These are policy/checker tests, separate from final documentation review and hosted integration. |
| Design system | Static design check and four contract tests passed. The rendered gallery passed four viewports, touch targets, keyboard/dialog behavior, text contrast and six production template consumers. |
| Standalone learning zoom/fullscreen | Hosted `review:test` on source `f3a635b61e97dded271a53de93aad9a0b720a17b` passed actual 150% browser zoom and native fullscreen in [run 46222464357](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46222464357). The local full command remains environment-blocked: headless shell lacks the settings page, and full Chromium cannot open its required process socket. No assertion was removed or skipped. |

The initial broad editing loop found obsolete parent navigation in existing learning fixtures. Those consumers were updated and their focused journeys passed; the final broader rerun and hosted prospective-merge checks are reported in the PR. Earlier standalone smoke also lost its renderer during a capture; the unchanged full smoke rerun passed, and the test now preserves the original error even if a diagnostic screenshot fails. These results are source/fixture evidence, with no live provider or deployment implied.

The first hosted candidate `f3a635b61e97dded271a53de93aad9a0b720a17b` exposed three more obsolete fixture assumptions. The coach HTTP test fabricated a parent by changing a designer's role; it now uses a live synthetic device/current parent version and additionally rejects a locked proof copied into the play cookie. The native menu test expected the old final focusable item; it now asserts the new concern action is visible and preserves focus wrapping in both directions. Application migration opened old Parent settings directly to reach recovery; both source and destination now use the actual parent entry and Privacy recovery disclosure. The complete focused HTTP/navigation checks and migration assertions in Chromium and WebKit passed after those corrections. No application, server, artwork or build code changed in this correction.

The first [security run](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46222464440) passed the new joined parent/backup step in both engines and subsequent WebKit storage/recovery, but its two application-migration fixture failures prevented overall success. The first [Arcade run](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46222464389) passed 12 of 14 regression shards; the coach and menu fixture failures correctly blocked its aggregate evidence. Follow [PR #245 checks](https://github.com/jzwyrzyk/family-game-factory/pull/245/checks) for the final published correction instead of treating those first attempts as an overall pass.

The sources are [Parent Center browser](../../../tests/parent-center-browser.ts), its [synthetic family fixture](../../../tests/parent-center-fixture.ts), and the [operator browser](../../../tests/beta-operator-browser.ts). Rebuild the generic and private-family outputs before running their respective suites. The Parent Center run writes its machine-readable result and additional captures under `test-results/parent-center/`; the operator suite writes under `test-results/family-beta/`.

The same four Parent Center stages also passed on built runtime source `1a4c6e705e1fa8a1ef272dc81216a8b64781d332` in Playwright Chromium and WebKit 26.0. Set `PARENT_CENTER_BROWSER=webkit` to run the unchanged assertions in WebKit; its receipt and captures use `test-results/parent-center-webkit/` and leave these five review images unchanged. The [review evidence](../PARENT-EXPERIENCE-REVIEW.md) records the local host-library-index workaround required for that run. WebKit phone and tablet captures were visually inspected for readable wrapping and intact form controls.

The later branch checkpoint `c0253960eba7c3bfb68a90bf7d0a82dcc5862b71` includes the current upstream operations reconciliation and standalone review-test diagnostics. A source comparison with `1a4c6e705e1fa8a1ef272dc81216a8b64781d332` shows unchanged application, server, public art and application-build inputs. The browser receipts identify that tested runtime; the later release-workflow, test and documentation commits retain their own validation records.

The full-page captures extend beyond the stated viewport. Fixed navigation and the modal backdrop appear at their viewport positions in those images; the additional page area is included to review content and scrolling, not to represent one physical screen.

The tests deliberately inject lost/delayed HTTP responses to verify retry and relocking. The delayed child-handoff case waits for the real original save method, then holds only its completion; it does not replace the save or fabricate success. Original bytes are read back through the app's owner/hash-checked artwork loader.

The final PR/CI evidence must identify the exact candidate tested. These draft captures and synthetic Chromium/WebKit runs do not establish legal/operator/provider readiness, fulfilled real child or family deletion, an external contact/secure-delivery procedure, screen-reader conformance, or physical iPad/Safari and audio/touch acceptance. Whole-family erasure removes the in-account request ledger; its final response is handled through the separately verified contact process. See the [finding disposition and acceptance evidence](../PARENT-EXPERIENCE-REVIEW.md).
