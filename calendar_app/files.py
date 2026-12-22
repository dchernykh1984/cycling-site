"""The files an event keeps on the media disk, and what becomes of them (the maintainer, 2026-12-02).

- A file the event form replaces with another leaves the disk once the save is committed.
- A deleted event stays a row (the import agents' key against proposing it again), and its files leave the disk at
  once: its documents, route, poster, materials and protocols. Nothing links to them any more.
- A repeat keeps its original's files rather than writing them again (calendar_app.repeat, issue #613), so one
  stored file may be named by several events: it leaves the disk only when none of them names it any more.
- A participant's event keeps at most EVENT_FILES_PARTICIPANT_MAX_MB of files: a save that would take it past and
  adds bytes is refused; and a participant uploads at most EVENT_FILES_PARTICIPANT_DAILY_MB in any 24 hours, replaced
  files included. An organizer has neither cap (accounts.roles.EVENT_FILES_UNCAPPED).
"""

from datetime import timedelta
from functools import partial

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from accounts import roles
from calendar_app.models import Competition, EventUpload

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


def still_named(names) -> set[str]:
    """Those of ``names`` some event's own file field names: a repeat keeps its original's files (issue #613)."""
    names = {name for name in names if name}
    if not names:
        return set()
    by_any = Q()
    for field in UPLOADS:
        by_any |= Q(**{f"{field}__in": names})
    named: set[str] = set()
    for row in Competition.objects.filter(by_any).values_list(*UPLOADS):
        named.update(name for name in row if name in names)
    return named


def _let_go(names: list[str]) -> None:
    """Take off the disk those of ``names`` no event names any more."""
    kept = still_named(names)
    for name in names:
        if name not in kept:
            default_storage.delete(name)


def forget_on_commit(names) -> None:
    """These files leave the disk once the transaction they were let go in is committed -- each that no event names
    then. Asked after the commit, so an event that took one meanwhile -- a repeat reads its original's files under the
    original's row lock, which the save letting them go holds -- is seen, and keeps it."""
    names = [name for name in names if name]
    if names:
        transaction.on_commit(partial(_let_go, names))


def replaced(comp, cleaned) -> list[str]:
    """The event's files the form's uploads take the place of, and those it takes away (``False``)."""
    return [
        getattr(comp, field).name
        for field in UPLOADS
        if (cleaned.get(field) or cleaned.get(field) is False) and getattr(comp, field)
    ]


def delete_event(comp) -> None:
    """Delete an event: the row stays, marked deleted; every file it kept leaves the disk once that is committed, but
    one another event names -- a repeat's, or the original a repeat took it from -- which stays theirs. Its virtual
    rides and races are cancelled with it: a ride and its event are one (specs/716-invite-only-virtual-rides)."""
    from calendar_app.models import CompetitionMaterial
    from protocols.models import Protocol, ProtocolVersion
    from trainer.models import GroupRide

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
        rides = Q(competition=comp) | Q(pk=comp.virtual_ride) if comp.virtual_ride else Q(competition=comp)
        GroupRide.objects.filter(rides, cancelled=False).update(cancelled=True)
        forget_on_commit(names)


def _kept_after(comp, cleaned, formset) -> int:
    """The bytes the event's files would take after this save: each of its own the new upload or the one it keeps,
    and its materials as the formset leaves them -- a row removed or given another file counts as it ends up."""
    total = 0
    for field in UPLOADS:
        upload = cleaned.get(field)
        if upload is False:  # taken away
            continue
        total += upload.size if upload else size(getattr(comp, field).name) if comp else 0
    if comp is None:
        return total
    if formset is None or not formset.is_bound:
        return total + sum(size(name) for name in comp.materials.exclude(file="").values_list("file", flat=True))
    for form in formset.forms:
        if form in formset.deleted_forms or not form.cleaned_data:
            continue
        upload = form.files.get(form.add_prefix("file"))  # one uploaded as it was picked too (calendar_app.uploads)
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


