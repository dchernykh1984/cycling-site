"""E2E for the timing-by-tracks settings page (issue #447, FR-002): on a phone, in every language, the organizer
switches it on and saves, nothing scrolls sideways and the button takes a tap, the event's page then says it is on;
in every skin the page reads."""

import pytest
from django.utils.translation import gettext, override, pgettext
from playwright.sync_api import Page, expect

from tests.e2e.conftest import inject_session
from tests.e2e.contrast import is_large, legibility
from tests.e2e.test_skin_contrast import NO_FADES, _in_state
from tracking.models import Audience, EventTracking, Gate, GateKind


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
    # each box and its words one row a finger takes: who sees the riders is not chosen by a mis-tap
    rows = page.locator(".tracking-settings .tracking-check:visible").all()
    assert rows
    rows += page.locator(".tracking-settings .form-control:visible, .tracking-settings .form-select:visible").all()
    for row in rows:
        box = row.bounding_box()
        if box and round(box["height"], 1) < 44:
            small.append((row.inner_text(), box))
    assert not small, small
    # Pressed from the keyboard: a click aimed while the page still scrolled landed wherever the scroll left it
    page.locator("#tracking-settings-form .btn").press("Enter")
    with override(lang):
        saved = gettext("Saved.")
    expect(page.locator(".alert").filter(has_text=saved)).to_be_visible()  # the page opened at its top, no word (audit)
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
    # every field active: the delay muted is an inactive control's, which WCAG 1.4.3 leaves out of the contrast it asks
    page.locator(f"input[name='audience'][value='{Audience.EVERYONE}']").check()
    shortfalls = []
    for control in page.locator(".tracking-settings .btn:visible, .tracking-settings .small:visible").all():
        for state in ("rest", "hover", "focus"):
            _in_state(page, control, state)
            value = legibility(control)
            if value < (3 if is_large(control) else 4.5):
                shortfalls.append(f"{control.inner_text()!r} ({state}): {value:.2f}")
    assert not shortfalls, shortfalls


@pytest.mark.django_db(transaction=True)
def test_the_readers_delay_is_muted_while_only_the_events_editors_see_and_kept_as_it_stands(
    page: Page, live_server, organizer, approved_competition
):
    """Only those who may edit the event seeing the riders -- at once --, the delay's fields are muted, and saved as
    they stand: a disabled field the browser left out would be saved empty, its box unticked. One refused stays open."""
    tracking = EventTracking.objects.create(
        competition=approved_competition, audience=Audience.EDITORS, delay_s=36000, delay_moving_only=True
    )
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/{approved_competition.pk}/tracking/")
    delay, moving = page.locator("#id_delay_s"), page.locator("#id_delay_moving_only")
    everyone = page.locator(f"input[name='audience'][value='{Audience.EVERYONE}']")
    editors = page.locator(f"input[name='audience'][value='{Audience.EDITORS}']")
    expect(delay).to_be_disabled()
    expect(moving).to_be_disabled()
    everyone.check()
    expect(delay).to_be_enabled()
    expect(moving).to_be_enabled()
    delay.fill("600")
    editors.check()
    expect(delay).to_be_disabled()
    with page.expect_navigation():
        page.locator("#tracking-settings-form .btn").press("Enter")
    tracking.refresh_from_db()
    assert (tracking.audience, tracking.delay_s, tracking.delay_moving_only) == (Audience.EDITORS, 600, True)
    expect(delay).to_be_disabled()
    expect(delay).to_have_value("600")
    # a delay by movement needs five minutes: refused, the delay is left open to put right, editors only or not
    everyone.check()
    delay.fill("60")
    editors.check()
    with page.expect_navigation():
        page.locator("#tracking-settings-form .btn").press("Enter")
    expect(page.locator("#tracking-delay .text-danger")).to_have_count(1)
    expect(delay).to_be_enabled()
    expect(moving).to_be_enabled()
    tracking.refresh_from_db()
    assert tracking.delay_s == 600


