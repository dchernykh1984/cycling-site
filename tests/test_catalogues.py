"""What a catalogue's translation must keep, checked over every entry of every locale.

A reader cannot see a Latin letter inside a Cyrillic word, but search and sorting can; a letter typed
three times is a slip; and a translation that loses a placeholder or a tag breaks the page it is on.
Every catalogue the site serves is read: its own, and the one with Kazakh for its packages' strings.
"""

import re
from pathlib import Path

import pytest
from django.conf import settings

from tests.test_profile_name import SENT_THERE, SENT_THERE_COUNTED

LOCALES = [Path(root) for root in settings.LOCALE_PATHS]
CYRILLIC = re.compile(f"[{chr(0x0400)}-{chr(0x04FF)}]")
LATIN = re.compile("[A-Za-z]")
# An escape such as \n is not a letter: read as one, "\nword" looks like a Latin n glued to a word.
# what is no word to spell: placeholders, tags, entities, links, escapes, and a date's mask (DD.MM.YYYY in its
# language's letters, the year's letter four times over)
NOT_WORDS = re.compile(
    r"%\(\w+\)[sd]|%[sd]|<[^>]+>|&\w+;|\{\w+\}|https?://\S+|\\.|\b([^\W\d_])\1\.([^\W\d_])\2\.([^\W\d_])\3{3}\b"
)
PLACEHOLDER = re.compile(r"%\(\w+\)[sd]|%[sd]|\{\w+\}")
TAG = re.compile(r"</?(\w+)")


def _joined(block: str, key: str) -> str | None:
    # a plural entry's forms (msgstr[0], msgstr[1]) too, a line each: unread, a word they misspelt went unseen
    found = re.findall(rf'^{key}(?:\[\d+\])? ((?:".*"\n?)+)', block, re.M)
    return "\n".join("".join(re.findall(r'"((?:[^"\\]|\\.)*)"', part)) for part in found) if found else None


def _entries(language: str) -> list[tuple[str, str]]:
    pairs = []
    for root in LOCALES:
        catalogue = root / language / "LC_MESSAGES" / "django.po"
        if catalogue.exists():
            blocks = catalogue.read_text(encoding="utf-8").split("\n\n")
            pairs += [(_joined(block, "msgid"), _joined(block, "msgstr")) for block in blocks]
    return [(msgid, msgstr) for msgid, msgstr in pairs if msgid and msgstr]


LANGUAGES = sorted(
    {path.name for root in LOCALES for path in root.iterdir() if (path / "LC_MESSAGES" / "django.po").exists()}
)


@pytest.mark.parametrize("language", LANGUAGES)
def test_no_word_mixes_latin_and_cyrillic_letters(language):
    mixed = [
        word
        for _msgid, msgstr in _entries(language)
        for word in re.findall(r"[^\W\d_]+", NOT_WORDS.sub(" ", msgstr))
        if CYRILLIC.search(word) and LATIN.search(word)
    ]
    assert mixed == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_no_letter_is_typed_three_times(language):
    tripled = [
        word
        for _msgid, msgstr in _entries(language)
        for word in re.findall(r"[^\W\d_]+", NOT_WORDS.sub(" ", msgstr))
        if re.search(r"(\w)\1\1", word)
    ]
    assert tripled == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_translation_keeps_its_placeholders_and_tags(language):
    lost = [
        msgid
        for msgid, msgstr in _entries(language)
        for form in msgstr.split("\n")  # a plural entry's forms, each whole
        if sorted(PLACEHOLDER.findall(msgid)) != sorted(PLACEHOLDER.findall(form))
        or sorted(TAG.findall(msgid)) != sorted(TAG.findall(form))
    ]
    assert lost == []


def test_the_russian_catalogue_calls_an_event_one_thing():
    # The calendar's events are "meropriyatiya" in Russian everywhere: menus, buttons, moderation.
    # "Sobytiya" (occurrences) is kept only for the gallery's "our events & moments", a matter of life.
    occurrence = "".join(chr(code) for code in (0x0441, 0x043E, 0x0431, 0x044B, 0x0442))
    found = [msgid for msgid, msgstr in _entries("ru") if occurrence in msgstr.lower()]
    assert found == ["our events & moments"]


def _word(*codes: int) -> str:
    return "".join(chr(code) for code in codes)


def test_russian_says_how_far_was_ridden_with_no_proekhano():
    # "proekhano" grates on the maintainer's ear (2026-12-02): the site's Russian and the trainer's say "proideno"
    stem = _word(0x043F, 0x0440, 0x043E, 0x0435, 0x0445, 0x0430, 0x043D)  # "proekhan", any of its endings
    trainer = Path(settings.BASE_DIR, "trainer/static/trainer/virtual-ride/text/ru.js").read_text(encoding="utf-8")
    assert [msgid for msgid, msgstr in _entries("ru") if stem in msgstr.lower()] == []
    assert stem not in trainer.lower()


