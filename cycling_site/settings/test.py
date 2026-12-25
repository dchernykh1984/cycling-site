from .dev import *

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# No letter about the media disk: a developer's nearly full disk would put one in any test's outbox. The
# warning's own tests set the mark (stats.disk).
MEDIA_DISK_WARN_MB = 0

# Disable caching in tests so the live server never serves stale SiteContent
# that was cached by a previous test's requests but since flushed from the DB.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.dummy.DummyCache"}}

# No test reaches the model: a key from a developer's .env would offer the chat everywhere, and the
# tests that need it set a key of their own and replace the call.
ASSISTANT_LLM_API_KEY = ""

# Nor search engines or a phone's app: with a developer's keys each test's pages were told to IndexNow (review), and
# the links' association names a certificate. The tests that need either set their own.
INDEXNOW_KEY = ""
TRACKER_APP_CERT_SHA256 = []

# A key of the tests' own, so sealing works whatever a developer's .env holds; no real secret.
INTEGRATIONS_ENCRYPTION_KEY = "dGVzdHMtb25seS1pbnRlZ3JhdGlvbnMta2V5LTMyYjo="

# A quick hasher for the tests' own passwords: PBKDF2's 1.5 million rounds took 0.16 s a password, half the
# workers' time of a unit run without coverage (#637). No test checks which hasher the site uses.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
