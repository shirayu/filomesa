"""llama-swap performance payload parsing (llama-swap v278+ ``devices`` + ``series`` shape)."""

from __future__ import annotations

import logging
import math
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Final

import httpx2
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from filomesa.domain.value_objects.identifiers import ByteSize
from filomesa.domain.value_objects.provider_performance import (
    GpuPerformanceStat,
    LoadAverage,
    NetworkIoPerformanceStat,
    Percentage,
    PowerWatts,
    ProviderPerformanceStats,
    SystemPerformanceStat,
    TemperatureCelsius,
)

logger = logging.getLogger(__name__)

# llama-swap drops readings older than three sampling intervals (5 s by default). A series whose newest
# sample is older than this belongs to a monitor that stopped (GPU monitors pause while no model is
# loaded), so it must not be shown as a current value even though its history is still returned.
_STALE_AFTER_MS: Final = 15_000
_UNIX_EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)

# The domain types own every range; reusing them here keeps "abnormal" defined in one place.
_PERCENT: Final = TypeAdapter(Percentage)
_CELSIUS: Final = TypeAdapter(TemperatureCelsius)
_WATTS: Final = TypeAdapter(PowerWatts)
_LOAD: Final = TypeAdapter(LoadAverage)
_BYTES: Final = TypeAdapter(ByteSize)

_KIND_SYSTEM: Final = "system"
_KIND_CPU: Final = "cpu"
_KIND_NET: Final = "net"
_KIND_GPU: Final = "gpu"

_METRIC_CPU_UTIL: Final = "cpu.util"
_METRIC_MEM_TOTAL: Final = "mem.total"
_METRIC_MEM_USED: Final = "mem.used"
_METRIC_MEM_FREE: Final = "mem.free"
_METRIC_SWAP_TOTAL: Final = "swap.total"
_METRIC_SWAP_USED: Final = "swap.used"
_METRIC_LOAD_1: Final = "load.1m"
_METRIC_LOAD_5: Final = "load.5m"
_METRIC_LOAD_15: Final = "load.15m"
_METRIC_NET_RECV: Final = "net.recv"
_METRIC_NET_SENT: Final = "net.sent"
_METRIC_GPU_UTIL: Final = "gpu.util"
_METRIC_GPU_MEM_USED: Final = "gpu.mem.used"
_METRIC_GPU_MEM_TOTAL: Final = "gpu.mem.total"
_METRIC_GPU_TEMP: Final = "gpu.temp"
_METRIC_GPU_MEM_TEMP: Final = "gpu.mem.temp"
_METRIC_GPU_FAN: Final = "gpu.fan"
_METRIC_GPU_POWER: Final = "gpu.power"


class _Device(BaseModel):
    """llama-swap's apiPerfDev: one monitored device."""

    # lint: primitive-type-exempt - upstream device id (e.g. PCI address); not a domain identity
    device_id: str = Field(validation_alias="id")
    kind: str
    index: int = 0
    name: str = ""


class _Series(BaseModel):
    """llama-swap's apiPerfLine: one metric of one device over time (``t`` unix ms, parallel to ``v``)."""

    device: str
    metric: str
    t: list[int]
    v: list[float]


class _EnabledProbe(BaseModel):
    """Just the ``enabled`` flag; a disabled llama-swap answers ``{"enabled": false}`` with nothing else."""

    enabled: bool


class _PerformanceEnvelope(BaseModel):
    """Response envelope for GET /api/performance.

    ``devices`` and ``series`` are required: a payload without them (for example the pre-v278
    ``gpu_stats``/``sys_stats`` shape) must fail validation rather than parse as "no GPUs".
    """

    enabled: bool
    now: int
    devices: list[_Device]
    series: list[_Series]
    # Names of monitors that only run while a model is loaded and are currently stopped (GPU monitors by default).
    waiting_for_model: list[str] = Field(default_factory=list, validation_alias="waitingForModel")


class _Sample(BaseModel):
    t_ms: int
    value: float


def parse_performance_response(response: httpx2.Response) -> ProviderPerformanceStats | None:
    """Parse a llama-swap performance response into provider-neutral current stats."""
    body = response.json()
    if not _EnabledProbe.model_validate(body).enabled:
        return None
    envelope = _PerformanceEnvelope.model_validate(body)

    devices = _first_device_per_key(envelope.devices)
    current = _current_samples(envelope)
    gpus = [gpu for device in devices if device.kind == _KIND_GPU and (gpu := _build_gpu(device, current))]
    host_key = next((d.device_id for d in devices if d.kind == _KIND_SYSTEM), None)
    system = _build_system(host_key, devices, current) if host_key is not None else None
    if not gpus and system is None:
        # nothing current to report; an empty result stamped with a fresh time would look like a live sample
        return None

    reported_devices: set[str] = {gpu.gpu_id for gpu in gpus}
    if host_key is not None:
        reported_devices.add(host_key)
    sample_times = [sample.t_ms for (device_id, _), sample in current.items() if device_id in reported_devices]
    return ProviderPerformanceStats(
        sampled_at=_from_unix_ms(max(sample_times, default=envelope.now)),
        system=system,
        gpus=gpus,
        gpu_monitoring_waiting_for_model=bool(envelope.waiting_for_model),
    )


def _first_device_per_key(devices: list[_Device]) -> list[_Device]:
    """Keep the first device for each id; a repeated id would otherwise yield duplicate GPUs."""
    seen: set[str] = set()
    unique: list[_Device] = []
    for device in devices:
        if device.device_id not in seen:
            seen.add(device.device_id)
            unique.append(device)
    return unique


