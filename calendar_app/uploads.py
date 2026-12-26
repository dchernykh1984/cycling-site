"""Files uploaded as they are picked (the maintainer, 2026-12-02): an event's form sends each file the moment it is
chosen (``POST /api/v1/uploads/``), with its progress shown, and the save names the uploads instead of carrying the
files. Each file is a request of its own, so Cloudflare's 100 MB a request bounds a file, not a save; a form sent
back with a mistake keeps what was uploaded.

The save's request names an upload as ``<field>__upload`` -- ``file_route__upload``, ``materials-2-file__upload``.
``attach`` puts each into the request's files under its field, as though it had been sent with the form, so every
check the form makes holds for it as for a file sent directly; ``consume_on_commit`` lets the uploads go once the
save is committed (the event keeps its own copies). An upload named but no longer there -- another member's, too
old, gone -- refuses the save, so a file is never dropped unseen; but not one of a material the save takes out.
"""

from datetime import timedelta
from functools import partial

from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_noop

from calendar_app import tracks
from calendar_app.models import PendingUpload

#: How long an upload waits for its form to be saved.
PENDING_HOURS = 24
#: The suffix of the field a save names an upload in: ``<file field>__upload``.
SUFFIX = "__upload"
NO_TRACK = gettext_noop("No track was found in this file: the map will draw none.")
GONE = gettext_noop("A file you picked is no longer kept on the site: pick it again.")


def _fresh(user):
    return PendingUpload.objects.filter(user=user, created_at__gte=timezone.now() - timedelta(hours=PENDING_HOURS))


def named(request) -> dict[str, str]:
    """The uploads the request names, by the file field they are for."""
    return {
        key[: -len(SUFFIX)]: value.strip()
        for key, value in request.POST.items()
        if key.endswith(SUFFIX) and value.strip()
    }


def as_file(upload: PendingUpload) -> UploadedFile:
    """The upload as a file sent with the form, marked so the checks of what a request carries leave it out."""
    file = UploadedFile(upload.file.open("rb"), name=upload.name, size=upload.size)
    file.pending = True  # type: ignore[attr-defined]
    return file


def picked(user, key: str) -> PendingUpload | None:
    """The member's own upload ``key``, waiting for its form to be saved, its file on the disk; None for any other."""
    upload = _fresh(user).filter(pk=key).first() if key.isdecimal() else None
    return upload if upload is not None and upload.file.storage.exists(upload.file.name) else None


def attach(request) -> tuple[list[PendingUpload], str | None]:
    """Put the uploads the request names into its files; a file sent directly for a field wins over an upload.
    Returns the uploads attached, and why the save cannot go on when one named is not there -- the others attached all
    the same, or their materials would be told they have no file."""
    attached: list[PendingUpload] = []
    missing = None
    for field, key in named(request).items():
        if field in request.FILES:
            continue
        upload = picked(request.user, key)
        if upload is None:
            if not request.POST.get(f"{field.rpartition('-')[0]}-DELETE"):  # a material taken out needs no file
                missing = _(GONE)
            continue
        request.FILES.setlist(field, [as_file(upload)])
        attached.append(upload)
    return attached, missing


def note(upload: PendingUpload) -> str:
    """What whoever picked the file should know of it, though it is taken: one named as a track holds none, a planner's
    or a device's broken export. A route's PDF is no track by design, and one past what the map reads is not read."""
    if upload.name.rsplit(".", 1)[-1].lower() not in tracks.EXTENSIONS or upload.size > tracks.MAX_BYTES:
        return ""
    try:
        with upload.file.open("rb") as file:
            return "" if tracks.holds_track(file.read()) else _(NO_TRACK)
    except OSError:  # gone from the disk: the save says so (attach)
        return ""


def is_pending(file) -> bool:
    return getattr(file, "pending", False)


def consume_on_commit(uploads) -> None:
    """The uploads a save took leave the disk once it is committed: the event keeps its own copies."""
    for upload in uploads:
        transaction.on_commit(partial(_forget, upload.pk))


def _forget(pk: int) -> None:
    PendingUpload.objects.filter(pk=pk).delete()  # its file goes with it (models)


def prune() -> int:
    """Uploads no form was saved with in PENDING_HOURS leave the disk; how many went."""
    gone, _by_model = PendingUpload.objects.filter(
        created_at__lt=timezone.now() - timedelta(hours=PENDING_HOURS)
    ).delete()  # each file goes with its row (models)
    return gone


def kept_for_page(request) -> list[dict]:
    """The uploads a form sent back names, for the page to show them uploaded again rather than lose them."""
    if not request.user.is_authenticated:
        return []
    wanted = named(request)
    found = {
        str(upload.pk): upload
        for upload in _fresh(request.user).filter(pk__in=[k for k in wanted.values() if k.isdecimal()])
    }
    return [
        {"field": field, "id": key, "name": found[key].name, "size": found[key].size, "note": note(found[key])}
        for field, key in wanted.items()
        if key in found and (field not in request.FILES or is_pending(request.FILES[field]))
    ]
