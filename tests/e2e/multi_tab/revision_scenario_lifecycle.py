"""Stable resource receipts and retryable cleanup for revision scenarios."""

from __future__ import annotations

from collections.abc import Mapping

from playwright.sync_api import Browser, BrowserContext, Page

from filomesa.domain.value_objects.identifiers import SessionId, SessionRevision
from tests.e2e.auth_helpers import get_page_csrf_headers
from tests.e2e.browser_diagnostics import BrowserDiagnosticsMonitor, configured_cpu_throttle_rate


class ResourceLifecycleReceipt:
    """Record stable resource identities across partial setup and teardown."""

    def __init__(self) -> None:
        self.acquired: list[str] = []
        self.cleaned: list[str] = []
        self.cleanup_errors: list[str] = []

    def acquire(self, resource: str) -> None:
        if resource not in self.acquired:
            self.acquired.append(resource)

    def clean(self, resource: str) -> None:
        if resource not in self.cleaned:
            self.cleaned.append(resource)

    def error(self, resource: str, exception: BaseException) -> None:
        self.cleanup_errors.append(f"{resource}: {exception}")

    def diagnostic(self) -> str:
        acquired = ",".join(self.acquired) or "none"
        cleaned = ",".join(self.cleaned) or "none"
        missing = sorted(set(self.acquired) - set(self.cleaned))
        unexpected = sorted(set(self.cleaned) - set(self.acquired))
        return (
            f"acquired_resources={acquired} cleaned_resources={cleaned} "
            f"unreleased_resources={','.join(missing) or 'none'} "
            f"unexpected_cleaned_resources={','.join(unexpected) or 'none'} "
            f"cleanup_errors={len(self.cleanup_errors)}"
        )


def create_monitored_browser_context(browser: Browser) -> tuple[BrowserContext, BrowserDiagnosticsMonitor]:
    """Create an explicit scenario context with the shared page owner attached."""
    browser_context = browser.new_context()
    try:
        cpu_throttle_rate = configured_cpu_throttle_rate()
        if cpu_throttle_rate is not None and browser.browser_type.name != "chromium":
            raise ValueError("E2E_CPU_THROTTLE_RATE is supported only with Chromium")
        return browser_context, BrowserDiagnosticsMonitor(
            browser_context,
            cpu_throttle_rate=cpu_throttle_rate,
        )
    except BaseException:
        browser_context.close()
        raise


def close_browser_context(
    browser_context: BrowserContext,
    *,
    lifecycle_receipt: ResourceLifecycleReceipt | None = None,
    page_resources: Mapping[int, str] | None = None,
    suppress_context_errors: bool = False,
) -> list[BaseException]:
    """Attempt every page and context close, returning errors for a later retry."""
    errors: list[BaseException] = []
    for index, page in enumerate(list(browser_context.pages)):
        resource = (page_resources or {}).get(id(page), f"tab-{chr(ord('a') + index)}")
        if page.is_closed():
            if lifecycle_receipt is not None:
                lifecycle_receipt.clean(resource)
            continue
        try:
            page.close()
            if lifecycle_receipt is not None:
                lifecycle_receipt.clean(resource)
        except Exception as error:
            errors.append(error)
            if lifecycle_receipt is not None:
                lifecycle_receipt.error(resource, error)
    try:
        browser_context.close()
        if lifecycle_receipt is not None:
            lifecycle_receipt.clean("browser-context")
    except Exception as error:
        errors.append(error)
        if lifecycle_receipt is not None:
            lifecycle_receipt.error("browser-context", error)
        if not suppress_context_errors:
            raise
    return errors


def delete_revision_session(
    page: Page,
    frontend_url: str,
    session_id: SessionId,
    revision: SessionRevision,
) -> None:
    """Delete the scenario session, treating an already absent session as clean."""
    response = page.request.delete(
        f"{frontend_url}/api/sessions/{session_id}?expected_revision={revision}",
        headers=get_page_csrf_headers(page),
    )
    if response.status not in (200, 204, 404):
        raise AssertionError(f"session cleanup failed: {response.status} {response.text()}")


__all__ = [
    "ResourceLifecycleReceipt",
    "close_browser_context",
    "create_monitored_browser_context",
    "delete_revision_session",
]
