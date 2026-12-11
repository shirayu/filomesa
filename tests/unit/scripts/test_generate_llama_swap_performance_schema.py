"""Tests for scripts.generate.schemas.generate_llama_swap_performance_schema.

Uses small Go source fixtures rather than depending on an actual llama-swap
checkout, so these tests run without ~/3rd/llama-swap present. Git metadata
is constructed by writing .git files directly (no subprocess git calls),
matching how _git_commit_hash() itself avoids subprocess per repo policy.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.generate.schemas.generate_llama_swap_performance_schema import (
    build_schema,
    main,
    parse_go_string_consts,
    parse_go_structs,
)

_SIMPLE_STRUCT = b"""
package perf

type GpuStat struct {
\tID   int    `json:"id"`
\tName string `json:"name"`
}
"""

_NESTED_STRUCT = b"""
package perf

type NetIOStat struct {
\tName string `json:"name"`
}

type SysStat struct {
\tNetIO []NetIOStat `json:"net_io"`
}
"""

_TIME_AND_SLICE_STRUCT = b"""
package perf

type GpuStat struct {
\tTimestamp time.Time `json:"timestamp"`
\tLoads     []float64 `json:"loads"`
}
"""

_UNTAGGED_FIELD_STRUCT = b"""
package perf

type GpuStat struct {
\tInternal string
\tID       int `json:"id"`
}
"""

_CONSTS = b"""
package perf

const MetricCPUUtil = "cpu.util"

