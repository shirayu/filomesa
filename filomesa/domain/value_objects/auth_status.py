from enum import StrEnum


class AuthStatus(StrEnum):
    AUTHENTICATED = "authenticated"
    EXPIRED = "expired"
    UNAUTHENTICATED = "unauthenticated"
