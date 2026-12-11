"""Reusable lint infrastructure for test-quality checkers.

This package hosts the shared conventions consumed by every `scripts/lint/py/tests/check-*.py`
and `scripts/lint/ts/tests/check-*.ts` entrypoint: the `Violation` value type, the trailing
`# lint: allow-<rule> - <reason>` exemption-comment parser, and the repository-root helper.
Individual rule implementations own their production inventory and fail-closed fixtures.
"""
