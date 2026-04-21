"""
Log in, navigate to a client's Authorizations tab, and intercept the real
network request the SPA makes to /api/?billingmanager.* — we need the exact
body/headers to replicate it.
"""
from __future__ import annotations
import json, os, time
from pathlib import Path
from urllib.parse import urlparse, unquote_plus

from playwright.sync_api import sync_playwright

OUT = Path(__file__).parent / "output" / "centralreach"
SESSION_DIR = OUT / "session"
CAPTURE_DIR = OUT / "captures"
CAPTURE_DIR.mkdir(parents=True, exist_ok=True)

env_path = Path(__file__).parent.parent / ".env"
for line in env_path.read_text().splitlines():
    if "=" in line and not line.strip().startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

USERNAME = os.environ["CR_USERNAME"]
PASSWORD = os.environ["CR_PASSWORD"]
CLIENT_ID = 4836808
LOGIN_URL = "https://login.centralreach.com/login"
STORAGE_STATE_FILE = SESSION_DIR / "storage_state.json"

STEALTH_INIT = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
Object.defineProperty(navigator, 'languages', { get: () => ['en-US','en'] });
Object.defineProperty(navigator, 'plugins', { get: () => [1,2,3,4,5] });
window.chrome = window.chrome || { runtime: {} };
"""

# Candidate URLs to land the SPA on a client's Authorizations tab
CANDIDATE_URLS = [
    f"https://members.centralreach.com/#contact/{CLIENT_ID}/authorizations",
    f"https://members.centralreach.com/#contacts/{CLIENT_ID}/authorizations",
    f"https://members.centralreach.com/#client/{CLIENT_ID}/authorizations",
    f"https://members.centralreach.com/#/contact/{CLIENT_ID}/authorizations",
    f"https://members.centralreach.com/#contact/{CLIENT_ID}",
    f"https://members.centralreach.com/#contacts/?filter=clients",
]


def _fill(page, selectors, value):
    for sel in selectors:
        el = page.query_selector(sel)
        if el and el.is_visible():
            el.fill(value)
            return True
    return False


def _click(page, selectors):
    for sel in selectors:
        el = page.query_selector(sel)
        if el and el.is_visible():
            el.click()
            return True
    return False


def login(page):
    print(f"[login] goto {LOGIN_URL}")
    page.goto(LOGIN_URL, wait_until="domcontentloaded")
    time.sleep(2)
    _fill(page, ['input[type="email"]', 'input[name="username"]', '#username', '#email'], USERNAME)
    _click(page, ['button[type="submit"]', 'button:has-text("Continue")', 'button:has-text("Next")'])
    # wait for pw field
    deadline = time.time() + 15
    while time.time() < deadline:
        if _fill(page, ['input[type="password"]', '#password'], PASSWORD):
            break
        time.sleep(0.5)
    _click(page, ['button[type="submit"]', 'button:has-text("Continue")', 'button:has-text("Log in")'])

    # wait for host change, handle app picker
    deadline = time.time() + 120
    picker = False
    while time.time() < deadline:
        cur = page.url
        host = urlparse(cur).hostname or ""
        if "login.centralreach.com" in host and "/applications/" in cur and not picker:
            print("[login] app picker — clicking through")
            time.sleep(2)
            for sel in ['button:has-text("Continue")', 'button:has-text("Log In")', 'a:has-text("Continue")', 'a[href*="members.centralreach"]', 'button[type="submit"]', 'button']:
                el = page.query_selector(sel)
                if el and el.is_visible():
                    el.click()
                    picker = True
                    time.sleep(3)
                    break
        if host and "login.centralreach.com" not in host:
            print(f"[login] off login host -> {host}")
            time.sleep(5)
            return
        time.sleep(2)
    raise RuntimeError("login timeout")


def main():
    captured_requests = []

    def on_request(req):
        url = req.url
        if "/api/" in url and "members.centralreach.com" in url:
            try:
                post_data = req.post_data
            except Exception:
                post_data = None
            entry = {
                "method": req.method,
                "url": url,
                "post_data": post_data,
                "post_data_urldecoded": unquote_plus(post_data) if post_data else None,
                "resource_type": req.resource_type,
                "headers": {k: v for k, v in req.headers.items() if k.lower() not in ("cookie",)},
            }
            captured_requests.append(entry)
            print(f"[capture] REQUEST {req.method} {url}  body={post_data[:200] if post_data else '-'}")

    def on_response(resp):
        url = resp.url
        if "/api/" in url and "members.centralreach.com" in url:
            try:
                ct = resp.headers.get("content-type", "")
            except Exception:
                ct = ""
            body_text = None
            if "json" in ct.lower():
                try:
                    body_text = resp.text()
                except Exception:
                    body_text = None
            entry = {
                "url": url,
                "status": resp.status,
                "content_type": ct,
                "body_first_400": (body_text[:400] if body_text else None),
            }
            # attach body to matching request
            for req in reversed(captured_requests):
                if req["url"] == url and "response" not in req:
                    req["response"] = entry
                    if body_text:
                        req["response_body"] = body_text
                    break
            print(f"[capture] RESPONSE {resp.status} {url}  ct={ct}")

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
        )
        # If a valid storage_state exists, reuse it to skip login
        use_saved = STORAGE_STATE_FILE.exists()
        if use_saved:
            print(f"[session] reusing saved storage_state from {STORAGE_STATE_FILE}")
            context = browser.new_context(
                viewport={"width": 1440, "height": 900},
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
                locale="en-US",
                storage_state=str(STORAGE_STATE_FILE),
            )
        else:
            context = browser.new_context(
                viewport={"width": 1440, "height": 900},
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
                locale="en-US",
            )
        context.add_init_script(STEALTH_INIT)
        page = context.new_page()
        page.on("request", on_request)
        page.on("response", on_response)

        try:
            if use_saved:
                # Verify session still valid by visiting members root
                page.goto("https://members.centralreach.com/", wait_until="domcontentloaded", timeout=30000)
                time.sleep(6)
                if "login.centralreach.com" in (urlparse(page.url).hostname or ""):
                    print("[session] saved session expired — logging in fresh")
                    login(page)
            else:
                login(page)

            cur = urlparse(page.url).hostname or ""
            if "members.centralreach.com" not in cur:
                page.goto("https://members.centralreach.com/", wait_until="domcontentloaded", timeout=30000)
                time.sleep(5)

            # Persist fresh session
            SESSION_DIR.mkdir(parents=True, exist_ok=True)
            (SESSION_DIR / "cookies.json").write_text(json.dumps(context.cookies(), indent=2))
            context.storage_state(path=str(STORAGE_STATE_FILE))
            print(f"[session] saved refreshed cookies + storage_state")

            # Navigate to likely client/authorization pages
            for url in CANDIDATE_URLS:
                print(f"\n[nav] -> {url}")
                try:
                    # Hash-only change: JS nav
                    if page.url.split("#")[0] == url.split("#")[0]:
                        page.evaluate(f"window.location.hash = {json.dumps(url.split('#')[1])}")
                    else:
                        page.goto(url, wait_until="domcontentloaded", timeout=30000)
                except Exception as e:
                    print(f"[nav] error: {e}")
                # Let SPA render and fire XHRs
                time.sleep(8)
                print(f"[nav] current url: {page.url}")

            # Try clicking Authorizations tab by text — many possible selectors
            print("\n[ui] looking for Authorizations tab/link...")
            for sel in [
                'a:has-text("Authorizations")',
                'button:has-text("Authorizations")',
                '[role="tab"]:has-text("Authorizations")',
                'text=/^Authorizations$/',
            ]:
                try:
                    el = page.query_selector(sel)
                    if el and el.is_visible():
                        print(f"[ui] click Authorizations via {sel}")
                        el.click()
                        time.sleep(6)
                        break
                except Exception:
                    continue

            # Save captures
            (CAPTURE_DIR / "api_calls.json").write_text(json.dumps(captured_requests, indent=2, default=str))
            print(f"\n[out] captured {len(captured_requests)} /api/ requests")
            for r in captured_requests:
                print(f"  {r['method']} {r['url'][:100]}  body={str(r.get('post_data'))[:100]}  resp={r.get('response', {}).get('status')}")

        finally:
            time.sleep(3)
            context.close()
            browser.close()


if __name__ == "__main__":
    main()
