# ReFind

**Find it again. Give it a new beginning.**

ReFind is a campus marketplace for pre-owned goods. Students can sell for cash on
delivery, exchange, or donate textbooks, electronics, furniture, bicycles, hostel
essentials, and more, with in-person handovers on campus. ReFind never collects or
processes payments.

## Features

- **Accounts** — registration with an optional email-domain allow-list
  (`ALLOWED_CAMPUS_EMAIL_DOMAIN`), single-use email verification links (24 h) when
  verification is enabled, login with brute-force throttling, "keep me signed in",
  password reset and change, profile with optimised avatar upload, and public seller
  profiles. When verification is enabled, unverified accounts can browse but cannot
  list, order, or message.
- **Listings** — Sell / Exchange / Donate, 10 categories, 4 conditions, up to 3 photos
  (validated by decoding pixels, ≤ 5 MB, JPG/PNG/WebP, resized to 1600 px WebP,
  content-hashed to avoid duplicate uploads), optional document, edit/delete,
  deactivate/reactivate, owner-only access enforced in views.
- **Marketplace** — database-backed home sections (Recently Added, Recommended,
  Study, Electronics, Furniture & Hostel, Bicycles & Sports, Exchange Corner, Free,
  Affordable, Recently Viewed), category pages, PostgreSQL full-text search with
  substring fallback, filters (category, type, condition, price, availability),
  sorting, pagination — all via HTMX partials with pushed URLs.
- **Cash-on-delivery orders** — Buy Now → review → choose COD → confirm. Lifecycle:
  Pending Confirmation → Confirmed (listing reserved, competing orders auto-rejected)
  → Ready for Handover → Cash received (seller confirms) → Completed. Payment stays
  *Pending* until the seller marks cash received; an order cannot be completed before
  that. My Purchases / My Sales dashboards, order detail with live status (HTMX polling).
- **Exchange & donation requests** — offer one of your listings and/or describe the
  offer; donation requests with an optional message.
- **Concurrency safety** — every state change runs in `transaction.atomic()` with
  `select_for_update()`; a partial unique index guarantees one active order per listing.
  Real two-thread tests verify it on PostgreSQL.
- **Wishlist** (HTMX, persistent, duplicate-proof), **messaging** (listing threads,
  unread counts, read receipts, 5 s / 15 s HTMX polling — not WebSockets),
  **reviews** (only after completion, one per transaction, buyer only),
  **reports** (reason categories, one open report per student per listing).
- **Admin dashboard** (`/dashboard/`) — live stats, report management, listing
  moderation (remove / restore / feature), user management (verify / suspend /
  reactivate), request monitoring, append-only moderation log.
- **Ops** — `/healthz/` probe, WhiteNoise static files, Gunicorn, structured logging,
  production security settings, custom 400/403/404/500 pages.

## Tech stack

Django (>=5.2,<7.0; templates, MVT) · PostgreSQL · Cloudinary · HTMX 2 · Lucide icons ·
hand-written CSS design system (`static/css/site.css`, `marketplace.css`) ·
Gunicorn + WhiteNoise. No Bootstrap, no SPA framework, no separate REST API.

## Project layout

```
server/
  refind/            settings, test_settings, urls
  listings/
    models.py        User, Listing, Request (orders), Message, Report, ModerationAction
    services.py      transactional order/request lifecycle
    images.py        validation, optimisation, Cloudinary delivery URLs
    storage.py       Cloudinary storage backend
    views/           marketplace, auth, listings, orders, messaging, dashboard
    management/commands/
      seed_demo_marketplace.py   clear_demo_marketplace.py   import_listings_csv.py
    tests/           auth, listings, orders/concurrency, messaging, admin, and seed tests
  templates/listings/  pages, partials (HTMX), dashboard/
  static/            css, js, img
```

## Run locally (Windows PowerShell)

```powershell
cd server
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env   # edit local settings as needed; keep DEBUG=True
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

With `DEBUG=True`, the app uses SQLite if no PostgreSQL URI is configured. To force
SQLite even when a PostgreSQL URI is present, set
`$env:REFIND_USE_POSTGRES = "0"` before running the commands. Without `CLOUDINARY_URI`,
uploads are stored locally under `server/media/`; use Cloudinary or another persistent
media store for production. Without `EMAIL_HOST`, emails are printed to the console
and email verification is disabled by default. Never use the example `SECRET_KEY` in
production.

### Demo data (development only)

```powershell
python manage.py seed_demo_marketplace --yes
python manage.py clear_demo_marketplace --yes
```

Creates 22 fictional demo students (emails on the reserved `demo.refind.test` domain)
and 110 listings across all categories. Matching entries in `server/listings/demo_photos.json`
use credited Unsplash photos; other listings use generated illustrations. Pass
`--illustrations` to use generated artwork for every listing, or set `DEMO_PASSWORD`
to choose a password for the demo accounts. Every record is flagged `is_demo` and
badged in the UI. The command is idempotent, refuses to run unless `DEBUG=True` or
`ALLOW_DEMO_SEED=True`, and never creates reviews, messages, or orders.
`clear_demo_marketplace` deletes only `is_demo` records.

### Importing real listings

```powershell
python manage.py import_listings_csv products.csv --images-dir .\photos --dry-run
```

Columns: `owner_email,title,description,category,condition,listing_type,price,wanted_item_text,image1,image2,image3`.
Owners must already exist; rows are idempotent by (owner, title); images use the same
validation pipeline as web uploads; the command reports imported / skipped / failed rows.

### Tests

```powershell
$env:REFIND_TEST_POSTGRES = "0"
python manage.py test listings --settings=refind.test_settings
```

This uses in-memory SQLite; PostgreSQL-only concurrency tests are skipped. To run those
tests against PostgreSQL, point `POSTGRES_URI` at a dedicated test database, then run:

```powershell
$env:REFIND_TEST_POSTGRES = "1"
python manage.py test listings --settings=refind.test_settings
```

The PostgreSQL test runner creates and tears down its test database. Never point it at
a production database.

## Deployment (Render / Railway)

- Build: `./build.sh` (installs requirements, `collectstatic`, `migrate`)
- Start: `gunicorn refind.wsgi:application --chdir server --bind 0.0.0.0:$PORT --workers 3`
- Health check: `/healthz/`
- `render.yaml` and `Procfile` are included.

Set `DEBUG=False`, `SECRET_KEY`, and `POSTGRES_URI` (or `DATABASE_URL`) in the hosting
dashboard. The legacy spelling `POSTGRESS_URI` is also accepted, but `POSTGRES_URI` is
preferred. Configure `CLOUDINARY_URI` to persist uploaded files across deployments.
Without it, media uses local storage and may not survive redeployments. Configure
`EMAIL_HOST`, `EMAIL_HOST_USER`,
`EMAIL_HOST_PASSWORD`, and `DEFAULT_FROM_EMAIL` to deliver verification and password
reset messages. Set `ALLOWED_CAMPUS_EMAIL_DOMAIN` if registration should be restricted
to specific campus domains; an empty value allows any email domain. `ALLOWED_HOSTS`
and `CSRF_TRUSTED_ORIGINS` are populated with the Render/Railway hostname when those
platform variables are available. See `server/.env.example` for all supported
settings. Never commit `.env` or put secrets in source control.

Run `python manage.py check --deploy` with production variables before going live.
