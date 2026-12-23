from http import HTTPStatus

from django.contrib.auth.models import AnonymousUser
from ninja.security import HttpBearer, SessionAuth


class ApiTokenAuth(HttpBearer):
    """Authenticate requests using a user's personal API token (Bearer header)."""

    def authenticate(self, request, token):
        from django.core.exceptions import ValidationError

        from accounts.models import User
        from audit.middleware import set_current_user

        try:
            user = User.objects.get(api_token=token, is_active=True)
        except (User.DoesNotExist, ValueError, ValidationError):
            return None
        request.user = user
        set_current_user(user)  # keep audit middleware in sync with Bearer auth
        return user


# The trainer page names the member it rides as on its calls (issue #730): the session is the browser's, and once it
# is another member's -- signed out on another page, another signed in there -- the page's calls are refused as
# unsigned, never made as that member: its rides, settings and place on the road are its own member's
PAGE_MEMBER_HEADER = "X-Page-Member"


class ConfirmedSessionAuth(SessionAuth):
    """The site's session, for a member who confirmed their address: an unconfirmed one may not use the API; nor a
    session another member's than the page's calling names (PAGE_MEMBER_HEADER)."""

    def authenticate(self, request, key):
        from accounts.access import needs_email_confirmation

        user = super().authenticate(request, key)
        if user is None or needs_email_confirmation(user):
            return None
        said = request.headers.get(PAGE_MEMBER_HEADER, "")
        return None if said and said != str(user.pk) else user


# A confirmed member signed in on the site or holding a personal API token: what a member's own
# actions ask for, from the trainer page to managing other members' registrations.
member_auth = [ApiTokenAuth(), ConfirmedSessionAuth()]


class AppTokenAuth(HttpBearer):
    """The desktop app's token (trainer.models.AppToken, issue #618): the virtual ride's API alone -- only its
    endpoints name it --, for an active member with a confirmed address. The request then carries ``app_token``:
    through it the member acts with a member's powers only (FR-DSK-010)."""

    def authenticate(self, request, token):
        from accounts import roles
        from accounts.access import needs_email_confirmation
        from audit.middleware import set_current_user
        from trainer import app_tokens

        found = app_tokens.find(token)
        if found is None or not found.user.is_active or needs_email_confirmation(found.user):
            return None
        app_tokens.touch(found)
        request.user, request.app_token = found.user, found
        set_current_user(found.user)
        # what the request may do: a member's powers alone; request.user stays the member as they are
        return roles.member_powers(found.user)


# The virtual ride's endpoints: the member's session, personal token, or the desktop app's token
virtual_ride_auth = [AppTokenAuth(), *member_auth]


class TrackerKeyAuth(HttpBearer):
    """A phone's key (tracking.models.TrackerKey, issue #447): the tracker's operations alone -- only they name it --
    for one entry of one event. The request then carries ``tracker_key``; ``request.user`` is its member."""

    def authenticate(self, request, token):
        from audit.middleware import set_current_user
        from tracking import keys

        found = keys.find(token)
        if found is None:
            return None
        keys.touch(found)
        request.user, request.tracker_key = found.user, found
        set_current_user(found.user)
        return found


class TrackerAccountAuth(HttpBearer):
    """The tracker app signed in to its member's account (tracking.models.TrackerAccount, the maintainer, 2026-12-20):
    the app's list of the member's entries and a phone's key for one of them -- only those operations name it, no
    participant's powers. The request then carries ``tracker_account``; ``request.user`` is its member."""

    def authenticate(self, request, token):
        from accounts.access import needs_email_confirmation
        from audit.middleware import set_current_user
        from tracking import keys

        found = keys.find_account(token)
        # an address unconfirmed: the site's API features wait for it, as the desktop app's token does (review)
        if found is None or needs_email_confirmation(found.user):
            return None
        keys.touch_account(found)
        request.user, request.tracker_account = found.user, found
        set_current_user(found.user)
        return found


class OptionalApiTokenAuth(ApiTokenAuth):
    """Like ApiTokenAuth but allows requests with no Authorization header.

    When no token is provided the request proceeds with an AnonymousUser so that
    public read endpoints are accessible without a token.  Providing a token that
    does not match any user still returns 401 (prevents accidental exposure from
    typos / stale tokens).
    """

    def __call__(self, request):
        auth_header = request.headers.get("Authorization")
        if not auth_header:
            request.auth = AnonymousUser()
            return AnonymousUser()
        return super().__call__(request)


def competition_by_token(token: str):
    """The approved, not deleted event an upload token belongs to -- the token the timing tools send with a
    start list, finish times, live stats or a protocol -- or a 401 for any other token."""
    from django.core.exceptions import ValidationError
    from ninja.errors import HttpError

    from calendar_app.models import Competition

    try:
        return Competition.objects.get(upload_token=token, status=Competition.Status.APPROVED, is_deleted=False)
    except (Competition.DoesNotExist, ValidationError):
        raise HttpError(HTTPStatus.UNAUTHORIZED, "Invalid competition_token") from None
