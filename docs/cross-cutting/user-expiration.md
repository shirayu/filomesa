# Cross-Cutting / User Expiration

User admission requires the account to be active at the database server's
current time. `users.expires_at` is nullable: `NULL` means no account expiry,
while `expires_at <= database_now` is expired. Password login, browser session
resolution, refresh-token rotation, and API-key owner resolution all return
`USER_INACTIVE` for an expired owner. The credential's own invalid, revoked, or
expired result is checked first, so a bad credential keeps its credential error
precedence. Account expiry is an admission check and does not replace explicit
deactivation or credential lifecycle state.

The hand-authored database column ledger in
`config/database/column-ownership.json` is the development contract for
management responsibility. Its coverage is checked against SQLModel metadata
by `lint:contracts:database-column-management`; it is not loaded by runtime
authorization, API permission checks, or UI form generation. The
`users.expires_at` row is `web_editable` because the Admin API exposes the
field for administrator-managed user create, read, update, and clear actions.
