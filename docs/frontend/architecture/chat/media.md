# Media

This document owns chat attachment lifecycle, persisted media references, and
filename/identity contracts.

## Attachments And Media

Media upload creates storage/database state before it becomes part of a message.
The chat UI must respect the media lifecycle: draft assets can be removed,
failed uploads must be recoverable, and persisted message assets must not be
silently detached without a backend operation.

User-facing filenames come from the API/database contract, not S3 metadata.
Inline text attachment filenames are validated `TextAttachmentFilename` values.
Editing retained text attachments may use `TextAttachmentIdentity` for local UI
state, but that identity is not an API payload identifier.

Text attachments remain inline message content. The message text limit counts
the UTF-8 bytes of every text part and inline text attachment together; the
generated `message_text_max_bytes` setting supplies the same configurable
boundary to the composer and message editor. The separate text attachment
count limit is removed; input acceptance depends on the combined byte limit.

Chat ZIP archives keep the response `filename` and `original_size_bytes` in
`chat.json`/`chat.toml` as informational document metadata. Import takes the
filename from the document (an absent or null filename stays unknown), requires
`export_relative_path` for image and input-audio parts, and recalculates the
asset's source size from the archive member bytes. The document's size claim is
never authoritative and historical upload size is not preserved. Import also
requires a supported `export_info.format_version` and rejects missing or
unsupported versions. This portable-document version is independent of media
filename and size compatibility and of the runtime workflow schema version;
version vocabularies are owned by the generated API contract.

Temporary ZIP import uses the generated session-free import response and keeps
the returned media references in the current temporary chat. Those assets follow
the existing temporary media expiry behavior; the frontend does not re-upload
them or persist a session.

Chat ZIP exports use the generated `CHAT_EXPORT_FILENAME_CONTRACT` for the
stable `chat-export-YYYY-MM-DDTHH-mm-ss.zip` grammar. Backend response headers
and frontend browser downloads generate their UTC timestamp independently, so
the frontend does not consume `Content-Disposition` or require the timestamp
values to match.

When media inclusion is enabled but a chat has no persisted session available,
the frontend keeps the ZIP packaging contract and places the JSON export in
`chat.json`. A warning explains that media could not be included.

Authenticated temporary chats use the generated temporary-export request and
send the active-path snapshot to the server. The server owns document
serialization and media ownership checks: JSON and TOML without media are
direct documents, while either format with media is an `application/zip`
response containing the server-defined document and media members. The
frontend owns only snapshot projection, the UTC outer filename, and the
response download. It preserves every content part in the request, including
parts that are not currently converted to media members.

If authentication is already expired at click time, or the temporary export
request returns HTTP 401, the frontend performs the existing local fallback
once. The temporary export request and Blob body read share a finite 120-second
deadline. A deadline, network rejection, or HTTP 408, 429, or 5xx response also
uses the current in-memory snapshot for a local JSON export. Other HTTP 4xx
responses and successful responses that violate the Blob, MIME type, or media
metadata contract remain errors. This deadline belongs only to temporary chat
export; it is not a default for other API calls.

The local fallback cannot retrieve media bytes or serialize TOML. When those
options were selected, the frontend warns that the downloaded JSON or JSON-only
ZIP omits the requested format or media. A positive skipped-media response
header on a successful server ZIP produces one generic warning; the frontend
does not infer the reason or re-interpret ZIP members. Temporary export ZIPs
are not covered by the frontend import/readback compatibility contract.

Image and input-audio parts are references to a media asset. `MediaAsset` owns
the original filename and original size; both may be unknown (`null`) and the
frontend never turns an unknown size into 0. Message responses add `filename`
and `original_size_bytes` to these parts from the asset, and local parts built
from an attachment carry the same fields so the UI renders one shape. Save and
edit builders project the reference fields (`id`, `type`, `media_type`,
`media_asset_id`, `format`/`quality_hint`) explicitly instead of spreading a
response part, because the save contract rejects the response-only fields.
Edit totals count only known sizes and exclude unknown ones. Media metadata is
excluded from retry identity because it does not change the referenced asset.

## Canonical Image Content Type Handoff

The backend transforms every vision upload into a canonical variant set (see
[Storage](../../../cross-cutting/storage.md)) regardless of client-side resize, so the
upload request's MIME type is not the content type stored for the asset.
`ImagePart.media_type` must therefore come from `MediaUploadResponse.content_type`
(or an inventory item's `content_type` for existing-asset reuse), never from the
blob/File MIME used for the upload request or for local preview rendering.

Image attachment state (`AttachedImage`, `EditPendingImage`) keeps these two
values in separate fields: `mimeType` is the real MIME of the local preview
blob, and `contentType` is the canonical value consumed when building
`ImagePart`. Producers that build parts for send/edit (`useImageAttachment`,
`messageEditAttachmentUtils`) read `contentType`, not `mimeType`.

Composer image preparation observes the attachment upload's abort signal.
Removing an image or disposing the composer stops pending decode work, prevents
later preparation results from starting an upload, and releases the temporary
decode URL. A canvas conversion already submitted to `toBlob` cannot be stopped;
its late result is ignored after cancellation.
