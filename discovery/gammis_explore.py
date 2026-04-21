"""
Georgia Medicaid (GAMMIS) discovery.

Logs into the GAMMIS portal (ADFS-based auth), pauses for MFA entered by operator
in the browser, then navigates to the Switch Provider page and catalogs:
  - page structure (headings, nav, tabs, table headers, form labels)
  - all network calls made by the page
  - full page HTML (for offline analysis)

Reuses session via storage_state for subsequent runs.
"""
from __future__ import annotations
import json, os, time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, Page

OUT = Path(__file__).parent / "output" / "gammis"
OUT.mkdir(parents=True, exist_ok=True)
SESSION_DIR = OUT / "session"
SESSION_DIR.mkdir(parents=True, exist_ok=True)
STORAGE_STATE_FILE = SESSION_DIR / "storage_state.json"

env_path = Path(__file__).parent.parent / ".env"
for line in env_path.read_text().splitlines():
    if "=" in line and not line.strip().startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

USER = os.environ["GAMMIS_USERNAME"]
PASS = os.environ["GAMMIS_PASSWORD"]
MFA_CODE = os.environ.get("GAMMIS_MFA_CODE")

LOGIN_URL = (
    "https://sso.gammis.com/adfs/ls/?wa=wsignin1.0&wtrealm=https%3A%2F%2Fhome.gammis.com%2Fhome%2F"
    "&wctx=rm%3D0%26id%3Dpassive%26ru%3D%252Fhome%252F"
    "&wct=2026-04-20T13%3A21%3A57Z&whr=https%3A%2F%2Fsso.gammis.com%2Fadfs%2Fls%2Fid"
)
SWITCH_PROVIDER_URL = "https://www.mmis.georgia.gov/portal/Switch%20Provider/tabid/68/Default.aspx"

