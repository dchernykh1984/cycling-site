from django import template

from accounts import cabinet
from tracking import keys
from tracking.models import TrackerKey

register = template.Library()


@register.inclusion_tag("tracking/_ride_button.html", takes_context=True)
def ride_with_tracker(context, competition):
    """The event page's "Ride with the tracker" for a member with an entry that may send there (FR-011)."""
    return {"competition": competition, "entries": keys.sending_entries(context["request"].user, competition)}


@register.inclusion_tag("tracking/_cabinet_phones.html", takes_context=True)
def tracker_phones(context):
    """The cabinet's section of the member's tracker phones, each taken back there (R2); none, no section."""
    user = context["request"].user
    phones = TrackerKey.objects.filter(user=user, revoked_at__isnull=True).select_related("registration__competition")
    section = cabinet.Section.TRACKER_PHONES
    return {"phones": list(phones), "section": section, "open": cabinet.is_open(user, section)}
