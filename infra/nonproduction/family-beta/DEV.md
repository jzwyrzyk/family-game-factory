# Private family workshop on persistent DEV

The existing family gateway serves the ordinary private application at `/play/`, the guardian area at `/grown-ups` and the separate preview at `/family-preview`. This DEV installation admits one synthetic family. Its application and preview each verify the IAP-signed identity of a privately designated adult. The family router still requires its own guardian, trusted device, learner scope and current consent. The ordinary bundle receives its early-grade setting on the authenticated play page. Parent-guided processing still requires supervisor and provider authority.

## Prepare service and settings artifacts

Use a private descriptor with the following metadata. The existing hosting command accepts the persistent DEV profile by its exact project and number. The dedicated configuration uses the checked-in target and the two existing family service recipes. [Target](../../../server/beta/dev-family-target.mjs) · [Hosting preparer](../../../scripts/beta/prepare-hosting.mjs)

| Field | Reviewed input |
| --- | --- |
| `environment`, `project`, `projectNumber`, `region` | `dev`, `jems-jzw-dev`, `300049441641`, `us-east5` |
| `hub`, `preview`, `syntheticFamilyId` | Approved independent hostnames and one private v4 UUID. The third exact host is `f-<UUID>.<hub>`. |
| `gatewayImage`, `previewImage` | Distinct Artifact Registry image digests from the reviewed source in this project/region. The ordinary family gateway includes the frontend. Select the separately qualified native-art validation extension with the exact family gateway base when admitting native copies. |
| `services.gateway`, `services.preview` | For each role use service `jems-dev-family-<role>`, identity `<service>@jems-jzw-dev.iam.gserviceaccount.com`, Secret Manager name `<service>-settings` and an immutable numeric `version` string. |
| `backends`, `iapBackendIds` | Backend roles `deny`, `gateway`, `preview` map to `jems-dev-family-<role>`. Supply distinct observed numeric backend IDs as strings for both IAP audiences. |
| Optional `recoveryScheduler` | Set true only for an authorized recovery schedule. Add `backends.recovery` set to `jems-dev-family-recovery`. The signed machine endpoint is described below. |

Prepare locally from the repository root with the locked Node environment. These commands render files only. Place the output under a trusted private directory and supply separate, new destinations.

```sh
node scripts/beta/prepare-hosting.mjs "$DESCRIPTOR" "$SERVICE_OUTPUT"
node --import tsx scripts/beta/prepare-dev-settings.ts "$DESCRIPTOR" "$SOURCE_SHA" "$PRIVATE_INPUT" "$SETTINGS_OUTPUT"
```

The settings renderer takes an owner-only regular JSON file containing the existing distinct `sessionKey` and `previewKey`, `subject` for the reviewed adult, `operatorContact`, the operator passphrase `verifier` containing `salt` and `digest`, and the reviewed `continuity` configuration. Keep the same signing values across revisions. The renderer writes private gateway and preview settings and prints their digests. It generates no credentials. Provider evidence, worker pins, dispatch keys, paid activation and a real-family invitation have no input here. [Settings renderer](../../../scripts/beta/prepare-dev-settings.ts)

## Storage, admission and operations

Both services select the named `jems-dev-family` Firestore database and private `jems-jzw-dev-family-artifacts` bucket. The platform begins closed. On a protected, authenticated installation verify the existing household mapping requirement before enabling participation. Use the operator's normal reauthentication, exact `dev-fixture` contact reference, one-time invitation, parent pairing, participation notice and verification. The single-family guard refuses other contact references or another family. DEV's platform spending stop and zero monthly ceiling remain enforced.

For manual whole-workshop recovery, the reviewed continuity contract must include generated recovery and the supported storage domains. An operator must permit the domains for the family and the current guardian must grant them for the actual profiles. Native artwork copies have their own validation and notice. Test a fresh authorized device, a sibling, a denied device and revoked consent against the serving family release. [Parent and storage acceptance](../../../docs/family-beta/PRODUCTION-ACCEPTANCE.md)

For scheduled recovery, the approved scheduler identity is `jems-dev-family-scheduler@jems-jzw-dev.iam.gserviceaccount.com`. The dedicated gateway registers its exact hub origin as a Cloud Run token audience. Private invoker IAM remains enabled. The optional recovery backend forwards only the hub's `/v1/internal/dispatch` route. The application requires a POST, a Google-verified OIDC token for this audience and exact verified scheduler email. Browser cookies and Origin headers are rejected on that route. Scheduling reviews must cover the dedicated invoker and scheduler permission, bounds, negative tests, and actual readback. Set `continuity.backupSchedule` for ordinary scheduled recovery. For independent native artwork also enable the approved native-copy contract, and provide `artworkRecovery` with the distinct `jems-jzw-dev-family-recovery` bucket. Primary records, recovery objects and erasure exclusions require their respective least-privilege bindings. [Recovery](../../../docs/storage/ARTWORK-CONTINUITY.md)

The existing nonproduction family workflow is bound to its configured nonproduction project. Its identity cannot serve as a persistent DEV deployment approval. The persistent DEV operator must review the identities, private IAP membership, exact DNS and certificate, deny-default routing, Firestore and bucket isolation, settings versions, rollback and applicable cost controls. Existing services and hosted traffic have separate owners. Record actual source, rendered frontend, worker state, live revisions, configuration digests, consent and device evidence before claiming a qualified family release. Local fixtures, generated manifests, and zero-traffic staging each supply different evidence. [DEV delivery contract](../../../docs/development/DEV-EXPERIENCE-ACCEPTANCE.md)
