"""llama-swap v278+ /api/performance (devices + series) parsing.

The fixture is a trimmed capture from a real v278 host with an NVIDIA and an AMD GPU that
both report ``index: 0``. Expected values below are written by hand from that capture, not
derived from the parser.
"""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx2
import pytest

from filomesa.infrastructure.providers.model_manager import ModelManager

_FIXTURE = Path(__file__).resolve().parents[3] / "fixtures" / "llama_swap_performance" / "v278-nvidia-amd.json"

_NVIDIA = "pci:0000:01:00.0"
_AMD = "pci:0000:11:00.0"
# Newest NVIDIA sample time in the fixture (unix ms). GPU monitors were paused when it was captured.
_NVIDIA_LAST_T = 1796377595154
_AMD_LAST_T = 1796377594966
_SYSTEM_NEWEST_T = 1796377690744


@pytest.fixture
def capture() -> dict[str, Any]:
    return json.loads(_FIXTURE.read_text(encoding="utf-8"))


def _manager(payload: dict[str, Any]) -> ModelManager:
    response = MagicMock()
    response.json.return_value = payload
    response.raise_for_status.return_value = None
    client = MagicMock(spec=httpx2.AsyncClient)
    client.get = AsyncMock(return_value=response)
    return ModelManager("https://models.test", client, supports_performance_stats=True)


def _with_now(payload: dict[str, Any], now_ms: int) -> dict[str, Any]:
    moved = copy.deepcopy(payload)
    moved["now"] = now_ms
    return moved


@pytest.mark.asyncio
async def test_current_gpus_with_identical_index_are_kept_by_device_id(capture: dict[str, Any]) -> None:
    result = await _manager(_with_now(capture, _NVIDIA_LAST_T + 5_000)).get_performance_stats()

    assert result is not None
    by_id = {gpu.gpu_id: gpu for gpu in result.gpus}
    assert set(by_id) == {_NVIDIA, _AMD}

    nvidia = by_id[_NVIDIA]
    assert nvidia.name == "NVIDIA GeForce RTX 4090"
    assert nvidia.vram_used_size_bytes == 24979177472
    assert nvidia.vram_total_size_bytes == 25757220864
    assert nvidia.gpu_utilization_percent == 0
    assert nvidia.temperature_celsius == 39
    assert nvidia.fan_speed_percent == 0
    assert nvidia.power_draw_watts == 28.24
    assert nvidia.vram_temperature_celsius is None

    amd = by_id[_AMD]
    assert amd.name == "AMD amdgpu 0x164e"
    assert amd.vram_used_size_bytes == 1622319104
    assert amd.vram_total_size_bytes == 69383909376
    assert amd.temperature_celsius == 41
    assert amd.fan_speed_percent is None
    assert amd.power_draw_watts is None


@pytest.mark.asyncio
async def test_latest_value_of_each_series_wins_over_history(capture: dict[str, Any]) -> None:
    """The AMD gpu.util history is [96, 0, 0]; only the newest sample is the current value."""
    result = await _manager(_with_now(capture, _AMD_LAST_T + 5_000)).get_performance_stats()

    assert result is not None
    amd = next(gpu for gpu in result.gpus if gpu.gpu_id == _AMD)
    assert amd.gpu_utilization_percent == 0


@pytest.mark.asyncio
async def test_gpus_whose_monitor_stopped_are_not_reported_as_current(capture: dict[str, Any]) -> None:
    """The capture's own `now` is ~100 s after the last GPU sample (no model loaded)."""
    result = await _manager(capture).get_performance_stats()

    assert result is not None
    assert result.gpus == []


@pytest.mark.asyncio
async def test_gpu_sample_exactly_at_threshold_is_current_and_one_ms_older_is_not(capture: dict[str, Any]) -> None:
    at_threshold = await _manager(_with_now(capture, _NVIDIA_LAST_T + 15_000)).get_performance_stats()
    just_stale = await _manager(_with_now(capture, _NVIDIA_LAST_T + 15_001)).get_performance_stats()

    assert at_threshold is not None
    assert {gpu.gpu_id for gpu in at_threshold.gpus} == {_NVIDIA}
    assert just_stale is not None
    assert just_stale.gpus == []


