"""Fixtures for agent-facing browser-check unit tests."""

import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[3] / ".agents" / "skills" / "browser-check"
if str(SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(SKILL_DIR))
