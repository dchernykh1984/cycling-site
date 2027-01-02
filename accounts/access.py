from allauth.account.models import EmailAddress
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts import roles
from accounts.models import User

EMAIL_CONFIRMATION_REQUIRED_MESSAGE = _(
    "Please confirm your email address to activate your account. Until your email is confirmed, you can view the site "
    "but cannot submit, register, comment, contact site owners, or use API features."
)
# One minute. Long enough to stop a double click and a button that fires twice, short enough
# that a reader waiting on a confirmation -- which locks them out of the site until it
# arrives -- is not left staring at a disabled button.
RESEND_COOLDOWN_SECONDS = 60


def needs_email_confirmation(user) -> bool:
    return user.is_authenticated and not roles.at_least(user, User.Role.PARTICIPANT)


def redirect_to_profile_for_email_confirmation(request):
    # while the address is unconfirmed the profile says the same itself: said twice it read as two demands
    if EmailAddress.objects.filter(user=request.user, verified=True).exists():
        messages.error(request, EMAIL_CONFIRMATION_REQUIRED_MESSAGE)
    return redirect("account_profile")


def confirm_email_context(user) -> dict:
    """The address waiting to be confirmed, and the seconds until another letter may go to it: what
    accounts/_confirm_email.html is drawn from."""
    sent_at = user.last_mail_action_at
    waited = (timezone.now() - sent_at).total_seconds() if sent_at else RESEND_COOLDOWN_SECONDS
    # allauth drops an unconfirmed address -- a guest's -- as soon as another is asked for, and
    # user.email goes empty until that one is confirmed: the one asked for is shown meanwhile
    waiting = EmailAddress.objects.filter(user=user, verified=False).order_by("pk")
    return {
        "address_to_confirm": user.email or waiting.values_list("email", flat=True).last() or "",
        "resend_cooldown_seconds": max(0, int(RESEND_COOLDOWN_SECONDS - waited)),
    }


class ParticipantRequiredMixin(LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if needs_email_confirmation(request.user):
            return redirect_to_profile_for_email_confirmation(request)
        return super().dispatch(request, *args, **kwargs)
