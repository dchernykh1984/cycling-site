import ipaddress
import json
import logging
import threading
from datetime import datetime
from urllib.parse import urlencode

from allauth.account.adapter import DefaultAccountAdapter
from allauth.account.utils import get_next_redirect_url
from allauth.core import ratelimit
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.providers.base import AuthError, AuthProcess
from allauth.socialaccount.providers.strava.provider import StravaProvider
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import REDIRECT_FIELD_NAME
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.urls import reverse, translate_url
from django.utils import timezone
from django.utils.translation import activate, get_language, get_language_from_path, override
from django.utils.translation import gettext_lazy as _
from django.views.decorators.debug import sensitive_variables

logger = logging.getLogger(__name__)
# Set once this process has logged where it reads a visitor's address from (once, after each start)
_address_source_logged = threading.Event()
# What allauth sends to the address somebody has just signed up with
SIGNUP_CONFIRMATION = "account/email/email_confirmation_signup"
# The session's key for the page a sign-up was begun from
SIGNED_UP_FROM = "signed_up_from"
# allauth's words for a letter that went out
LETTER_SENT = "account/messages/email_confirmation_sent.txt"


def _with_language(url: str) -> str:
    """A path of this site that has no language, under the language of the page being answered.

    A `next` that carries its language, or another site's address, is left as it is.
    """
    if url.startswith("/") and not url.startswith("//") and not get_language_from_path(url):
        return f"/{get_language()}{url}"
    return url


def _way_back_language(state: dict) -> str | None:
    """The language a service's way back, an address without one, goes on in: of the page it leads back to, else of the
    page it began on."""
    return get_language_from_path(state.get("next") or "") or state.get("language")


def _in_page_language(url: str, request) -> str:
    """A path without a language, in the language of the page the member signed in on.

    The settings name the bare "/", which goes on to the language the reader chose -- in their profile
    or with the language buttons -- and, without a choice, to one picked from the browser: a member who
    signed in on the Kazakh page with a Russian browser landed on the Russian home page. A choice still
    wins, as it does for any address without a language.
    """
    user = getattr(request, "user", None)
    chosen = getattr(user, "is_authenticated", False) and getattr(user, "preferred_language", "")
    if chosen or request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME):
        return url
    return _with_language(url)


