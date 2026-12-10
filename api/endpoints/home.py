"""The home page's cards and the partners at the foot of every page: anyone reads them, the owner writes them -- as on
the site's /home/edit/."""

from http import HTTPStatus

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _
from ninja import Field, File, Form, Router, Schema, Status
from ninja.errors import HttpError
from ninja.files import UploadedFile

from accounts import roles
from api.auth import ApiTokenAuth
from api.schemas import LocalizedStr, LocalizedTitle, localize_field
from cycling_site.richtext import MAX_RICH_TEXT_LENGTH
from home.forms import logo_from
from home.models import HomeCard, Ordered, Partner, blank_rich_text

auth = ApiTokenAuth()
router = Router(tags=["home"])

_LANGUAGES = ("ru", "kk", "en")


class HomeCardOut(Schema):
    id: int
    title: LocalizedStr
    body: LocalizedStr  # already-sanitized HTML
    position: int  # the cards are listed by it

    @staticmethod
    def resolve_title(obj: HomeCard) -> LocalizedStr:
        return localize_field(obj, "title")

    @staticmethod
    def resolve_body(obj: HomeCard) -> LocalizedStr:
        return localize_field(obj, "body")


class HomeCardIn(Schema):
    title: LocalizedTitle = LocalizedTitle()
    body: LocalizedStr = LocalizedStr()
    # Where to put the card, counted from 0; after the others when left out.
    position: int | None = Field(None, ge=0)


class HomeCardPatchIn(Schema):
    title: LocalizedTitle | None = None
    body: LocalizedStr | None = None
    position: int | None = Field(None, ge=0)


def _require_owner(user, rule: str = roles.EDIT_HOME_PAGE) -> None:
    # As on the site, where the edit page refuses everyone but the owner.
    if not roles.role_at_least(user, rule):
        raise HttpError(HTTPStatus.FORBIDDEN, "Owner role is required")


def _get_or_404[T: Ordered](model: type[T], pk: int) -> T:
    found = model._default_manager.filter(pk=pk).first()
    if found is None:
        raise HttpError(HTTPStatus.NOT_FOUND, "Not found")
    return found


def _apply(card: HomeCard, payload: HomeCardIn | HomeCardPatchIn) -> None:
    if payload.title is not None:
        for lang in _LANGUAGES:
            setattr(card, f"title_{lang}", getattr(payload.title, lang).strip())
    if payload.body is not None:
        for lang in _LANGUAGES:
            body = getattr(payload.body, lang)
            if len(body) > MAX_RICH_TEXT_LENGTH:
                raise HttpError(
                    HTTPStatus.UNPROCESSABLE_ENTITY,
                    _("Body is too large (max %(limit)d characters).") % {"limit": MAX_RICH_TEXT_LENGTH},
                )
            setattr(card, f"body_{lang}", body)
    titles = [getattr(card, f"title_{lang}") for lang in _LANGUAGES]
    bodies = [getattr(card, f"body_{lang}") or "" for lang in _LANGUAGES]
    if not any(titles) and all(blank_rich_text(body) for body in bodies):
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, _("A card needs a heading or some text."))


@router.get("/cards/", response=list[HomeCardOut], summary="List the home page's cards, in order")
def list_cards(request):
    return list(HomeCard.objects.all())


@router.post(
    "/cards/", response={HTTPStatus.CREATED: HomeCardOut}, auth=auth, summary="Add a card to the home page (owner)"
)
def create_card(request, payload: HomeCardIn):
    _require_owner(request.auth)
    card = HomeCard(position=HomeCard.next_position())
    _apply(card, payload)
    card.save()
    if payload.position is not None:
        card.place(payload.position)
    return Status(HTTPStatus.CREATED, card)


@router.patch("/cards/{pk}", response=HomeCardOut, auth=auth, summary="Change a card of the home page (owner)")
def update_card(request, pk: int, payload: HomeCardPatchIn):
    _require_owner(request.auth)
    card = _get_or_404(HomeCard, pk)
    _apply(card, payload)
    card.save()
    if payload.position is not None:
        card.place(payload.position)
    return card


