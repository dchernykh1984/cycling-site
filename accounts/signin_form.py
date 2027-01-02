"""The sign-in form, apart from accounts/forms.py, which may import nothing of allauth."""

from allauth.account import forms as allauth_forms
from allauth.account.utils import passthrough_next_redirect_url
from django.contrib.auth import REDIRECT_FIELD_NAME
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext


class LoginForm(allauth_forms.LoginForm):
    """allauth's, whose "Forgot your password?" keeps the page the sign-in was asked for."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        reset = passthrough_next_redirect_url(self.request, reverse("account_reset_password"), REDIRECT_FIELD_NAME)
        self.fields["password"].help_text = format_html('<a href="{}">{}</a>', reset, gettext("Forgot your password?"))
