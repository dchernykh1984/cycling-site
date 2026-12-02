"""The files an event keeps on the media disk, and what becomes of them (the maintainer, 2026-12-02).

- A file the event form replaces with another leaves the disk once the save is committed.
- A deleted event stays a row (the import agents' key against proposing it again), and its files leave the disk at
  once: its documents, route, poster, materials and protocols. Nothing links to them any more.
- A participant's event keeps at most EVENT_FILES_PARTICIPANT_MAX_MB of files: a save that would take it past and
  adds bytes is refused; and a participant uploads at most EVENT_FILES_PARTICIPANT_DAILY_MB in any 24 hours, replaced
  files included. An organizer has neither cap (accounts.roles.EVENT_FILES_UNCAPPED).
"""

from datetime import timedelta
from functools import partial

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext as _

from accounts import roles
from calendar_app.models import EventUpload

#: The event's own file fields: its documents, its route and its poster.
UPLOADS = ("file_announcement", "file_route", "file_regulations", "file_results", "preview_image")

MB = 1024 * 1024
#: The window of a participant's daily cap: the last 24 hours, so no midnight lets twice the cap through at once.
DAY = timedelta(days=1)


def size(name: str) -> int:
    """A stored file's bytes; one missing from the disk takes none."""
    try:
        return default_storage.size(name) if name else 0
    except OSError:
        return 0


def forget_on_commit(names) -> None:
    """These files leave the disk once the transaction they were let go in is committed."""
    for name in filter(None, names):
        transaction.on_commit(partial(default_storage.delete, name))


def replaced(comp, cleaned) -> list[str]:
    """The event's files the form's uploads take the place of."""
    return [getattr(comp, field).name for field in UPLOADS if cleaned.get(field) and getattr(comp, field)]


def delete_event(comp) -> None:
    """Delete an event: the row stays, marked deleted; every file it kept leaves the disk once that is committed."""
    from calendar_app.models import CompetitionMaterial
    from protocols.models import Protocol, ProtocolVersion

    with transaction.atomic():
        names = [getattr(comp, field).name for field in UPLOADS]
        materials = CompetitionMaterial.objects.filter(competition=comp).exclude(file="")
        protocols = Protocol.objects.filter(competition=comp).exclude(html_file="")
        versions = ProtocolVersion.objects.filter(protocol__competition=comp).exclude(html_file="")
        names += list(materials.values_list("file", flat=True))
        names += list(protocols.values_list("html_file", flat=True))
        names += list(versions.values_list("html_file", flat=True))
        materials.update(file="")
        protocols.update(html_file="")
        versions.update(html_file="")
        for field in UPLOADS:
            setattr(comp, field, "")
        comp.is_deleted = True
        comp.save(update_fields=["is_deleted", *UPLOADS])
        forget_on_commit(names)


def _kept_after(comp, cleaned, formset) -> int:
    """The bytes the event's files would take after this save: each of its own the new upload or the one it keeps,
    and its materials as the formset leaves them -- a row removed or given another file counts as it ends up."""
    total = 0
    for field in UPLOADS:
        upload = cleaned.get(field)
        total += upload.size if upload else size(getattr(comp, field).name) if comp else 0
    if comp is None:
        return total
    if formset is None or not formset.is_bound:
        return total + sum(size(name) for name in comp.materials.exclude(file="").values_list("file", flat=True))
    for form in formset.forms:
        if form in formset.deleted_forms or not form.cleaned_data:
            continue
        upload = form.files.get(form.add_prefix("file"))
        if upload:
            total += upload.size
        elif form.instance.pk and form.instance.file and not getattr(form, "dropped", None):
            total += size(form.instance.file.name)
    return total


def _kept_now(comp) -> int:
    """The bytes the event's files take as it is stored: its own and its materials'."""
    if comp is None:
        return 0
    names = [getattr(comp, field).name for field in UPLOADS]
    return sum(map(size, names + list(comp.materials.exclude(file="").values_list("file", flat=True))))


def uploaded_in_a_day(user) -> int:
    """The bytes the member uploaded through the event forms in the last 24 hours."""
    since = timezone.now() - DAY
    return EventUpload.objects.filter(user=user, at__gte=since).aggregate(total=Sum("bytes"))["total"] or 0


def record_uploads(user, uploaded) -> None:
    """One save's uploads, kept for the daily cap; what is older than two days goes."""
    total = sum(upload.size or 0 for upload in uploaded.values())
    if not total or not user.is_authenticated:
        return
    EventUpload.objects.create(user=user, bytes=total)
    EventUpload.objects.filter(at__lt=timezone.now() - 2 * DAY).delete()


def participant_refusal(user, comp, cleaned, formset=None, uploaded: int = 0) -> str | None:
    """Why this save would take a participant past a cap; None when it does not, or for an organizer and above.

    The event's: only a save that adds bytes is refused -- an event already past the cap, an organizer's upload or
    files from before it, still takes its author's corrections and a smaller file. The day's: the ``uploaded``
    bytes of this save on top of the last 24 hours'.
    """
    if roles.at_least(user, roles.EVENT_FILES_UNCAPPED):
        return None
    limit = settings.EVENT_FILES_PARTICIPANT_MAX_MB
    total = _kept_after(comp, cleaned, formset)
    if total > limit * MB and total > _kept_now(comp):
        return _(
            "An event added by a participant keeps at most %(limit)s MB of files; after this save it would keep "
            "%(total)s MB. Remove or replace a file, or ask an organizer to add it."
        ) % {"limit": limit, "total": -(-total // MB)}
    daily = settings.EVENT_FILES_PARTICIPANT_DAILY_MB
    in_a_day = uploaded_in_a_day(user) + uploaded if uploaded else 0
    if in_a_day > daily * MB:
        return _(
            "A participant uploads at most %(limit)s MB of files in a day; with these it would be %(total)s MB in "
            "the last 24 hours. Try again later, or ask an organizer to add them."
        ) % {"limit": daily, "total": -(-in_a_day // MB)}
    return None
