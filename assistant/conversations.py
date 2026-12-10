"""A conversation: starting one, one turn of it, and linking it to the event its form saved (issue #353)."""

from __future__ import annotations

import datetime
import json
import time
from dataclasses import dataclass

from django.db import transaction

from accounts import roles
from assistant import documents, fields, llm, prompt
from assistant.models import Conversation, Message
from calendar_app.visibility import manages
from locations.models import on_earth

MAX_TEXT = 10_000
_KINDS = ("route", "regulations")

# What a message may carry: a few files, each named in a line.
MAX_ATTACHMENTS = 5
MAX_ATTACHMENT_NAME = 200


def subject_field(subject) -> tuple[str, str]:
    """The conversation's field for an event or a news item, and the kind of conversation it takes."""
    if subject._meta.label_lower == "news.newsarticle":
        return "news", Conversation.Kind.NEWS
    return "competition", Conversation.Kind.EVENT


def offered(user, kind: str = Conversation.Kind.EVENT) -> bool:
    """Whether ``user`` may talk to the assistant about a ``kind``: about an event as
    ``roles.EVENT_ASSISTANT`` says, about a news item when they manage news."""
    return roles.at_least(user, roles.MANAGE_NEWS if kind == Conversation.Kind.NEWS else roles.EVENT_ASSISTANT)


def may_write(user, subject) -> bool:
    """Whether ``user`` may have the assistant write ``subject``: a news item when they manage news, an
    event they manage (``calendar_app.visibility.manages``)."""
    _field, kind = subject_field(subject)
    return roles.at_least(user, roles.MANAGE_NEWS) if kind == Conversation.Kind.NEWS else manages(user, subject)


def may_see(user, conversation: Conversation) -> bool:
    """Whether ``user`` may read ``conversation`` and go on with it: one with a subject, when they may
    write that subject; one still without, when they started it -- or any, for an admin."""
    if not offered(user, conversation.kind):
        return False
    subject = conversation.competition or conversation.news
    if subject is not None:
        return may_write(user, subject)
    return roles.at_least(user, roles.SEE_ANY_CONVERSATION) or conversation.started_by_id == user.pk


def start(user, subject=None, kind: str = Conversation.Kind.EVENT) -> tuple[Conversation, bool]:
    """The subject's own conversation -- an event's or a news item's -- or a new one of ``kind`` for one
    still being written; True when created."""
    if subject is None:
        return Conversation.objects.create(started_by=user, kind=kind), True
    field, kind = subject_field(subject)
    return Conversation.objects.get_or_create(**{field: subject}, defaults={"started_by": user, "kind": kind})


def _point(start) -> list[float] | None:
    try:
        lat, lng = float(start[0]), float(start[1])
    except (TypeError, ValueError, IndexError, KeyError):
        return None
    return [lat, lng] if on_earth(lat, lng) else None


def _attachments(items: list[dict]) -> list[dict]:
    """The files of a message, kept to the shape ``Message.attachments`` describes."""
    return [
        {"kind": item["kind"], "name": item["name"].strip()[:MAX_ATTACHMENT_NAME], "start": _point(item.get("start"))}
        for item in items[:MAX_ATTACHMENTS]
        if item.get("kind") in _KINDS and isinstance(item.get("name"), str)
    ]


def _track_start(conversation: Conversation, attachments: list[dict]) -> tuple[float, float] | None:
    """Where the latest route the user attached starts."""
    earlier = [item for message in conversation.messages.filter(role=Message.Role.USER) for item in message.attachments]
    for item in reversed(earlier + attachments):
        if item.get("kind") == "route" and item.get("start"):
            return item["start"][0], item["start"][1]
    return None


@dataclass
class Turn:
    reply: str
    form: dict
    notes: list[str]
    asked: Message
    replied: Message


def _names_a_place(changes: dict) -> bool:
    """Whether an answer names a place: the event's, or a schedule row's."""
    if isinstance(changes.get("place"), dict):
        return True
    rows = changes.get("schedule")
    return isinstance(rows, list) and any(isinstance(row, dict) and isinstance(row.get("place"), dict) for row in rows)