@pytest.mark.django_db(transaction=True)
def test_on_a_phone_the_organizer_sets_a_line_by_two_taps_and_removes_it(
    page: Page, live_server, organizer, approved_competition
):
    inject_session(page, live_server, organizer)
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/en/calendar/{approved_competition.pk}/tracking/")
    page.wait_for_load_state("load")
    # typed in the settings above, not saved yet -- before the map is aimed at; a field open whoever sees the riders
    page.fill("#id_silent_after_s", "900")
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
    expect(page.locator("#id_silent_after_s")).to_have_value("900")  # the gate saved, the page not left
    hint = page.locator("#gate-pick-hint")
    first_end = hint.get_attribute("data-line-a") or ""  # the next gate's first end is asked for, the form cleared
    assert first_end
    expect(hint).to_have_text(first_end)
    # a tap on the saved line, as Leaflet takes it (a level line has an empty box, which no pointer can be aimed at):
    # its name, never a place for the next gate
    page.locator("#gates-map path.leaflet-interactive").first.dispatch_event("click")
    expect(page.locator(".leaflet-tooltip")).to_be_visible()
    expect(hint).to_have_text(first_end)
    gate = Gate.objects.get()
    assert (gate.kind, gate.point, Gate.objects.filter(name_en="Finish").count()) == ("line_either", 0, 1)
    assert gate.a_lat == pytest.approx(gate.b_lat, abs=1e-3)  # one row of the screen: one latitude
    assert page.evaluate("document.scrollingElement.scrollWidth <= document.scrollingElement.clientWidth")
    page.on("dialog", lambda dialog: dialog.accept())
    page.locator(".tracking-gate .btn", has_text="Delete").press("Enter")
    expect(page.locator(".tracking-gate")).to_have_count(0)
    assert not Gate.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_a_refused_gate_is_told_in_the_pages_words(page: Page, live_server, organizer, approved_competition):
    """A field the site refuses is named by its label, never its API name; a number not whole, in the page's words --
    the page's language, whatever the organizer's own."""
    organizer.preferred_language = "ru"
    organizer.save(update_fields=["preferred_language"])
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/{approved_competition.pk}/tracking/")
    page.wait_for_load_state("load")
    page.select_option("#gate-kind", "circle")
    the_map = page.locator("#gates-map")
    the_map.scroll_into_view_if_needed()
    box = the_map.bounding_box()
    assert box
    page.mouse.click(box["x"] + 150, box["y"] + 150)
    page.fill("#gate-point", "0")
    page.fill("#gate-radius", "1")
    page.locator("#gate-form button[type='submit']").press("Enter")
    error = page.locator("#gate-error")
    expect(error).to_contain_text("Radius, metres: ")
    expect(error).to_contain_text("5 to 5000 metres")  # the site's own words in the page's language too
    expect(error).not_to_contain_text("radius_m")
    page.fill("#gate-radius", "50")
    page.fill("#gate-pause", "60.5")
    page.locator("#gate-form button[type='submit']").press("Enter")
    expect(error).to_have_text("Whole numbers only in the gate's fields.")
    assert not Gate.objects.exists()
    page.locator("#gate-form button[type='reset']").press("Enter")
    expect(error).to_have_text("")  # it was the cleared gate's (audit, 2026-12-24)

    page.route("**/tracking/gates", lambda route: route.abort())  # no connection: the press said nothing at all
    page.locator("#gate-form button[type='submit']").press("Enter")
    expect(error).to_have_text("The gate was not saved.")


def _windows(page: Page) -> list[str]:
    """What the browser's own windows say from now on, each accepted."""
    said: list[str] = []

    def answer(dialog):
        said.append(dialog.message)
        dialog.accept()

    page.on("dialog", answer)
    return said


def _told(page: Page, said: list[str], count: int) -> list[str]:
    """What the browser's own windows said, once ``count`` of them have come."""
    for _ in range(50):
        if len(said) >= count:
            break
        page.wait_for_timeout(100)
    return said


@pytest.mark.django_db(transaction=True)
def test_a_gate_not_deleted_is_told_where_its_button_was_pressed(
    page: Page, live_server, organizer, approved_competition
):
    """(review) The words stood under the form, a screen and a half below the button, and spoke of saving."""
    tracking = EventTracking.objects.create(competition=approved_competition, enabled=True)
    Gate.objects.create(tracking=tracking, kind=GateKind.CIRCLE, lat=43.2, lon=76.9, radius_m=30, point=0)
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/{approved_competition.pk}/tracking/")
    page.route("**/tracking/gates/*", lambda route: route.abort())  # no connection
    said = _windows(page)
    page.locator(".tracking-gate .btn", has_text="Delete").press("Enter")
    expect(page.locator(".tracking-gate")).to_have_count(1)
    words = ["Delete this gate? The tracks will be counted again.", "The gate was not deleted."]
    assert _told(page, said, 2) == words


