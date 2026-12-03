# Authenticated DEV and TEST service definitions

The build file packages the real private application and the keyless gateway. The separate preview uses the existing preview Dockerfile. Neither recipe publishes an image. The existing environment controller owns deployment identity, exact-source check resolution, TEST acceptance and the owner release record.

The final gateway stage copies the exact shared About content and bounded artwork
parser dependencies in addition to the built private frontend. Source present in
the builder stage is not automatically available to the runtime. The family
image retains the ordinary keyless gateway's provider exclusions and does not add
Chromium, the native replay entry or raw stamp sources. Native validation still
requires its separately selected runtime and release gates.

`tests/artwork-packaging.test.ts` projects the declared final-stage source copies
and builder removals into a temporary directory, then imports the gateway with
Node and checks its transitive imports. The test uses installed dependencies and
does not build the frontend or claim container isolation. The existing Service
image packaging workflow separately builds the actual multistage image and
imports it as its non-root user with networking disabled.

A release engineer supplies a private JSON descriptor to `node scripts/beta/prepare-hosting.mjs descriptor.json empty-directory`. It emits three Cloud Run service manifests and a Compute URL map. This command has no cloud client. DEV and TEST each need their own dedicated nonproduction data and credentials. Service names and runtime principals must be distinct. Each approved Secret Manager version is numeric. Set the beta configuration and the household configuration on their respective service only. Projected GitHub App keys can reuse the existing private configuration loader. Never put a signing key, passphrase or provider credential in the descriptor.

```json
{
  "environment":"dev","project":"example-jems-dev","projectNumber":"123456789","region":"us-east5",
  "hub":"workshop.dev.example","preview":"games.dev.example","household":"owner.dev.example",
  "gatewayImage":"us-east5-docker.pkg.dev/example-jems-dev/registry/gateway@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "previewImage":"us-east5-docker.pkg.dev/example-jems-dev/registry/preview@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "services":{
    "gateway":{"name":"jems-dev-gateway","identity":"gw-runtime@example-jems-dev.iam.gserviceaccount.com","secret":"dev-gateway-settings","version":"1"},
    "preview":{"name":"jems-dev-preview","identity":"preview-runtime@example-jems-dev.iam.gserviceaccount.com","secret":"dev-preview-settings","version":"1"},
    "household":{"name":"jems-dev-household","identity":"owner-runtime@example-jems-dev.iam.gserviceaccount.com","secret":"dev-owner-settings","version":"1"}
  },
  "backends":{"deny":"dev-deny","gateway":"dev-hub","management":"dev-operator-iap","preview":"dev-preview","household":"dev-household-iap","machine":"dev-machine"}
}
```

The default backend must deny all unknown hosts. Management and the entire household frontend require IAP on separately identified backends. Set the signed audience to the corresponding backend ID and pin the intended Google subject. Use an independent household subject as applicable. The two household machine paths continue to verify their own OIDC tokens. Disable Cloud CDN for every private path, direct run.app URLs, origin rewrites and any alternate backend that can serve the application. The wildcard certificate covers one family-host label under the hub. The preview has a separate hostname and a separate read-only runtime principal. Keep Secret Manager and object permissions scoped to the runtime operation. The erasure processor uses a fourth identity outside the three web services.

The sample intentionally uses synthetic names and digest values. The owner activation checklist covers load balancer, identity, private bucket, signing materials, effective configuration, exact image read-back and route acceptance. [Activation checklist](../../../docs/family-beta/ACTIVATION.md)

For the opt-in protected household, the preview configuration can include a householdViewer containing exactly workspace, familyId, appOrigin and a distinct household previewKey. Verify the original household workspace and private object permissions before adding that entry. The beta gateway key cannot authorize a household preview. With the entry absent the viewer refuses household requests.

## Protected controller release record

Set the reviewed, metadata-only JSON as JEMS_FAMILY_DEV_RELEASE or JEMS_FAMILY_TEST_RELEASE on the existing protected jems-nonproduction environment. It contains source (full application SHA), pr (DEV number only), descriptor (the schema above), and builds with gateway and preview keys. Each build record contains id and trigger, both full Cloud Build UUIDs. The protected trigger must identify the original repository and exact source in its immutable build result, and produce the selected image digest. Verification requires resolved Git provenance for the canonical repository or a resolved RepoSource commit from the reviewed GitHub trigger for that repository. Cloud Build substitutions alone cannot establish the source. Other provenance formats need a reviewed adapter. The controller also checks the selected revision’s runtime identity, command, immutable mount, environment and resolved image digest. No secret value belongs in this record.

The verifier reads the existing cloud resources through workload federation. Staging can update the image on existing isolated services only after source, build, private ingress, mounted secret versions, IAP routing and current serving percentages match. It stages preview, gateway and household in order at zero traffic. The containing project, region and service names must agree with the nonproduction controller. The reviewed binding and URL map keep their own release approvals. [Owner workflow and acceptance sequence](../../../docs/family-beta/ACTIVATION.md)

Persistent DEV uses a dedicated two-service profile for its closed synthetic workshop. Its fixed project, exact family host, signed IAP subjects, named data plane and settings renderer are documented in [Private family workshop on persistent DEV](DEV.md).