class AccountAdapter(DefaultAccountAdapter):
    def get_login_redirect_url(self, request):
        return _in_page_language(super().get_login_redirect_url(request), request)

    def get_logout_redirect_url(self, request):
        # The home page in the language that was being read: signed out, the reader is a guest, and a
        # bare address would go by the browser or an old cookie -- never by the profile just left.
        return _with_language(super().get_logout_redirect_url(request))

    def get_signup_redirect_url(self, request):
        return _in_page_language(super().get_signup_redirect_url(request), request)

    def add_message(self, request, level, message_template=None, message_context=None, extra_tags="", message=None):
        """A message about a provider being connected, in the language of the page it is read on: it is written on
        the provider's way back, an address without a language (the maintainer, 2026-12-03: an English reader was
        told in Russian whose Strava was linked)."""
        if message_template == LETTER_SENT and getattr(request, "letter_failed", False):
            return
        sociallogin = (message_context or {}).get("sociallogin")
        back = (sociallogin.state.get("next") if sociallogin is not None else None) or ""
        with override(get_language_from_path(back) or get_language()):
            super().add_message(request, level, message_template, message_context, extra_tags, message)

    def get_client_ip(self, request):
        """The visitor's own address, which allauth's sign-in limits count by.

        Behind a proxy the connection comes from the proxy, one address for everyone, and a limit
        counted by it holds the whole site back. The proxy names the visitor in a header the deployment
        names (CLIENT_IP_HEADER); without one, or with a value that is no address, the connection's
        address counts, as before.
        """
        header = settings.CLIENT_IP_HEADER
        named = request.headers.get(header, "").strip() if header else ""
        _log_address_source(header, named, request.META.get("REMOTE_ADDR", ""))
        if named:
            try:
                return _visitor(ipaddress.ip_address(named))
            except ValueError:
                logger.warning("%s holds no address; sign-in limits count the connection's instead", header)
        return super().get_client_ip(request)

    def save_user(self, request, user, form, commit=True):
        user = super().save_user(request, user, form, commit=False)
        user.role = user.Role.GUEST
        if commit:
            user.save()
        return user

    def get_email_confirmation_url(self, request, emailconfirmation):
        """The letter's link leads on to the page the sign-up was begun from -- a race a guest may not enter yet, the
        app waiting to be allowed: it came out on the home page (audit, 2026-12-24). The session keeps the page for a
        letter asked for again."""
        from accounts.access import needs_email_confirmation

        url = super().get_email_confirmation_url(request, emailconfirmation)
        if not needs_email_confirmation(emailconfirmation.email_address.user):
            return url
        back = get_next_redirect_url(request) or request.session.get(SIGNED_UP_FROM)
        if not back:
            return url
        # shortcut: kept as long as the session, the app's allow page too, whose app waits an hour; a time of its own
        # once a letter asked for days later leads somebody there
        request.session[SIGNED_UP_FROM] = back
        return f"{url}?{urlencode({REDIRECT_FIELD_NAME: back})}"

    def get_reset_password_from_key_url(self, key):
        """A forgotten password's letter leads on too: to the sign-in once the new password is set, and from it to the
        page the first one was asked for -- the app waiting to be allowed: it came out on the home page."""
        url = super().get_reset_password_from_key_url(key)
        back = get_next_redirect_url(self.request)
        if not back:
            return url
        sign_in = f"{reverse('account_login')}?{urlencode({REDIRECT_FIELD_NAME: back})}"
        return f"{url}?{urlencode({REDIRECT_FIELD_NAME: sign_in})}"

    def send_confirmation_mail(self, request, emailconfirmation, signup):
        # Stamp the shared mail-rate-limit timestamp for *every* confirmation email,
        # including the very first one sent by allauth at signup. Otherwise a guest could
        # hit "resend" right after registering and send a second email past the cooldown.
        user = emailconfirmation.email_address.user
        try:
            super().send_confirmation_mail(request, emailconfirmation, signup)
        except Exception:
            # the account, or its new address, is kept by now: the page goes on, and the letter can be asked for again
            logger.exception("Failed to send the confirmation email to user %s", user.pk)
            request.letter_failed = True
            # allauth lets one letter in 3 minutes go to an address, and has counted this one
            ratelimit.clear(request, action="confirm_email", key=emailconfirmation.email_address.email.lower())
            messages.error(
                request, _("Sorry, we could not send the confirmation email right now. Please try again later.")
            )
            return
        user.last_mail_action_at = timezone.now()
        user.save(update_fields=["last_mail_action_at"])

    def send_notification_mail(self, template_prefix, user, context=None, email=None):
        # allauth leaves the account out of a notice's context, and render_mail chooses its language by it
        try:
            super().send_notification_mail(template_prefix, user, {"user": user, **(context or {})}, email)
        except Exception:  # what it tells of is done by now, and the page says so
            logger.exception("Failed to send the notice %s to user %s", template_prefix, user.pk)

    def render_mail(self, template_prefix, email, context, headers=None):
        """A mail in the language of the member it is for, or in every language of the site.

        Signed in as the account the mail is for, or signing it up just now, the visitor is the member
        who reads it: the mail goes in the language of their profile, else of the page. Anything else --
        a reset asked for without signing in, one for an address without an account -- anybody could ask
        for about anybody's address, so it goes in every language, chosen by nothing the account holds.
        Each language's links open the page in that language.
        """
        parts = []
        for code in _mail_languages(template_prefix, context):
            # Under the page's language, which the links were built in and which alone resolves them
            links = {key: translate_url(value, code) for key, value in context.items() if _is_link(value)}
            with override(code):
                parts.append(super().render_mail(template_prefix, email, {**context, **links}, headers))
        # shortcut: only the text bodies are joined -- the site sends no HTML mail; join the alternatives too
        # if it ever does
        message = parts[0]
        message.subject = " / ".join(part.subject for part in parts)
        message.body = "\n\n----------\n\n".join(part.body for part in parts)
        return message


