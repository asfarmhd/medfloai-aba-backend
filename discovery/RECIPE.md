# CentralReach API — Working Recipe

## Authentication

**One-time (per session refresh):** Playwright login → email → password → app picker.
Saved as `discovery/output/centralreach/session/storage_state.json` (includes HttpOnly cookies + localStorage).

**Reuse:** Load via `browser.new_context(storage_state=...)` — no re-login until session expires.

## Two API families, different rules

### Modern: `/crxapi/...`
- Cookie auth alone is enough (ServiceStack session cookies)
- JSON body, straightforward REST
- Used for: contacts list, basics, care team, insurances, metadata, additional contacts

### Legacy: `/api/?method.name`
- **Requires these headers** (missing any → 403 IIS block or "Not logged in"):
  - `Content-Type: application/json; charset=UTF-8`
  - `X-Crapi-Clientsource: members-spa`  ← **the gatekeeper**
  - `X-Csrf-Token: <csrf-token cookie value>`
  - `X-Requested-With: XMLHttpRequest`
- POST only
- Body must include `"_utcOffsetMinutes": -300` (or client's real offset)
- Responses use PascalCase field names (`Id`, `FirstName`, `PayorName`) — unlike /crxapi/ which uses camelCase

## Verified working endpoints (client 4836808)

| Endpoint | Body | Returns |
|---|---|---|
| `/crxapi/internal/contacts/query` | `{filter:"clients",page:1,pageSize:200}` | 75 clients |
| `/crxapi/contacts/{id}/basics` | — | Demographics + guardian |
| `/crxapi/contacts/{id}/insurances` | — | Policy, payer, coverage, auth-exists flag |
| `/crxapi/contacts/{id}/metadata` | — | Custom fields (allergies, behaviors, PCP, etc.) |
| `/crxapi/care/{id}/members` | — | Assigned BCBA/RBTs |
| `/crxapi/contacts/{id}/additional-contacts` | — | Secondary contacts |
| `/api/?billingmanager.loadAuth` | `{contactId:ID,_utcOffsetMinutes:-300}` | Per-client authorization records |
| `/api/?billingmanager.loadauthorizationspayor` | `{contactId:ID,_utcOffsetMinutes:-300}` | **20 payors with auth summaries (units, hours, amounts, weeks, months)** |
| `/api/?contacts.loadcontactdetails` | `{id:ID,_utcOffsetMinutes:-300}` | Full contact detail incl. addresses, metadata |
| `/api/?contacts.loadcontactappointments` | `{contactId:ID, viewType:"overview", startDate, endDate, page, pageSize, _utcOffsetMinutes}` | Sessions/appointments |
| `/api/?contacts.loadcontactbillingentries` | same shape | Billing entries |

## The 401 cousins (still need Bearer token)

Some `/crxapi/` endpoints return "Session has expired" despite valid cookies:
- `/crxapi/contact/{id}/activity`
- `/crxapi/contacts/connections/clients/single-client-owner/{id}/connected`

These likely require `Authorization: Bearer <id_token>` from the OIDC flow. The token lives in `localStorage` on the members.centralreach.com origin and is captured in our storage_state.json.
