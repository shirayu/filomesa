# Cross-Cutting / Security

Security guidance is contract-level. Specific implementations live in auth,
storage, provider, and infrastructure code.

## Principles

- Authenticate users and API clients at the boundary before executing protected
  use cases.
- Authorize against application state, not only transport identity.
- Validate all external input through typed request/contract models.
- Return stable error codes without leaking secrets, stack traces, provider
  payloads, SQL, or credentials.
- Store secrets only in approved secret/configuration channels; never commit
  credentials.
- Treat uploaded media, provider responses, workflow JSON, and URL parameters as
  untrusted input.
- Use reserved domains in tests/docs to avoid accidental external calls.

## Resource Ownership Violations

User-owned resources (chat sessions and messages, media, export jobs, workflows,
API keys, user settings) share one response contract for ownership violations.

- A non-owner's access is answered exactly like a missing resource: same error
  code, HTTP status, and message shape. Messages never carry the existence,
  owner, or parent session of another user's ID.
- 403 is reserved for missing permission or state (admin APIs, CSRF, inactive
  users, operation limits), never for ownership.
- Ownership is decided by an owner-scoped lookup. Do not fetch without the owner
  and compare afterwards.
- A child outside the addressed parent (a message not in the addressed session)
  is a missing child, whoever owns it.
- A client-supplied ID that collides with a message in another session or of
  another user gets one uniform not-found response. Idempotent retries inside
  the addressed session keep their existing behavior.
- An ID inside an import archive that does not belong to the importer is an
  input-contract violation, reported through the import validation error.
- Internal logs may keep the real reason; responses must not expose it.

Timing differences that could reveal existence are outside this contract.

## Browser Security

Cookie, CSRF, refresh, and protected-route behavior belongs to the auth contract.
Frontend code should use the auth facade/hooks rather than manually managing
token state. Browser session tokens are opaque credentials: store only approved
hashes server-side, do not log raw cookie values, and treat pepper changes as
credential rotation.

LLM Markdown must not cause automatic requests to third-party hosts. The
Markdown renderer turns external HTTP(S) images (including protocol-relative
URLs) into explicit links and renders unsupported or malformed image schemes as
text; only URLs that resolve to the application origin can become `img`
elements, and the renderer sanitizer still applies. The default and fallback
`img-src` is limited to `'self' data: blob:` plus the media delivery origin
derived from the storage settings (the endpoint origin, or the default
virtual-hosted AWS S3 bucket host when no endpoint is configured). An `http:`
delivery origin is added only under the explicit insecure media opt-in
(`FILOMESA_SECURITY_HEADERS__ALLOW_INSECURE_MEDIA_HTTP`), which exists for
self-hosted media storage that is reachable only over plain HTTP. When the
variable is unset, the opt-in follows `cookie_secure`: it is allowed only for a
non-HTTPS deployment. Enable it explicitly on an HTTPS deployment only when the
media origin cannot serve HTTPS; it permits unencrypted image loads from that
one origin and does not widen any other CSP source. A stored
CSP that exactly equals the previous shipped default (which provisioning stored
verbatim) is treated as an untouched snapshot and mapped at runtime to the
effective policy that was current before the latest default change; the
database row is not rewritten. Any other stored CSP is operator-owned: it is
not migrated, and widening its `img-src` never re-enables external Markdown
images because the renderer restriction always applies.

The shipped defaults for browser-facing trust apply to new deployments only.
The default CORS origin list is empty: the same origin is admitted through the
effective application origin, and a wildcard bind (`0.0.0.0`) never adds an
origin of its own. Development origins come only from the explicit
`--dev-frontend-ports` and `--dev-hosts` options or from operator-set CORS
origins. The default CSP additionally restricts `base-uri`, `form-action`, and
`object-src`, and limits `font-src` to `'self' data:`. Style elements
are allowed inline through `style-src-elem 'unsafe-inline'` because frontend
dependencies such as the code editor inject style elements whose content
depends on what is mounted, so a fixed hash allowlist cannot cover them and
blocked them in production. `script-src` stays `'self'`. The
`style-src-attr 'unsafe-inline'` exception also remains because code
highlighting, math layout, and virtualized chat lists emit dynamic style
attributes at runtime; CSP nonces do not authorize style attributes. Stored
CORS origins and customized CSP values are operator-owned and are not
rewritten. The exact previous shipped CSP snapshots map to their effective policy through
the compatibility mapping above: the earlier snapshot keeps its previous
effective policy, and the hash-allowlist snapshot adopts the current default. A deployment that
should adopt the new defaults must update the stored system config through the
CLI system-config path.

