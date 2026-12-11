# Auth Session Management

This page records the owner-scoped browser session management contract. General
authentication and cookie policy remain in [Auth](auth.md).

Browser session and refresh rows own token lifecycle independently from
credential storage. Any authentication method that has verified a `UserId` may
enter the common session-issuance boundary; issuing, rotating, expiring, and
revoking a session does not create, replace, or delete a local credential.
Password changes and administrator resets explicitly revoke the user's active
sessions as part of their credential mutation contract.

## API Contract

Authenticated browser sessions are managed through the session-management API.
`GET /auth/sessions` returns only the owning user's non-revoked sessions whose
expiry is after the database clock, with token-free metadata and a current-session
marker. Results are ordered by last use descending (nulls last), creation time
descending (nulls last), and session ID ascending. Last-use timestamps are
persisted at most once per 60 seconds during continued use, so a listed active
session can show a timestamp up to 60 seconds behind its most recent request.
`DELETE /auth/sessions/{auth_session_id}`
revokes one non-current session and its linked refresh session; ownership,
missing, expired, revoked, and current targets share the safe auth session
not-found contract. `POST /auth/logout` revokes only the current auth session
and linked refresh session and reports the number of active sessions remaining.
`DELETE /auth/sessions` revokes every auth and refresh session for the user and
reports zero remaining sessions.

These four endpoints require a cookie browser session; the mutating endpoints
also use the existing CSRF precondition. API-key authentication, bearer/header
session authentication, and requests that provide both an Authorization header
and a session cookie are rejected with the token-invalid contract and do not
return session data, mutate session state, or clear cookies. Password changes
and administrator resets continue to revoke all sessions.
