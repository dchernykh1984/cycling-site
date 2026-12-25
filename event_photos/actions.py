"""What the pages and the API both do with event photos; neither carries its own copy of the rules."""

import hashlib
from datetime import timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import BoundedSemaphore

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Exists, IntegerField, OuterRef, Q, QuerySet, Subquery
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.translation import gettext_lazy, gettext_noop

from accounts import virtual_members
from cycling_site.storage import has_room
from event_photos import index as index_module
from event_photos.dropbox import DropboxError, get_adapter, open_url
from event_photos.models import (
    FILE_URL_MAX_LENGTH,
    BibObservation,
    DeclaredBib,
    ExternalAlbum,
    IndexedPhoto,
    IssuedBib,
    PhotoDecision,
    PhotoDecisionEvent,
)

INDEX_FILE = "photo-index.v1.json"
# A bib the index found on a photo, accepted or not yet; a rider's answer about a photo.
_FOUND = (BibObservation.State.ACCEPTED, BibObservation.State.CANDIDATE)
_DECIDED = (PhotoDecision.State.ME, PhotoDecision.State.NOT_ME)
# Web threads that may wait on Dropbox at once -- for a thumbnail or a photo's address -- out of four.
_STORAGE_SLOTS = BoundedSemaphore(2)


class ImportFailedError(Exception):
    pass


#: What a Dropbox refusal's first word in ``last_error`` -- the API's -- says to a person, and what to do.
_IMPORT_ERROR_WORDS = {
    "not-found": gettext_lazy(
        "Dropbox finds no folder at this link, or no index in it yet: check the link and run the indexer."
    ),
    "forbidden": gettext_lazy("Dropbox does not let the site in: share the folder with anyone who has the link."),
    "invalid-link": gettext_lazy("Dropbox does not take this link: copy the folder's shared link again."),
    "throttled": gettext_lazy("Dropbox asks to wait: try again in a few minutes."),
    "unavailable": gettext_lazy("Dropbox did not answer: try again in a few minutes."),
    "too-large": gettext_lazy("photo-index.v1.json is too big for the site."),
}


def import_error_words(last_error: str) -> str:
    """``last_error`` for a page; an index's own mistake stays as it is, its field named as the guide names it."""
    return str(_IMPORT_ERROR_WORDS.get(last_error.partition(":")[0], last_error))


# -- import ----------------------------------------------------------------------------------------


def import_album(album: ExternalAlbum, user) -> bool:
    """Read the folder's index and publish it; False when it was already the published snapshot.

    Reading and checking happen outside the transaction; the revision is compared again under the
    album's row lock, so of two imports racing the older snapshot can never land last. Any failure
    leaves the last published state and records the reason on the album.
    """
    try:
        raw = get_adapter().read_file(album.folder_url, INDEX_FILE)
        parsed = index_module.parse(raw, hashlib.sha256(raw).hexdigest())
        return _publish(album.pk, parsed, user)
    except (DropboxError, index_module.IndexValidationError, ImportFailedError) as exc:
        ExternalAlbum.objects.filter(pk=album.pk).update(last_error=str(exc)[:1000])
        album.last_error = str(exc)[:1000]
        raise ImportFailedError(str(exc)) from exc


