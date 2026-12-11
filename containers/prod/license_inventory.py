"""Build the production image's third-party license inventory."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import tomllib
from importlib import metadata
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlsplit

LICENSE_NAMES = {"license", "copying", "notice"}
APPLICATION_DISTRIBUTION_NAME = "filomesa"


class JsonObject(dict[str, Any]):
    """JSON object with string keys and dynamically typed values."""


SPDX_LICENSE_TEXTS = {
    "MIT": """MIT License

Copyright (c) <year> <copyright holders>

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the \"Software\"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE."""
}


def _text_file(path: Path) -> str:
    if not path.is_file():
        raise ValueError(f"license text is missing: {path.name}")
    content = path.read_text(encoding="utf-8", errors="replace").strip()
    if not content:
        raise ValueError(f"license text is empty: {path.name}")
    return content


def _is_license_file(path: Path) -> bool:
    name = path.name.lower()
    return any(name == stem or name.startswith((f"{stem}.", f"{stem}-", f"{stem}_")) for stem in LICENSE_NAMES)


def _license_text(paths: list[Path]) -> str | None:
    files = sorted({path for path in paths if path.is_file()}, key=lambda path: path.as_posix())
    if not files:
        return None
    texts = [(path.name, _text_file(path)) for path in files]
    if len(texts) == 1:
        return texts[0][1]
    return "\n\n".join(f"{name}\n{text}" for name, text in texts)


def _license_id(value: str | None) -> str:
    candidate = (value or "").strip()
    if candidate.startswith("{"):
        try:
            parsed = json.loads(candidate, object_pairs_hook=JsonObject)
            parsed_object = _json_object(parsed)
            license_type = parsed_object.get("type", "")
            candidate = license_type if isinstance(license_type, str) else ""
        except json.JSONDecodeError:
            candidate = ""
    tokens = candidate.split()
    if not tokens or len(tokens) % 2 == 0:
        return "NOASSERTION"
    for index, token in enumerate(tokens):
        if index % 2:
            if token not in {"AND", "OR", "WITH"}:
                return "NOASSERTION"
        elif any(char not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.+()-" for char in token):
            return "NOASSERTION"
        elif index == 0 and any(
            char not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.+-" for char in token
        ):
            return "NOASSERTION"
    return candidate


def _required_license_id(value: str | None, package: str) -> str:
    license_id = _license_id(value)
    if license_id == "NOASSERTION":
        raise ValueError(f"license identifier is missing or invalid for {package}")
    return license_id


def _required_report_license(value: Any, package: str) -> str:
    if isinstance(value, list):
        labels = [item.strip() for item in _json_list(value) if isinstance(item, str) and item.strip()]
        license_value = "; ".join(labels)
    elif isinstance(value, str):
        license_value = value.strip()
    else:
        license_value = ""
    if not license_value or re.search(r"(?<![A-Za-z0-9])(?:UNKNOWN|NOASSERTION)(?![A-Za-z0-9])", license_value):
        raise ValueError(f"license report has no resolved license for {package}")
    return license_value


def _normalized_distribution_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).casefold()


def _normalized_distribution_version(version: str) -> str:
    return re.sub(r"[-_.]+", "", version).casefold()


def _read_python_license_report(path: Path | None) -> dict[tuple[str, str], Any]:
    if path is None:
        return {}
    parsed: Any = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=JsonObject)
    if not isinstance(parsed, list):
        raise ValueError("pip-licenses report is invalid")
    result: dict[tuple[str, str], Any] = {}
    for item in _json_list(parsed):
        record = _json_object(item)
        name = record.get("Name")
        version = record.get("Version")
        if isinstance(name, str) and isinstance(version, str):
            key = (_normalized_distribution_name(name), _normalized_distribution_version(version))
            result[key] = record.get("License")
    return result


def _python_license_report(
    classifier_path: Path | None,
    metadata_path: Path | None,
) -> dict[tuple[str, str], str]:
    classifier_report = _read_python_license_report(classifier_path)
    metadata_report = _read_python_license_report(metadata_path)
    result: dict[tuple[str, str], str] = {}
    for key in classifier_report.keys() | metadata_report.keys():
        classifier_license = classifier_report.get(key)
        if isinstance(classifier_license, str) and classifier_license.strip().upper() != "UNKNOWN":
            value = classifier_license
        else:
            value = metadata_report.get(key)
        package = f"Python package {key[0]}=={key[1]}"
        result[key] = _required_report_license(value, package)
    return result


