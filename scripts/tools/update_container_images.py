"""Update shared versioned service image tags from Docker Hub."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from scripts.packages.container_images import IMAGE_SOURCES, load_images

VersionKey = tuple[int, int, int]
VersionKeyParser = Callable[[str], VersionKey | None]


def _numeric_version_key(tag: str, *, expected_parts: tuple[int, ...]) -> VersionKey | None:
    parts = tag.split(".")
    if len(parts) not in expected_parts or not all(part.isdecimal() for part in parts):
        return None
    values = [int(part) for part in parts]
    return (values[0], values[1], values[2] if len(values) == 3 else 0)


def _postgres_tag_key(tag: str) -> VersionKey | None:
    if not tag.endswith("-alpine"):
        return None
    return _numeric_version_key(tag.removesuffix("-alpine"), expected_parts=(2,))


def _seaweedfs_tag_key(tag: str) -> VersionKey | None:
    return _numeric_version_key(tag, expected_parts=(2, 3))


def _latest_tag(repository: str, parse_version: VersionKeyParser) -> str:
    url = f"https://hub.docker.com/v2/repositories/{repository}/tags?page_size=100&ordering=last_updated"
    candidates: list[tuple[tuple[int, int, int], str]] = []
    request = Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "filomesa-container-updater/1.0"},
    )
    with urlopen(request, timeout=20) as response:
        payload: Any = json.load(response)
    for row in payload.get("results", []):
        tag = row.get("name")
        if isinstance(tag, str) and (version_key := parse_version(tag)) is not None:
            candidates.append((version_key, tag))
    if not candidates:
        raise ValueError(f"Docker Hub returned no stable version tags for {repository}")
    return max(candidates)[1]


def _latest_postgres_tag() -> str:
    return _latest_tag("library/postgres", _postgres_tag_key)


def _latest_seaweedfs_tag() -> str:
    release_request = Request(
        "https://api.github.com/repos/seaweedfs/seaweedfs/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "filomesa-container-updater/1.0"},
    )
    with urlopen(release_request, timeout=20) as response:
        release: Any = json.load(response)

    tag = release.get("tag_name")
    if not isinstance(tag, str) or _seaweedfs_tag_key(tag) is None:
        raise ValueError(f"GitHub returned an invalid SeaweedFS release tag: {tag!r}")

    tag_url = f"https://hub.docker.com/v2/repositories/chrislusf/seaweedfs/tags/{quote(tag, safe='')}"
    tag_request = Request(
        tag_url,
        headers={"Accept": "application/json", "User-Agent": "filomesa-container-updater/1.0"},
    )
    try:
        with urlopen(tag_request, timeout=20):
            pass
    except HTTPError as error:
        if error.code == 404:
            raise ValueError(f"Docker Hub does not have the latest SeaweedFS release tag {tag}") from error
        raise
    return tag


def _image_tag(image: str) -> str:
    return image.rpartition(":")[2]


REPOSITORY_TAG_RESOLVERS: dict[str, Callable[[], str]] = {
    "postgres": _latest_postgres_tag,
    "chrislusf/seaweedfs": _latest_seaweedfs_tag,
}


def _source_references(repo_root: Path) -> dict[str, dict[Path, str]]:
    references: dict[str, dict[Path, str]] = {}
    for image_repository, paths in IMAGE_SOURCES.items():
        references[image_repository] = {}
        for relative_path in paths:
            path = repo_root / relative_path
            images = load_images(path, image_repository)
            if len(images) != 1:
                raise ValueError(f"{relative_path}: expected one {image_repository} tag, found {sorted(images)!r}")
            references[image_repository][relative_path] = _image_tag(next(iter(images)))
    return references


def update_images(repo_root: Path) -> list[str]:
    """Resolve all target tags before writing consistent image references."""
    references = _source_references(repo_root)
    latest_tags: dict[str, str] = {}
    for image_repository, resolve_latest_tag in REPOSITORY_TAG_RESOLVERS.items():
        latest_tags[image_repository] = resolve_latest_tag()

    updates: dict[Path, str] = {}
    messages: list[str] = []
    for image_repository, path_tags in references.items():
        new_tag = latest_tags[image_repository]
        old_tags = sorted(set(path_tags.values()))
        if old_tags == [new_tag]:
            messages.append(f"{image_repository}: already current ({new_tag})")
            continue
        for relative_path, source_tag in path_tags.items():
            path = repo_root / relative_path
            content = updates.get(path, path.read_text(encoding="utf-8"))
            for prefix in (
                f"{image_repository}:",
                f"docker.io/{image_repository}:",
                f"docker.io/library/{image_repository}:",
            ):
                content = content.replace(f"{prefix}{source_tag}", f"{prefix}{new_tag}")
            updates[path] = content
        messages.append(f"{image_repository}: {', '.join(old_tags)} -> {new_tag}")

    for path, content in updates.items():
        path.write_text(content, encoding="utf-8")
    return messages


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    try:
        messages = update_images(repo_root)
    except (OSError, ValueError, URLError) as error:
        print(f"Container image update failed: {error}", file=sys.stderr)
        return 1
    for message in messages:
        print(message)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
