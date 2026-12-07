"""The cabinet's sections, open or folded as the member's account keeps them (accounts.cabinet; the maintainer,
2026-12-07). The page keeps a fold through here as the member taps a section's header.

A guest -- an address not yet confirmed -- keeps their folds too (the maintainer, 2026-12-07): their own view of their
own page, so this router alone takes a guest's session, where the rest of the API takes a confirmed member's only."""

from ninja import Router, Schema
from ninja.security import SessionAuth

from accounts import cabinet
from api.auth import ApiTokenAuth

router = Router(tags=["cabinet"])
own_auth = [ApiTokenAuth(), SessionAuth()]


class SectionsOut(Schema):
    sections: dict[str, bool]  # every section's key: open (true) or folded (false)


class FoldIn(Schema):
    open: bool


@router.get("/sections", response=SectionsOut, auth=own_auth, summary="My cabinet's sections, open or folded")
def my_sections(request):
    return {"sections": cabinet.folds(request.auth)}


@router.put(
    "/sections/{section}",
    response=SectionsOut,
    auth=own_auth,
    summary="Keep one of my cabinet's sections open or folded",
)
def keep_section(request, section: cabinet.Section, payload: FoldIn):
    return {"sections": cabinet.keep(request.auth, section, payload.open)}
