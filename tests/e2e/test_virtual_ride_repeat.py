"""An event tied to a virtual ride, repeated on the virtual ride page (issue #613, FR-016): its "Repeat" opens the page
with the gather form filled as the event's ride was, on the copy's day; "Gather" opens the event form that repeats the
event; a ride no longer on the site leaves the form as it was, and the page says so."""

import datetime
import json
import re
import time
from urllib.parse import quote

import pytest
from django.urls import reverse
from django.utils import timezone
from playwright.sync_api import Frame, Page, expect

from accounts.models import User
from calendar_app import repeat
from calendar_app.models import Competition
from locations.models import Location, timezone_of
from registrations.models import RegistrationCategory
from tests.e2e.conftest import inject_session
from tests.e2e.test_virtual_ride import came_to_its_menu
from tests.language_urls import in_language
from trainer.models import GroupRide, TrainerSettings

TITLE = "Wednesday race"
# what a race on the page sends the site, and what the ride it gathers keeps (trainer.models.GroupRide)
_GATHERED = (
    "route",
    "kind",
    "mode",
    "group_gap_s",
    "itt_interval_s",
    "draft_between_groups",
    "show_ghosts",
    "wind_ms",
    "wind_from_deg",
    "start_m",
    "finish_m",
    "controls",
)
# whether an element is within the trainer's own view: the site's page around its frame scrolls on its own
_IN_VIEW = "el => { const r = el.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; }"


def _member(name: str, role: str) -> User:
    return User.objects.create_user(username=name, email=f"{name}@test.local", password="testpass123!", role=role)


def _ride_event(author: User, **fields) -> tuple[Competition, GroupRide]:
    """An event of `author`'s six days ago in Almaty, with a registration category, and the race it holds -- or a ride
    together, which no event holds -- gathered on the Central loop for 19:00 there and opened by the event's page:
    repeated, it falls on tomorrow (repeat.next_day)."""
    city = (
        Location.add_root(name_ru="KZ", name_en="KZ")
        .add_child(name_ru="Almaty Region", name_en="Almaty Region")
        .add_child(name_ru="Almaty", name_en="Almaty", lat=43.25, lng=76.93)
    )
    zone = timezone_of(city)
    held = timezone.localdate(timezone=zone) - datetime.timedelta(days=6)
    event = Competition.objects.create(
        title_ru=TITLE,
        title_en=TITLE,
        status=Competition.Status.APPROVED,
        submitted_by=author,
        location=city,
        date_start=held,
        registration_enabled=True,
    )
    RegistrationCategory.objects.create(competition=event, name="Elite", laps=5)
    start = datetime.datetime.combine(held, datetime.time(19), tzinfo=zone)
    values = {"route": "center", "route_name": "Central loop", "kind": GroupRide.Kind.RACE, **fields}
    held_by = event if values["kind"] == GroupRide.Kind.RACE else None
    ride = GroupRide.objects.create(host=author, start_at=start, competition=held_by, **values)
    Competition.objects.filter(pk=event.pk).update(virtual_ride=ride.pk)
    event.refresh_from_db()
    return event, ride


