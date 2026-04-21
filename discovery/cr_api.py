"""
Hit /api/?billingmanager.loadAuth correctly by matching the SPA's headers:
  - x-crapi-clientsource: members-spa  (the critical gatekeeper header)
  - x-csrf-token: <live token>          (different from the cookie value)
  - content-type: application/json; charset=UTF-8
"""
from __future__ import annotations
import json, os, time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

OUT = Path(__file__).parent / "output" / "centralreach"
SESSION_DIR = OUT / "session"
AUTH_DIR = OUT / "client_360"

env_path = Path(__file__).parent.parent / ".env"
for line in env_path.read_text().splitlines():
    if "=" in line and not line.strip().startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

USERNAME = os.environ["CR_USERNAME"]
PASSWORD = os.environ["CR_PASSWORD"]
LOGIN_URL = "https://login.centralreach.com/login"
STORAGE_STATE_FILE = SESSION_DIR / "storage_state.json"
CLIENT_ID = 4836808

STEALTH_INIT = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
Object.defineProperty(navigator, 'languages', { get: () => ['en-US','en'] });
window.chrome = window.chrome || { runtime: {} };
"""


def _fill(page, sels, v):
    for s in sels:
        el = page.query_selector(s)
        if el and el.is_visible():
            el.fill(v); return True
    return False


def _click(page, sels):
    for s in sels:
        el = page.query_selector(s)
        if el and el.is_visible():
            el.click(); return True
    return False


def login(page):
    page.goto(LOGIN_URL, wait_until="domcontentloaded"); time.sleep(2)
    _fill(page, ['input[type="email"]'], USERNAME)
    _click(page, ['button[type="submit"]'])
    dead = time.time() + 15
    while time.time() < dead:
        if _fill(page, ['input[type="password"]'], PASSWORD): break
        time.sleep(0.5)
    _click(page, ['button[type="submit"]'])
    dead = time.time() + 120; picker = False
    while time.time() < dead:
        cur = page.url; host = urlparse(cur).hostname or ""
        if "login.centralreach.com" in host and "/applications/" in cur and not picker:
            time.sleep(2)
            for s in ['button:has-text("Continue")', 'a:has-text("Continue")', 'a[href*="members.centralreach"]', 'button[type="submit"]', 'button']:
                el = page.query_selector(s)
                if el and el.is_visible():
                    el.click(); picker = True; time.sleep(3); break
        if host and "login.centralreach.com" not in host:
            time.sleep(5); return
        time.sleep(2)


def find_csrf(page) -> str:
    """Find the live CSRF token the SPA uses."""
    js = r"""
    () => {
        const sources = {};
        // Check window globals
        for (const k of Object.keys(window)) {
            if (k.toLowerCase().includes('csrf')) {
                try { sources['window.'+k] = String(window[k]).slice(0,200); } catch(e) {}
            }
        }
        // Check meta tags
        for (const m of document.querySelectorAll('meta')) {
            const n = m.getAttribute('name') || '';
            const c = m.getAttribute('content') || '';
            if (n.toLowerCase().includes('csrf')) sources['meta:'+n] = c;
        }
        // Check localStorage + sessionStorage
        for (const st of [localStorage, sessionStorage]) {
            for (let i=0; i<st.length; i++) {
                const k = st.key(i);
                if (k && k.toLowerCase().includes('csrf')) {
                    sources['storage:'+k] = st.getItem(k);
                }
            }
        }
        // csrf-token cookie
        const m = document.cookie.match(/csrf-token=([^;]+)/);
        if (m) sources['cookie:csrf-token'] = m[1];
        return sources;
    }
    """
    return page.evaluate(js)


def call_api_full_headers(page, path: str, body: dict, csrf: str) -> dict:
    """Call /api/ endpoint with ALL the headers the SPA uses."""
    js = """
    async (args) => {
        const r = await fetch(args.path, {
            method: 'POST',
            credentials: 'include',
            headers: {
                'Content-Type': 'application/json; charset=UTF-8',
                'Accept': 'application/json, text/javascript, */*; q=0.01',
                'X-Requested-With': 'XMLHttpRequest',
                'X-Crapi-Clientsource': 'members-spa',
                'X-Csrf-Token': args.csrf,
            },
            body: JSON.stringify(args.body),
        });
        const text = await r.text();
        return {status: r.status, contentType: r.headers.get('content-type') || '', length: text.length, body: text};
    }
    """
    return page.evaluate(js, {"path": path, "body": body, "csrf": csrf})


def save_and_describe(label, res) -> dict:
    entry = {"label": label, "status": res.get("status"), "contentType": res.get("contentType"), "length": res.get("length")}
    ct = (res.get("contentType") or "").lower()
    if "json" in ct:
        try:
            parsed = json.loads(res["body"])
            (AUTH_DIR / f"v2_{label}.json").write_text(json.dumps(parsed, indent=2))
            if isinstance(parsed, dict):
                entry["top_keys"] = list(parsed.keys())[:20]
                for k, v in parsed.items():
                    if isinstance(v, list):
                        entry[f"list_{k}_len"] = len(v)
                        if v and isinstance(v[0], dict):
                            entry[f"list_{k}_item_keys"] = list(v[0].keys())[:20]
            print(f"[{label}] OK status={res['status']} top_keys={entry.get('top_keys')}")
            for k, v in entry.items():
                if k.startswith("list_") and k.endswith("_len"):
                    print(f"   .{k[5:-4]}: {v} items")
        except Exception as e:
            entry["parse_error"] = str(e)
            (AUTH_DIR / f"v2_{label}.raw.txt").write_text(res["body"][:20000])
    else:
        (AUTH_DIR / f"v2_{label}.raw.txt").write_text(res["body"][:20000])
        entry["note"] = "non-json"
        print(f"[{label}] non-json status={res['status']} len={res['length']}")
    return entry


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False, args=["--disable-blink-features=AutomationControlled"])
        ctx_kwargs = dict(
            viewport={"width": 1440, "height": 900},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
            locale="en-US",
        )
        if STORAGE_STATE_FILE.exists():
            ctx_kwargs["storage_state"] = str(STORAGE_STATE_FILE)
        context = browser.new_context(**ctx_kwargs)
        context.add_init_script(STEALTH_INIT)
        page = context.new_page()

        try:
            page.goto("https://members.centralreach.com/", wait_until="domcontentloaded", timeout=30000)
            time.sleep(7)
            if "login.centralreach.com" in (urlparse(page.url).hostname or ""):
                print("[session] expired — re-logging")
                login(page)
                page.goto("https://members.centralreach.com/", wait_until="domcontentloaded")
                time.sleep(7)
            context.storage_state(path=str(STORAGE_STATE_FILE))

            # Find live CSRF token
            sources = find_csrf(page)
            print(f"\n[csrf] found sources: {list(sources.keys())}")
            for k, v in sources.items():
                print(f"   {k}: {str(v)[:80]}")

            # Prefer non-cookie CSRF if available
            csrf = None
            for k in sources:
                if not k.startswith("cookie:"):
                    csrf = sources[k]
                    print(f"[csrf] using {k}")
                    break
            if not csrf:
                csrf = sources.get("cookie:csrf-token")
                print(f"[csrf] falling back to cookie csrf-token")
            if not csrf:
                raise RuntimeError("no CSRF token found")

            TZ = -300
            calls = [
                ("loadAuth_contactId",  "/api/?billingmanager.loadAuth",                {"contactId": CLIENT_ID, "_utcOffsetMinutes": TZ}),
                ("loadAuth_clientId",   "/api/?billingmanager.loadAuth",                {"clientId": CLIENT_ID, "_utcOffsetMinutes": TZ}),
                ("loadAuth_id",         "/api/?billingmanager.loadAuth",                {"id": CLIENT_ID, "_utcOffsetMinutes": TZ}),
                ("loadPayor_contactId", "/api/?billingmanager.loadauthorizationspayor", {"contactId": CLIENT_ID, "_utcOffsetMinutes": TZ}),
                ("loadPayor_clientId",  "/api/?billingmanager.loadauthorizationspayor", {"clientId": CLIENT_ID, "_utcOffsetMinutes": TZ}),
                ("loadContactDetails",  "/api/?contacts.loadcontactdetails",            {"id": CLIENT_ID, "_utcOffsetMinutes": TZ}),
                ("loadContactAppointments", "/api/?contacts.loadcontactappointments",   {"contactId": CLIENT_ID, "viewType": "overview", "startDate": "04/17/2026", "endDate": "04/17/2027", "page": 1, "pageSize": 50, "_utcOffsetMinutes": TZ}),
                ("loadContactBilling",  "/api/?contacts.loadcontactbillingentries",     {"contactId": CLIENT_ID, "viewType": "overview", "startDate": "01/01/2026", "endDate": "04/19/2026", "page": 1, "pageSize": 50, "_utcOffsetMinutes": TZ}),
            ]
            results = []
            for label, path, body in calls:
                print(f"\n[api] POST {path}  body={json.dumps(body)[:160]}")
                res = call_api_full_headers(page, path, body, csrf)
                results.append(save_and_describe(label, res))

            (AUTH_DIR / "v2_summary.json").write_text(json.dumps(results, indent=2))
            print("\n=== RESULTS ===")
            for r in results:
                ok = "OK " if (r.get("status") == 200 and "json" in (r.get("contentType") or "")) else f"FAIL({r.get('status')})"
                print(f"  {r['label']:<28} {ok}  len={r.get('length','?')}  keys={r.get('top_keys','')}")
        finally:
            time.sleep(3)
            context.close()
            browser.close()


if __name__ == "__main__":
    main()