const (
\tUnitNone    Unit = ""
\tUnitPercent Unit = "percent"
\tMetricGPUFan       = "gpu.fan" // percent of max speed
\tMetricMemTotal = "mem.total"
\tSomethingElse  = "ignored"
\tMetricCount        = 3
)
"""

_FAKE_COMMIT_HASH = "a" * 40


def _write_loose_ref_repo(repo_dir: Path, commit_hash: str = _FAKE_COMMIT_HASH) -> None:
    """Write a minimal .git directory with a branch HEAD points at via a loose ref file."""
    git_dir = repo_dir / ".git"
    (git_dir / "refs" / "heads").mkdir(parents=True)
    (git_dir / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (git_dir / "refs" / "heads" / "main").write_text(f"{commit_hash}\n", encoding="utf-8")


def _write_packed_ref_repo(repo_dir: Path, commit_hash: str = _FAKE_COMMIT_HASH) -> None:
    """Write a minimal .git directory where HEAD's branch only exists in packed-refs."""
    git_dir = repo_dir / ".git"
    git_dir.mkdir(parents=True)
    (git_dir / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (git_dir / "packed-refs").write_text(
        f"# pack-refs with: peeled fully-peeled sorted \n{commit_hash} refs/heads/main\n", encoding="utf-8"
    )


def _write_detached_head_repo(repo_dir: Path, commit_hash: str = _FAKE_COMMIT_HASH) -> None:
    git_dir = repo_dir / ".git"
    git_dir.mkdir(parents=True)
    (git_dir / "HEAD").write_text(f"{commit_hash}\n", encoding="utf-8")


class TestParseGoStructs:
    def test_extracts_scalar_fields(self) -> None:
        structs = parse_go_structs(_SIMPLE_STRUCT)

        assert structs["GpuStat"]["properties"]["id"] == {"type": "integer"}
        assert structs["GpuStat"]["properties"]["name"] == {"type": "string"}
        assert structs["GpuStat"]["required"] == ["id", "name"]

    def test_resolves_nested_struct_reference_as_ref(self) -> None:
        structs = parse_go_structs(_NESTED_STRUCT)

        assert structs["SysStat"]["properties"]["net_io"] == {
            "type": "array",
            "items": {"$ref": "#/$defs/NetIOStat"},
        }

    def test_bool_and_slice_of_strings(self) -> None:
        source = b"""
package server

type payload struct {
\tEnabled bool     `json:"enabled"`
\tWaiting []string `json:"waitingForModel"`
}
"""
        properties = parse_go_structs(source)["payload"]["properties"]

        assert properties["enabled"] == {"type": "boolean"}
        assert properties["waitingForModel"] == {"type": "array", "items": {"type": "string"}}

    def test_time_time_and_slice_of_scalars(self) -> None:
        structs = parse_go_structs(_TIME_AND_SLICE_STRUCT)

        assert structs["GpuStat"]["properties"]["timestamp"] == {"type": "string", "format": "date-time"}
        assert structs["GpuStat"]["properties"]["loads"] == {"type": "array", "items": {"type": "number"}}

    def test_skips_fields_without_json_tag(self) -> None:
        structs = parse_go_structs(_UNTAGGED_FIELD_STRUCT)

        assert "Internal" not in structs["GpuStat"]["properties"]
        assert list(structs["GpuStat"]["properties"]) == ["id"]

    def test_unknown_go_type_raises(self) -> None:
        source = b"""
package perf

type GpuStat struct {
\tWeird complex128 `json:"weird"`
}
"""
        with pytest.raises(ValueError, match="Unknown Go type"):
            parse_go_structs(source)


class TestParseGoStringConsts:
    def test_extracts_prefixed_string_constants_from_single_and_grouped_declarations(self) -> None:
        assert parse_go_string_consts(_CONSTS, "Metric") == {
            "MetricCPUUtil": "cpu.util",
            "MetricGPUFan": "gpu.fan",
            "MetricMemTotal": "mem.total",
        }

    def test_typed_constants_are_included_and_non_string_values_ignored(self) -> None:
        assert parse_go_string_consts(_CONSTS, "Unit") == {"UnitNone": "", "UnitPercent": "percent"}


class TestBuildSchema:
    def test_records_source_commit_and_file_with_loose_ref(self, tmp_path: Path) -> None:
        (tmp_path / "internal" / "perf").mkdir(parents=True)
        (tmp_path / "internal" / "perf" / "types.go").write_bytes(_SIMPLE_STRUCT)
        (tmp_path / "internal" / "perf" / "perf.go").write_bytes(_CONSTS)
        _write_loose_ref_repo(tmp_path)

        schema = build_schema(tmp_path, "internal/perf/types.go", "internal/perf/perf.go")

        assert schema["_meta"]["source_files"] == {
            "response": "internal/perf/types.go",
            "metrics": "internal/perf/perf.go",
        }
        assert schema["_meta"]["source_repo_commit"] == _FAKE_COMMIT_HASH
        assert "GpuStat" in schema["$defs"]
        assert schema["metric_names"] == ["cpu.util", "gpu.fan", "mem.total"]
        assert schema["unit_names"] == ["percent"]

    def test_records_source_commit_with_packed_ref(self, tmp_path: Path) -> None:
        (tmp_path / "internal" / "perf").mkdir(parents=True)
        (tmp_path / "internal" / "perf" / "types.go").write_bytes(_SIMPLE_STRUCT)
        (tmp_path / "internal" / "perf" / "perf.go").write_bytes(_CONSTS)
        _write_packed_ref_repo(tmp_path)

        schema = build_schema(tmp_path, "internal/perf/types.go", "internal/perf/perf.go")

        assert schema["_meta"]["source_repo_commit"] == _FAKE_COMMIT_HASH

    def test_records_source_commit_with_detached_head(self, tmp_path: Path) -> None:
        (tmp_path / "internal" / "perf").mkdir(parents=True)
        (tmp_path / "internal" / "perf" / "types.go").write_bytes(_SIMPLE_STRUCT)
        (tmp_path / "internal" / "perf" / "perf.go").write_bytes(_CONSTS)
        _write_detached_head_repo(tmp_path)

        schema = build_schema(tmp_path, "internal/perf/types.go", "internal/perf/perf.go")

        assert schema["_meta"]["source_repo_commit"] == _FAKE_COMMIT_HASH


class TestMain:
    def test_writes_output_file(self, tmp_path: Path) -> None:
        source_dir = tmp_path / "llama-swap"
        (source_dir / "internal" / "perf").mkdir(parents=True)
        (source_dir / "internal" / "perf" / "types.go").write_bytes(_SIMPLE_STRUCT)
        (source_dir / "internal" / "perf" / "perf.go").write_bytes(_CONSTS)
        _write_loose_ref_repo(source_dir)

        output = tmp_path / "out" / "schema.gen.json"
        argv = [
            "generate_llama_swap_performance_schema.py",
            "--source",
            str(source_dir),
            "--api-go",
            "internal/perf/types.go",
            "--output",
            str(output),
        ]
        with patch("sys.argv", argv):
            result = main()

        assert result == 0
        assert output.exists()
        assert output.read_text(encoding="utf-8").endswith("\n")
