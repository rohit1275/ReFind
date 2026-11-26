"""
Django settings for the ReFind campus marketplace.

All secrets and environment-specific values are read from environment variables
(or a local ``server/.env`` file in development). See ``server/.env.example``.
"""

import os
from pathlib import Path
from urllib.parse import unquote, urlparse

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_local_env():
    """Load KEY=VALUE pairs from server/.env without overriding real env vars."""
    env_file = BASE_DIR / '.env'
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"\''))


_load_local_env()


def env_bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in {'1', 'true', 'yes', 'on'}


def env_list(name, default=''):
    return [item.strip() for item in os.getenv(name, default).split(',') if item.strip()]


# ── Core ─────────────────────────────────────────────────────────────────────
DEBUG = env_bool('DEBUG', False)

SECRET_KEY = os.getenv('SECRET_KEY', '')
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = 'django-insecure-development-only-change-me'
    else:
        raise ImproperlyConfigured('SECRET_KEY must be set when DEBUG is False.')

ALLOWED_HOSTS = env_list('ALLOWED_HOSTS', '127.0.0.1,localhost,testserver')
# Render / Railway expose the public hostname through these variables.
for _host_var in ('RENDER_EXTERNAL_HOSTNAME', 'RAILWAY_PUBLIC_DOMAIN'):
    if os.getenv(_host_var):
        ALLOWED_HOSTS.append(os.getenv(_host_var))

CSRF_TRUSTED_ORIGINS = env_list('CSRF_TRUSTED_ORIGINS')
for _host_var in ('RENDER_EXTERNAL_HOSTNAME', 'RAILWAY_PUBLIC_DOMAIN'):
    if os.getenv(_host_var):
        CSRF_TRUSTED_ORIGINS.append(f'https://{os.getenv(_host_var)}')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'whitenoise.runserver_nostatic',
    'django.contrib.staticfiles',
    'django.contrib.humanize',
    'django.contrib.postgres',
    'listings',
]

AUTH_USER_MODEL = 'listings.User'

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'refind.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'listings.context_processors.nav_badges',
            ],
        },
    },
]

WSGI_APPLICATION = 'refind.wsgi.application'


# ── Database ─────────────────────────────────────────────────────────────────
# Priority: POSTGRES_URI → POSTGRESS_URI (legacy spelling) → DATABASE_URL → SQLite (dev only).
import dj_database_url  # noqa: E402

DATABASE_URI = None
if os.getenv('REFIND_USE_POSTGRES', '1').strip() != '0':
    DATABASE_URI = (
        os.getenv('POSTGRES_URI') or os.getenv('POSTGRESS_URI') or os.getenv('DATABASE_URL') or ''
    ).strip() or None

if DATABASE_URI:
    _db_host = urlparse(DATABASE_URI).hostname or ''
    _is_local_db = _db_host in {'localhost', '127.0.0.1', '::1', ''}
    DATABASES = {
        'default': dj_database_url.parse(
            DATABASE_URI,
            conn_max_age=int(os.getenv('DB_CONN_MAX_AGE', '60')),
            conn_health_checks=True,
            # Managed providers (Neon, Render, Railway) require TLS; keep any sslmode in the URI.
            ssl_require=not _is_local_db and 'sslmode=' not in DATABASE_URI,
        )
    }
    DATABASES['default'].setdefault('OPTIONS', {})
    DATABASES['default']['OPTIONS'].setdefault('connect_timeout', int(os.getenv('DB_CONNECT_TIMEOUT', '10')))
else:
    if not DEBUG and not env_bool('ALLOW_SQLITE_IN_PRODUCTION', False):
        raise ImproperlyConfigured(
            'No PostgreSQL URI configured. Set POSTGRES_URI (or POSTGRESS_URI) in production.'
        )
    DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'db.sqlite3'}}


# ── Auth ─────────────────────────────────────────────────────────────────────
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LOGIN_URL = '/auth/'
LOGIN_REDIRECT_URL = '/'
LOGOUT_REDIRECT_URL = '/'
PASSWORD_RESET_TIMEOUT = int(os.getenv('PASSWORD_RESET_TIMEOUT', str(60 * 60 * 24)))  # 24 h

