#!/usr/bin/env python3
"""Entry point for check_forbidden_usage script."""

from __future__ import annotations

import sys

if __name__ == "__main__":  # pragma: no cover - thin entrypoint
    from scripts.lint.py.architecture.check_forbidden_usage._main import main

    sys.exit(main())
