# Kisii University Library Management System API — Django Backend (COMP 330)

Complete, contract-driven Django + Django REST Framework backend implementing all **nine backend functional architectures** defined in the COMP 330 Semester Project specification.

## Nine Functional Architectures Coverage

| # | Functional Architecture | Django App / Module | Key Capabilities |
|---|-------------------------|---------------------|------------------|
| 1 | **Contract-Driven API Gateway & Request/Response** | `apps/common`, `library_backend/` | DRF project setup, `drf-spectacular` OpenAPI 3.0 schema (`/api/schema/`, `/api/docs/`, `/api/redoc/`), standardized error envelope (`error.{code,message,details,status_code,request_id,timestamp}`), `StandardPageNumberPagination`, `X-Request-ID` middleware |
| 2 | **Authentication & Authorization** | `apps/accounts` | Custom UUID RBAC `User` (`admin`, `librarian`, `member`, `service`), `djangorestframework-simplejwt` with token rotation & blacklisting, RFC 6749 OAuth 2.0 token endpoint (`password`, `client_credentials`, `refresh_token`), scoped hashed `APIKey` (`X-API-Key`), custom DRF RBAC permissions |
| 3 | **Core Library Domain** | `apps/catalog`, `apps/members`, `apps/circulation` | Full CRUD & domain rules for Categories, Authors, Books, Members (lifecycle/eligibility), Loans (borrow/return/renew), Reservations (FIFO waitlist queue promotion & expiry), and Fines (overdue calculation, partial/full payment, waiver) |
| 4 | **Database Integration & Persistence** | All domain apps | Django ORM models with UUID PKs, composite indexes, `CheckConstraint` invariants, `transaction.atomic()` + `select_for_update()` concurrency locks, strict DRF DTO serializers, incremental migrations |
| 5 | **Payments Integration (M-Pesa)** | `apps/payments` | Safaricom Daraja STK Push (`mock`/`sandbox`/`production`), Kenyan MSISDN normalization (`2547XXXXXXXX`), idempotent asynchronous webhook callback reconciliation with `Fine`, STK status query |
| 6 | **External & Mocked Integrations** | `apps/integrations` | Configurable mocked/HTTP student registry verification (`/api/v1/external/students/{regNo}/verify` & root alias `/external/students/{regNo}/verify` supporting slash-containing Kisii regNos like `IN13/00226/24`), external ISBN metadata lookup (OpenLibrary + Google Books + local cache + mock fallback) & one-step catalog import |
| 7 | **AI Features** | `apps/ai_features` | `/api/v1/ai/*` endpoints: hybrid collaborative+content personalized recommendations, natural-language semantic search with constraint parsing, borrowing demand forecasting & restock recommendations, Dewey auto-categorization, and persistent library chatbot |
| 8 | **Notifications** | `apps/notifications` | Email (`django.core.mail`), configurable SMS gateway (`mock`, Africa's Talking, webhook), in-app notifications, delivery status audit log, read state, retry engine, and domain templates (due reminders, overdue alerts, pickup notices, payment receipts) |
| 9 | **Background Jobs, Observability & Deployment** | `apps/jobs`, `library_backend/celery.py`, `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml` | Celery + Celery Beat scheduled tasks, cron-friendly `run_scheduled_jobs` CLI, idempotent `seed_library` command, structured JSON logging, `/api/v1/ops/metrics/` & `/api/v1/ops/jobs/trigger/`, Docker & GitHub Actions CI |

## Quick Start (Local Development)

```bash
# 1. Install dependencies
python -m pip install -r requirements.txt

# 2. Configure environment (optional — SQLite & mock integrations work out of the box)
cp .env.example .env

# 3. Apply database migrations
python manage.py migrate

# 4. Seed sample Kisii University data (optional)
python manage.py seed_library

# 5. Run the development server
python manage.py runserver
```

Interactive documentation is available once running:
- Swagger UI: `http://127.0.0.1:8000/api/docs/`
- ReDoc: `http://127.0.0.1:8000/api/redoc/`
- OpenAPI 3.0 Schema: `http://127.0.0.1:8000/api/schema/`

## Running Tests & Contract Verification

```bash
# System checks & migration consistency
python manage.py check
python manage.py makemigrations --check --dry-run

# Export & validate OpenAPI 3.0 schema
python manage.py spectacular --file openapi.yaml --validate

# Run full test suite across all 9 architectures
python manage.py test --verbosity=2
```

## MySQL & MySQL Workbench Setup

`mysqlclient` is configured in [library_backend/settings.py](library_backend/settings.py).

1. Open **MySQL Workbench**, connect to your MySQL Server (`127.0.0.1:3306`), open `sql/01_create_database.sql`, and execute it to create `kisii_library_db`.
2. Edit `.env` in the project root with your MySQL Workbench username and password (`DB_ENGINE=mysql`, `MYSQL_DATABASE=kisii_library_db`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_HOST`, `MYSQL_PORT`).
3. Verify the connection and apply Django migrations:
   ```powershell
   python manage.py test_db_connection
   python manage.py migrate
   python manage.py seed_library
   ```
4. For the full standalone SQL DDL / EER diagram script (all 19 domain tables across the 9 architectures), open `sql/mysql_schema.sql` in MySQL Workbench.

## Docker Deployment

```bash
docker compose up --build
```
Starts PostgreSQL 16, Redis 7, Gunicorn web API (`:8000`), Celery worker, and Celery Beat scheduler.
