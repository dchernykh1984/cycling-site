"""E2E: an event's Edit and Clone stand under its title, on a phone's first screen (issue #611).

Its author comes back to an event to correct it or to copy it for the next one. Both used to wait at the foot
of the page, below the description and the discussion; now they stand under the title, in one row in every
language, each answering a tap across 44 px without growing past the page's other small buttons -- and only for
whoever may edit the event.
"""

import pytest
from playwright.sync_api import Page, ViewportSize, expect

from accounts.models import User
from calendar_app.models import Competition
from tests.e2e.conftest import UPCOMING, inject_session
from tests.e2e.test_interface_rules import _REACH

PHONE: ViewportSize = {"width": 360, "height": 740}


def _event(author) -> Competition:
    return Competition.objects.create(
        title_ru="Saturday ride", date_start=UPCOMING, status=Competition.Status.APPROVED, submitted_by=author
    )


@pytest.mark.django_db(transaction=True)
def test_edit_and_clone_stand_on_a_phones_first_screen(page: Page, live_server, organizer):
    event = _event(organizer)
    inject_session(page, live_server, organizer)
    page.set_viewport_size(PHONE)
    page.goto(f"{live_server.url}/en/calendar/{event.pk}/")
    # the size of the page's other small tools: grown to 44 px, they stood taller than those on a desktop
    tool = page.get_by_role("link", name="What the participants think").bounding_box()
    page.mouse.move(0, 0)
    for name in ("Edit", "Clone"):
        link = page.locator("#event-manage").get_by_role("link", name=name, exact=True)
        expect(link).to_be_in_viewport()
        box = link.bounding_box()
        assert box is not None and tool is not None
        assert box["y"] + box["height"] <= PHONE["height"], f"{name} is below the first screen"
        assert abs(box["height"] - tool["height"]) < 1, (name, box["height"], tool["height"])
        wide, high = link.evaluate(_REACH)
        assert wide >= 44 and high >= 44, f"{name} answers a tap across {wide} x {high} px"
    # once on the page: the foot no longer repeats them
    expect(page.locator(f"a[href$='/calendar/{event.pk}/edit/']")).to_have_count(1)
    expect(page.locator(f"a[href$='?clone={event.pk}']")).to_have_count(1)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("language", ["ru", "kk", "en"])
def test_edit_and_clone_stay_in_one_row_on_a_phone(page: Page, live_server, organizer, language):
    event = _event(organizer)
    inject_session(page, live_server, organizer)
    page.set_viewport_size(PHONE)
    page.goto(f"{live_server.url}/{language}/calendar/{event.pk}/")
    buttons = page.locator("#event-manage a")
    expect(buttons).to_have_count(2)
    edit, clone = buttons.nth(0).bounding_box(), buttons.nth(1).bounding_box()
    assert edit is not None and clone is not None
    assert edit["y"] == clone["y"], f"Edit and Clone fold into two rows in {language}"


@pytest.mark.django_db(transaction=True)
def test_a_reader_who_may_not_edit_the_event_sees_neither(page: Page, live_server, organizer):
    event = _event(organizer)
    reader = User.objects.create_user(
        username="reader", email="reader@test.local", password="pw", role=User.Role.PARTICIPANT
    )
    inject_session(page, live_server, reader)
    page.goto(f"{live_server.url}/en/calendar/{event.pk}/")
    expect(page.locator("h1")).to_have_text("Saturday ride")
    expect(page.locator("#event-manage")).to_have_count(0)
    expect(page.locator(f"a[href$='/calendar/{event.pk}/edit/']")).to_have_count(0)
    expect(page.locator(f"a[href$='?clone={event.pk}']")).to_have_count(0)
