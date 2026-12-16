# Storage And Media Processing

Media storage is split between PostgreSQL metadata and S3-compatible object
storage binaries. The database/API contract owns user-facing meaning; object
storage owns bytes.

## Storage Boundary

All runtime environments use an S3-compatible storage adapter. The adapter owns
bucket operations, object metadata transport, presigned/public URLs, pagination,
copy/move/delete behavior, and health checks.

Storage credentials are deployment-owned. The standard bundled path consumes
generated SeaweedFS credential files; the advanced external-S3 path may use an
owner-only TOML settings file with separate owner-only secret files, or the SDK
credential chain when no static pair is configured. The typed settings adapter
records the selected source without exposing raw credentials to the Web UI or
diagnostic output.

Domain/use-case code owns media asset state, references, lifecycle policy, and
which representation is appropriate for a chat/provider operation.

## Object Key Contract

Media object keys are validated domain values. They must be printable ASCII,
scoped by lifecycle state, and safe for the configured storage provider.

User-facing filenames belong in PostgreSQL/API fields. Storage adapters must not
write user-controlled filenames into S3 user metadata. Runtime inventory ignores
legacy filename metadata; it is never a substitute for the PostgreSQL media
asset filename. Current image and audio properties remain auxiliary object
metadata for inventory and processing.

Inline text attachments are chat message content, not media storage objects.
Their UTF-8 bytes count together with message text against the configured
message text limit. Text attachment count is not constrained separately.
Their `TextAttachmentFilename` values do not use S3 metadata or media asset
original-filename normalization.

## Upload Lifecycle

Uploads start as pending objects/assets and are promoted only when attached to a
persisted application record. Abandoned pending objects must be removable by both
in-process cleanup and bucket lifecycle policy.

Failure recovery should leave either a usable persisted asset or a cleanup path.
Client errors expose stable application codes; server logs preserve safe
diagnostic context without credentials or request signatures.

## Request Body Cap

File limits and the HTTP body cap are separate contracts. File limits (import
archive, image, audio) are entitlements checked per file; the media endpoint
reads at most the purpose's limit plus one byte.

The body cap depends on the route. Only routes that receive a file (media upload
and ZIP import) get the large cap: the largest effective file limit plus
`HTTP_ENVELOPE_ALLOWANCE_BYTES` for multipart framing and form fields. It never
raises a file entitlement. The presentation layer declares those routes
explicitly (`FILE_BODY_PATHS`) and hands them to the app factory through the
routing config. Every other route, including any route added later, gets the
small `DEFAULT_REQUEST_BODY_MAX_BYTES`, which does not depend on runtime
settings, so raising the import archive limit never raises another route's cap.
The default is sized from the largest legitimate JSON body (a chat save bounded
by the per-message text cap), not from file sizes. A test fails when a route that
reads an `UploadFile` is missing from the declaration.

A pure ASGI middleware enforces the cap before any route parses the body, so an
unauthenticated request cannot make the application receive more than the cap:
a declared `Content-Length` above the cap is rejected without reading, and
received bytes are counted otherwise (chunked or understated bodies). The
crossing chunk is not forwarded, and the abort travels through the parser's
receive path so spooled temp files are closed. The large cap is resolved per
request from live runtime settings. Oversized bodies return
`MediaErrorCode.FILE_TOO_LARGE` on every route; a dedicated code is out of scope.

The caps bound one request's backend application-side receive and spooling. It
is not an aggregate quota: unlimited concurrent uploads and per-user storage
quotas are out of scope. The production phase gateway does not buffer complete
request bodies: once the app is known to be reachable it streams the body
upstream, and before that it buffers at most a small fixed replay window (enough
for setup-web requests). The chunk that exceeds the replay window is forwarded
with the remaining body instead of being added to the replay buffer.
The gateway never reads the configured cap; the application middleware decides
whether a body is too large. Reverse proxies in front of the gateway should
still set their own body limit (for example nginx
`client_max_body_size`) at or above the application cap, otherwise the proxy
rejects legitimate uploads first; see
the public hostname guidance in the FiloMesa website's networking guide.

## Processing Policy

Image/audio processing policy is application behavior. Supported formats,
derived properties, size limits, client-side resize expectations, and provider
representation choices must be validated at the API/use-case boundary and tested
as contracts.

`resized`/`thumbnail` variant inclusion is decided purely by source resolution
(long-edge thresholds), never by comparing encoded byte sizes against
`original`. A high-quality `original` can legitimately encode smaller than a
downscaled variant for low-entropy images (e.g. flat-color art), so byte-size
comparison is not a reliable inclusion signal. This is covered by
`test_transform_sync_keeps_resized_and_thumbnail_even_if_encoded_larger`.

`PillowImageTransformer`'s bounded-admission slot (`max_workers + queue_limit`)
is owned by the underlying executor future's lifetime, not by the awaiting
caller's lifetime. A caller timeout or cancellation does not force-cancel the
blocking transformation in the thread pool, and the slot is released exactly
once when that future resolves. This keeps `max_workers + queue_limit` an
accurate bound on in-flight plus queued work even under caller timeouts.