def _npm_license_report(path: Path | None) -> dict[str, dict[str, Any]]:
    if path is None:
        return {}
    parsed: Any = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=JsonObject)
    if not isinstance(parsed, dict):
        raise ValueError("@lizenz/checker report is invalid")
    result: dict[str, dict[str, Any]] = {}
    for package, raw_record in _json_object(parsed).items():
        result[package] = _json_object(raw_record)
    return result


def _debian_license_labels(text: str, package: str) -> list[str]:
    labels: list[str] = []
    for paragraph in re.split(r"\n[ \t]*\n", text):
        for line in paragraph.splitlines():
            if line[:1].isspace():
                continue
            field, separator, value = line.partition(":")
            if separator and field.strip().casefold() == "license":
                label = value.strip()
                if label and label not in labels:
                    labels.append(label)
    if not labels:
        raise ValueError(f"license declaration is missing from Debian copyright file for {package}")
    return labels


def _json_object(value: Any) -> dict[str, Any]:
    return value if isinstance(value, JsonObject) else {}


def _json_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return cast(list[Any], value)
    return []


def _reference(metadata_values: list[str] | None) -> str | None:
    for value in metadata_values or []:
        label, separator, url = value.partition(",")
        if separator and label.strip().lower() in {"source", "repository", "homepage"}:
            candidate = url.strip()
            if not candidate:
                return None
            if candidate.startswith("git@") and ":" in candidate:
                host, path = candidate[4:].split(":", 1)
                candidate = f"https://{host}/{path.removesuffix('.git')}"
            elif candidate.startswith(("github:", "gitlab:", "bitbucket:")):
                host = {"github": "github.com", "gitlab": "gitlab.com", "bitbucket": "bitbucket.org"}[
                    candidate.split(":", 1)[0]
                ]
                candidate = f"https://{host}/{candidate.split(':', 1)[1].removesuffix('.git')}"
            elif "://" not in candidate and "/" in candidate:
                candidate = f"https://github.com/{candidate.removesuffix('.git')}"
            parsed = urlsplit(candidate)
            return candidate if parsed.scheme and parsed.netloc else None
    return None


def _record(
    *,
    ecosystem: str,
    name: str,
    version: str,
    license_id: str,
    text: str,
    reference: str | None,
    origin: str,
    bundle: str | None = None,
    license_text_source: str = "package notice",
) -> tuple[dict[str, Any], str, str]:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return (
        {
            "ecosystem": ecosystem,
            "name": name,
            "version": version,
            "license": license_id,
            "license_text_sha256": digest,
            "reference_url": reference,
            "license_text_source": license_text_source,
            "origins": [origin],
            "frontend_bundles": [bundle] if bundle else [],
        },
        digest,
        text,
    )