@pytest.mark.parametrize("language", ["ru", "kk", "en"])
def test_the_ride_s_page_sends_to_its_sections_by_name_not_by_number(language):
    # "chosen in block 2" left the reader to count the sections (#786): they are named, as their headings are
    blok = _word(0x0431, 0x043B, 0x043E, 0x043A)
    words = Path(settings.BASE_DIR, f"trainer/static/trainer/virtual-ride/text/{language}.js").read_text("utf-8")
    assert re.findall(rf"(?:{blok}\w*|block|section) \d|\d-{blok}\w*", words) == []


@pytest.mark.parametrize("language", ["ru", "kk", "en"])
def test_the_ride_s_page_names_no_key_in_a_setting_s_name(language):
    # "Headlight (L during a ride)": each key is written on its own button in a ride (the maintainer, 2027-01-02)
    words = Path(settings.BASE_DIR, f"trainer/static/trainer/virtual-ride/text/{language}.js").read_text("utf-8")
    assert re.findall(r'"[\w.]+\.label": "[^"]*\([^"]*\b[A-Z]\b[^"]*"', words) == []


@pytest.mark.parametrize("language", ["ru", "kk", "en"])
def test_a_race_s_kind_is_not_named_as_the_ride_s_mode(language):
    # a group race or a time trial was picked in "Mode", a field named as the page's whole section on solo riding,
    # workouts and races is (the maintainer, 2027-01-02)
    words = Path(settings.BASE_DIR, f"trainer/static/trainer/virtual-ride/text/{language}.js").read_text("utf-8")
    section, field = (re.search(rf'"{key}": "(.+)"', words)[1] for key in (r"sec\.mode", r"mp\.raceMode"))
    assert section != field


def test_the_kazakh_catalogue_names_a_region_and_an_event_one_way():
    # A region is "aimaq" everywhere, never "olke", "onir" or the oblast's "oblys"; an event is "is-shara", and
    # "oqiga" (a happening) is kept only where the English speaks of stories or moments.
    olke, onir = _word(0x04E9, 0x043B, 0x043A, 0x0435), _word(0x04E9, 0x04A3, 0x0456, 0x0440)
    oblys = _word(0x043E, 0x0431, 0x043B, 0x044B, 0x0441)
    happening = _word(0x043E, 0x049B, 0x0438, 0x0493, 0x0430)
    entries = _entries("kk")
    assert [msgid for msgid, msgstr in entries if any(w in msgstr.lower() for w in (olke, onir, oblys))] == []
    assert sorted(msgid for msgid, msgstr in entries if happening in msgstr.lower()) == [
        "Announcements, results and stories from the Universal Bicycle Team calendar.",
        "our events & moments",
    ]


def test_the_kazakh_catalogue_names_an_account_a_profile_and_a_comment_one_way():
    # An account is "tirkelgi", never "akkaunt" or "eseptik zhazba"; the profile's page is "zheke
    # kabinet", as the menu names it, and "kabinet" names nothing else, while the profile's data stays
    # "profil'"; a comment is "pikir", never "tusinikteme"; an announcement is "anons", while
    # "khabarlama" is a message. In a sentence the mail is "elektrondyq poshta"; a field keeps its
    # short label "Email".
    akkaunt = _word(0x0430, 0x043A, 0x043A, 0x0430, 0x0443, 0x043D, 0x0442)
    eseptik = _word(0x0435, 0x0441, 0x0435, 0x043F, 0x0442, 0x0456, 0x043A)
    kabinet = _word(0x043A, 0x0430, 0x0431, 0x0438, 0x043D, 0x0435, 0x0442)
    tusinikteme = _word(0x0442, 0x04AF, 0x0441, 0x0456, 0x043D, 0x0456, 0x043A, 0x0442, 0x0435, 0x043C, 0x0435)
    anons = _word(0x0430, 0x043D, 0x043E, 0x043D, 0x0441)
    entries = _entries("kk")
    for word in (akkaunt, eseptik, tusinikteme):
        assert [msgid for msgid, msgstr in entries if word in msgstr.lower()] == [], word
    sent_there = {"Profile", *SENT_THERE, *(singular for singular, _ in SENT_THERE_COUNTED)}
    assert {msgid for msgid, msgstr in entries if kabinet in msgstr.lower()} == sent_there
    assert [msgid for msgid, msgstr in entries if re.search(r"\be-mail\b", msgstr, re.I)] == []
    assert anons in dict(entries)["Announcement"].lower()
