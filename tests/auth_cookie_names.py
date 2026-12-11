"""Literal cookie names a browser stores for the default (`Secure`) test settings.

Literals are deliberate: they are the independent expectation for the naming rule owned by
`filomesa.presentation.constants.auth_cookie_name`.
"""

SESSION_COOKIE = "__Secure-filomesa_session"
REFRESH_COOKIE = "__Secure-filomesa_refresh_token"
CSRF_COOKIE = "__Secure-filomesa_csrf_token"

# Names stored when the deployment issues non-`Secure` cookies (plain HTTP development).
INSECURE_SESSION_COOKIE = "filomesa_session"
INSECURE_REFRESH_COOKIE = "filomesa_refresh_token"
INSECURE_CSRF_COOKIE = "filomesa_csrf_token"