def _publish(album_pk: int, parsed: index_module.Index, user) -> bool:
    stale_thumbs: list[str] = []
    with transaction.atomic():
        album = ExternalAlbum.objects.select_for_update().get(pk=album_pk)
        if album.album_uuid and album.album_uuid != parsed.album_uuid:
            raise ImportFailedError("album_id: this folder's index names a different album than before")
        taken = ExternalAlbum.objects.filter(album_uuid=parsed.album_uuid).exclude(pk=album.pk).first()
        if taken is not None:
            raise ImportFailedError(f'album_id: already connected as "{taken.title}" ({taken.competition})')
        existing = {p.photo_uuid: p for p in album.photos.all()}
        live = {u for u, p in existing.items() if p.in_index}
        if not index_module.check_successor(parsed, revision=album.revision, sha256=album.index_sha256, live=live):
            ExternalAlbum.objects.filter(pk=album.pk).update(last_error="")  # read well: a failure before is over
            return False
        to_create: list[IndexedPhoto] = []
        to_update: list[IndexedPhoto] = []
        for item in parsed.photos:
            row = existing.get(item.uuid) or IndexedPhoto(album=album, photo_uuid=item.uuid)
            new_source = item.preview_sha256 or item.original_sha256
            if row.thumb_file and row.thumb_source_sha256 != new_source:
                stale_thumbs.append(row.thumb_file)
                row.thumb_file, row.thumb_source_sha256 = "", ""
            if row.original_path != item.original_path:
                row.file_url = ""  # Dropbox's address named the old path
            row.original_path = item.original_path
            row.original_sha256 = item.original_sha256
            row.original_bytes = item.original_bytes
            row.original_view_url = item.original_view_url
            row.preview_path = item.preview_path
            row.preview_sha256 = item.preview_sha256
            row.processing_state = item.processing_state
            row.in_index = True
            (to_update if row.pk else to_create).append(row)
        for uuid_ in parsed.removed & set(existing):
            existing[uuid_].in_index = False
            to_update.append(existing[uuid_])
        IndexedPhoto.objects.bulk_create(to_create, batch_size=500)
        fields = [
            "original_path",
            "original_sha256",
            "original_bytes",
            "original_view_url",
            "preview_path",
            "preview_sha256",
            "processing_state",
            "in_index",
            "thumb_file",
            "thumb_source_sha256",
            "file_url",
        ]
        IndexedPhoto.objects.bulk_update(to_update, fields, batch_size=500)
        by_uuid = {p.photo_uuid: p for p in album.photos.all()}
        BibObservation.objects.filter(photo__album=album).delete()
        BibObservation.objects.bulk_create(
            [
                BibObservation(
                    photo=by_uuid[item.uuid], value=b.value, state=b.state, method=b.method, confidence=b.confidence
                )
                for item in parsed.photos
                for b in item.bibs
            ],
            batch_size=1000,
        )
        album.album_uuid = parsed.album_uuid
        album.revision = parsed.revision
        album.index_sha256 = parsed.sha256
        album.inventory_complete = parsed.inventory_complete
        album.photo_count = len(parsed.photos)
        album.processed_count = sum(p.processing_state == "processed" for p in parsed.photos)
        album.imported_at = timezone.now()
        album.imported_by = user if getattr(user, "is_authenticated", False) else None
        album.last_error = ""
        album.save()
        transaction.on_commit(lambda: _delete_thumbs(stale_thumbs))
    return True


# -- thumbnails ------------------------------------------------------------------------------------


def _thumb_root() -> Path:
    return Path(settings.MEDIA_ROOT) / settings.PRIVATE_MEDIA_PREFIX / "event_photos"


def _delete_thumbs(names: list[str]) -> None:
    for name in names:
        (_thumb_root() / name).unlink(missing_ok=True)


def thumbnail_path(photo: IndexedPhoto) -> Path:
    """The site's copy of a photo's thumbnail, fetched from Dropbox the first time it is asked for.

    Named by the site's own ids and the source digest, never by ids taken from an index; attached only
    while that digest is still the photo's, so a fetch racing a newer import cannot stick.
    """
    source = photo.source_sha256
    if photo.thumb_file and photo.thumb_source_sha256 == source:
        path = _thumb_root() / photo.thumb_file
        if path.exists():
            return path
    if photo.needs_preview:
        raise DropboxError("unsupported", "the original is too big for a Dropbox thumbnail and has no preview")
    name = f"{photo.album_id}/{photo.pk}-{source[:16]}.jpg"
    path = _thumb_root() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    # Before the download: browsers retry a refusal, and each retry would fetch the thumbnail again.
    if not has_room(0):
        raise DropboxError("unavailable", "no disk space left for thumbnails")
    # Never let external storage occupy all four web threads, including for API callers.
    if not _STORAGE_SLOTS.acquire(blocking=False):
        raise DropboxError("busy", retry_after=1)
    try:
        data = get_adapter().thumbnail(photo.album.folder_url, photo.preview_path or photo.original_path)
    finally:
        _STORAGE_SLOTS.release()
    # the media disk's reserve holds for thumbnails too (cycling_site.storage): this one is written by hand
    if not has_room(len(data)):
        raise DropboxError("unavailable", "no disk space left for thumbnails")
    # Other web threads may already be reading this name: publish only a complete image.
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            temporary.write(data)
            temporary.close()
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)
    IndexedPhoto.objects.filter(
        pk=photo.pk, preview_sha256=photo.preview_sha256, original_sha256=photo.original_sha256
    ).update(thumb_file=name, thumb_source_sha256=source)
    return path


