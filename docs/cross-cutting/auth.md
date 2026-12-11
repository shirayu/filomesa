# Cross-Cutting / Auth

Authentication identifies callers; authorization decides what they may do. This
document records the stable contract, not every current endpoint.

## Auth Modes

The application supports browser sessions and API-key access. Browser sessions
use cookie transport with refresh behavior and CSRF protection. API keys are
intended for programmatic access and are resolved independently from browser
session state.

When multiple credentials are present, token resolution priority must be explicit
and tested so a weaker or unintended credential cannot shadow the intended one.
A setup claim ([Infrastructure](infrastructure.md)) is a separate authority.

See [User Identity And Credentials](auth-identity.md) for the stable user,
credential, and federated identity boundary.

## Browser Session Contract

Browser authentication is a database-backed session contract. The
`filomesa_session` cookie carries an opaque session token, and the persisted
auth session row is the source of truth for the authenticated user, session
expiry, revocation state, and server-side lifecycle. The plain session token is
not stored; persistence uses a hash derived with the deployment-owned
`auth_session_token_hash_pepper`.

Login and refresh responses expose session lifetime as `session_expires_at`.
Clients use that value for refresh scheduling and display, but they do not parse
or persist the cookie value. Cookie names: see the Cookie And CSRF Contract.

The access session and refresh session have different responsibilities:

| concern | owner | contract |
| --- | --- | --- |
| Access session | database-backed browser auth session | Authorizes ordinary browser requests and can be invalidated immediately by expiring or revoking its database row. |
| Refresh session | refresh-token session state | Owns long-lived recovery, rotation, and reuse detection. |
| Successful refresh | auth lifecycle | Replaces the browser access session and rotates refresh state without weakening CSRF requirements. |
| Logout | server auth state and frontend lifecycle | Dispatches server invalidation while independently applying a local-first security transition. |

Protected routes should recover from refreshable auth state without exposing
unauthenticated content. Auth requests must have bounded timeout/recovery
behavior so the UI does not hang indefinitely.

User admission and expiry semantics are defined in
[User Expiration](user-expiration.md), including the credential-error
precedence rule shared by all authentication paths.

Insecure cookies require explicit local-development opt-in:
`cookie_secure=false` needs `--allow-insecure-cookies`, and `SameSite=None`
requires `cookie_secure=true` at settings validation and CLI admission, even on
HTTPS. Production HTTPS should use `Secure=true` with `SameSite=Lax` or
`Strict`; local HTTP should use `Secure=false` with `SameSite=Lax` or `Strict`
and the opt-in. Startup reports identify the cause and complete repairs without
raw validation errors or arbitrary input. Public production HTTP is unsupported.

Multiple browser tabs share backend browser-session state but do not share a
React runtime. Login and refresh success publish cross-tab runtime hints after
success so other tabs verify the backend state and update their local lifecycle.
Explicit logout is different: it first clears the auth cache, registered
user-scoped storage, and refresh lifecycle, then publishes `auth.logout`,
dispatches the backend request, and waits for that request to settle before the
initiating tab navigates to login. Both success and failure complete that
navigation. A failure is reported through the auth notification owner, but it does not
roll back local sign-out or republish the hint; receiving tabs apply local logout and
navigate immediately. Repeated cleanup and login navigation are idempotent. The backend
request remains required, but its completion is not a prerequisite for local sign-out.
Hints never carry tokens, return-to locations, or session authority. Tabs that miss one
recover through route entry, visibility recovery, auth query refetch, or the next `/me`
response against the backend session contract.
That recovery does not replay an unreceived logout intent when backend invalidation also failed; loss-tolerant events are not a durable intent log.

Auth recovery has a single lifecycle boundary. The recovery service owns refresh
execution, lock coordination, and result classification. The auth lifecycle
owner owns recovered/auth-required/logout side effects: expired-state UI,
retry-count reset, refresh timer scheduling, user-scoped storage cleanup, route
navigation, and cross-tab event publication. Any caller that uses auth recovery,
including scheduled refresh, route-entry recovery, API retry recovery, or manual
refresh, must converge through that lifecycle owner rather than publishing
`auth.refreshed` itself. Stale recovery results after logout or generation
advance must not publish refreshed events or reschedule refresh timers.

