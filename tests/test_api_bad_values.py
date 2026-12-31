"""A program over the API may send anything in any field. The answer is a refusal in words, never a server error.

Every operation that takes a body is read from the API's own description, so a new one is under the test the day it is
made: its good body must be taken, then each of its fields comes null, empty, too long, of another kind, out of any
column's range (audit, 2026-12-24: a null, a year 26, a character no column can hold were each a server error or a
silent change behind one of the doors a value comes in by)."""

import copy
import datetime
import io
import json
import re
import uuid
from functools import partial
from http import HTTPStatus
from urllib.parse import quote, urlencode

import pytest
import requests
from allauth.account.models import EmailAddress
from django.core.files.base import ContentFile
from django.db import transaction
from django.test import Client
from django.test.client import BOUNDARY, MULTIPART_CONTENT, encode_multipart
from django.utils import timezone
from PIL import Image

from accounts.models import User, VirtualMember
from api.router import api
from assistant.models import Conversation
from calendar_app.models import Discipline, DisciplineCategory, EventType
from event_photos.models import ExternalAlbum, IndexedPhoto
from gallery.models import Album, Photo
from home.models import HomeCard, Partner
from knowledge.models import DraftSubmission, KnowledgeArticle
from locations.models import Location
from news.models import NewsArticle
from protocols.models import ProtocolSection
from registrations.tests import make_category, make_open_competition, make_registration
from tracking.models import EventTracking, Gate
from trainer.models import GroupRide, VirtualRide
from training.models import ReadyWorkout, Workout

SCHEMA = api.get_openapi_schema()
JSON, FORM, FILES = "application/json", "application/x-www-form-urlencoded", "multipart/form-data"
DAY = datetime.date.today() + datetime.timedelta(days=30)

#: Every operation as the description tells it: "PATCH /news/{pk}".
OPERATIONS = {
    f"{method.upper()} {path.removeprefix('/api/v1')}": told
    for path, methods in SCHEMA["paths"].items()
    for method, told in methods.items()
}


def _bodies(*kinds: str) -> dict[str, dict]:
    """The operations whose body is of one of the kinds, with its schema."""
    return {
        operation: content[kind]["schema"]
        for operation, told in OPERATIONS.items()
        for content in [told.get("requestBody", {}).get("content", {})]
        for kind in kinds
        if kind in content
    }


STEPS = [{"kind": "power", "min": 10, "w": 130, "w_hi": 170, "role": "warmup", "name": "Easy spin"}]
PLAN = {
    "name": "W",
    "sport": "cycling",
    "steps": [
        {"type": "interval", "duration_seconds": 60, "targets": [{"type": "power", "low": 100, "high": 120}]},
    ],
}

GATE = {"kind": "line_either", "point": 1, "point_back": None, "burst_s": 10, "burst_percent": 50, "pause_s": 10}

#: Values a field of this name takes where the description does not say so.
VALUES = {
    "locale": "ru",
    "language": "ru",
    "birth_date": "1990-01-01",
    "birth_year": 1990,
    "start_time": "09:00",
    "day": datetime.date.today().isoformat(),
    "a": [43.2, 76.9],
    "b": [43.2, 76.91],
    "centre": [43.2, 76.9],
    "steps": STEPS,
    "route": "medeu",
    "headlight": "on",
    "shape_fp": "0" * 64,
    "state": "me",
    "key": str(uuid.uuid4()),
    "strava_link": "https://www.strava.com/athletes/1",
    "folder_url": "https://www.dropbox.com/scl/fo/a/b?rlkey=c",
    "audience": "everyone",
    "mark_fields": ["name"],
    "silent_after_s": 600,
    "answers": {"overall": 5},
    "attachments": [],
    "news_id": None,
    "schedule": [{"day": 1, "time": "09:00", "text": {"ru": "A", "kk": "A", "en": "A"}, "start": True}],
    "track": [[0, 43.2402, 76.929, 832, 0, 8.0, 200, 90, 140]],
    "rr": [800],
    "client_id": "abcdefgh",
    "cover_photo_id": None,
}

#: Whole bodies, or some of their fields, for the operations that ask for more than a value of each field alone.
BODIES: dict[str, dict] = {
    "POST /competitions/{competition_id}/tracking/gates": GATE,
    "PATCH /competitions/{competition_id}/tracking/gates/{gate_id}": GATE,
    "PUT /event-photos/competitions/{competition_id}/my-bib": {"person": None},
    "POST /virtual-ride/groups": {"start_at": None, "kind": "race", "workout_id": None, "ready_id": None},
    "POST /virtual-ride/rides": {"group_id": None},
    "POST /training/workouts/import": PLAN,
    "PUT /ratings/config": {
        "groups": [{"name": {"ru": "A", "kk": "A", "en": "A"}, "discipline_ids": [], "event_type_ids": []}],
        "age_groups": [{"name": {"ru": "A", "kk": "A", "en": "A"}, "age_from": 0, "age_to": None}],
    },
    "POST /registrations/": {"entries": [{"person": "me"}]},
    "DELETE /cabinet/account": {"password": "x"},  # the owner's own
    "POST /protocols/upload/": {"section": 1, "protocol_type": "absolute"},
    "POST /protocols/delete/": {"section": 1, "protocol_type": "absolute"},
}

