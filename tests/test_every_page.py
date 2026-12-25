"""Every page of the site, and the answer to every form on it, in the reader's language and never without words.

The site is gone round as its owner, a member and a guest: each page is read, then each of its forms is sent as it
stands and empty, by each of its buttons. A new page or a new form is under these tests the day it is made (audit,
2026-12-24: a word of another language stood where nobody had looked, and a press that did nothing said nothing).
"""

import copy
import itertools
import re
from collections import defaultdict
from http import HTTPStatus
from urllib.parse import urljoin

import pytest
from bs4 import BeautifulSoup, Comment, Tag
from django.db import transaction
from django.test import Client
from django.urls import reverse
from django.utils.translation import trans_real

from tests.whole_site import World

WORD = re.compile(r"\w+")
SITE = "http://testserver"
#: Read by a person though no text of the page.
SPOKEN = ("aria-label", "placeholder", "title", "alt")
#: Not the site's words: what is shown as code, what says itself that it is in another language, Wagtail's own bar.
NOT_WORDS = "code, pre, body [lang], wagtail-userbar"
#: What sends the form it stands in.
BUTTONS = "button:not([type=button]), input[type=submit]"


def _catalogue(language: str) -> dict[str, set[str]]:
    """The words of every catalogue the site serves in the language, by the English they stand for."""
    words = defaultdict(set)
    for key, said in trans_real.translation(language)._catalog.items():  # type: ignore[attr-defined]
        english = (key[0] if isinstance(key, tuple) else key).split("\x04")[-1]
        if english and said:
            words[english].add(said)
    return words


def _foreign(language: str) -> set[str]:
    """What no page in the language says: the English of all that is translated and, in Kazakh, the Russian the
    site falls back to."""
    ours, russian = _catalogue(language), _catalogue("ru")
    others = {english for english in russian | ours}
    if language != "ru":
        others |= {said for words in russian.values() for said in words}
    return {" ".join(said.split()) for said in others - set().union(*ours.values()) if WORD.search(said)}


class Reader:
    """Finds words of another language in a page."""

    def __init__(self, language: str) -> None:
        foreign = _foreign(language)
        self.whole = foreign
        self.starting = defaultdict(list)
        for phrase in foreign:
            words = WORD.findall(phrase)
            if len(words) > 1 and "%" not in phrase and "{" not in phrase:
                self.starting[words[0], words[1]].append(phrase)

    def foreign_in(self, page: BeautifulSoup):
        apart = {id(part) for whole in page.select(NOT_WORDS) for part in (whole, *whole.descendants)}
        for said in _said(page, besides=apart):
            if said in self.whole:
                yield said
            words = WORD.findall(said)
            for pair in itertools.pairwise(words):
                yield from (phrase for phrase in self.starting.get(pair, ()) if phrase in said)


def _page(answer) -> BeautifulSoup:
    page = BeautifulSoup(answer.content.decode(), "html.parser")
    for unseen in page.select("script, style, noscript, template"):
        unseen.decompose()
    return page


def _said(page: BeautifulSoup, besides=()):
    """All a person reads or is read on the page, piece by piece, but for the parts ``besides`` names by their ids."""
    for part in page.descendants:
        if id(part) in besides or isinstance(part, Comment):
            continue
        texts = [str(part.get(name, "")) for name in SPOKEN] if isinstance(part, Tag) else [str(part)]
        yield from (" ".join(text.split()) for text in texts if text.strip())


def _seen(page: BeautifulSoup) -> set[str]:
    """What the page says and what stands in its fields."""
    return {*_said(page), *(field["value"] for field in page.select("input:not([type=hidden])[value]"))}


def _filled(form, emptied: bool = False) -> dict[str, list[str]]:
    """What a browser sends of the form as it stands, or once a person emptied all they can; its files aside."""
    sent: dict[str, list[str]] = defaultdict(list)
    for field in form.select("input[name], select[name], textarea[name]"):
        kind = field.get("type", "text")
        if field.has_attr("disabled") or kind in ("submit", "button", "image", "file"):
            continue
        if field.name == "select":
            chosen = field.select("option[value='']") if emptied else field.select("option[selected]")
            sent[field["name"]] += [option["value"] for option in chosen or field.select("option")[:1]]
        elif field.name == "textarea":
            sent[field["name"]].append("" if emptied else field.text)
        elif kind in ("checkbox", "radio"):
            if field.has_attr("checked") and not emptied:
                sent[field["name"]].append(field.get("value", "on"))
        else:
            sent[field["name"]].append("" if emptied and kind != "hidden" else field.get("value", ""))
    return sent


def _sendings(page: BeautifulSoup, address: str):
    """Each form of the page that changes something: where it goes and what it sends, as it stands and empty, by each
    of its buttons."""
    for form in page.select(f"form[method=post i]:not([action='{reverse('set_language')}'])"):
        to = urljoin(address, str(form.get("action", "")))
        buttons = form.select(BUTTONS) + page.select(f"button[form='{form.get('id')}']")
        named = [{button["name"]: button.get("value", "")} if button.get("name") else {} for button in buttons]
        for pressed in named or [{}]:
            by = "".join(f", by {name}={value}" for name, value in pressed.items())
            yield to, f"as it stands{by}", _filled(form) | pressed
            yield to, f"empty{by}", _filled(form, emptied=True) | pressed


def _sent(client: Client, to: str, body: dict, back: str):
    """The page a form's sender is left at; None where it is another site's."""
    client = copy.copy(client)  # signing out is one of the forms: the next one is sent signed in again
    client.cookies = copy.deepcopy(client.cookies)
    answer = client.post(to, body, headers={"Referer": SITE + back})
    while answer.status_code in (HTTPStatus.MOVED_PERMANENTLY, HTTPStatus.FOUND):
        to = urljoin(to, answer.headers["Location"].removeprefix(SITE))
        if not to.startswith("/"):
            return None
        answer = client.get(to)
    return answer


@pytest.mark.parametrize("visitor", ["owner", "rider", None])
@pytest.mark.parametrize("language", ["ru", "kk"])
def test_every_page_and_answer_speaks_the_reader_s_language(db, settings, tmp_path, visitor, language):
    settings.MEDIA_ROOT = str(tmp_path)
    world = World(language)
    world.grow(1)
    client = Client()
    if visitor:
        client.force_login(getattr(world, visitor))
    reader, tried = Reader(language), set()
    foreign, silent = defaultdict(set), []
    for name, address in world.pages(language).items():
        answer = client.get(address)
        if not address.startswith(f"/{language}/") or not answer.headers.get("Content-Type", "").startswith(
            "text/html"
        ):
            continue  # the sign-in by another site, whose address names no language; a file
        page = _page(answer)
        before = _seen(page)
        for said in reader.foreign_in(page):
            foreign[said].add(name)
        for to, how, body in _sendings(page, address):
            kind = (re.sub(r"\d+", "N", f"{to} {how}"), tuple(body))
            if kind in tried or not to.startswith("/"):
                continue
            tried.add(kind)
            with transaction.atomic():
                left_at = _sent(client, to, body, address)
                transaction.set_rollback(True)
            if left_at is None:
                continue
            after = _page(left_at)
            for said in reader.foreign_in(after):
                foreign[said].add(f"{to}, {how}")
            if _seen(after) == before:
                silent.append(f"{to}, {how}, from {name}: {left_at.status_code}")
    assert not foreign, "\n".join(f"{said!r}: {sorted(places)[:4]}" for said, places in foreign.items())
    assert not silent, "\n".join(silent)
