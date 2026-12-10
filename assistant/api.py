"""The assistant's operations under /api/v1/assistant/, for organizers and up (constitution VII).

An organizer reaches their own events and the conversations they started; an admin, every event,
every conversation and the news.

The chat on the event's pages calls these with the site's session; a program calls them with a
personal token. What the chat does, a program can do the same way (issue #353).
"""

from __future__ import annotations

import datetime
from http import HTTPStatus
from typing import Literal

from django.utils import timezone, translation
from django.utils.translation import gettext_lazy as _
from ninja import File, Router, Schema, Status
from ninja.errors import HttpError
from ninja.files import UploadedFile
from pydantic import Field

from agent.geo import parse_start
from api.auth import member_auth
from assistant import conversations, llm
from assistant.models import Conversation
from calendar_app import tracks
from calendar_app.models import Competition
from news.models import NewsArticle

router = Router(tags=["assistant"])

_MAX_TRACK_BYTES = 20_000_000
_UNAVAILABLE = {
    llm.UnavailableError.NO_KEY: _("The assistant is not set up on this site."),
    llm.UnavailableError.NO_BALANCE: _(
        "The assistant's account with the model's provider is out of money. Tell the site's owner."
    ),
    llm.UnavailableError.KEY_REFUSED: _("The model's provider refused the site's key. Tell the site's owner."),
    llm.UnavailableError.BUSY: _("The model did not answer. Send the message again in a minute."),
    llm.UnavailableError.BAD_ANSWER: _("The model's answer could not be read. Send the message again."),
    llm.UnavailableError.TOO_LONG: _("The answer would be too long: ask for one language, or one part, at a time."),
}


class MessageOut(Schema):
    id: int
    role: str
    text: str
    author_id: int | None
    fields: dict
    attachments: list
    created_at: datetime.datetime


class ConversationOut(Schema):
    id: int
    kind: str
    competition_id: int | None
    news_id: int | None
    messages: list[MessageOut]


class ConversationIn(Schema):
    """An event's or a news item's own conversation by its id, or a new one of ``kind`` for one still being written."""

    kind: Literal["event", "news"] = "event"
    competition_id: int | None = None
    news_id: int | None = None


class LinkIn(Schema):
    competition_id: int | None = None
    news_id: int | None = None


class AttachmentIn(Schema):
    kind: Literal["route", "regulations"]
    name: str = Field(max_length=conversations.MAX_ATTACHMENT_NAME)
    start: tuple[float, float] | None = None


class TurnIn(Schema):
    text: str = Field(min_length=1, max_length=conversations.MAX_TEXT)
    form: dict = Field(default_factory=dict)
    today: datetime.date | None = None
    language: Literal["ru", "kk", "en"] = "ru"
    attachments: list[AttachmentIn] = Field(default_factory=list, max_length=conversations.MAX_ATTACHMENTS)


class TurnOut(Schema):
    reply: str
    fields: dict
    notes: list[str]
    messages: list[MessageOut]


class PointOut(Schema):
    lat: float
    lng: float


def _member(request, kind: str = Conversation.Kind.EVENT):
    """The caller, when they may talk to the assistant about a ``kind``."""
    if not conversations.offered(request.auth, kind):
        news = kind == Conversation.Kind.NEWS
        raise HttpError(
            HTTPStatus.FORBIDDEN, "Admin role is required" if news else "Organizer role or higher is required"
        )
    return request.auth


# Only the caller's own, as everywhere an id names a row of theirs: anything else is a 404, so that
# nobody learns what they may not reach.
def _conversation(user, conversation_id: int) -> Conversation:
    conversation = Conversation.objects.select_related("competition", "news").filter(pk=conversation_id).first()
    if conversation is None or not conversations.may_see(user, conversation):
        raise HttpError(HTTPStatus.NOT_FOUND, "No such conversation")
    return conversation


def _subject(user, competition_id: int | None, news_id: int | None) -> Competition | NewsArticle | None:
    """The event or the news item a request names, when ``user`` may write it; None when it names neither."""
    if competition_id is not None and news_id is not None:
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, "An event or a news item, not both")
    if competition_id is not None:
        competition = Competition.objects.filter(pk=competition_id, is_deleted=False).first()
        if competition is None or not conversations.may_write(user, competition):
            raise HttpError(HTTPStatus.NOT_FOUND, "No such event")
        return competition
    if news_id is not None:
        article = NewsArticle.objects.filter(pk=news_id, is_deleted=False).first()
        if article is None or not conversations.may_write(user, article):
            raise HttpError(HTTPStatus.NOT_FOUND, "No such news item")
        return article
    return None


