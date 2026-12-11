# Frontend / Architecture / Routing

Routing documents public URL behavior, not every router file.

## Route Definition Ownership

`frontend/src/constants/route-manifest.json` is the single source of truth for
frontend route paths. `routes.gen.ts` is generated from that manifest and is
the only route-path contract consumed by application code. This includes
dynamic route patterns such as provider details; callers use a feature-specific
path builder when they need to substitute a parameter.

Page file placement does not define the route contract. A page directory may
contain a direct page file and nested pages, so route generation must not infer
that every directory requires `root.tsx`. Route registration remains an
application composition concern in `application-route-composition.tsx`, which
`AppRoutes.tsx` renders, while path values come from the generated contract.
That typed composition owns route access, shell ownership, dynamic patterns,
and redirect classification. Public routes are available without an
authenticated session; authenticated routes require a signed-in user, and admin
routes additionally require administrator access. Redirects navigate to another
path instead of rendering a page, while retaining the access policy of their
route definition. Route pages must not add an ad hoc shell bypass or route
registration.

The initial setup screen is a separate static entry and composition. It consumes
the generated setup API client without mounting the authenticated application
providers or adding a permanent `/setup` application route. After completion it
shows the normal application start command while checking the generated `/ready`
contract, then replaces the document location with `/login`. The same completion
handoff is retained for a same-tab reload while the one-shot setup service is
shutting down; the browser marker is only a UI recovery hint and never replaces
the durable installation state.

## Admin Operations Pages

System Information (`/admin/system-info`) is the single admin-only diagnostic
page; the admin dashboard links to it with one shortcut and shows no inline
status or version summaries. Legacy status and version page paths do not
redirect.

The page has independent sections, each with its own loading, error, and
refresh behavior so one failed request never hides another section:

- Operational status owns probe semantics: overall status, database connection,
  and storage bucket reachability. Reachability does not imply that writes or
  deletes are possible.
- Versions and compatibility owns concrete values: application build,
  compatibility versions, and the database engine version and schema revision
  state. An unavailable database section is shown as unavailable, never as
  healthy or current.
- Release updates owns update availability. An unknown or unavailable release
  check is never shown as up to date and does not change operational status.

## URL Ownership

The URL is the source of truth only for state that should survive refresh,
support deep links, or be shareable. Feature-local state should stay out of the
URL unless product behavior requires it.

## Chat Workflow Query

The chat workflow query parameter is a launch/synchronization contract for
workflow selection. URL-to-state synchronization should be one-way at page entry
or explicitly loop-safe when state writes back to the URL.

Session-specific state should not override explicit user choices during a live
session. New-chat behavior may use URL parameters as initial state; persisted
sessions should prefer backend state.

## Testing Contract

Routing tests should cover refresh recovery, invalid parameter handling,
session-switch behavior, and loop prevention. They should not assert internal
hook composition unless that composition is the contract being changed.
