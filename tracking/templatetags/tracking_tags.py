from django import template

from tracking import keys

register = template.Library()


@register.inclusion_tag("tracking/_ride_button.html", takes_context=True)
def ride_with_tracker(context, competition):
    """The event page's "Ride with the tracker" for a member with an entry that may send there (FR-011)."""
    return {"competition": competition, "entries": keys.sending_entries(context["request"].user, competition)}
