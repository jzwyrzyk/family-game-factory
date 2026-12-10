# Local preview foundation evidence

Observed November 23, 2026, 10:44 p.m. America/New_York (`2026-11-24T03:44Z`).

The [machine receipt](report.json) records **local disconnected browser validation**,
not a hosted or IAP-authenticated preview. A clean application build of main
`28fe3311036f8ef9f3bfc623c522432499c08113` was packaged by the new trusted wrapper.
The displayed PR106 number is a synthetic packaging input; it does not mean
PR106's source was built or deployed. No paid provider or production service was called.

Desktop (1400×960), tablet (820×1180) and phone (390×844) each passed 14 checks,
with zero runtime errors, failed resources or prohibited requests. Checks cover
navigation, menu dismissal, one real playable Factory interaction/recovery,
normal game exit and one synthetic local preference surviving reload.

The first run exposed the environment badge covering the game exit. The wrapper
now reserves a game row for its identity notice. The rerun used ordinary clicks;
no forced click or reduced assertion hid the obstruction. All nine retained PNGs
were captured from disposable synthetic contexts. [Phone game recovery](phone-game-recovery.png)
and [desktop home](desktop-home.png) show the corrected wrapper in context.

The report leaves `completeUatPassed:false`, `privateAccess:local-only-not-proven`
and the full backend/provider/device/owner acceptance gaps explicit. The local
run verified a stable manifest before/after; expected remote manifest pinning is
separately exercised by negative contracts and wired into the trusted workflow.
These captures are simulated viewports, not physical phone/tablet acceptance.

The current foundation also passed 96 Python environment tests, six JavaScript
browser guard tests, 191 existing production operations tests, actionlint, and
the unchanged regression partition check (40 commands, 26 suites, eight shards).
Terraform 1.9.8 provider validation passed with locked Google/Google Beta 7.46.2;
no authenticated plan or apply ran. The actual fixed Docker image built and its
server imported as a non-root user with networking disabled. These checks do
not establish live federation, deployment, IAP, full TEST or production promotion.

## Nonproduction site activation after #230

The protected controller selected the static TEST bundle for main `653a7e56ae05e443af419465be82a13325d9ff9f`, authenticated from GitHub, and reached service inspection. The image, source label, runtime identity, scaling and IAP flag passed. Environment comparison stopped with `RUNTIME_ENVIRONMENT_DRIFT` before the final IAM and browser checks. The run did not capture the live environment entries. [Deployment job](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46104696982/job/140854951803)

