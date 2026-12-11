"""Closed status vocabulary for administrator release update information."""

from enum import StrEnum


class ReleaseUpdateStatus(StrEnum):
    """Whether a newer stable application release could be confirmed."""

    UPDATE_AVAILABLE = "update_available"
    UP_TO_DATE = "up_to_date"
    UNAVAILABLE = "unavailable"
