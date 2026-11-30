# myjems.com public front door and origin cutover

Status: implemented preparation, not applied infrastructure. This document does
not establish present DNS, certificate, IAM or service state. The production
target is `myjems.com`; `www` redirects to the apex. The private family entrance
is `app.myjems.com`, workshops are under that hub, and preview/household services
use sibling hosts. Existing TEST delegation and mail records remain intact.

## Public artifact

`scripts/beta/build-public.ts` accepts exactly `version: 1`, `publicOrigin`,
`hubOrigin`, and the reviewed `operatorContact`. Build from a clean committed
checkout into an empty `dist-public` directory. Contact details are supplied at
build time, never invented from an unverified mailbox. Five documents, the shared
entry stylesheet, eight approved assets, robots and sitemap form the exact
allowlist. `public-site.json` records commit, dirty status and every byte digest.

```sh
node --import tsx scripts/beta/build-public.ts /reviewed/public-config.json dist-public
```

The public About story and Parent Center share `src/brand/about-jems.ts`. Public
output contains no application JavaScript, family forms, auth material, analytics
SDK, service worker, child content or administration bundle. Family entry links
lead to the private hub. Privacy and terms remain the beta notices; widening the
audience requires the matching approved policy and experience release.

`infra/production/public-front-door/Dockerfile` uses a pinned base and non-root
user. Its Dockerfile-specific ignore file includes only the server and public
bundle. `public_site_server.py` refuses dirty production manifests, altered or
extra files and alternate hosts; has a bounded 64-socket pool, five-second socket
deadline, no request logging, no cookies, no application/API routing and no
outbound requests. CSP allows only local style, images and fonts. Query strings
are removed from canonical redirects. No `includeSubDomains` HSTS policy is
introduced across the private origins. A dirty bundle can be reviewed only with
the explicit loopback `--local-review` option.

## Service and DNS preparation

`prepare-public-service.ts` produces a Cloud Run service manifest and evidence
checklist from an exact immutable public image, project number, region, source
and manifest digest. It only accepts the dedicated public service and identity.
The proposed service uses load-balancer/internal ingress, disabled default URL,
no attached credentials or volumes, 32 concurrent requests and at most three
instances. Public invocation is confined to this new static service. Neither
its prepared JSON nor the identity name proves IAM safety: inherited grants,
resource grants and impersonation paths need live inspection before deployment.
Cloud platform and load balancer request logs need their own minimization and
retention decision; suppressing application logs does not suppress platform logs.

`prepare-production-domain.ts` accepts a fresh complete DNS observation, the
assigned address, seven distinct reviewed backend names, source-bound public
bundle and certificate observation. It preserves complete bounded record sets, including DNSSEC and modern RR types, and produces public-root DNS deltas, separate explicit missing/mismatched private-host proposals, exact prior records for rollback, and separate HTTP/HTTPS URL maps. Delegated cutover hosts stop preparation for separate review; existing TEST delegation is preserved. The HTTP map only
redirects public root/www to HTTPS. Unknown hosts use the deny backend. Private
management, family, preview, household and machine paths keep distinct routes.
Certificate coverage must include the apex and every selected private host; an
apex wildcard does not cover the apex itself or nested family subdomains.

```sh
node --import tsx scripts/beta/prepare-public-service.ts /reviewed/public-service-input.json /reviewed/service-output
node --import tsx scripts/beta/prepare-production-domain.ts /reviewed/domain-observation.json /reviewed/domain-output
```

Both commands are data-only, make no cloud or DNS calls, and always report
`PREPARED_NOT_APPLIED`, `applied: false`, `readyToRelease: false`. Current owner
authorization covers this preparation; actual infrastructure and traffic changes
retain the exact release gate. Use the established protected operations lane;
do not retry a denied identity flow or substitute owner credentials.

## Protect work across an origin change

Browsers do not carry localStorage or IndexedDB to a new hostname. Before moving
any family, inventory every source device and open the old origin on that device.
Use the existing `prepare-source-transfer.mjs` / household migration protocol,
including the complete editable-art payload and drafts, or a verified complete
recovery copy. A redirect or successful login is not a migration receipt.

The migration acceptance record must name source/destination origins, family and
profile mapping, exact source/recovery hashes, exclusions, and the one writable
destination. Restore and compare original bytes and editable projects on the new
origin before retiring the old writable state. Exercise interrupted transfer,
two devices, same-name siblings and rollback **after destination edits**. New work
must be copied back or deliberately preserved before rolling traffic back; a DNS
rollback alone can strand it. Keep the source available until every inventoried
device has a verified destination or explicitly chosen local export.

## Release evidence

Before an exact deployment proposal can be approved, attach clean-source and
image attestations, actual identity/IAP readback, active certificate names,
backend/NEG bindings, default-URL denial, static/private route tests, domain mail
authentication/delivery checks, source-device migration receipts, physical-device
beta journey results and rollback evidence. Preserve prior DNS values and their
TTLs; lower TTLs with enough lead time for the old TTL to expire. Confirm TEST NS,
MX/TXT/CAA records and all non-cutover records against the full snapshot.

The public site does not increase the 40-family beta cap, turn on billing or
providers, approve public child registration, or change any family consent.
The exact URL and contact can be adopted when the owner approves the concrete
release with these records; source preparation itself is not proof of hosting.

## Primary references checked for this implementation

- [Cloud Run YAML reference](https://docs.cloud.google.com/run/docs/reference/yaml/v1)
- [Cloud Run ingress and default URL controls](https://docs.cloud.google.com/run/docs/securing/ingress)
- [Public invocation settings](https://docs.cloud.google.com/run/docs/authenticating/public)
- [Compute URL map API](https://docs.cloud.google.com/compute/docs/reference/rest/v1/urlMaps)

These references describe platform controls. They do not verify this project's
actual service configuration, ownership or deployment.