API responses and static file responses share one header function owned by
`infrastructure/middleware/security_headers.py`, so both paths always carry the
same set. The values are code constants, not system config. `Permissions-Policy`
disables camera, microphone, geolocation, payment and similar features because
the frontend uses none of them; enabling one requires allowing `self` only.
`Cross-Origin-Opener-Policy: same-origin` isolates the browsing context group.
`Strict-Transport-Security: max-age=31536000` is an operator opt-in
(`FILOMESA_SECURITY_HEADERS__HSTS_ENABLED`, default off) and does not follow
`cookie_secure`. It omits `includeSubDomains` and `preload` because subdomain
HTTPS coverage depends on the deployment. Browsers remember it per host name,
ignoring the port, for one year: it also redirects other HTTP services on the
same host name to HTTPS, and disabling the setting does not clear a browser's
existing entry. Enable it for public HTTPS deployments, not for tailnet-only
access. COEP is intentionally not set because it would block cross-origin
presigned media loads.

Public durable-runtime paths are reserved by the sealed application route
composer. The runtime contract version fence runs before body parsing,
authentication, CSRF, provider access, history access, or database effects.
Inventory registration and a request-local route identity are required before
the public runtime-write provider can issue a transaction capability.

## Provider URLs

Provider `base_url`, `model_management_url`, and the LiteLLM catalog `fetch_url`
share the domain provider URL safety check. Provider URLs apply it to create,
update, and draft-test requests; catalog URLs apply it when settings are
written so existing persisted values can still be loaded and replaced. Only
`http`/`https` URLs without userinfo, query, or
fragment are accepted, and cloud metadata destinations (link-local
`169.254.0.0/16`, `fd00:ec2::254`, `metadata.google.internal`) are rejected
including alternate spellings. Loopback and private addresses stay allowed for
local providers. The check is static: DNS resolution and connect-time IP
validation are intentionally out of scope because only administrators can set
provider URLs. Revisit if non-administrators or tenants can set them.

## Logging

Logs should preserve enough safe context to diagnose failures while excluding
credentials, tokens, request signatures, full provider response bodies, and
user-controlled sensitive content unless explicitly approved.

Credential-bearing provider URIs are sensitive in their entirety. Logging must
exclude URI userinfo, query parameters, and fragments, even when a value looks
like an ordinary endpoint. Provider logging may use an explicitly safe URL
projection containing only scheme, host, port, and path when that context is
needed for diagnosis; it must never log the raw configured URL.

Provider adapters own a small allowlist of diagnostic fields: stable provider
identity and type, operation, safe status or error metadata, and approved safe
URL projections. Temporary or persisted API keys, bearer tokens, request
signatures, and upstream request or response payloads are not diagnostic fields.
This logging boundary does not change the URL or credentials passed to an
upstream client, and it does not broaden the public error contract.

Runtime write epoch tokens are deployment credentials. They may exist only in
the approved configuration channel, the canonical issuer, and a
transaction-local database setting. Persistence stores a one-way digest; logs,
API schemas, generated artifacts, frontend code, and runtime CLI surfaces must
expose neither the raw token nor active digest state. Non-secret issuer and
release identities are the diagnostic surface. The runtime-write contract test
owns the negative surface scan.

Database login credentials follow the same separation rule. Runtime and
operator connections use distinct login principals, and neither principal is a
database owner, superuser, role administrator, replication identity, or RLS
bypass identity. Capability roles remain `NOLOGIN`; possessing one connection
credential must not make the opposite role reachable. Production keeps
provisioning credentials in `filomesa-provisioning-state` and runtime
credentials in `filomesa-runtime-state`. PostgreSQL reads the provisioning
password, `db-bootstrap` reads provisioning state plus the runtime write-epoch
token, and the storage services, setup server, and application read runtime
state only. The Compose mounts enforce this visibility boundary: neither
`app` nor `setup-web` can read provisioning or operator credentials.
Unit-of-work identity checks are defense in depth over PostgreSQL grants, not a
replacement for deployment-side credential separation. Deployment examples and
Taskfile wrappers therefore keep provisioning credentials out of long-running
server startup and use them only for operator database commands.

## Secret Updates

Masked secret displays are not source values. Browser admin flows must not send
masked placeholders back to the API or infer secret changes from presentation
text. Secret update contracts should carry explicit intent, such as keep the
existing value, set a new value, or clear the stored value, and only the set
intent may include raw secret material.
