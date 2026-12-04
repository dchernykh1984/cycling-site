"""A place filter as the calendar's place picker sends it.

The picker (``calendar_app/templates/calendar_app/_filter_multiselect_js.html``, ``chosenPks`` with
``collapseWholeLevels``) sends every level's ticked places, less a lower level whose every place the level above
offers is ticked: that says no more than the level above, and spelling it out overran the request line the server
accepts. The places the filter shows events for are its deepest level (``locations.models.deepest_chosen``).
"""

from dataclasses import dataclass

from django.utils.translation import ngettext

from locations.models import Location, places_seen_by

DEPTHS = range(1, 5)  # country, region, city, venue: the picker's levels
VENUE_DEPTH, CITY_DEPTH = 4, 3
# The most places below the countries a place filter shows events for: past it the picker takes the tick back and says
# so where it was made, and the site keeps no such filter (the maintainer, 2026-12-04: "limit how many boxes can be
# ticked, and say so plainly"). A whole region or country ticked counts as one place; the countries never count, so
# that every country stays one tick away. 100 places, five characters each in the address, keep it well within the
# request line the server accepts.
MAX_FILTER_PLACES = 100


@dataclass(frozen=True)
class PlaceFilter:
    """A place filter: what it sends, level by level, and the places it shows events for -- its deepest level."""

    sent: list[int]
    shown: list[int]
    depth: int  # the shown places'

    @property
    def count(self) -> int:
        """The places below the countries it shows events for."""
        return len(self.shown) if self.depth > 1 else 0

    @property
    def too_many(self) -> bool:
        """Past MAX_FILTER_PLACES places below the countries."""
        return self.count > MAX_FILTER_PLACES

    def grows_past_limit(self, saved: "PlaceFilter") -> bool:
        """Past the limit with more places than the ``saved`` filter: one that takes places off is kept, so a filter
        saved past the limit before it came in can be narrowed -- refused, it held every other change of the profile
        back with it (review, 2026-12-04)."""
        return self.too_many and self.count > saved.count


def place_rows(user=None) -> list[tuple]:
    """The place tree ``user`` sees, as place_filter reads it: (pk, depth, path, is_hidden) of each place."""
    return list(
        Location.objects.filter(is_deleted=False)
        .filter(places_seen_by(user))
        .values_list("pk", "depth", "path", "is_hidden")
    )


def place_filter(ids, user=None, rows=None) -> PlaceFilter:
    """The place filter of ``ids`` as the picker sends it: the places of each level ``user`` sees, but a level below
    the countries whose every place offered under the nearest level above it with a choice is among them. ``rows``:
    the tree (place_rows), read once for two filters."""
    rows = place_rows(user) if rows is None else rows
    wanted = {int(pk) for pk in ids}
    chosen = {depth: [row for row in rows if row[1] == depth and row[0] in wanted] for depth in DEPTHS}
    sent: list[tuple[int, int]] = []
    for depth in DEPTHS:
        if chosen[depth] and not (depth > 1 and _whole(depth, chosen, rows)):
            sent += sorted((row[0], depth) for row in chosen[depth])
    deepest = max((depth for _, depth in sent), default=0)
    return PlaceFilter([pk for pk, _ in sent], [pk for pk, depth in sent if depth == deepest], deepest)


def sent_places(ids, user=None) -> list[int]:
    """The places a filter of ``ids`` sends (place_filter)."""
    return place_filter(ids, user).sent


def _whole(depth, chosen, rows) -> bool:
    """Whether every place the picker offers at ``depth`` is chosen (its ``isWholeLevel``): the places under those
    chosen at the nearest level above with any -- a city's hidden catch-all venue under its own city alone. A level
    open on its own, nothing chosen above it, lists its whole depth and is never whole."""
    above = depth - 1
    while above >= 1 and not chosen[above]:
        above -= 1
    if above < 1:
        return False
    prefixes = {row[2] for row in chosen[above]}
    size = len(next(iter(prefixes)))  # one level's paths are of one length
    offered = {
        row[0]
        for row in rows
        if row[1] == depth
        and row[2][:size] in prefixes
        and not (depth == VENUE_DEPTH and row[3] and above != CITY_DEPTH)
    }
    return bool(offered) and offered <= {row[0] for row in chosen[depth]}


def shown_places(ids, user=None) -> list[Location]:
    """The places a filter of ``ids`` shows events for: the deepest level of what it sends, in the tree's order."""
    return list(Location.objects.filter(pk__in=place_filter(ids, user).shown).order_by("path"))


def too_many_text() -> str:
    """What the picker and the site say of a filter past MAX_FILTER_PLACES, in the reader's language."""
    return ngettext(
        "At most %(count)s place: pick its region or country instead.",
        "At most %(count)s places: pick their region or country instead.",
        MAX_FILTER_PLACES,
    ) % {"count": MAX_FILTER_PLACES}


def too_many_saved_text() -> str:
    """What the calendar says opening on a member's saved filter past MAX_FILTER_PLACES, kept before the limit
    came in."""
    return ngettext(
        "Your saved filter has more than %(count)s place: the calendar opens on every place. "
        "Narrow it in your profile.",
        "Your saved filter has more than %(count)s places: the calendar opens on every place. "
        "Narrow it in your profile.",
        MAX_FILTER_PLACES,
    ) % {"count": MAX_FILTER_PLACES}
