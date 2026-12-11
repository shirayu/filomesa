"""Provider request bounds shared by API validation and generated clients."""

from typing import Final

PROVIDER_NAME_MIN_LENGTH: Final[int] = 1
PROVIDER_NAME_MAX_LENGTH: Final[int] = 128
PROVIDER_TIMEOUT_SECONDS_MIN: Final[int] = 1
PROVIDER_TIMEOUT_SECONDS_MAX: Final[int] = 600
