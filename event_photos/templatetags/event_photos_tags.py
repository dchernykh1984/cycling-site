from django import template
from django.urls import reverse

from event_photos.actions import (
    declared_in_force,
    declared_photos,
    declared_summary,
    registration_photos,
    registration_summary,
    with_photos,
)
from event_photos.models import DeclaredBib, ExternalAlbum
from event_photos.permissions import can_manage_albums, can_see_event, looked_after
from event_photos.views import visible_albums
from registrations.models import CompetitionRegistration

register = template.Library()


@register.simple_tag(takes_context=True)
def event_photo_section(context, competition):
    """What the event page offers about its external photo albums."""
    user = context["request"].user
    albums = visible_albums(user, competition)
    from gallery.models import Album

    curated = Album.objects.visible_to(user).filter(competition=competition).exists()
    return {
        "has_any_photos": albums.exists() or curated,
        "can_manage": can_manage_albums(user, competition),
    }


@register.simple_tag(takes_context=True)
def my_race_photos(context):
    """Cards of the personal albums the member looks after -- their own and their members'
    registrations, and the bibs they named themselves -- at events with albums they may see, newest
    first; an album without a single photo has none."""
    user = context["request"].user
    if not user.is_authenticated:
        return []
    events = ExternalAlbum.objects.filter(is_hidden=False).values("competition_id")
    registrations = (
        CompetitionRegistration.objects.filter(looked_after(user), competition_id__in=events, is_rejected=False)
        .select_related("competition", "category")
        .order_by("-competition__date_start", "-pk")
    )
    named = declared_in_force(DeclaredBib.objects.filter(looked_after(user), competition_id__in=events))
    cards = [registration_summary(r) for r in registrations if can_see_event(user, r.competition)]
    cards += [
        declared_summary(d)
        for d in named.select_related("competition", "user").order_by("-competition__date_start", "-pk")
        if can_see_event(user, d.competition)
    ]
    # Sorting is stable: on one day a registration's card keeps its place ahead of a named bib's.
    return sorted(
        with_photos(cards),
        key=lambda card: (card.get("registration") or card["declared"]).competition.date_start,
        reverse=True,
    )


@register.filter
def photos_in(cards) -> int:
    """How many photos the cards of my_race_photos hold together, each once: the number beside the cabinet's section
    (the maintainer, 2026-12-07), which a count of the cards -- the races -- read as photos. A photo of two people the
    member looks after, a coach's group shot, is on both their cards and is one photo."""
    seen: set[int] = set()
    for card in cards:
        photos = (
            registration_photos(card["registration"]) if "registration" in card else declared_photos(card["declared"])
        )
        seen.update(photos.values_list("pk", flat=True))
    return len(seen)


@register.simple_tag
def photo_thumb_url(photo):
    return reverse("event_photos:thumb", args=[photo.album.competition_id, photo.pk, photo.source_sha256[:16]])
