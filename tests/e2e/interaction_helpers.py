"""Shared hover/layout-stability helpers for contextual-action E2E interactions.

`:hover`-gated contextual actions (see `frontend/src/index.css` `.contextual-action`)
toggle `opacity` and `pointer-events` together. Under CPU-throttled or otherwise slow
rendering, a layout shift that lands after Playwright's `hover()` resolves but before
the browser repaints can leave the pointer positioned over stale geometry, so the
`:hover` pseudo-class never re-applies to the moved element. Waiting for the message
row's bounding box to stop moving before hovering removes that race.
"""

from __future__ import annotations

from playwright.sync_api import Locator

from filomesa.domain.value_objects.identifiers import DurationMilliseconds

DEFAULT_INTERACTION_WAIT_TIMEOUT_MS = 20_000
PLAYWRIGHT_EVALUATE_TIMEOUT_GRACE_MS = 1_000


def wait_for_opacity(
    locator: Locator,
    value: str,
    *,
    timeout_ms: DurationMilliseconds = DEFAULT_INTERACTION_WAIT_TIMEOUT_MS,
) -> None:
    locator.evaluate(
        """(element, options) => new Promise((resolve, reject) => {
            const { expected, timeoutMs } = options;
            let frame = 0;
            const timeout = setTimeout(() => {
                cancelAnimationFrame(frame);
                reject(new Error(`wait_for_opacity timed out after ${timeoutMs}ms waiting for opacity ${expected}`));
            }, timeoutMs);
            const sample = () => {
                if (!element.isConnected) {
                    clearTimeout(timeout);
                    reject(new Error(`wait_for_opacity target detached before opacity ${expected} was observed`));
                    return;
                }
                if (getComputedStyle(element).opacity === expected) {
                    clearTimeout(timeout);
                    resolve(true);
                    return;
                }
                frame = requestAnimationFrame(sample);
            };
            sample();
        })""",
        {"expected": value, "timeoutMs": timeout_ms},
        timeout=timeout_ms + PLAYWRIGHT_EVALUATE_TIMEOUT_GRACE_MS,
    )


def wait_for_stable_top(
    locator: Locator,
    *,
    timeout_ms: DurationMilliseconds = DEFAULT_INTERACTION_WAIT_TIMEOUT_MS,
) -> None:
    locator.evaluate(
        """(element, timeoutMs) => new Promise((resolve, reject) => {
            let previousTop = element.getBoundingClientRect().top;
            let stableFrames = 0;
            let frame = 0;
            const timeout = setTimeout(() => {
                cancelAnimationFrame(frame);
                reject(new Error(`wait_for_stable_top timed out after ${timeoutMs}ms waiting for 12 stable frames`));
            }, timeoutMs);
            const sample = () => {
                if (!element.isConnected) {
                    clearTimeout(timeout);
                    reject(new Error("wait_for_stable_top target detached before reaching stable position"));
                    return;
                }
                const currentTop = element.getBoundingClientRect().top;
                if (Math.abs(currentTop - previousTop) <= 0.5) {
                    stableFrames += 1;
                } else {
                    previousTop = currentTop;
                    stableFrames = 0;
                }
                if (stableFrames >= 12) {
                    clearTimeout(timeout);
                    resolve(true);
                    return;
                }
                frame = requestAnimationFrame(sample);
            };
            sample();
        })""",
        timeout_ms,
        timeout=timeout_ms + PLAYWRIGHT_EVALUATE_TIMEOUT_GRACE_MS,
    )