def _mail_languages(template_prefix: str, context: dict) -> list[str]:
    """The one language of the member who caused a mail about their own account, or all the site's."""
    account = context.get("user")
    visitor = getattr(context.get("request"), "user", None)
    signed_in_as_it = visitor is not None and visitor.is_authenticated and visitor.pk == getattr(account, "pk", None)
    if account is not None and (template_prefix == SIGNUP_CONFIRMATION or signed_in_as_it):
        return [account.preferred_language or get_language()]
    return [code for code, _name in settings.LANGUAGES]


def _is_link(value) -> bool:
    return isinstance(value, str) and value.startswith(("http://", "https://"))


def _visitor(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> str:
    """Who a limit counts: an IPv4 address, or an IPv6 one's /64 -- a subscriber is handed a whole /64
    and could take a new address from it for every try."""
    if ip.version == 4:
        return str(ip)
    if ip.ipv4_mapped:
        return str(ip.ipv4_mapped)
    return str(ipaddress.ip_network(f"{ip}/64", strict=False).network_address)


def _log_address_source(header: str, named: str, remote: str) -> None:
    """Once a process: where the visitor's address came from, cut to its network, so a look at the log
    after a deploy tells a visitor's address from a proxy's without keeping anybody's."""
    if _address_source_logged.is_set():
        return
    _address_source_logged.set()
    source = f"the {header} header: {_network(named)}" if header else "the connection only"
    logger.info("Sign-in limits count visitors by %s; the connection: %s", source, _network(remote))


def _network(address: str) -> str:
    """An address cut to its /16 (IPv4) or /48 (IPv6), and whether it is a private one."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return "malformed" if address else "none"
    network = ipaddress.ip_network(f"{ip}/{16 if ip.version == 4 else 48}", strict=False)
    return f"{network} ({'private' if ip.is_private else 'public'})"


def user_display(user) -> str:
    """How allauth names a member back to them -- "Successfully signed in as ...", and its emails.

    allauth's default is the username, which here is an internal handle nobody chose: members sign
    in by email, and it was showing a lowercased "denis" to a member whose profile says Denis
    Chernykh. The name from the profile comes first, then the address they sign in with.
    """
    return user.get_full_name().strip() or user.email or user.get_username()


def strava_profile_url(account) -> str:
    """Public Strava profile URL of a just-authenticated athlete.

    The Strava provider stores the athlete id as the account's ``uid`` (see its ``extract_uid``),
    and the public profile lives at a fixed path built from that id. So this needs no extra API
    call and no extra scope -- it only reformats an identifier the OAuth response already gave us.
    """
    return strava_athlete_url(account.uid)


def strava_athlete_url(athlete_id) -> str:
    """An athlete's public page on Strava, from their id; nothing for none."""
    return f"https://www.strava.com/athletes/{athlete_id}" if athlete_id else ""


def linked_account(account) -> dict:
    """Whose account a sign-in link is, for the member to see it is theirs: allauth's own word for it (Google's
    address, GitHub's login), or where allauth knows only the provider's name -- Strava's athletes -- the person's
    name as the provider gave it; and the account's page at the provider where it has one."""
    shown = account.get_provider_account()
    label = shown.to_str()
    if label == account.get_provider().name:
        extra = account.extra_data or {}
        named = " ".join(part for part in (extra.get("firstname"), extra.get("lastname")) if part)
        label = named or extra.get("name") or label
    url = shown.get_profile_url() or ""
    # the address comes in the provider's answer: a link only to a web page, never to a script or another scheme
    return {"pk": account.pk, "label": label, "url": url if url.startswith("https://") else ""}


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    def generate_state_param(self, state):
        state["language"] = get_language()  # what waits for the way back holds the page's (_way_back_language)
        return super().generate_state_param(state)

    def on_authentication_error(self, request, provider, error=None, exception=None, extra_context=None):
        """A Strava connection cancelled on Strava's page, or failing, goes back to the page it started from and says so
        in that page's language -- not to allauth's own page, which says nothing of Strava and loses the ride's page
        (the review of #592). A sign-in keeps allauth's pages, in the language it began in."""
        super().on_authentication_error(request, provider, error, exception, extra_context)
        state = (extra_context or {}).get("state") or {}
        if language := _way_back_language(state):
            activate(language)
        back = state.get("next")
        if provider.id != StravaProvider.id or state.get("process") != AuthProcess.CONNECT or not back:
            return
        cancelled = error == AuthError.CANCELLED
        words = (
            _("Strava was not connected: your rides stay on this site.")
            if cancelled
            else _("Strava could not be reached. Try connecting again later.")
        )
        messages.add_message(request, messages.INFO if cancelled else messages.ERROR, str(words))
        raise ImmediateHttpResponse(redirect(back))

    def send_notification_mail(self, *args, **kwargs):
        """No mail when a service is connected or disconnected -- the only notices this adapter sends: the member did
        it on their own profile, and a letter each time is noise (the maintainer, 2026-12-05). A changed password or
        address is still told, by the account adapter."""

    def populate_user(self, request, sociallogin, data):
        # Same hook (and therefore the same moment) that fills first/last name from the provider,
        # so a member signing up through Strava lands with their profile link already filled in.
        # Only ever set on a blank field, never overwriting a link the member typed themselves.
        user = super().populate_user(request, sociallogin, data)
        if sociallogin.account.provider == StravaProvider.id and not user.strava_link:
            user.strava_link = strava_profile_url(sociallogin.account)
        return user

    def validate_disconnect(self, account, accounts):
        # allauth already refuses to unlink the last provider when the account has no usable
        # password -- but it does not check for an email address, and sign-in here is by email.
        # Without this, a member who signed up through Strava, then set a password, could unlink
        # Strava and be left with a password but no address to sign in with, i.e. locked out.
        super().validate_disconnect(account, accounts)
        others_remain = any(other.pk != account.pk for other in accounts)
        if not others_remain and not account.user.can_sign_in_with_password():
            raise ValidationError(
                _("Add an email address and a password first, otherwise you would have no way to sign in.")
            )

    def pre_social_login(self, request, sociallogin):
        # the form for an address, the letter and the words that follow
        if language := _way_back_language(sociallogin.state):
            activate(language)
        if sociallogin.account.provider == StravaProvider.id:
            _strava_grant(request, sociallogin)
        # save_user() is only called for new signups; upgrade existing guests here
        if not sociallogin.is_existing:
            return
        user = sociallogin.user
        has_verified = any(getattr(ea, "verified", False) for ea in sociallogin.email_addresses)
        if has_verified and user.role == user.Role.GUEST:
            user.role = user.Role.PARTICIPANT
            user.save(update_fields=["role"])

    def save_user(self, request, sociallogin, form=None):
        user = super().save_user(request, sociallogin, form)
        has_verified = any(getattr(ea, "verified", False) for ea in sociallogin.email_addresses)
        if has_verified and user.role == user.Role.GUEST:
            user.role = user.Role.PARTICIPANT
            user.save(update_fields=["role"])
        # A provider's account has no sign-up form to ask on: the first sign-in asks instead
        # (accounts.middleware). allauth's form for a provider that left a gap asks it there, and
        # its answer, saved right after this, clears the flag.
        user.privacy_consent_pending = True
        user.save(update_fields=["privacy_consent_pending"])
        if sociallogin.account.provider == StravaProvider.id:
            _keep_strava(user, sociallogin)
        # the letter to an address typed here leads back too (get_email_confirmation_url): a service keeps the page the
        # sign-up was begun from in its own state
        if back := sociallogin.get_redirect_url(request):
            request.session[SIGNED_UP_FROM] = back
        return user


# where a new member's grant waits for the sign-up form, sealed (``_seal_for_the_sign_up``)
_SEALED = "strava_tokens"


@sensitive_variables("access", "refresh", "opened")
def _keep_strava(user, sociallogin):
    """The grant a Strava sign-in or connection brought, kept as the member's Strava connection (trainer.strava.keep):
    with what Strava said it allows, which came on the address it sent the member back to."""
    from trainer import secret_box, strava

    if not strava.available():
        return None
    sealed = sociallogin.state.pop(_SEALED, None)
    if sealed is not None:
        opened = secret_box.open_sealed(sealed)
        if opened is None:
            return None
        access, refresh, expires = json.loads(opened)
        expires_at = datetime.fromisoformat(expires) if expires else timezone.now()
    elif sociallogin.token is not None:
        token = sociallogin.token
        access, refresh, expires_at = token.token, token.token_secret, token.expires_at or timezone.now()
    else:
        return None
    scope = sociallogin.state.get("strava_scope", "")
    return strava.keep(user, sociallogin.account.extra_data or {}, access, refresh, expires_at, scope)


@sensitive_variables()
def _seal_for_the_sign_up(sociallogin) -> None:
    """A new member's grant waits for the sign-up form in the session, where allauth keeps the whole sign-in: its tokens
    wait sealed, as the site keeps them, so the session's row holds nothing that uploads to Strava, and are opened once
    the account is made (the review of #592)."""
    from trainer import secret_box

    token = sociallogin.token
    if token is None or not secret_box.available():
        return
    expires = token.expires_at.isoformat() if token.expires_at else ""
    sociallogin.state[_SEALED] = secret_box.seal(json.dumps([token.token, token.token_secret, expires]))
    token.token = token.token_secret = ""


def _strava_grant(request, sociallogin) -> None:
    """A Strava sign-in or connection: one round trip asking for everything the site does with Strava (the
    maintainer, 2026-12-05), whose grant becomes the member's Strava connection -- a new member's once their account is
    made (``save_user``). Connecting a second athlete beside the one the member signs in as is refused, and a
    connection is told what Strava did not allow."""
    from trainer import strava

    sociallogin.state["strava_scope"] = request.GET.get("scope", "")
    if sociallogin.state.get("process") != AuthProcess.CONNECT:
        if sociallogin.is_existing:
            _keep_strava(sociallogin.user, sociallogin)
        else:
            _seal_for_the_sign_up(sociallogin)
        return
    member = request.user
    if not member.is_authenticated or (sociallogin.is_existing and sociallogin.user != member):
        # nobody to connect it to (a signed-out visitor's form), or another member signs in as this athlete: allauth
        # refuses the connection and says so
        return
    from allauth.socialaccount.models import SocialAccount

    linked = SocialAccount.objects.filter(user=member, provider=StravaProvider.id)
    other = linked.exclude(uid=sociallogin.account.uid).first()
    if other is not None:
        _say_on_the_way_back(
            request,
            sociallogin,
            messages.ERROR,
            lambda: (
                _(
                    "Your account is connected to the Strava athlete %(athlete)s. To connect another, "
                    "disconnect this one first."
                )
                % {"athlete": linked_account(other)["label"]}
            ),
        )
        raise ImmediateHttpResponse(redirect(sociallogin.get_redirect_url(request) or reverse("account_profile")))
    if not strava.available():
        return  # the site keeps no grant: Strava signs in alone, and there is nothing to say of the rides
    connection = _keep_strava(member, sociallogin)
    if strava.UPLOADS_SCOPE not in sociallogin.state["strava_scope"].split(","):
        _say_on_the_way_back(
            request,
            sociallogin,
            messages.WARNING,
            lambda: _(
                "Strava did not allow uploading activities: the segments come with the Strava connection "
                "for your rides, which needs it. Connect again and keep both permissions on."
            ),
        )
    elif connection is None:
        _say_on_the_way_back(
            request,
            sociallogin,
            messages.ERROR,
            lambda: _(
                "This Strava account already gets another member's rides. If it is not yours, sign out of it on "
                "strava.com and connect again."
            ),
        )
    elif not strava.reads_segments(connection):
        _say_on_the_way_back(
            request,
            sociallogin,
            messages.WARNING,
            lambda: (
                _(
                    "Strava (%(athlete)s) is connected for your rides, but did not allow reading your efforts on "
                    "segments, so the virtual ride has no Strava segments. Connect again and keep that permission on."
                )
                % {"athlete": connection.athlete_name or connection.athlete_id}
            ),
        )


def _say_on_the_way_back(request, sociallogin, level, words) -> None:
    """A message on Strava's way back, in the language of the page it returns to: the way back's own address has none,
    and a message is turned into its words when it is stored, at the end of that request -- so here, under that
    language (the review of #592: a member back on a Kazakh page read Russian)."""
    with override(get_language_from_path(sociallogin.state.get("next") or "") or get_language()):
        messages.add_message(request, level, str(words()))
