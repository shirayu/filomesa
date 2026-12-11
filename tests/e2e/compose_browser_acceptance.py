"""Browser half of the opt-in production Compose acceptance run."""

from __future__ import annotations

import os
import traceback
from pathlib import Path

from playwright.sync_api import Page, sync_playwright


def _read_claim(path: Path) -> tuple[str, str]:
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.strip().split(":", 1)
        if len(parts) == 2 and parts[0].isdigit() and parts[1]:
            return parts[0], parts[1]
    raise AssertionError("setup claim output did not contain a generation/token pair")


def _complete_setup(page: Page, base_url: str, claim_file: Path, password_file: Path) -> None:
    generation, token = _read_claim(claim_file)
    password = password_file.read_text(encoding="utf-8")
    invalid_token = f"{'A' if token[0] != 'A' else 'B'}{token[1:]}"
    page.goto(base_url, wait_until="domcontentloaded")
    page.locator("#setup-claim-code").fill(f"{generation}:{invalid_token}")
    page.locator("#setup-admin-username").fill("compose-admin")
    page.locator("#setup-admin-password").fill(password)
    page.locator("#setup-admin-password-confirmation").fill(password)
    page.get_by_role("button", name="Create administrator").click()
    page.get_by_text("The setup claim is invalid, expired, or already used.").wait_for()
    page.locator("#setup-claim-code").fill(f"{generation}:{token}")
    page.get_by_role("button", name="Create administrator").click()
    page.get_by_text("Setup complete").wait_for()


def _login(page: Page, base_url: str, password_file: Path) -> None:
    """Perform the first real browser login after setup handoff."""
    page.goto(f"{base_url}/login", wait_until="domcontentloaded")
    page.locator("#login-username").fill("compose-admin")
    page.locator("#login-password").fill(password_file.read_text(encoding="utf-8"))
    page.get_by_role("button", name="Login").click()
    page.locator("#login-username").wait_for(state="detached")


def main() -> int:
    base_url = os.environ.get("COMPOSE_ACCEPTANCE_BASE_URL", "http://127.0.0.1:26100")
    claim_file = Path(os.environ["COMPOSE_ACCEPTANCE_CLAIM_FILE"])
    password_file = Path(os.environ["COMPOSE_ACCEPTANCE_PASSWORD_FILE"])
    phase = os.environ.get("COMPOSE_ACCEPTANCE_BROWSER_PHASE", "setup")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            try:
                if phase == "setup":
                    _complete_setup(page, base_url, claim_file, password_file)
                elif phase == "login":
                    _login(page, base_url, password_file)
                else:
                    raise ValueError(f"Unsupported browser acceptance phase: {phase}")
            except Exception:
                print(f"Compose acceptance browser URL: {page.url}")
                print(f"Compose acceptance browser title: {page.title()}")
                print(f"Compose acceptance browser body: {page.locator('body').inner_text(timeout=2_000)}")
                traceback.print_exc()
                raise
        finally:
            browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
