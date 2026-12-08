"""E2E: an event's Edit and Repeat stand under its title, on a phone's first screen (issues #611, #613).

Its author comes back to an event to correct it or to repeat it for the next one. Both used to wait at the foot
of the page, below the description and the discussion; now they stand under the title, in one row in every
language, each answering a tap across 44 px without growing past the page's other small buttons. Edit is only for
whoever may edit the event; Repeat -- in place of the old Clone -- for them and for every member on a public event
others may repeat (calendar_app.repeat).
"""

import pytest
from playwright.sync_api import Page, ViewportSize, expect

from accounts.models import User
from calendar_app import repeat
from calendar_app.models import Competition
from tests.e2e.conftest import UPCOMING, inject_session
from tests.e2e.test_interface_rules import _REACH

PHONE: ViewportSize = {"width": 360, "height": 740}


def _event(author, **fields) -> Competition:
    return Competition.objects.create(
        title_ru="Saturday ride", date_start=UPCOMING, status=Competition.Status.APPROVED, submitted_by=author, **fields
    )


def _reader() -> User:
    return User.objects.create_user(
        username="reader", email="reader@test.local", password="pw", role=User.Role.PARTICIPANT
    )


def _told_of_the_rule(member) -> None:
    """The reminder that others may repeat one's public events, answered: shown once, above every page."""
    member.dismissed_hints = [*member.dismissed_hints, repeat.RULE_HINT]
    member.save(update_fields=["dismissed_hints"])


@pytest.mark.django_db(transaction=True)
def test_edit_and_repeat_stand_on_a_phones_first_screen(page: Page, live_server, organizer):
    event = _event(organizer)
    _told_of_the_rule(organizer)
    inject_session(page, live_server, organizer)
    page.set_viewport_size(PHONE)
    page.goto(f"{live_server.url}/en/calendar/{event.pk}/")
    # the size of the page's other small tools: grown to 44 px, they stood taller than those on a desktop
    tool = page.get_by_role("link", name="What the participants think").bounding_box()
    page.mouse.move(0, 0)
    for name in ("Edit", "Repeat"):
        link = page.locator("#event-manage").get_by_role("link", name=name, exact=True)
        expect(link).to_be_in_viewport()
        box = link.bounding_box()
        assert box is not None and tool is not None
        assert box["y"] + box["height"] <= PHONE["height"], f"{name} is below the first screen"
        assert abs(box["height"] - tool["height"]) < 1, (name, box["height"], tool["height"])
        wide, high = link.evaluate(_REACH)
        assert wide >= 44 and high >= 44, f"{name} answers a tap across {wide} x {high} px"
    # once on the page: the foot no longer repeats them, and nothing leads to the old Clone
    expect(page.locator(f"a[href$='/calendar/{event.pk}/edit/']")).to_have_count(1)
    expect(page.locator(f"a[href$='/calendar/{event.pk}/repeat/']")).to_have_count(1)
    expect(page.locator("a[href*='?clone=']")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("language", ["ru", "kk", "en"])
def test_edit_and_repeat_stay_in_one_row_on_a_phone(page: Page, live_server, organizer, language):
    event = _event(organizer)
    inject_session(page, live_server, organizer)
    page.set_viewport_size(PHONE)
    page.goto(f"{live_server.url}/{language}/calendar/{event.pk}/")
    buttons = page.locator("#event-manage a")
    expect(buttons).to_have_count(2)
    edit, again = buttons.nth(0).bounding_box(), buttons.nth(1).bounding_box()
    assert edit is not None and again is not None
    assert edit["y"] == again["y"], f"Edit and Repeat fold into two rows in {language}"


@pytest.mark.django_db(transaction=True)
def test_another_member_may_repeat_a_public_event_but_not_edit_it(page: Page, live_server, organizer):
    event = _event(organizer)
    inject_session(page, live_server, _reader())
    page.goto(f"{live_server.url}/en/calendar/{event.pk}/")
    expect(page.locator("h1")).to_have_text("Saturday ride")
    expect(page.locator("#event-manage").get_by_role("link", name="Repeat", exact=True)).to_have_count(1)
    expect(page.locator(f"a[href$='/calendar/{event.pk}/edit/']")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_a_visitor_and_a_member_on_an_event_its_author_closed_see_neither(page: Page, live_server, organizer):
    event = _event(organizer, repeat_forbidden=True)
    page.goto(f"{live_server.url}/en/calendar/{event.pk}/")
    expect(page.locator("h1")).to_have_text("Saturday ride")
    expect(page.locator("#event-manage")).to_have_count(0)
    inject_session(page, live_server, _reader())
    page.goto(f"{live_server.url}/en/calendar/{event.pk}/")
    expect(page.locator("#event-manage")).to_have_count(0)