Cloud Run v1 defaults an omitted literal environment value to the empty string. TEST sets an empty `JEMS_PR_NUMBER`. The readback accepts a name-only entry for that exact variable on TEST. DEV still requires its numeric PR, and both lanes require the complete expected set of literal entries. The fixture checks omitted values, nulls, other names, nonempty values and secret references. Service-level access and a real browser request still require live evidence. [Cloud Run EnvVar](https://cloud.google.com/run/docs/reference/rest/v1/Container#EnvVar)

The #232 correction passed on protected main `3c064838c8db1c73bb149d506ce9ba76faab22f4`. The controller verified the TEST service, exact image and service-level policies and published revision `jems-test-00002-l27` in the environment directory. Both browser attempts stopped when Playwright closed a context with an authenticated request still in flight. The artifacts contained screenshots but no final report. [Deployment and browser attempts](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46107091422)

The browser verifier now takes the context offline, waits for active route handlers, then closes it. A local Chromium rehearsal held a synthetic authenticated request open during teardown, checked that a second request could not reach the server, and allowed the first handler to finish. The existing TEST build planner requalifies the exact protected source when the deployed browser verifier changes. A completed hosted report is still required for browser acceptance.

The #233 protected run verified the private TEST service and IAP policy at revision `jems-test-00003-frb`. Its receipt was written before retention tagging failed. GitHub skipped browser verification. Cloud SDK 594.0.0's Docker tag shortcut deletes an existing tag before recreating it. The repository writer has tag create, list and update permissions. The controller correction uses package tag updates in place, retains the last published digest for rollback, and reads both pointers back before publishing the directory entry. [Protected run](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46109947905)

## November 28 — narrow deployed browser evidence and later source change

On protected main `4aec7aa67129ca074671c3cc9e1ae7e23f679fd0`, [static TEST deployment and browser run 46112675847](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46112675847) passed. The [browser job](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46112675847/job/140880882604) reported `lane: deployed-disconnected-frontend-smoke`, `completeUatPassed: false`. [DEV #235 run 46149329389](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46149329389) passed the authenticated disconnected smoke on source `f418488ccb3bdbd996db13cc8d4525fef5083583`. The later [deployment job](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46153026439/job/141003817932) stopped with `SOURCE_CHANGED_DURING_DEPLOYMENT`; browser verification was skipped. Neither establishes current serving identity or integrated TEST. Preserved from [prior maintenance review](https://github.com/jzwyrzyk/family-game-factory/blob/182cdb9a6c737b597cd46196d841acfb00d895e2/docs/development/evidence/README.md).

## November 30 — one-release static TEST hold observed

The protected-main merge `66daca7047b84ec1815d64519f85c922751087b9` is source integration only. [Controller run 46429871607](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46429871607) prepare returned `STATIC_TEST_HELD_FOR_DEV_ONLY_MERGE`; deploy, deployed-browser and all integrated TEST jobs skipped. [Delivery state](../../../DELIVERY-STATE.md) records the preceding static TEST deployment and persistent DEV readback separately. No new deployment or integrated TEST acceptance is inferred from a successful prepare job.

## December 1 — DEV promotion and next qualification

[Promotion 46638101334](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46638101334/job/142609836526) emitted `DEV_UPDATE_PROMOTED` for `05ca43500795fb185ecda9a401574a11deb96ace` with receipt generation `1796125923141968` and `authenticatedJourneysVerified: false`. [Controller 46658933488](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46658933488/job/142682859442) emitted `STATIC_TEST_HELD_FOR_DEV_ONLY_MERGE` on control merge `30ca2520`; all nine downstream jobs skipped. The #276 repair is not established as deployed. [Prior November 30 maintenance snapshot](https://github.com/jzwyrzyk/family-game-factory/blob/3896fc2227898b2b148be1fa34b7aede9ff2be26/DELIVERY-STATE.md) retains the earlier readback, integration and worker evidence at its original observation time.

## December 2 — historical checkpoint before #287 promotion

[PR #281](https://github.com/jzwyrzyk/family-game-factory/pull/281) merged as `969da4ea` after full PR qualification. [Main trusted-family](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46880799784) cancelled during WebKit transactional storage and complete recovery; [controller](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46880883045/job/143459296141) held TEST. [Last stable DEV promotion](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46765785411/job/143065978841) remains `df96ff7c` with authenticated journeys unverified. Historical preview and deployment evidence does not qualify the new source.

## December 3 — protected design source and corrected image plan

The [December 2 protected promotion](https://github.com/jzwyrzyk/family-game-factory/actions/runs/46959783097/job/143744225420) reported 4db5dbe5 promoted with authenticated journeys false. All 12 first main-push workflows on 8195a141 passed, including [WebKit synthetic family](https://github.com/jzwyrzyk/family-game-factory/actions/runs/47110449081) and [gap audit](https://github.com/jzwyrzyk/family-game-factory/actions/runs/47110449033) (expected missing-proof exit 2). The [image plan](https://github.com/jzwyrzyk/family-game-factory/actions/runs/47124169403) on 6cb2fae succeeded; build skipped. [TEST prepare](https://github.com/jzwyrzyk/family-game-factory/actions/runs/47124147241/job/144316921661) held deployment. No physical-device or new serving acceptance is implied.

## December 4 UTC — #292 serving observation and corrected successor CI

[Original #292 post-promotion inspection](https://github.com/jzwyrzyk/family-game-factory/actions/runs/47235920991/job/144714887470) reports `DEV_UPDATE_OBSERVED` and 100% traffic on all four candidate service revisions. The [corrected protected-main Arcade](https://github.com/jzwyrzyk/family-game-factory/actions/runs/47258590798) and [native synthetic recovery](https://github.com/jzwyrzyk/family-game-factory/actions/runs/47258590756) passed on fea6ad52. [Successor image plan](https://github.com/jzwyrzyk/family-game-factory/actions/runs/47260442688) passed with build skipped. [Delivery state](../../../DELIVERY-STATE.md) records the separate merge, deployment, activation and acceptance limits.

## December 5 UTC — #311 partial stage and protected recovery

[Image build 47385261757](https://github.com/jzwyrzyk/family-game-factory/actions/runs/47385261757) completed for `fea6ad52be801d78852a42770c817cfbd5dd9f00`. [Prepare 47427363060](https://github.com/jzwyrzyk/family-game-factory/actions/runs/47427363060/job/145371295959) returned `DEV_UPDATE_PREPARED`, generation `1796424270155484`, zero runtime mutations. [Stage 47441045445](https://github.com/jzwyrzyk/family-game-factory/actions/runs/47441045445/job/145418548226) returned `DEV_UPDATE_STOPPED` / `DEV_FEEDBACK_CONTROL_PR_CHANGED`, retry unauthorized. [Inspection 47449716440](https://github.com/jzwyrzyk/family-game-factory/actions/runs/47449716440/job/145448101800) recorded 100% baseline traffic for App, Gateway, Coach and Preview, partial zero-traffic staging and no completed stage or promotion object. #318 protected-main CI is green; [recovery stage 47529349656](https://github.com/jzwyrzyk/family-game-factory/actions/runs/47529349656) [stopped](https://github.com/jzwyrzyk/family-game-factory/actions/runs/47529349656/job/145702844022) at 14:31 UTC with `GITHUB_API_FAILED`, retry unauthorized, provider job skipped. Exact failing API and any writes after the earlier inspection are unknown; a new protected inspection is needed. No successful staging, promotion, financial activation or new device acceptance is inferred. [Current delivery state](../../../DELIVERY-STATE.md) and [operating contract](../../operations/DEV-RUNTIME-UPDATES.md) retain the full gates.
