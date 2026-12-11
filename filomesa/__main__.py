"""Entry point for python -m filomesa."""

import sys  # pragma: no cover - Entry point boilerplate, not executed in test environment

from filomesa.presentation.cli.main import main  # pragma: no cover

if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())  # pragma: no cover
