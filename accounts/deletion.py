"""A member deletes their own account (the maintainer, 2026-12-29): at once and for good, as an owner's delete in the
admin does. Each model says itself what goes with it and what stays: its ``on_delete``, its ``pre_delete`` receivers."""

from allauth.account.forms import ReauthenticateForm
from django import forms
from django.contrib.auth import logout
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from accounts import roles


class DeleteAccountForm(ReauthenticateForm):
    """The last question before it: the account's password, wrong ones held to the sign-in's own limit, or a box to tick
    for a member who has none and signs in through Google, GitHub or Strava alone."""

    sure = forms.BooleanField(label=_("I understand that the account and its data cannot be restored"))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        del self.fields["sure" if self.user.has_usable_password() else "password"]
        for name, look in (("password", "form-control"), ("sure", "form-check-input")):
            if name in self.fields:
                self.fields[name].widget.attrs["class"] = look


def refusal(user) -> str:
    """Why ``user`` may not delete their account; empty when they may."""
    if roles.is_last_owner(user):
        return gettext("You are the site's only owner: make somebody else an owner first.")
    return ""


def delete(request) -> None:
    """Delete the account of the member ``request`` comes from, and end their sign-in."""
    request.user.delete()
    logout(request)