def file_url(photo: IndexedPhoto) -> str:
    """Where one photo opens as itself: Dropbox's own address for the file, asked for on its first open
    and kept. While Dropbox cannot be asked -- or both storage slots are busy -- the folder's preview
    address, as before."""
    if photo.original_view_url or photo.file_url:
        return open_url(photo)
    if not _STORAGE_SLOTS.acquire(blocking=False):
        return open_url(photo)
    try:
        url = get_adapter().file_url(photo.album.folder_url, photo.original_path)
    except DropboxError:
        return open_url(photo)
    finally:
        _STORAGE_SLOTS.release()
    if len(url) <= FILE_URL_MAX_LENGTH:
        # Kept only while the index still has the file where Dropbox was asked about it.
        IndexedPhoto.objects.filter(pk=photo.pk, original_path=photo.original_path).update(file_url=url)
    return url


def set_photo_hidden(photo: IndexedPhoto, hidden: bool) -> None:
    IndexedPhoto.objects.filter(pk=photo.pk).update(is_hidden=hidden)


# -- matches ---------------------------------------------------------------------------------------


def visible_photos(album_qs) -> QuerySet:
    return IndexedPhoto.objects.filter(album__in=album_qs, in_index=True, is_hidden=False, album__is_hidden=False)


def album_photos(album, *, include_hidden: bool = False) -> QuerySet:
    """An album's inventory, including hidden photos only for its managers."""
    if include_hidden:
        return album.photos.filter(in_index=True)
    return visible_photos(ExternalAlbum.objects.filter(pk=album.pk))


def with_shown_counts(albums, *, include_hidden: bool = False) -> QuerySet:
    """The albums with ``shown_count``, how many photos ``album_photos`` gives of each, asked in their one query."""
    shown = Q(photos__in_index=True) if include_hidden else Q(photos__in_index=True, photos__is_hidden=False)
    return albums.annotate(shown_count=Count("photos", filter=shown))


def registration_bibs(registration) -> list[str]:
    """The bibs a registration holds; none while they are in conflict."""
    return list(
        IssuedBib.objects.filter(registration=registration)
        .exclude(state=IssuedBib.State.CONFLICT)
        .values_list("bib", flat=True)
    )


def registration_photos(registration) -> QuerySet:
    """A registration's album: its bibs' accepted matches and candidates, plus its own "this is me",
    minus its own "not me". Annotated with ``confirmed``."""
    return _bib_album(registration.competition_id, registration_bibs(registration), registration)


def _bib_album(competition_id, bibs, registration=None) -> QuerySet:
    """The photos of ``bibs`` at the event -- accepted matches and candidates, confirmed first -- and,
    for a registration, its own marks on top: its "this is me" in, its "not me" out."""
    found = Q(bibs__value__in=bibs, bibs__state__in=_FOUND)
    confirmed: Exists | Q = Exists(
        BibObservation.objects.filter(photo=OuterRef("pk"), value__in=bibs, state=BibObservation.State.ACCEPTED)
    )
    photos = visible_photos(ExternalAlbum.objects.filter(competition_id=competition_id))
    if registration is not None:
        mine = PhotoDecision.objects.filter(registration=registration, photo=OuterRef("pk"))
        found |= Q(decisions__registration=registration, decisions__state=PhotoDecision.State.ME)
        photos = photos.exclude(Exists(mine.filter(state=PhotoDecision.State.NOT_ME)))
        confirmed = Exists(mine.filter(state=PhotoDecision.State.ME)) | confirmed
    return photos.filter(found).annotate(confirmed=confirmed).distinct().order_by("-confirmed", "original_path", "pk")