Initial authentication bootstrap is owned by `AuthProvider`. The provider uses
the shared `bootstrap-once` request policy on protected routes so the initial
identity request, recovery, and result resolution form one episode for
concurrent observers. The login route also enables the `AUTH_USER` identity
query to distinguish initialization from a confirmed unauthenticated state,
but keeps that query recovery-disabled. The provider-owned resolver reads the
identity cache only after a recovered result, maps a cacheless result to
unauthenticated state, and preserves the original bootstrap error for
required, transient, or stale outcomes. Login and logout operations remain
recovery-disabled, while cross-tab verification and scheduled refresh retain
direct recovery-service ownership.

Auth-required is lifecycle state, not a lossy one-shot notification. The
recovery service is the single owner of the current auth-required marker, and
the auth lifecycle owner reads it through a snapshot-safe store subscription so
the transition is reflected on the initial render and on every later marker
change, regardless of when requireAuth fires relative to Provider mount. That
marker is non-authoritative and must not carry credentials, return-to
locations, or session authority; it only preserves the need to show the
expired-session recovery surface until a recovered, logout, or
generation-advance lifecycle transition clears it.

The expired-session recovery surface is a soft re-login state for protected
routes, not an unauthenticated navigation state. While it is displayed, protected
content remains mounted from the cached authenticated user, and background auth
query refreshes must not replace that display source or remove the recovery
surface. Recovered/login transitions refresh the authenticated cache and clear
the expired state; explicit logout remains the path that clears user-scoped
state and navigates to login.

| runtime path | allowed effect | recovery source of truth |
| --- | --- | --- |
| Login/refresh success hint | Verify backend auth state, then target auth cache and refresh lifecycle. | Backend browser-session state, verified through auth queries or `/me`. |
| Logout intent hint | Immediately clear local auth and user-scoped state, stop refresh recovery, and publish the hint; the initiating tab navigates after backend logout settles, while receiving tabs navigate immediately. | Local-first security transition; later protected recovery still uses backend browser-session state. |
| Missed cross-tab event | Reconcile backend-backed auth state; do not synthesize an unreceived logout intent. | Route entry, visibility recovery, auth query refetch, or the next `/me` response. |
| Recovery service | Execute refresh, coordinate locks, and classify results. | Backend refresh/session contract. |
| Auth-required state | Frontend recovery service | Durable runtime marker only. It is read snapshot-safely by the auth lifecycle owner and cleared by recovered/logout/generation transitions. |
| Auth lifecycle owner | Own expired-state UI, retry-count reset, timer scheduling, cleanup, navigation, and event publication. | The single owner used by scheduled refresh, route-entry recovery, API retry recovery, and manual refresh. |
| Stale recovery result | Do not publish `auth.refreshed` or reschedule refresh timers. | Current logout/generation lifecycle state. |
| Auth bootstrap/navigation | Load `/me` independently of CSRF preparation; a successful `/me` marks the user authenticated even when the CSRF cookie is absent or cannot be stored. Revalidate pathname navigation only when `AUTH_USER` is stale. | Cookie-backed mutations and refresh recovery still wait for CSRF at send time; initial bootstrap, visibility recovery, cross-tab hints, and auth-required recovery continue backend verification. |

## Credential Mutation Recovery

Credential-changing mutations are not automatically replayed after an auth
failure. The frontend must declare `authRecoveryPolicy: { mode: "disabled" }`
at each password mutation call site: both the authenticated user's password
change and an administrator's password reset change the credential and revoke
sessions, so a request that may have partially executed must not be submitted
again. The existing error notification contract remains responsible for
reporting the failure; disabled recovery does not log the user out or invoke a
success callback.

