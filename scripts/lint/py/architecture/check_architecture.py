#!/usr/bin/env python3
"""Entry point for the Clean Architecture dependency checker."""

from __future__ import annotations

import sys

if __name__ == "__main__":  # pragma: no cover - thin entrypoint
    from scripts.packages.architecture_checker.cli import main

    sys.exit(main())