def registration_summary(registration) -> dict:
    """What a registration's photo card shows: its bibs, my counts, a cover from my own photos,
    and a state while there is nothing to show yet. Database only -- no call to Dropbox. The bibs and the photos are
    read once each: a coach's cabinet draws a card for every entry of everybody they look after."""
    issued = list(IssuedBib.objects.filter(registration=registration).values_list("bib", "state"))
    bibs = [bib for bib, state in issued if state != IssuedBib.State.CONFLICT]
    summary = _album_summary(_bib_album(registration.competition_id, bibs, registration), registration.competition_id)
    if issued and not bibs:
        state = "conflict"
    elif not bibs:
        state = "no-bib"
    elif any(state == IssuedBib.State.REVIEW for _bib, state in issued):
        state = "review"
    elif summary["indexing"]:
        state = "indexing"
    else:
        state = "ready"
    return {"registration": registration, "bibs": bibs, **summary, "state": state}


def _album_summary(photos, competition_id) -> dict:
    """A personal album's counts, its photos' ids, a cover from its confirmed photos that can be thumbnailed, and
    whether the event's albums are still being indexed."""
    mine = list(photos.select_related("album"))
    confirmed = [photo for photo in mine if photo.confirmed]
    albums = ExternalAlbum.objects.filter(
        competition_id=competition_id, is_hidden=False, imported_at__isnull=False
    )  # one never read has no photos to wait for
    return {
        "count": len(mine),
        "photo_ids": [photo.pk for photo in mine],
        "confirmed": len(confirmed),
        "to_check": len(mine) - len(confirmed),
        "cover": next((photo for photo in confirmed if not photo.needs_preview), None),
        "indexing": any(not a.inventory_complete or a.processed_count < a.photo_count for a in albums),
    }


def bib_photos(competition, bib: str) -> QuerySet:
    """Event search by bib: accepted matches and "this is me" of a registration holding the bib, less
    the photos every registration holding it marked "not me" (a team-mate's mark never hides it)."""
    bib = index_module.normalize_bib(bib)
    holders = list(
        IssuedBib.objects.filter(competition=competition, bib=bib)
        .exclude(state=IssuedBib.State.CONFLICT)
        .values_list("registration_id", flat=True)
    )
    albums = ExternalAlbum.objects.filter(competition=competition)
    qs = visible_photos(albums).filter(
        Q(bibs__value=bib, bibs__state=BibObservation.State.ACCEPTED)
        | Q(decisions__registration_id__in=holders, decisions__state=PhotoDecision.State.ME)
    )
    if holders:
        rejections = (
            PhotoDecision.objects.filter(
                photo=OuterRef("pk"), registration_id__in=holders, state=PhotoDecision.State.NOT_ME
            )
            .values("photo")
            .annotate(n=Count("pk"))
            .values("n")
        )
        qs = qs.annotate(rejections=Coalesce(Subquery(rejections, output_field=IntegerField()), 0)).exclude(
            rejections=len(holders)
        )
    return qs.distinct().order_by("original_path", "pk")


# -- a bib the member names ------------------------------------------------------------------------


def _bound_to_members(**where) -> QuerySet:
    """Bibs the start lists bound to members' own registrations, in dispute or not."""
    return IssuedBib.objects.filter(registration__is_rejected=False, **where)


def _whose_registration(person) -> dict:
    """The registrations of ``person``, an account or a person without one (issue #438)."""
    return {f"registration__{field}": value for field, value in virtual_members.who(person).items()}


def has_bound_bib(person, competition) -> bool:
    """Whether the start lists bound a bib, even one in dispute, to the person's own registration at the
    event: then the site has their bib, and nobody names one for them."""
    return _bound_to_members(competition=competition, **_whose_registration(person)).exists()