@pytest.mark.asyncio
async def test_system_stats_come_from_the_system_and_net_devices(capture: dict[str, Any]) -> None:
    result = await _manager(capture).get_performance_stats()

    assert result is not None
    assert result.sampled_at == datetime(2026, 12, 4, 9, 48, 10, 744000, tzinfo=UTC)
    system = result.system
    assert system is not None
    assert system.cpu_utilization_percent_per_core == [3.4623217930912618, 5.165289256772334]
    assert system.ram_total_size_bytes == 130177888256
    assert system.ram_used_size_bytes == 18960932864
    assert system.ram_free_size_bytes == 41725259776
    assert system.swap_total_size_bytes == 20939010048
    assert system.swap_used_size_bytes == 4233027584
    assert (system.load_average_1m, system.load_average_5m, system.load_average_15m) == (2.46, 3.3, 4.95)
    assert [(net.name, net.received_size_bytes, net.sent_size_bytes) for net in system.network_io] == [
        ("eth0", 155463, 13362678)
    ]


@pytest.mark.asyncio
async def test_missing_required_system_metric_omits_system_without_failing(capture: dict[str, Any]) -> None:
    capture["series"] = [s for s in capture["series"] if s["metric"] != "mem.free"]

    result = await _manager(_with_now(capture, _NVIDIA_LAST_T + 5_000)).get_performance_stats()

    assert result is not None
    assert result.system is None
    assert {gpu.gpu_id for gpu in result.gpus} == {_NVIDIA, _AMD}


@pytest.mark.asyncio
async def test_gpu_without_vram_metrics_is_omitted(capture: dict[str, Any]) -> None:
    capture["series"] = [s for s in capture["series"] if not (s["device"] == _AMD and s["metric"] == "gpu.mem.total")]

    result = await _manager(_with_now(capture, _NVIDIA_LAST_T + 5_000)).get_performance_stats()

    assert result is not None
    assert {gpu.gpu_id for gpu in result.gpus} == {_NVIDIA}


@pytest.mark.asyncio
async def test_unknown_metrics_and_device_kinds_are_ignored(capture: dict[str, Any]) -> None:
    capture["devices"].append({"id": "npu:0", "kind": "npu", "index": 0, "name": "future"})
    capture["series"].append(
        {"device": "npu:0", "metric": "npu.util", "unit": "percent", "source": "x", "t": [1], "v": [1.0]}
    )
    capture["series"].append(
        {"device": _NVIDIA, "metric": "gpu.future", "unit": "", "source": "nvidia-smi", "t": [1], "v": [1.0]}
    )

    result = await _manager(_with_now(capture, _NVIDIA_LAST_T + 5_000)).get_performance_stats()

    assert result is not None
    assert {gpu.gpu_id for gpu in result.gpus} == {_NVIDIA, _AMD}


@pytest.mark.asyncio
async def test_pre_v278_payload_is_rejected_instead_of_reported_as_zero_gpus() -> None:
    """The pre-v278 shape (gpu_stats/sys_stats) must not parse as a successful empty result."""
    legacy = {
        "enabled": True,
        "sys_stats": [],
        "gpu_stats": [{"id": 0, "name": "RTX 4090", "mem_used_mb": 1, "mem_total_mb": 2}],
    }

    assert await _manager(legacy).get_performance_stats() is None


@pytest.mark.asyncio
async def test_disabled_payload_returns_none() -> None:
    assert await _manager({"enabled": False}).get_performance_stats() is None


@pytest.mark.asyncio
async def test_series_with_mismatched_time_and_value_lengths_is_rejected(capture: dict[str, Any]) -> None:
    capture["series"][0]["v"] = capture["series"][0]["v"][:-1]

    assert await _manager(_with_now(capture, _NVIDIA_LAST_T + 5_000)).get_performance_stats() is None


@pytest.mark.asyncio
async def test_stale_cpu_core_does_not_shift_the_remaining_cores(capture: dict[str, Any]) -> None:
    """Dropping core 0 would renumber core 1 as core 0; an incomplete core set is reported as unknown."""
    for series in capture["series"]:
        if series["device"] == "cpu:0":
            series["t"] = [t - 60_000 for t in series["t"]]

    result = await _manager(capture).get_performance_stats()

    assert result is not None
    assert result.system is not None
    assert result.system.cpu_utilization_percent_per_core == []


@pytest.mark.asyncio
async def test_duplicate_series_for_one_metric_keep_the_newest_sample(capture: dict[str, Any]) -> None:
    newest = next(s for s in capture["series"] if s["device"] == _NVIDIA and s["metric"] == "gpu.temp")
    older_duplicate = {
        **newest,
        "source": "other",
        "t": [t - 1_000 for t in newest["t"]],
        "v": [99.0] * len(newest["v"]),
    }
    capture["series"].append(older_duplicate)

    result = await _manager(_with_now(capture, _NVIDIA_LAST_T + 5_000)).get_performance_stats()

    assert result is not None
    nvidia = next(gpu for gpu in result.gpus if gpu.gpu_id == _NVIDIA)
    assert nvidia.temperature_celsius == 39


