"""Render lint guide documentation for maintainers and agents."""

from __future__ import annotations

import sys

from scripts.packages.lint_guides.render import main

if __name__ == "__main__":
    sys.exit(main())
