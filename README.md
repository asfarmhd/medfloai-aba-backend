# medfloai-aba-backend

Greenfield Django/DRF backend for the **ABA (Applied Behavior Analysis)** version of MedfloAI.

Mirrors the architecture of [g:/medfloai-Backend](g:/medfloai-Backend) exactly — same tech stack, same response envelope, same scraper pattern — so engineers familiar with the main backend can navigate this project on day one.

## Phase 1 scope

- Multi-tenant foundation: `Organization` → `Clinic` → `ClinicUser` (users scoped to clinics).
- Firebase auth (ID-token in `Authorization: Token <...>`).
- CentralReach **read-only** extraction: clients, insurances, authorization summaries, care team, custom metadata, appointments, billing entries.
- Two-track sync: **scheduled background** (`python manage.py run_scheduler`) + **on-demand refresh** (`POST /api/clinics/<id>/sync/`).
- The read API serves from the local Postgres — **never hits CR** during a browser request.

## Target integrations

- **CentralReach** (implemented Phase 1)
- **Medicaid** (Phase 2/3)
- **Trillium Health Resources** (Phase 2/3)

## Layout

```
medfloai-aba-backend/
├── manage.py                      # stock Django
├── requirements.txt               # Django 4.2 + DRF + Firebase + Playwright + curl_cffi-like (requests)
├── Dockerfile                     # Cloud-Run shaped (Python 3.11-slim + Playwright chromium)
├── docker-compose.yml             # postgres + web + scheduler for local dev
├── pytest.ini
├── .env.example                   # copy to .env and fill
│
├── core/                          # project package — settings, urls, wsgi/asgi
│   ├── settings.py                # PRODUCTION env flag, PostgreSQL, DRF, logging
│   ├── firebase.py                # Admin SDK init from FIREBASE_CREDENTIALS_PATH
│   ├── decorators/
│   │   ├── token_auth.py          # @verify_token() — Authorization: Token <firebase_id_token>
│   │   └── handle_errors.py
│   ├── responses.py               # build_response() + build_error()
│   ├── pagination.py              # paginate() + parse_page_params()
│   └── storage/
│       ├── base.py                # SessionStorageAdapter ABC
│       ├── local_fs.py            # Phase 1 — filesystem
│       └── gcs.py                 # Phase 2 stub
│
├── accounts/                      # trimmed User + Firebase sign-up
│   ├── models.py
│   ├── views.py                   # POST /api/admin/sign-up/
│   └── management/commands/seed_dev_data.py
│
├── clinics/                       # Organization / Clinic / ClinicUser
│   ├── models.py                  # Clinic has sync_schedule_cron, last_synced_at
│   ├── permissions.py             # require_clinic_membership()
│   └── views.py                   # GET /api/clinics/
│
├── centralreach/                  # CR integration
│   ├── models.py                  # 9 models: credential, session, client, insurance, auth, ...
│   ├── serializers.py
│   ├── views/                     # clients, authorizations, sync, sync_jobs
│   ├── urls.py
│   ├── scraper/
│   │   ├── login.py               # Playwright: email → password → app picker
│   │   ├── clients/
│   │   │   ├── crxapi.py          # /crxapi/* — cookie auth
│   │   │   └── legacy_api.py      # /api/?method.name — full header recipe
│   │   └── normalizers/           # raw JSON → model kwargs (pure functions)
│   ├── services/
│   │   ├── credential_vault.py    # Fernet encrypt/decrypt
│   │   ├── session_manager.py     # TTL + adapter glue
│   │   └── sync_orchestrator.py   # the pipeline
│   ├── management/commands/
│   │   ├── sync_centralreach.py   # one-shot: python manage.py sync_centralreach <clinic_id>
│   │   ├── refresh_cr_session.py  # headful Playwright login
│   │   └── run_scheduler.py       # long-running cron-driven loop
│   └── tests/
│
├── discovery/                     # reference material from the scoping phase
│   ├── RECIPE.md                  # the /api/ header recipe (SOURCE OF TRUTH for legacy_api.py)
│   ├── cr_api.py                  # prototype of legacy API replay
│   ├── crxapi_client_360.py       # prototype of per-client endpoints
│   └── output/centralreach/       # real captured payloads (gitignored — may contain PHI)
│
├── FINDINGS.md                    # full discovery write-up
└── GAMMIS_FINDINGS.md             # Georgia Medicaid discovery (Phase 2+)
```

## First-time setup

### 1. Clone + venv + deps

```bash
cd medfloai-aba-backend
python -m venv venv
venv/Scripts/pip install -r requirements.txt
venv/Scripts/python -m playwright install chromium
```

### 2. Provide secrets

