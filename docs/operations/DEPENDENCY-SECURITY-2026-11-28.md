# Dependency security qualification — November 28, 2026 (America/New_York)

This source-only change updates three direct dependencies and their required
transitive graph. It does not activate a provider, change cloud configuration,
alter saved formats or establish production acceptance. The inspected application
base is `33ae458`, with the separately owned gateway packaging correction
`f065ed37b914c3382d898c2455c71d84f9bc0dd2` applied for the closure recheck.

## Selected versions

| Direct dependency | Previous lock | Qualified lock | Reason |
| --- | --- | --- | --- |
| `vite` | 6.4.1 | 6.4.6 | Remain on Vite 6 and include the maintained patch fixes. Version 6.4.4 alone is insufficient: its query-based `server.fs.deny` bypass was fixed in 6.4.5. Version 6.4.6 also fixes virtual-module ID escaping. |
| `@google-cloud/firestore` | 7.11.6 | 9.4.1 | Replace the affected Google client dependency graph with the Node 22 client line. |
| `@google-cloud/storage` | 7.16.0 | 8.4.0 | The Node 22 client line removes the old HTTP clients that retained vulnerable UUID versions. Preserve the existing exact direct pin rather than broadening its version policy. |

The original full `npm audit` reported nine vulnerable package entries: one high,
seven moderate and one low. These are dependency-graph entries, not nine separate
demonstrated application exploits. The final full audit reports **zero** at every
severity. Neither an override nor an audit exclusion is used. Google clients are
listed under development dependencies but are installed and used by the server
images; an `--omit=dev` audit would miss that runtime surface.

The smaller intermediate upgrade was checked and rejected. Storage 7.22.0 still
resolved `gaxios@6.7.1`, `teeny-request@9.0.0` and `uuid@9.0.1`. Firestore 8.7.1
removed the old UUID path but resolved an affected
`google-gax@5.0.8` → `rimraf` → `glob`/`minimatch` graph. The selected lock contains
no UUID, rimraf, glob or minimatch package. It resolves `fast-xml-parser@5.12.1`,
above the affected stop-node parser range.

Primary references reviewed:

