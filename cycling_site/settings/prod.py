import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

from ..logconfig import build_logging_config
from .base import *

DEBUG = False

SECRET_KEY = os.environ.get("SECRET_KEY") or os.environ["RANDOM_SECRET_KEY"]

# VIRTUAL_HOST names the site's domain(s); with several domains attached it can hold more than one
# host (comma/space separated). Parse them all, and always include the team domain.
_VIRTUAL_HOSTS = os.environ.get("VIRTUAL_HOST", "").replace(",", " ").split()
_EXTRA_HOSTS = ["universalbicycle.team", "www.universalbicycle.team"]
ALLOWED_HOSTS = list(dict.fromkeys(_VIRTUAL_HOSTS + _EXTRA_HOSTS))

# Canonical host for absolute URLs (emails, sitemap, Wagtail admin links): PRIMARY_HOST, else the first
# VIRTUAL_HOST. With neither the site would write its links to a host of a past deployment, so it says
# so and does not start.
PRIMARY_HOST = os.environ.get("PRIMARY_HOST") or (_VIRTUAL_HOSTS[0] if _VIRTUAL_HOSTS else "")
if not PRIMARY_HOST:
    raise ImproperlyConfigured("Set PRIMARY_HOST (or VIRTUAL_HOST) to the site's domain.")

# This deployment's readers are mostly in Kazakhstan, where 2GIS and Yandex know the streets best, so
# they come first; the environment can name another list (see MAP_SERVICES in base.py).
MAP_LINK_SERVICES = env.list("MAP_LINK_SERVICES", default=["2gis", "yandex", "google", "apple", "osm"])

# Django 4+ validates the Origin header on secure POSTs against this list (admin, forms).
CSRF_TRUSTED_ORIGINS = [f"https://{_h}" for _h in ALLOWED_HOSTS]

# Only send session and CSRF cookies over HTTPS. CodeRed Cloud serves the site
# over HTTPS, so this is safe. See Django's deployment checklist:
# https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/#https
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
# The language cookie travels the same HTTPS-only site as those two and had no reason to be the
# exception: sent without Secure, it is the first thing a privacy-minded browser refuses to keep.
LANGUAGE_COOKIE_SECURE = True

# Render passes every request through Cloudflare, which writes the visitor's address into this header
# and drops any value the caller sent; the connection itself comes from Render's proxy, one address for
# everyone. Another host names its own header here, or "" for none.
CLIENT_IP_HEADER = os.environ.get("CLIENT_IP_HEADER", "CF-Connecting-IP")

# HTTPS hardening (review #5). CodeRed terminates TLS and forwards the original
# scheme via X-Forwarded-Proto, so trust that header and redirect any HTTP request
# to HTTPS; advertise HSTS so browsers stick to HTTPS. Clears check --deploy W004/W008.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000  # 1 year
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True

# Render (and any host that provides a single connection string) sets DATABASE_URL; CodeRed Cloud
# instead exposes discrete DB_* vars. Prefer DATABASE_URL when present and fall back to DB_*, so the
# same prod settings deploy unchanged on both hosts. Both connections require SSL.
if os.environ.get("DATABASE_URL"):
    DATABASES = {
        "default": dj_database_url.config(
            conn_max_age=DATABASE_CONN_MAX_AGE, conn_health_checks=DATABASE_CONN_HEALTH_CHECKS, ssl_require=True
        ),
    }
else:
    # CodeRed Cloud: https://www.codered.cloud/docs/django/environment/
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ["DB_NAME"],
            "USER": os.environ["DB_USER"],
            "PASSWORD": os.environ["DB_PASSWORD"],
            "HOST": os.environ["DB_HOST"],
            "CONN_MAX_AGE": DATABASE_CONN_MAX_AGE,
            "CONN_HEALTH_CHECKS": DATABASE_CONN_HEALTH_CHECKS,
            "OPTIONS": {
                "client_encoding": "UTF8",
                "sslmode": "require",
            },
        }
    }

WAGTAILADMIN_BASE_URL = f"https://{PRIMARY_HOST}"
SITE_BASE_URL = f"https://{PRIMARY_HOST}"

# Render serves no static files itself (CodeRed does), so serve them from the app via WhiteNoise:
# the middleware (right after SecurityMiddleware) handles requests, the storage backend hashes and
# compresses assets. Both are harmless on CodeRed, keeping one prod config for both hosts.
if "whitenoise.middleware.WhiteNoiseMiddleware" not in MIDDLEWARE:
    MIDDLEWARE.insert(
        MIDDLEWARE.index("django.middleware.security.SecurityMiddleware") + 1,
        "whitenoise.middleware.WhiteNoiseMiddleware",
    )
# WhiteNoise's hashed names, extended to the trainer page's links to its own files (cycling_site/storage.py).
STORAGES["staticfiles"]["BACKEND"] = "cycling_site.storage.StaticFilesStorage"

# Media can live on a mounted persistent disk (Render) via MEDIA_ROOT; defaults to the repo's
# media/ directory, as on CodeRed.
MEDIA_ROOT = Path(os.environ.get("MEDIA_ROOT", str(BASE_DIR / "media")))

EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = os.environ.get("EMAIL_HOST", "smtp.gmail.com")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "true").lower() == "true"
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_TIMEOUT = float(os.environ.get("EMAIL_TIMEOUT", "5"))
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", f"noreply@{PRIMARY_HOST}")

# Write logs under BASE_DIR (=/www in prod) so they are reachable via `cr download`;
# SFTP is jailed to /www and the old /data/logs default could not be fetched on this plan.
_LOG_DIR = Path(os.environ.get("LOG_DIR", str(BASE_DIR / "logs")))
_LOG_DIR.mkdir(parents=True, exist_ok=True)

LOGGING = build_logging_config(_LOG_DIR)

# Email 500s to the site admins. SMTP is configured above; SERVER_EMAIL must be the
# authenticated Gmail sender or Gmail rejects the message, so it defaults to the same
# mailbox the site already sends from. Override recipients via the ADMINS env var
# (comma-separated emails) and the sender via SERVER_EMAIL.
ADMINS = [_e.strip() for _e in os.environ.get("ADMINS", DEFAULT_FROM_EMAIL).split(",") if _e.strip()]
SERVER_EMAIL = os.environ.get("SERVER_EMAIL", DEFAULT_FROM_EMAIL)

try:
    from .local import *
except ImportError:
    pass
