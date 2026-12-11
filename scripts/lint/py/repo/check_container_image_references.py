"""Ensure shared service image tags agree across Compose and CI definitions."""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

from scripts.packages.container_images import (
    IMAGE_SOURCES,
    LOCAL_APP_IMAGE_EXPECTATIONS,
    load_images,
    load_local_app_images,
)


def run_check(repo_root: Path) -> list[str]:
    """Return image-reference drift issues without performing I/O side effects."""
    issues: list[str] = []
    for repository, source_paths in IMAGE_SOURCES.items():
        references: list[tuple[Path, str]] = []
        for relative_path in source_paths:
            path = repo_root / relative_path
            try:
                images = load_images(path, repository)
            except (OSError, yaml.YAMLError) as error:
                issues.append(f"{relative_path}: cannot read image references: {error}")
                continue
            if not images:
                issues.append(f"{relative_path}: no {repository} image reference found")
                continue
            references.extend((relative_path, image) for image in sorted(images))

        distinct_references = sorted({image for _, image in references})
        if len(distinct_references) > 1:
            details = ", ".join(f"{path}={image}" for path, image in references)
            issues.append(f"{repository} image tags differ across shared sources: {details}")

    for relative_path, expected_images in LOCAL_APP_IMAGE_EXPECTATIONS.items():
        try:
            actual_images = load_local_app_images(repo_root / relative_path)
        except (OSError, yaml.YAMLError) as error:
            issues.append(f"{relative_path}: cannot read local application image references: {error}")
            continue
        if actual_images != set(expected_images):
            missing = sorted(expected_images - actual_images)
            unexpected = sorted(actual_images - expected_images)
            mismatch_details: list[str] = []
            if missing:
                mismatch_details.append(f"missing {', '.join(missing)}")
            if unexpected:
                mismatch_details.append(f"unexpected {', '.join(unexpected)}")
            issues.append(f"{relative_path}: local application image contract differs: {'; '.join(mismatch_details)}")
    return issues


def main() -> int:
    repo_root = Path(__file__).resolve().parents[4]
    issues = run_check(repo_root)
    if issues:
        for issue in issues:
            print(issue, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
