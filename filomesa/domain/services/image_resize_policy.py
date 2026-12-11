"""Image resize policy domain service."""

from filomesa.domain.value_objects.system_config import ClientImageResizePolicy


def derive_effective_resize(policy: ClientImageResizePolicy, user_enabled: bool) -> bool:
    """Derive effective image resize setting from system policy and user setting."""
    if policy == ClientImageResizePolicy.REQUIRED:
        return True
    if policy == ClientImageResizePolicy.DISABLED:
        return False
    return user_enabled
