"""The cabinet's sections, open or folded as the member's account keeps them (accounts.cabinet; the maintainer,
2026-12-07). The page keeps a fold through here as the member taps a section's header.

A guest -- an address not yet confirmed -- keeps their folds too (the maintainer, 2026-12-07): their own view of their
own page, so keeping a fold alone takes a guest's session, where the rest of the API -- reading the folds included --
takes a confirmed member's only."""

from ninja import Router, Schema
from ninja.security import SessionAuth

from accounts import cabinet
from api.auth import ApiTokenAuth, member_auth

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
