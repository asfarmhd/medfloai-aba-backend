# GAMMIS (Georgia Medicaid) — Discovery Findings

**Portal:** https://home.gammis.com/home/  |  https://www.mmis.georgia.gov/portal/
**Account:** BLOSSOMYG (agent account representing BLOSSOM ABA THERAPY LLC)
**Auth:** ADFS 3.x (Microsoft) + WS-Federation SAML tokens + MFA (push/code)

---

## What the Switch Provider page actually is

It's the **multi-provider gateway** for Georgia Medicaid's provider portal.

When you log into GAMMIS as an **agent account** (a billing office / TPA / MSO that represents multiple clinics), you're not yet "inside" any specific provider's data. The Switch Provider page is where you pick *which provider you're acting on behalf of* for this session.

For Blossom's BLOSSOMYG agent account, we see:
- **1 provider**: `BLOSSOM ABA THERAPY LLC` (Payee, PO Box 22864 NEW YORK NY 10087)
- 0 trading partners

Once you "switch to" a provider (click Switch User), every subsequent action — claim submission, eligibility lookup, prior auth request, remittance view — runs in *that* provider's context.

### Page structure (from captures)
- `h1` headings: "User Information: Agent Account: BLOSSOMYG", "Switch Provider", "Switch Trading Partner"
- Table columns: `National Provider ID | Medicaid Provider ID | Reference Provider ID | Provider Type | Name | Address | City | State | Zip | Action Needed`
- **"Action Needed"** column — flags providers with enrollment/credentialing issues (critical alert signal)
- Provider types include: `AGENCIES AMBULATORY`, `BEHAVIORAL HEALTH & SOCIAL SVC`, `GROUP - BEHAVIORAL HEALTH`, and more

---

## Why this matters for MedfloAI-ABA (the architecture impact)

### 1. Multi-tenancy gate

Many ABA clinics have multiple legal entities (main clinic + satellite locations, each with its own NPI and Medicaid Provider ID). An agent account like BLOSSOMYG manages them all through this one page.

**Our scraper must "switch to" the right provider before any other Medicaid API call.** Otherwise queries return data for the wrong entity — or nothing.

### 2. Provider identity registry

This page gives us the canonical mapping:
| CR has | GAMMIS provides |
|---|---|
| Clinic-entered NPI (maybe wrong) | Authoritative NPI |
| Clinic-entered payer | Authoritative Medicaid Provider ID (state-level) |
| Internal provider names | Legal billing name + address of record |
| No enrollment status | **Action Needed** flag (enrollment issues) |

We can **reconcile CentralReach's records against GAMMIS's authoritative data** and surface mismatches (wrong NPI, enrollment lapse, address mismatch that causes claim rejections).

### 3. Pre-flight for every downstream Medicaid operation

Everything else we want from GAMMIS requires a provider context:
- Eligibility verification (270/271)
- Prior authorization (278, SAR submission)
- Claim status
- Remittance (835)
- Provider bulletins and enrollment notices

None of those queries work until we've walked through Switch Provider. This page is our **scraper's entry ramp**.

---

## The SSO authentication flow (captured end-to-end)

Here's what actually happens when clicking "Web Portal" on home.gammis.com — this is the blueprint for TLS-fingerprint replay:

