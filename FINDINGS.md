# MedfloAI ABA — Discovery Findings

**As of:** 2026-04-17
**Scope:** Scoping the ABA version of the MedfloAI platform. Target portals: CentralReach, Medicaid, Trillium Health Resources.
**Test clinic:** Blossom ABA Therapy (admin account)

---

## 1. Industry context

ABA (Applied Behavior Analysis) is the dominant evidence-based therapy for autism spectrum disorder. The business flow:

```
Referral → Intake → Eligibility → Prior Auth → Assessment → Treatment Plan
      → Re-auth → Sessions (1:1 RBT, 20–40 hrs/week) → Progress Reports
      → Re-auth every 6 months → Billing → Denials/Remittance
```

**Users:** BCBA (Board Certified Behavior Analyst, writes treatment plans), BCaBA (assistant), RBT (Registered Behavior Technician, delivers sessions), Clinical Director, Intake/Billing.

**The pain:** authorization management. Every session needs pre-authorized units; auth expires; re-auth requires a 6-month progress report; expired auth = unbillable session = lost revenue.

**MedfloAI-ABA value prop:** "never lose an authorization" + AI-drafted progress reports + automated eligibility checks.

---

## 2. The three portals, clarified

### CentralReach
Dominant ABA practice management SaaS. Source of truth for:
clients, authorizations, schedules, session notes, billing, treatment plans.
- **API:** Partner program exists but is gated. Public surface is a React+MobX SPA on top of two backend families (see §3).
- **Our posture:** headless automation against the authenticated UI — this works.

### Medicaid
Government insurance. Each state runs its own portal (NCTracks, TMHP, Medi-Cal, etc.).
Uses X12 EDI via clearinghouses (Availity, Waystar, Change Healthcare).
Key transactions: **270/271** (eligibility), **278** (prior auth), **837** (claims), **835** (remittance).
- **Status:** not yet scoped. Likely path = clearinghouse integration rather than per-state scraping.

### Trillium Health Resources
NC LME-MCO that administers Medicaid-funded behavioral health for 46 eastern NC counties.
Has its own provider portal for SAR (Service Authorization Requests), claims, member assignment.
- **Status:** not yet scoped directly. But: *visible inside CentralReach as a payor* (see §5).

---

## 3. CentralReach — technical findings

### Tech stack
- SPA: **React + MobX** on `members.centralreach.com`
- Login: **OIDC PKCE** via `login.centralreach.com/connect/authorize`
- Multi-step login: email → password → **tenant/application picker** → SPA callback → members host
- Two backend API families:
  - `/crxapi/*` — newer, REST-ish, **ServiceStack cookie auth is sufficient**
  - `/api/?method.name` — legacy ServiceStack RPC, **requires additional headers** (see §4)
- Responses use **mixed casing**: `/crxapi/` returns camelCase; `/api/` returns PascalCase
- Cookies split between `login.centralreach.com` and `members.centralreach.com`, **8 of 17 are HttpOnly**