def _read_and_answer(asked: list[dict], wanted: list[str], form: dict, competition, user, until: float):
    """The model's answer once it has been given the form's documents it asked to read -- or why each cannot be read
    --, within what is left of the turn's time; and the texts it was given."""
    given, read = documents.for_model(wanted, form, competition, user)
    asked = [
        *asked,
        {"role": "assistant", "content": json.dumps({"read": wanted})},
        {"role": "user", "content": given},
    ]
    return llm.complete(asked, timeout=max(until - time.monotonic(), 1)), read


def take_turn(
    conversation: Conversation,
    user,
    text: str,
    *,
    form: dict,
    attachments: list[dict],
    today: datetime.date,
    language: str,
) -> Turn:
    """Ask the model -- a second time with a document's text, when the user's message had it ask to read one
    (``documents``) --; keep the user's message and the reply only when it answered.

    Raises ``llm.UnavailableError``: nothing is stored then, so the message can simply be sent again.
    """
    from calendar_app.views import _get_locations_data  # the views link conversations: import late

    images: list[str] = []
    kind = conversation.kind
    editing = conversation.competition_id is not None or conversation.news_id is not None
    if kind == Conversation.Kind.NEWS:
        current = prompt.describe_news(form, images)
        attachments = []
    else:
        current = prompt.describe_form(form, conversation.competition, images, user=user)
        attachments = _attachments(attachments)
    content = prompt.turn(text, current, attachments, today, language, editing=editing, kind=kind)
    asked_model = prompt.messages(conversation, content)
    read: list[str] = []
    until = time.monotonic() + llm.TIMEOUT_SECONDS
    answer = llm.complete(asked_model)
    wanted = documents.asked_for(answer) if kind == Conversation.Kind.EVENT else []
    if wanted:
        answer, read = _read_and_answer(asked_model, wanted, form, conversation.competition, user, until)
    reply = answer.get("reply")
    if not isinstance(reply, str) or not reply.strip():
        raise llm.UnavailableError(llm.UnavailableError.BAD_ANSWER)
    said = [*conversation.messages.filter(role=Message.Role.USER).values_list("text", flat=True), text]
    changes = answer.get("set") or {}
    # Every place the page offers is read only when the reply names one -- the event's, or a schedule row's (#614):
    # most turns do not.
    names_a_place = kind == Conversation.Kind.EVENT and isinstance(changes, dict) and _names_a_place(changes)
    checked = fields.check(
        changes,
        kind=kind,
        current=current,
        texts=[*said, *read],  # a document the user asked to use is theirs: its links and points are kept
        rows=_get_locations_data(user) if names_a_place else [],
        point=_track_start(conversation, attachments),
        images=images,
        # a document read this turn is among the texts already; the others, while the turn has time
        documents=lambda: (
            documents.texts(form, conversation.competition, user, but=wanted)
            if kind == Conversation.Kind.EVENT and time.monotonic() < until
            else []
        ),
    )
    note = fields.replaced(current, checked.form, said) if read else None
    with transaction.atomic():
        asked = Message.objects.create(
            conversation=conversation, role=Message.Role.USER, author=user, text=text, attachments=attachments
        )
        replied = Message.objects.create(
            conversation=conversation, role=Message.Role.ASSISTANT, text=reply.strip(), fields=checked.set
        )
        conversation.save(update_fields=["updated_at"])
    return Turn(
        reply=replied.text,
        form=checked.form,
        notes=[*checked.notes, *([note] if note else [])],
        asked=asked,
        replied=replied,
    )


def link(conversation_id, subject, user) -> bool:
    """Link a conversation to the event or news item its form just saved; False when it may not be.

    Only for someone who may write the subject with the assistant, only a conversation of the subject's
    kind that has no subject yet -- their own, unless they are an admin -- and only a subject that has
    no conversation yet.
    """
    if not may_write(user, subject) or not str(conversation_id or "").isdecimal():
        return False
    field, kind = subject_field(subject)
    if Conversation.objects.filter(**{field: subject}).exists():
        return False
    free = Conversation.objects.filter(pk=int(conversation_id), kind=kind, competition__isnull=True, news__isnull=True)
    if not roles.at_least(user, roles.SEE_ANY_CONVERSATION):
        free = free.filter(started_by=user)
    return free.update(**{field: subject}) == 1