STEALTH_INIT = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
Object.defineProperty(navigator, 'languages', { get: () => ['en-US','en'] });
Object.defineProperty(navigator, 'plugins', { get: () => [1,2,3,4,5] });
window.chrome = window.chrome || { runtime: {} };
"""


def _fill(page: Page, sels, v):
    for s in sels:
        el = page.query_selector(s)
        if el and el.is_visible():
            el.fill(v)
            print(f"[login] filled via {s}")
            return True
    return False


def _click(page: Page, sels):
    for s in sels:
        el = page.query_selector(s)
        if el and el.is_visible():
            el.click()
            print(f"[login] clicked via {s}")
            return True
    return False


def login_with_mfa(page: Page) -> None:
    print(f"[login] goto {LOGIN_URL[:80]}...")
    page.goto(LOGIN_URL, wait_until="domcontentloaded")
    time.sleep(2)
    print(f"[login] url: {page.url}")

    # ADFS typically has username + password on same page, or split
    user_sel = [
        'input[name="UserName"]', 'input[name="username"]',
        'input[type="email"]', '#userNameInput', '#usernameinput',
        'input[type="text"]:not([type="hidden"])',
    ]
    pass_sel = [
        'input[name="Password"]', 'input[name="password"]',
        'input[type="password"]', '#passwordInput',
    ]
    submit_sel = [
        'input[type="submit"]', 'button[type="submit"]',
        'input[value="Sign in"]', '#submitButton',
        'button:has-text("Sign in")', 'button:has-text("Log in")',
    ]

    if not _fill(page, user_sel, USER):
        # Maybe two-step: try submitting just username and waiting for password
        raise RuntimeError("no username field found on login page")

    # Password may be on the same page
    if not _fill(page, pass_sel, PASS):
        # Try clicking submit to advance to password page
        _click(page, submit_sel)
        time.sleep(3)
        # Now try again
        deadline = time.time() + 15
        while time.time() < deadline:
            if _fill(page, pass_sel, PASS):
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("no password field found after username")

    _click(page, submit_sel)
    time.sleep(3)

    # Try to auto-fill MFA if we have a code
    mfa_sel = [
        'input[name="ChallengeQuestionAnswer"]', 'input[name="authCode"]',
        'input[name="code"]', 'input[name="otp"]', 'input[name="mfacode"]',
        '#challengeQuestionInput', '#authCode', '#otp', '#code',
        'input[type="tel"]', 'input[autocomplete="one-time-code"]',
        'input[type="text"]:not([type="hidden"])',
    ]
    if MFA_CODE:
        print(f"[mfa] auto-filling code {MFA_CODE[:2]}****")
        deadline = time.time() + 30
        filled_el = None
        filled_via = None
        while time.time() < deadline and not filled_el:
            for s in mfa_sel:
                try:
                    el = page.query_selector(s)
                    if el and el.is_visible():
                        cur_val = el.input_value() if hasattr(el, 'input_value') else ''
                        if cur_val and cur_val.lower() == USER.lower():
                            continue
                        el.fill(MFA_CODE)
                        filled_el = el
                        filled_via = s
                        print(f"[mfa] filled via {s}")
                        break
                except Exception:
                    continue
            if filled_el:
                break
            time.sleep(1)

        if filled_el:
            time.sleep(1)
            # Submit the MFA form — press Enter on the field (most reliable across ADFS variants)
            try:
                filled_el.press("Enter")
                print("[mfa] pressed Enter on MFA field")
            except Exception as e:
                print(f"[mfa] Enter failed: {e}; trying click submit")
                _click(page, submit_sel)
            time.sleep(3)

    # Wait for redirect off ADFS
    print("\n" + "=" * 70)
    print("  Waiting up to 3 min for redirect off ADFS...")
    if not MFA_CODE:
        print("  If MFA prompt shows, enter code directly in the browser window.")
    print("=" * 70 + "\n")

    deadline = time.time() + 180
    last_url = None
    kmsi_handled = False
    while time.time() < deadline:
        try:
            cur = page.url
        except Exception:
            cur = ""
        if cur != last_url:
            print(f"[mfa-wait] url: {cur}")
            last_url = cur
        host = urlparse(cur).hostname or ""

        # Handle "Keep me signed in?" prompt (ADFS often shows this after MFA)
        if not kmsi_handled and "sso.gammis.com" in host:
            for lbl in ["Yes", "No", "Stay signed in"]:
                try:
                    btn = page.query_selector(f'input[value="{lbl}"], button:has-text("{lbl}")')
                    if btn and btn.is_visible():
                        print(f"[kmsi] clicking '{lbl}'")
                        btn.click()
                        kmsi_handled = True
                        time.sleep(3)
                        break
                except Exception:
                    continue

        if host and "sso.gammis.com" not in host and "adfs" not in cur.lower():
            if "gammis.com" in host or "georgia.gov" in host:
                print(f"[login] landed on {host}")
                time.sleep(6)  # let home page fully render
                return
        time.sleep(2)
    raise RuntimeError(f"login/MFA timeout; current url={page.url}")


def extract_structure(page: Page) -> dict:
    js = r"""
    () => {
        const uniq = arr => [...new Set(arr.filter(Boolean).map(s=>s.trim()).filter(s=>s.length>0 && s.length<200))];
        const txt = el => (el && el.innerText || '').trim();
        return {
            title: document.title,
            h1: uniq(Array.from(document.querySelectorAll('h1')).map(txt)),
            h2: uniq(Array.from(document.querySelectorAll('h2')).map(txt)),
            h3: uniq(Array.from(document.querySelectorAll('h3')).map(txt)),
            tabs: uniq(Array.from(document.querySelectorAll('[role="tab"], .tab, .nav-tabs a, .tabs a, .tabstrip a')).map(txt)),
            navItems: uniq(Array.from(document.querySelectorAll('nav a, .menu a, .navigation a, .sidebar a')).map(a => (a.innerText||'').trim() + ' | ' + (a.href||''))),
            buttons: uniq(Array.from(document.querySelectorAll('button, input[type="submit"], input[type="button"], a.button')).map(b => txt(b) || b.value || '')).slice(0, 60),
            formLabels: uniq(Array.from(document.querySelectorAll('label')).map(txt)),
            thHeaders: uniq(Array.from(document.querySelectorAll('th')).map(txt)),
            tdSample: uniq(Array.from(document.querySelectorAll('td')).slice(0, 40).map(txt)).slice(0, 40),
            links: uniq(Array.from(document.querySelectorAll('a[href]')).map(a => (a.innerText||'').trim() + ' | ' + a.getAttribute('href'))).slice(0, 100),
            iframes: Array.from(document.querySelectorAll('iframe')).map(f => f.src || f.name || 'unnamed'),
            forms: Array.from(document.querySelectorAll('form')).map(f => ({
                action: f.action, method: f.method,
                fields: Array.from(f.querySelectorAll('input,select,textarea')).map(i => ({name: i.name, type: i.type || i.tagName.toLowerCase(), id: i.id}))
            })),
        };
    }
    """
    try:
        return page.evaluate(js)
    except Exception as e:
        return {"error": str(e)}


def main():
    network_log: list[dict] = []
    redirect_chain: list[dict] = []  # detailed for curl_cffi replay

    def on_request(req):
        url = req.url
        host = urlparse(url).hostname or ""
        if "gammis.com" in host or "georgia.gov" in host:
            redirect_chain.append({
                "type": "request",
                "method": req.method,
                "url": url,
                "resource_type": req.resource_type,
                "is_navigation": req.is_navigation_request(),
                "headers": {k: v for k, v in req.headers.items() if k.lower() not in ("cookie",)},
                "post_data": req.post_data,
            })

    def on_response(resp):
        url = resp.url
        host = urlparse(url).hostname or ""
        if "gammis.com" in host or "georgia.gov" in host:
            network_log.append({
                "method": resp.request.method,
                "status": resp.status,
                "url": url,
                "resource_type": resp.request.resource_type,
            })
            # For navigations, capture response headers + redirect location
            try:
                is_nav = resp.request.is_navigation_request()
            except Exception:
                is_nav = False
            if is_nav or resp.status in (301, 302, 303, 307, 308):
                try:
                    rheaders = resp.headers
                except Exception:
                    rheaders = {}
                redirect_chain.append({
                    "type": "response",
                    "status": resp.status,
                    "url": url,
                    "location": rheaders.get("location") if rheaders else None,
                    "set_cookie_count": len([k for k in (rheaders or {}) if k.lower() == "set-cookie"]),
                    "content_type": (rheaders or {}).get("content-type"),
                })

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
        )
        ctx_kwargs = dict(
            viewport={"width": 1440, "height": 900},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
            locale="en-US",
        )
        use_saved = STORAGE_STATE_FILE.exists()
        if use_saved:
            print(f"[session] reusing saved storage_state")
            ctx_kwargs["storage_state"] = str(STORAGE_STATE_FILE)
        context = browser.new_context(**ctx_kwargs)
        context.add_init_script(STEALTH_INIT)
        page = context.new_page()
        page.on("request", on_request)
        page.on("response", on_response)

        try:
            if use_saved:
                page.goto("https://home.gammis.com/home/", wait_until="domcontentloaded", timeout=30000)
                time.sleep(5)
                host = urlparse(page.url).hostname or ""
                if "sso.gammis.com" in host or "adfs" in page.url.lower():
                    print("[session] expired — fresh login needed")
                    login_with_mfa(page)
            else:
                login_with_mfa(page)

            # Persist session post-login
            context.storage_state(path=str(STORAGE_STATE_FILE))
            (SESSION_DIR / "cookies.json").write_text(json.dumps(context.cookies(), indent=2))
            print(f"[session] saved: {len(context.cookies())} cookies")

            # Capture home landing page first
            print(f"\n[home] current url: {page.url}")
            home_struct = extract_structure(page)
            (OUT / "01_home_landing.json").write_text(json.dumps(home_struct, indent=2, default=str))
            (OUT / "01_home_landing.html").write_text(page.content(), encoding="utf-8")
            print(f"[home] title='{home_struct.get('title')}' h1={home_struct.get('h1')[:3]} links={len(home_struct.get('links', []))}")

            # Dump all buttons/links on home page so we can find "Web Portal"
            all_interactive = page.evaluate("""
            () => {
                const out = [];
                for (const el of document.querySelectorAll('a[href], button, input[type="button"], input[type="submit"], [role="button"]')) {
                    const href = el.href || '';
                    const text = (el.innerText || el.value || '').trim();
                    const onclick = el.getAttribute('onclick') || '';
                    if (!text && !href) continue;
                    out.push({tag: el.tagName, text: text.slice(0,100), href, onclick: onclick.slice(0,200)});
                }
                return out;
            }
            """)
            (OUT / "01b_home_interactive.json").write_text(json.dumps(all_interactive, indent=2))
            print(f"\n[home] {len(all_interactive)} interactive elements on home page:")
            for el in all_interactive[:40]:
                print(f"  {el['tag']:<6} '{el['text'][:60]}'  href={(el['href'] or '')[:80]}  onclick={(el['onclick'] or '')[:60]}")

            # Web Portal button uses window.open() → opens in a new tab.
            # Intercept the onclick to grab the redirect URL and navigate in the SAME tab.
            print("\n[webportal] extracting target URL from onclick handler...")
            target_url = page.evaluate("""
            () => {
                for (const a of document.querySelectorAll('a, button, [role="button"]')) {
                    const text = (a.innerText || '').trim().toLowerCase();
                    if (text !== 'web portal') continue;
                    const oc = a.getAttribute('onclick') || '';
                    // Match window.open('url', ...)
                    const m = oc.match(/window\\.open\\(['"]([^'"]+)['"]/);
                    if (m) return m[1];
                    // Also check data-url or href
                    return a.getAttribute('data-url') || a.href || null;
                }
                return null;
            }
            """)
            print(f"[webportal] target URL from onclick: {target_url}")

            if target_url:
                # The onclick target is relative like 'redirect.aspx?t=...'
                # Resolve relative to current URL
                from urllib.parse import urljoin
                full_url = urljoin(page.url, target_url)
                print(f"[webportal] resolved full URL: {full_url}")

                # Navigate in the same tab (simpler than popup handling)
                try:
                    page.goto(full_url, wait_until="domcontentloaded", timeout=60000)
                    print(f"[webportal] after goto: {page.url}")
                except Exception as e:
                    print(f"[webportal] goto error: {e}")

                # Wait for full SSO redirect chain
                print("[webportal] waiting for SSO redirect chain to complete...")
                last_url = ""
                stable_count = 0
                for i in range(30):
                    time.sleep(1.5)
                    try:
                        cur = page.url
                    except Exception:
                        cur = "?"
                    if cur == last_url:
                        stable_count += 1
                        if stable_count >= 4:
                            break
                    else:
                        stable_count = 0
                        print(f"  [t+{(i+1)*1.5:.1f}s] url: {cur}")
                    last_url = cur

                # Sometimes the page has a meta-refresh or JS redirect — give it time
                time.sleep(3)
                print(f"[webportal] final url: {page.url}")

                # If we landed on ADFS (SAML intermediate), wait longer for auto-submit
                host_now = urlparse(page.url).hostname or ""
                if "sso.gammis.com" in host_now or "adfs" in page.url.lower():
                    print("[webportal] on ADFS — waiting for SAML auto-submit...")
                    time.sleep(6)
                    # Check if there's a form to auto-submit
                    has_form = page.evaluate("() => !!document.querySelector('form')")
                    if has_form:
                        print("[webportal] SAML form detected — clicking submit")
                        try:
                            page.evaluate("""
                            () => {
                                const form = document.querySelector('form');
                                if (form) form.submit();
                            }
                            """)
                            time.sleep(8)
                        except Exception as e:
                            print(f"[webportal] form submit error: {e}")
                    print(f"[webportal] after SAML submit: {page.url}")
            else:
                print("[webportal] could not extract target URL from onclick")

            switch_struct = extract_structure(page)
            (OUT / "02_switch_provider.json").write_text(json.dumps({**switch_struct, "final_url": page.url}, indent=2, default=str))
            try:
                (OUT / "02_switch_provider.html").write_text(page.content(), encoding="utf-8")
            except Exception as e:
                print(f"[switch] content save failed: {e}")

            print(f"[switch] title='{switch_struct.get('title')}'")
            print(f"[switch] h1={switch_struct.get('h1')}")
            print(f"[switch] h2={switch_struct.get('h2')}")
            print(f"[switch] tabs={switch_struct.get('tabs')}")
            print(f"[switch] buttons (first 15)={switch_struct.get('buttons', [])[:15]}")
            print(f"[switch] thHeaders={switch_struct.get('thHeaders')}")
            print(f"[switch] formLabels={switch_struct.get('formLabels')[:20]}")
            print(f"[switch] iframes={switch_struct.get('iframes')}")

            # Save network log (unique)
            unique = {}
            for e in network_log:
                key = (e["method"], e["url"].split("?")[0])
                unique.setdefault(key, e)
            (OUT / "03_network_log.json").write_text(json.dumps(list(unique.values()), indent=2))
            print(f"\n[net] {len(unique)} unique requests logged")

            # Save full redirect chain — this is the curl_cffi blueprint
            (OUT / "04_redirect_chain.json").write_text(json.dumps(redirect_chain, indent=2, default=str))
            print(f"[net] {len(redirect_chain)} redirect-chain events logged (see 04_redirect_chain.json)")
            # Summarize navigation-level chain (just the 302/POST sequence)
            nav_only = [e for e in redirect_chain if (e.get("type")=="request" and e.get("is_navigation")) or (e.get("type")=="response" and e.get("status") in (200,302,303,301,307,308))]
            (OUT / "04_navigation_chain.json").write_text(json.dumps(nav_only, indent=2, default=str))

        finally:
            time.sleep(4)
            context.close()
            browser.close()


if __name__ == "__main__":
    main()