@pytest.mark.django_db(transaction=True)
def test_a_gate_deleted_meanwhile_leaves_the_list_and_any_other_refusal_is_told_in_the_page_s_words(
    page: Page, live_server, organizer, approved_competition
):
    """(review) "Not found", in English on every page, and the gate stood on the list at each press."""
    tracking = EventTracking.objects.create(competition=approved_competition, enabled=True)
    gone, kept = (
        Gate.objects.create(tracking=tracking, kind=GateKind.CIRCLE, lat=43.2, lon=76.9, radius_m=30, point=point)
        for point in (0, 1)
    )
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/ru/calendar/{approved_competition.pk}/tracking/")
    gates = page.locator("#gates-list")
    said = _windows(page)
    Gate.objects.filter(pk=gone.pk).delete()
    gates.locator(".tracking-gate").first.locator("button").last.press("Enter")
    expect(gates.locator(".tracking-gate")).to_have_count(1)
    assert said == [gates.get_attribute("data-confirm")]
    for status in (401, 404):  # signed out meanwhile, the event theirs to edit no more
        refused = {"status": status, "json": {"detail": "No"}}
        page.route("**/tracking/gates**", lambda route, _, refused=refused: route.fulfill(**refused))
        said.clear()
        gates.locator("button").last.press("Enter")
        assert _told(page, said, 2) == [gates.get_attribute("data-confirm"), gates.get_attribute("data-failed")]
    assert Gate.objects.get() == kept


@pytest.mark.django_db(transaction=True)
def test_a_gate_without_a_timing_point_is_named_with_no_dash_after_it(
    page: Page, live_server, organizer, approved_competition
):
    """(audit, 2026-12-24) "Start --" and nothing after it; the refusal of one gate stood by another being changed."""
    tracking = EventTracking.objects.create(competition=approved_competition, enabled=True)
    for name, point in (("Start", None), ("", 3), ("Finish", 4)):
        Gate.objects.create(
            tracking=tracking, kind=GateKind.CIRCLE, lat=43.2, lon=76.9, radius_m=30, point=point, name_en=name
        )
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/{approved_competition.pk}/tracking/")
    word = page.locator("#gates-list").get_attribute("data-point")
    rows = page.locator("#gates-list .tracking-gate")
    expect(rows.locator("span")).to_have_text(["Start", f"{word} 3", f"Finish \u2014 {word} 4"])
    page.fill("#gate-pause", "60.5")
    page.locator("#gate-form button[type='submit']").press("Enter")
    expect(page.locator("#gate-error")).not_to_have_text("")
    rows.first.locator("button").first.press("Enter")
    expect(page.locator("#gate-error")).to_have_text("")


@pytest.mark.django_db(transaction=True)
def test_an_arrow_shows_which_way_a_one_way_line_is_passed(page: Page, live_server, organizer, approved_competition):
    """(audit, 2026-12-24) Laid the wrong way round, a line counted nobody, and only the race showed it."""
    tracking = EventTracking.objects.create(competition=approved_competition, enabled=True)
    place = {"tracking": tracking, "a_lat": 43.2, "a_lon": 76.90, "b_lat": 43.2, "b_lon": 76.91}
    Gate.objects.create(kind=GateKind.LINE_ONE_WAY, point=0, **place)
    Gate.objects.create(kind=GateKind.LINE_EITHER, point=1, **place)
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/{approved_competition.pk}/tracking/")
    arrows = page.locator("#gates-map .gate-way svg")
    turned = "a => Math.round(new DOMMatrix(getComputedStyle(a).transform).b * 100) / 100"  # the sine: 1 is down
    expect(arrows).to_have_count(1)  # the line passed either way has none
    assert arrows.first.evaluate(turned) == 1  # laid from the west to the east, it is passed to the south
    page.locator("#gate-kind").select_option("line_one_way")
    the_map = page.locator("#gates-map")
    the_map.scroll_into_view_if_needed()
    box = the_map.bounding_box()
    assert box
    for x in (box["width"] * 3 / 4, box["width"] / 4):  # from the right to the left: passed upwards
        page.mouse.click(box["x"] + x, box["y"] + box["height"] * 3 / 4)
    expect(arrows).to_have_count(2)
    assert arrows.last.evaluate(turned) == pytest.approx(-1, abs=0.01)
    done = page.locator("#gate-pick-hint").get_attribute("data-done-way") or ""
    expect(page.locator("#gate-pick-hint")).to_have_text(done)