def _npm_records(
    module_manifest: Path,
    bundle_name: str,
    license_report: dict[str, dict[str, Any]] | None = None,
) -> list[tuple[dict[str, Any], str, str]]:
    module_ids: Any = json.loads(module_manifest.read_text(encoding="utf-8"), object_pairs_hook=JsonObject)
    if not isinstance(module_ids, list) or not module_ids:
        raise ValueError(f"frontend module inventory is empty: {bundle_name}")
    packages: dict[Path, tuple[str, dict[str, Any]]] = {}
    for raw_id in _json_list(module_ids):
        module_id = str(raw_id).replace("\\", "/")
        marker = "/node_modules/"
        if marker not in module_id:
            continue
        suffix = module_id.rsplit(marker, 1)[1]
        package_parts = suffix.split("/")[:2] if suffix.startswith("@") else suffix.split("/")[:1]
        package_dir = Path(module_id[: module_id.rfind(marker)]) / "node_modules" / "/".join(package_parts)
        if not package_dir.is_dir():
            # pnpm's real paths contain an inner node_modules segment.
            package_dir = Path(module_id[: module_id.rfind(marker) + len(marker)]) / "/".join(package_parts)
        package_file = package_dir / "package.json"
        if not package_file.is_file():
            raise ValueError(f"package metadata is missing for a bundled module: {package_parts[0]}")
        package_data: dict[str, Any] = _json_object(
            json.loads(package_file.read_text(encoding="utf-8"), object_pairs_hook=JsonObject)
        )
        if not package_data:
            raise ValueError(f"package metadata is invalid for a bundled module: {package_parts[0]}")
        packages[package_file] = (str(package_data["name"]), package_data)

    result: list[tuple[dict[str, Any], str, str]] = []
    for package_file, (name, package_data) in sorted(packages.items(), key=lambda item: item[1][0].lower()):
        package_dir = package_file.parent
        license_value = package_data.get("license")
        if isinstance(license_value, dict):
            license_value = json.dumps(license_value)
        declared_files_value = package_data.get("licenseFiles", [])
        if isinstance(declared_files_value, str):
            declared_files = [declared_files_value]
        else:
            declared_files = [item for item in _json_list(declared_files_value) if isinstance(item, str)]
        candidates = [package_dir / name for name in declared_files]
        report_record = (license_report or {}).get(f"{name}@{package_data['version']}")
        if license_report is not None and report_record is None:
            raise ValueError(f"@lizenz/checker report is missing npm package {name}@{package_data['version']}")
        if report_record:
            license_file = report_record.get("licenseFile")
            if isinstance(license_file, str) and license_file:
                candidates.append(Path(license_file))
        candidates.extend(path for path in package_dir.iterdir() if path.is_file() and _is_license_file(path))
        text = _license_text(candidates)
        package_label = f"npm package {name}@{package_data['version']}"
        if report_record:
            license_id = _required_report_license(report_record.get("licenses"), package_label)
        else:
            license_id = _required_license_id(
                license_value if isinstance(license_value, str) else None,
                package_label,
            )
        if text is None:
            text = SPDX_LICENSE_TEXTS.get(license_id)
            if text is None:
                raise ValueError(f"license text is missing for npm package {name}@{package_data['version']}")
            text_source = f"https://spdx.org/licenses/{license_id}.html"
        else:
            text_source = "package notice"
        urls_value = package_data.get("repository")
        urls: list[str] | None
        if isinstance(urls_value, dict):
            repository_url: Any = _json_object(urls_value).get("url", "")
            urls = [f"repository, {repository_url}"]
        elif isinstance(urls_value, str):
            urls = [f"repository, {urls_value}"]
        else:
            urls = None
        result.append(
            _record(
                ecosystem="npm",
                name=name,
                version=str(package_data["version"]),
                license_id=license_id,
                text=text,
                reference=_reference(urls),
                origin="frontend bundle",
                bundle=bundle_name,
                license_text_source=text_source,
            )
        )
    if not result:
        raise ValueError(f"no npm packages were found in frontend bundle: {bundle_name}")
    return result


def _check_license_compatibility(inventory: dict[str, Any], policy_path: Path, project_metadata_path: Path) -> None:
    policy: Any = json.loads(policy_path.read_text(encoding="utf-8"), object_pairs_hook=JsonObject)
    policy_object = _json_object(policy)
    project_license = policy_object.get("project_license")
    checked_ecosystems_value = policy_object.get("checked_ecosystems")
    compatible_value = policy_object.get("compatible_license_ids")
    aliases_value = policy_object.get("license_aliases")
    if (
        not isinstance(project_license, str)
        or not isinstance(checked_ecosystems_value, list)
        or not isinstance(compatible_value, list)
    ):
        raise ValueError("license compatibility policy is invalid")
    project_metadata = tomllib.loads(project_metadata_path.read_text(encoding="utf-8"))
    declared_license = project_metadata.get("project", {}).get("license")
    if declared_license != project_license:
        raise ValueError(
            "license compatibility policy project_license does not match pyproject.toml: "
            f"{project_license!r} != {declared_license!r}"
        )
    checked_ecosystems = {value for value in cast(list[Any], checked_ecosystems_value) if isinstance(value, str)}
    compatible_ids = {value.casefold() for value in cast(list[Any], compatible_value) if isinstance(value, str)}
    aliases = {
        alias.casefold(): license_id
        for alias, license_id in _json_object(aliases_value).items()
        if isinstance(license_id, str)
    }
    for entry in inventory["entries"]:
        if entry["ecosystem"] not in checked_ecosystems:
            continue
        package = f"{entry['ecosystem']} package {entry['name']}=={entry['version']}"
        labels = re.split(r"\s+(?:AND|OR)\s+|\s*;\s*", entry["license"], flags=re.IGNORECASE)
        for label in labels:
            candidate = label.strip()
            while candidate.startswith("(") and candidate.endswith(")"):
                candidate = candidate[1:-1].strip()
            resolved = aliases.get(candidate.casefold(), candidate)
            if resolved.casefold() not in compatible_ids:
                raise ValueError(
                    f"license {candidate!r} for {package} is not approved as compatible with {project_license}"
                )