@pytest.mark.asyncio
async def test_system_metrics_are_found_through_the_system_device_not_a_fixed_id(capture: dict[str, Any]) -> None:
    for device in capture["devices"]:
        if device["kind"] == "system":
            device["id"] = "host"
    for series in capture["series"]:
        if series["device"] == "system":
            series["device"] = "host"

    result = await _manager(capture).get_performance_stats()

    assert result is not None
    assert result.system is not None
    assert result.system.ram_total_size_bytes == 130177888256


def _set_latest(payload: dict[str, Any], device: str, metric: str, value: float) -> None:
    series = next(s for s in payload["series"] if s["device"] == device and s["metric"] == metric)
    series["v"][-1] = value


def _fresh_gpus(payload: dict[str, Any]) -> dict[str, Any]:
    return _with_now(payload, _NVIDIA_LAST_T + 5_000)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("metric", "value", "field"),
    [
        ("gpu.fan", 101.0, "fan_speed_percent"),
        ("gpu.util", -5.0, "gpu_utilization_percent"),
        ("gpu.power", -1.0, "power_draw_watts"),
        ("gpu.temp", -300.0, "temperature_celsius"),
    ],
)
async def test_out_of_range_optional_gpu_metric_is_dropped_without_losing_anything_else(
    capture: dict[str, Any], metric: str, value: float, field: str
) -> None:
    _set_latest(capture, _NVIDIA, metric, value)

    result = await _manager(_fresh_gpus(capture)).get_performance_stats()

    assert result is not None
    by_id = {gpu.gpu_id: gpu for gpu in result.gpus}
    assert set(by_id) == {_NVIDIA, _AMD}
    assert getattr(by_id[_NVIDIA], field) is None
    assert by_id[_NVIDIA].vram_used_size_bytes == 24979177472
    assert by_id[_AMD].temperature_celsius == 41


@pytest.mark.asyncio
async def test_gpu_with_invalid_vram_is_excluded_and_other_gpus_survive(capture: dict[str, Any]) -> None:
    _set_latest(capture, _NVIDIA, "gpu.mem.used", -1.0)

    result = await _manager(_fresh_gpus(capture)).get_performance_stats()

    assert result is not None
    assert {gpu.gpu_id for gpu in result.gpus} == {_AMD}


@pytest.mark.asyncio
async def test_invalid_required_system_metric_omits_system_but_keeps_gpus(capture: dict[str, Any]) -> None:
    _set_latest(capture, "system", "load.1m", -1.0)

    result = await _manager(_fresh_gpus(capture)).get_performance_stats()

    assert result is not None
    assert result.system is None
    assert {gpu.gpu_id for gpu in result.gpus} == {_NVIDIA, _AMD}


@pytest.mark.asyncio
async def test_invalid_cpu_core_value_makes_per_core_unknown_without_dropping_system(capture: dict[str, Any]) -> None:
    _set_latest(capture, "cpu:1", "cpu.util", 150.0)

    result = await _manager(capture).get_performance_stats()

    assert result is not None
    assert result.system is not None
    assert result.system.cpu_utilization_percent_per_core == []
    assert result.system.ram_total_size_bytes == 130177888256


@pytest.mark.asyncio
async def test_invalid_network_counter_skips_only_that_interface(capture: dict[str, Any]) -> None:
    _set_latest(capture, "net:eth0", "net.recv", -1.0)

    result = await _manager(capture).get_performance_stats()

    assert result is not None
    assert result.system is not None
    assert result.system.network_io == []


@pytest.mark.asyncio
async def test_duplicate_device_ids_keep_the_first_device(capture: dict[str, Any]) -> None:
    capture["devices"].append({"id": _NVIDIA, "kind": "gpu", "index": 5, "name": "Impostor"})

    result = await _manager(_fresh_gpus(capture)).get_performance_stats()

    assert result is not None
    assert sorted(gpu.name for gpu in result.gpus) == ["AMD amdgpu 0x164e", "NVIDIA GeForce RTX 4090"]


@pytest.mark.asyncio
async def test_no_current_samples_at_all_returns_none_instead_of_a_fresh_looking_empty_result(
    capture: dict[str, Any],
) -> None:
    assert await _manager(_with_now(capture, _SYSTEM_NEWEST_T + 3_600_000)).get_performance_stats() is None


