"""A place filter as the calendar's place picker sends it.

The picker (``calendar_app/templates/calendar_app/_filter_multiselect_js.html``, ``chosenPks`` with
``collapseWholeLevels``) sends every level's ticked places, less a lower level whose every place the level above
offers is ticked: that says no more than the level above, and spelling it out overran the request line the server
accepts. The places the filter shows events for are its deepest level (``locations.models.deepest_chosen``).
"""

from locations.models import Location, places_seen_by

DEPTHS = range(1, 5)  # country, region, city, venue: the picker's levels
VENUE_DEPTH, CITY_DEPTH = 4, 3


def sent_places(ids, user=None) -> list[int]:
    """The places among ``ids`` a place filter sends, level by level: those of each level ``user`` sees, but a level
    below the countries whose every place offered under the nearest level above it with a choice is among them."""
    rows = list(
        Location.objects.filter(is_deleted=False)
        .filter(places_seen_by(user))
        .values_list("pk", "depth", "path", "is_hidden")
    )
    wanted = {int(pk) for pk in ids}
    chosen = {depth: [row for row in rows if row[1] == depth and row[0] in wanted] for depth in DEPTHS}
    sent: list[int] = []
    for depth in DEPTHS:
        if chosen[depth] and not (depth > 1 and _whole(depth, chosen, rows)):
            sent += sorted(row[0] for row in chosen[depth])
    return sent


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
    nodes = list(Location.objects.filter(pk__in=sent_places(ids, user)).order_by("path"))
    deepest = max((node.depth for node in nodes), default=0)
    return [node for node in nodes if node.depth == deepest]
