"""A form sent back with a mistake holds all that was typed into it.

Each form of the site is filled whole, then sent as many times as it has fields to type in, one of them wrong each time.
The page that refuses it must show every other field as it was sent; where a form's refusal leaves its page, the browser
must not let such a text be typed. A new form is under this test the day it is made (audit, 2026-12-24: seven forms gave
back the old values, or none, of what their own fields or scripts did not keep).
"""

import re
from collections import defaultdict
from http import HTTPStatus
from urllib.parse import urljoin

import pytest
from django.db import transaction
from django.test import Client
from django.urls import reverse

from tests.test_every_page import BUTTONS, SITE, _page, _sent
from tests.whole_site import World

FIELDS = "input[name]:not([disabled]), select[name]:not([disabled]), textarea[name]:not([disabled])"
#: Never given back, or not typed.
APART = {"password", "file", "submit", "button", "image"}
GOOD = {
    "number": "7",
    "date": "2026-12-31",
    "time": "10:11",
    "email": "zq@example.com",
    "url": "https://example.com/zq",
    "color": "#101010",
}
BAD = {"number": "x", "date": "31.31.2026", "time": "99:99", "email": "a b", "url": "no address"}
#: Longer than any column that has a length; the refusal names how long the text was.
LONG = 30_000
#: The page for several people enters whom it can: only the refused stay on it.
OF_THE_REFUSED = {"registrations:register"}


def _kind(field) -> str:
    return field.get("type", "text") if field.name == "input" else field.name


def _typed(form) -> tuple[dict[str, list[str]], dict]:
    """The form with every field changed that a person can change, and the fields that take a text."""
    sent: dict[str, list[str]] = defaultdict(list)
    texts = {}
    for field in form.select(FIELDS):
        name, kind = field["name"], _kind(field)
        if kind in APART or name == "csrfmiddlewaretoken":
            continue
        if kind == "select":
            sent[name] = [option["value"] for option in field.select("option") if option.get("value")][-1:] or [""]
        elif kind == "checkbox":
            if not field.has_attr("checked"):
                sent[name].append(field.get("value", "on"))
        elif kind == "radio":
            sent[name] = [field.get("value", "on")]
        elif kind == "hidden":
            sent[name].append(field.get("value", ""))
        else:
            sent[name] = [field.get("value") or GOOD.get(kind, "Zq")]
            texts[name] = field
    return sent, texts


def _held(form) -> dict[str, list[str]]:
    held: dict[str, list[str]] = defaultdict(list)
    for field in form.select(FIELDS):
        kind = _kind(field)
        if kind == "select":
            held[field["name"]] += [option["value"] for option in field.select("option[selected]")]
        elif kind == "textarea":
            held[field["name"]].append(field.text.removeprefix("\n"))
        elif kind not in ("checkbox", "radio") or field.has_attr("checked"):
            held[field["name"]].append(field.get("value", "on" if kind in ("checkbox", "radio") else ""))
    return held


def _lost(answer, sent: dict, spoilt: str) -> dict | str:
    """What the refusing page does not hold of what was sent."""
    form = next((form for form in _page(answer).select("form[method=post i]") if spoilt in _held(form)), None)
    if form is None:
        return f"no form with {spoilt} on the page that refused it: {answer.status_code}"
    held = _held(form)
    return {
        name: (values, held.get(name))
        for name, values in sent.items()
        if name != spoilt and sorted(filter(None, values)) != sorted(filter(None, held.get(name, [])))
    }


@pytest.mark.parametrize("visitor", ["owner", "rider", None])
def test_a_refused_form_holds_what_was_typed(db, settings, tmp_path, visitor):
    settings.MEDIA_ROOT = str(tmp_path)
    world = World()
    world.grow(1)
    client = Client()
    if visitor:
        client.force_login(getattr(world, visitor))
    tried, wrong = set(), []
    for page_name, address in world.pages().items():
        answer = client.get(address)
        if answer.status_code != HTTPStatus.OK or not answer.headers["Content-Type"].startswith("text/html"):
            continue
        for form in _page(answer).select(f"form[method=post i]:not([action='{reverse('set_language')}'])"):
            to = urljoin(address, str(form.get("action", "")))
            sent, texts = _typed(form)
            kind = (re.sub(r"\d+", "N", to), tuple(sorted(sent)))
            if kind in tried or not to.startswith("/ru/"):
                continue
            tried.add(kind)
            first = form.select_one(BUTTONS)  # as Enter presses it
            pressed = {first["name"]: first.get("value", "")} if first and first.get("name") else {}
            for spoilt, field in texts.items():
                body = sent | pressed | {spoilt: [BAD.get(_kind(field), "x" * LONG)]}
                with transaction.atomic():
                    answer = client.post(to, body, headers={"Referer": SITE + address})
                    left_at = _sent(client, to, body, address) if answer.status_code == HTTPStatus.FOUND else None
                    transaction.set_rollback(True)
                if answer.status_code != HTTPStatus.FOUND:
                    lost = {} if page_name in OF_THE_REFUSED else _lost(answer, sent, spoilt)
                    if lost:
                        wrong.append(f"{to}, {spoilt} wrong: {lost}"[:600])
                elif left_at and str(LONG) in _page(left_at).text and not field.has_attr("maxlength"):
                    wrong.append(f"{to}: {spoilt} can be typed longer than is taken, and is lost when it is refused")
    assert not wrong, "\n".join(wrong)