```
┌──────────────────────────────────────────────────────────────────────┐
│ 1. Home page                                                          │
│    GET  https://home.gammis.com/home/                                 │
│    (user already authenticated via prior ADFS MFA)                    │
└──────────────────────────────────────────────────────────────────────┘
                               │ user clicks Web Portal →
                               │ window.open('redirect.aspx?t=<target>')
                               ▼
┌──────────────────────────────────────────────────────────────────────┐
│ 2. SSO bridge                                                         │
│    GET  https://home.gammis.com/home/redirect.aspx                    │
│           ?t=https%3A%2F%2Fwww.mmis.georgia.gov%2Fportal%2F...        │
│    → 302 → mmis.georgia.gov/portal/SignInPage.aspx                    │
└──────────────────────────────────────────────────────────────────────┘
                               ▼
┌──────────────────────────────────────────────────────────────────────┐
│ 3. Target domain asks "who are you?"                                  │
│    GET  https://www.mmis.georgia.gov/portal/SignInPage.aspx           │
│    → 302 → sso.gammis.com/adfs/ls/?wa=wsignin1.0&wtrealm=<target>     │
└──────────────────────────────────────────────────────────────────────┘
                               ▼
┌──────────────────────────────────────────────────────────────────────┐
│ 4. ADFS issues a SAML token                                           │
│    GET  https://sso.gammis.com/adfs/ls/                               │
│    Response: HTML page with an auto-submitting <form> containing:     │
│       wa = wsignin1.0                                                 │
│       wresult = <SAML RequestSecurityTokenResponse>                   │
│       wctx = <context>                                                │
└──────────────────────────────────────────────────────────────────────┘
                               ▼
┌──────────────────────────────────────────────────────────────────────┐
│ 5. Post SAML token back to target                                     │
│    POST https://www.mmis.georgia.gov/portal/SignInPage.aspx           │
│         (body ~12KB: wa=...&wresult=...&wctx=...)                     │
│    → 302 → same URL (second pass, now with session cookie)            │
└──────────────────────────────────────────────────────────────────────┘
                               ▼
┌──────────────────────────────────────────────────────────────────────┐
│ 6. Populate delegators, then redirect to landing                      │
│    GET  /portal/SignInPage.aspx                                       │
│    → 302 → /portal/PopulateDelegators.aspx                            │
│    → 302 → /portal/Switch%20Provider/tabid/68/Default.aspx            │
└──────────────────────────────────────────────────────────────────────┘
                               ▼
                         SWITCH PROVIDER PAGE
```

**Timing:** ~2-3 seconds end-to-end in Playwright. Curl_cffi replay should be ~500ms (no browser render).

---

## TLS fingerprint / `curl_cffi` login strategy

Here's how we do this WITHOUT a browser in production.

### The three challenges

1. **TLS fingerprint** — GAMMIS runs Microsoft IIS + ADFS. These typically allow plain `requests` but commercial ADFS deployments often behind Azure Front Door / Cloudflare / WAFs that fingerprint JA3. `curl_cffi` with `impersonate="chrome124"` matches Chrome's TLS exactly.
2. **MFA** — an MFA code is required on first login. Options below.
3. **Form scraping** — the SAML response page has an auto-submit form whose fields we must extract and POST.

### The code shape

```python
from curl_cffi import requests
from lxml import html

# Session that persists cookies across domains
s = requests.Session(impersonate="chrome124")

# 1) INTERACTIVE MFA LOGIN (once — store cookies)
# Option A: Playwright does the initial login + MFA, we extract cookies → s.cookies
# Option B: If we have the TOTP shared secret, generate codes with pyotp
#           (MedfloAI main backend already uses pyotp — requirements.txt)

# Assume cookies are loaded into `s` from a Playwright bootstrap. Now:

# 2) REPLAY THE SSO DANCE FOR WEB PORTAL
target = "https://www.mmis.georgia.gov/portal/SignInPage.aspx"
bridge = f"https://home.gammis.com/home/redirect.aspx?t={urllib.parse.quote(target, safe='')}"

r = s.get(bridge, allow_redirects=False)    # → 302 to target
r = s.get(r.headers["Location"], allow_redirects=False)  # → 302 to ADFS
r = s.get(r.headers["Location"])            # GET ADFS page → HTML with SAML form

# 3) PARSE THE SAML FORM AND POST IT
doc = html.fromstring(r.text)
form = doc.xpath("//form")[0]
action = form.get("action")                 # mmis.georgia.gov/portal/SignInPage.aspx
fields = {inp.get("name"): inp.get("value") for inp in form.xpath(".//input") if inp.get("name")}
# fields = {"wa": "wsignin1.0", "wresult": "<SAML>", "wctx": "..."}

r = s.post(action, data=fields, allow_redirects=True)
# Now `s` has a valid ASP.NET_SessionId cookie for mmis.georgia.gov

# 4) Follow the last 2 redirects to land on Switch Provider
r = s.get("https://www.mmis.georgia.gov/portal/Switch%20Provider/tabid/68/Default.aspx")
# r.text is the Switch Provider page HTML — parse table for providers
```

### Handling MFA in production

Three tiers, pick based on operational fit:

