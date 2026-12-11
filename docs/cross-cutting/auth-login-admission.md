# Cross-Cutting / Local Password Login Admission

## Local Password Login Admission

Local-password login admission is process-local and keyed by the exact submitted
username used by credential lookup, after the authentication use case rejects
usernames longer than the registered username limit and passwords longer than
the registered password limit. Oversized credentials return the same invalid
credentials error without entering admission or credential verification. One
attempt per admitted username may be active at a time. Credential failures retain a username penalty for 15 minutes after the
last completed credential failure; success clears it. The delay after completed
failure counts 1–5 is zero, then 1, 2, 4, 8, 16, 32, 64, 128, 256, and 512
seconds for counts 6–15, and 900 seconds from count 16 onward. Delays start when
verification completes. Requests rejected by the delay or same-name reservation
receive 429 with `Retry-After`; a full live map (size owned by
`filomesa/infrastructure/security/login_admission.py`) also refuses new names
rather than evicting active penalties or admitting them untracked.

The login pool performs both stored-hash and dummy-hash verification for
credential lookup misses. Its bounded executor is separate from the executor
used by authenticated password change and administrator reset. This preserves
processing capacity for authenticated password operations during anonymous
login load; it does not guarantee login availability under pool saturation or a
targeted username attack. Admission state is not shared between processes and
is lost on restart. IP/proxy trust admission, CAPTCHA, MFA, distributed counters,
and fair scheduling remain separate follow-up work.
