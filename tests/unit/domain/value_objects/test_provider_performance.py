"""Contract tests for ProviderPerformanceStats.

ProviderPerformanceStats.gpus is a current-sample contract: one entry per
physical GPU (unique gpu_id), never a time series. Infrastructure adapters
(e.g. the llama-swap client in model_manager.py) are responsible for
collapsing upstream history into this shape; this model enforces the
invariant so a future adapter cannot silently regress into emitting
duplicate GPU rows.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.provider_performance import (
    GpuPerformanceStat,
    NetworkIoPerformanceStat,
    ProviderPerformanceStats,
    SystemPerformanceStat,
)


def _gpu(gpu_id: str, used: int = 1024, total: int = 2048) -> GpuPerformanceStat:
    return GpuPerformanceStat(gpu_id=gpu_id, name="RTX 4090", vram_used_size_bytes=used, vram_total_size_bytes=total)


def test_unique_gpu_ids_accepted() -> None:
    stats = ProviderPerformanceStats(
        sampled_at=datetime.now(UTC), gpus=[_gpu("pci:0000:01:00.0"), _gpu("pci:0000:11:00.0")]
    )

    assert [gpu.gpu_id for gpu in stats.gpus] == ["pci:0000:01:00.0", "pci:0000:11:00.0"]


def test_empty_gpus_accepted() -> None:
    stats = ProviderPerformanceStats(sampled_at=datetime.now(UTC), gpus=[])

    assert stats.gpus == []


def test_duplicate_gpu_id_rejected() -> None:
    """Rejects the exact shape a ring-buffer history dump would produce."""
    with pytest.raises(ValidationError, match="gpus must contain at most one entry per gpu_id"):
        ProviderPerformanceStats(
            sampled_at=datetime.now(UTC),
            gpus=[_gpu("pci:0000:01:00.0", used=1000), _gpu("pci:0000:01:00.0", used=1500)],
        )


def test_gpu_percentage_rejects_out_of_range_values() -> None:
    with pytest.raises(ValidationError):
        GpuPerformanceStat(
            gpu_id="pci:0000:01:00.0",
            name="RTX 4090",
            gpu_utilization_percent=101,
            vram_used_size_bytes=1024,
            vram_total_size_bytes=2048,
        )


def test_system_byte_counters_reject_negative_values() -> None:
    with pytest.raises(ValidationError):
        SystemPerformanceStat(
            cpu_utilization_percent_per_core=[10],
            ram_total_size_bytes=2048,
            ram_used_size_bytes=1024,
            ram_free_size_bytes=1024,
            swap_total_size_bytes=0,
            swap_used_size_bytes=0,
            load_average_1m=0,
            load_average_5m=0,
            load_average_15m=0,
            network_io=[NetworkIoPerformanceStat(name="eth0", received_size_bytes=-1, sent_size_bytes=0)],
        )


def test_gpu_monitoring_waiting_for_model_defaults_to_false() -> None:
    stats = ProviderPerformanceStats(sampled_at=datetime.now(UTC), gpus=[])

    assert stats.gpu_monitoring_waiting_for_model is False
