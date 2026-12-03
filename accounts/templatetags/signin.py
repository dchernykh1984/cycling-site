"""``{% load signin %}``: whose a linked sign-in account is, in allauth's templates."""

from django import template

from accounts.adapters import linked_account

register = template.Library()


@register.filter
def linked_label(account) -> str:
    """The person a linked account is, as the profile's sign-in card names them."""
    return linked_account(account)["label"]
