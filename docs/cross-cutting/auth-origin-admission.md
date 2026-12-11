# Cross-Cutting / Origin Admission And Credential Precedence

Origin admission is added on top of the double-submit check and never replaces it.

- Login always requires a trusted origin, whatever `Authorization` carries.
  Refresh is cookie-only: any `Authorization` header is rejected, and the
  refresh cookie alone still requires a trusted origin.
- A submitted `Authorization` header is the only credential considered. A
  malformed, empty, non-Bearer, or invalid value fails authentication and never
  falls back to the session cookie; a valid API key takes precedence over
  coexisting cookies and needs no Origin. Browser-session-only endpoints reject
  the header.
- Other cookie-backed unsafe requests require a trusted origin and the
  double-submit token. Safe methods are unchanged.

Trusted origins are the exact normalized (scheme, hostname, default-port) match
of the configured CORS origins or the effective application origin. The
default CORS origin list is empty, so a new deployment trusts only the
effective application origin. Prefix
matches, `null`, and wildcards are never admitted.

| Origin | Referer fallback | Decision |
| --- | --- | --- |
| trusted | ignored | pass |
| present but untrusted, `null`, malformed, or empty | not used | 403 `CSRF_TOKEN_INVALID` |
| absent | trusted origin (path allowed) | pass |
| absent | untrusted, malformed, or absent | 403 `CSRF_TOKEN_INVALID` |

Fetch Metadata neither overrides explicit trust nor substitutes for origin
evidence. The effective application origin is the ASGI scheme after uvicorn's
trusted-proxy handling plus the public `Host` header. A reverse proxy must
preserve the public `Host` and forward the scheme only from a peer listed in
`FILOMESA_PROXY_PEER`; raw `X-Forwarded-Host`/`X-Forwarded-Proto` are never
trusted by the application, and any other public origin must be added to the
CORS origins explicitly.
