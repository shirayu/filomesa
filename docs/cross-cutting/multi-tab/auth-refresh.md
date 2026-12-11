<!-- implementation-symbols
Purpose: List every concrete implementation symbol referenced by this page so
repository checks can detect drift between the documentation and the code.
Keep this manifest in sync when referenced symbols are added, renamed, moved,
or removed. This block is machine-readable and does not define a public API.

frontend/src/hooks/auth/authRecoveryContext.tsx:
  - AuthRecoveryProvider
-->

# Multi-Tab / Auth And Refresh Ownership

The backend browser session is the auth source of truth. Successful login
publishes `auth.login`, and successful refresh publishes `auth.refreshed`; both
are cross-tab hints. Receiving tabs verify backend state through auth queries or
`/me` before adopting authenticated state.

Explicit logout is a local-first security transition. The initiating tab first
clears local auth and registered user-scoped storage, advances and stops the
refresh lifecycle, and publishes `auth.logout`. It then awaits the backend
logout request and navigates to login after that request settles, whether it
succeeded or failed. The hint means that logout was requested for this browser
profile; it does not prove that backend invalidation succeeded. Receiving tabs
apply the local cleanup and navigate to login immediately, without waiting for
the initiating tab's request or verifying the backend first. Request success or
failure never rolls local sign-out back or republishes the event; cleanup and
navigation may be applied again as idempotent settlement effects.
Later protected recovery still verifies the backend session if needed.
If a tab misses the hint and backend invalidation also fails, recovery observes
the still-valid backend session; it does not synthesize or replay the missed
local intent. Guaranteeing durable profile-wide logout would require a separate
marker, epoch, or retry contract rather than this loss-tolerant hint.

Refresh coordination reduces token-rotation races, but it is not a correctness
or security boundary. Web Locks are preferred when available. The fallback
localStorage lease has bounded TTL and renewal behavior, tolerates corrupt
values, and recovers through `auth.refreshed` handling or fresh backend
verification if a holder disappears. Web Locks availability is a runtime
capability rather than a deployment assumption. If localStorage is unavailable,
the recovery service runs the refresh without a lock and keeps the existing
backend verification and auth lifecycle recovery contract. The lease may be
removed only after supported browser/WebView coverage, runtime failure
evidence, and concurrency regression coverage independently show that no
supported environment needs it.

Auth recovery has one lifecycle owner. The recovery service owns refresh
execution, lock coordination, and result classification. The lifecycle owner
owns recovered/auth-required/logout side effects: expired-state UI, retry-count
reset, timer scheduling, user-scoped storage cleanup, navigation, and event
publication. Callers such as scheduled refresh, route entry, API retry, or
manual refresh converge through that owner instead of publishing their own
cross-tab event.

Production registers one app-global `AuthRecoveryProvider` around the auth
application subtree with the process-owned recovery service instance. React
consumers obtain that instance through the provider boundary; tests may mount
separate provider trees with separate service instances to prove that marker,
generation, and subscription state do not cross tree boundaries. This boundary
does not turn the auth subsystem into a general dependency-injection container.

Auth-required is represented as frontend lifecycle state rather than a lossy
one-shot listener notification. The recovery service owns the current
auth-required marker, and the auth lifecycle owner reads that marker through a
snapshot-safe store subscription, so the expired-session recovery surface is
correct on the initial render and after any later marker transition. The marker
is still only local runtime state: backend session verification remains
authoritative, and the marker must not carry credentials, return-to locations,
or session authority.

| responsibility | owner | contract |
| --- | --- | --- |
| Auth source of truth | backend browser session | Runtime hints do not carry credentials or session authority. |
| Login/refresh success hints | lifecycle owner | Publish `auth.login` or `auth.refreshed` after success; receivers verify backend state before adopting authenticated state. |
| Logout intent hint | lifecycle owner | Publish after initiating-tab local cleanup and before backend completion; the initiating tab navigates after the request settles, while receivers navigate immediately without treating the hint as backend success proof. |
| Refresh coordination | recovery service | Web Locks are preferred. The localStorage lease fallback is bounded, renewable, corrupt-value tolerant, and recoverable through `auth.refreshed` or backend verification. |
| Recovery execution | recovery service | Executes refresh, lock coordination, and result classification. |
| Auth-required marker | recovery service | Keeps only the current local auth-required runtime marker; lifecycle subscribers read it snapshot-safely so no mount or resubscribe timing can miss the transition. |
| Recovery instance wiring | app composition and `AuthRecoveryProvider` | Production owns one app-global service instance; React consumers and isolated tests receive the instance from Context rather than importing the module singleton. |
| Recovery side effects | lifecycle owner | Owns expired-state UI, retry-count reset, timer scheduling, user-scoped storage cleanup, navigation, and event publication. |
| Recovery callers | scheduled refresh, route entry, API retry, manual refresh | Converge through the lifecycle owner instead of publishing independent cross-tab events. |
