"""Settings for bounded Semaphore+ThreadPoolExecutor async offload services."""

from typing import Final

from pydantic import BaseModel, Field

IMAGE_TRANSFORMER_DEFAULT_MAX_WORKERS: Final[int] = 2
IMAGE_TRANSFORMER_DEFAULT_QUEUE_LIMIT: Final[int] = 8
IMAGE_TRANSFORMER_DEFAULT_ACQUIRE_TIMEOUT_SECONDS: Final[float] = 5.0
IMAGE_TRANSFORMER_DEFAULT_TRANSFORM_TIMEOUT_SECONDS: Final[float] = 60.0
MEDIA_TRANSFORM_HTTP_REQUEST_TIMEOUT_SECONDS: Final[float] = 70.0
MEDIA_TRANSFORM_HTTP_CONNECT_TIMEOUT_SECONDS: Final[float] = 5.0
MEDIA_TRANSFORM_HTTP_POOL_TIMEOUT_SECONDS: Final[float] = 1.0
MEDIA_TRANSFORM_HTTP_WRITE_TIMEOUT_SECONDS: Final[float] = 15.0
MEDIA_TRANSFORM_HTTP_READ_TIMEOUT_SECONDS: Final[float] = 65.0
PASSWORD_HASHER_DEFAULT_MAX_WORKERS: Final[int] = 2
PASSWORD_HASHER_DEFAULT_QUEUE_LIMIT: Final[int] = 8
PASSWORD_HASHER_DEFAULT_ACQUIRE_TIMEOUT_SECONDS: Final[float] = 5.0
PASSWORD_HASHER_DEFAULT_CALL_TIMEOUT_SECONDS: Final[float] = 10.0


class ImageTransformerSettings(BaseModel):
    """Settings for the bounded Pillow image transformation service."""

    max_workers: int = Field(
        ...,
        gt=0,
        description="Number of worker threads in the ThreadPoolExecutor",
    )
    queue_limit: int = Field(
        ...,
        ge=0,
        description="Extra slots beyond max_workers allowed to queue before returning busy",
    )
    acquire_timeout: float = Field(
        ...,
        gt=0,
        description="Seconds to wait for a Semaphore slot before returning busy",
    )
    transform_timeout: float = Field(
        ...,
        gt=0,
        description="Maximum seconds a single image transformation may run before caller is notified as busy",
    )


class PasswordHasherSettings(BaseModel):
    """Settings for the bounded async password hash/verify offload service."""

    max_workers: int = Field(
        default=PASSWORD_HASHER_DEFAULT_MAX_WORKERS,
        gt=0,
        description="Number of worker threads in the ThreadPoolExecutor",
    )
    queue_limit: int = Field(
        default=PASSWORD_HASHER_DEFAULT_QUEUE_LIMIT,
        ge=0,
        description="Extra slots beyond max_workers allowed to queue before returning busy",
    )
    acquire_timeout: float = Field(
        default=PASSWORD_HASHER_DEFAULT_ACQUIRE_TIMEOUT_SECONDS,
        gt=0,
        description="Seconds to wait for a Semaphore slot before returning busy",
    )
    call_timeout: float = Field(
        default=PASSWORD_HASHER_DEFAULT_CALL_TIMEOUT_SECONDS,
        gt=0,
        description="Maximum seconds a single hash/verify call may run before caller is notified as busy",
    )
