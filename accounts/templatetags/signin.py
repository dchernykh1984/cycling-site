"""``{% load signin %}``: what allauth's templates need to know of a sign-in."""

from django import template

from accounts.adapters import linked_account
from stats.robots import is_built_in

register = template.Library()


@register.filter
def linked_label(account) -> str:
    """The person a linked account is, as the profile's sign-in card names them."""
    return linked_account(account)["label"]


@register.simple_tag(takes_context=True)
def google_refuses(context) -> bool:
    """Whether Google turns this browser away: since 2021 it signs nobody in from one built into another app
    (disallowed_useragent), and many a reader comes here by a link in a chat."""
    return is_built_in(context["request"].headers.get("User-Agent", ""))
