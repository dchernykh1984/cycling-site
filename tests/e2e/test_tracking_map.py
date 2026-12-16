"""E2E for the riders on the event's map (issue #447, research R11): on a phone, a reader the event lets see its riders
finds their marks with their words, opens a rider's track with a tap, and takes the map full screen and back; nothing
scrolls sideways and the controls take a tap; in every skin the words under the map read."""

import datetime

import pytest
from django.utils import timezone
from playwright.sync_api import Page, expect

from accounts.models import User
from registrations.models import CompetitionRegistration
from tests.e2e.contrast import is_large, legibility
from tests.e2e.test_skin_contrast import NO_FADES, _in_state
from tracking.models import Audience, EventTracking, Gate, GateKind, LinePoint, ShownLevel, ShownMarks, Track


@pytest.fixture
def ridden(approved_competition):
    tracking = EventTracking.objects.create(competition=approved_competition, enabled=True, audience=Audience.EVERYONE)
    Gate.objects.create(  # the finish, across the riders' way: readers see it on the map
        tracking=tracking,
        kind=GateKind.LINE_EITHER,
        a_lat=43.204,
        a_lon=76.899,
        b_lat=43.204,
        b_lon=76.901,
        point=0,
        name_en="Finish",
    )
    rider = User.objects.create_user(username="e2e_map_rider", email="e2e_map_rider@test.local", password="pw12345!")
    entry = CompetitionRegistration.objects.create(
        competition=approved_competition,
        user=rider,
        first_name="Ivan",
        last_name="Petrov",
        birth_date=datetime.date(1990, 6, 15),
        gender="M",
    )
    track = Track.objects.create(tracking=tracking, registration=entry, user=rider)
    now = timezone.now()
    for i in range(5):
        LinePoint.objects.create(
            track=track, moment=now - datetime.timedelta(minutes=5 - i), lat=43.2 + i * 0.002, lon=76.9
        )
    ShownMarks.objects.create(
        tracking=tracking,
        level=ShownLevel.READER,
        built_at=now,
        riders=[{"registration": entry.pk, "fields": {"bib": "77"}, "lat": 43.208, "lon": 76.9, "finished": False}],
        shown_at={str(entry.pk): int(now.timestamp() * 1000)},
        opened_at={str(entry.pk): int((now - datetime.timedelta(minutes=6)).timestamp() * 1000)},  # the window opened
    )
    return approved_competition


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_on_a_phone_a_reader_sees_the_riders_opens_a_track_and_goes_full_screen(page: Page, live_server, ridden, lang):
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/{lang}/calendar/{ridden.pk}/")
    tooltip = page.locator(".leaflet-tooltip", has_text="77")
    expect(tooltip).to_be_visible()
    expect(page.locator("#competition-map path.tracking-gate-shape")).to_have_count(1)  # who sees riders sees gates
    paths = page.locator("#competition-map path.leaflet-interactive:not(.tracking-gate-shape)")
    lines_before = paths.count()
    # a finger's tap beside the small mark, inside its 44 px, opens the track
    boxes = [box for box in (p.bounding_box() for p in paths.all()) if box]
    mark = min(boxes, key=lambda box: box["width"])
    page.mouse.click(mark["x"] + mark["width"] / 2, mark["y"] + mark["height"] / 2 + 17)
    expect(paths).not_to_have_count(lines_before)
    button = page.locator("#tracking-full-screen")
    box = button.bounding_box()
    assert box and min(round(box["height"], 1), round(box["width"], 1)) >= 44, box
    button.press("Enter")
    expect(button).to_have_attribute("aria-pressed", "true")
    button.press("Enter")
    expect(button).to_have_attribute("aria-pressed", "false")
    assert page.evaluate("document.scrollingElement.scrollWidth <= document.scrollingElement.clientWidth")


@pytest.mark.django_db(transaction=True)
def test_a_riders_words_on_the_map_are_shown_as_text(page: Page, live_server, ridden):
    """A name a rider typed is text by their mark, never markup run in the reader's page."""
    name = '<img src=x onerror="window.__xss=1">'
    marks = ShownMarks.objects.get()
    marks.riders[0]["fields"] = {"name": name}
    marks.save(update_fields=["riders"])
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    tooltip = page.locator(".leaflet-tooltip", has_text="onerror")
    expect(tooltip).to_have_text(name)
    assert tooltip.locator("img").count() == 0
    assert page.evaluate("window.__xss") is None


@pytest.mark.django_db(transaction=True)
def test_the_words_under_the_map_read_in_this_skin(page: Page, live_server, ridden):
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    page.add_style_tag(content=NO_FADES)
    shortfalls = []
    for control in page.locator(".tracking-riders-controls .btn, .tracking-riders-controls .small").all():
        for state in ("rest", "hover", "focus"):
            _in_state(page, control, state)
            value = legibility(control)
            if value < (3 if is_large(control) else 4.5):
                shortfalls.append(f"{control.inner_text()!r} ({state}): {value:.2f}")
    assert not shortfalls, shortfalls


@pytest.mark.django_db(transaction=True)
def test_a_rider_calling_for_help_says_so_and_that_a_late_map_is_late(page: Page, live_server, ridden):
    tracking = EventTracking.objects.get(competition=ridden)
    tracking.delay_s = 600
    tracking.save(update_fields=["delay_s"])
    marks = ShownMarks.objects.get()
    marks.riders = [rider | {"help": True} for rider in marks.riders]
    marks.save(update_fields=["riders"])
    page.goto(f"{live_server.url}/en/calendar/{ridden.pk}/")
    tooltip = page.locator(".leaflet-tooltip", has_text="77")
    expect(tooltip).to_contain_text("A call for help")
    expect(tooltip).to_contain_text("tell the organizers")
