"""Test settings — SQLite in-memory database and local media so tests never touch
Neon or Cloudinary. Set REFIND_TEST_POSTGRES=1 to run the suite against the configured
PostgreSQL server instead (enables the real concurrency tests)."""
import os
import tempfile

from .settings import *  # noqa: F401,F403

DEBUG = False
SECRET_KEY = 'test-secret-key'

if os.getenv('REFIND_TEST_POSTGRES') != '1':
    DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}}

PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
MEDIA_ROOT = tempfile.mkdtemp(prefix='refind_test_media_')
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
ALLOWED_HOSTS = ['testserver', 'localhost']
ALLOWED_CAMPUS_EMAIL_DOMAINS = ['campus.test']
REQUIRE_EMAIL_VERIFICATION = True
LOGGING = {'version': 1, 'disable_existing_loggers': False}