# Optional comma-separated allow-list of email domains, e.g. "ipu.ac.in".
# Empty (the default) accepts any email address.
ALLOWED_CAMPUS_EMAIL_DOMAINS = [
    d.lower().lstrip('@') for d in env_list(
        'ALLOWED_CAMPUS_EMAIL_DOMAIN', os.getenv('CAMPUS_EMAIL_DOMAIN', '')
    )
]


# ── i18n ─────────────────────────────────────────────────────────────────────
LANGUAGE_CODE = 'en-us'
TIME_ZONE = os.getenv('TIME_ZONE', 'Asia/Kolkata')
USE_I18N = True
USE_TZ = True

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# ── Static & media ───────────────────────────────────────────────────────────
STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Cloudinary is used whenever CLOUDINARY_URI (or CLOUDINARY_URL) is valid.
CLOUDINARY_URI = (os.getenv('CLOUDINARY_URI') or os.getenv('CLOUDINARY_URL') or '').strip()
CLOUDINARY_CREDENTIALS = None
if CLOUDINARY_URI.startswith('cloudinary://'):
    _parsed = urlparse(CLOUDINARY_URI)
    if _parsed.hostname and _parsed.username and _parsed.password:
        CLOUDINARY_CREDENTIALS = {
            'cloud_name': _parsed.hostname,
            'api_key': unquote(_parsed.username),
            'api_secret': unquote(_parsed.password),
            'secure': True,
        }
CLOUDINARY_FOLDER_PREFIX = os.getenv('CLOUDINARY_FOLDER_PREFIX', 'refind').strip('/')

_static_backend = (
    'django.contrib.staticfiles.storage.StaticFilesStorage' if DEBUG
    else 'whitenoise.storage.CompressedManifestStaticFilesStorage'
)
STORAGES = {
    'default': {
        'BACKEND': 'listings.storage.CloudinaryMediaStorage' if CLOUDINARY_CREDENTIALS
        else 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {'BACKEND': _static_backend},
}

# Uploads: never buffer more than ~6 MB per file in memory.
FILE_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 20 * 1024 * 1024


# ── Email ────────────────────────────────────────────────────────────────────
EMAIL_HOST = os.getenv('EMAIL_HOST', '')
EMAIL_BACKEND = os.getenv(
    'EMAIL_BACKEND',
    'django.core.mail.backends.smtp.EmailBackend' if EMAIL_HOST
    else 'django.core.mail.backends.console.EmailBackend',
)
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = env_bool('EMAIL_USE_TLS', True)
EMAIL_USE_SSL = env_bool('EMAIL_USE_SSL', False)
EMAIL_TIMEOUT = 15
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', 'ReFind <noreply@refind.local>')
SERVER_EMAIL = DEFAULT_FROM_EMAIL
# Email verification is only enforced when real email delivery (SMTP) is configured;
# otherwise new accounts could never receive their link. Override explicitly if needed.
REQUIRE_EMAIL_VERIFICATION = env_bool('REQUIRE_EMAIL_VERIFICATION', bool(EMAIL_HOST))


# ── Security ─────────────────────────────────────────────────────────────────
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
X_FRAME_OPTIONS = 'DENY'
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = env_bool('SECURE_SSL_REDIRECT', True)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.getenv('SECURE_HSTS_SECONDS', str(60 * 60 * 24 * 30)))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool('SECURE_HSTS_INCLUDE_SUBDOMAINS', False)
    SECURE_HSTS_PRELOAD = False
    # /healthz/ must answer plain-HTTP platform probes without a redirect.
    SECURE_REDIRECT_EXEMPT = [r'^healthz/$']


# ── Logging ──────────────────────────────────────────────────────────────────
LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'standard': {'format': '%(asctime)s %(levelname)s %(name)s: %(message)s'},
    },
    'handlers': {
        'console': {'class': 'logging.StreamHandler', 'formatter': 'standard'},
    },
    'root': {'handlers': ['console'], 'level': LOG_LEVEL},
    'loggers': {
        'django': {'handlers': ['console'], 'level': LOG_LEVEL, 'propagate': False},
        'django.db.backends': {'level': 'WARNING'},
        'listings': {'handlers': ['console'], 'level': LOG_LEVEL, 'propagate': False},
    },
}

# ── Demo data ────────────────────────────────────────────────────────────────
# Demo seeding is refused unless DEBUG is on or this flag is explicitly enabled.
ALLOW_DEMO_SEED = env_bool('ALLOW_DEMO_SEED', False)
