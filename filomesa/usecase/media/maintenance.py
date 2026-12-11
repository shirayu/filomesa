"""Use cases for media integrity scanning and automatic cleanup.

Re-exports all maintenance use cases from their sub-modules for a stable import surface.
"""

from filomesa.usecase.media.cleanup_expired_temporary_assets import (
    CleanupExpiredTemporaryAssetsUseCase,
    CleanupExpiredTemporaryAssetsUseCaseRequest,
    CleanupExpiredTemporaryAssetsUseCaseResult,
)
from filomesa.usecase.media.maintenance_cleanup import (
    CleanupExpiredPendingMediaUseCase,
    CleanupExpiredPendingMediaUseCaseRequest,
    CleanupExpiredPendingMediaUseCaseResult,
)
from filomesa.usecase.media.maintenance_scan import (
    ScanMediaIntegrityUseCase,
    ScanMediaIntegrityUseCaseRequest,
    ScanMediaIntegrityUseCaseResult,
)
from filomesa.usecase.media.orphan_asset_cleanup import (
    CleanupOrphanedMediaAssetsUseCase,
    CleanupOrphanedMediaAssetsUseCaseRequest,
    CleanupOrphanedMediaAssetsUseCaseResult,
)

__all__ = [
    "CleanupExpiredPendingMediaUseCase",
    "CleanupExpiredPendingMediaUseCaseRequest",
    "CleanupExpiredPendingMediaUseCaseResult",
    "CleanupExpiredTemporaryAssetsUseCase",
    "CleanupExpiredTemporaryAssetsUseCaseRequest",
    "CleanupExpiredTemporaryAssetsUseCaseResult",
    "CleanupOrphanedMediaAssetsUseCase",
    "CleanupOrphanedMediaAssetsUseCaseRequest",
    "CleanupOrphanedMediaAssetsUseCaseResult",
    "ScanMediaIntegrityUseCase",
    "ScanMediaIntegrityUseCaseRequest",
    "ScanMediaIntegrityUseCaseResult",
]
