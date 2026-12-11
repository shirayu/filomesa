"""Standard library detection utilities."""

import sys
from functools import lru_cache


@lru_cache(maxsize=1024)
def is_standard_library_cached(module_name: str) -> bool:
    """Check if a module is part of Python's standard library (cached function)."""
    # Get the top-level module name
    top_level = module_name.split(".")[0]

    # Use sys.stdlib_module_names (available in Python 3.10+)
    return top_level in sys.stdlib_module_names
