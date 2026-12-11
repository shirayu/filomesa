# Frontend / Architecture / Notification Error Boundary

The API error boundary converts untrusted response-shaped values into the
frontend's trusted `ErrorResponse` contract before notification adaptation.
It is owned by `frontend/src/types/errorResponse.ts` and uses the generated
`zErrorResponse` schema as its source of truth.

## Runtime Validation

The shared parser validates the complete generated schema, including occurrence
identity, nullable fields, category, workflow policy metadata, and debug shape.
A payload that fails validation remains a generic client error. Both
`BackendResponseError` and its `StreamingError` subtype validate through this
parser before entering the trusted error path, so a partial error-shaped object
cannot produce a backend notification.

## Notification Projection

The operation adapter maps a validated backend error to an explicit
notification projection. `NotificationErrorDetails` retains error code,
localized reason, retryability, occurrence identities, timestamp, and
allowlisted debug details; `detail` and `context` are carried separately by
`NotificationDetails`. `category`, `workflow_error_policy`, `expected_version`, and
`upgrade_required` are validated at the API boundary but are not notification
fields in this contract. Adding them to notification display or history
requires a later contract change.

Backend `context` remains an open JSON value vocabulary because its meaning is
defined by the backend ErrorResponse contract. For chat stream failures, the
stream owner reprojects validated provider detail using the generated detail
limit and retains only status, provider type/code, stream phase, timeout kind/duration,
and chunk count. It drops debug data and every unrecognized context key before
notification reporting. This keeps upstream operational diagnostics available
in chat notification history without making credentials, request/response
payloads, or stack data part of that display contract. This disclosure is for
authenticated request owners in home/self-hosted deployments; upstream messages
may include internal hostnames, paths, or model filenames. Reassess this policy
before multi-tenant deployment. Other API notification owners retain the
existing ErrorResponse projection policy.
