# ReFind

**Find it again. Give it a new beginning.**

ReFind is a campus marketplace for pre-owned goods. Verified students buy (cash on
delivery), exchange and donate textbooks, electronics, furniture, bicycles, hostel
essentials and more — with in-person handovers on campus. ReFind never collects or
processes money.

## Features

- **Accounts** — campus-email registration (domain from `ALLOWED_CAMPUS_EMAIL_DOMAIN`),
  single-use email verification links (24 h), login with brute-force throttling,
  "keep me signed in", password reset and change, profile with optimised avatar upload,
  public seller profiles. Unverified accounts can browse but cannot list, order or message.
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

Django 6 (templates, MVT) · PostgreSQL (Neon) · Cloudinary · HTMX 2 · Lucide icons ·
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
    tests/           67 tests (auth, listings, orders/concurrency, messaging, admin, seed)
  templates/listings/  pages, partials (HTMX), dashboard/
  static/            css, js, img
```

## Run locally (Windows PowerShell)

```powershell
cd server
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env   # then fill in POSTGRES_URI / CLOUDINARY_URI, keep DEBUG=True
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Without `POSTGRES_URI` (and with `DEBUG=True`) the app falls back to SQLite; without
`CLOUDINARY_URI` uploads go to `server/media/`. Without `EMAIL_HOST`, verification and
password-reset emails are printed to the console.

### Demo data (development only)

```powershell
python manage.py seed_demo_marketplace --yes
python manage.py clear_demo_marketplace --yes
```

Creates 22 fictional demo students (emails on the reserved `demo.refind.test` domain,
password `ReFind-Demo-2026` or `DEMO_PASSWORD`) and 110 listings across all categories,
each with an original, labelled "Demo illustration" generated with Pillow. Every record
is flagged `is_demo` and badged in the UI. The command is idempotent, refuses to run
unless `DEBUG=True` or `ALLOW_DEMO_SEED=True`, and never creates reviews, messages or
orders. `clear_demo_marketplace` deletes only `is_demo` records.

### Importing real listings

```powershell
python manage.py import_listings_csv products.csv --images-dir .\photos --dry-run
```

Columns: `owner_email,title,description,category,condition,listing_type,price,wanted_item_text,image1,image2,image3`.
Owners must already exist; rows are idempotent by (owner, title); images use the same
validation pipeline as web uploads; the command reports imported / skipped / failed rows.

### Tests

```powershell
python manage.py test listings --settings=refind.test_settings
$env:REFIND_TEST_POSTGRES="1"; python manage.py test listings --settings=refind.test_settings --keepdb
```

The first uses in-memory SQLite (concurrency tests skipped); the second runs everything,
including real two-thread race tests, against the configured PostgreSQL server.

## Deployment (Render / Railway)

- Build: `./build.sh` (installs requirements, `collectstatic`, `migrate`)
- Start: `gunicorn refind.wsgi:application --chdir server --bind 0.0.0.0:$PORT --workers 3`
- Health check: `/healthz/`
- `render.yaml` and `Procfile` are included.

Required environment variables: `DEBUG=False`, `SECRET_KEY`, `POSTGRES_URI`
(or legacy `POSTGRESS_URI` / `DATABASE_URL`), `CLOUDINARY_URI`,
`ALLOWED_CAMPUS_EMAIL_DOMAIN`, `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`,
`DEFAULT_FROM_EMAIL`. Optional: `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` (the Render /
Railway hostname is added automatically), `SECURE_HSTS_SECONDS`, `LOG_LEVEL`.
See `server/.env.example`. Never commit `.env`.

Run `python manage.py check --deploy` with production variables before going live.