def _open_repeat(page: Page, live_server, member: User, event: Competition) -> Frame:
    """The event's "Repeat" as `member` taps it: the virtual ride page the site sends them to, and its trainer."""
    inject_session(page, live_server, member)
    page.goto(live_server.url + in_language(reverse("competition_repeat", args=[event.pk]), "en"))
    assert f"/en/virtual-ride/?repeat={event.pk}&" in page.url, page.url
    trainer = page.frame(url=re.compile(r"virtual-ride\.html"))
    assert trainer is not None
    came_to_its_menu(trainer)
    return trainer


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_a_repeat_opens_the_gather_form_filled_as_the_event_s_ride_was_on_the_copy_s_day(page: Page, live_server):
    organizer = _member("e2e_vr_repeat", User.Role.ORGANIZER)
    event, race = _ride_event(
        organizer,
        mode=GroupRide.Mode.ITT,
        itt_interval_s=45,
        show_ghosts=True,
        wind_ms=6,
        wind_from_deg=270,
        start_m=1899,  # at the Kok-Tobe cable car, one of the route's points
        finish_m=3500,  # at its 3.5th kilometre
        controls=[4301],  # timed at the Museum of Arts
    )
    # the member's own settings with their account -- another route, a workout, the Discord box ticked -- answered
    # only once the ride is read: arriving after the form is filled, they would take its place
    stamp = int(time.time() * 1000)
    data = {"route": "oldtown", "mode": "plan", "mpEvent": False, "discordRoom": True}
    TrainerSettings.objects.create(user=organizer, data=data, saved_at=stamp)
    held = []
    page.route(
        re.compile(r"/api/v1/virtual-ride/settings$"),
        lambda route: held.append(route) if route.request.method == "GET" else route.continue_(),
    )
    # the page names the protocol it speaks (#723)
    with page.expect_response(re.compile(rf"/api/v1/virtual-ride/groups/{race.pk}(\?protocol=\d+)?$")):
        trainer = _open_repeat(page, live_server, organizer, event)
    assert held, "the page never asked for the member's settings"
    held[0].continue_()
    day = repeat.next_day(event)
    # at a date and time: the copy's day, at the ride's time there, on the member's clock (the site's zone)
    expect(trainer.locator("#mpDelay")).to_have_value("at")
    expect(trainer.locator("#mpDate")).to_have_value(day.isoformat())
    expect(trainer.locator("#mpTime")).to_have_value("19:00")
    # its route, a race, a time trial its riders start 45 s apart in, seeing the others as ghosts
    expect(trainer.locator("#routes button[aria-pressed='true'] b")).to_have_text("Central loop")
    expect(trainer.locator("#modeSeg [data-mode='race']")).to_have_attribute("aria-pressed", "true")
    expect(trainer.locator("#mpRaceMode")).to_have_value("itt")
    expect(trainer.locator("#mpRaceInterval")).to_have_value("45")
    expect(trainer.locator("#mpRaceGhosts")).to_be_checked()
    # the calendar box ticked; the Discord box as the member left it
    expect(trainer.locator("#mpEventL")).to_be_visible()
    expect(trainer.locator("#mpEvent")).to_be_checked()
    expect(trainer.locator("#mpDiscord")).to_be_checked()
    said = trainer.evaluate("title => t('mp.repeating', { title })", TITLE)
    expect(trainer.locator("#mpRepeat")).to_have_text(said)
    # brought into the trainer's view, as a link's ride is, its gather button with it
    assert trainer.locator("#mpRepeat").evaluate(_IN_VIEW) and trainer.locator("#mpCreate").evaluate(_IN_VIEW)
    # and what "Gather" would send: the original's race, its wind, start, finish and checkpoints, on the copy's day
    asked = trainer.evaluate("() => mpRace(mpWhen())")
    assert {name: asked.get(name) for name in _GATHERED} == {
        "route": "center",
        "kind": "race",
        "mode": "itt",
        "group_gap_s": 0,
        "itt_interval_s": 45,
        "draft_between_groups": True,
        "show_ghosts": True,
        "wind_ms": 6,
        "wind_from_deg": 270,
        "start_m": 1899,
        "finish_m": 3500,
        "controls": [4301],
    }, asked
    start = datetime.datetime.combine(day, datetime.time(19), tzinfo=event.timezone)
    assert datetime.datetime.fromisoformat(asked["start_at"].replace("Z", "+00:00")) == start, asked


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_gathering_a_repeat_opens_the_event_form_that_repeats_the_event_with_its_categories(page: Page, live_server):
    organizer = _member("e2e_vr_repeat", User.Role.ORGANIZER)
    # a group race, its categories starting two minutes apart, from the 1st kilometre to the Museum of Arts
    event, race = _ride_event(organizer, group_gap_s=120, start_m=1000, finish_m=4301, controls=[1899])
    trainer = _open_repeat(page, live_server, organizer, event)
    expect(trainer.locator("#mpEvent")).to_be_checked()
    with page.expect_navigation(url=re.compile(r"/en/calendar/submit/\?draft=1$")):
        trainer.locator("#mpCreate").click()
    # a race of its own, gathered as the original was, on the copy's day; the original's left as it was
    copy = GroupRide.objects.exclude(pk=race.pk).get(host=organizer)
    assert {name: getattr(copy, name) for name in _GATHERED} == {name: getattr(race, name) for name in _GATHERED}
    assert copy.start_at == datetime.datetime.combine(repeat.next_day(event), datetime.time(19), tzinfo=event.timezone)
    event.refresh_from_db()
    assert event.virtual_ride == race.pk
    # the form repeats the event, with its categories in place of the page's own
    expect(page.locator("input[name=repeat]")).to_have_value(str(event.pk))
    rows = json.loads(page.locator("#categories_json_input").input_value())
    assert [row["name"] for row in rows] == ["Elite"], rows


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_any_member_repeats_a_ride_together_as_a_free_ride_whose_event_repeats_it(page: Page, live_server):
    organizer = _member("e2e_vr_repeat", User.Role.ORGANIZER)
    rider = _member("e2e_vr_repeat_rider", User.Role.PARTICIPANT)
    # the organizer's weekly ride together, in a north wind, from the route's line to the Museum of Arts
    event, ride = _ride_event(organizer, kind=GroupRide.Kind.RIDE, wind_ms=4, wind_from_deg=0, finish_m=4301)
    # the member last rode a race: the free ride is the event's doing and not the mode a new page opens in
    page.add_init_script(
        "localStorage.setItem('virtual-ride:settings', JSON.stringify({ mode: 'race', freeFirst: true }))"
    )
    trainer = _open_repeat(page, live_server, rider, event)
    # a free ride gathers a ride together, whose event anyone adds: the calendar box offered and ticked
    expect(trainer.locator("#modeSeg [data-mode='free']")).to_have_attribute("aria-pressed", "true")
    expect(trainer.locator("#mpEventL")).to_be_visible()
    expect(trainer.locator("#mpEvent")).to_be_checked()
    said = trainer.evaluate("title => t('mp.repeating', { title })", TITLE)
    expect(trainer.locator("#mpRepeat")).to_have_text(said)
    with page.expect_navigation(url=re.compile(r"/en/calendar/submit/\?draft=1$")):
        trainer.locator("#mpCreate").click()
    copy = GroupRide.objects.get(host=rider)
    together = ("route", "kind", "wind_ms", "wind_from_deg", "start_m", "finish_m", "controls")
    assert {name: getattr(copy, name) for name in together} == {name: getattr(ride, name) for name in together}
    expect(page.locator("input[name=repeat]")).to_have_value(str(event.pk))


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_a_repeat_whose_ride_is_gone_leaves_the_form_as_it_was_and_says_so(page: Page, live_server):
    organizer = _member("e2e_vr_repeat", User.Role.ORGANIZER)
    event, race = _ride_event(organizer)
    race.delete()  # its page still names it
    page.add_init_script(
        "localStorage.setItem('virtual-ride:settings', JSON.stringify({ mode: 'free', route: 'oldtown' }))"
    )
    trainer = _open_repeat(page, live_server, organizer, event)
    said = trainer.evaluate("title => t('mp.repeatGone', { title })", TITLE)
    expect(trainer.locator("#mpRepeat")).to_have_text(said)
    assert trainer.locator("#mpRepeat").evaluate(_IN_VIEW)
    # the member's own route and mode, a start in a minute, and the calendar box as they left it
    expect(trainer.locator("#routes button[aria-pressed='true'] b")).to_have_text("Old centre")
    expect(trainer.locator("#modeSeg [data-mode='free']")).to_have_attribute("aria-pressed", "true")
    expect(trainer.locator("#mpDelay")).to_have_value("60")
    expect(trainer.locator("#mpEvent")).not_to_be_checked()


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_a_member_who_may_not_add_a_race_to_the_calendar_is_told_to_repeat_its_event_as_a_ride(page: Page, live_server):
    organizer = _member("e2e_vr_repeat", User.Role.ORGANIZER)
    rider = _member("e2e_vr_repeat_rider", User.Role.PARTICIPANT)
    event, _race = _ride_event(organizer)
    trainer = _open_repeat(page, live_server, rider, event)
    said = trainer.evaluate("title => t('mp.repeatRace', { title })", TITLE)
    expect(trainer.locator("#mpRepeat")).to_have_text(said)
    # a race's event, with its registration, is an organizer's to add; a ride together's is anyone's
    expect(trainer.locator("#mpEventL")).to_be_hidden()
    trainer.locator("#modeSeg [data-mode='free']").click()
    expect(trainer.locator("#mpEventL")).to_be_visible()
    expect(trainer.locator("#mpEvent")).to_be_checked()