def _up(nbytes: int) -> int:
    """Bytes as whole MB, rounded up: a refusal never says less than the save would take."""
    return -(-nbytes // MB)


def _frees(user) -> list[tuple[int, int]]:
    """The member's uploads of the last 24 hours as (seconds until it stops counting, bytes), soonest first."""
    now = timezone.now()
    rows = EventUpload.objects.filter(user=user, at__gte=now - DAY).order_by("at").values_list("at", "bytes")
    return [(max(0, int((at + DAY - now).total_seconds())), nbytes) for at, nbytes in rows]


def wait_for(frees, adding: int, cap: int) -> int | None:
    """Seconds until ``adding`` more bytes fit the day's ``cap``: 0 now, None never (they alone are more)."""
    if adding > cap:
        return None
    used = sum(nbytes for _seconds, nbytes in frees)
    for seconds, nbytes in [(0, 0), *frees]:
        used -= nbytes
        if used + adding <= cap:
            return seconds
    return 0


def wait_text(seconds: int) -> str:
    hours, minutes = divmod(max(1, -(-seconds // 60)), 60)
    if hours:
        return _("%(hours)s h %(minutes)s min") % {"hours": hours, "minutes": minutes}
    return _("%(minutes)s min") % {"minutes": minutes}


def event_text(total) -> str:
    """The event's cap, said to the participant; ``total`` is MB, or a placeholder the page fills in."""
    return _(
        "You can keep at most %(limit)s MB of files in an event; after this save it would hold %(total)s MB. Remove "
        "or replace a file, or ask an organizer to add it."
    ) % {"limit": settings.EVENT_FILES_PARTICIPANT_MAX_MB, "total": total}


def day_text(total, wait) -> str:
    return _(
        "You can upload at most %(limit)s MB of files in a day; with these it would be %(total)s MB in the last "
        "24 hours. You can upload them in %(wait)s, or ask an organizer to add them."
    ) % {"limit": settings.EVENT_FILES_PARTICIPANT_DAILY_MB, "total": total, "wait": wait}


def day_too_big_text(total) -> str:
    return _(
        "You can upload at most %(limit)s MB of files in a day, and these alone take %(total)s MB. Save fewer at "
        "once, or ask an organizer to add them."
    ) % {"limit": settings.EVENT_FILES_PARTICIPANT_DAILY_MB, "total": total}


def sent_with(files) -> int:
    """The bytes a request carried itself: an upload made as it was picked (calendar_app.uploads) was counted then."""
    return sum(file.size or 0 for file in files.values() if not getattr(file, "pending", False))


def record_uploads(user, uploaded) -> None:
    """Bytes uploaded -- a request's own files, or a number -- kept for the daily cap; older than two days go."""
    total = uploaded if isinstance(uploaded, int) else sent_with(uploaded)
    if not total or not user.is_authenticated:
        return
    EventUpload.objects.create(user=user, bytes=total)
    EventUpload.objects.filter(at__lt=timezone.now() - 2 * DAY).delete()


def day_refusal(user, adding: int) -> str | None:
    """Why ``adding`` more bytes would take a participant past the day's cap, with when they would fit; None when
    they fit, and for an organizer and above."""
    if not adding or roles.at_least(user, roles.EVENT_FILES_UNCAPPED):
        return None
    frees, cap = _frees(user), settings.EVENT_FILES_PARTICIPANT_DAILY_MB * MB
    in_a_day = sum(nbytes for _seconds, nbytes in frees) + adding
    if in_a_day <= cap:
        return None
    wait = wait_for(frees, adding, cap)
    return day_too_big_text(_up(adding)) if wait is None else day_text(_up(in_a_day), wait_text(wait))


def participant_refusal(user, comp, cleaned, formset=None, uploaded: int = 0) -> str | None:
    """Why this save would take a participant past a cap; None when it does not, or for an organizer and above.

    The event's: only a save that adds bytes is refused -- an event already past the cap, an organizer's upload or
    files from before it, still takes its author's corrections and a smaller file. The day's: the ``uploaded``
    bytes of this save on top of the last 24 hours', with when they would fit.
    """
    if roles.at_least(user, roles.EVENT_FILES_UNCAPPED):
        return None
    total = _kept_after(comp, cleaned, formset)
    if total > settings.EVENT_FILES_PARTICIPANT_MAX_MB * MB and total > _kept_now(comp):
        return event_text(_up(total))
    return day_refusal(user, uploaded)


def room(user, comp) -> dict | None:
    """What a participant may still add, for the page's line and its check before sending; None for an organizer
    and above. Bytes, the files kept now by field and by material, and when the day's uploads stop counting."""
    if not user.is_authenticated or roles.at_least(user, roles.EVENT_FILES_UNCAPPED):
        return None
    frees = _frees(user)
    kept = {field: size(getattr(comp, field).name) for field in UPLOADS} if comp else {}
    materials = (
        {str(pk): size(name) for pk, name in comp.materials.exclude(file="").values_list("pk", "file")} if comp else {}
    )
    return {
        "event_cap": settings.EVENT_FILES_PARTICIPANT_MAX_MB * MB,
        "event_kept": sum(kept.values()) + sum(materials.values()),
        "kept": kept,
        "materials": materials,
        "day_cap": settings.EVENT_FILES_PARTICIPANT_DAILY_MB * MB,
        "frees": frees,
    }
