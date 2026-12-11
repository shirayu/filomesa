#!/usr/bin/env python3
"""Check that application bundles don't exceed specified size limit."""

import argparse
import sys
from pathlib import Path


def check_bundle_sizes(assets_dir: Path, max_size_kb: int) -> int:
    """Check bundle sizes in the specified directory.

    Args:
        assets_dir: Directory containing bundle files
        max_size_kb: Maximum allowed size in KB

    Returns:
        0 if all bundles are under the limit, 1 otherwise
    """
    if not assets_dir.exists():
        print(f"❌ {assets_dir} directory not found - cannot check bundle sizes")
        print("The build may not have completed or the output structure may have changed")
        return 1

    max_size_bytes = max_size_kb * 1024
    print(f"Checking bundle sizes in {assets_dir}/ (limit: {max_size_kb} KB)...")

    failed = False
    js_files = list(assets_dir.glob("*.js"))

    if not js_files:
        print(f"❌ No JavaScript files found in {assets_dir}/")
        return 1

    for file in js_files:
        size = file.stat().st_size
        if size > max_size_bytes:
            kb = size / 1024
            print(f"❌ {file.name}: {kb:.2f} KB (exceeds {max_size_kb} KB limit)")
            failed = True

    if not failed:
        print(f"✅ All application bundles are under {max_size_kb} KB")
        return 0

    print()
    print(f"⚠️  Some application bundles exceed {max_size_kb} KB")
    print("Consider code-splitting or lazy-loading to reduce bundle size")
    return 1


def run_check(assets_dir: Path, max_size_kb: int) -> int:
    return check_bundle_sizes(assets_dir, max_size_kb)


def main() -> int:
    parser = argparse.ArgumentParser(description="Check that application bundles don't exceed specified size limit")
    parser.add_argument(
        "--dir",
        type=Path,
        required=True,
        help="Directory containing bundle files",
    )
    parser.add_argument(
        "--max-size",
        type=int,
        required=True,
        help="Maximum allowed bundle size in KB",
    )

    args = parser.parse_args()
    return run_check(args.dir, args.max_size)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
