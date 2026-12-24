from django import template
from django.conf import settings

from accounts import cabinet
from tracking import keys
from tracking.models import TrackerAccount

register = template.Library()


@register.inclusion_tag("tracking/_ride_button.html", takes_context=True)
def ride_with_tracker(context, competition):
    """The event page's "Link the phone to the entry" for a member with an entry that may send there (FR-011)."""
    entries = keys.sending_entries(context["request"].user, competition)
    return {"competition": competition, "entries": entries, "download": settings.TRACKER_APP_DOWNLOAD_URL}


@register.inclusion_tag("tracking/_cabinet_phones.html", takes_context=True)
def tracker_phones(context):
    """The cabinet's section of the member's tracker phones -- each phone signed in to the account, each key an entry
    -- each taken back there (R2); none, no section."""
    user = context["request"].user
    section = cabinet.Section.TRACKER_PHONES
    accounts, phones = list(TrackerAccount.objects.filter(user=user)), keys.still_sending(user)
    return {
        "accounts": accounts,
        "phones": phones,
        "count": len(accounts) + len(phones),
        "section": section,
        "open": cabinet.is_open(user, section),
    }
