# ReFind — Full Project Documentation

**Tagline:** *Find it again. Give it a new beginning.*

ReFind is a campus marketplace web application where students can **buy (using Cash on Delivery)**, **exchange**, or **donate** second-hand items such as textbooks, electronics, furniture, bicycles, and hostel essentials. Everything happens inside the campus community with **in-person handovers** — ReFind never collects or processes online money.

This document explains **every single part of the project in very simple language**. For every feature, you will see:
- **What** it is
- **How** it works step-by-step
- **Why** it was built that way

---

## Table of Contents

1. [How the Whole Project Works (Big Picture)](#1-how-the-whole-project-works-big-picture)
2. [Tech Stack & Project Folder Structure](#2-tech-stack--project-folder-structure)
3. [Database Models (What Data ReFind Stores)](#3-database-models-what-data-refind-stores)
4. [SEPARATE DEEP DIVE: Login, Registration & Account System](#4-separate-deep-dive-login-registration--account-system)
5. [SEPARATE DEEP DIVE: Listing a Product (Create, Photos, Edit, Pause, Delete)](#5-separate-deep-dive-listing-a-product-create-photos-edit-pause-delete)
6. [Marketplace Home, Search, Filters & Categories](#6-marketplace-home-search-filters--categories)
7. [Wishlist (Save for Later)](#7-wishlist-save-for-later)
8. [Cash-on-Delivery (COD) Orders](#8-cash-on-delivery-cod-orders)
9. [Exchange & Donation Requests](#9-exchange--donation-requests)
10. [Orders & Requests Dashboard + Live Status](#10-orders--requests-dashboard--live-status)
11. [Seller Ratings & Reviews](#11-seller-ratings--reviews)
12. [Messaging System (Inbox & Chat Threads)](#12-messaging-system-inbox--chat-threads)
13. [User Profiles & Public Seller Profiles](#13-user-profiles--public-seller-profiles)
14. [Reporting Problematic Listings](#14-reporting-problematic-listings)
15. [Admin & Moderation Dashboard](#15-admin--moderation-dashboard)
16. [Frontend Design, Theme, HTMX & Scripts](#16-frontend-design-theme-htmx--scripts)
17. [Media Storage, Image Optimization & Auto-Cleanup](#17-media-storage-image-optimization--auto-cleanup)
18. [Developer Tools, Demo Data, CSV Import & Testing](#18-developer-tools-demo-data-csv-import--testing)
19. [Deployment, Environment Settings & Security](#19-deployment-environment-settings--security)
20. [Complete URL Route Map](#20-complete-url-route-map)

---

## 1. How the Whole Project Works (Big Picture)

### What It Is
ReFind is a server-rendered **Django MVT (Model–View–Template)** web application. That means the Python server builds the HTML pages and sends them directly to the browser. There is no separate React/Vue app and no separate REST API server.

### How a User's Action Works from Start to Finish
Whenever a student clicks a button, searches, or submits a form on ReFind, the request travels through the same clean pipeline:

```mermaid
flowchart LR
    A["Student Browser<br>(HTML + CSS + HTMX + app.js)"] -->|"1. HTTP Request"| B["URL Router<br>(refind/urls.py → listings/urls.py)"]
    B -->|"2. Checks login / verification / admin"| C["Decorators<br>(decorators.py)"]
    C -->|"3. Runs page logic"| D["View Functions<br>(listings/views/*.py)"]
    D -->|"4. Validates input"| E["Forms<br>(listings/forms.py)"]
    D -->|"5. Runs safe transaction rules"| F["Services<br>(listings/services.py)"]
    E & F -->|"6. Reads / Writes"| G["Models & Database<br>(listings/models.py → PostgreSQL / SQLite)"]
    D -->|"7. Fills HTML with data"| H["Templates<br>(templates/listings/*.html)"]
    H -->|"8. Full page OR small HTMX HTML snippet"| A
```

1. **Browser sends a request:** For example, visiting `/`, submitting `/auth/`, or clicking a heart button.
2. **URL Router finds the right function:** `server/refind/urls.py` hands most paths to `server/listings/urls.py`, which maps each URL to a Python view function.
3. **Security & permission checks run first:** Decorators in `server/listings/decorators.py` verify whether the user must be logged in (`@login_required`), email-verified (`@campus_verified_required`), or a moderator (`@moderator_required`).
4. **View handles the logic:** Views in `server/listings/views/` use **Forms** (`forms.py`) to check user input, and **Services** (`services.py`) when changing order/request states safely.
5. **Database saves or fetches data:** Models in `server/listings/models.py` talk to **PostgreSQL** (in production) or **SQLite** (during local development).
6. **Images & files are handled safely:** Uploaded images are decoded, checked, resized to WebP by `images.py`, and saved either to **Cloudinary** (in production) or `server/media/` (locally).
7. **Response goes back to the browser:** Either a full HTML page (`base.html` → `main_layout.html` → page template) is returned, or — for **HTMX** actions like filtering, wishlisting, or chat polling — only a tiny HTML snippet (`partials/*.html`) is returned and swapped smoothly into the page without a full reload.

### Why It Is Built This Way
- **Simple & fast:** No complex frontend build tools or separate API servers to maintain.
- **Works even with slow internet or no JS:** Every major form and link works as standard HTML, while HTMX makes filtering, messaging, and wishlisting feel instant.
- **Safe by default:** Permissions, price rules, and double-booking prevention are enforced on the backend and in the database — never just hidden in HTML.

---

## 2. Tech Stack & Project Folder Structure

### What Tools Are Used (and Why)
| Tool / Library | What It Does | Why ReFind Uses It |
|---|---|---|
| **Django (5.2 – <7.0)** | Main Python backend framework | Handles routing, login sessions, forms, database ORM, CSRF protection, and HTML rendering out of the box. |
| **PostgreSQL (`psycopg`)** | Main production database | Supports strong row-level locking (`select_for_update`), partial unique indexes, and built-in full-text search. |
| **SQLite** | Local development database | Zero setup required when developing locally (`DEBUG=True`). |
| **HTMX 2.0.4** | Lightweight HTML-over-HTTP library | Lets search filters, pagination, wishlist hearts, order status, and chat threads update smoothly without writing heavy JavaScript. |
| **Lucide Icons (0.468.0)** | Clean SVG icon set | Gives crisp, uniform icons across buttons, navigation, and categories. |
| **Pillow** | Python image library | Reads actual image pixels to block fake files, strips private EXIF metadata, resizes photos, and converts them to WebP. |
| **Cloudinary** | Cloud media storage & CDN | Saves uploaded photos/documents permanently (since cloud hosts like Render wipe local disks on redeploy) and delivers resized images fast. |
| **WhiteNoise** | Static file server | Serves CSS, JS, and SVGs directly from Django in production with caching and compression. |
| **Gunicorn** | Production Python web server | Runs multiple worker processes (3 workers by default) in production. |

### Project Folder Map
```text
d:\ReFind\
├── build.sh                     # Build script for Render/Railway (installs deps, collectstatic, migrate)
├── Procfile                     # Tells hosting platforms how to start Gunicorn & run migrations
├── render.yaml                  # Render infrastructure blueprint
├── README.md                    # Quick setup and overview
└── server/
    ├── manage.py                # Django CLI entry point
    ├── requirements.txt         # Python dependencies
    ├── .env.example             # Template of environment variables
    ├── refind/
    │   ├── settings.py          # All project settings (DB, Cloudinary, Email, Security, Auth)
    │   ├── test_settings.py     # Fast, safe settings for running tests (in-memory SQLite + local media)
    │   ├── urls.py              # Root URLs (admin, listings, password reset, custom error handlers)
    │   ├── wsgi.py / asgi.py    # Web server entry points
    ├── listings/                # Main application containing all ReFind features
    │   ├── models.py            # Database tables: User, Listing, Request, Message, Report, ModerationAction
    │   ├── forms.py             # Input validation for auth, listings, checkout, requests, profile, chat, reports
    │   ├── services.py          # Transactional state machine for COD orders, exchanges, donations & reviews
    │   ├── decorators.py        # @campus_verified_required and @moderator_required guards
    │   ├── tokens.py            # Single-use email verification token generator
    │   ├── context_processors.py# Injects unread messages, pending requests & wishlist counts into every page
    │   ├── images.py            # Validates, resizes, deduplicates & generates URLs for images
    │   ├── storage.py           # Custom CloudinaryMediaStorage backend
    │   ├── signals.py           # Automatically deletes unused/replaced photos & documents after commit
    │   ├── admin.py             # Django built-in /admin/ configuration
    │   ├── urls.py              # App URL routes
    │   ├── templatetags/        # Custom template filters (img, category_icon, stars, query_with)
    │   ├── views/               # Organized view modules:
    │   │   ├── auth.py          #   Register, verify email, login, logout, profile, password change
    │   │   ├── marketplace.py   #   Home page, sections, search, filters, categories, seller profile
    │   │   ├── listings.py      #   Create/edit/delete/toggle status, detail, my listings, wishlist, report
    │   │   ├── orders.py        #   COD checkout, exchange/donation requests, order actions, reviews
    │   │   ├── messaging.py     #   Inbox, threads, send message, HTMX polling endpoints
    │   │   └── dashboard.py     #   Moderator dashboard, actions, /healthz/ probe
    │   ├── management/commands/ # CLI commands: seed_demo_marketplace, clear_demo_marketplace, import_listings_csv
    │   └── tests/               # Automated tests: auth, listings, orders/concurrency, messaging/admin
    ├── templates/listings/      # HTML templates (pages, components/, partials/, dashboard/, emails/, errors/)
    └── static/                  # CSS (site.css, marketplace.css, etc.), JS (app.js, etc.), SVG icons
```

---

## 3. Database Models (What Data ReFind Stores)

All database tables live in `server/listings/models.py`.

### 1. `User` (Custom User Model)
- **What:** Stores every registered student and administrator (`AUTH_USER_MODEL = 'listings.User'`).
- **How:** Extends Django's `AbstractUser` with:
  - `email` (unique), `full_name`, `phone`, `hostel`, `bio`
  - `campus_verified` (boolean) and `email_verified_at` (timestamp)
  - `role` (`student` or `admin`)
  - `avatar` (profile picture) and `avatar_initials` (auto-generated 1–2 letter fallback like `"HS"`)
  - `is_demo` (marks seeded development accounts)
  - Helper properties:
    - `is_moderator`: `True` if `is_staff`, `is_superuser`, or `role == 'admin'`.
    - `can_transact`: `True` if `is_active` AND (either email verification is disabled in settings, or `campus_verified` is `True`, or user is a moderator).
- **Why:** ReFind needs campus-specific fields (hostel, verification status, avatar initials) and a clean way to control who can transact (`can_transact`) vs who can moderate (`is_moderator`).

### 2. `Listing`
- **What:** Represents any product posted on ReFind.
- **How:** Stores:
  - `owner` (link to `User`), `title`, `description`
  - `category` (10 fixed choices), `condition` (4 choices), `listing_type` (`sell`, `exchange`, `donate`)
  - `price` (decimal, required for `sell`, `0` for `donate`, `None` for `exchange`), `wanted_item_text` (required for `exchange`)
  - `status`: `available`, `reserved`, `sold`, `exchanged`, `donated`, `inactive`
  - Media: `image`, `image2`, `image3`, `document` (optional PDF/DOC/DOCX), plus optional stock photo fields (`remote_image_url`, `image_provider`, `image_credit`, `image_source_url`, `remote_download_tracked`) for seeded demo items
  - `saved_by`: Many-to-Many link to `User` for wishlists
  - `is_featured` (shown in "Recommended Finds"), `is_removed` (hidden by moderator), `is_demo`
  - **Database rules:** Constraints prevent negative prices (`listing_price_non_negative`) and ensure `sell` listings always have a price (`sell_listings_require_price`). Indexes speed up filtering by status, category, type, price, and owner.
- **Why:** One unified table supports selling, swapping, and donating while letting the database itself enforce valid prices and fast browsing.

### 3. `Request` (Orders, Exchange Proposals & Donation Requests)
- **What:** Represents every transaction request on a listing — whether it is a Cash-on-Delivery order, an exchange offer, or a donation request.
- **How:** Stores:
  - `listing`, `requester`, `offered_listing` (optional item offered in an exchange), `message`
  - `status`: `pending`, `accepted`, `ready` (Ready for Handover), `rejected`, `cancelled`, `completed`
  - COD fields: `payment_method` (`''` or `'cod'`), `payment_status` (`na`, `pending`, `paid`), `agreed_price`, `handover_details`, and timestamps (`confirmed_at`, `ready_at`, `paid_at`, `completed_at`), plus `cancelled_by`
  - Review fields: `rating` (1–5), `review_text`, `reviewed_at`
  - **Database rules:**
    - `one_pending_request_per_user`: One student cannot spam multiple pending requests on the same listing.
    - `one_active_request_per_listing`: Partial unique index guarantees **only ONE request can ever be `accepted` or `ready` per listing** at the database level.
    - `paid_requires_cod`: Only COD orders can have `payment_status = 'paid'`.
    - `review_requires_completion` & `request_rating_between_one_and_five`: Reviews (1–5 stars) can only exist on completed transactions.
- **Why:** Keeping orders, exchanges, and donations in one model lets them share the same locking, privacy, status timeline, and review pipeline while using `status_label` to show order wording ("Confirmed") vs request wording ("Accepted").

### 4. `Message`
- **What:** A single chat message between two students about a specific listing.
- **How:** Links `listing`, `sender`, `recipient`, `body` (max 2,000 chars), `sent_at`, and `is_read`. Has a DB constraint `no_self_messages` (`sender != recipient`).
- **Why:** Tying messages to a `listing` keeps conversations organized by product (so you always know which item someone is asking about).

### 5. `Report`
- **What:** A complaint submitted by a user about a problematic listing.
- **How:** Links `reporter`, `listing`, `reason_category` (`suspicious`, `incorrect`, `inappropriate`, `spam`, `other`), `reason` text, `status` (`open`, `resolved`, `dismissed`), `resolved_by`, `resolved_at`, `resolution_note`. Has DB constraint `one_open_report_per_user_listing`.
- **Why:** Prevents duplicate report spam from the same student while giving moderators structured categories and resolution history.

### 6. `ModerationAction`
- **What:** An append-only audit log of every action taken by moderators.
- **How:** Records `actor`, `action` (`remove_listing`, `restore_listing`, `feature_listing`, `unfeature_listing`, `resolve_report`, `dismiss_report`, `suspend_user`, `activate_user`, `verify_user`), optional `listing`, `target_user`, `report`, `note`, and `created_at`. In Django Admin (`admin.py`), adding or editing `ModerationAction` rows is disabled (`has_add_permission = False`, `has_change_permission = False`).
- **Why:** Creates accountability and a permanent history of why listings or accounts were changed.

---

## 4. SEPARATE DEEP DIVE: Login, Registration & Account System

The authentication system is handled in `server/listings/views/auth.py`, `server/listings/forms.py`, `server/listings/tokens.py`, `server/listings/decorators.py`, `server/templates/listings/auth.html`, and `server/refind/urls.py`.

```mermaid
flowchart TD
    Start["User visits /auth/"] --> Choice{"Action?"}
    Choice -->|"Register"| RegForm["RegistrationForm<br>(Name, Email, Password, Confirm)"]
    RegForm -->|"Domain & Password Valid"| CreateUser["Create User (username = email)<br>& Log User In"]
    CreateUser --> VerifySetting{"REQUIRE_EMAIL_VERIFICATION?"}
    VerifySetting -->|"False (e.g. no SMTP)"| Home["Redirect to Home /<br>User can transact immediately"]
    VerifySetting -->|"True (SMTP configured)"| SendMail["Send single-use 24h token link<br>Redirect to /auth/verify/pending/"]
    SendMail --> ClickLink["User clicks /auth/verify/uid/token/"]
    ClickLink -->|"Valid token"| Verified["campus_verified = True<br>User can now list, buy, message"]

    Choice -->|"Login"| LoginForm["LoginForm (Email, Password)"]
    LoginForm --> Throttle{"10+ failed tries<br>from IP + email?"}
    Throttle -->|"Yes"| Lockout["Blocked for 15 mins"]
    Throttle -->|"No"| AuthCheck["Lookup by email/username<br>& authenticate()"]
    AuthCheck -->|"Success"| Remember{"Keep me signed in?"}
    Remember -->|"Unchecked"| SessionBrowser["Session expires when browser closes"]
    Remember -->|"Checked"| SessionPersist["Standard persistent session"]
    SessionBrowser & SessionPersist --> SafeNext["Redirect to safe ?next= or Home"]
    AuthCheck -->|"Fail"| FailCount["Increment fail counter (15m TTL)<br>Show suspended or invalid message"]
```

### 4.1 Combined Register & Login Page (`/auth/`)
- **What:** A single split-screen page (`auth.html`) that holds both the **Create Account** form and the **Sign In** form. Users can switch between them with a single click (`?screen=register` or `?screen=login`).
- **How:**
  - `views.auth` inspects `request.GET.get('screen', 'login')`. If the user is already logged in, it redirects straight to `home`.
  - Both forms use distinct prefixes (`prefix='reg'` and `prefix='login'`) and a hidden input `<input type="hidden" name="action" value="register|login">` so the view knows which form was submitted.
  - In `app.js`, clicking `[data-go="register"]` or `[data-go="login"]` switches the active panel instantly without reloading the page and updates the browser URL with `window.history.replaceState`.
  - Clicking the eye button (`.password-toggle`) toggles the input between `type="password"` and `type="text"`.
- **Why:** Keeping Login and Register on one smooth screen reduces friction and avoids bouncing users between separate pages if they click the wrong tab.

### 4.2 Registration Flow (`action='register'`)
- **What:** Creates a new student account.
- **How:**
  1. **Form fields (`RegistrationForm`):** `name` (Full name, max 120 chars), `email`, `password` (min 8 chars), `confirm_password`.
  2. **Name cleaning (`clean_name`):** Collapses extra spaces and requires at least 2 characters.
  3. **Email validation (`clean_email`):**
     - Lowercases and trims whitespace.
     - Checks `campus_domain_allowed(email)`: If `ALLOWED_CAMPUS_EMAIL_DOMAINS` is set (for example `ipu.ac.in`), only emails ending with `@ipu.ac.in` or a subdomain like `@cse.ipu.ac.in` are allowed. If `ALLOWED_CAMPUS_EMAIL_DOMAINS` is empty (the default), **any valid email domain** is accepted.
     - Checks if an account with that email already exists (`User.objects.filter(email__iexact=email).exists()`).
  4. **Password validation (`clean`):**
     - Verifies `password == confirm_password`.
     - Runs all 4 Django password validators on a probe `User` object: cannot be too similar to name/email (`UserAttributeSimilarityValidator`), minimum 8 characters (`MinimumLengthValidator`), cannot be a common password (`CommonPasswordValidator`), and cannot be all numbers (`NumericPasswordValidator`).
  5. **Account creation:** Splits `name` into `first_name` and `last_name`, stores `username=email`, `email=email`, `full_name=name`, hashes the password via `User.objects.create_user(...)`, and immediately logs the user in (`login(...)`).
  6. **Post-registration branch:**
     - If `settings.REQUIRE_EMAIL_VERIFICATION` is `False` (the default when no `EMAIL_HOST` SMTP server is configured): welcomes the user and redirects to `home`. They can transact right away.
     - If `REQUIRE_EMAIL_VERIFICATION` is `True`: calls `send_verification_email(request, user)`, stores `verify_sent_at` in the session, and redirects to `/auth/verify/pending/`.
- **Why:** Using `email` as `username` means students don't have to remember a separate username. Checking campus domains via an environment variable makes it easy to lock ReFind to one university or open it up without changing code.

### 4.3 Email Verification System (`/auth/verify/pending/` & `/auth/verify/<uid>/<token>/`)
- **What:** Confirms that the student actually owns the email address they signed up with.
- **How:**
  1. **Token generation (`EmailVerificationTokenGenerator` in `tokens.py`):** Inherits from Django's `PasswordResetTokenGenerator` and includes `user.pk`, `user.email`, `user.campus_verified`, and `timestamp` in the cryptographic hash. Because `user.campus_verified` is part of the hash, **the link automatically stops working after it is used once**! Links expire after `PASSWORD_RESET_TIMEOUT` (default: 24 hours).
  2. **Sending (`send_verification_email`):** Encodes `user.pk` into URL-safe base64 (`uid`), builds the link `/auth/verify/<uid>/<token>/`, renders `emails/verify_email.txt`, and sends via `send_mail`. SMTP errors are logged and reported to the user rather than silently ignored.
  3. **Pending page (`verify_pending`):** Shows "Check your inbox" with a **Resend link** button. Resending has a **60-second cooldown** (`RESEND_COOLDOWN_SECONDS = 60`) tracked in `request.session['verify_sent_at']` to prevent email spam.
  4. **Clicking the link (`verify_email`):** Decodes `uid`, checks the token, sets `campus_verified = True` and `email_verified_at = timezone.now()`, logs the user in (if `is_active`), and redirects to `home`.
  5. **Restrictions while unverified (`@campus_verified_required` in `decorators.py`):**
     - Unverified users **CAN** browse the home page, search, view listings, and save items to their wishlist.
     - Unverified users **CANNOT** create/edit/delete listings, place COD orders, send exchange/donation requests, message sellers, or report listings. If they try, they are redirected to `/auth/verify/pending/` (or sent an `HX-Redirect` header if it was an HTMX request). A yellow banner in `header.html` also reminds them to verify.
- **Why:** Lets new students explore the marketplace immediately while stopping fake or unverified accounts from spamming listings, orders, or chats.

### 4.4 Login Flow (`action='login'`)
- **What:** Signs an existing student back into their account safely.
- **How:**
  1. **Brute-force protection:** Before checking the password, the view builds a cache key `login-fail:<client_ip>:<email>`. If failed attempts reach `LOGIN_ATTEMPT_LIMIT` (10), sign-in is blocked for `LOGIN_LOCK_SECONDS` (15 minutes) with an error message.
  2. **Account lookup & authentication:** Finds the account case-insensitively by email or username, then calls Django's `authenticate(...)`.
  3. **On success:** Clears the failure counter from the cache, calls `login(request, user)`, checks the **"Keep me signed in"** checkbox (`remember`):
     - If **unchecked**, sets `request.session.set_expiry(0)` so the session cookie is deleted as soon as the browser closes.
     - If **checked**, uses Django's standard persistent session cookie.
  4. **Safe `?next=` redirect (`_safe_next`):** If the user was redirected to login from another page (e.g., clicking "Buy Now"), `_safe_next` validates the `next` URL using `url_has_allowed_host_and_scheme` so attackers cannot trick the login page into redirecting to an external phishing site (`https://evil.example/`).
  5. **On failure:** Increments the failure counter in cache. If the user exists, entered the right password, but `account.is_active == False`, it tells them *"This account has been suspended. Contact the ReFind team."* Otherwise it shows a generic invalid-credentials message.
- **Why:** Protects accounts against password-guessing attacks, prevents open-redirect vulnerabilities, and gives clear feedback if an account was suspended by a moderator.

### 4.5 Logout, Password Reset & Password Change
- **What:** Signing out, recovering a forgotten password, and updating a current password.
- **How:**
  - **Logout (`/logout/`):** Decorated with `@require_POST` so a simple `GET /logout/` (like an embedded image tag on another site) cannot force-log a user out. Calls `logout(request)` and redirects to `home`.
  - **Password Reset (`/password-reset/`):** Configured in `server/refind/urls.py` using Django's built-in 4-step token flow (`PasswordResetView` → `PasswordResetDoneView` → `PasswordResetConfirmView` → `PasswordResetCompleteView`) with custom ReFind templates (`password_reset*.html` and `emails/password_reset_*.txt`). Tokens expire in 24 hours.
  - **Password Change (`/profile/password/`):** Uses Django's `PasswordChangeForm` behind `@login_required`. After saving the new password, it calls `update_session_auth_hash(request, user)` so the user stays logged in instead of being kicked out.
- **Why:** Reusing Django's battle-tested password reset and CSRF-protected POST logout avoids common authentication bugs.

---

## 5. SEPARATE DEEP DIVE: Listing a Product (Create, Photos, Edit, Pause, Delete)

Product listing management lives in `server/listings/views/listings.py`, `server/listings/forms.py`, `server/listings/images.py`, `server/listings/storage.py`, `server/listings/signals.py`, `server/templates/listings/listing_form.html`, `detail.html`, `my_listings.html`, and `confirm_delete.html`.

```mermaid
flowchart TD
    Create["User clicks 'List Item' (/listings/new/)"] --> Guard["@campus_verified_required<br>(Must be logged in, active & verified)"]
    Guard --> Form["ListingForm + listing_form.html"]
    Form --> Type{"Listing Type?"}
    Type -->|"Sell"| SellRule["Requires price > ₹0 and ≤ ₹10,00,000<br>(app.js shows Price input)"]
    Type -->|"Exchange"| ExchRule["Requires wanted_item_text<br>Sets price = None (app.js shows Wanted input)"]
    Type -->|"Donate"| DonRule["Sets price = ₹0 ('Free')<br>(app.js shows Free notice)"]
    Form --> Photos["Photos (1 required, up to 3)<br>+ Optional Document (PDF/DOC/DOCX ≤ 10 MB)"]
    Photos --> ImgPipe["validate_and_optimize() in images.py:<br>1. Check ≤ 5 MB & JPG/PNG/WebP<br>2. Decode real pixels (Pillow)<br>3. Auto-rotate, strip EXIF, resize ≤ 1600px<br>4. Convert to WebP & name by SHA-256 hash"]
    ImgPipe --> SaveDB["Save inside transaction.atomic()<br>Upload to Cloudinary or local media/"]
    SaveDB --> Detail["Redirect to /listings/pk/"]
```

### 5.1 Creating a New Product Listing (`/listings/new/`)
- **What:** Lets a verified student publish an item to Sell, Exchange, or Donate.
- **How:**
  1. **Access check:** `@campus_verified_required` blocks guests (redirects to `/auth/`) and unverified students (redirects to `/auth/verify/pending/`).
  2. **Form fields (`ListingForm`):**
     - **Title** (`min 4 chars`, max `160 chars`, extra spaces collapsed).
     - **Category** (10 fixed choices): `Textbooks`, `Academic Materials`, `Electronics`, `Laptops & Accessories`, `Furniture`, `Bicycles`, `Sports Equipment`, `Stationery`, `Hostel Essentials`, `Other`.
     - **Listing Type** (`sell` / `exchange` / `donate`).
     - **Condition** (`new` / `like-new` / `good` / `fair`).
     - **Price** or **What you want in return** (depending on listing type).
     - **Description** (`min 15 chars`).
     - **Photos:** `image` (Main photo — **required**), `image2` (Second photo — optional), `image3` (Third photo — optional).
     - **Document (optional):** `document` (e.g., syllabus, receipt, or table of contents).
  3. **Dynamic Browser Behavior (`syncListingTypeFields` in `app.js`):**
     - Selecting **Sell** shows `#price-field` and hides `#wanted-field` and `#donate-field`.
     - Selecting **Exchange** shows `#wanted-field` and hides `#price-field` and `#donate-field`.
     - Selecting **Donate** shows `#donate-field` ("Donations are listed as Free") and hides `#price-field` and `#wanted-field`.
     - Selecting an image file in the browser immediately checks file type/size (`≤ 5 MB`, JPG/PNG/WebP) and renders a live thumbnail preview (`URL.createObjectURL(file)`) right inside the upload box.
     - Clicking **Publish Listing** disables the button and changes its text to `Uploading…` so users don't accidentally double-submit.
  4. **Server-Side Validation (`ListingForm.clean`):**
     - **Sell:** Price must be present, `> 0` (if `0`, tells the user to choose *"For Donation"* instead), and `<= ₹10,00,000` (`MAX_PRICE`).
     - **Exchange:** `wanted_item_text` must not be empty; `price` is forced to `None`.
     - **Donate:** `price` is forced to `Decimal('0')` (which displays as `Free`); `wanted_item_text` is cleared.
     - **Main photo:** At least `image` must be present.
  5. **Saving Safely:** `listing_create` wraps `listing.save()` inside `transaction.atomic()` with `listing.owner = request.user`. If the image service (Cloudinary) throws an `OSError`, the database save rolls back cleanly and shows a clear error (`UPLOAD_ERROR`) without creating a broken listing without photos.
- **Why:** Combining instant browser feedback with strict server-side + database validation ensures clean, trustworthy listings and prevents half-saved listings if an upload fails.

### 5.2 Photo & Document Validation Pipeline (`images.py` & `forms.py`)
- **What:** Checks, cleans, shrinks, and deduplicates every uploaded photo and document before saving.
- **How (Photos — `validate_and_optimize`):**
  1. Checks file size (`≤ 5 MB`) and extension (`.jpg`, `.jpeg`, `.png`, `.webp`).
  2. Opens the raw bytes with **Pillow**, calls `probe.verify()`, checks `image.format` is really `JPEG`/`PNG`/`WEBP`, enforces `MAX_PIXELS = 40,000,000` (stops "decompression bomb" attacks), and calls `image.load()` to decode actual pixels. Fake files (e.g., a PHP script renamed to `photo.jpg`) fail immediately.
  3. If the file is already a small (`≤ 600 KB`, longest side `≤ 1600 px`), EXIF-free WebP image, it keeps the raw bytes untouched to avoid quality loss.
  4. Otherwise, it auto-rotates using EXIF orientation (`ImageOps.exif_transpose`), strips EXIF metadata (which removes private GPS/camera info!), preserves transparency if RGBA/P, downscales to max `1600 × 1600 px` (`Image.LANCZOS`), and saves as WebP at quality `82`.
  5. Computes the **SHA-256 hash** of the final bytes (`digest[:24]`) and names the file `listing-<hash>.webp`.
- **How (Documents — `validate_document_upload`):**
  1. Checks size (`≤ 10 MB`) and extension (`pdf`, `doc`, `docx`).
  2. Reads the first 8 bytes (file magic signature) and verifies `%PDF` for PDF, `PK\x03\x04` for DOCX, or `\xd0\xcf\x11\xe0` for DOC.
- **Why:** Saves storage space (content-hash naming means identical photos uploaded twice share one file!), strips hidden GPS location data from student phone photos, speeds up page loads with WebP, and blocks malicious uploads.

### 5.3 Viewing a Product Page (`/listings/<pk>/`)
- **What:** Shows all product details, photos, seller reputation, and contextual action buttons.
- **How (`listing_detail`):**
  - **Privacy / Moderation check:** If `listing.is_removed` is `True` or `listing.owner.is_active` is `False`, only the owner or a moderator can view it — everyone else gets a `404` page.
  - **Recently Viewed tracking:** Calls `remember_viewed(request, listing.pk)` to store the last 12 viewed listing IDs in the user's session so they appear in "Recently Viewed" on the home page.
  - **Photo Gallery:** Shows `gallery()` with main image, next/previous arrows, and clickable thumbnails (`app.js`). If it's a demo listing with an Unsplash stock photo, shows the photographer attribution link.
  - **Action Buttons change based on who is viewing:**
    - **Owner:** Edit Listing, Deactivate / Reactivate, Delete, plus a list of **Open requests** on the item.
    - **Logged-in student who already has an open request:** Shows status banner linking to their order/request (`request-detail`), plus **Message Seller** and **Save to Wishlist**.
    - **Logged-in student (no open request, listing available):** Shows **Buy Now · Cash on Delivery** (for `sell`), inline **Propose Exchange** form (for `exchange`), or inline **Request this item** form (for `donate`), plus **Message Seller**, **Save to Wishlist**, and **Report this listing**.
    - **Guest (not logged in):** Shows *"Sign in to buy, request or message"* linking to `/auth/?screen=login&next=...`.
  - Also loads up to 4 **Seller Reviews**, 4 **More from this seller**, and 4 **Similar items** in the same category.
- **Why:** Giving every user only the actions that make sense for their role keeps the page clean and prevents invalid actions.

### 5.4 Editing, Pausing (Deactivate/Reactivate), Deleting & My Listings
- **Editing (`/listings/<pk>/edit/`):**
  - **What:** Lets the owner (or a moderator via `_listing_for_editor`) update details, swap photos, or check `remove_image2` / `remove_image3` to delete extra photos.
  - **How:** If the listing is not `available` or `inactive` (e.g., it is `reserved` or `sold`), changing `listing_type` is blocked so an active order/exchange cannot suddenly switch type. Uploading a new main `image` clears any demo `remote_image_url` credits.
  - **Why:** Protects ongoing transactions from mid-flight changes and cleans up old photos automatically via `signals.py`.
- **Deactivate / Reactivate (`/listings/<pk>/status/<status>/`):**
  - **What:** Temporarily hides or re-opens a listing (`POST` only).
  - **How:**
    - `inactive`: Only allowed when status is `available`. Runs in `transaction.atomic()`, sets listing status to `inactive`, and automatically marks any `pending` requests on it as `rejected`.
    - `available`: Only allowed when `status == 'inactive'` AND `is_removed == False`. (If a moderator removed the listing, the owner cannot reactivate it.)
  - **Why:** Lets sellers pause an item without deleting it, while ensuring buyers aren't left hanging on dead pending requests and moderators stay in control of removed items.
- **Deleting (`/listings/<pk>/delete/`):**
  - **What:** Permanently deletes a listing after a confirmation screen (`confirm_delete.html`).
  - **How:** Blocked if the listing has any active confirmed request (`accepted` or `ready`). On `POST`, deletes the row; `signals.py` (`post_delete`) then cleans up orphaned photos/documents from storage after the database transaction commits (only if no other listing/user shares that content-hashed file!).
  - **Why:** Prevents sellers from deleting a listing out from under a confirmed buyer, and keeps cloud/disk storage free of leftover files.
- **My Listings (`/listings/mine/`):**
  - **What:** Personal management page showing all listings created by the logged-in user, with status filter tabs (`All`, `Available`, `Reserved`, `Sold`, `Exchanged`, `Donated`, `Inactive`) and quick buttons (Edit, View, Deactivate/Reactivate, Manage Order, Delete).

---

## 6. Marketplace Home, Search, Filters & Categories

Handled in `server/listings/views/marketplace.py`, `home.html`, `search_bar.html`, `filter_sidebar.html`, `listing_grid.html`, and `listing_card.html`.

- **What:** The main discovery experience where students browse curated sections, open categories, search by keyword, filter, sort, and paginate.
- **How:**
  1. **Home Sections (`_home_sections`):** When visiting `/` without active search/filters, the home page displays the hero banner, "How It Works" 4-step strip, **Recently Viewed** (from session), and up to 9 database-backed horizontal sections (max 8 items each, empty sections are automatically hidden):
     - *Recently Added*, *Recommended Finds* (featured or new/like-new), *Textbooks & Study Materials*, *Electronics & Laptops*, *Furniture & Hostel Essentials*, *Bicycles & Sports*, *Exchange Corner*, *Free & Donation Items*, and *Affordable Finds* (sell listings ≤ ₹500).
  2. **Category Pages (`/category/<category_slug>/`):** Validates the slug against `Listing.Category.choices` (unknown slugs return 404) and filters to that category.
  3. **Search (`_search`):**
     - On **PostgreSQL**, uses `SearchVector('title', weight='A') + SearchVector('description', weight='B')` with `SearchQuery(..., search_type='websearch')` and `SearchRank` **combined** with `icontains` substring matching across `title`, `description`, `wanted_item_text`, and matching category names/labels.
     - On **SQLite** (local dev), uses `icontains` substring matching seamlessly.
  4. **Filters (`clean_filters` & `filter_listings`):**
     - Filters by `category`, `kind` (`sell`, `exchange`, `donate`, with aliases like `sale`, `buy`, `donation`, `free`), `condition`, `min_price`, `max_price` (auto-swaps if `min > max`; `max_price` also includes `donate`/free items), and `availability` (`available`, `reserved`, or `all`).
     - Invalid filter parameters (e.g. `?min_price=abc&sort=hack`) are safely ignored instead of crashing.
  5. **Sorting & Pagination:** Supports `newest`, `oldest`, `price-low`, `price-high`, and `relevance` (PostgreSQL). Paginates at **24 items per page** (`PAGE_SIZE = 24`).
  6. **HTMX Live Updates:** Changing any filter radio/select, typing in min/max price (`delay:600ms`), changing the sort dropdown, or clicking pagination sends an `HX-Request` to the same view. The view detects `HX-Request` (when not `HX-Boosted`) and returns **only `partials/listing_grid.html`**, pushes the updated URL to the browser (`hx-push-url="true"`), and updates `#listing-count` via an out-of-band swap (`hx-swap-oob="true"`).
- **Why:** Gives students both curated discovery sections and fast, bookmarkable, zero-reload filtering that still degrades gracefully if JavaScript is disabled.

---

## 7. Wishlist (Save for Later)

Handled in `server/listings/views/listings.py` (`toggle_wishlist`, `wishlist`), `wishlist.html`, `partials/wishlist_button.html`, and `partials/wishlist_button_detail.html`.

- **What:** Lets logged-in users save items they like and browse/filter them later at `/wishlist/`.
- **How:**
  - Uses Django's Many-to-Many field `Listing.saved_by` (`related_name='saved_listings'`).
  - Clicking the heart icon sends a `POST` (`@require_POST`, `@login_required`) via HTMX to `/listings/<pk>/wishlist/`.
  - If already saved, it removes the user; if not saved and the listing is available, it calls `listing.saved_by.add(user)` (which is idempotent, so duplicates are impossible).
  - Returns the updated heart button HTML plus an `hx-swap-oob="true"` update for `#nav-wishlist` in the header, and fires an `HX-Trigger: wishlistChanged` event.
  - The `/wishlist/` page lets users search saved items by keyword, category, and availability (`Still available`).
- **Why:** Students often compare textbooks or hostel items before buying; HTMX makes hearting instantaneous without losing scroll position.

---

## 8. Cash-on-Delivery (COD) Orders

Handled in `server/listings/views/orders.py`, `server/listings/services.py`, `checkout.html`, and `partials/request_status.html`.

- **What:** The full buying workflow for `For Sale` listings, with payment strictly handled in cash during an in-person campus handover.
- **How:**
  1. **Checkout (`/listings/<pk>/buy/`):**
     - Checks that the listing is `sell`, still accepts requests, is not owned by the buyer, and the buyer doesn't already have an open order on it.
     - Buyer fills `CheckoutForm`: selects `Cash on Delivery` (the only payment method), can write an optional meeting note, and **must tick the confirmation checkbox** agreeing to pay in cash in person.
     - Calls `services.create_request(...)`, creating a `Request` with `payment_method='cod'`, `payment_status='pending'`, and `agreed_price=listing.price` (locked in at order time).
  2. **Order Lifecycle (`services.py`):**
     ```text
     pending ("Pending Confirmation")
        ├── [Seller accepts] ──▶ accepted ("Confirmed")  [Listing → RESERVED, rival pending orders → REJECTED]
        │       └── [Seller marks ready] ──▶ ready ("Ready for Handover")  [Optional meeting place/time]
        │               └── [Seller marks cash received] ──▶ payment_status = 'paid'
        │                       └── [Seller completes] ──▶ completed  [Listing → SOLD]
        ├── [Seller rejects] ──▶ rejected
        └── [Buyer cancels open unpaid order OR Seller cancels confirmed unpaid no-show] ──▶ cancelled [Listing → AVAILABLE]
     ```
  3. **Strict Business & Concurrency Rules:**
     - **Seller-only payment & completion:** Only the seller can mark cash received (`mark_payment_received`) and complete a COD order (`complete_request`). Completion is **blocked** until `payment_status == 'paid'`.
     - **Paid orders cannot be cancelled:** Once the seller marks cash received, neither party can cancel.
     - **No double-selling (Concurrency Safety):** Every state transition in `services.py` runs inside `transaction.atomic()` and locks rows in a fixed order (`Listing` first, then `Request`) using `select_for_update()`. Even if two requests are accepted in parallel threads at the exact same millisecond, only one can succeed — backed by the database index `one_active_request_per_listing`.
     - **Privacy:** Only the buyer, seller, or a moderator can view or act on `/requests/<pk>/` (outsiders get `404`). Phone numbers of buyer/seller are only revealed on the order detail page once the order is `accepted` or `ready`.
- **Why:** ReFind avoids online payment gateway risk and fees while still giving both students clear tracking, reservation locking (so an item isn't promised to two people), and protection against fake "paid" claims.

---

## 9. Exchange & Donation Requests

Handled in `server/listings/views/orders.py` (`create_request`), `server/listings/services.py`, and `detail.html`.

- **What:** Lets students propose item swaps on `For Exchange` listings or request items on `For Donation` listings.
- **How:**
  - If someone posts to `/listings/<pk>/request/` on a `sell` listing, they are redirected to `checkout`.
  - **Exchange (`ExchangeRequestForm`):** The requester can choose one of their own `available` listings (`offered_listing`) and/or write a message describing what they offer. At least one (an offered listing or a description) is required. `services.create_request` double-checks that `offered_listing` really belongs to the requester and is available.
  - **Donation (`RequestForm`):** The requester can include an optional message to the donor.
  - **Completion:** Unlike COD orders (where only the seller marks cash paid and completes), once an exchange or donation is `accepted` or `ready`, **either participant** (owner or requester) can mark it `completed`. The listing status then becomes `exchanged` or `donated`.
- **Why:** Swaps and free items don't involve cash, so the flow is lighter while still reserving the listing and preventing competing claims.

---

## 10. Orders & Requests Dashboard + Live Status

Handled in `server/listings/views/orders.py` (`requests_dashboard`, `request_detail`), `requests.html`, and `request_detail.html`.

- **What:** A central hub for tracking everything you are buying, selling, swapping, or requesting, plus a live status page for each transaction.
- **How:**
  - **4 Tabs:**
    - `purchases` (`/orders/purchases/`): COD orders you placed.
    - `sales` (`/orders/sales/`): COD orders placed on your sale listings.
    - `sent` (`/requests/?tab=sent`): Exchange & donation requests you sent.
    - `received` (`/requests/?tab=received`): Exchange & donation requests on your listings.
  - Each tab shows a badge count of open items, supports filtering by status (`All`, `Open`, `Pending`, `Accepted/Confirmed`, `Ready for handover`, `Completed`, `Rejected`, `Cancelled`), and paginates at 20 per page.
  - **Live Status Polling (`request_detail.html`):** The `#request-status` block polls `/requests/<pk>/` every **15 seconds** via HTMX (`hx-trigger="every 15s [refindStatusIdle()]"`). The helper `refindStatusIdle()` in `app.js` pauses polling if the user is currently typing inside the handover details or review box so their text isn't wiped mid-sentence!
- **Why:** Both buyer and seller see updates (confirmation, ready for handover, cash received, completed) in near real-time without needing WebSockets or manual page refreshes.

---

## 11. Seller Ratings & Reviews

Handled in `server/listings/views/orders.py` (`review_request`), `services.py` (`submit_review`), `partials/request_status.html`, `partials/review_card.html`, and `templatetags/refind_tags.py` (`stars`).

- **What:** A 1-to-5 star rating and optional written review left by a buyer/requester after a handover finishes.
- **How:**
  - The review form (`ReviewForm`) only appears on `request_detail` when `is_buyer` is `True` and `req.can_review` is `True` (`status == 'completed'` and `rating is None`).
  - `services.submit_review` enforces: only the requester can review, cannot review yourself, status must be `completed`, cannot review twice, and rating must be `1..5`. Database `CheckConstraint`s also enforce this.
  - Seller average ratings (`User.get_avg_rating()`) and review counts (`User.get_review_count()`) are displayed on listing cards (via efficient `Subquery` annotation in `ListingQuerySet.with_card_data()`), listing detail pages, and public seller profiles.
- **Why:** Restricting reviews strictly to completed transactions prevents fake positive or revenge reviews from people who never actually met.

---

## 12. Messaging System (Inbox & Chat Threads)

Handled in `server/listings/views/messaging.py`, `inbox.html`, `partials/conversation_list.html`, `partials/thread_messages.html`, `partials/nav_badges.html`, and `app.js`.

- **What:** Built-in listing-based messaging between interested students and sellers, with unread counts and read receipts — powered by **HTMX polling (not WebSockets)**.
- **How:**
  - **Starting a chat (`/listings/<pk>/message/`):** Redirects to `/inbox/<listing_id>/<partner_id>/`.
  - **Access & Anti-Spam Rules (`_can_access_thread`):**
    - You cannot message yourself.
    - One participant must be the listing owner.
    - A buyer/student can always open a thread with a listing's owner, **but a listing owner can only open/send in a thread with someone who already messaged them or placed a request on that listing** (prevents sellers from cold-spamming random users).
    - Non-participants trying to open someone else's thread are redirected to `/inbox/` (or get `404` on partial endpoints).
  - **Sending & Reading (`send_message`, `thread_messages`):**
    - `MessageForm` trims text, rejects empty/whitespace-only messages, and caps at 2,000 characters.
    - In `app.js`, pressing `Enter` sends the message (`Shift+Enter` adds a new line), and the chat automatically scrolls to the bottom if you are near the bottom.
    - Whenever the recipient loads or polls the thread, unread incoming messages are marked `is_read = True` (showing `Sent` vs `Read` under the sender's messages).
  - **Three HTMX Polling Timers:**
    - Active message thread (`#thread-messages`): polls every **5 seconds**.
    - Conversation sidebar (`#conversation-list`): polls every **15 seconds**.
    - Header navigation badges (`/badges/`): polls every **30 seconds** (and on `wishlistChanged`) to update `#nav-unread`, `#nav-pending`, and `#nav-wishlist`.
- **Why:** HTMX polling gives reliable, near-live chat and badge updates on standard Django/Gunicorn hosting without needing Redis, Django Channels, or WebSocket infrastructure.

---

## 13. User Profiles & Public Seller Profiles

Handled in `server/listings/views/auth.py` (`profile`), `server/listings/views/marketplace.py` (`seller_profile`), `profile.html`, and `seller_profile.html`.

- **Private Profile (`/profile/`):**
  - **What:** Lets logged-in users edit their `first_name`, `last_name`, `phone`, `hostel`, `bio`, and `avatar` photo, and view their quick stats (listings count, completed deals, average rating) and navigation links.
  - **How:** `ProfileForm` validates phone numbers (8–15 digits if provided) and runs avatars through `validate_and_optimize(..., prefix='avatar')`. Updating first/last name recalculates `full_name` and `avatar_initials`.
  - **Why:** Keeps personal details editable in one place while explicitly telling users that phone and hostel are private until an order is confirmed.
- **Public Seller Profile (`/u/<pk>/`):**
  - **What:** Public storefront page for any active student.
  - **How:** Shows display name, verified email badge (`campus_verified`), demo badge (if `is_demo`), join date, bio, average star rating, review count, active/reserved listings, and up to 20 reviews from completed handovers. Never exposes private email or phone number.
  - **Why:** Helps buyers check a seller's track record and browse everything else they are offering.

---

## 14. Reporting Problematic Listings

Handled in `server/listings/views/listings.py` (`report_listing`), `forms.py` (`ReportForm`), and `report.html`.

- **What:** Allows verified students to flag suspicious, incorrect, inappropriate, or spam listings for moderator review.
- **How:**
  - Protected by `@campus_verified_required`.
  - Users cannot report their own listing.
  - Users cannot submit a second open report on the same listing (enforced both in the view and by DB constraint `one_open_report_per_user_listing`).
  - `ReportForm` requires selecting one of 5 `reason_category` choices and entering at least 10 characters of details.
- **Why:** Gives the community a safe, structured way to alert moderators without allowing report-bombing.

---

## 15. Admin & Moderation Dashboard

Handled in `server/listings/views/dashboard.py`, `templates/listings/dashboard/*.html`, `server/listings/admin.py`, and `decorators.py` (`@moderator_required`).

- **What:** A dedicated moderation center at `/dashboard/` (separate from Django's built-in `/admin/`).
- **How:**
  - **Strict Backend Enforcement:** Every dashboard route and `dashboard_action` POST endpoint uses `@moderator_required`, which checks `user.is_moderator` (`is_staff`, `is_superuser`, or `role == 'admin'`). Non-moderators receive `403 Forbidden`.
  - **5 Dashboard Sections:**
    1. **Overview (`/dashboard/`):** Live database counts via `marketplace_stats()` (registered students, verified/suspended/demo counts, active/available/reserved listings, completed/pending/paid orders, open reports), category breakdown progress bars, recent reports, recent requests, recent listings, and the latest 10 `ModerationAction` audit entries.
    2. **Reports (`/dashboard/reports/`):** Filter by `open`, `resolved`, `dismissed`, `all`. Moderators can **Dismiss**, **Resolve**, **Remove listing** (auto-resolves all open reports on that listing, sets `is_removed=True`, sets status `inactive`, rejects pending requests, and cancels unpaid active requests), or **Suspend seller** right from the report card.
    3. **Listings (`/dashboard/listings/`):** Search by title/seller and filter by status (`removed`, `featured`, `demo`, etc.). Actions: **Feature / Unfeature** (only available listings can be featured in Recommended Finds), **Remove**, or **Restore**.
    4. **Users (`/dashboard/users/`):** Search by name/email and filter (`unverified`, `suspended`, `staff`, `demo`). Actions: **Verify** (manually mark `campus_verified=True`), **Suspend** (`is_active=False` + auto-cancels their pending requests), or **Reactivate** (`is_active=True`). Moderators cannot suspend themselves or other moderators here.
    5. **Orders & Requests (`/dashboard/requests/`):** Filter by type and status to monitor platform activity.
  - **Audit Trail:** Every action runs in `transaction.atomic()` with `select_for_update()` and appends a `ModerationAction` record.
- **Why:** Gives campus moderators fast, purpose-built workflows that clean up side effects automatically (like rejecting pending orders on a removed item) and keep a permanent audit log.

---

## 16. Frontend Design, Theme, HTMX & Scripts

Handled in `templates/listings/base.html`, `static/css/site.css`, `static/css/marketplace.css`, `static/js/app.js` (plus optional static modules `design-tokens.css`, `motion.css`, `typography.css`, `ambient.js`, `scroll-effects.js`, `text-reveal.js`).

- **What:** The visual styling, dark/light theme, responsive drawers, and interactive JavaScript behaviors.
- **How:**
  - **Dark & Light Theme:** An inline `<script>` in `base.html` reads `localStorage.getItem('refind-theme')` (or OS `prefers-color-scheme`) **before the page paints** so there is no white flash in dark mode. Clicking `#theme-toggle` toggles `data-theme="light|dark"` on `<html>` and saves it.
  - **HTMX Global Setup:** `base.html` attaches `hx-headers='{"X-CSRFToken": "{{ csrf_token }}"}'` to `<body>` so every HTMX `POST` includes Django's CSRF token automatically. `app.js` shows a top loading bar (`.htmx-progress`), re-initializes Lucide icons (`refreshIcons`) and scroll arrows (`enhanceScrollers`) after HTMX swaps, and pops toast notifications if a network or server error occurs.
  - **Interactive UI in `app.js`:** Uses event delegation on `document` (so dynamically swapped HTMX elements keep working) for: toast auto-dismiss (4s), profile dropdown, mobile nav drawer, mobile filter drawer, `Escape` key closing, `[data-confirm]` browser confirmation dialogs, product gallery thumbnails/arrows, and horizontal section prev/next scroll buttons.
  - **Additional Static Modules:** `design-tokens.css`, `motion.css`, `typography.css`, `ambient.js` (green canvas particles), `scroll-effects.js` (IntersectionObserver reveals), and `text-reveal.js` (character stagger) exist in `server/static/` as modular style/motion files (currently `base.html` loads `site.css`, `marketplace.css`, and `app.js`).
- **Why:** Clean CSS custom properties and event-delegated JS keep the UI fast, accessible (skip links, `aria-live`, keyboard escape, reduced-motion CSS), and consistent in both light and dark modes.

---

## 17. Media Storage, Image Optimization & Auto-Cleanup

Handled in `server/listings/images.py`, `server/listings/storage.py`, `server/listings/signals.py`, and `server/listings/apps.py`.

- **What:** Controls where uploaded files are stored, how fast they load, and how deleted files are cleaned up.
- **How:**
  - **Storage Choice (`settings.py`):** If `CLOUDINARY_URI` (or `CLOUDINARY_URL`) is valid, `STORAGES['default']` uses `CloudinaryMediaStorage` (`storage.py`). Otherwise it falls back to local `FileSystemStorage` (`server/media/`).
  - **Cloudinary Storage (`storage.py`):** Prepends `CLOUDINARY_FOLDER_PREFIX` (`refind`), uploads with `overwrite=False` (reuses existing file if the SHA-256 content hash already exists!), treats photos as `image` and documents as `raw`, and generates resized/auto-format delivery URLs (`f_auto, q_auto, c_fill, g_auto`) via `transformed_url()` for 6 named sizes: `card` (480×360), `card2x` (960×720), `thumb` (160×120), `detail` (1200×900), `avatar` (96×96), and `avatar_lg` (240×240).
  - **Automatic Orphan Cleanup (`signals.py`):** Connected in `ListingsConfig.ready()`. Listens to `post_delete` on `Listing` and `pre_save` on `Listing` and `User`. When an image/avatar/document is replaced or deleted, it schedules cleanup with `transaction.on_commit(...)` — and only deletes the file from storage if **no other listing or user** still references that filename (`_is_referenced`).
- **Why:** Saves bandwidth with right-sized WebP/AVIF thumbnails, prevents broken images if a DB transaction rolls back, and avoids deleting shared content-hashed files still used by another listing.

---

## 18. Developer Tools, Demo Data, CSV Import & Testing

### Management Commands (`server/listings/management/commands/`)
1. **`seed_demo_marketplace.py`:**
   - **What:** Populates 22 fictional student accounts (`@demo.refind.test`) and 110 listings across all 10 categories.
   - **How:** Refuses to run unless `DEBUG=True` or `ALLOW_DEMO_SEED=True`. Idempotent (matches users by email and listings by `(owner, title)`). Uses curated Unsplash stock photos from `demo_photos.json` (hotlinked per Unsplash guidelines with photographer credit + download endpoint tracking) or generates original WebP illustrations in `demo_art.py` using Pillow (badged *"Demo illustration"*). Never creates fake reviews, messages, or orders.
   - **Why:** Makes testing and showcasing the marketplace realistic and honest without misleading users.
2. **`clear_demo_marketplace.py`:**
   - **What:** Safely removes only records with `is_demo=True`.
   - **How:** Shows exact counts and asks for confirmation (`--yes` skips prompt), disconnects/reconnects cleanup signals if `--keep-images` is passed, and never touches genuine student accounts or genuine listings.
3. **`import_listings_csv.py`:**
   - **What:** Bulk-imports real listings from a CSV file (`owner_email, title, description, category, condition, listing_type`, plus optional `price`, `wanted_item_text`, `image1..3`).
   - **How:** Supports `--dry-run`, skips duplicates by `(owner, title)`, requires existing owners, and passes all photos through `validate_and_optimize`.

### Automated Test Suite (`server/listings/tests/`)
- **What:** Verifies every major rule automatically (`python manage.py test listings --settings=refind.test_settings`).
- **What Is Tested:**
  - `test_auth.py`: Campus domain rules, subdomain support, weak/mismatched passwords, duplicate email, full verification flow + single-use tokens, resend cooldown, brute-force lockout, safe `?next=`, suspended user login, password reset/change, avatar validation, and `EMAIL_HOST` verification defaults.
  - `test_listings.py`: 3-photo upload + WebP conversion, fake/GIF/oversized image rejection, price rules, exchange/donate rules, owner-only edit/delete, delete blocked on active request, deactivate/reactivate, moderator removal hiding, image deduplication, search/filters/sorting/HTMX partials, wishlist idempotency, and duplicate report prevention.
  - `test_orders.py`: Full 5-student COD scenario, order privacy (404 for outsiders), marketplace rules, buyer/seller cancellations, DB constraint checks (`one_active_request_per_listing`, `paid_requires_cod`), exchange/donation flows, and **real multi-threaded PostgreSQL concurrency tests** (`ConcurrentAcceptanceTests`) proving two simultaneous accepts cannot double-reserve a listing.
  - `test_messaging_admin.py`: Conversation read receipts, badge counts, anti-cold-messaging, privacy, protected admin routes (302/403), real dashboard stats, report-to-removal cascade, user suspension, page render checks, `/healthz/`, and demo seed/clear tests.

---

## 19. Deployment, Environment Settings & Security

Configured in `server/refind/settings.py`, `build.sh`, `Procfile`, `render.yaml`, and `server/.env.example`.

- **Database Priority:** `POSTGRES_URI` → `POSTGRESS_URI` (legacy spelling) → `DATABASE_URL` → SQLite (only allowed when `DEBUG=True` or `ALLOW_SQLITE_IN_PRODUCTION=True`). Auto-enables SSL for remote PostgreSQL hosts and uses `conn_max_age=60` with `conn_health_checks=True`.
- **Health Check (`/healthz/`):** Runs `SELECT 1` on the database and returns JSON `{"status": "ok", "database": "ok"}` (HTTP 200) or `"degraded"` (HTTP 503). Exempt from HTTPS redirect (`SECURE_REDIRECT_EXEMPT = [r'^healthz/$']`) so platform probes succeed.
- **Production Security (when `DEBUG=False`):** Forces `SECRET_KEY`, `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, HSTS (30 days), `HttpOnly` session cookies, `SameSite=Lax`, `X_FRAME_OPTIONS = 'DENY'`, `nosniff`, and custom error pages (`400.html`, `403.html`, `404.html`, `500.html`).
- **Build & Start:** `./build.sh` installs `server/requirements.txt`, runs `collectstatic --noinput` (with WhiteNoise compressed manifest storage), and runs `migrate --noinput`. `Procfile` / `render.yaml` start `gunicorn refind.wsgi:application --chdir server --bind 0.0.0.0:$PORT --workers 3`.

---

## 20. Complete URL Route Map

| URL | Name | Who Can Access | Purpose |
|---|---|---|---|
| `/` | `home` | Everyone | Marketplace home sections, search, filters, sorting, HTMX grid |
| `/category/<slug>/` | `category` | Everyone | Listings filtered by category |
| `/u/<pk>/` | `seller-profile` | Everyone | Public seller profile, ratings, reviews, active listings |
| `/auth/` | `auth` | Guests | Combined Register & Login page |
| `/auth/verify/pending/` | `verify-pending` | Logged-in | Pending verification screen & resend link (60s cooldown) |
| `/auth/verify/<uid>/<token>/` | `verify-email` | Everyone | Single-use email verification endpoint |
| `/logout/` | `logout` | Logged-in (POST) | Logs user out safely |
| `/password-reset/` (+ `/sent/`, `/<uidb64>/<token>/`, `/complete/`) | `password_reset` etc. | Everyone | Forgot-password email token flow |
| `/profile/` | `profile` | Logged-in | Edit name, phone, hostel, bio, avatar |
| `/profile/password/` | `password-change` | Logged-in | Change current password |
| `/listings/new/` | `listing-create` | Verified | Create a new product listing |
| `/listings/mine/` | `my-listings` | Logged-in | Manage own listings & filter by status |
| `/listings/<pk>/` | `listing-detail` | Everyone* | View listing details (*404 if removed/suspended unless owner/mod) |
| `/listings/<pk>/edit/` | `listing-edit` | Owner / Mod | Edit listing details & photos |
| `/listings/<pk>/delete/` | `listing-delete` | Owner / Mod | Delete listing (if no active confirmed request) |
| `/listings/<pk>/status/<status>/` | `listing-set-status` | Owner (POST) | Toggle listing between Available & Inactive |
| `/listings/<pk>/wishlist/` | `toggle-wishlist` | Logged-in (POST) | Add/remove listing from wishlist (HTMX) |
| `/wishlist/` | `wishlist` | Logged-in | View & search saved listings |
| `/listings/<pk>/buy/` | `checkout` | Verified | Cash-on-Delivery checkout page |
| `/listings/<pk>/request/` | `create-request` | Verified (POST) | Submit exchange or donation request |
| `/listings/<pk>/report/` | `report-listing` | Verified | Report a problematic listing |
| `/listings/<pk>/message/` | `start-conversation` | Verified | Jump to chat thread with seller |
| `/inbox/` & `/inbox/<listing_id>/<partner_id>/` | `inbox`, `message-thread` | Verified participant | Conversation list & active chat thread |
| `/inbox/<listing_id>/<partner_id>/messages/` | `thread-messages` | Verified participant | HTMX 5s polling endpoint for messages |
| `/inbox/<listing_id>/<partner_id>/send/` | `send-message` | Verified participant (POST) | Send chat message |
| `/badges/` | `nav-badges` | Everyone | HTMX 30s polling endpoint for header counts |
| `/requests/`, `/orders/purchases/`, `/orders/sales/` | `requests-dashboard`, `my-purchases`, `my-sales` | Verified | Orders & requests management tabs |
| `/requests/<pk>/` | `request-detail` | Participant / Mod | Order/request timeline & live 15s HTMX status |
| `/requests/<pk>/<action>/` | `request-action` | Participant (POST) | `accept`, `reject`, `cancel`, `ready`, `paid`, `complete` |
| `/requests/<pk>/review/` | `review-request` | Buyer after completion (POST) | Submit 1–5 star rating & review |
| `/dashboard/` (+ `reports/`, `listings/`, `users/`, `requests/`) | `admin-dashboard`, etc. | Moderator only | Moderation & analytics dashboard |
| `/dashboard/action/` | `dashboard-action` | Moderator (POST) | Execute moderation actions + audit log |
| `/admin/` | `admin:index` | Staff | Built-in Django Admin |
| `/healthz/` | `healthz` | Everyone | Platform health & DB connectivity check |