API key lifecycle mutations follow the same non-replay contract. API key
creation returns a one-time secret and may leave a key behind if a request is
replayed after partial execution; deactivation is also a side-effecting
mutation. Therefore both API key creation and deactivation explicitly use
`authRecoveryPolicy: { mode: "disabled" }`. `API_KEY_LIMIT_EXCEEDED` (403) and
`API_KEY_NOT_FOUND` (401) are business errors from the API key operation, not
evidence that session authentication should be recovered, so neither error
permits refresh or mutation retry. The create UI hands off the secret and shows
its success surface only from a successful response, while deactivation
refetches the list only from a successful response.

The backend authentication dependency remains an admission boundary for these
routes. Missing or invalid credentials return `401`, and an authenticated
non-admin attempting the admin reset returns `403`, before the password use
case is executed. A valid session can still produce the password use case's
`INVALID_CREDENTIALS` business error, which also maps to `401`; that status
overlap is why HTTP status classification cannot authorize replay.

Profile updates, password changes, and API-key creation require a
cookie-authenticated browser session. API keys remain valid for their allowed
programmatic operations, including listing and deactivating keys, but cannot be
used to perform these account mutations. A password change or reset also
deactivates the user's API keys with browser and refresh sessions. See [API Key Authentication and
Authorization](auth-api-keys.md) for the credential contract.

Refresh attempts are coordinated across tabs to reduce refresh-token rotation
races. Browsers with Web Locks use a named refresh lock; other browsers use a
short localStorage lease owned by the service-private storage registry. The
lease has bounded TTL and renewal behavior, ignores corrupt stored values, and
is cleaned up by the holder when possible. This lock is not a security or
correctness boundary: if lock acquisition fails, a holder disappears, or an
event is missed, the tab must recover through `auth.refreshed` handling or a
fresh `/me` verification against the backend browser-session source of truth.
Web Locks is an optional runtime capability, not a deployment-wide assumption.
If localStorage cannot be read or written, refresh continues through the
existing no-lock recovery behavior; auth login, re-login, credential source of
truth, and cross-tab logout behavior do not change. Removing the lease requires
an independently verified browser/WebView support matrix, runtime evidence that
supported environments do not depend on the fallback, and refreshed
concurrency/failure regression coverage. Until those conditions are met, the
lease remains part of the auth recovery contract.

## Cookie And CSRF Contract

Browser auth cookies are HttpOnly where JavaScript does not need direct access.
The session, refresh, and CSRF cookie names are backend owned. `Secure` deployments
prefix them with `__Secure-`, so an HTTPS deployment's `Secure` cookies on the same
hostname cannot block an HTTP deployment's names. The frontend cannot derive the CSRF
cookie name; `GET /auth/csrf` returns it as `cookie_name`. Renaming signs users out once.

Cookie-backed mutating requests use double-submit CSRF protection. Session ID
auth does not reduce this requirement: a valid `filomesa_session` cookie is not
sufficient for protected browser mutations unless the CSRF cookie/header
contract is also satisfied.

Origin admission and credential precedence: [Origin Admission](auth-origin-admission.md).

`api-client` owns CSRF preparation and runs it immediately before every unsafe request; no caller prepares CSRF separately. Preparation is shared between concurrent writes, bounded by its own 8 second budget, and each waiting request stops waiting at its own deadline or abort signal (so refresh, login, and logout deadlines include the preparation wait). The one exception is the unload-time `keepalive` fetch, which cannot wait and does not prepare CSRF. CSRF preparation is complete only when the cookie, under the reported name, is readable after `GET /auth/csrf`; otherwise it fails with a typed error before any protected request. Reads such as `/me` never depend on it. Do not share one host name between HTTP and HTTPS environments: cookies ignore ports and HTTP cannot overwrite a Secure cookie, so the browser may reject the new CSRF cookie.

Cookie attributes such as Secure, SameSite, Max-Age, Path, and Domain are presentation
transport policy; changing their meaning is an auth contract change requiring targeted
tests. Domain follows the `--allow-insecure-cookies` opt-in pattern: unset keeps
host-only cookies, and an operator splitting frontend/backend across subdomains may set
it, but must keep it consistent with SameSite and credentialed CORS origins, since a
mismatch breaks auth.