GPX = b'<gpx><trk><trkseg><trkpt lat="43.2" lon="76.9"><time>2026-05-01T05:00:00Z</time></trkpt></trkseg></trk></gpx>'
#: The files an operation takes, by their field: the name and what it holds, where it is no picture.
IN_FILES = {
    "POST /competitions/{competition_id}/tracking/tracks/{registration}/file": {"file": ("a.gpx", GPX)},
    "POST /assistant/track-start": {"file": ("a.gpx", GPX)},
    "POST /protocols/upload/": {
        "html_file": ("a.html", b"<p>x</p>"),
        "document": ("a.json", b'{"schema": 1, "sections": []}'),
    },
}

#: The operations that refuse a good body too, for a reason that is not its own: what their bodies name is not there.
REFUSED = {
    "POST /tracker/keys": 400,  # a one-time code
    "POST /tracker/accounts": 400,
    "POST /virtual-ride/app/token": 400,
    "POST /managing/join": 404,  # a mentor's link
    "POST /virtual-members/transfers/claim": 404,
    "POST /cabinet/repeat-notices/{copy_id}": 404,  # a copy of the member's event
    "POST /event-photos/registrations/{registration_id}/photos/{photo_id}/decision": 404,  # a photo with the bib on
    "POST /event-photos/registrations/{registration_id}/undo": 409,
    "POST /ratings/events/{competition_id}/review": 409,  # an event ridden
    "POST /virtual-ride/groups/{group_id}/enter": 409,  # the site's own drawing of the route
    "POST /virtual-ride/services/intervals": 422,  # another site's answer
    "POST /assistant/conversations/{conversation_id}/messages": 503,
    "POST /training/workouts/from-words": 503,  # no model here: its bad bodies are in test_training_assistant.py
}


def _whole(schema: dict) -> dict:
    """A schema with its reference followed and, of several kinds, the first that is not null."""
    while not schema.get("type"):
        if "$ref" in schema:
            schema = SCHEMA["components"]["schemas"][schema["$ref"].split("/")[-1]]
        elif kinds := schema.get("anyOf") or schema.get("oneOf") or schema.get("allOf"):
            schema = next((kind for kind in kinds if kind.get("type") != "null"), kinds[0])
        else:
            return schema
    return schema


def _png() -> ContentFile:
    """A picture of the least side the gallery takes."""
    picture = io.BytesIO()
    Image.new("RGB", (300, 300)).save(picture, "PNG")
    return ContentFile(picture.getvalue(), "a.png")


