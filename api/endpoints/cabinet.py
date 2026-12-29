"""The cabinet's sections, open or folded as the member's account keeps them (accounts.cabinet; the maintainer,
2026-12-07). The page keeps a fold through here as the member taps a section's header.

A guest -- an address not yet confirmed -- keeps their folds too (the maintainer, 2026-12-07): their own view of their
own page, so keeping a fold alone takes a guest's session, where the rest of the API -- reading the folds included --
takes a confirmed member's only."""

import datetime
from http import HTTPStatus

from django.shortcuts import get_object_or_404
from django.utils.translation import gettext as _
from ninja import Field, Router, Schema, Status
from ninja.errors import HttpError
from ninja.security import SessionAuth

from accounts import cabinet, deletion
from api.auth import ApiTokenAuth, member_auth
from api.schemas import LocalizedStr, localize_field
from calendar_app import repeat

router = Router(tags=["cabinet"])
fold_auth = [ApiTokenAuth(), SessionAuth()]  # a guest's session too


class SectionsOut(Schema):
    sections: dict[str, bool]  # every section's key: open (true) or folded (false)


class FoldIn(Schema):
    open: bool


class FoldOut(Schema):
    """The one section kept: a guest's session, which may not read the folds, learns no other one through here."""

    section: cabinet.Section
    open: bool


@router.get("/sections", response=SectionsOut, auth=member_auth, summary="My cabinet's sections, open or folded")
def my_sections(request):
    return {"sections": cabinet.folds(request.auth)}


@router.put(
    "/sections/{section}",
    response=FoldOut,
    auth=fold_auth,
    summary="Keep one of my cabinet's sections open or folded",
)
def keep_section(request, section: cabinet.Section, payload: FoldIn):
    return {"section": section, "open": cabinet.keep(request.auth, section, payload.open)[section.value]}


class RepeatsOut(Schema):
    """The member's two settings on repeating (issue #613; calendar_app.repeat), as the profile's form has them."""

    forbid_repeats: bool  # others repeat none of my events, those already published included
    repeat_mail: bool  # a mail once someone else's copy of one of my events is published


class RepeatsIn(Schema):
    forbid_repeats: bool | None = None
    repeat_mail: bool | None = None


@router.get("/repeats", response=RepeatsOut, auth=member_auth, summary="Whether others may repeat my events")
def my_repeats(request):
    return request.auth


@router.patch("/repeats", response=RepeatsOut, auth=member_auth, summary="Forbid others to repeat my events, or not")
def keep_repeats(request, payload: RepeatsIn):
    """Each setting sent is kept, each left out stays as it is."""
    user = request.auth
    changed = [field for field, value in payload.dict(exclude_unset=True).items() if value is not None]
    for field in changed:
        setattr(user, field, getattr(payload, field))
    if changed:
        user.save(update_fields=changed)
    return user


class RepeatNoticeOut(Schema):
    """A copy of one of the member's events that someone else made and that is public, not yet answered (issue #613;
    calendar_app.repeat.notices), as the reminders' banner names it: the copy, its day, its maker and the event."""

    copy_id: int
    title: LocalizedStr
    date_start: datetime.date
    maker: str
    original_id: int
    original_title: LocalizedStr


class RepeatNoticeIn(Schema):
    forbid: bool = False  # "Forbid others to repeat": the box on my event ticked too, so that others repeat it no more


@router.get(
    "/repeat-notices",
    response=list[RepeatNoticeOut],
    auth=member_auth,
    summary="Copies of my events others published, not yet answered",
)
def my_repeat_notices(request):
    """The newest first, a few at a time, as the banner shows them: answering one brings the next."""
    return [
        {
            "copy_id": copy.pk,
            "title": localize_field(copy, "title"),
            "date_start": copy.date_start,
            # a maker whose account is gone is named as the mail names them (calendar_app.repeat._mail_author)
            "maker": copy.submitted_by.public_display_name if copy.submitted_by else _("Participant"),
            "original_id": copy.repeated_from_id,
            "original_title": localize_field(copy.repeated_from, "title"),
        }
        for copy in repeat.notices(request.auth)
    ]


@router.post(
    "/repeat-notices/{copy_id}",
    response={HTTPStatus.NO_CONTENT: None},
    auth=member_auth,
    summary="Answer the notice of a copy of my event: hide it, or forbid others to repeat the event too",
)
def answer_repeat_notice(request, copy_id: int, payload: RepeatNoticeIn):
    """As the banner's two buttons; a 404 for a copy of anybody else's event -- the notice is its author's alone --
    and for one its author is not told of (repeat.notice_copies), one still waiting among them."""
    copy = get_object_or_404(repeat.notice_copies(request.auth).select_related("repeated_from"), pk=copy_id)
    repeat.answer(copy, forbid=payload.forbid)
    return Status(HTTPStatus.NO_CONTENT, None)


class AccountDeleteIn(Schema):
    """The page's last question: the account's password, or ``sure`` for an account without one."""

    password: str = Field("", max_length=1000)
    sure: bool = False


@router.delete(
    "/account",
    response={HTTPStatus.NO_CONTENT: None},
    auth=member_auth,
    summary="Delete my account, at once and for good",
)
def delete_account(request, payload: AccountDeleteIn):
    """The site's privacy policy says what goes with it and what stays; the upload tokens of the member's events open
    them no more. 422 without the right password -- or, for an account that has none, without ``sure`` --, 409 for the
    site's only owner."""
    refusal = deletion.refusal(request.auth)
    if refusal:
        raise HttpError(HTTPStatus.CONFLICT, refusal)
    form = deletion.DeleteAccountForm(payload.dict(), user=request.auth)
    if not form.is_valid():
        raise HttpError(
            HTTPStatus.UNPROCESSABLE_ENTITY, " ".join(f"{k}: {' '.join(v)}" for k, v in form.errors.items())
        )
    request.auth.delete()
    return Status(HTTPStatus.NO_CONTENT, None)
