"""E2E for the timing-by-tracks settings page (issue #447, FR-002): on a phone, in every language, the organizer
switches it on and saves, nothing scrolls sideways and the button takes a tap, the event's page then says it is on;
in every skin the page reads."""

import pytest
from django.utils.translation import override, pgettext
from playwright.sync_api import Page, expect

from tests.e2e.conftest import inject_session
from tests.e2e.contrast import is_large, legibility
from tests.e2e.test_skin_contrast import NO_FADES, _in_state
from tracking.models import EventTracking, Gate


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_on_a_phone_the_organizer_switches_timing_by_tracks_on(
    page: Page, live_server, organizer, approved_competition, lang
):
    inject_session(page, live_server, organizer)
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/{lang}/calendar/{approved_competition.pk}/tracking/")
    page.wait_for_load_state("load")
    assert page.evaluate("document.scrollingElement.scrollWidth <= document.scrollingElement.clientWidth")
    # the words switch it: a phone's tap lands on the label as often as on the box
    page.locator("label[for='id_enabled']").click()
    expect(page.locator("#id_enabled")).to_be_checked()
    small = []
    for control in page.locator(".tracking-settings .btn").all():
        box = control.bounding_box()
        if box and min(round(box["height"], 1), round(box["width"], 1)) < 44:
            small.append((control.inner_text(), box))
    assert not small, small
    # Pressed from the keyboard: a click aimed while the page still scrolls lands wherever the scroll left it
    page.locator("#tracking-settings-form .btn").press("Enter")
    expect(page.locator("#id_enabled")).to_be_checked()
    assert EventTracking.objects.get(competition=approved_competition).enabled

    page.goto(f"{live_server.url}/{lang}/calendar/{approved_competition.pk}/")
    with override(lang):
        on = pgettext("timing by tracks", "on")
    expect(page.locator(".tracking-settings-link")).to_contain_text(on)


@pytest.mark.django_db(transaction=True)
def test_the_tracking_settings_page_reads_in_this_skin(page: Page, live_server, organizer, approved_competition):
    """Its button and its hints stay 4.5:1 (3:1 large) at rest, under the pointer and in focus."""
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/{approved_competition.pk}/tracking/")
    page.add_style_tag(content=NO_FADES)
    shortfalls = []
    for control in page.locator(".tracking-settings .btn:visible, .tracking-settings .small:visible").all():
        for state in ("rest", "hover", "focus"):
            _in_state(page, control, state)
            value = legibility(control)
            if value < (3 if is_large(control) else 4.5):
                shortfalls.append(f"{control.inner_text()!r} ({state}): {value:.2f}")
    assert not shortfalls, shortfalls


@pytest.mark.django_db(transaction=True)
def test_on_a_phone_the_organizer_sets_a_line_by_two_taps_and_removes_it(
    page: Page, live_server, organizer, approved_competition
):
    inject_session(page, live_server, organizer)
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/en/calendar/{approved_competition.pk}/tracking/")
    page.wait_for_load_state("load")
    the_map = page.locator("#gates-map")
    the_map.scroll_into_view_if_needed()
    box = the_map.bounding_box()
    assert box
    page.mouse.click(box["x"] + 60, box["y"] + 160)
    page.mouse.click(box["x"] + 280, box["y"] + 160)
    page.fill("#gate-point", "0")
    page.fill("input[name='name_en']", "Finish")
    page.locator("#gate-form button[type='submit']").press("Enter")
    expect(page.locator(".tracking-gate")).to_have_count(1)
    gate = Gate.objects.get()
    assert (gate.kind, gate.point, Gate.objects.filter(name_en="Finish").count()) == ("line_either", 0, 1)
    assert gate.a_lat == pytest.approx(gate.b_lat, abs=1e-3)  # one row of the screen: one latitude
    assert page.evaluate("document.scrollingElement.scrollWidth <= document.scrollingElement.clientWidth")
    page.on("dialog", lambda dialog: dialog.accept())
    page.locator(".tracking-gate .btn-outline-danger").press("Enter")
    expect(page.locator(".tracking-gate")).to_have_count(0)
    assert not Gate.objects.exists()