| Tier | How | Pros | Cons |
|---|---|---|---|
| **1. Playwright bootstrap (recommended)** | Interactive Playwright login with user-entered MFA code, once. Extract `storage_state()`. Reuse cookies with curl_cffi until expired (hours-to-days for ADFS) | Simple, works with any MFA method | Requires human touch on refresh |
| **2. TOTP auto-generation** | If the clinic uses TOTP (Google Authenticator / Authy), store the shared secret encrypted. Generate codes with `pyotp` at login time | Fully autonomous | Requires getting the TOTP seed out of the user's app — most providers make this hard intentionally |
| **3. SMS/email capture** | Route SMS to a twilio number; IMAP-poll email for MFA codes | Fully autonomous for SMS-based MFA | Operationally complex, fragile |

**Recommendation for Phase 1:** Tier 1. MedfloAI's existing backend already uses this exact pattern for Epic, CarePort, etc. — one-time Playwright login, extract session, curl_cffi for everything else.

### Cookie scope — what to persist

ADFS WS-Fed emits cookies on **three** domains that all matter:
| Domain | Key cookies |
|---|---|
| `sso.gammis.com` | `MSISAuth`, `MSISAuthenticated`, `MSISLoopDetectionCookie` (ADFS session) |
| `home.gammis.com` | `.AspNet.ApplicationCookie` (home portal session) |
| `www.mmis.georgia.gov` | `ASP.NET_SessionId`, `.ASPXAUTH`, `DNN session cookies` (provider portal session) |

All three must live in the cookie jar. Playwright's `context.cookies()` captures them all at once.

---

## Data we can pull from GAMMIS (once past Switch Provider)

The `/portal/` path is a classic ASP.NET Web Forms app (DotNetNuke — "DNN" — the `tabid=68` gives it away). The nav tree we'd expect:

| Module | What it gives us |
|---|---|
| **Member Eligibility** | 270/271-equivalent — is this client covered THIS MONTH, which MCO, benefits |
| **Authorizations** | Prior auth submissions, status (pending/approved/denied), units approved |
| **Claims** | Individual claim status — paid / pended / denied + denial code (CARC/RARC) |
| **Remittance Advice** | Downloadable 835 ERAs and paper EOBs |
| **Provider Profile** | Enrollment status, credentialing, revalidation due date |
| **Correspondence** | Letters, notices, bulletins |

These are all behind the Switch Provider gate — so the scraper must walk through it on every session setup.

---

## Where this fits in the MedfloAI-ABA architecture

```
CentralReach (operational truth)          GAMMIS (payer truth)
        │                                       │
        │ "we billed $X for Y sessions"         │ "we paid $Z, denied the rest, CARC 197"
        │                                       │
        └───────────────┬───────────────────────┘
                        ▼
                  MedfloAI-ABA
                  - reconciles the two
                  - surfaces: eligibility loss, denial triage, enrollment alerts
                  - pushes cleanup into CR
```

GAMMIS is the **payer reality** for our Georgia-based clients. For NC clients, the same role is played by **Trillium**. For multi-state clinics like Blossom, we'll need the same pattern per state (or more cleanly: use a clearinghouse like Availity that abstracts all of them).

---

## Saved artifacts

- `discovery/output/gammis/session/storage_state.json` — reusable cookies (10 cookies, gitignored)
- `discovery/output/gammis/01_home_landing.json/.html` — home page structure
- `discovery/output/gammis/01b_home_interactive.json` — all clickable elements including the Web Portal button
- `discovery/output/gammis/02_switch_provider.json/.html` — Switch Provider page structure
- `discovery/output/gammis/03_network_log.json` — all unique URLs hit
- `discovery/output/gammis/04_redirect_chain.json` — full 69-event trace for curl_cffi replay
- `discovery/output/gammis/04_navigation_chain.json` — navigation-only subset

---

## Next steps

1. **Walk the nav tree** — click each menu item in GAMMIS while `cr_capture_spa.py`-style capture is running, to map Eligibility, Auths, Claims, Remittance endpoints
2. **Implement the curl_cffi login function** — takes a Playwright-bootstrapped storage_state, replays the SSO chain, returns an authenticated session
3. **Switch-Provider automation** — on every scraper session, click through Switch Provider to the right provider by NPI before running any other query
4. **Compare GAMMIS data to CentralReach** — for the 5 Georgia-Medicaid clients in CR, pull eligibility + claim status from GAMMIS and flag divergences