def _out(conversation: Conversation) -> dict:
    return {
        "id": conversation.pk,
        "kind": conversation.kind,
        "competition_id": conversation.competition_id,
        "news_id": conversation.news_id,
        "messages": list(conversation.messages.all()),
    }


@router.post(
    "/conversations",
    response={HTTPStatus.OK: ConversationOut, HTTPStatus.CREATED: ConversationOut},
    auth=member_auth,
    summary="Start a conversation, or get an event's or a news item's own (organizer; news: admin)",
)
def start_conversation(request, payload: ConversationIn):
    user = _member(request, Conversation.Kind.NEWS if payload.news_id is not None else payload.kind)
    subject = _subject(user, payload.competition_id, payload.news_id)
    conversation, created = conversations.start(user, subject, payload.kind)
    return Status(HTTPStatus.CREATED if created else HTTPStatus.OK, _out(conversation))


@router.get(
    "/conversations/{conversation_id}",
    response=ConversationOut,
    auth=member_auth,
    summary="A conversation and its messages (organizer: their own)",
)
def get_conversation(request, conversation_id: int):
    return _out(_conversation(_member(request), conversation_id))


@router.post(
    "/conversations/{conversation_id}/messages",
    response=TurnOut,
    auth=member_auth,
    summary="Say something to the assistant and get its reply and the form's new values (organizer: their own)",
)
def send_message(request, conversation_id: int, payload: TurnIn):
    """``form`` is the event's form as it stands, by the form's field names. A message that asks about its announcement
    or its regulations has the assistant read them: the file uploaded (``POST /uploads/``) and named as
    ``file_regulations__upload``, or the edited event's own."""
    user = _member(request)
    conversation = _conversation(user, conversation_id)
    text = payload.text.strip()
    if not text:
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, "The message is empty")
    with translation.override(payload.language):
        try:
            turn = conversations.take_turn(
                conversation,
                user,
                text,
                form=payload.form,
                attachments=[item.model_dump() for item in payload.attachments],
                today=payload.today or timezone.localdate(),
                language=payload.language,
            )
        except llm.UnavailableError as exc:
            raise HttpError(HTTPStatus.SERVICE_UNAVAILABLE, str(_UNAVAILABLE[exc.reason])) from None
    return {"reply": turn.reply, "fields": turn.form, "notes": turn.notes, "messages": [turn.asked, turn.replied]}


@router.patch(
    "/conversations/{conversation_id}",
    response=ConversationOut,
    auth=member_auth,
    summary="Link a conversation to the event or news item it wrote (organizer: their own)",
)
def link_conversation(request, conversation_id: int, payload: LinkIn):
    user = _member(request)
    conversation = _conversation(user, conversation_id)
    subject = _subject(user, payload.competition_id, payload.news_id)
    if subject is None:
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, "Name the event or the news item")
    field, _kind = conversations.subject_field(subject)
    already = getattr(conversation, f"{field}_id") == subject.pk
    if not already and not conversations.link(conversation.pk, subject, user):
        raise HttpError(
            HTTPStatus.CONFLICT, "The conversation or its subject is linked already, or they are of different kinds"
        )
    conversation.refresh_from_db()
    return _out(conversation)


@router.post(
    "/track-start",
    response=PointOut,
    auth=member_auth,
    summary="Where a track starts: GPX, KML, KMZ, TCX, FIT or GeoJSON (organizer)",
)
def track_start(request, file: UploadedFile = File(...)):  # noqa: B008
    _member(request)
    if file.size is None or file.size > _MAX_TRACK_BYTES:
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, "The file is too large for a track")
    data = file.read()
    point = parse_start(data.decode("utf-8", errors="replace"))
    if point is None:
        # every format the event's map reads -- KMZ, TCX, FIT, GeoJSON too: where its first line begins
        drawn = tracks.read(data)
        if drawn:
            lng, lat = drawn["coordinates"][0][0]
            point = (lat, lng)
    if point is None:
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, "No track point was found in this file")
    return {"lat": point[0], "lng": point[1]}
