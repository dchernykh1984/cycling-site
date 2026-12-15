"""Writing an event's timing streams from the site itself (issues #495, #447): the virtual race's and the online
judge's devices write their lines as the chronometers upload theirs, a snapshot a device with a revision that grows
whenever the lines change."""

from datetime import date, datetime

from django.utils import timezone

from calendar_app.models import Competition

_EPOCH = date(1970, 1, 1)


def clock(when: datetime, zone) -> str:
    """'D H:M:S.mmm' as the chronometer writes a moment: D the days since 1970 at the event's place."""
    local = timezone.localtime(when, zone)
    days = (local.date() - _EPOCH).days
    return f"{days} {local.hour}:{local.minute}:{local.second}.{local.microsecond // 1000:03d}"


def writes(event: Competition) -> bool:
    """Whether the site writes the event's timing: live, and keeping its upload token, which never leaves the
    server."""
    return bool(event.upload_token and not event.is_deleted and event.status == Competition.Status.APPROVED)


def stream(model, event: Competition, device_id: str, **key):
    """A device's stream locked for writing, made when it is the first time."""
    row, _created = model.objects.select_for_update().get_or_create(competition=event, device_id=device_id, **key)
    return row


def replace(row, items: list[str]) -> None:
    """The stream's lines replaced, its revision raised, when they differ: a program reads the newer snapshot."""
    if row.items != items:
        row.items = items
        row.client_revision += 1
        row.save(update_fields=["items", "client_revision", "updated_at"])


def one_line(text: str) -> str:
    """A value as a stream's field holds it: on one line, without the fields' separator."""
    return " ".join(str(text).replace("#", " ").split())


def group_name(category) -> str:
    """A rider's group as the start list and the group times name it: their category, else one group for all."""
    return one_line(category.name) if category is not None else "1"