def _python_records(
    license_report: dict[tuple[str, str], str] | None = None,
) -> list[tuple[dict[str, Any], str, str]]:
    result: list[tuple[dict[str, Any], str, str]] = []
    for distribution in metadata.distributions():
        name = distribution.metadata.get("Name")
        if not name:
            continue
        if name.casefold() == APPLICATION_DISTRIBUTION_NAME:
            continue
        files = [Path(str(path)) for path in distribution.files or []]
        declared = distribution.metadata.get_all("License-File") or []
        candidates = [Path(str(distribution.locate_file(path))) for path in declared]
        candidates.extend(Path(str(distribution.locate_file(path))) for path in files if _is_license_file(path))
        text = _license_text(candidates)
        key = (_normalized_distribution_name(name), _normalized_distribution_version(distribution.version))
        if license_report is not None:
            if key not in license_report:
                continue
            try:
                license_id = license_report[key]
            except KeyError as error:
                raise ValueError(
                    f"pip-licenses report is missing Python package {name}=={distribution.version}"
                ) from error
        else:
            license_id = _license_id(
                distribution.metadata.get("License-Expression") or distribution.metadata.get("License")
            )
        if text is None:
            text = SPDX_LICENSE_TEXTS.get(license_id)
            if text is None:
                raise ValueError(f"license text is missing for Python package {name}=={distribution.version}")
            text_source = f"https://spdx.org/licenses/{license_id}.html"
        else:
            text_source = "package notice"
        result.append(
            _record(
                ecosystem="python",
                name=name,
                version=distribution.version,
                license_id=license_id,
                text=text,
                reference=_reference(distribution.metadata.get_all("Project-URL")),
                origin="Python runtime",
                license_text_source=text_source,
            )
        )
    if not result:
        raise ValueError("Python runtime inventory is empty")
    return result


def _debian_codename() -> str:
    os_release = Path("/etc/os-release").read_text(encoding="utf-8")
    for line in os_release.splitlines():
        key, separator, value = line.partition("=")
        if separator and key == "VERSION_CODENAME":
            return value.strip().strip('"')
    raise ValueError("Debian version codename is missing from /etc/os-release")


# Debian `main` contains only DFSG-free software. Packages whose copyright file
# has no machine-readable `License` fields are labelled with this archive-level
# fact; the full copyright text remains the notice.
DEBIAN_MAIN_LICENSE = "Debian main (DFSG-free)"


def _os_records(
    *,
    dpkg_output: str | None = None,
    copyright_root: Path = Path("/usr/share/doc"),
    codename: str | None = None,
) -> list[tuple[dict[str, Any], str, str]]:
    if dpkg_output is None:
        completed = subprocess.run(
            ["dpkg-query", "-W", "-f=${binary:Package}\t${Version}\t${Homepage}\t${Section}\n"],
            check=True,
            capture_output=True,
            text=True,
        )
        dpkg_output = completed.stdout
    if codename is None:
        codename = _debian_codename()
    result: list[tuple[dict[str, Any], str, str]] = []
    for line in dpkg_output.splitlines():
        fields = line.split("\t")
        if len(fields) != 4:
            raise ValueError("OS package inventory contains an invalid row")
        package, version, homepage, section = fields
        if not package or not version:
            raise ValueError("OS package inventory contains an invalid row")
        copyright_file = copyright_root / package.split(":", 1)[0] / "copyright"
        if not copyright_file.is_file():
            alternate = copyright_root / package.replace(":", "_") / "copyright"
            copyright_file = alternate if alternate.is_file() else copyright_file
        license_text = _text_file(copyright_file)
        try:
            license_labels = _debian_license_labels(license_text, package)
        except ValueError:
            # Packages outside `main` carry a `contrib/` or `non-free/` section prefix.
            license_labels = [DEBIAN_MAIN_LICENSE] if section and "/" not in section else ["NOASSERTION"]
        reference_url = homepage.strip() or f"https://packages.debian.org/{codename}/{package.split(':', 1)[0]}"
        result.append(
            _record(
                ecosystem="debian",
                name=package,
                version=version,
                license_id="; ".join(license_labels),
                text=license_text,
                reference=reference_url,
                origin="final runtime image OS package",
            )
        )
    if not result:
        raise ValueError("OS package inventory is empty")
    return result


