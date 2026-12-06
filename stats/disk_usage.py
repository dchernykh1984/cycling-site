"""Who and what takes the media disk (the maintainer, 2026-12-02): the events whose files take the most -- their
documents, route, poster, materials and protocols -- and the people: an event's files count to the member who added
it, whoever uploaded them (the site keeps no uploader per file), with the gallery photos they uploaded and the tracks
of their virtual rides (trainer.tracks; the maintainer, 2026-12-06). Measured on the disk at the moment of asking; a
file missing from it takes nothing."""

from collections import defaultdict

from django.contrib.auth import get_user_model

from accounts.adapters import user_display
from calendar_app import files
from calendar_app.models import Competition, CompetitionMaterial
from gallery.models import Photo
from protocols.models import Protocol, ProtocolVersion
from trainer import tracks
from trainer.models import RideTrack

#: How many events and people each list names (the maintainer, 2026-12-02).
TOP = 50


def _event_files() -> dict[int, list[str]]:
    """Every file the media disk keeps for an event, by the event's id."""
    found: dict[int, list[str]] = defaultdict(list)
    for row in Competition.objects.values_list("pk", *files.UPLOADS):
        found[row[0]] += [name for name in row[1:] if name]
    for rows in (
        CompetitionMaterial.objects.exclude(file="").values_list("competition_id", "file"),
        Protocol.objects.exclude(html_file="").values_list("competition_id", "html_file"),
        ProtocolVersion.objects.exclude(html_file="").values_list("protocol__competition_id", "html_file"),
    ):
        for pk, name in rows:
            found[pk].append(name)
    return found


def tops(limit: int = TOP) -> dict:
    """The events and the people that take the most of the media disk, largest first, in bytes."""
    sizes = {pk: sum(files.size(name) for name in names) for pk, names in _event_files().items()}
    sizes = {pk: taken for pk, taken in sizes.items() if taken}
    events = Competition.objects.filter(pk__in=sizes).only("pk", "title", "is_deleted", "submitted_by_id")
    people: dict[int, int] = defaultdict(int)
    for event in events:
        if event.submitted_by_id:
            people[event.submitted_by_id] += sizes[event.pk]
    for user_id, image, thumbnail in Photo.objects.values_list("uploaded_by_id", "image", "thumbnail"):
        if user_id:
            people[user_id] += files.size(image) + files.size(thumbnail)
    for user_id, ride_id in RideTrack.objects.values_list("ride__user_id", "ride_id"):
        people[user_id] += tracks.size(ride_id)
    ranked_events = sorted(events, key=lambda event: -sizes[event.pk])[:limit]
    ranked_people = sorted((pk for pk in people if people[pk]), key=lambda pk: -people[pk])[:limit]
    users = get_user_model().objects.in_bulk(ranked_people)
    return {
        "events": [
            {"id": event.pk, "title": event.title, "deleted": event.is_deleted, "bytes": sizes[event.pk]}
            for event in ranked_events
        ],
        "people": [
            {"id": pk, "name": user_display(users[pk]), "bytes": people[pk]} for pk in ranked_people if pk in users
        ],
    }
