from enum import StrEnum


class ModelAvailability(StrEnum):
    """Backend-owned meaning of a `/api/models` response.

    Computed from the provider registry observation, not inferred by callers
    from `models` being empty: `no-active-provider` (zero active providers),
    `partial-failure` (one or more provider fetch errors, regardless of
    whether any models were still returned), `no-models` (active providers
    exist, none failed, but the combined catalog is empty), and `available`
    otherwise.
    """

    AVAILABLE = "available"
    NO_ACTIVE_PROVIDER = "no-active-provider"
    NO_MODELS = "no-models"
    PARTIAL_FAILURE = "partial-failure"