def generate_inventory(
    normal_manifest: Path,
    setup_manifest: Path,
    *,
    development_environment: bool = False,
    npm_license_report: Path | None = None,
    python_classifier_report: Path | None = None,
    python_metadata_report: Path | None = None,
    compatibility_policy: Path | None = None,
    project_metadata: Path | None = None,
) -> dict[str, Any]:
    npm_licenses = _npm_license_report(npm_license_report)
    python_licenses = _python_license_report(python_classifier_report, python_metadata_report)
    records = [
        *(
            _npm_records(normal_manifest, "normal-ui", npm_licenses)
            if npm_license_report
            else _npm_records(normal_manifest, "normal-ui")
        ),
        *(
            _npm_records(setup_manifest, "setup-ui", npm_licenses)
            if npm_license_report
            else _npm_records(setup_manifest, "setup-ui")
        ),
    ]
    python_records = (
        _python_records(python_licenses) if python_classifier_report or python_metadata_report else _python_records()
    )
    os_records = [] if development_environment else _os_records()
    records.extend(python_records)
    records.extend(os_records)
    entries: dict[tuple[str, str, str], dict[str, Any]] = {}
    texts: dict[str, str] = {}
    for record, digest, text in records:
        key = (record["ecosystem"], record["name"], record["version"])
        existing = entries.get(key)
        if existing and existing["license"] != record["license"]:
            raise ValueError(
                f"conflicting license declarations for {record['ecosystem']} package "
                f"{record['name']}=={record['version']}"
            )
        if existing:
            existing["origins"] = sorted(set(existing["origins"] + record["origins"]))
            existing["frontend_bundles"] = sorted(set(existing["frontend_bundles"] + record["frontend_bundles"]))
            if existing["license_text_sha256"] != digest:
                existing["license_text_sha256"] = None
        else:
            entries[key] = record
        texts.setdefault(digest, text)
    if any(re.search(r"(?<![A-Za-z0-9])NOASSERTION(?![A-Za-z0-9])", entry["license"]) for entry in entries.values()):
        raise ValueError("license inventory contains NOASSERTION")
    inventory = {
        "schema_version": 1,
        "entries": [entries[key] for key in sorted(entries)],
        "license_texts": texts,
    }
    if compatibility_policy is not None and project_metadata is not None:
        _check_license_compatibility(inventory, compatibility_policy, project_metadata)
    elif compatibility_policy is not None or project_metadata is not None:
        raise ValueError("license compatibility policy and project metadata must be provided together")
    return inventory


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--normal-ui-manifest", type=Path, required=True)
    parser.add_argument("--setup-ui-manifest", type=Path, required=True)
    parser.add_argument("--npm-license-report", type=Path, required=True)
    parser.add_argument("--python-classifier-report", type=Path, required=True)
    parser.add_argument("--python-metadata-report", type=Path, required=True)
    parser.add_argument("--compatibility-policy", type=Path, required=True)
    parser.add_argument("--project-metadata", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--development-environment",
        action="store_true",
        help="omit OS packages from the local development inventory",
    )
    args = parser.parse_args()
    try:
        inventory = generate_inventory(
            args.normal_ui_manifest,
            args.setup_ui_manifest,
            development_environment=args.development_environment,
            npm_license_report=args.npm_license_report,
            python_classifier_report=args.python_classifier_report,
            python_metadata_report=args.python_metadata_report,
            compatibility_policy=args.compatibility_policy,
            project_metadata=args.project_metadata,
        )
    except (OSError, ValueError, KeyError, json.JSONDecodeError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    args.output.write_text(
        json.dumps(inventory, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