@pytest.fixture
def world(db, monkeypatch, settings, tmp_path):
    """One of everything an address or a body can name, as the names there call it; no request leaves the computer:
    each is made whole and stopped at the wire, so that a value no header can hold is met as it is live."""

    def _nobody_answers(*args, **kwargs):
        raise requests.ConnectionError

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", _nobody_answers)
    settings.MEDIA_ROOT = str(tmp_path)
    owner = User.objects.create_user(
        "owner", "owner@example.com", "x", role=User.Role.OWNER, api_token=uuid.uuid4(), first_name="A", last_name="B"
    )
    User.objects.filter(pk=owner.pk).update(
        gender="M", birth_date=datetime.date(1990, 1, 1), virtual_members_consent_at=timezone.now()
    )
    EmailAddress.objects.create(user=owner, email=owner.email, verified=True, primary=True)
    User.objects.create_user("another", role=User.Role.OWNER)  # the only one may not delete their account
    names = {"name_ru": "N", "name_kk": "N", "name_en": "N"}
    city = Location.add_root(**names).add_child(**names).add_child(**names)
    venue = city.add_child(**names, lat=43.2, lng=76.9)
    discipline = Discipline.objects.create(category=DisciplineCategory.objects.create(**names), **names)
    event = make_open_competition(submitted_by=owner, location=venue, date_start=DAY)
    group = make_category(event)
    entry = make_registration(event, user=owner)
    tracked = EventTracking.objects.create(competition=event, enabled=True)
    outside = ExternalAlbum.objects.create(
        competition=event, folder_url="https://www.dropbox.com/scl/fo/c/d?rlkey=e", imported_at=timezone.now()
    )
    event.disciplines.add(discipline)
    member = VirtualMember.objects.create(
        owner=owner, last_name="L", first_name="F", gender="M", birth_date=datetime.date(2000, 1, 1)
    )
    album = Album.objects.create(title="A", date=DAY)
    return {
        "token": owner.api_token,
        "competition_id": event.pk,
        "competition_token": str(event.upload_token),
        "event_type_ids": [EventType.objects.create(**names).pk],
        "discipline_ids": [discipline.pk],
        "discipline_id": discipline.pk,
        "location_id": venue.pk,
        "parent_id": city.pk,
        "category_id": group.pk,
        "categories": [group.pk],
        "registration": entry.pk,
        "registration_id": entry.pk,
        "gate_id": Gate.objects.create(tracking=tracked, kind="line", name="G").pk,
        "article_id": KnowledgeArticle.objects.create(title="K", slug="k", body="<p>B</p>", locale="ru").pk,
        "draft_id": DraftSubmission.objects.create(
            author=owner, submission_type="knowledge_article", locale="ru", title="D", body="<p>B</p>"
        ).pk,
        "album_id": album.pk,
        "photo_id": Photo.objects.create(album=album, image=_png(), thumbnail=_png()).pk,
        "pk": {
            "news": NewsArticle.objects.create(title="N", body="<p>B</p>", slug="n").pk,
            "cards": HomeCard.objects.create(title="C", body="B").pk,
            "partners": Partner.objects.create(name="P", url="https://example.com", logo=_png()).pk,
        },
        "event-photos": {
            "album_id": outside.pk,
            "photo_id": IndexedPhoto.objects.create(
                album=outside, photo_uuid=uuid.uuid4(), original_bytes=1, processing_state="processed"
            ).pk,
        },
        "number": ProtocolSection.objects.create(competition=event, number=1, name="S").number,
        "ride_id": VirtualRide.objects.create(user=owner, route="medeu", duration_s=60, distance_m=100).pk,
        "training": {"source": "site"},
        "group_id": GroupRide.objects.create(
            host=owner, route="medeu", start_at=timezone.now() + datetime.timedelta(hours=3)
        ).pk,
        "virtual_member_id": member.pk,
        "conversation_id": Conversation.objects.create(started_by=owner).pk,
        "workout_id": Workout.objects.create(owner=owner, name="W", steps=STEPS, date=DAY).pk,
        "section": "details",
        "ready_id": ReadyWorkout.objects.create(group="base", name="R", steps=STEPS).pk,
    }


def _good(name: str, schema: dict, world: dict):
    """A value the field takes: what the world holds under its name, else one as its schema describes."""
    if name in world or name in VALUES:
        return world.get(name, VALUES.get(name))
    schema = _whole(schema)
    kind = schema.get("type")
    if "enum" in schema:
        return schema["enum"][0]
    if kind == "object":
        return {inner: _good(inner, told, world) for inner, told in schema.get("properties", {}).items()}
    if kind == "array":
        return [_good(name, schema["items"], world)]
    if kind == "string":
        if schema.get("format") == "date-time":
            return timezone.now().isoformat()
        if schema.get("format") == "date" or "date" in name:
            return DAY.isoformat()
        return "https://example.com/a" if "url" in name else "ab"
    return False if kind == "boolean" else max(schema.get("minimum", 1), 1)


def _good_body(operation: str, schema: dict, world: dict):
    made = _good("", schema, world)
    return {**(made if isinstance(made, dict) else {}), **BODIES.get(operation, {})}


def _address(operation: str, world: dict, **asked) -> str:
    """The operation's address over what the world holds; ``asked`` in place of some of its parts, the rest a query. A
    number the world does not name is 0, never there: 1 is there or not by what ran before in the database (review)."""
    path = operation.split(" ", 1)[1]
    area = path.split("/")[1]
    known = world | world.get(area, {}) | {"pk": world["pk"].get(path.split("/{pk}")[0].split("/")[-1], 0)}
    for part in re.findall(r"\{([^}]+)\}", path):
        path = path.replace(f"{{{part}}}", quote(str(asked.pop(part, known.get(part.split(":")[-1], 0))), safe=""))
    return f"/api/v1{path}" + (f"?{urlencode(asked)}" if asked else "")


def _answer(operation: str, world: dict, address: str = "", body: bytes | str = b"", kind: str = JSON):
    return Client().generic(
        operation.split(" ")[0],
        address or _address(operation, world),
        body,
        content_type=kind,
        headers={"Authorization": f"Bearer {world['token']}", "Accept-Language": "en"},
    )


def _is_file(told: dict) -> bool:
    return "binary" in json.dumps(told)


def _file(operation: str, field: str, bad: bytes | None = None) -> ContentFile:
    """The file the operation takes in the field, or a bad one under its name: another name is refused unread."""
    name, held = IN_FILES.get(operation, {}).get(field) or ("a.png", _png().read())
    return ContentFile(held if bad is None else bad, name)


