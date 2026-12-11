import json
from email.message import Message
from hashlib import sha256
from importlib import metadata as importlib_metadata
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from containers.prod.license_inventory import (
    _license_id,
    _npm_records,
    _os_records,
    _python_records,
    generate_inventory,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("MIT", "MIT"),
        ("MIT OR Apache-2.0", "MIT OR Apache-2.0"),
        ('{"type":"Apache-2.0"}', "Apache-2.0"),
        ("MIT/Apache-2.0", "NOASSERTION"),
        ("MIT AND", "NOASSERTION"),
    ],
)
def test_license_id_accepts_only_spdx_expression_shape(value: str, expected: str) -> None:
    assert _license_id(value) == expected


def test_npm_inventory_uses_only_modules_in_each_built_bundle(tmp_path: Path) -> None:
    package_dir = tmp_path / "node_modules" / "sample-package"
    package_dir.mkdir(parents=True)
    (package_dir / "package.json").write_text(
        json.dumps(
            {
                "name": "sample-package",
                "version": "2.4.1",
                "license": "MIT",
                "repository": "https://example.test/sample-package",
            }
        ),
        encoding="utf-8",
    )
    (package_dir / "LICENSE.md").write_text("Sample MIT license text", encoding="utf-8")
    manifest = tmp_path / "modules.json"
    manifest.write_text(
        json.dumps([str(package_dir / "index.js"), str(package_dir / "nested.js")]),
        encoding="utf-8",
    )

    records = _npm_records(manifest, "normal-ui")

    assert len(records) == 1
    record, digest, text = records[0]
    assert record == {
        "ecosystem": "npm",
        "name": "sample-package",
        "version": "2.4.1",
        "license": "MIT",
        "license_text_sha256": digest,
        "reference_url": "https://example.test/sample-package",
        "license_text_source": "package notice",
        "origins": ["frontend bundle"],
        "frontend_bundles": ["normal-ui"],
    }
    assert text == "Sample MIT license text"


def test_missing_npm_license_text_fails_closed(tmp_path: Path) -> None:
    package_dir = tmp_path / "node_modules" / "unlicensed-package"
    package_dir.mkdir(parents=True)
    (package_dir / "package.json").write_text(
        json.dumps({"name": "unlicensed-package", "version": "1.0.0", "license": "Custom-Unknown"}),
        encoding="utf-8",
    )
    manifest = tmp_path / "modules.json"
    manifest.write_text(json.dumps([str(package_dir / "index.js")]), encoding="utf-8")

    with pytest.raises(ValueError, match="license text is missing"):
        _npm_records(manifest, "normal-ui")


def test_empty_npm_module_inventory_fails_closed(tmp_path: Path) -> None:
    manifest = tmp_path / "modules.json"
    manifest.write_text("[]", encoding="utf-8")

    with pytest.raises(ValueError, match="frontend module inventory is empty"):
        _npm_records(manifest, "normal-ui")


def test_npm_inventory_uses_checked_in_spdx_text_when_package_omits_license_file(tmp_path: Path) -> None:
    package_dir = tmp_path / "node_modules" / "package-with-spdx-license"
    package_dir.mkdir(parents=True)
    (package_dir / "package.json").write_text(
        json.dumps(
            {
                "name": "package-with-spdx-license",
                "version": "1.0.0",
                "license": "MIT",
                "repository": "https://example.test/package-with-spdx-license",
            }
        ),
        encoding="utf-8",
    )
    manifest = tmp_path / "modules.json"
    manifest.write_text(json.dumps([str(package_dir / "index.js")]), encoding="utf-8")

    record, _, text = _npm_records(manifest, "normal-ui")[0]

    assert record["license_text_source"] == "https://spdx.org/licenses/MIT.html"
    assert text.startswith("MIT License\n\nCopyright (c) <year> <copyright holders>\n")
    assert "permission notice shall be included" in text


