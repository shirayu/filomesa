"""Drive the filomesa web app with a strict JSONL Playwright script."""

from __future__ import annotations

import json
import secrets
import sys
import time
from pathlib import Path

from contract import (
    ClickCommand,
    ClickLastCommand,
    EvalCommand,
    FillCommand,
    FocusCommand,
    HoverCommand,
    NavCommand,
    PressCommand,
    ReloadCommand,
    ResizeCommand,
    ScreenshotCommand,
    ScrollByCommand,
    ScrollIntoViewCommand,
    SleepCommand,
    WaitForCommand,
    load_jsonl_script,
)
from playwright.sync_api import Page, sync_playwright

DEFAULT_FRONTEND_URL = "http://localhost:50000"
DEFAULT_CREDENTIALS_PATH = "/home/appuser/.local/state/filomesa/manual-ui-check-user.json"


def login(page: Page, frontend_url: str, credentials_path: Path) -> None:
    creds = json.loads(credentials_path.read_text(encoding="utf-8"))
    csrf = page.request.get(f"{frontend_url}/auth/csrf", timeout=10_000)
    if not csrf.ok:
        raise RuntimeError(f"csrf fetch failed: {csrf.status} {csrf.text()}")
    cookie_name = csrf.json()["cookie_name"]
    login_url = f"{frontend_url}/auth/login"
    token = next((c["value"] for c in page.context.cookies(login_url) if c["name"] == cookie_name), None)
    if not token:
        raise RuntimeError("CSRF cookie missing after successful preparation")
    resp = page.request.post(
        login_url,
        form={"username": creds["username"], "password": creds["password"]},
        headers={"X-CSRF-Token": token, "Origin": frontend_url},
        timeout=10_000,
    )
    if not resp.ok:
        raise RuntimeError(f"login failed: {resp.status} {resp.text()}")


def run_script(page: Page, frontend_url: str, script_path: Path) -> None:
    """Execute an already validated script."""
    for command in load_jsonl_script(script_path):
        if isinstance(command, NavCommand):
            page.goto(f"{frontend_url}{command.path}" if command.path.startswith("/") else command.path)
        elif isinstance(command, ReloadCommand):
            page.reload()
        elif isinstance(command, WaitForCommand):
            page.wait_for_selector(command.selector, timeout=15_000)
        elif isinstance(command, ClickCommand):
            page.locator(command.selector).first.click()
        elif isinstance(command, ClickLastCommand):
            page.locator(command.selector).last.click()
        elif isinstance(command, FillCommand):
            page.fill(command.selector, command.value)
        elif isinstance(command, PressCommand):
            page.locator(command.selector).first.press(command.key)
        elif isinstance(command, FocusCommand):
            page.locator(command.selector).first.focus()
        elif isinstance(command, HoverCommand):
            page.locator(command.selector).first.hover()
        elif isinstance(command, SleepCommand):
            page.wait_for_timeout(command.milliseconds)
        elif isinstance(command, ResizeCommand):
            page.set_viewport_size({"width": command.width, "height": command.height})
        elif isinstance(command, ScrollIntoViewCommand):
            page.locator(command.selector).first.scroll_into_view_if_needed()
        elif isinstance(command, ScrollByCommand):
            if command.selector is not None:
                page.locator(command.selector).first.evaluate(
                    "(el, [x, y]) => el.scrollBy(x, y)", [command.x, command.y]
                )
            else:
                page.evaluate("([x, y]) => window.scrollBy(x, y)", [command.x, command.y])
        elif isinstance(command, ScreenshotCommand):
            destination = script_path.parent / command.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(destination))
        elif isinstance(command, EvalCommand):  # pyright: ignore[reportUnnecessaryIsInstance]  # discriminated union narrowing
            result = page.evaluate(f"() => {{ {command.script} }}")
            print(f"EVAL: {json.dumps(result)}", file=sys.stderr)


class BrowserErrorCounter:
    """Counts browser console/page errors reported during a check."""

    def __init__(self) -> None:
        self.count = 0

    def on_console(self, message_type: str, text: str) -> None:
        if message_type == "error":
            self.count += 1
            print(f"CONSOLE[{message_type}]: {text}", file=sys.stderr)

    def on_page_error(self, exc: object) -> None:
        self.count += 1
        print(f"PAGEERROR: {exc}", file=sys.stderr)


def _exit_code_for(errors: BrowserErrorCounter) -> int:
    if errors.count:
        print(f"driver failing: {errors.count} browser console/page error(s) reported", file=sys.stderr)
        return 1
    return 0


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__, file=sys.stderr)
        return 1

    script_path = Path(sys.argv[1])
    frontend_url = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_FRONTEND_URL
    credentials_path = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(DEFAULT_CREDENTIALS_PATH)

    # Deliberately validate before sync_playwright so invalid input cannot launch a browser.
    load_jsonl_script(script_path)

    errors = BrowserErrorCounter()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--no-sandbox"])
        context = browser.new_context(viewport={"width": 1000, "height": 800})
        page = context.new_page()
        page.on("console", lambda msg: errors.on_console(msg.type, msg.text))
        page.on("pageerror", errors.on_page_error)
        try:
            login(page, frontend_url, credentials_path)
            run_script(page, frontend_url, script_path)
        except Exception as error:
            failure_id = f"{time.strftime('%Y-%m-%dT%H:%M:%S')}.{secrets.token_hex(4)}"
            artifact_dir = script_path.parent / "artifacts"
            artifact_dir.mkdir(parents=True, exist_ok=True)
            base_name = f"failure-{failure_id}"
            try:
                page.screenshot(path=str(artifact_dir / f"{base_name}.png"))
                (artifact_dir / f"{base_name}.html").write_text(page.content(), encoding="utf-8")
                (artifact_dir / f"{base_name}.txt").write_text(
                    f"url: {page.url.partition('?')[0].partition('#')[0]}\nerror: {error!r}\n",
                    encoding="utf-8",
                )
            except Exception as diagnostic_error:
                print(f"failed to capture failure diagnostics: {diagnostic_error!r}", file=sys.stderr)
            raise
        finally:
            browser.close()
    return _exit_code_for(errors)


if __name__ == "__main__":
    raise SystemExit(main())