```bash
cp .env.example .env
# Edit .env and fill:
#   CR_USERNAME / CR_PASSWORD (CentralReach service account)
#   CR_ENCRYPTION_KEY (generate: see .env.example comment)
#   FIREBASE_CREDENTIALS_PATH (put the JSON in the repo root)
```

Generate a Fernet key:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 3. Start Postgres

Easiest path — Docker Compose (one-liner):

```bash
docker compose up -d postgres
```

This exposes Postgres on **host port 6000** (mapped to the container's internal 5432, to avoid collisions with any other local Postgres instance on 5432).

Or install PostgreSQL 16 natively — change `DB_PORT=5432` in your `.env` and create the DB + user:

```sql
CREATE DATABASE "medfloai-aba";
CREATE USER admin WITH PASSWORD 'admin';
GRANT ALL PRIVILEGES ON DATABASE "medfloai-aba" TO admin;
```

### 4. Migrate + seed + first login

```bash
venv/Scripts/python manage.py migrate
venv/Scripts/python manage.py seed_dev_data
venv/Scripts/python manage.py refresh_cr_session 1    # headful Playwright — logs into CR
venv/Scripts/python manage.py sync_centralreach 1 --limit 5
```

### 5. Run it

```bash
venv/Scripts/python manage.py runserver
# → http://localhost:8000/admin/       (Django admin)
# → http://localhost:8000/api/clinics/  (needs Firebase token)
```

In a second terminal:

```bash
venv/Scripts/python manage.py run_scheduler    # background sync daemon
```

## API surface (Phase 1)

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/admin/sign-up/` | Firebase first-login sync (body: email, uid, first_name, last_name, phone) |
| GET | `/api/clinics/` | List the current user's clinics |
| GET | `/api/clinics/<clinic_id>/clients/?page=&page_size=&search=&status=` | Paginated client list (from local DB) |
| GET | `/api/clinics/<clinic_id>/clients/<client_id>/` | Client detail — inlines insurances, care team, auths, metadata |
| GET | `/api/clinics/<clinic_id>/authorizations/?expiring_in_days=60&payor_name=Trillium` | Auth summaries — the "expiring soon" dashboard |
| POST | `/api/clinics/<clinic_id>/sync/` | The frontend's **Refresh** button. Runs SyncOrchestrator inline (Phase 1). Returns `{sync_job_id}` |
| GET | `/api/sync-jobs/<job_id>/` | Poll for progress / errors |

All responses use the standard envelope:

```json
{ "success": true, "...data": "...", "pagination": { "total": N, "page": 1, "page_size": 25, "total_pages": M } }
```

Auth header: `Authorization: Token <firebase_id_token>` (note: `Token`, not `Bearer` — matches main backend).

## Sync architecture

```
┌─ run_scheduler (cron-based loop) ──┐    ┌─ POST /api/clinics/<id>/sync/ ──┐
│  reads Clinic.sync_schedule_cron   │    │  user pressed "Refresh"          │
│  fires SyncOrchestrator in thread  │    │  runs SyncOrchestrator inline    │
└──────────────────────────────────┬─┘    └─┬────────────────────────────────┘
                                   │        │
                                   ▼        ▼
                           SyncOrchestrator.run(clinic)
                                   │
                                   ├─ SessionManager.get_valid_storage_state()
                                   │    → Playwright re-login if expired/missing
                                   ├─ CrxApiClient  (cookie auth, /crxapi/*)
                                   ├─ LegacyApiClient (full header recipe, /api/?method)
                                   ├─ per-client fan-out (ThreadPoolExecutor)
                                   └─ upsert Postgres  + SyncJob counters/errors
```

The read API only queries Postgres. Each list/detail response includes `last_synced_at` for UI freshness indicators.

## Testing

```bash
venv/Scripts/python -m pytest
```

DB-less tests (normalizers, pagination helpers, response envelope, credential vault) run in under a second. DB-dependent tests — added as features demand them — use `pytest-django`'s `@pytest.mark.django_db` fixture.

## Phase 2+ (explicitly deferred)

- Async / queued sync (Celery / Cloud Tasks — replaces inline POST /sync/)
- GCS session storage (flip `SESSION_STORAGE_BACKEND=gcs`; adapter stub is in `core/storage/gcs.py`)
- Cloud Run deploy YAML
- **Writes to CR** (creating/updating auths from the app)
- Medicaid / Trillium scrapers
- Progress-report AI pipelines
- TOTP MFA, last-activity cleanup, passive-delete
- Rate limiting, API keys, per-endpoint throttling
- Per-user CR credentials (Phase 1 uses per-clinic service account)

See [FINDINGS.md](FINDINGS.md) and [GAMMIS_FINDINGS.md](GAMMIS_FINDINGS.md) for the discovery work that shapes Phase 2/3.