Logout expires only the current session, refresh, and CSRF cookies; no other
cookie name or path is a cleanup target.

Runtime auth secrets are the refresh-token hash pepper and the auth-session-token
hash pepper. Missing or changed peppers invalidate matching stored
tokens/sessions and must be treated as a credential-rotation event.

`access_session_expire_seconds` is database-owned system configuration for the
browser access session lifetime. Response schemas use `session_expires_at`;
token body fields such as `token_type`, `expires_in`, and access-token expiry
fields are not part of the browser auth contract.

## API Key Contract

See [API Key Authentication and Authorization](auth-api-keys.md) for secret
storage and the relationship between key scope and account role.

## Authorization

Transport authentication should produce a principal. Use cases and repositories
still need ownership checks for user-owned resources such as sessions,
workflows, media, user settings, API keys, and admin-only settings.

Admin APIs must require admin authorization even when the caller is otherwise
authenticated.

User-owned resource operations should resolve caller-supplied resource IDs with
the authenticated principal's `user_id` in the same use-case flow. Prefer
owner-scoped repository methods such as `(owner_user_id, resource_id)` or
session-scoped child lookups after the parent session ownership has been
verified. ID-only repository reads remain valid for authentication/session
resolution, global uniqueness checks, admin/maintenance/recovery flows, and
small helper paths that immediately distinguish not-found from access-denied
without exposing another user's data.

Owner-scope lint is intentionally narrow and per resource family:
`lint:architecture:chat-usecase-owner-scope` and
`lint:architecture:chat-session-ownership-filter` cover chat session/message
lookups, and `lint:architecture:api-key-owner-scope` covers API key lookups,
where the IDOR risk is concrete and the safe helper shape is established. Add a
guard for another family only when it has a stable owner-scoped repository
contract and a clear exception list. Do not add broad `get_*_by_id` bans across
all use cases; authentication, provider
configuration, workflow presets, user identity lookup, admin, and maintenance
paths legitimately use ID-only reads.

## Settings And Workflow Storage

User settings are user-owned backend state, not local UI defaults. Workflow
definitions are user-owned persisted contracts and must be validated by backend
workflow models before save.

Setting reads are full-snapshot reads owned by the authenticated setting
provider and the backend setting model. Setting writes are scoped to the
displayed region and use generated request schemas; clients must not rebuild or
submit a whole setting object when only one settings region is being edited.
The write response returns the saved snapshot so all authenticated consumers can
observe the same state after a successful update.

There is no bulk update route; clients use the region-scoped update endpoints
under `/api/users/me/settings/*`. New callers choose either the appropriate setting
region update or, for Model Library user metadata, the models-owned metadata
update contract. User-owned model labels, groups, annotations, and metadata
merge/delete operations stay outside Settings even though they are associated
with the same authenticated user.

## Password Storage

Password algorithm, input, offload, and reset behavior are specified in
[Password Storage](auth-password-storage.md). Deployment operators must follow
the password storage cutover guidance in the FiloMesa website's advanced operations guide
before resuming normal operation after this algorithm change.

## Active Administrator Invariant

The persisted user set must always retain at least one user whose role is
`admin` and whose account is active. Administrative demotion, deactivation, and
deletion enforce this invariant inside the same unit of work as the user
mutation. The domain service owns the decision, the user repository locks the
canonical active-administrator rows in ascending ID order, and the use case
owns the commit boundary.

Update and delete paths acquire that active-administrator lock set before the
target row lock. The lock set is the decision input, not a non-locking count, so
separate processes connected to the same canonical database serialize competing
operations. A rejected attempt returns
`error.validation.lastActiveAdminProtected` with HTTP 409. Self-operation
protection remains a separate authorization error and is not used as evidence
for this invariant.

## Error And Security Contract

Auth failures return stable application error codes and safe messages. Do not
leak token contents, hash details, refresh internals, or whether a secret value
matched a partial credential.

Cookie, CSRF, refresh-token, and password/key policy are security boundaries;
changes require targeted tests and docs updates.