def test_python_inventory_uses_runtime_distribution_metadata_and_license_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    license_file = tmp_path / "sample_python_package-1.2.3.dist-info" / "licenses" / "LICENSE.txt"
    license_file.parent.mkdir(parents=True)
    license_file.write_text("Python fixture license text", encoding="utf-8")
    package_metadata = Message()
    package_metadata["Name"] = "sample-python-package"
    package_metadata["License-Expression"] = "BSD-3-Clause"
    package_metadata["License-File"] = "licenses/LICENSE.txt"
    package_metadata["Project-URL"] = "Source, https://example.test/sample-python-package"

    def locate_file(path: str | Path) -> Path:
        return license_file.parent.parent / path

    distribution = SimpleNamespace(
        metadata=package_metadata,
        files=[Path("licenses/LICENSE.txt")],
        locate_file=locate_file,
        version="1.2.3",
    )
    monkeypatch.setattr(importlib_metadata, "distributions", lambda: [distribution])

    records = _python_records()

    assert records == [
        (
            {
                "ecosystem": "python",
                "name": "sample-python-package",
                "version": "1.2.3",
                "license": "BSD-3-Clause",
                "license_text_sha256": sha256(b"Python fixture license text").hexdigest(),
                "reference_url": "https://example.test/sample-python-package",
                "license_text_source": "package notice",
                "origins": ["Python runtime"],
                "frontend_bundles": [],
            },
            sha256(b"Python fixture license text").hexdigest(),
            "Python fixture license text",
        )
    ]


def test_python_inventory_keeps_all_suffixed_license_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dist_info = tmp_path / "uvloop-0.23.0.dist-info"
    license_dir = dist_info / "licenses"
    license_dir.mkdir(parents=True)
    apache_license = license_dir / "LICENSE-APACHE"
    mit_license = license_dir / "LICENSE-MIT"
    apache_license.write_text("Apache license fixture", encoding="utf-8")
    mit_license.write_text("MIT license fixture", encoding="utf-8")
    package_metadata = Message()
    package_metadata["Name"] = "uvloop"
    package_metadata["License"] = "MIT License"
    package_metadata["License-File"] = "LICENSE-APACHE"
    package_metadata["Project-URL"] = "Source, https://github.com/MagicStack/uvloop"

    def locate_uvloop_file(path: str | Path) -> Path:
        return dist_info / path

    def locate_application_file(path: str | Path) -> Path:
        return tmp_path / path

    distribution = SimpleNamespace(
        metadata=package_metadata,
        files=[Path("licenses/LICENSE-APACHE"), Path("licenses/LICENSE-MIT")],
        locate_file=locate_uvloop_file,
        version="0.23.0",
    )
    application_metadata = Message()
    application_metadata["Name"] = "filomesa"
    application_distribution = SimpleNamespace(
        metadata=application_metadata,
        files=[],
        locate_file=locate_application_file,
        version="2026.10.23.1",
    )
    monkeypatch.setattr(importlib_metadata, "distributions", lambda: [application_distribution, distribution])

    records = _python_records()

    expected_text = "LICENSE-APACHE\nApache license fixture\n\nLICENSE-MIT\nMIT license fixture"
    expected_digest = sha256(expected_text.encode("utf-8")).hexdigest()
    assert records == [
        (
            {
                "ecosystem": "python",
                "name": "uvloop",
                "version": "0.23.0",
                "license": "NOASSERTION",
                "license_text_sha256": expected_digest,
                "reference_url": "https://github.com/MagicStack/uvloop",
                "license_text_source": "package notice",
                "origins": ["Python runtime"],
                "frontend_bundles": [],
            },
            expected_digest,
            expected_text,
        )
    ]


def test_missing_python_license_text_fails_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    package_metadata = Message()
    package_metadata["Name"] = "unlicensed-python-package"
    package_metadata["License-Expression"] = "Custom-Unknown"

    def locate_file(path: str | Path) -> Path:
        return tmp_path / path

    distribution = SimpleNamespace(
        metadata=package_metadata,
        files=[],
        locate_file=locate_file,
        version="1.0.0",
    )
    monkeypatch.setattr(importlib_metadata, "distributions", lambda: [distribution])

    with pytest.raises(ValueError, match="license text is missing"):
        _python_records()