def _read[T](
    current: dict[tuple[str, str], _Sample],
    device_key: str,
    metric: str,
    adapter: TypeAdapter[T],
    convert: Callable[[float], float] = float,
) -> T | None:
    """Current value of one metric checked against its domain type, or None when absent or out of range.

    An out-of-range value is dropped (never clamped) and logged by device and metric only, so one bad reading
    cannot discard the rest of the telemetry.
    """
    sample = current.get((device_key, metric))
    if sample is None:
        return None
    if not math.isfinite(sample.value):
        # JSON allows NaN/Infinity; neither is a reading, and some domain types accept infinity
        logger.warning("Dropping non-finite performance metric %s of device %s", metric, device_key)
        return None
    try:
        return adapter.validate_python(convert(sample.value))
    except ValidationError:
        logger.warning("Dropping out-of-range performance metric %s of device %s", metric, device_key)
        return None


def _current_samples(envelope: _PerformanceEnvelope) -> dict[tuple[str, str], _Sample]:
    """Newest sample per (device, metric), dropping series whose newest sample is stale."""
    current: dict[tuple[str, str], _Sample] = {}
    for series in envelope.series:
        # strict zip: parallel arrays of different length mean a malformed payload (ValueError -> no telemetry)
        points = list(zip(series.t, series.v, strict=True))
        if not points:
            continue
        newest_t, newest_value = max(points, key=lambda point: point[0])
        if envelope.now - newest_t > _STALE_AFTER_MS:
            continue
        key = (series.device, series.metric)
        known = current.get(key)
        # the same (device, metric) can be reported by several sources; the newest sample wins
        if known is None or newest_t > known.t_ms:
            current[key] = _Sample(t_ms=newest_t, value=newest_value)
    return current


def _build_gpu(device: _Device, current: dict[tuple[str, str], _Sample]) -> GpuPerformanceStat | None:
    key = device.device_id
    mem_used = _read(current, key, _METRIC_GPU_MEM_USED, _BYTES, round)
    mem_total = _read(current, key, _METRIC_GPU_MEM_TOTAL, _BYTES, round)
    if mem_used is None or mem_total is None:
        return None
    return GpuPerformanceStat(
        gpu_id=key,
        name=device.name,
        temperature_celsius=_read(current, key, _METRIC_GPU_TEMP, _CELSIUS, round),
        vram_temperature_celsius=_read(current, key, _METRIC_GPU_MEM_TEMP, _CELSIUS, round),
        gpu_utilization_percent=_read(current, key, _METRIC_GPU_UTIL, _PERCENT),
        vram_used_size_bytes=mem_used,
        vram_total_size_bytes=mem_total,
        fan_speed_percent=_read(current, key, _METRIC_GPU_FAN, _PERCENT),
        power_draw_watts=_read(current, key, _METRIC_GPU_POWER, _WATTS),
    )


def _build_system(
    host_key: str, devices: list[_Device], current: dict[tuple[str, str], _Sample]
) -> SystemPerformanceStat | None:
    """Build system stats, or None when any required host metric is missing, stale or out of range."""
    mem_total = _read(current, host_key, _METRIC_MEM_TOTAL, _BYTES, round)
    mem_used = _read(current, host_key, _METRIC_MEM_USED, _BYTES, round)
    mem_free = _read(current, host_key, _METRIC_MEM_FREE, _BYTES, round)
    swap_total = _read(current, host_key, _METRIC_SWAP_TOTAL, _BYTES, round)
    swap_used = _read(current, host_key, _METRIC_SWAP_USED, _BYTES, round)
    load_1 = _read(current, host_key, _METRIC_LOAD_1, _LOAD)
    load_5 = _read(current, host_key, _METRIC_LOAD_5, _LOAD)
    load_15 = _read(current, host_key, _METRIC_LOAD_15, _LOAD)
    if (
        mem_total is None
        or mem_used is None
        or mem_free is None
        or swap_total is None
        or swap_used is None
        or load_1 is None
        or load_5 is None
        or load_15 is None
    ):
        return None
    return SystemPerformanceStat(
        cpu_utilization_percent_per_core=_per_core_utilization(devices, current),
        ram_total_size_bytes=mem_total,
        ram_used_size_bytes=mem_used,
        ram_free_size_bytes=mem_free,
        swap_total_size_bytes=swap_total,
        swap_used_size_bytes=swap_used,
        load_average_1m=load_1,
        load_average_5m=load_5,
        load_average_15m=load_15,
        network_io=_network_interfaces(devices, current),
    )


def _network_interfaces(
    devices: list[_Device], current: dict[tuple[str, str], _Sample]
) -> list[NetworkIoPerformanceStat]:
    interfaces: list[NetworkIoPerformanceStat] = []
    for device in devices:
        if device.kind != _KIND_NET:
            continue
        recv = _read(current, device.device_id, _METRIC_NET_RECV, _BYTES, round)
        sent = _read(current, device.device_id, _METRIC_NET_SENT, _BYTES, round)
        if recv is not None and sent is not None:
            interfaces.append(
                NetworkIoPerformanceStat(name=device.name, received_size_bytes=recv, sent_size_bytes=sent)
            )
    return interfaces


def _per_core_utilization(devices: list[_Device], current: dict[tuple[str, str], _Sample]) -> list[float]:
    """Per-core utilization in core order, or [] when any core lacks a valid current sample.

    Skipping a missing core would renumber the later ones, so an incomplete set is reported as unknown.
    """
    cores = sorted((d for d in devices if d.kind == _KIND_CPU), key=lambda d: d.index)
    values = [_read(current, core.device_id, _METRIC_CPU_UTIL, _PERCENT) for core in cores]
    if any(value is None for value in values):
        return []
    return [value for value in values if value is not None]


def _from_unix_ms(milliseconds: int) -> datetime:
    return _UNIX_EPOCH + timedelta(milliseconds=milliseconds)


__all__ = ["parse_performance_response"]
