# Cross-Cutting / Auth Identity

This page records the ownership boundary between the application user,
authentication credentials, and external identity keys. Browser session
lifecycle remains in [Auth Session Management](auth-session-management.md).

## User Identity And Credential Ownership

The `users` identity is the application's stable principal. `users.id` is the
identity used for authorization and ownership of user data, including browser
sessions, and does not change when the way that user authenticates changes.
The user record owns application state such as role, active status, expiry, and
profile attributes. An email address is a profile attribute and is not an
external authentication key or a substitute for `users.id`.

Local password credentials are owned by `local_credentials`, independently from
the user profile. A user has zero or one local credential; only that credential
owner stores the password hash and password-change timestamp. Password hashes
are not fields of the `User` domain entity and are not exposed through public
responses or logs. Local password authentication verifies the credential and
then passes the verified `UserId` to the common browser-session issuer.

`federated_identities` reserves persistence for external identity keys. The
unique external key is `(issuer, subject)`, not an email address, username, or
provider label. The schema does not by itself implement an SSO protocol,
external-identity verification, account linking, provisioning, SCIM, or tenant
routing; those are separate contracts to define when federation is implemented.