def test_os_inventory_uses_homepage_or_debian_package_reference(
    tmp_path: Path,
) -> None:
    copyright_root = tmp_path / "doc"
    (copyright_root / "libsample").mkdir(parents=True)
    (copyright_root / "libsample" / "copyright").write_text("Upstream copyright text", encoding="utf-8")
    (copyright_root / "sample-data").mkdir(parents=True)
    (copyright_root / "sample-data" / "copyright").write_text("Debian copyright text", encoding="utf-8")

    records = _os_records(
        dpkg_output=(
            "libsample:amd64\t1.2.3-4\thttps://example.test/libsample\tlibs\nsample-data\t5.6-1\t\tnon-free/misc\n"
        ),
        copyright_root=copyright_root,
        codename="trixie",
    )

    assert records == [
        (
            {
                "ecosystem": "debian",
                "name": "libsample:amd64",
                "version": "1.2.3-4",
                "license": "Debian main (DFSG-free)",
                "license_text_sha256": sha256(b"Upstream copyright text").hexdigest(),
                "reference_url": "https://example.test/libsample",
                "license_text_source": "package notice",
                "origins": ["final runtime image OS package"],
                "frontend_bundles": [],
            },
            sha256(b"Upstream copyright text").hexdigest(),
            "Upstream copyright text",
        ),
        (
            {
                "ecosystem": "debian",
                "name": "sample-data",
                "version": "5.6-1",
                "license": "NOASSERTION",
                "license_text_sha256": sha256(b"Debian copyright text").hexdigest(),
                "reference_url": "https://packages.debian.org/trixie/sample-data",
                "license_text_source": "package notice",
                "origins": ["final runtime image OS package"],
                "frontend_bundles": [],
            },
            sha256(b"Debian copyright text").hexdigest(),
            "Debian copyright text",
        ),
    ]


def test_os_inventory_uses_main_label_for_free_form_copyright(tmp_path: Path) -> None:
    copyright_root = tmp_path / "doc"
    (copyright_root / "libcrypt1").mkdir(parents=True)
    (copyright_root / "libcrypt1" / "copyright").write_text("Free-form notice", encoding="utf-8")

    records = _os_records(
        dpkg_output="libcrypt1:amd64\t1:4.4.38-1\t\tlibs\n",
        copyright_root=copyright_root,
        codename="trixie",
    )

    assert records[0][0]["license"] == "Debian main (DFSG-free)"


def test_empty_os_package_inventory_fails_closed(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="OS package inventory is empty"):
        _os_records(dpkg_output="", copyright_root=tmp_path, codename="trixie")


def test_inventory_deduplicates_shared_text_and_tracks_bundle_origins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    normal_manifest = tmp_path / "normal.json"
    setup_manifest = tmp_path / "setup.json"
    normal_manifest.write_text("[]", encoding="utf-8")
    setup_manifest.write_text("[]", encoding="utf-8")
    shared = {
        "ecosystem": "npm",
        "name": "shared-package",
        "version": "1.0.0",
        "license": "MIT",
        "license_text_sha256": "digest",
        "reference_url": "https://example.test/shared-package",
        "license_text_source": "package notice",
        "origins": ["frontend bundle"],
        "frontend_bundles": ["normal-ui"],
    }
    record: tuple[dict[str, Any], str, str] = (shared, "digest", "Independent fixture license text")

    def npm_records(_path: Path, bundle: str) -> list[tuple[dict[str, Any], str, str]]:
        return [(record[0] | {"frontend_bundles": [bundle]}, *record[1:])]

    def no_records(**_kwargs: Any) -> list[tuple[dict[str, Any], str, str]]:
        return []

    monkeypatch.setattr(
        "containers.prod.license_inventory._npm_records",
        npm_records,
    )
    monkeypatch.setattr("containers.prod.license_inventory._python_records", no_records)
    monkeypatch.setattr("containers.prod.license_inventory._os_records", no_records)

    inventory = generate_inventory(normal_manifest, setup_manifest)

    assert inventory == {
        "schema_version": 1,
        "entries": [shared | {"frontend_bundles": ["normal-ui", "setup-ui"]}],
        "license_texts": {"digest": "Independent fixture license text"},
    }
