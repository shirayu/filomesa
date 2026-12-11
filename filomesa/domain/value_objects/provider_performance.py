"""Provider runtime performance telemetry value objects."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, model_validator

from filomesa.domain.value_objects.identifiers import ByteSize

Percentage = Annotated[float, Field(ge=0.0, le=100.0, description="Percentage value from 0 to 100")]
TemperatureCelsius = Annotated[int, Field(ge=-273, description="Temperature in degrees Celsius")]
PowerWatts = Annotated[float, Field(ge=0.0, description="Power draw in watts")]
LoadAverage = Annotated[float, Field(ge=0.0, description="System load average")]


class NetworkIoPerformanceStat(BaseModel):
    """Single network interface throughput counter sample."""

    name: str
    received_size_bytes: ByteSize
    sent_size_bytes: ByteSize


class SystemPerformanceStat(BaseModel):
    """Host-level resource telemetry sample."""

    cpu_utilization_percent_per_core: list[Percentage]
    ram_total_size_bytes: ByteSize
    ram_used_size_bytes: ByteSize
    ram_free_size_bytes: ByteSize
    swap_total_size_bytes: ByteSize
    swap_used_size_bytes: ByteSize
    load_average_1m: LoadAverage
    load_average_5m: LoadAverage
    load_average_15m: LoadAverage
    network_io: list[NetworkIoPerformanceStat]


class GpuPerformanceStat(BaseModel):
    """Single GPU performance telemetry sample."""

    # lint: primitive-type-exempt - upstream device id (e.g. PCI address) in API responses; not a domain identity
    gpu_id: str
    name: str
    temperature_celsius: TemperatureCelsius | None = None
    vram_temperature_celsius: TemperatureCelsius | None = None
    gpu_utilization_percent: Percentage | None = None
    vram_used_size_bytes: ByteSize
    vram_total_size_bytes: ByteSize
    fan_speed_percent: Percentage | None = None
    power_draw_watts: PowerWatts | None = None


class ProviderPerformanceStats(BaseModel):
    """Sampled performance telemetry for a provider.

    Contract: gpus is one current sample per physical GPU (unique gpu_id),
    never a time series. Upstream telemetry sources such as llama-swap's
    /api/performance return a buffered history of many samples per GPU;
    infrastructure adapters must collapse that history to the latest sample
    per gpu_id before constructing this model. This invariant is enforced
    here so a future adapter cannot silently regress into re-emitting
    history rows as duplicate GPUs.
    """

    sampled_at: datetime
    system: SystemPerformanceStat | None = None
    gpus: list[GpuPerformanceStat]
    # True while the provider's GPU monitors are paused until a model is loaded, which explains an empty gpus.
    gpu_monitoring_waiting_for_model: bool = False

    @model_validator(mode="after")
    def _check_unique_gpu_ids(self) -> ProviderPerformanceStats:
        # lint: primitive-type-exempt - upstream device ids in API responses; not domain identities
        gpu_ids = [gpu.gpu_id for gpu in self.gpus]
        if len(gpu_ids) != len(set(gpu_ids)):
            raise ValueError(f"gpus must contain at most one entry per gpu_id, got duplicates in {gpu_ids}")
        return self


__all__ = [
    "GpuPerformanceStat",
    "LoadAverage",
    "NetworkIoPerformanceStat",
    "Percentage",
    "PowerWatts",
    "ProviderPerformanceStats",
    "SystemPerformanceStat",
    "TemperatureCelsius",
]
