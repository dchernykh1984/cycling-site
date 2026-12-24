"""Files uploaded as they are picked on an event's form (calendar_app.uploads; the maintainer, 2026-12-02).

``POST /uploads/`` takes one file and keeps it, unseen, until a save of the event's form names it as
``<field>__upload`` -- the page does that, showing the upload's progress -- or for 24 hours. The checks a file meets
on the form are met here at once: its kind, EVENT_FILE_MAX_MB, the media disk's reserve and a participant's day.
"""

from http import HTTPStatus
from typing import Literal

from django.conf import settings
from django.utils import translation
from ninja import File, Form, Router, Schema, Status
from ninja.errors import HttpError
from ninja.files import UploadedFile

from api.auth import member_auth
from calendar_app import files, tracks, uploads
from calendar_app.forms import DOCUMENT_EXTENSIONS, too_large
from calendar_app.models import PendingUpload
from cycling_site.storage import NO_ROOM, has_room

router = Router(tags=["uploads"])


class UploadOut(Schema):
    id: int
    name: str
    size: int
    note: str  # what whoever picked it should know, though the file is taken: no track found in a track's file


def _refusal(file) -> str | None:
    """Why the file cannot be one of an event's, said in the language asked for."""
    extension = file.name.rsplit(".", 1)[-1].lower() if "." in (file.name or "") else ""
    allowed = DOCUMENT_EXTENSIONS | tracks.EXTENSIONS
    if extension not in allowed:
        return translation.gettext("Unsupported file type. Allowed: %(allowed)s.") % {
            "allowed": ", ".join(sorted(allowed))
        }
    if (file.size or 0) > settings.EVENT_FILE_MAX_MB * files.MB:
        return too_large()
    return None


@router.post("/", response={HTTPStatus.CREATED: UploadOut}, auth=member_auth, summary="Upload a file for an event")
def upload(
    request,
    file: UploadedFile = File(...),  # noqa: B008
    language: Literal["ru", "kk", "en"] | None = Form(None),
):
    """One file an event's form will name when it is saved (`<field>__upload`): any kind an event keeps, at most
    EVENT_FILE_MAX_MB. A participant's upload counts to their day at once. 422 with the reason when it cannot be
    kept, 507 when the disk has no room; kept 24 hours unless a save takes it. The reasons, and the ``note`` on a file
    taken all the same, come in ``language``, the site's own by default."""
    user, size = request.auth, file.size or 0
    with translation.override(language or settings.LANGUAGE_CODE):
        refusal = _refusal(file) or files.day_refusal(user, size)
        if refusal:
            raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, refusal)
        if not has_room(size):
            raise HttpError(HTTPStatus.INSUFFICIENT_STORAGE, translation.gettext(NO_ROOM))
    uploads.prune()
    kept = PendingUpload(user=user, name=(file.name or "file")[:255], size=size)
    kept.file.save(file.name or "file", file, save=True)
    files.record_uploads(user, size)
    with translation.override(language or settings.LANGUAGE_CODE):
        note = uploads.note(kept)
    return Status(HTTPStatus.CREATED, {"id": kept.pk, "name": kept.name, "size": kept.size, "note": note})


@router.delete(
    "/{upload_id}", response={HTTPStatus.NO_CONTENT: None}, auth=member_auth, summary="Take back a file uploaded"
)
def take_back(request, upload_id: int):
    """One's own upload, picked by mistake or replaced: it leaves the disk. Another's answers 404."""
    kept = PendingUpload.objects.filter(pk=upload_id, user=request.auth).first()
    if kept is None:
        raise HttpError(HTTPStatus.NOT_FOUND, "No such upload")
    kept.delete()  # its file goes with it (calendar_app.models)
    return Status(HTTPStatus.NO_CONTENT, None)