def _open_gather(page: Page, live_server, member: User, typed: dict) -> Frame:
    """The site's virtual ride page as the desktop app opens it in the browser (issue #618): what the member typed in
    the app's gather form, in its address."""
    inject_session(page, live_server, member)
    page.goto(live_server.url + in_language(reverse("virtual_ride"), "en") + "?gather=" + quote(json.dumps(typed)))
    trainer = page.frame(url=re.compile(r"virtual-ride\.html"))
    assert trainer is not None
    came_to_its_menu(trainer)
    return trainer


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_a_gather_form_handed_over_by_the_desktop_app_is_filled_to_gather_here(page: Page, live_server):
    organizer = _member("e2e_vr_gather", User.Role.ORGANIZER)
    page.add_init_script(
        "localStorage.setItem('virtual-ride:settings', JSON.stringify({ mode: 'free', route: 'oldtown' }))"
    )
    typed = {
        "route": "center",
        "kind": "race",
        "mode": "itt",
        "itt_interval_s": 45,
        "show_ghosts": True,
        "draft_between_groups": True,
        "group_gap_s": 0,
        "wind_ms": 6,
        "wind_from_deg": 270,
        "start_m": 0,
        "finish_m": None,
        "controls": [],
        "start_at": "2031-05-20T19:30:00+05:00",
    }
    trainer = _open_gather(page, live_server, organizer, typed)
    expect(trainer.locator("#mpRepeat")).to_have_text(trainer.evaluate("t('mp.gathered')"))
    # the app's form as it was typed: its route, a time trial 45 s apart with ghosts, at its date and time on the
    # member's clock, and the calendar box ticked, for the member to gather and check the event's form
    expect(trainer.locator("#routes button[aria-pressed='true'] b")).to_have_text("Central loop")
    expect(trainer.locator("#modeSeg [data-mode='race']")).to_have_attribute("aria-pressed", "true")
    expect(trainer.locator("#mpRaceMode")).to_have_value("itt")
    expect(trainer.locator("#mpRaceInterval")).to_have_value("45")
    expect(trainer.locator("#mpDelay")).to_have_value("at")
    at = trainer.evaluate("iso => { const d = new Date(iso); return [ymd(d), hm(d)]; }", typed["start_at"])
    expect(trainer.locator("#mpDate")).to_have_value(at[0])
    expect(trainer.locator("#mpTime")).to_have_value(at[1])
    expect(trainer.locator("#mpEvent")).to_be_checked()


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_a_gather_link_s_fields_of_the_wrong_kind_are_left_out_and_the_trainer_keeps_working(page: Page, live_server):
    """Any link may carry a gather form (a review, 2026-12-12): its controls as a string were kept in the settings, and
    every later menu -- on every device the account's settings reach -- failed on them."""
    member = _member("e2e_vr_gather_junk", User.Role.PARTICIPANT)
    typed = {
        "route": "center",
        "kind": "race",
        "start_at": "2031-05-20T19:30:00+05:00",
        "controls": "1",
        "start_m": "x",
    }
    trainer = _open_gather(page, live_server, member, typed)
    expect(trainer.locator("#mpRepeat")).to_have_text(trainer.evaluate("t('mp.gathered')"))
    assert trainer.evaluate("[Array.isArray(settings.controls.center), settings.start.from === START_FROM.BEGIN]") == [
        True,
        True,
    ]
    trainer.evaluate("startMenu()")  # the menu drawn anew, as the next visit draws it
    expect(trainer.locator("#routes button[aria-pressed='true'] b")).to_have_text("Central loop")


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_a_gather_form_on_a_route_the_site_does_not_have_fills_nothing_and_says_so(page: Page, live_server):
    member = _member("e2e_vr_gather_gone", User.Role.PARTICIPANT)
    page.add_init_script(
        "localStorage.setItem('virtual-ride:settings', JSON.stringify({ mode: 'free', route: 'oldtown' }))"
    )
    trainer = _open_gather(
        page, live_server, member, {"route": "nowhere", "kind": "ride", "start_at": "2031-05-20T19:30:00+05:00"}
    )
    expect(trainer.locator("#mpRepeat")).to_have_text(trainer.evaluate("t('mp.gatherGone')"))
    expect(trainer.locator("#routes button[aria-pressed='true'] b")).to_have_text("Old centre")
    expect(trainer.locator("#mpEvent")).not_to_be_checked()


@pytest.mark.site_pages
@pytest.mark.django_db(transaction=True)
def test_a_workout_for_all_handed_over_by_the_desktop_app_is_set_for_all_again(page: Page, live_server):
    # the form kept its known fields alone: the workout for all's ids were dropped and block 3 said each rides their
    # own (review, cycle 3)
    organizer = _member("e2e_vr_gather_plan", User.Role.ORGANIZER)
    typed = {"route": "center", "kind": "plan", "start_m": 0, "finish_m": None, "controls": [], "ready_id": 5,
             "start_at": "2031-05-20T19:30:00+05:00"}  # fmt: skip
    trainer = _open_gather(page, live_server, organizer, typed)
    expect(trainer.locator("#mpRepeat")).to_have_text(trainer.evaluate("t('mp.gathered')"))
    expect(trainer.locator("#modeSeg [data-mode='plan']")).to_have_attribute("aria-pressed", "true")
    expect(trainer.locator("#mpPlanFor")).to_have_value("all")
    assert trainer.evaluate("settings.planPick") == {"src": "ready", "id": 5}