@pytest.mark.asyncio
async def test_dropped_metric_is_logged_by_name_without_echoing_the_value(
    capture: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    _set_latest(capture, _NVIDIA, "gpu.fan", 101.123456)

    with caplog.at_level("WARNING"):
        await _manager(_fresh_gpus(capture)).get_performance_stats()

    assert "gpu.fan" in caplog.text
    assert _NVIDIA in caplog.text
    assert "101.123456" not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize(
    ("device", "metric"),
    [
        (_NVIDIA, "gpu.temp"),
        (_NVIDIA, "gpu.mem.used"),
        (_NVIDIA, "gpu.power"),
        ("system", "load.1m"),
        ("system", "mem.used"),
    ],
)
async def test_non_finite_reading_is_dropped_like_any_out_of_range_value(
    capture: dict[str, Any], device: str, metric: str, bad: float
) -> None:
    _set_latest(capture, device, metric, bad)

    result = await _manager(_fresh_gpus(capture)).get_performance_stats()

    assert result is not None
    if device == "system":
        assert result.system is None
        assert {gpu.gpu_id for gpu in result.gpus} == {_NVIDIA, _AMD}
    elif metric == "gpu.mem.used":
        assert {gpu.gpu_id for gpu in result.gpus} == {_AMD}
    else:
        nvidia = next(gpu for gpu in result.gpus if gpu.gpu_id == _NVIDIA)
        assert nvidia.temperature_celsius == (None if metric == "gpu.temp" else 39)
        assert nvidia.power_draw_watts == (None if metric == "gpu.power" else 28.24)
    result.model_dump_json()  # must stay serializable


@pytest.mark.asyncio
async def test_waiting_for_model_is_reported_when_gpu_monitors_are_paused(capture: dict[str, Any]) -> None:
    """The capture was taken with no model loaded: waitingForModel was ["sysfs", "nvidia-smi"]."""
    result = await _manager(capture).get_performance_stats()

    assert result is not None
    assert result.gpus == []
    assert result.gpu_monitoring_waiting_for_model is True


@pytest.mark.asyncio
async def test_not_waiting_when_upstream_lists_no_paused_monitor(capture: dict[str, Any]) -> None:
    capture["waitingForModel"] = []

    result = await _manager(_fresh_gpus(capture)).get_performance_stats()

    assert result is not None
    assert result.gpu_monitoring_waiting_for_model is False


@pytest.mark.asyncio
async def test_missing_waiting_for_model_key_means_not_waiting(capture: dict[str, Any]) -> None:
    del capture["waitingForModel"]

    result = await _manager(_fresh_gpus(capture)).get_performance_stats()

    assert result is not None
    assert result.gpu_monitoring_waiting_for_model is False


@pytest.mark.asyncio
async def test_waiting_flag_can_coexist_with_current_gpus(capture: dict[str, Any]) -> None:
    """The flag only says some monitor is paused; consumers decide what an empty gpus list means."""
    capture["waitingForModel"] = ["rocm-smi"]

    result = await _manager(_fresh_gpus(capture)).get_performance_stats()

    assert result is not None
    assert {gpu.gpu_id for gpu in result.gpus} == {_NVIDIA, _AMD}
    assert result.gpu_monitoring_waiting_for_model is True


@pytest.mark.asyncio
async def test_waiting_flag_is_not_conveyed_when_no_telemetry_is_returned(capture: dict[str, Any]) -> None:
    """With no GPU and an unusable host stat there is no result object to carry the flag (performance=null)."""
    _set_latest(capture, "system", "load.1m", -1.0)

    assert await _manager(capture).get_performance_stats() is None


@pytest.mark.asyncio
async def test_disabled_payload_is_a_normal_state_not_an_unparseable_payload(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Upstream answers just {"enabled": false}; that must not be logged as a format change."""
    with caplog.at_level("WARNING"):
        assert await _manager({"enabled": False}).get_performance_stats() is None

    assert "Unparseable" not in caplog.text


@pytest.mark.asyncio
async def test_series_without_points_is_skipped(capture: dict[str, Any]) -> None:
    capture["series"].append({"device": _NVIDIA, "metric": "gpu.temp", "unit": "C", "source": "x", "t": [], "v": []})

    result = await _manager(_fresh_gpus(capture)).get_performance_stats()

    assert result is not None
    nvidia = next(gpu for gpu in result.gpus if gpu.gpu_id == _NVIDIA)
    assert nvidia.temperature_celsius == 39


@pytest.mark.asyncio
async def test_gpu_only_payload_without_system_device_reports_gpus_and_no_system(capture: dict[str, Any]) -> None:
    capture["devices"] = [d for d in capture["devices"] if d["kind"] == "gpu"]
    capture["series"] = [s for s in capture["series"] if s["device"] in {_NVIDIA, _AMD}]

    result = await _manager(_fresh_gpus(capture)).get_performance_stats()

    assert result is not None
    assert result.system is None
    assert {gpu.gpu_id for gpu in result.gpus} == {_NVIDIA, _AMD}
