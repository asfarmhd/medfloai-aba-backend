"""
Playwright-based CentralReach login.

Produces a `storage_state` dict (cookies + localStorage) by driving a real
Chromium through CR's multi-step login:
    email → Continue → password → Continue → application/tenant picker → SPA

This storage_state is then used by CrxApiClient / LegacyApiClient for all
subsequent HTTP calls — Playwright is only needed for login.

Adapted from discovery/cr_full_login.py.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlparse


LOGIN_URL = "https://login.centralreach.com/login"

STEALTH_INIT = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
Object.defineProperty(navigator, 'languages', { get: () => ['en-US','en'] });
Object.defineProperty(navigator, 'plugins', { get: () => [1,2,3,4,5] });
window.chrome = window.chrome || { runtime: {} };
"""


class CentralReachLoginError(Exception):
    pass


@dataclass
class LoginCredentials:
    email: str
    password: str
    app_id: str = 'blossomabaadmin'


def _fill_if_visible(page, selectors, value):
    for sel in selectors:
        try:
            el = page.query_selector(sel)
            if el and el.is_visible():
                el.fill(value)
                return True
        except Exception:
            # Page is mid-navigation; caller will retry on next tick.
            return False
    return False


def _click_if_visible(page, selectors):
    for sel in selectors:
        try:
            el = page.query_selector(sel)
            if el and el.is_visible():
                el.click()
                return True
        except Exception:
            # Page navigated between selectors (CR auto-forwards after login).
            # Treat as handled — the outer loop will detect landing-off-login.
            return True
    return False


def run_login(
    credentials: LoginCredentials,
    *,
    headless: bool = True,
    timeout_s: int = 180,
) -> dict:
    """Drive Playwright through the CR login flow and return storage_state.

    Raises CentralReachLoginError on any failure (no username field, MFA
    prompt we can't auto-handle, timeout waiting for app picker, etc.).
    """
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=headless,
            args=["--disable-blink-features=AutomationControlled"],
        )
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
            ),
            locale="en-US",
        )
        context.add_init_script(STEALTH_INIT)
        page = context.new_page()

        try:
            _do_login(page, credentials, timeout_s)
            return context.storage_state()
        finally:
            context.close()
            browser.close()


def _do_login(page, credentials: LoginCredentials, timeout_s: int) -> None:
    page.goto(LOGIN_URL, wait_until="domcontentloaded")
    time.sleep(2)

    user_sel = ['input[type="email"]', 'input[name="username"]', 'input[name="email"]', "#username", "#email"]
    pass_sel = ['input[type="password"]', 'input[name="password"]', "#password"]
    submit_sel = [
        'button[type="submit"]',
        'input[type="submit"]',
        'button:has-text("Continue")',
        'button:has-text("Next")',
        'button:has-text("Log in")',
        'button:has-text("Sign in")',
    ]

    if not _fill_if_visible(page, user_sel, credentials.email):
        raise CentralReachLoginError("Could not find email field on login page")
    _click_if_visible(page, submit_sel)

    # Wait for password field (multi-step form).
    deadline = time.time() + 20
    while time.time() < deadline:
        if _fill_if_visible(page, pass_sel, credentials.password):
            break
        time.sleep(0.5)
    else:
        raise CentralReachLoginError("Could not find password field after email submit")

    _click_if_visible(page, submit_sel)

    # Wait for redirect off login host, handling the app/tenant picker.
    # Check "are we off login host yet?" BEFORE picker work so an in-flight
    # navigation doesn't trip query_selector.
    deadline = time.time() + timeout_s
    picker_handled = False
    while time.time() < deadline:
        try:
            cur = page.url
        except Exception:
            time.sleep(0.5)
            continue
        host = urlparse(cur).hostname or ""

        # 1) Done — we've landed on the members portal.
        if host and "login.centralreach.com" not in host:
            time.sleep(5)  # let cookies settle
            return

        # 2) On app picker — click once.
        if "login.centralreach.com" in host and "/applications/" in cur and not picker_handled:
            time.sleep(2)
            picker_handled = _click_if_visible(page, [
                f'a:has-text("{credentials.app_id}")',
                'button:has-text("Continue")',
                'button:has-text("Log In")',
                'a:has-text("Continue")',
                'a[href*="members.centralreach"]',
                'button[type="submit"]',
                'button',  # last-resort: first button
            ])
            if picker_handled:
                time.sleep(3)

        time.sleep(2)

    raise CentralReachLoginError(
        f"Timed out waiting for redirect off login host. Last url: {page.url}"
    )
