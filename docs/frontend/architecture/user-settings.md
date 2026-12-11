# Frontend / Architecture / User Settings

The domain `UserSetting` is the source of truth for editable user settings.
Its response projection and portable export reuse the same responsibility
groups. Generated API types define the frontend contract; feature code must not
redeclare group fields or closed backend vocabularies.

Region PUT requests remain the editing boundary. Each settings page stages and
saves only its own region, and omitted fields leave other regions unchanged.
Portable export uses the required `schema_version: 3` with the grouped
`settings` document. Import accepts only that version and validates it with the
generated strict schema before submitting each region through its existing
mutation. Unversioned files are rejected. Import can report partial success
because region requests keep their own transaction and failure boundaries.

The authenticated QueryClient owns the short-lived server snapshot used by
`UserSettingProvider`. Provider remounts reuse that snapshot, and concurrent
loads share the same query. Successful settings mutations publish their full
response into the cache; cross-tab settings hints and visible-tab recovery
invalidate an older read before loading backend state. Logout clears the
QueryClient, so a later authenticated session cannot reuse the prior user's
settings. The provider keeps its chat-model-view save queue and protects local
optimistic edits while external snapshots arrive.

Portable User Settings files include the Model Library user metadata
projection: model preferences, label definitions, and label-group definitions.
Import applies settings regions and Model Library metadata through independent
mutations, so one region can fail while others succeed. Runtime-derived values
and warnings remain response-only and cannot be changed by importing a file.

Persisted JSON reads require the current grouped shape. An invalid row fails
with `MIGRATION_PRECONDITION_FAILED`; the current migration workflow does not
normalize setting JSON. See [Database
Baseline](../../backend/architecture/database_baseline.md) for retained-data
recovery ownership.