@pytest.mark.django_db(transaction=True)
def test_a_gates_name_on_the_map_is_shown_as_text(page: Page, live_server, organizer, approved_competition):
    """A name an editor typed is text on the gate's map, never markup run in another editor's page."""
    name = '<img src=x onerror="window.__xss=1">'
    tracking = EventTracking.objects.create(competition=approved_competition, enabled=True)
    Gate.objects.create(tracking=tracking, kind=GateKind.CIRCLE, lat=43.2, lon=76.9, radius_m=30, point=0, name_en=name)
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/{approved_competition.pk}/tracking/")
    # a phone has no hover, and a click on the map would place a gate
    page.locator("#gates-map path.leaflet-interactive").first.dispatch_event("mouseover")
    expect(page.locator(".leaflet-tooltip")).to_contain_text("onerror")
    assert page.locator(".leaflet-tooltip img").count() == 0
    assert page.evaluate("window.__xss") is None


@pytest.mark.django_db(transaction=True)
def test_the_watch_reads_and_takes_a_tap_in_this_skin(page: Page, live_server, organizer, approved_competition):
    """A rider with a track and a phone: the watch's buttons take a tap, its words read 4.5:1 in every state."""
    import datetime

    from django.utils import timezone

    from accounts.models import User
    from registrations.models import CompetitionRegistration
    from tracking.models import Track, TrackerKey

    tracking = EventTracking.objects.create(competition=approved_competition, enabled=True)
    rider = User.objects.create_user(username="e2e_watched", email="e2e_watched@test.local", password="pw12345!")
    entry = CompetitionRegistration.objects.create(
        competition=approved_competition,
        user=rider,
        first_name="Ivan",
        last_name="Petrov",
        birth_date=datetime.date(1990, 6, 15),
        gender="M",
    )
    Track.objects.create(tracking=tracking, registration=entry, user=rider, newest_at=timezone.now())
    TrackerKey.objects.create(user=rider, registration=entry, digest="d" * 64, installation="a" * 32)
    inject_session(page, live_server, organizer)
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/en/calendar/{approved_competition.pk}/tracking/")
    page.add_style_tag(content=NO_FADES)
    small, shortfalls = [], []
    measured = ", ".join(f"#tracking-{part} .{kind}:visible" for part in ("watch", "file") for kind in ("btn", "small"))
    for control in page.locator(measured).all():
        box = control.bounding_box()
        if "btn" in (control.get_attribute("class") or "") and box and min(box["height"], box["width"]) < 43.9:
            small.append((control.inner_text(), box))
        for state in ("rest", "hover", "focus"):
            _in_state(page, control, state)
            value = legibility(control)
            if value < (3 if is_large(control) else 4.5):
                shortfalls.append(f"{control.inner_text()!r} ({state}): {value:.2f}")
    assert not small, small
    assert not shortfalls, shortfalls
    assert page.evaluate("document.scrollingElement.scrollWidth <= document.scrollingElement.clientWidth")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_on_a_phone_the_organizer_ticks_timing_by_tracks_in_the_event_form(
    page: Page, live_server, organizer, approved_competition, lang
):
    """R18: the event form's box, beside the registration's, switches timing by tracks on as the settings page does."""
    inject_session(page, live_server, organizer)
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/{lang}/calendar/{approved_competition.pk}/edit/")
    page.wait_for_load_state("load")
    assert page.evaluate("document.scrollingElement.scrollWidth <= document.scrollingElement.clientWidth")
    page.locator("label[for='timing_by_tracks']").click()
    expect(page.locator("#timing_by_tracks")).to_be_checked()
    page.locator("form button[type=submit].btn-primary").press("Enter")
    page.wait_for_load_state("load")
    expect(page.locator(".tracking-settings-link")).to_be_visible()
    assert EventTracking.objects.get(competition=approved_competition).enabled