Audio metadata sanitization follows the same bounded executor contract. Upload
and archive import await the shared app-lifetime sanitizer; saturation and
processing timeouts use `MEDIA_TRANSFORM_BUSY`, and a caller timeout or
cancellation keeps its admission slot until the parser thread finishes.

In production, image transformation and audio sanitization run in the dedicated
`media-transform` service on a private internal network shared only with the
application. The service accepts bounded raw media requests and returns typed
metadata with binary results; it does not own authentication, storage, or
database transactions. The application retains validation and persistence
ownership. The optional `FILOMESA_MEDIA_TRANSFORM_ENDPOINT` setting selects the
remote service; production Compose sets it to `http://media-transform:41001`.
When unset, the application uses the local implementation, as in development.
If a configured service is unavailable, saturated, or times out, the
application returns `MEDIA_TRANSFORM_BUSY` without falling back to local
parsing. Container separation narrows credentials and network reachability but
shares the host kernel, so it is not a complete sandbox.

## Message Part / Asset Validation Ownership

`MediaAsset` is the only owner of the original filename and original size
(`source_size_bytes`). `ImagePart`/`InputAudioPart` are reference-only: they do
not carry either value, the save request schemas reject them (HTTP 422), and
persisted JSON from earlier data is read tolerantly and re-serialized without
them. Message responses add `filename` and `original_size_bytes` from the
asset; both stay nullable because the asset columns are nullable. Each use case
that returns messages looks the metadata up for the unique asset IDs it returns
(one owner-scoped bulk query, no variant or blob access) inside its own
transaction and hands it to presentation as typed values; presentation never
queries. A persisted part whose asset is missing or foreign fails response
construction with `INTERNAL_ERROR` instead of fabricating metadata. Temporary
export keeps its own ownership/lifecycle errors and returns the metadata from
that owner-checked lookup.

`save_message_internal` (chat message persistence transaction) owns validating
that a request's `ImagePart`/`InputAudioPart` matches the media asset it
references: the asset's `purpose` (vision/audio), and the part's `media_type`
(and, for audio, `format`) against the registered original variant's canonical
`content_type`. This runs inside the same transaction as asset locking,
temporary-to-persistent promotion, and reference-row insertion, so a mismatch
rejects the whole message with no partial mutation. Other `ContentPart` kinds
with a `media_asset_id` (`OutputAudioPart`, `DocumentPart`) are outside this
contract because `SaveChatMessageRequest` never accepts them.

Referencing an existing `persistent` asset uses the same `media_asset_id`
contract as a fresh upload; there is no separate "existing media" request
shape. Persistent assets are left untouched (no state/`expires_at` change) when
re-referenced from a new message or session.

## Reference State And Cleanup

Reference state is derived from explicit media-reference records, not from
scanning message JSON. Deletion is safe only when domain reference rules say the
asset is not needed. Cleanup jobs should be idempotent and observable.

Temporary ZIP import returns a message snapshot without creating a chat session
or message rows. Its imported media uses the temporary asset lifecycle and the
same expiry window as uploads; the existing expired-temporary-asset cleanup owns
removal after that window.

When the final message link is removed, the deletion transaction records the
database orphaning time on the persistent asset row. This DB asset state is
separate from a raw S3 orphan: the scheduled asset cleanup path uses persisted
asset references, while integrity scanning and Admin Orphans continue to own
objects that have no corresponding database asset.

Deleting a claimed orphan asset is a two-phase operation with a single owner
for each phase's failure: the DB claim transaction (asset re-validated and
transitioned to `DELETING`) commits first, then storage is deleted, and only
then is the asset's DB row deleted. A storage deletion failure leaves the
asset `DELETING` with no DB row deleted; that state is owned by the scheduled
cleanup job's stale-claim retry, not by the caller that attempted the
deletion. This two-phase pattern is shared by every claim-then-delete cleanup
path (orphan assets, expired temporary assets, admin-claimed assets), so
storage/DB deletion ordering and failure recovery do not diverge by caller.

## Delivery

Content delivery should use the representation selector and preserve safe
download filenames from the API/database contract. The
administrator-only `/api/status` reports storage as bucket `HEAD`
reachability; it does not imply that writes or deletes work (use
`storage write-health` for that) and exposes no credentials or provider
internals.

`storage write-health` is an explicit operator probe for the runtime storage
configuration. It writes a short-lived object under the reserved
`media/_health/write-probe/` prefix and deletes it immediately. The command
uses the same environment and owner-only storage config file sources as the
runtime; environment values take precedence over file values. It does not
provision a bucket or require database settings. A failed delete reports the
probe key so an operator can remove a leftover object manually. Repeated delete
failures can leave multiple probe objects because automatic cleanup is not part
of this contract.
