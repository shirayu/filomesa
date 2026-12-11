# Password Storage

This page defines local password hash and reset behavior. Cookie, session, and
authorization contracts remain in [Authentication](auth.md).

## Hash contract

Argon2id is the only accepted password hash algorithm. Hashing uses 19 MiB of
memory, two iterations, and one lane, meeting the OWASP Password Storage Cheat
Sheet minimum recommendation. Hashes in any other format are rejected and are not
automatically migrated.

Password strength remains domain-owned and synchronous: 8-128 printable ASCII
characters with the existing uppercase, lowercase, digit, and special
character requirements. Hashing and verification use the complete input
without truncation or normalization.

## Async capacity

Argon2id work is blocking and runs through the asynchronous bounded
`PasswordHasherInterface` port. The configured call capacity covers in-flight
and queued requests, returns a busy error when full or timed out, and does not
force-cancel work already running. Each pool's worker count bounds its active
Argon2id memory use. Anonymous login and authenticated mutation/reset pools are
independent and may run concurrently, so size both against the host's
available memory. No production-host benchmark gates rollout.

## Reset contract

The operator command resets one username at a time through the operator
database URL and an echo-free password confirmation prompt. If echo-free input
is unavailable for either prompt, the command stops before fallback input is
read or database work begins. The use case hashes the new password, then
invokes the operator-only database reset capability inside one unit of work.
That database operation updates the credential and timestamp, revokes all auth
and refresh sessions, and deactivates all API keys for the user in the same
transaction. Self-service changes and administrator resets apply the same
credential invalidation. Failure rolls back all changes. The new hash does not enter the
domain user entity, an HTTP response, or application logs. For deployment order and recovery requirements, see
the password storage cutover guidance in the FiloMesa website's advanced operations guide.