- [Vite 6.4.6 changelog](https://github.com/vitejs/vite/blob/v6.4.6/packages/vite/CHANGELOG.md) and [the 6.4.4 query bypass advisory](https://github.com/vitejs/vite/security/advisories/GHSA-8g5g-mxqh-grgj).
- [UUID output-buffer bounds advisory](https://github.com/uuidjs/uuid/security/advisories/GHSA-w5hq-g745-h8pq). Its affected methods and external-buffer conditions are not evidence that this application's SDK usage was exploitable.
- [XML stop-node scanning advisory](https://github.com/NaturalIntelligence/fast-xml-parser/security/advisories/GHSA-474x-hrwr-fgx4).
- [Firestore release and migration notes](https://github.com/googleapis/google-cloud-node/blob/firestore-v9.4.1/handwritten/firestore/CHANGELOG.md). Version 8 changes typed field-data treatment of methods and raises the minimum runtime to Node 18; version 9 raises it to Node 22 and separates generated API clients from the handwritten wrapper.
- [Storage release and migration notes](https://github.com/googleapis/google-cloud-node/blob/storage-v8.4.0/handwritten/storage/CHANGELOG.md). Version 8 raises the minimum runtime to Node 22; its patch/minor releases update the corresponding transport and authentication clients.

## Compatibility review

The application uses server-side Firestore constructors, explicit TEST database
binding, document/query reads, ordered pagination, transactions, conditional
creation, batches and recursive deletion. It does not use the newly introduced
pipeline/query language or import an embedded generated Firestore client. Stored
values are ordinary application records. The installed types accept the existing
calls without source changes.

The GCS adapters retain workspace-scoped content-addressed objects, immutable
`ifGenerationMatch: 0` writes, bounded reads and SHA-256 verification. Privacy
erasure still pages object generations and uses generation-conditional deletion;
the independent artwork erasure journal remains outside the removable workspace
prefix. No public ACL, signed URL, credential source or bucket setting is added.

The selected Google packages require Node 22, matching the current server Docker
images and trusted-device workflow. Local qualification used the official
**Node 22.23.5** Linux x64 distribution, verified against its published SHA-256:
`cdeb8670a0c81f51b4dc4ac61919f9b1ad917b304bf8221eb939570663d240f8`.
Installation used `npm ci --ignore-scripts --no-audit --no-fund` in an independent
worktree, followed by the full audit. No shared installation was modified.

The existing lock already contains the unused Planck testbed peer
`stage-js@1.0.2`, whose package metadata declares Node >=24. Its bytes and version
are unchanged. Node 22 installation emits that pre-existing engine warning;
application typecheck/build and the scoped runtime checks succeed. Neither the
application source nor `planck/dist/planck.js` imports Stage. This finding is not
counted as fixed by the three security updates.

## Observed checks and required integration gate

All commands below ran under Node 22.23.5 with the selected lock:

```sh
npm ci --ignore-scripts --no-audit --no-fund
npm audit --json
npm run build
npm run build:family-beta
node scripts/beta/build.mjs --early-preview
node --import tsx --test tests/artifact-storage.test.ts tests/storage-continuity.test.ts tests/storage-backup.test.ts tests/storage-recovery-scheduler.test.ts tests/beta-tenancy.test.ts tests/beta-privacy-completion.test.ts tests/artwork-independent-recovery.test.ts
node --import tsx --test tests/beta-release.test.ts
node --import tsx --test tests/artwork-packaging.test.ts
node scripts/beta/test-emulator.mjs /path/to/cloud-firestore-emulator-v1.19.8.jar
```

Typecheck and all three builds passed. The focused storage, tenancy, privacy and
independent recovery fixtures passed 28 tests; release and database-binding
fixtures passed eight. Existing nonblocking bundle-size and mixed import warnings
remain.

The existing emulator gate passed with the repository's checksum-pinned Firestore
1.19.8 JAR (`9d43599ed6151199e8d604dc87fac51218e49e5f3a48519b1ae560bbe5e3382d`).
It exercised the real installed SDK against loopback, including independent family
authorization, competing global reservations and settlement, CAS contention,
atomic feed/current indexes, idempotent receipts, consent/device revocation and
interrupted restore barriers. This is local emulator evidence; no live Firestore
instance, IAM policy, ADC federation or production data was accessed.

A disposable loopback HTTP fixture also exercised the real Storage 8.4.0 SDK
through the production `GcsPrivateArtifacts` and `GcsArtworkErasureJournal`
adapters. Its 13 requests verified exact multipart bytes with CRC32C, immutable
write preconditions, existing-object 412 verification, bounded ranged reads,
tamper rejection, the terminal independent erasure marker, paged version listing
and generation-conditional deletion. Authentication was explicitly disabled only
for that custom loopback endpoint. This does not establish live GCS or IAM
acceptance. Local evidence is retained as
`test-results/dependency-gcs-sdk.cjs` and `test-results/dependency-gcs-sdk.log`.

The separate `tests/artwork-packaging.test.ts` closure check first exposed an
existing source gap at the inspected base: the gateway imported
`src/brand/about-jems.ts` without including it in its exact Docker copy/context
list. The integration owner supplied the separate packaging correction identified
above. **The closure recheck passed under Node 22 and the updated lock**, covering
the gateway, preview, bounded artwork parser and native replay inputs. The preview
does not import About and needs no corresponding file addition.

The existing trusted-device workflow already selects family-beta checks when
either package file changes, uses Node 22, and runs the exact pinned emulator
gate. Its unit entry point includes the GCS artifact contracts. No extra workflow
or weakened gate is needed. `check:changed -- --base 33ae458 --plan` selects the
broader shared-dependency regression; the integration owner must run the complete
required checks on the final combined source and lock. Clean audit/build/fixtures
do not replace that run, live environment qualification or release approval.

`docs:check` still reports the combined candidate's pending registry work: three
unmapped Docker source paths and ten outdated source-review records. It reports no
broken registered local links. That shared registry belongs to integration; this
dependency change does not refresh unrelated fingerprints to hide those errors.