def without_bound_bib(people: QuerySet, competition) -> QuerySet:
    """Those of ``people`` -- persons without an account -- the start lists bound no bib to at the event:
    ``has_bound_bib`` for many at once, in one query."""
    return people.exclude(
        Exists(_bound_to_members(competition=competition, registration__virtual_member=OuterRef("pk")))
    )


def declared_in_force(declared: QuerySet) -> QuerySet:
    """The named bibs that still stand: the start lists bound no bib to their people at those events."""
    return declared.exclude(
        Exists(_bound_to_members(competition=OuterRef("competition"), registration__user=OuterRef("user")))
    ).exclude(
        Exists(
            _bound_to_members(
                competition=OuterRef("competition"), registration__virtual_member=OuterRef("virtual_member")
            )
        )
    )


def has_indexed_album(competition) -> bool:
    """Whether the event has an album readers see whose index has been imported."""
    return ExternalAlbum.objects.filter(competition=competition, is_hidden=False, imported_at__isnull=False).exists()


def declare_bib(person, competition, bib: str) -> DeclaredBib:
    """The person's one bib at the event -- the member's own, or a person's without an account they
    added -- in place of any named before, the second one a hand-over may bring (issue #438) too."""
    with transaction.atomic():
        named = DeclaredBib.objects.select_for_update().filter(**virtual_members.who(person), competition=competition)
        kept = named.order_by("pk").first()
        if kept is None:
            return DeclaredBib.objects.create(**virtual_members.who(person), competition=competition, bib=bib)
        named.exclude(pk=kept.pk).delete()
        kept.bib = bib
        kept.save(update_fields=["bib", "updated_at"])
        return kept


def forget_bib(person, competition) -> bool:
    """Whether there was one to forget."""
    return bool(DeclaredBib.objects.filter(**virtual_members.who(person), competition=competition).delete()[0])


def declared_photos(declared) -> QuerySet:
    """A named bib's album: what a registration holding that bib has before it marks anything -- the
    bib's accepted matches and candidates. Annotated with ``confirmed``; nobody's marks change it."""
    return _bib_album(declared.competition_id, [declared.bib])


def with_photos(cards: list[dict]) -> list[dict]:
    """The personal albums worth a card: one without a single photo of its person -- a start that was
    not ridden, a bib in no picture -- is left out, on the event's page and in the profile alike."""
    return [card for card in cards if card["count"]]


def declared_summary(declared) -> dict:
    """A named bib's card, as a registration's card shows it."""
    summary = _album_summary(declared_photos(declared), declared.competition_id)
    return {
        "declared": declared,
        "bibs": [declared.bib],
        **summary,
        "state": "indexing" if summary["indexing"] else "ready",
    }


# -- decisions -------------------------------------------------------------------------------------


class DecisionRefusedError(Exception):
    """Why a mark or an undo is refused: English for the API, a string of the catalogues for the page."""


def decision_photo(registration, photo_pk: int, state: str) -> IndexedPhoto | None:
    """A mark's visible target, including an already rejected photo for an idempotent retry."""
    if (
        state == PhotoDecision.State.NOT_ME
        and PhotoDecision.objects.filter(registration=registration, photo_id=photo_pk, state=state).exists()
    ):
        return (
            visible_photos(ExternalAlbum.objects.filter(competition_id=registration.competition_id))
            .filter(pk=photo_pk)
            .first()
        )
    return registration_photos(registration).filter(pk=photo_pk).first()


def recent_rejection(registration, photo) -> PhotoDecisionEvent | None:
    """Keep the original undo link on a retry, without creating a new event or restarting its clock."""
    return (
        PhotoDecisionEvent.objects.filter(
            decision__registration=registration,
            decision__photo=photo,
            decision__state=PhotoDecision.State.NOT_ME,
            to_state=PhotoDecision.State.NOT_ME,
            undone_at=None,
            at__gte=timezone.now() - timedelta(seconds=settings.PHOTO_DECISION_UNDO_SECONDS),
        )
        .order_by("-pk")
        .first()
    )


