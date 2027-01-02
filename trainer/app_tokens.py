"""The desktop app's sign-in through the site (issue #618, FR-DSK-010, FR-DSK-011).

The app opens the allow page in the system browser with a loopback address to come back to, a PKCE challenge (S256)
and its installation id. A member who allows it is sent back there with a one-time code, which the app exchanges with
its verifier for a token of the virtual ride's API. Only hashes of codes and tokens are kept.
"""

import base64
import hashlib
import hmac
import re
import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from trainer.models import AppCode, AppToken

APP_CODE_LIFETIME = timedelta(minutes=5)
APP_TOKEN_USE_EVERY = timedelta(minutes=15)

# RFC 8252 7.3: the app listens on the loopback address alone; an exact host and path, no user part, no query
LOOPBACK = re.compile(r"http://(?:127\.0\.0\.1|\[::1\]):([0-9]{1,5})/callback")
# The app's own address on a Mac (desktop/package.json), by which Safari brings the answer back: told to warn before a
# website over HTTP, it stops at the loopback one with "This Connection Is Not Secure" (the maintainer, 2027-01-02). The
# site's own word, never the address's: what opens it is checked by the app's state and verifier, as on the loopback one
APP_SCHEME = "team.universalbicycle.virtualride"
# RFC 7636: a verifier, and an S256 challenge (its SHA-256, base64url, unpadded)
VERIFIER = re.compile(r"[A-Za-z0-9._~-]{43,128}")
CHALLENGE = re.compile(r"[A-Za-z0-9_-]{43}")
INSTALLATION = re.compile(r"[A-Za-z0-9-]{8,64}")


def loopback(uri: str) -> bool:
    """Whether an address is the app's own on this computer: http://127.0.0.1:<port>/callback or [::1]."""
    found = LOOPBACK.fullmatch(uri or "")
    return found is not None and 0 < int(found.group(1)) < 65536


def digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def s256(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")


def issue_code(user, *, redirect_uri: str, challenge: str, installation: str, name: str = "") -> str:
    """A one-time code for the member who allowed the app; the caller has checked the address and the challenge. The
    codes never exchanged -- an "Allow" whose app had gone -- leave as each new one comes, their lifetime past."""
    AppCode.objects.filter(created_at__lt=timezone.now() - APP_CODE_LIFETIME).delete()
    code = secrets.token_urlsafe(32)
    AppCode.objects.create(
        user=user,
        code_hash=digest(code),
        challenge=challenge,
        redirect_uri=redirect_uri,
        installation=installation,
        name=name[:80],
    )
    return code


def exchange(code: str, verifier: str, redirect_uri: str, installation: str) -> tuple[str, AppToken] | None:
    """The token for a code, once: within its lifetime, for the address and installation it was given to, and with
    the verifier its challenge was made from. The member's earlier token of the same installation is replaced."""
    if not VERIFIER.fullmatch(verifier or "") or not INSTALLATION.fullmatch(installation or ""):
        return None
    with transaction.atomic():
        found = AppCode.objects.select_for_update().filter(code_hash=digest(code or "")).first()
        if found is None:
            return None
        found.delete()  # one exchange, right or wrong: a guessed verifier gets no second try
        fresh = timezone.now() - found.created_at <= APP_CODE_LIFETIME
        same = found.redirect_uri == redirect_uri and found.installation == installation
        if not (fresh and same and hmac.compare_digest(s256(verifier), found.challenge)):
            return None
        AppToken.objects.filter(user=found.user, installation=installation).delete()
        token = secrets.token_urlsafe(32)
        made = AppToken.objects.create(
            user=found.user, installation=installation, name=found.name, token_hash=digest(token)
        )
    return token, made


def find(token: str) -> AppToken | None:
    return AppToken.objects.select_related("user").filter(token_hash=digest(token or "")).first()


def forget(user) -> bool:
    """The member's app signed out on every computer, the codes on their way with it; whether it was on any."""
    AppCode.objects.filter(user=user).delete()
    return bool(AppToken.objects.filter(user=user).delete()[0])


def touch(found: AppToken) -> None:
    """Its last use, written at most every APP_TOKEN_USE_EVERY: a ride together reports every second."""
    now = timezone.now()
    if found.last_used_at is None or now - found.last_used_at >= APP_TOKEN_USE_EVERY:
        AppToken.objects.filter(pk=found.pk).update(last_used_at=now)
        found.last_used_at = now