@router.delete(
    "/cards/{pk}", response={HTTPStatus.NO_CONTENT: None}, auth=auth, summary="Remove a card from the home page (owner)"
)
def delete_card(request, pk: int):
    _require_owner(request.auth)
    _get_or_404(HomeCard, pk).delete()
    return Status(HTTPStatus.NO_CONTENT, None)


class PartnerOut(Schema):
    id: int
    name: LocalizedStr
    url: str
    logo_url: str
    position: int  # the partners are listed by it

    @staticmethod
    def resolve_name(obj: Partner) -> LocalizedStr:
        return localize_field(obj, "name")

    @staticmethod
    def resolve_logo_url(obj: Partner, context) -> str:
        return context["request"].build_absolute_uri(obj.logo.url)


class PartnerIn(Schema):
    """Sent as a form, with the logo's file beside it."""

    url: str = Field("", max_length=500)  # none: the logo opens nothing
    name_ru: str = Field("", max_length=100)
    name_kk: str = Field("", max_length=100)
    name_en: str = Field("", max_length=100)
    # Where to put the partner, counted from 0; after the others when left out.
    position: int | None = Field(None, ge=0)


class PartnerPatchIn(Schema):
    url: str | None = Field(None, max_length=500)
    name_ru: str | None = Field(None, max_length=100)
    name_kk: str | None = Field(None, max_length=100)
    name_en: str | None = Field(None, max_length=100)
    position: int | None = Field(None, ge=0)


def _save_partner(partner: Partner, payload: PartnerIn | PartnerPatchIn | None, logo=None) -> Partner:
    """The partner as the payload changes it, saved and put in its place; what the owner's form refuses is a 422."""
    sent = payload.dict(exclude_unset=True) if payload is not None else {}
    position = sent.pop("position", None)
    for name, value in sent.items():
        setattr(partner, name, (value or "").strip())
    if not any(getattr(partner, f"name_{lang}") for lang in _LANGUAGES):
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, _("A partner needs a name in at least one language."))
    try:
        if logo is not None:
            partner.logo = logo_from(logo)
        partner.clean_fields(exclude=["name", "logo"])
    except ValidationError as error:
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, " ".join(error.messages)) from None
    partner.save()
    if position is not None:
        partner.place(position)
    return partner


@router.get("/partners/", response=list[PartnerOut], summary="List the partners at the foot of every page, in order")
def list_partners(request):
    return list(Partner.objects.all())


@router.post(
    "/partners/", response={HTTPStatus.CREATED: PartnerOut}, auth=auth, summary="Add a partner, its logo a file (owner)"
)
def create_partner(request, payload: Form[PartnerIn], logo: UploadedFile = File(...)):  # noqa: B008
    _require_owner(request.auth, roles.MANAGE_PARTNERS)
    return Status(HTTPStatus.CREATED, _save_partner(Partner(position=Partner.next_position()), payload, logo))


@router.patch("/partners/{pk}", response=PartnerOut, auth=auth, summary="Change a partner's name, link, place (owner)")
def update_partner(request, pk: int, payload: PartnerPatchIn):
    _require_owner(request.auth, roles.MANAGE_PARTNERS)
    return _save_partner(_get_or_404(Partner, pk), payload)


@router.post("/partners/{pk}/logo", response=PartnerOut, auth=auth, summary="Replace a partner's logo (owner)")
def replace_partner_logo(request, pk: int, logo: UploadedFile = File(...)):  # noqa: B008
    _require_owner(request.auth, roles.MANAGE_PARTNERS)
    return _save_partner(_get_or_404(Partner, pk), None, logo)


@router.delete(
    "/partners/{pk}",
    response={HTTPStatus.NO_CONTENT: None},
    auth=auth,
    summary="Remove a partner (owner)",
)
def delete_partner(request, pk: int):
    _require_owner(request.auth, roles.MANAGE_PARTNERS)
    _get_or_404(Partner, pk).delete()
    return Status(HTTPStatus.NO_CONTENT, None)