def _answer_to_form(operation: str, world: dict, **other):
    """The answer to the operation's good form with ``other`` in it, its files made anew: a file is read but once."""
    fields = _bodies(FORM, FILES)[operation]["properties"]
    form = {
        name: _file(operation, name) if _is_file(told) else _good(name, told, world) for name, told in fields.items()
    }
    body = encode_multipart(BOUNDARY, form | BODIES.get(operation, {}) | other)
    return _answer(operation, world, body=body, kind=MULTIPART_CONTENT)


def _errors(tries) -> list[str]:
    """The tries that end in a server error; what each did is taken back."""
    found = []
    for told, ask in tries:
        try:
            with transaction.atomic():
                status = ask().status_code
                transaction.set_rollback(True)
        except Exception as error:
            status = repr(error)[:160]
        if status == HTTPStatus.INTERNAL_SERVER_ERROR or isinstance(status, str):
            found.append(f"{told}: {status}")
    return found


#: A Cyrillic letter: words as people type them, and what no header can hold.
LETTER = chr(0x416)
BAD = [
    None,
    "",
    "x" * 20_000,
    "a\x00b",
    LETTER,
    "0026-05-01",
    "9999-12-31",
    -1,
    0,
    10**30,
    1e300,
    float("nan"),
    True,
    [],
    {},
    [None],
    {"x": None},
]
BAD_WORDS = [
    "",
    "x",
    "a\x00b",
    LETTER,
    "\U0001f6b2",
    "0026-05-01",
    "9999-12-31",
    "-1",
    "0",
    "9" * 30,
    "nan",
    "1,x",
    "x" * 2_000,
]
BAD_FILES = [b"", b"\x00" * 64, b"<gpx", b"<html>", b"\x89PNG\r\n\x1a\n", b"PK\x03\x04", b"{"]


def _spoilt(body, where=""):
    """The body once for each of its values and each bad one in its place, a list's first item and a block's fields
    too; with where it stands."""
    inside = body.items() if isinstance(body, dict) else enumerate(body[:1]) if isinstance(body, list) else ()
    for key, value in inside:
        for bad in BAD:
            other = copy.copy(body)
            other[key] = bad
            yield f"{where}{key} = {bad!r:.24}", other
        for told, inner in _spoilt(value, f"{where}{key}."):
            other = copy.copy(body)
            other[key] = inner
            yield told, other


@pytest.mark.parametrize("operation", _bodies(JSON))
def test_a_good_body_is_taken(world, operation):
    """Else the bad ones are refused for something else, and the test below tells nothing of the field."""
    body = _good_body(operation, _bodies(JSON)[operation], world)
    answer = _answer(operation, world, body=json.dumps(body))
    taken = answer.status_code == REFUSED[operation] if operation in REFUSED else answer.status_code < 400
    assert taken, (answer.status_code, answer.json(), body)


@pytest.mark.parametrize("operation", _bodies(JSON))
def test_a_bad_value_in_a_body_is_no_server_error(world, operation):
    good = _good_body(operation, _bodies(JSON)[operation], world)
    tries = [("a list", []), ("null", None), *_spoilt(good)]
    assert _errors((told, partial(_answer, operation, world, body=json.dumps(body))) for told, body in tries) == []


@pytest.mark.parametrize("operation", _bodies(FORM, FILES))
def test_a_good_form_is_taken(world, operation):
    """Else the bad ones meet another field's refusal, or nothing at the address, never the code that reads them."""
    answer = _answer_to_form(operation, world)
    refused = b'"refused"' in answer.content or answer.json().get("document_error")
    assert answer.status_code < 400 and not refused, (answer.status_code, answer.json())


@pytest.mark.parametrize("operation", _bodies(FORM, FILES))
def test_a_bad_value_in_a_form_is_no_server_error(world, operation):
    tries = [
        (f"{name} = {bad!r:.24}", {name: _file(operation, name, bad) if _is_file(told) else bad})
        for name, told in _bodies(FORM, FILES)[operation]["properties"].items()
        for bad in (BAD_FILES if _is_file(told) else BAD_WORDS)
    ]
    assert _errors((told, partial(_answer_to_form, operation, world, **other)) for told, other in tries) == []


@pytest.mark.parametrize("operation", [name for name, told in OPERATIONS.items() if told.get("parameters")])
def test_a_bad_value_in_an_address_is_no_server_error(world, operation):
    tries = [
        (f"{asked['name']} = {bad!r:.24}", _address(operation, world, **{asked["name"]: bad}))
        for asked in OPERATIONS[operation]["parameters"]
        if asked["in"] in ("path", "query")
        for bad in BAD_WORDS
        if bad or asked["in"] == "query"
    ]
    assert _errors((told, partial(_answer, operation, world, address)) for told, address in tries) == []
