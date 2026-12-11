# Cross-Cutting / API Key Authentication and Authorization

API keys authenticate a programmatic caller independently from browser session
state. They are shown only when created, persisted as a hash or approved secret
representation, and never written to logs.

## Effective Role

An API key's effective role is the lower privilege of its stored scope and the
owner's current account role. Role-protected endpoints and API-key create/list
authorization use this effective role. A key cannot grant privileges beyond
the current account role, and an account downgrade immediately constrains an
existing key.

The authenticated context carries both the owner `User` and the effective
authorization role. It leaves the `User` entity unchanged so identity responses
and profile operations continue to represent the saved account role. Browser
sessions have no key scope and use the current account role directly.

API keys cannot change the owner's profile or password, and cannot create more
API keys. Those account mutations require a cookie-authenticated browser
session. API keys may continue to list and deactivate keys within their existing
authorization scope. New API keys are issued through the web UI; the CLI does
not provide a create command. A password change or reset deactivates every API
key belonging to that user, alongside revoking all browser and refresh sessions.
This applies to self-service changes, administrator resets, and operator resets.