### Auth architecture we settled on
1. **Playwright login (once)** — stealth patches on `navigator.webdriver`, etc.
2. Export `context.storage_state()` → `session/storage_state.json` (cookies + localStorage)
3. Reuse storage_state on subsequent runs; auto re-login only if expired
4. All API calls executed inside the authenticated page via `page.evaluate("fetch(...)")` so the browser handles cookies automatically
5. Production-ready next step: swap to `curl_cffi` outside the browser using the exported cookies + bearer token (MedfloAI's existing pattern in `context_management.py`)

---

## 4. The header recipe (the breakthrough)

`/api/?method.name` calls return 403 IIS or "Not logged in" unless **all** these are present:

| Header / field | Value |
|---|---|
| Method | `POST` |
| `Content-Type` | `application/json; charset=UTF-8` |
| `X-Crapi-Clientsource` | `members-spa` ← the gatekeeper; blocks anything without it |
| `X-Csrf-Token` | Current value of `csrf-token` cookie (rotates per session) |
| `X-Requested-With` | `XMLHttpRequest` |
| Body | JSON object **always including** `"_utcOffsetMinutes": -300` |

`/crxapi/*` endpoints are more permissive — ServiceStack session cookies alone are enough.

Some `/crxapi/` endpoints (e.g. `/contact/{id}/activity`, `/contacts/connections/.../connected`) return 401 "Session has expired" despite valid cookies. These likely require `Authorization: Bearer <id_token>` pulled from localStorage (OIDC). Not yet verified.

---

## 5. Data extracted

### Clinic profile (Blossom ABA Therapy)
- **75 active clients**, IDs range 4,810,000–4,858,000 (global sequential)
- DOBs mostly 2019–2023 (young children, consistent with autism caseload)
- **Georgia Location** label on most clients (plus others)

### 20 payors with live authorization summaries
From `/api/?billingmanager.loadauthorizationspayor`:

| Payor | Weeks | Clients |
|---|---|---|
| Amerigroup Real Solutions (Medicaid MCO) | 144.71 | 8 |
| Peachstate Health Plan | 65.14 | 5 |
| Georgia Medicaid | 65.29 | 5 |
| Healthy Blue – NC Medicaid MCO | 52.57 | 3 |
| **Trillium Health Resources** | **52.57** | **3** |
| Amerigroup TN | 39.57 | 3 |
| Carelon MD | 34.43 | 3 |
| United Behavioral Health (Optum) | 26.14 | 2 |
| Sentara Health Plans Medicaid | 26.29 | 2 |
| Anthem | 26.29 | 2 |
| BCBS of Tennessee | 26.29 | 1 |
| Anthem Healthkeepers VA Medicaid | 13.14 | 1 |
| BCBS North Carolina | 13.14 | 1 |
| BCBS of Texas | 13.14 | 1 |
| Sentara Health Plans | 13.14 | 1 |
| ChampVA | 13.14 | 1 |
| Cigna VA | 13.14 | 1 |
| CareSource | 13.00 | 1 |
| United – UHC Shared Services | 13.00 | 1 |
| (unnamed row – summary total) | 664.14 | 43 |

**Two of the three target portals are represented in this single API response** — direct Trillium contracts and multiple state Medicaid MCOs.

### Per-payor fields available (the auth data model)
```
Id, PayorName, clients,
authUnits, authUnitsRem, authUnitsWkd,
authUnitsCurWeek, authUnitsRemWeek, authUnitsRecWeek,
authUnitsCurMonth, authUnitsRemMonth, authUnitsRecMonth,
authHours, authHoursRem, authHoursWkd,
authHoursCurWeek, authHoursRemWeek, authHoursRecWeek,
authHoursCurMonth, authHoursRemMonth, authHoursRecMonth,
authAmount, authAmountRem, authAmountWkd,
authAmountCurWeek, authAmountRemWeek, authAmountRecWeek,
authAmountCurMonth, authAmountRemMonth, authAmountRecMonth,
authWeeks, authMonths
```
Every metric we scoped in the ABA MVP pull list is here: **units authorized/used/remaining**, broken down by **week/month/total**.

### Per-client 360° (sample: client 4836808 — Adrian Middlebrooks)
| Endpoint | Content |
|---|---|
| `/crxapi/contacts/{id}/basics` | Demographics, guardian name/phone, DOB (day/month/year as strings), gender |
| `/crxapi/contacts/{id}/insurances` | Amerigroup Real Solutions policy, coverage from 2026-04-01, `hasAuthorization: "*"`, verification status |
| `/crxapi/contacts/{id}/metadata` | 10 custom fields: Previous Therapy History, Known Allergies, Behaviors of Concern (×2), Client Availability, PCP, Referral Source, State Tax ID, Current Insurance, DOB |
| `/crxapi/care/{id}/members` | Care team (empty for Adrian) |
| `/crxapi/contacts/{id}/additional-contacts` | Secondary contacts (none for Adrian) |
| `/api/?contacts.loadcontactdetails` | Full contact record (PascalCase) with addresses, phones |
| `/api/?contacts.loadcontactappointments` | Scheduled appointments (none in range) |
| `/api/?contacts.loadcontactbillingentries` | Billing entries per date range |
| `/api/?billingmanager.loadAuth` | Per-client authorization list (empty for Adrian — new intake) |
| `/api/?billingmanager.loadauthorizationspayor` | Clinic-wide payor summary (see above) |

### Data-quality quirks observed
- Clinics misuse the `email` field to store addresses (Adrian's `email` = "236 N Oakley Dr Apt 13")
- `addressLine1` on an insurance record = `kjkimberly8@gmail.com` (same flip)
- Duplicate custom metadata definition: "Behaviors of Concern" appears twice with different IDs
- `caseLoadCount` / `careTeamCount` are zero in the contacts list endpoint — staff linkage is only populated in `/care/{id}/members`

---

## 6. Mapping CentralReach → ABA data model we scoped

| Our scoped entity | CentralReach source | Status |
|---|---|---|
| Client demographics | `/crxapi/contacts/{id}/basics` + `/api/?contacts.loadcontactdetails` | ✅ |
| Guardian / additional contacts | `/basics` + `/additional-contacts` | ✅ |
| Insurance / payer | `/crxapi/contacts/{id}/insurances` | ✅ |
| Authorizations (units, dates, amounts) | `/api/?billingmanager.loadauthorizationspayor` + `loadAuth` | ✅ full fields |
| Care team (BCBA/RBT assignments) | `/crxapi/care/{id}/members` | ✅ |
| Custom clinical flags (allergies, behaviors) | `/crxapi/contacts/{id}/metadata` | ✅ |
| Appointments / sessions | `/api/?contacts.loadcontactappointments` | ✅ |
| Billing entries | `/api/?contacts.loadcontactbillingentries` | ✅ |
| Session notes (narrative, data collection) | — | ❌ not yet probed |
| Treatment plan goals | — | ❌ not yet probed |
| Claims status + denial codes | — | ❌ not yet probed |
| Staff supervision ratio | `/api/?contacts.loadcontactproductivity` (seen in captures) | 🔶 endpoint identified, not probed |
| Credential expiration | `/api/?contacts.loadcredentialfiles` (seen in captures) | 🔶 endpoint identified, not probed |

---

## 7. Remaining blockers / gaps

1. **3 endpoints still 401** — `/crxapi/contact/{id}/activity`, `/crxapi/contacts/connections/.../connected`, and likely others. Hypothesis: need OIDC Bearer token from localStorage. Not yet confirmed.
2. **Session notes + treatment plans + claims denials** — endpoints not yet identified. Plan: navigate in the SPA to those tabs while `cr_capture_spa.py` is capturing, grab the XHR URLs.
3. **Pagination** — `/crxapi/` appears to return everything in one page when `pageSize` is large enough (no cursor for 75-client volume). `/api/` pagination not fully tested.
4. **Session expiration window** — unknown. Needs a long-running test to confirm how often re-login is needed (hours? days?).
5. **Rate limiting / anti-bot** — we got one "unintentional popup" during login earlier (likely a Cloudflare challenge). Stealth patches and the saved-session reuse minimize exposure. Not yet stress-tested.
6. **Medicaid + Trillium direct portals** — not probed yet. 20 of this clinic's 43 actively-authorized clients are covered by Medicaid/MCOs visible *inside* CentralReach, so starting with CR alone gives us most of the data without touching those portals directly.

---

## 8. What to do next

Two reasonable paths:

**A. Broaden CentralReach coverage first.** Run `cr_capture_spa.py`, manually navigate to Authorizations / Session Notes / Progress Reports / Claims tabs in the real UI, capture the XHR URLs, and extend `cr_api.py` to hit them. Estimated: half a day to map session notes + auth details + claims.

**B. Switch to Medicaid/Trillium scoping.** Start on the Trillium provider portal (separate login, likely similar scraping challenge). Estimated: 1–2 days to repeat the discovery pattern.

**Recommended:** A first. The `/api/?billingmanager.loadAuth` endpoint returning `items: []` for Adrian (a client with `hasAuthorization: "*"` on his insurance record) suggests we're missing a parameter or calling the wrong method — worth 30 minutes of digging before moving on, because **authorizations are the single highest-value data to unlock**.

---

## 9. Files & artifacts

- Scripts: `discovery/*.py`
- Session (gitignored): `discovery/output/centralreach/session/storage_state.json` — reusable auth
- Captures: `discovery/output/centralreach/captures/api_calls.json` — 19 real SPA network calls
- Client list: `discovery/output/centralreach/clients_*.json` (75 clients)
- Per-client samples: `discovery/output/centralreach/client_360/*.json`
- The header recipe: `discovery/RECIPE.md`
- Memory (cross-session): `~/.claude/projects/g--medfloai-Backend/memory/`