def decide(registration, photo: IndexedPhoto, state: str, actor) -> PhotoDecisionEvent | None:
    """Set "this is me" / "not me"; a cross is final, and repeating the same mark changes nothing."""
    with transaction.atomic():
        decision, _ = PhotoDecision.objects.select_for_update().get_or_create(
            registration=registration, photo=photo, defaults={"state": "", "version": 0}
        )
        if decision.state == state:
            return None
        if decision.state == PhotoDecision.State.NOT_ME:
            raise DecisionRefusedError(gettext_noop('a photo marked "not me" cannot be changed'))
        event = PhotoDecisionEvent.objects.create(
            decision=decision, from_state=decision.state, to_state=state, actor=actor
        )
        decision.state = state
        decision.version += 1
        decision.save(update_fields=["state", "version"])
        return event


def may_undo(registration, event_id: int) -> bool:
    """Whether the change can still be taken back: only then does the page offer it."""
    return PhotoDecisionEvent.objects.filter(
        pk=event_id,
        decision__registration=registration,
        undone_at=None,
        at__gte=timezone.now() - timedelta(seconds=settings.PHOTO_DECISION_UNDO_SECONDS),
    ).exists()


def undo(registration, event_id: int, actor) -> None:
    """Revert one change, only while it is the latest for its photo and inside the undo window."""
    with transaction.atomic():
        event = (
            PhotoDecisionEvent.objects.select_related("decision")
            .filter(pk=event_id, decision__registration=registration, undone_at=None)
            .first()
        )
        if event is None:
            raise DecisionRefusedError(gettext_noop("nothing to undo"))
        decision = PhotoDecision.objects.select_for_update().get(pk=event.decision_id)
        latest = decision.events.filter(undone_at=None).order_by("-pk").first()
        if latest is None or latest.pk != event.pk:
            raise DecisionRefusedError(gettext_noop("a newer mark was made since"))
        if timezone.now() - event.at > timedelta(seconds=settings.PHOTO_DECISION_UNDO_SECONDS):
            raise DecisionRefusedError(gettext_noop("too late to undo"))
        event.undone_at = timezone.now()
        event.save(update_fields=["undone_at"])
        decision.state = event.from_state
        decision.version += 1
        decision.save(update_fields=["state", "version"])


# -- organizer statistics --------------------------------------------------------------------------


def mark_stats(album_obj) -> dict:
    """Participants' marks on an album, in numbers only.

    A mark counts for a method only through the observation of the marking registration's own
    bib on that photo -- another bib on the same frame was not checked by this mark. ``unchecked``
    is the photos with a bib on them that nobody has marked yet.
    """
    decisions = list(
        PhotoDecision.objects.filter(photo__album=album_obj, state__in=_DECIDED).values_list(
            "registration_id", "photo_id", "state"
        )
    )
    bibs_of: dict[int, set[str]] = {}
    for reg, bib in IssuedBib.objects.filter(registration_id__in={d[0] for d in decisions}).values_list(
        "registration_id", "bib"
    ):
        bibs_of.setdefault(reg, set()).add(bib)
    observations: dict[int, list[tuple[str, str]]] = {}
    for photo, value, method in BibObservation.objects.filter(photo_id__in={d[1] for d in decisions}).values_list(
        "photo_id", "value", "method"
    ):
        observations.setdefault(photo, []).append((value, method))
    by_method: dict[str, dict[str, int | str]] = {}
    for reg, photo, state in decisions:
        for value, method in observations.get(photo, []):
            if value in bibs_of.get(reg, set()):
                row = by_method.setdefault(method, {"method": method, "confirmed": 0, "rejected": 0})
                key = "confirmed" if state == PhotoDecision.State.ME else "rejected"
                row[key] = int(row[key]) + 1
    unchecked = (
        IndexedPhoto.objects.filter(album=album_obj, in_index=True, bibs__state__in=_FOUND)
        .exclude(decisions__state__in=_DECIDED)
        .distinct()
        .count()
    )
    return {
        "totals": {
            "confirmed": sum(d[2] == PhotoDecision.State.ME for d in decisions),
            "rejected": sum(d[2] == PhotoDecision.State.NOT_ME for d in decisions),
            "unchecked": unchecked,
        },
        "by_method": sorted(by_method.values(), key=lambda row: row["method"]),
    }
