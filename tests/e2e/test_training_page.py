"""The Training page in a browser (issue #712): a workout made in the editor, a ready one taken, a plan file taken in,
the FTP proposed accepted, the curves in 3D -- on a phone, its fields and buttons in reach and nothing off its edge."""

import datetime
import json
import re
import threading
import uuid

import pytest
from allauth.account.models import EmailAddress
from django.utils import timezone, translation
from django.utils.translation import gettext
from playwright.sync_api import Page, Route, expect

from accounts.models import ManagedMember, User
from assistant import llm
from calendar_app.views import date_range_words
from tests.e2e.conftest import inject_session
from tests.e2e.contrast import drawn, ratio
from trainer.models import VirtualRide
from trainer.records import route_names_by_language
from training import workouts
from training.models import FtpValue, ReadyWorkout, Workout
from training.steps import expand

_LASTS = "Time, h:mm:ss"  # the field of a step that lasts a time


@pytest.fixture
def member(db):
    user = User.objects.create_user(
        username="rider", email="rider@example.com", password="pw", api_token=uuid.uuid4(), first_name="Rider",
        role=User.Role.PARTICIPANT,
    )  # fmt: skip
    EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
    return user


def _open(page: Page, live_server, member, part=""):
    page.set_viewport_size({"width": 390, "height": 844})  # a phone
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/en/training/{part}")
    expect(page.locator("#training-main")).not_to_contain_text("Loading")


def _tab(page: Page, name: str):
    return page.get_by_role("tab", name=name, exact=True)


def _editor(page: Page):
    """The editor on screen: over a workout there is, the new one's waits under it with what is typed there."""
    return page.locator(".training-editor:visible")


def _until(page: Page, so):
    """Waits for it ten seconds at most: a page that never asks is a failure, not a run without an end."""
    for _ in range(200):
        if so():
            return
        page.wait_for_timeout(50)
    pytest.fail("It never came")


def _all_time(member):
    # the days Progress and Records open with are the last three months: a ride of a day named in a test leaves them
    User.objects.filter(pk=member.pk).update(training_display={"period": "all"})


def _nothing_off_the_edge(page: Page):
    wide = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    assert wide <= 1, f"the page scrolls sideways by {wide} px"


@pytest.mark.django_db(transaction=True)
def test_a_member_makes_a_workout_in_the_editor_and_deletes_it(page: Page, live_server, member):
    _open(page, live_server, member)
    page.get_by_label("Name", exact=True).fill("Tempo 2 x 15")
    page.get_by_role("button", name="Add a block").click()
    _nothing_off_the_edge(page)
    page.get_by_role("button", name="Save").click()
    expect(page.locator(".list-group-item")).to_contain_text("Tempo 2 x 15")
    made = Workout.objects.get(owner=member)
    assert made.steps[0]["kind"] == "power" and made.steps[1]["kind"] == "repeat"
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator(".list-group-item").get_by_role("button", name="Delete").click()
    expect(page.locator(".list-group-item")).to_have_count(0)
    assert not Workout.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_a_step_lasts_a_time_typed_as_hours_minutes_and_seconds_or_a_distance(page: Page, live_server, member):
    """The length was "Minutes" or "Metres", and 4 min 50 s stood in its field as 4.83 (the maintainer, 2026-12-28)."""
    cues = [{"at_s": 90, "text": "spin"}]
    workouts.create(member, member, name="Tempo", steps=[{"kind": "power", "min": 290 / 60, "w": 150, "cues": cues}])
    _open(page, live_server, member)
    page.locator(".list-group-item").get_by_role("button", name="Edit").click()
    editor = _editor(page)
    length, lasts = editor.get_by_label("Length"), editor.get_by_label(_LASTS)
    expect(length.locator("option")).to_have_text(["Time", "Distance", "Until the rider goes on"])
    expect(lasts).to_have_value("0:04:50")
    expect(editor.get_by_label("Into the step, h:mm:ss")).to_have_value("0:01:30")
    lasts.click()  # taken whole: typed over
    for digit, shown in zip("13000", ("0:00:01", "0:00:13", "0:01:30", "0:13:00", "1:30:00"), strict=True):
        page.keyboard.press(digit)  # a phone's number pad has no colon
        expect(lasts).to_have_value(shown)
    lasts.evaluate("field => field.setSelectionRange(4, 4)")  # put right in its middle, 1:30|:00
    page.keyboard.press("Backspace")
    expect(lasts).to_have_value("0:13:00")
    page.keyboard.press("5")
    expect(lasts).to_have_value("1:35:00")
    lasts.evaluate("field => field.setSelectionRange(1, 1)")  # before a colon, 1|:35:00
    page.keyboard.press("Delete")  # the digit after it: the colon alone would stand there again
    expect(lasts).to_have_value("0:15:00")
    length.focus()
    page.keyboard.press("Tab")  # come to by the keyboard and typed, a click into it no longer takes the whole time
    page.keyboard.type("450")
    expect(lasts).to_have_value("0:04:50")
    lasts.click()
    page.keyboard.press("7")
    expect(lasts).to_have_value("0:45:07")
    for typed, left, why in (
        ("0:00:00", "0:00:00", "A time from 0:00:01 to 6:00:00"),
        ("6:00:01", "6:00:01", "A time from 0:00:01 to 6:00:00"),
        ("90:20", "1:30:20", ""),  # with a computer's colons, and the hour carried over
    ):
        lasts.press("ControlOrMeta+a")
        lasts.press_sequentially(typed)
        lasts.press("Tab")
        expect(lasts).to_have_value(left)
        assert lasts.evaluate("field => field.validationMessage") == why
    page.get_by_role("button", name="Save").click()
    expect(page.locator(".list-group-item")).to_be_visible()  # the plan is back in the editor's place
    (step,) = Workout.objects.get(owner=member).steps
    assert round(step["min"] * 60, 6) == 5420 and step["cues"] == cues
    page.locator(".list-group-item").get_by_role("button", name="Edit").click()
    length.select_option("dist_m")
    expect(editor.get_by_label("Distance, m")).to_have_value("1000")
    expect(lasts).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_the_editor_stops_a_wrong_number_at_its_field_and_says_the_rest_in_the_page_s_words(
    page: Page, live_server, member
):
    _open(page, live_server, member)
    page.goto(f"{live_server.url}/ru/training/")
    editor = page.locator(".training-editor")
    numbers, save = editor.locator("fieldset input[type=number]"), editor.locator("button[type=submit]")
    lasts, watts, top = editor.locator("fieldset input[inputmode=numeric]").first, numbers.nth(0), numbers.nth(1)
    editor.locator("input").first.fill("Tempo")

    def refused(field) -> bool:
        save.click()
        return field.evaluate("e => !e.checkValidity() && document.activeElement === e")

    for field, wrong, right in (
        (watts, "5000", "150"),
        (watts, "", "150"),
        (lasts, "6:00:01", "0:05:00"),
        (top, "100", ""),
    ):
        field.fill(wrong)
        assert refused(field), wrong
        field.fill(right)
    editor.locator("fieldset .btn-outline-danger").first.click()
    save.click()
    with translation.override("ru"):
        expect(page.get_by_role("alert")).to_contain_text(gettext("at least one step is needed"))
    assert not Workout.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_a_save_without_the_site_or_the_sign_in_says_so_in_the_page_s_words(page: Page, live_server, member):
    """(review, 2026-12-25) "Failed to fetch", "Unauthorized" and "CSRF check Failed" stood on the Russian and Kazakh
    pages, and an answer cut off half way was taken for an empty one."""
    _open(page, live_server, member)
    with translation.override("ru"):
        gone = gettext("no connection with the site, try again in a minute")
        out = gettext("you are signed out: sign in again in another tab, then press once more")
    lists = "**/api/v1/training/workouts?*"
    page.route(lists, lambda route: route.fulfill(content_type="application/json", body='[{"id": 1, "na'))
    page.goto(f"{live_server.url}/ru/training/")
    expect(page.get_by_role("alert")).to_contain_text(gone)
    page.unroute(lists)
    page.goto(f"{live_server.url}/ru/training/")
    editor = page.locator(".training-editor")
    editor.locator("input").first.fill("Tempo")
    save = "**/api/v1/training/workouts"

    def says(words: str):
        editor.locator("button[type=submit]").click()
        expect(page.get_by_role("alert").first).to_contain_text(words)
        page.get_by_role("alert").first.evaluate("e => e.remove()")

    page.route(save, lambda route: route.abort())
    says(gone)
    page.unroute(save)
    page.context.clear_cookies(name="sessionid")
    says(out)
    page.context.clear_cookies()
    says(out)
    expect(editor.locator("input").first).to_have_value("Tempo")
    assert not Workout.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_a_save_that_failed_is_told_on_once_the_list_it_did_not_wait_for_has_come(page: Page, live_server, member):
    """The new workout's form stands there before the member's list is read (issue #813): as it came, the list took the
    failure away, told for a blink. What comes of a later press takes it away, as before."""
    lists, save, late = "**/training/workouts?today=*", "**/api/v1/training/workouts", list[Route]()
    _open(page, live_server, member)
    page.route(lists, lambda route: late.append(route))
    page.route(save, lambda route: route.abort())
    page.goto(f"{live_server.url}/en/training/")
    editor, told = page.locator(".training-editor"), page.get_by_role("alert")
    editor.locator("input").first.fill("Tempo")
    editor.get_by_role("button", name="Save").click()
    expect(told).to_contain_text("no connection with the site")
    late.pop().continue_()
    expect(page.locator(".training-to-list")).to_have_text("List of workouts: 0")
    expect(told).to_contain_text("no connection with the site")
    page.unroute_all()
    editor.get_by_role("button", name="Save").click()
    expect(page.locator(".list-group-item")).to_contain_text("Tempo")
    expect(told).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_a_list_that_did_not_come_is_not_told_of_once_it_was_asked_for_again(page: Page, live_server, member):
    """(review) The page's first list, slow, failed after a save had asked for another: "no connection" stood over the
    list with the workout in it."""
    lists, late = "**/training/workouts?today=*", list[Route]()
    _open(page, live_server, member)
    page.route(lists, lambda route: late.append(route), times=1)
    page.goto(f"{live_server.url}/en/training/")
    page.locator(".training-editor input").first.fill("Tempo")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.locator(".list-group-item")).to_contain_text("Tempo")
    with page.expect_event("requestfailed"):
        late.pop().abort()
    page.wait_for_timeout(100)  # what would be said of it
    expect(page.get_by_role("alert")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_a_save_the_site_did_is_not_told_as_lost_when_its_answer_is_cut_off(page: Page, live_server, member):
    """(review, 2026-12-25) Told "no connection, try again", its member pressed Save once more: two workouts."""

    def half(route):
        answer = route.fetch()
        route.fulfill(response=answer, body=answer.body()[:20])

    _open(page, live_server, member)
    page.locator(".training-editor input").first.fill("Tempo")
    page.route("**/api/v1/training/workouts", half)
    page.locator(".training-editor button[type=submit]").click()
    expect(page.locator(".list-group-item")).to_contain_text("Tempo")
    expect(page.get_by_role("alert")).to_have_count(0)
    assert Workout.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_what_was_deleted_meanwhile_is_told_so_in_the_page_s_words(page: Page, live_server, member):
    """(review, 2026-12-25) "Not Found" stood on the Russian and Kazakh pages."""
    Workout.objects.create(owner=member, author=member, name="Tempo", steps=[{"kind": "power", "min": 30, "w": 150}])
    _open(page, live_server, member)
    page.goto(f"{live_server.url}/kk/training/")
    row = page.locator(".list-group-item")
    expect(row).to_be_visible()
    Workout.objects.all().delete()
    page.on("dialog", lambda dialog: dialog.accept())
    row.locator("button.btn-outline-danger").click()
    with translation.override("kk"):
        expect(page.get_by_role("alert")).to_contain_text(gettext("it is no longer here: open the page again"))


@pytest.mark.django_db(transaction=True)
def test_a_cue_left_empty_is_dropped_when_the_workout_is_saved(page: Page, live_server, member):
    # (review) a cue added and left without words made the save refused
    _open(page, live_server, member)
    page.get_by_label("Name", exact=True).fill("Steady")
    page.get_by_role("button", name="Add a cue").first.click()
    page.get_by_role("button", name="Save").click()
    expect(page.locator(".list-group-item")).to_contain_text("Steady")
    assert "cues" not in Workout.objects.get(owner=member).steps[0]


@pytest.mark.django_db(transaction=True)
def test_a_ready_workout_is_taken_and_a_plan_file_taken_in(page: Page, live_server, member, tmp_path):
    ReadyWorkout.objects.all().delete()  # a new database still holds the site's own
    ReadyWorkout.objects.create(
        group="base", name="Ru", name_ru="Ru", name_kk="Kk", name_en="Recovery",
        steps=[{"kind": "power", "min": 45, "pct": 50}],
    )  # fmt: skip
    _open(page, live_server, member)
    _tab(page, "Ready workouts").click()
    page.get_by_role("button", name="Take").click()
    expect(page.locator(".list-group-item")).to_contain_text("Recovery")
    plan = tmp_path / "plan.json"
    day = (timezone.localdate() + datetime.timedelta(days=1)).isoformat()
    easy = {"type": "interval", "duration_seconds": 2100, "targets": [{"type": "power", "low": 125, "high": 135}]}
    plan.write_text(json.dumps([{"name": "Easy spin", "sport": "cycling", "date": day, "steps": [easy]}]))
    _tab(page, "Plan file").click()
    held: list[Route] = []
    page.route("**/workouts/import", lambda route: held.append(route))
    with page.expect_request("**/workouts/import"):
        page.locator("input[type=file]").set_input_files(str(plan))
    expect(page.get_by_role("button", name="Load a plan file")).to_be_disabled()  # chosen again, it was taken in twice
    held[0].continue_()
    expect(page.get_by_role("status")).to_have_text("Taken in from the plan file: 1")
    expect(page.locator(".list-group-item")).to_contain_text(["Easy spin"])
    assert Workout.objects.get(owner=member, name="Easy spin").steps[0]["w_hi"] == 135


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [360, 1280])
def test_a_ready_workout_hidden_far_down_the_list_leaves_the_page_where_it_is(page: Page, live_server, member, width):
    """(review) Drawn anew, the list threw its owner back to its heading at every press; taken away while the new one
    was fetched, it left the page short, and the browser threw them to its foot or its top."""
    User.objects.filter(pk=member.pk).update(role=User.Role.OWNER)
    steps = [{"kind": "power", "min": 30, "w": 150}]
    ReadyWorkout.objects.all().delete()
    for number in range(12):
        ReadyWorkout.objects.create(group="base", name=f"R{number}", name_en=f"Ready {number}", steps=steps)
    _open(page, live_server, member)
    page.set_viewport_size({"width": width, "height": 664})
    _tab(page, "Ready workouts").click()
    for number in (2, 9):  # looked at, they stand open in the list drawn anew (issue #800)
        page.locator(".training-ready .border-top", has_text=f"Ready {number}").locator("summary").click()
    expect(page.locator(".training-steps")).to_have_count(2)
    hide = page.locator(".training-ready .border-top", has_text="Ready 9").get_by_role("button", name="Hide")
    hide.scroll_into_view_if_needed()
    before = page.evaluate("scrollY")
    assert before > 500
    hide.click()
    row = page.locator(".training-ready .border-top", has_text="Ready 9")
    expect(row.get_by_role("button", name="Show")).to_be_visible()
    assert page.evaluate("scrollY") == pytest.approx(before, abs=100)
    expect(page.locator(".training-steps")).to_have_count(2)
    expect(row.locator(".training-steps")).to_be_visible()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [360, 1280])
def test_a_copy_opens_under_its_workout_s_buttons_one_at_a_time(page: Page, live_server, member, width):
    # over the page it threw its button screens down (the maintainer, 2026-12-24), and a second one stood beside the
    # first (2026-12-29)
    kid = User.objects.create_user(username="kid", email="kid@example.com", password="pw", first_name="Kid")
    ManagedMember.objects.create(manager=member, member=kid, accepted_at=timezone.now())
    steps = [{"kind": "power", "min": 30, "w": 150}]
    for number in range(9):
        Workout.objects.create(owner=member, author=member, name=f"Mine {number}", steps=steps)
    _open(page, live_server, member)
    page.set_viewport_size({"width": width, "height": 780})
    boxes = page.locator(".training-copy")
    for number in (0, 8, 4, 4):
        row = page.locator(".list-group-item", has_text=f"Mine {number}")
        button = row.get_by_role("button", name="Copy to a member")
        button.click()
        expect(row.locator(".training-copy")).to_contain_text(f"Copy to a member: Mine {number}")
        expect(boxes).to_have_count(1)
        expect(boxes).to_be_in_viewport(ratio=1)
        expect(button).to_be_in_viewport(ratio=1)  # above it, neither left out of sight
    boxes.get_by_role("button", name="Cancel").click()
    expect(boxes).to_have_count(0)


_LOOKED_AT = [  # every kind of a step, of a length and of a target
    {"kind": "ramp", "min": 10, "from": {"pct": 50}, "to": {"pct": 75}, "role": "warmup"},
    {"kind": "repeat", "times": 3, "steps": [
        {"kind": "power", "min": 0.25, "w": 300, "cad": 85, "cad_hi": 95, "cues": [{"at_s": 5, "text": "Stand up"}]},
        {"kind": "free", "dist_m": 500},
    ]},
    {"kind": "gear", "min": 5, "f": 1, "r": 3, "cad": 80},
    {"kind": "free", "dist_m": 1250, "role": "rest"},
    {"kind": "ramp", "min": 2, "from": {"w": 100}, "to": {"pct": 90}},
    {"kind": "power", "open": True, "pct": 42.5, "pct_hi": 50, "hr": 120, "name": "Home"},
]  # fmt: skip


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("ftp", [200, None])
def test_workouts_unfold_in_their_places_any_number_of_them_at_once(page: Page, live_server, member, ftp):
    """(issue #800) The Plan named the workouts alone: what each one is was seen on the virtual ride only."""
    if ftp:
        FtpValue.objects.create(user=member, day=timezone.localdate(), watts=ftp, kind="accepted")
    ReadyWorkout.objects.all().delete()
    ready = [{"kind": "gear", "min": 90, "f": 1, "r": 3, "cad": 80}, {"kind": "free", "min": 5, "role": "cooldown"}]
    cue = {"at_s": 0, "text_ru": "Ru", "text_kk": "Kk", "text_en": "Easy now"}
    ready[1]["cues"] = [cue, {"at_s": 60, "text_ru": "Po-russki"}]
    ReadyWorkout.objects.create(group="base", name="R", name_en="Pyramid", steps=ready)
    Workout.objects.create(owner=member, author=member, name="Mine", steps=_LOOKED_AT, description="In the hills")
    free = [{"kind": "free", "min": 8, "role": "interval"}, {"kind": "free", "min": 60}, {"kind": "free", "open": True}]
    Workout.objects.create(owner=member, author=member, name="Test", steps=free, date=timezone.localdate())
    _open(page, live_server, member)
    page.set_viewport_size({"width": 320, "height": 780})
    _tab(page, "Ready workouts").click()
    page.locator(".training-ready").wait_for()
    expect(page.locator(".training-steps")).to_have_count(0)
    folds = page.locator(".training-fold")
    mine, test, pyramid = (folds.filter(has=page.get_by_text(name, exact=True)) for name in ("Mine", "Test", "Pyramid"))
    expect(pyramid).to_be_visible()  # the list has come: over the other two, it takes them from under a press
    below = """e => e.getBoundingClientRect().top
      - e.closest(".training-look").querySelector("summary").getBoundingClientRect().top"""
    folded = page.get_by_text("In the hills").evaluate(below)
    for fold in (mine, test, pyramid):
        fold.locator("summary").click()
    expect(mine.locator("figure")).to_be_visible()
    # its description stays right under its name
    assert page.get_by_text("In the hills").evaluate(below) == pytest.approx(folded, abs=1)
    ramp, home = "100 \u2192 150 W (50 \u2192 75% of FTP)", "85\u2013100 W (42.5\u201350% of FTP)"
    mixed = f"2:00, 100 W \u2192 {'180 W (90% of FTP)' if ftp else '90% of FTP'}"
    if not ftp:
        ramp, home = "50 \u2192 75% of FTP", "42.5\u201350% of FTP"
    assert mine.locator(".training-steps").first.inner_text().split("\n") == [
        f"Warm-up, 10:00, {ramp}", "3 \u00d7", "0:15, 300 W, 85\u201395 rpm", "0:05 Stand up", "500 m, free",
        "5:00, gear 1\u00d73, 80 rpm", "Rest, 1.25 km, free", mixed, f"Home, until the rider goes on, {home}, 120 bpm",
    ]  # fmt: skip
    # a bar a step with a power, the repeats laid out; with no FTP the watts have nothing to be measured against
    expect(mine.locator("polygon")).to_have_count(6 if ftp else 2)
    expect(mine.locator("polygon title").first).to_have_text(f"Warm-up, 10:00, {ramp}")
    # each as long as its step and as high as its power at both ends: from and to by the seconds of the workout, W or %
    ridden: list[list[float]] = [[0, 600, 50, 75], [1305, 1365, 46.25, 46.25]]
    if ftp:
        ridden = [[0, 600, 100, 150], [600, 615, 300, 300], [675, 690, 300, 300], [750, 765, 300, 300]]
        ridden += [[1185, 1305, 100, 180], [1305, 1365, 92, 92]]
    second, high = 1365 / 600, (300 if ftp else 75) / 76
    points = "all => all.map(e => e.getAttribute('points').split(' ').map(Number))"
    for step, (x, _, _, y, x2, y2, *_) in zip(ridden, mine.locator("polygon").evaluate_all(points), strict=True):
        assert [x * second, x2 * second, (80 - y) * high, (80 - y2) * high] == pytest.approx(step, abs=5)
    bar, picture = mine.locator("polygon").first, mine.locator("svg")
    expect(bar).to_have_css("fill-opacity", "1")  # its colour stands out as it is, in every skin
    assert ratio(drawn(picture, "colour:" + bar.evaluate("e => getComputedStyle(e).fill")), drawn(picture, "fill")) >= 3
    expect(mine.get_by_role("img")).to_have_count(0)  # a screen reader says it once: the words under the picture
    range_ = "92\u2013300 W" if ftp else "46.25\u201375% of FTP"  # a range by its middle, as the ride holds it
    expect(mine.locator("figcaption")).to_have_text(f"Power by step: {range_}, 17:45+ in all")
    expect(test.locator("polygon")).to_have_count(0)  # nothing to draw: its length and its steps
    expect(test).to_contain_text("1:08:00+ in all")
    assert test.locator(".training-steps").inner_text().split("\n") == [
        "Interval, 8:00, free", "1:00:00, free", "Until the rider goes on, free",
    ]  # fmt: skip
    expect(pyramid.locator("figcaption")).to_have_text("Cadence by step: 80 rpm, 1:35:00 in all")
    said = pyramid.locator(".training-steps").inner_text().split("\n")
    assert said[-2:] == ["Easy now", "1:00 Po-russki"]  # in the page's language, else in the first there is
    for fold in (mine, test, pyramid):
        expect(fold.locator(".training-steps").first).to_be_visible()
        assert fold.locator("summary").evaluate("e => e.getBoundingClientRect().height") >= 44
    _nothing_off_the_edge(page)
    mine.locator("summary").click()
    expect(mine.locator(".training-steps").first).to_be_hidden()
    expect(test.locator(".training-steps")).to_be_visible()
    page.goto(f"{live_server.url}/ru/training/")
    mine.locator("summary").click()
    expect(mine).to_contain_text("42,5\u201350% FTP")  # a fraction as the page's language writes one
    expect(mine).to_contain_text("1,25 \u043a\u043c, ")


@pytest.mark.django_db(transaction=True)
def test_a_share_of_ftp_is_told_in_the_watts_the_ride_gives(page: Page, live_server, member):
    """(#825 review) Half a watt went up on the Plan and to the even one in the ride: 85% of 250 is 212 W there."""
    FtpValue.objects.create(user=member, day=timezone.localdate(), watts=250, kind="accepted")
    steps = [{"kind": "power", "min": 1, "pct": share, "pct_hi": share + 4} for share in range(41, 152, 2)]
    Workout.objects.create(owner=member, author=member, name="Mine", steps=steps)
    _open(page, live_server, member)
    fold = page.locator(".training-fold").filter(has=page.get_by_text("Mine", exact=True))
    fold.locator("summary").click()
    ridden = expand(steps, 250)["steps"]
    assert fold.locator(".training-steps").inner_text().split("\n") == [
        f"1:00, {ride['w_lo']}\u2013{ride['w_hi']} W ({step['pct']}\u2013{step['pct_hi']}% of FTP)"
        for step, ride in zip(steps, ridden, strict=True)
    ]
    held = [ride["w"] for ride in ridden]  # the middles, by which its picture is drawn
    expect(fold.locator("figcaption")).to_contain_text(f"{min(held)}\u2013{max(held)} W")


@pytest.mark.django_db(transaction=True)
def test_a_workout_planned_in_intervals_icu_is_looked_at_before_it_is_brought(page: Page, live_server, member):
    """(issue #800) Its steps are asked for as it is unfolded, once, and again after a read that failed."""
    from tests.test_virtual_ride_intervals import _connected

    _connected(member)
    listed = {"date": "2030-05-06", "duration_s": 1800, "workout_id": None}
    names = {3: "Hills", 4: "Spin"}
    page.route(
        "**/training/intervals/workouts",
        lambda route: route.fulfill(json=[{"id": key, "name": name, **listed} for key, name in names.items()]),
    )
    steps = [{"kind": "power", "min": 30, "pct": 90}]
    asked: list[str] = []

    def one(route: Route):
        asked.append(route.request.url.rsplit("/", 1)[1])
        if asked == ["3"]:
            return route.fulfill(status=503, json={"detail": "intervals.icu answered 500"})
        return route.fulfill(json={"id": 3, "name": "Hills", **listed, "description": "Up the hill", "steps": steps})

    page.route("**/training/intervals/workouts/*", one)
    _open(page, live_server, member)
    _tab(page, "From intervals.icu").click()
    hills, spin = (page.locator(".training-planned", has_text=name) for name in names.values())
    hills.locator("summary").click()
    expect(hills.get_by_role("alert")).to_have_text("Something went wrong: intervals.icu answered 500")
    hills.locator("summary").click()  # folded, and unfolded again: asked again
    hills.locator("summary").click()
    expect(hills).to_contain_text("Up the hill")
    expect(hills.get_by_role("alert")).to_have_count(0)
    expect(hills.locator(".training-steps")).to_have_text("30:00, 90% of FTP")
    for _twice in range(2):
        hills.locator("summary").click()
    expect(hills.locator(".training-steps")).to_be_visible()
    spin.locator("summary").click()
    expect(spin.locator(".training-steps")).to_be_visible()
    assert asked == ["3", "3", "4"]  # what is there is not asked for again: it would have been before the last one
    expect(hills.get_by_role("button", name="Bring here")).to_be_visible()
    _nothing_off_the_edge(page)
    assert not Workout.objects.filter(owner=member).exists()  # looked at, nothing is kept


def _with_every_list(page: Page, live_server, member, width: int):
    """The plan of a member who has all that it opens: ready workouts by the dozen, intervals.icu, a mentee."""
    from tests.test_virtual_ride_intervals import _connected

    _connected(member)
    kid = User.objects.create_user(username="kid", email="kid@example.com", password="pw", first_name="Kid")
    ManagedMember.objects.create(manager=member, member=kid, accepted_at=timezone.now())
    steps = [{"kind": "power", "min": 30, "w": 150}]
    for number in range(12):
        ReadyWorkout.objects.create(group="base", name=f"R{number}", name_en=f"Ready {number}", steps=steps)
    Workout.objects.create(owner=member, author=member, name="Mine", steps=steps)
    _open(page, live_server, member)
    page.set_viewport_size({"width": width, "height": 780})


_PLANNED = [{"id": n, "date": "2030-05-06", "name": f"Planned {n}", "workout_id": None} for n in range(6)]
_SHOWS = {  # what each tab shows, by words of its own
    "New workout": "Add a step",
    "Ready workouts": "Ready 11",
    "From intervals.icu": "Planned 5",
    "Plan file": "Load a plan file",
}


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [360, 768, 1280])
def test_the_ways_to_add_a_workout_are_tabs_over_what_each_shows(page: Page, live_server, member, width):
    """(the maintainer, issue #813) Buttons under what they opened, none of them marked: which of them was looked at had
    to be guessed. The new workout's form is open on every visit, a plan file is the last."""
    page.route("**/api/v1/training/intervals/workouts", lambda route: route.fulfill(json=_PLANNED))
    _with_every_list(page, live_server, member, width)
    tabs, panels = page.get_by_role("tab"), page.get_by_role("tabpanel")
    expect(tabs).to_have_text(list(_SHOWS))
    box = tabs.first.bounding_box()
    assert box and box["height"] >= 44
    # on the page: a tab under the phone's first screen is scrolled to
    places = "all => all.map(el => el.getBoundingClientRect()).map(b => [b.x, b.y + scrollY, b.width, b.height])"
    where = tabs.evaluate_all(places)
    page.locator(".training-editor input").first.fill("Typed")
    for name in ("Ready workouts", "Plan file", "From intervals.icu", "Ready workouts", "New workout"):
        _tab(page, name).click()
        expect(page.get_by_role("tab", selected=True)).to_have_text(name)
        expect(panels).to_have_count(1)  # the others are hidden
        expect(panels).to_contain_text(_SHOWS[name])
        assert tabs.evaluate_all(places) == where  # nothing under the finger moves
        _nothing_off_the_edge(page)
    expect(page.locator(".training-editor input").first).to_have_value("Typed")  # it waited in its tab
    page.keyboard.press("ArrowRight")
    expect(page.get_by_role("tab", selected=True)).to_have_text("Ready workouts")
    expect(page.get_by_role("tab", selected=True)).to_be_focused()
    # the member's own list stands beside them all, on a phone and a tablet under them, a link there on its own line
    mine, link = page.locator("#training-list"), page.get_by_role("link", name="List of workouts: 1")
    expect(mine).to_contain_text("Mine")
    ready, listed = panels.bounding_box(), mine.bounding_box()
    assert ready and listed
    if width < 992:
        assert listed["y"] >= ready["y"] + ready["height"]
        row, way = page.get_by_role("tablist").bounding_box(), link.bounding_box()
        assert row and way and way["y"] >= row["y"] + row["height"] and way["x"] == pytest.approx(row["x"], abs=1)
        link.click()
        expect(mine.get_by_role("heading", name="List of workouts")).to_be_in_viewport()
    else:
        expect(link).to_have_count(0)
        assert listed["x"] >= ready["x"] + ready["width"] and listed["y"] < where[0][1] + 10
    page.reload()
    expect(page.get_by_role("tab", selected=True)).to_have_text("New workout")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
@pytest.mark.parametrize("width", [320, 360])
def test_the_tabs_stand_whole_in_one_row_on_a_phone(page: Page, live_server, member, lang, width):
    _with_every_list(page, live_server, member, width)
    page.goto(f"{live_server.url}/{lang}/training/")
    page.locator(".training-ride").wait_for()
    tabs = page.locator(".training-tabs .btn").evaluate_all(
        """all => all.map(e => { const words = document.createRange(); words.selectNodeContents(e);
            const frame = e.getBoundingClientRect(), text = words.getBoundingClientRect(), look = getComputedStyle(e);
            return { name: e.textContent, top: frame.top, height: frame.height, left: text.left - frame.left,
                right: frame.right - text.right, lines: Math.round(text.height / parseFloat(look.lineHeight)),
                size: parseFloat(look.fontSize) }; })"""
    )
    assert len(tabs) == 4 and len({tab["top"] for tab in tabs}) == 1
    for tab in tabs:
        assert tab["lines"] <= 2 and tab["size"] >= 12 and tab["height"] >= 44, tab
        # 8 px, less half a one for rounding, as test_interface_rules has it
        assert min(tab["left"], tab["right"]) >= (7.5 if width >= 360 else 0), tab
    _nothing_off_the_edge(page)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [360, 1280])
def test_a_workout_added_is_said_where_it_was_with_the_way_to_it(page: Page, live_server, member, width):
    """The list may be screens below on a phone: a press that showed nothing there was taken for one not felt."""
    _with_every_list(page, live_server, member, width)
    page.route("**/api/v1/training/intervals/workouts", lambda route: route.fulfill(json=_PLANNED))
    editor = page.locator(".training-editor")
    editor.locator("input").first.fill("Tempo")
    editor.get_by_role("button", name="Add a step").click()
    said, late = page.locator("#training-panel-new").get_by_role("status"), list[Route]()
    page.route("**/training/workouts?today=*", lambda route: late.append(route))
    with page.expect_request("**/training/workouts?today=*"):
        editor.get_by_role("button", name="Save").click()
    page.wait_for_timeout(100)
    expect(said).to_have_count(0)  # the way to it would lead nowhere yet
    page.unroute("**/training/workouts?today=*")
    late.pop().continue_()
    expect(said).to_have_text("Added to the list: Tempo")
    expect(said).to_be_in_viewport()
    way = said.get_by_role("link", name="Tempo")
    expect(way).to_be_focused()
    expect(editor.locator("input").first).to_have_value("")  # the next one's
    expect(editor.locator("fieldset")).to_have_count(1)
    way.click()
    expect(page.locator(".list-group-item", has_text="Tempo")).to_be_in_viewport()
    # a ready one, twice: the line under its own row, once
    _tab(page, "Ready workouts").click()
    row = page.locator(".training-ready .border-top", has_text="Ready 9")
    day = (timezone.localdate() + datetime.timedelta(days=3)).isoformat()
    for typed in (day, ""):
        row.locator("input[type=date]").fill(typed or "")
        with page.expect_response("**/training/workouts?today=*"):
            row.get_by_role("button", name="Take").click()
        expect(row.get_by_role("status")).to_have_text("Added to the list: Ready 9")
        expect(row.get_by_role("status")).to_be_in_viewport()
        expect(row.locator("input[type=date]")).to_have_value("")  # its day was for the one taken
    taken = Workout.objects.filter(owner=member, name="Ready 9").order_by("pk")
    assert [str(workout.date) for workout in taken] == [day, "None"]
    # one planned in intervals.icu: its button becomes the way to it
    made = {"id": taken[1].pk, "name": "Ready 9"}
    page.route("**/api/v1/training/intervals/fetch/3", lambda route: route.fulfill(status=201, json=made))
    _tab(page, "From intervals.icu").click()
    planned = page.locator(".training-planned", has_text="Planned 3")
    planned.get_by_role("button", name="Bring here").click()
    here = planned.get_by_role("link", name="Already here")
    expect(here).to_be_focused()
    expect(planned.get_by_role("button")).to_have_count(0)
    here.press("Enter")
    expect(page.locator(f"#training-workout-{taken[1].pk}")).to_be_in_viewport()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [360, 1280])
def test_a_workout_edited_is_come_back_to_and_what_was_typed_beside_it_is_there(page: Page, live_server, member, width):
    steps = [{"kind": "power", "min": 30, "w": 150}]
    for number in range(9):
        Workout.objects.create(owner=member, author=member, name=f"Mine {number}", steps=steps)
    _open(page, live_server, member)
    page.set_viewport_size({"width": width, "height": 780})
    page.locator(".training-editor input").first.fill("Typed")
    row, editor = page.locator(".list-group-item", has_text="Mine 4"), _editor(page)
    for pressed, name in (("Cancel", "Mine 4"), ("Save", "Mine 4, longer")):
        row.get_by_role("button", name="Edit").click()
        expect(page.locator(".training-plan")).to_be_hidden()  # one thing at a time
        expect(editor).to_have_count(1)
        expect(editor.locator("input").first).to_have_value("Mine 4")
        editor.locator("input").first.fill("Mine 4, longer")
        editor.get_by_role("button", name=pressed, exact=True).click()
        expect(editor.locator("input").first).to_have_value("Typed")
        expect(row.locator("summary")).to_contain_text(name)
        expect(row.locator("summary")).to_be_focused()
        expect(row).to_be_in_viewport()
    assert Workout.objects.filter(name="Mine 4, longer").count() == 1


@pytest.mark.django_db(transaction=True)
def test_a_new_workout_is_begun_again_once_asked(page: Page, live_server, member):
    _open(page, live_server, member)
    editor = page.locator(".training-editor")
    clear, name = editor.get_by_role("button", name="Clear"), editor.locator("input").first
    assert _asked(page, "accept", clear.click) == []  # nothing in it to lose
    name.fill("Tempo")
    assert _asked(page, "dismiss", clear.click) == [_LOST]
    expect(name).to_have_value("Tempo")
    assert _asked(page, "accept", clear.click) == [_LOST]
    expect(name).to_have_value("")


@pytest.mark.django_db(transaction=True)
def test_the_tab_of_a_service_not_connected_says_how_to_connect_it(page: Page, live_server, member):
    _open(page, live_server, member)
    _tab(page, "From intervals.icu").click()
    way = page.get_by_role("tabpanel").get_by_role("link")
    expect(way).to_contain_text("Connect intervals.icu: bring the workouts planned there into your plan")
    expect(way).to_have_attribute("href", re.compile("#service-intervals$"))
    # another's is not the mentor's to connect
    page.context.clear_cookies()
    _open(page, live_server, _mentor_of(member), f"?member={member.pk}")
    expect(page.get_by_role("tab")).to_have_text(["New workout", "Ready workouts", "Plan file"])


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("what", ["Save", "Take", "Copy"])
def test_a_button_pressed_again_before_the_site_has_answered_asks_it_once(page: Page, live_server, member, what):
    """(the maintainer, 2026-12-29) Nothing told that the press was taken, and each further one made one more of the
    same workout."""
    _with_every_list(page, live_server, member, 390)
    if what == "Save":
        page.locator(".training-editor input").first.fill("Mine")
    elif what == "Take":
        _tab(page, "Ready workouts").click()
    else:
        page.get_by_role("button", name="Copy to a member").click()
    button = page.get_by_role("button", name=what, exact=True).last
    expect(button).to_be_enabled()
    asked: list[Route] = []
    page.route("**/api/v1/training/**", lambda route: asked.append(route))
    pressed = button.element_handle()

    def pressed_in_vain():
        pressed.evaluate("e => { e.click(); e.click(); }")
        page.wait_for_timeout(100)  # what it would ask
        return len(asked)

    assert pressed_in_vain() == 1
    assert pressed.is_disabled()
    with page.expect_request("**/api/v1/training/workouts*"):  # the list with what was made
        asked[0].continue_()
    assert pressed_in_vain() == 2  # nor till that is drawn
    asked[1].continue_()
    expect(page.get_by_role("link", name=f"List of workouts: {1 if what == 'Copy' else 2}")).to_be_visible()
    assert Workout.objects.count() == 2  # the one there was and the one made


@pytest.mark.django_db(transaction=True)
def test_a_tab_s_list_is_asked_for_once_at_a_time(page: Page, live_server, member):
    """The ready workouts are read once a visit, those planned in intervals.icu each time: more may be planned there."""
    _with_every_list(page, live_server, member, 390)
    held: dict[str, list[Route]] = {"Ready workouts": [], "From intervals.icu": []}
    page.route("**/api/v1/training/ready", lambda route: held["Ready workouts"].append(route))
    page.route("**/api/v1/training/intervals/workouts", lambda route: held["From intervals.icu"].append(route))
    for name, times in {"Ready workouts": 1, "From intervals.icu": 2}.items():
        for _again in range(3):
            _tab(page, name).click()
            _tab(page, "New workout").click()
        page.wait_for_timeout(100)  # what it would ask
        assert len(held[name]) == 1
        held[name][0].fulfill(json=_PLANNED if times == 2 else [])
        page.wait_for_timeout(100)  # its drawing: in a tab not on screen, it takes nothing's place
        expect(page.locator(".training-editor")).to_be_visible()
        _tab(page, name).click()
        page.wait_for_timeout(100)
        assert len(held[name]) == times


@pytest.mark.django_db(transaction=True)
def test_a_failure_is_said_once_and_goes_as_the_next_press_works(page: Page, live_server, member):
    down = {"detail": "intervals.icu did not answer"}
    answers = [{"status": 503, "json": down}] * 3 + [{"json": _PLANNED}]
    page.route("**/api/v1/training/intervals/workouts", lambda route: route.fulfill(**answers.pop(0)))
    _with_every_list(page, live_server, member, 1280)
    said = page.locator(".alert-danger")
    for _press in range(3):
        _tab(page, "New workout").click()
        with page.expect_response("**/api/v1/training/intervals/workouts"):
            _tab(page, "From intervals.icu").click()
        expect(page.get_by_role("tabpanel").locator(".alert-danger")).to_contain_text(down["detail"])
        expect(said).to_have_count(1)
    _tab(page, "New workout").click()
    _tab(page, "From intervals.icu").click()
    expect(page.get_by_role("tabpanel")).to_contain_text("Planned 5")
    expect(said).to_have_count(0)
    page.on("dialog", lambda dialog: dialog.accept())
    delete = page.locator(".list-group-item").get_by_role("button", name="Delete")
    page.route("**/api/v1/training/workouts/*", lambda route: route.abort())
    for _press in range(2):
        delete.click()
        page.wait_for_timeout(100)
        expect(said).to_have_count(1)
    _tab(page, "New workout").click()  # gone on from: no word of the former press
    expect(said).to_have_count(0)
    delete.click()
    expect(said).to_have_count(1)
    page.unroute("**/api/v1/training/workouts/*")
    delete.click()
    expect(said).to_have_count(0)
    expect(page.locator(".list-group-item")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_the_history_goes_on_past_the_years_just_read_and_says_what_came_in_one_line(page: Page, live_server, member):
    """Every run set the same years under the last one's (the maintainer, 2026-12-29); over the parts, a line more with
    each year moved the page (issue #834)."""
    from tests.test_virtual_ride_intervals import _connected

    _connected(member)
    this_year, refused, asked = timezone.localdate().year, [True], list[int]()

    def read(route: Route):
        year = int(route.request.url.rsplit("/", 1)[1])
        if year == this_year - 1 and refused and refused.pop():
            return route.fulfill(status=429, json={"detail": "Too many requests: wait a few minutes"})
        came = int(year not in asked)  # within the hour it is told as it was left
        asked.append(year)
        told = {"came": came, "already": 1 - came, "failed": [], "older": year > this_year - 2, "kept": not came}
        route.fulfill(json=told)

    page.route("**/api/v1/training/sync/week", lambda r: r.fulfill(json={"came": 0, "already": 0, "failed": []}))
    page.route("**/api/v1/training/sync/year/*", read)
    _open(page, live_server, member, "progress/")
    go, line = page.get_by_role("button", name="Fetch the whole history"), page.locator("#training-history p")
    parts, top = page.locator(".training-parts"), "el => el.getBoundingClientRect().top"
    at = parts.evaluate(top)
    go.click()
    # a year refused was passed by, and the whole history told as read without it (review)
    expect(page.locator(".alert-danger")).to_contain_text("Too many requests")
    expect(line).to_have_text(f"{this_year}: 1 new, 0 already here")
    page.evaluate("scrollTo(0, 0)")
    assert abs(parts.evaluate(top) - at) < 0.1  # a line of text shorter
    go.press("Enter")
    years = f"The whole history is here. {this_year - 2} \u2013 {this_year}"
    expect(line).to_have_text(f"{years}: 2 new, 1 already here")
    expect(page.locator(".alert-danger")).to_have_count(0)
    expect(go).to_be_focused()  # greyed, it drops the focus
    go.press("Enter")
    # nothing was asked of intervals.icu: a ride put there since is not here, and the line said the history was (review)
    expect(line).to_have_text("Read less than an hour ago: press again later for newer rides.")
    assert asked[-3:] == [this_year, this_year - 1, this_year - 2] and len(asked) == 7
    page.evaluate("scrollTo(0, 0)")
    assert abs(parts.evaluate(top) - at) < 0.1
    refused.append(True)
    expect(go).to_be_enabled()
    go.press("Enter")
    expect(page.locator(".alert-danger")).to_contain_text("Too many requests")
    page.get_by_role("link", name="Records").click()
    page.wait_for_url("**/training/records/")
    expect(page.locator("#training-main")).to_contain_text("Period")
    expect(go).to_be_enabled()  # refused, it goes on by itself nowhere
    assert len(asked) == 8


@pytest.mark.django_db(transaction=True)
def test_the_history_is_fetched_over_the_parts_goes_on_in_another_and_its_numbers_are_drawn(
    page: Page, live_server, member
):
    """(the maintainer, issue #834) At the foot of Progress nobody found the button that brings the years' curves."""
    from tests.test_virtual_ride_intervals import _connected

    _connected(member)
    this_year, held, drawn, reading = timezone.localdate().year, list[Route](), list[str](), [True]

    def read(route: Route):
        if not route.request.url.endswith(f"/{this_year}"):
            if held and reading and reading.pop():  # the site reads it still, for the part left
                return route.fulfill(status=423, json={"detail": "intervals.icu is being asked for this year"})
            held.append(route)
        else:  # once one is held, read a moment ago in the part before
            route.fulfill(json={"came": 0 if held else 2, "already": 3 if held else 1, "failed": [], "older": True})

    page.route("**/api/v1/training/sync/week", lambda r: r.fulfill(json={"came": 0, "already": 0, "failed": []}))
    page.route("**/api/v1/training/sync/year/*", read)
    page.on("request", lambda r: drawn.append(r.url) if "/api/v1/training/records" in r.url else None)
    _open(page, live_server, member)
    go, line = page.get_by_role("button", name="Fetch the whole history"), page.locator("#training-history p")
    top = "el => el.getBoundingClientRect().top"
    assert go.evaluate(top) < page.locator(".training-parts").evaluate(top)
    go.click()
    expect(line).to_have_text(f"{this_year}: 2 new, 1 already here")
    _until(page, lambda: held)
    page.get_by_role("link", name="Records").click()
    page.wait_for_url("**/training/records/")
    expect(go).to_be_disabled()  # goes on by itself
    expect(page.locator("#training-main")).to_contain_text("Period")
    expect(page.locator("#training-main")).not_to_contain_text("Loading")
    _until(page, lambda: len(held) == 2)
    assert not reading
    expect(page.locator(".alert-danger")).to_have_count(0)
    assert len(drawn) == 1
    held[1].fulfill(json={"came": 5, "already": 0, "failed": [], "older": False})
    expect(line).to_have_text(f"The whole history is here. {this_year - 1} \u2013 {this_year}: 5 new, 3 already here")
    expect(go).to_be_enabled()
    assert len(drawn) == 2
    page.get_by_role("link", name="Plan").click()
    page.wait_for_url("**/training/")
    expect(go).to_be_enabled()  # over: nothing goes on
    # Safari breaks a year's request off before it leaves a page it keeps: come back to, the run goes on (review)
    years = "**/api/v1/training/sync/year/*"
    page.unroute(years)
    page.route(years, lambda route: route.abort())
    go.click()
    expect(page.locator(".alert-danger")).to_have_count(1)
    page.unroute(years)
    page.route(years, lambda route: held.append(route))
    page.evaluate("dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }))")
    expect(go).to_be_disabled()
    expect(page.locator(".alert-danger")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_as_the_history_comes_its_button_at_the_foot_of_progress_stays_and_nothing_typed_is_lost(
    page: Page, live_server, member
):
    """(#834 review) The charts that came threw the button a screen down, and a weight typed as they came was gone."""
    from tests.test_virtual_ride_intervals import _connected

    connection = _connected(member)
    connection.history_read_at = timezone.now()
    connection.save()
    years, numbers = list[Route](), list[Route]()
    page.route("**/api/v1/training/sync/week", lambda r: r.fulfill(json={"came": 0, "already": 0, "failed": []}))
    page.route("**/api/v1/training/sync/year/*", lambda route: years.append(route))
    _open(page, live_server, member, "progress/")
    go, data = page.get_by_role("button", name="Fetch the whole history"), page.locator(".training-data")
    page.route("**/api/v1/training/progress*", lambda route: numbers.append(route))
    go.click()
    _until(page, lambda: years)
    page.get_by_role("link", name="Plan").click()  # no button there: it goes on once back at it
    page.wait_for_url("**/training/")
    page.unroute("**/api/v1/training/progress*")
    page.get_by_role("link", name="Progress").click()
    expect(go).to_be_disabled()
    expect(data.locator("form input[type=number]")).to_be_visible()
    page.route("**/api/v1/training/progress*", lambda route: numbers.append(route))
    _until(page, lambda: len(years) == 2)
    go.scroll_into_view_if_needed()
    volume = data.locator("[data-fold=volume] > summary")
    volume.evaluate("el => el.focus({ preventScroll: true })")
    top = "el => Math.round(el.getBoundingClientRect().top)"
    was, foot = go.evaluate(top), page.evaluate("document.documentElement.scrollHeight")
    years[1].fulfill(json={"came": 3, "already": 0, "failed": [], "older": False})
    expect(data).to_have_attribute("inert", "")
    _until(page, lambda: numbers)
    found = numbers[0].fetch().json()
    found["weight"] = [{"day": "2026-11-01", "value": 70}, {"day": "2026-12-01", "value": 71}]
    week = {"rides": 2, "hours": 3, "km": 60, "climb_m": 500, "kcal": 900, "estimate": False}
    found["weeks"] = [{"week": f"2026-{month:02d}-02", **week} for month in range(2, 12)]
    numbers[0].fulfill(json=found)
    expect(go).to_be_enabled()
    expect(data).not_to_have_attribute("inert", "")
    assert page.evaluate("document.documentElement.scrollHeight") > foot
    assert go.evaluate(top) == was
    expect(volume).to_be_focused()  # the keyboard was sent to the button
    go.click()
    _until(page, lambda: len(years) == 3)
    data.locator("form input[type=number]").fill("71.5")
    years[2].fulfill(json={"came": 0, "already": 3, "failed": [], "older": False})
    expect(go).to_be_enabled()
    expect(data.locator("form input[type=number]")).to_have_value("71.5")


@pytest.mark.django_db(transaction=True)
def test_progress_opens_at_its_top_though_the_history_ends_before_its_numbers_are_here(page: Page, live_server, member):
    """(#834 review) The button, not under them yet, was held where it was not: the page was thrown to its foot."""
    from tests.test_virtual_ride_intervals import _connected

    connection = _connected(member)
    connection.history_read_at = timezone.now()
    connection.save()
    nothing, week = {"came": 0, "already": 0, "failed": []}, list[Route]()
    page.route("**/api/v1/training/sync/week", lambda r: r.fulfill(json=nothing))
    page.route("**/api/v1/training/sync/year/*", lambda r: r.fulfill(json={**nothing, "older": False}))
    _open(page, live_server, member, "progress/")
    page.evaluate("left => sessionStorage.setItem(left, '1')", f"training-history-{member.pk}-{connection.pk}")
    page.route("**/api/v1/training/sync/week", lambda route: week.append(route))
    with page.expect_response("**/api/v1/training/sync/year/*"):
        page.reload()
    week[0].fulfill(json=nothing)
    go = page.get_by_role("button", name="Fetch the whole history")
    expect(go).to_be_enabled()
    expect(go).not_to_be_in_viewport()
    assert page.evaluate("scrollY") == 0


@pytest.mark.django_db(transaction=True)
def test_a_history_left_half_read_goes_on_for_nobody_else_signed_in_in_the_tab(page: Page, live_server, member):
    """(#834 review) Another account's years were read with no press of theirs."""
    from tests.test_virtual_ride_intervals import _connected

    other = User.objects.create_user(
        username="other", email="other@example.com", password="pw", api_token=uuid.uuid4(), role=member.role
    )  # fmt: skip
    EmailAddress.objects.create(user=other, email=other.email, verified=True, primary=True)
    _connected(member), _connected(other)
    years = list[Route]()
    page.route("**/api/v1/training/sync/year/*", lambda route: years.append(route))
    _open(page, live_server, member)
    go = page.get_by_role("button", name="Fetch the whole history")
    go.click()
    _until(page, lambda: years)
    _open(page, live_server, other)
    expect(go).to_be_enabled()
    _open(page, live_server, member)
    expect(go).to_be_disabled()
    assert [r.request.url.rsplit("/", 1)[1] for r in years] == [str(timezone.localdate().year)] * 2


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("late", ["what was made", "the plan with it"])
def test_what_is_typed_in_the_editor_stays_as_an_earlier_press_is_answered(page: Page, live_server, member, late):
    """(review, 2026-12-29) "Take", then a new workout begun: the plan was drawn over the editor as the answer came."""
    _with_every_list(page, live_server, member, 390)
    _tab(page, "Ready workouts").click()
    held, asked = list[Route](), "**/take*" if late == "what was made" else "**/training/workouts?*"
    page.route(asked, lambda route: held.append(route))
    with page.expect_request(asked):
        page.get_by_role("button", name="Take").first.click()
    _tab(page, "New workout").click()
    page.locator(".training-editor input").first.fill("Mine")
    page.unroute(asked)
    with page.expect_response(asked):
        held[0].continue_()
    page.wait_for_timeout(300)  # what would be drawn of it
    expect(page.locator(".training-editor input").first).to_have_value("Mine")
    expect(page.locator(".list-group-item")).to_have_count(2)  # the one there was and the one taken


@pytest.mark.django_db(transaction=True)
def test_a_workout_saved_is_not_made_again_as_the_list_after_it_was_not_read(page: Page, live_server, member):
    """(review, 2026-12-29) The page said "try again in a minute", and "Save" pressed again made one more."""
    _open(page, live_server, member)
    page.locator(".training-editor input").first.fill("Mine")
    page.route("**/training/workouts?*", lambda route: route.abort())
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.locator(".alert-danger")).to_be_visible()
    expect(page.get_by_role("status")).to_have_text("Added to the list: Mine")  # done, and said so
    page.unroute("**/training/workouts?*")
    page.get_by_role("button", name="Save", exact=True).click()  # of the empty editor: nothing without a name
    page.locator(".training-editor input").first.fill("The next one")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.locator(".list-group-item")).to_have_count(2)
    expect(page.locator(".alert-danger")).to_have_count(0)
    assert sorted(workout.name for workout in Workout.objects.all()) == ["Mine", "The next one"]


@pytest.mark.django_db(transaction=True)
def test_an_owner_adds_and_edits_a_ready_workout_and_is_back_at_it(page: Page, live_server, member):
    User.objects.filter(pk=member.pk).update(role=User.Role.OWNER)
    ReadyWorkout.objects.all().delete()  # a new database still holds the site's own
    steps = [{"kind": "power", "min": 30, "w": 150}]
    for number in range(9):
        ReadyWorkout.objects.create(group="base", name=f"R{number}", name_en=f"Ready {number}", steps=steps)
    _open(page, live_server, member)
    _tab(page, "Ready workouts").click()
    editor, rows = _editor(page), page.locator(".training-ready .border-top")
    rows.filter(has_text="Ready 5").get_by_role("button", name="Edit").click()
    editor.get_by_label("Name (en)", exact=True).fill("Ready 5, longer")
    for lang in ("ru", "kk"):
        editor.get_by_label(f"Name ({lang})", exact=True).fill("Longer")
    editor.get_by_role("button", name="Save").click()
    expect(rows.filter(has_text="Ready 5, longer").locator("summary")).to_be_focused()
    expect(rows.filter(has_text="Ready 5, longer")).to_be_in_viewport()
    expect(page.get_by_role("tab", selected=True)).to_have_text("Ready workouts")
    add = page.get_by_role("button", name="Add a ready workout")
    add.click()
    editor.get_by_role("button", name="Cancel").click()
    expect(add).to_be_focused()
    add.click()
    for lang in ("ru", "kk", "en"):
        editor.get_by_label(f"Name ({lang})", exact=True).fill("One more")
    editor.get_by_role("button", name="Save").click()
    expect(rows.filter(has_text="One more").locator("summary")).to_be_focused()
    expect(rows).to_have_count(10)


@pytest.mark.django_db(transaction=True)
def test_the_ftp_proposed_is_accepted_and_the_curves_turn_to_3d(page: Page, live_server, member):
    today = timezone.localdate()
    FtpValue.objects.create(user=member, day=today, watts=262, kind="estimate", proposed=True)
    VirtualRide.objects.create(
        user=member, route="center", duration_s=3600, distance_m=30000, finished_at=timezone.now(), ridden_on=today,
        power_source="measured", peak_5s_w=800, peak_10s_w=780, peak_30s_w=600, peak_1m_w=450, peak_2m_w=380,
        peak_3m_w=340, peak_4m_w=320, peak_5m_w=300, peak_8m_w=280, peak_10m_w=270, peak_15m_w=260, peak_20m_w=250,
        peak_30m_w=240, peak_60m_w=220,
    )  # fmt: skip
    _open(page, live_server, member, "progress/")
    page.get_by_role("button", name="Accept").press("Enter")
    # drawn again once accepted, and not read out whole: the FTP in use is, the focus sent to it
    expect(page.locator(".training-data")).to_have_attribute("aria-live", "off")
    expect(page.locator(".training-ftp")).to_have_text("FTP now: 262 W")
    expect(page.locator(".training-ftp")).to_be_focused()
    assert FtpValue.objects.filter(user=member, kind="accepted", watts=262).exists()
    _nothing_off_the_edge(page)
    page.goto(f"{live_server.url}/en/training/records/")
    page.get_by_role("button", name="3D").click()
    # the same button, now offering the lines back
    expect(page.get_by_role("button", name="2D")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("canvas.training-3d")).to_be_visible()
    _nothing_off_the_edge(page)


@pytest.mark.django_db(transaction=True)
def test_a_record_says_the_day_and_the_time_it_was_set(page: Page, live_server, member):
    at = timezone.make_aware(datetime.datetime(2026, 6, 1, 18, 32))  # the site's zone, and the page's in the tests
    VirtualRide.objects.create(
        user=member, route="kosmostantsiya", route_name="Kosmostantsiya", duration_s=1933, route_time_s=1933,
        route_laps=1, distance_m=10000, finished_at=at, ridden_on=at.date(), power_source="measured", avg_power_w=201,
        peak_5s_w=800,
    )  # fmt: skip
    _all_time(member)
    _open(page, live_server, member, "records/")
    rows = page.locator("#training-main tbody tr")
    # the day and the time on a line of their own, under what the record is of
    said = [["Kosmostantsiya 01.06.2026, 18:32", "32:13", "1", "201"], ["5 s 01.06.2026, 18:32", "800"]]
    for n, cells in enumerate(said):
        expect(rows.nth(n).locator("td")).to_have_text(cells, use_inner_text=True)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("language", ["ru", "kk", "en"])
def test_a_phone_shows_every_column_of_the_records(page: Page, live_server, member, language: str):
    """(review) The day under a short name made the table wider: 201 W, the last column, read "20" on 360 px."""
    at = timezone.make_aware(datetime.datetime(2026, 12, 28, 18, 32))
    for route, names in route_names_by_language().items():
        VirtualRide.objects.create(
            user=member, route=route, route_name=names[language], duration_s=4933, route_time_s=4933, route_laps=1,
            distance_m=30000, finished_at=at, ridden_on=at.date(), power_source="measured", avg_power_w=201,
            peak_5s_w=1200,
        )  # fmt: skip
    _all_time(member)
    _open(page, live_server, member)
    page.set_viewport_size({"width": 360, "height": 780})
    page.goto(f"{live_server.url}/{language}/training/records/")
    box = page.locator("#training-main .table-responsive")
    expect(box.first.locator("tbody tr")).to_have_count(len(route_names_by_language()))
    assert box.evaluate_all("all => all.map(box => box.scrollWidth - box.clientWidth)") == [0, 0, 0]
    _nothing_off_the_edge(page)


@pytest.mark.django_db(transaction=True)
def test_a_workout_s_file_keeps_its_name_in_any_language(page: Page, live_server, member):
    # (review) a Russian or Kazakh name was stripped to its Latin letters alone: "Recovery" in Russian came as ".zwo"
    word = "\u0412\u043e\u0441\u0441\u0442\u0430\u043d\u043e\u0432\u043b\u0435\u043d\u0438\u0435"
    Workout.objects.create(
        owner=member, author=member, name=f"{word} 1/2", date=timezone.localdate(),
        steps=[{"kind": "power", "min": 30, "w": 150}],
    )  # fmt: skip
    _open(page, live_server, member)
    with page.expect_download() as got:
        page.get_by_role("button", name=".zwo").click()
    assert got.value.suggested_filename == f"{word} 1 2.zwo"


@pytest.mark.django_db(transaction=True)
def test_progress_is_drawn_when_the_week_s_read_from_intervals_icu_fails(page: Page, live_server, member):
    # (review) a failed read of the week hid the FTP, its Accept, the weight form and the volume behind one error
    from tests.test_virtual_ride_intervals import _connected

    _connected(member)
    FtpValue.objects.create(user=member, day=timezone.localdate(), watts=262, kind="estimate", proposed=True)
    page.route(
        "**/api/v1/training/sync/week",
        lambda route: route.fulfill(status=503, json={"detail": "intervals.icu did not answer"}),
    )
    _open(page, live_server, member, "progress/")
    expect(page.get_by_role("status")).to_contain_text("intervals.icu did not answer")
    expect(page.get_by_role("button", name="Accept")).to_be_visible()
    expect(page.get_by_role("heading", name="Weight")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_a_week_read_that_went_well_says_what_came_and_nothing_failed(page: Page, live_server, member):
    # (review) a read that went well answers ``failed: []``, which showed an empty "Something went wrong" every time
    from tests.test_virtual_ride_intervals import _connected

    _connected(member)
    page.route(
        "**/api/v1/training/sync/week",
        lambda route: route.fulfill(status=200, json={"came": 2, "already": 0, "failed": [], "older": None}),
    )
    _open(page, live_server, member, "progress/")
    expect(page.locator(".alert-success")).to_contain_text("From intervals.icu: 2 new rides.")
    expect(page.locator(".alert-warning")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_no_beat_is_in_two_heart_rate_zones(page: Page, live_server, member):
    # (review) the zones' table showed "116-143" and "143-162": a beat of 143 in two zones
    from training.models import ThresholdHr

    ThresholdHr.objects.create(user=member, day=timezone.localdate(), bpm=170)
    _open(page, live_server, member, "progress/")
    zones = page.locator("table").filter(has_text="Zone 1").locator("tbody tr")
    assert zones.all_inner_texts() == [
        "Zone 1\t<116",
        "Zone 2\t116\u2013142",
        "Zone 3\t143\u2013161",
        "Zone 4\t162\u2013179",
        "Zone 5\t180+",
    ]


@pytest.mark.parametrize(("lang", "width"), [("en", 360), ("kk", 360), ("kk", 320)])
@pytest.mark.django_db(transaction=True)
def test_the_training_parts_fit_a_narrow_phone(page: Page, live_server, member, lang, width):
    # (review) its own buttons, wider than the site's view switch, ran 52 px past a 360 px phone in Kazakh
    page.set_viewport_size({"width": width, "height": 740})
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/{lang}/training/")
    expect(page.locator(".training-parts .btn.active")).to_have_attribute("aria-current", "page")
    _nothing_off_the_edge(page)


@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
@pytest.mark.django_db(transaction=True)
def test_the_weight_typed_is_in_sight_on_a_narrow_phone(page: Page, live_server, member, lang):
    # (review) beside its day and the Russian button the field had 13 px for the 36 of "102.5" at 320 px wide, and on a
    # phone 34 at 360, 18 in the designers' skins
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/{lang}/training/progress/")
    kg = page.locator("#training-main form input[type=number]")
    kg.fill("102.5")
    for width in (320, 360, 375):
        page.set_viewport_size({"width": width, "height": 740})
        cut = kg.evaluate("i => i.scrollWidth - i.clientWidth")
        assert cut <= 0, (width, cut, kg.bounding_box())
        _nothing_off_the_edge(page)


@pytest.mark.parametrize("lang", ["en", "kk"])
@pytest.mark.django_db(transaction=True)
def test_every_button_and_fold_on_progress_takes_a_finger_on_a_phone(page: Page, live_server, member, lang):
    # interface rule 9 (review): Progress's Delete, Add and Accept, and its folds, were 25-33 px tall on a phone
    from training.models import ThresholdHr, WeightEntry

    WeightEntry.objects.create(user=member, day=timezone.localdate(), kg="68.5", where="training")
    ThresholdHr.objects.create(user=member, day=timezone.localdate(), bpm=170)
    FtpValue.objects.create(user=member, day=timezone.localdate(), watts=262, kind="estimate", proposed=True)
    page.set_viewport_size({"width": 360, "height": 780})
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/{lang}/training/progress/")
    expect(page.locator("#training-main h2").first).to_be_visible()
    page.locator("#training-main details").evaluate_all("folds => folds.forEach(f => { f.open = true; })")
    short = page.evaluate(
        """() => [...document.querySelectorAll('#training-main button, #training-main summary')]
            .map(e => [e.textContent.trim(), Math.round(e.getBoundingClientRect().height)])
            .filter(([, h]) => h > 0 && h < 44)"""
    )
    assert short == [], short
    _nothing_off_the_edge(page)


def _mentor_of(member):
    mentor = User.objects.create_user(
        username="mentor", email="mentor@example.com", password="pw", role=User.Role.PARTICIPANT
    )
    EmailAddress.objects.create(user=mentor, email=mentor.email, verified=True, primary=True)
    ManagedMember.objects.create(manager=mentor, member=member, accepted_at=timezone.now())
    return mentor


def _weights_read(response):
    return "/training/weight" in response.url and response.request.method == "GET"


@pytest.mark.django_db(transaction=True)
def test_a_weight_added_or_deleted_leaves_progress_where_it_stood(page: Page, live_server, member):
    """(review) A mentor was thrown up the page by either, the list they were at out of sight; and a keyboard goes on
    from the button pressed, or the one now in its place."""
    from training.models import FtpValue, ThresholdHr, WeightEntry

    today = timezone.localdate()
    for ago in (30, 20, 10):  # charts over the weights
        day = today - datetime.timedelta(days=ago)
        FtpValue.objects.create(user=member, day=day, watts=250 - ago, kind=FtpValue.Kind.ESTIMATE)
        ThresholdHr.objects.create(user=member, day=day, bpm=170)
    for ago in range(1, 60, 7):
        day = today - datetime.timedelta(days=ago)
        WeightEntry.objects.create(user=member, day=day, kg=70, where="training")
        VirtualRide.objects.create(
            user=member, route="center", duration_s=3600, distance_m=30000, finished_at=timezone.now(), ridden_on=day
        )
    _open(page, live_server, _mentor_of(member), f"progress/?member={member.pk}")
    typed = page.get_by_role("spinbutton", name="Weight, kg")  # the chart is called so too
    typed.fill("68.5")
    typed.evaluate("e => e.scrollIntoView({block: 'center', behavior: 'instant'})")
    top = "e => e.getBoundingClientRect().top"
    before = typed.evaluate(top)
    with page.expect_response(_weights_read):
        page.get_by_role("button", name="Add", exact=True).click()
    expect(typed).to_have_value("")  # the page is drawn anew
    assert typed.evaluate(top) == pytest.approx(before, abs=2)
    expect(page.get_by_role("button", name="Add", exact=True)).to_be_focused()
    page.get_by_text("Weight entries").click()
    row = page.get_by_role("row").filter(has=page.get_by_role("button", name="Delete")).nth(4)
    row.evaluate("e => e.scrollIntoView({block: 'center', behavior: 'instant'})")
    before = row.evaluate(top)
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_response(_weights_read):
        row.get_by_role("button", name="Delete").click()
    expect(page.get_by_role("row").filter(has=page.get_by_role("button", name="Delete"))).to_have_count(9)
    assert row.evaluate(top) == pytest.approx(before, abs=2)  # the next one, where the deleted one was
    expect(row.get_by_role("button", name="Delete")).to_be_focused()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("part", ["", "progress/", "records/"])
def test_choosing_whose_training_brings_the_same_part_of_theirs_at_once(page: Page, live_server, member, part):
    """A button had to be pressed after the choice (the maintainer, 2026-12-28)."""
    _open(page, live_server, _mentor_of(member), part)
    own, theirs = f"{live_server.url}/en/training/{part}", f"{live_server.url}/en/training/{part}?member={member.pk}"
    whose, title = page.get_by_label("Whose training"), page.locator(".training h1")
    expect(page.locator(".training-member button")).to_have_count(0)
    for _ in range(2):  # and again after Back, whose list says its own page's name once more
        expect(whose).to_have_value("")
        whose.select_option(str(member.pk))
        page.wait_for_url(lambda url: url == theirs)
        expect(title).to_contain_text(member.public_display_name)
        expect(whose).to_have_value(str(member.pk))
        expect(whose).to_be_focused()
        page.go_back()
        page.wait_for_url(lambda url: url == own)
    whose.select_option(str(member.pk))
    page.wait_for_url(lambda url: url == theirs)
    whose.select_option(label="My own")
    expect(title).to_have_text("Training")
    assert page.url.split("?")[0] == own


_LOST = "The changes on this page are not saved and will be lost. Go on all the same?"


def _asked(page: Page, answer: str, press) -> list[str]:
    """What the page asked at ``press``, each question answered with ``answer``: accept or dismiss."""
    asked: list[str] = []

    def told(dialog) -> None:
        asked.append(dialog.message)
        getattr(dialog, answer)()

    page.on("dialog", told)
    press()
    page.remove_listener("dialog", told)
    return asked


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("part", "opened", "field", "value"),
    [
        ("", "", ".training-editor textarea", "Easy"),
        ("", "Edit", ".training-editor:visible textarea", "Easy"),
        ("", "Ready workouts", ".training-ready input[type=date]", "2030-05-06"),
        ("", "Copy to a member", ".training-copy input[type=date]", "2030-05-06"),
        ("progress/", "", "#training-main input[type=number]", "68.5"),
    ],
)
def test_another_person_chosen_asks_before_what_is_filled_in_is_lost(
    page: Page, live_server, member, part, opened, field, value
):
    """A workout half made went with the page as soon as another person was chosen (the maintainer, 2026-12-28)."""
    mentor, steps = _mentor_of(member), [{"kind": "power", "min": 9, "w": 90}]
    ReadyWorkout.objects.all().delete()  # a new database still holds the site's own
    ReadyWorkout.objects.create(group="base", name="R", name_en="Ready 0", steps=steps)
    Workout.objects.create(owner=mentor, author=mentor, name="Mine", steps=steps)
    _open(page, live_server, mentor, part)
    own, whose = page.url, page.get_by_label("Whose training")
    if opened:
        page.get_by_role("button", name=opened).or_(_tab(page, opened)).click()
    page.locator(field).fill(value)
    assert _asked(page, "dismiss", lambda: whose.select_option(str(member.pk))) == [_LOST]
    expect(whose).to_have_value("")  # the one whose training stays under it
    expect(page.locator(field)).to_have_value(value)
    assert page.url == own
    assert _asked(page, "accept", lambda: whose.select_option(str(member.pk))) == [_LOST]
    page.wait_for_url(f"**/en/training/{part}?member={member.pk}")


@pytest.mark.django_db(transaction=True)
def test_what_the_browser_cannot_read_yet_counts_as_filled_in(page: Page, live_server, member):
    """(review) A day typed without its year, as a minus alone here, has no value: it went without a question."""
    _open(page, live_server, member, "progress/")
    page.get_by_role("spinbutton", name="Weight, kg").press_sequentially("-")
    plan = page.locator(".training-parts").get_by_role("link", name="Plan")
    assert _asked(page, "dismiss", plan.click) == [_LOST]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("part", "field", "value", "save", "read"),
    [
        ("", ".training-editor:visible input[maxlength='120']", "Tempo", "Save", "**/training/workouts?today=*"),
        ("progress/", "#training-main input[type=number]", "68.5", "Add", "**/training/progress?*"),
    ],
)
def test_what_is_saved_is_not_asked_about_while_the_page_draws_itself_anew(
    page: Page, live_server, member, part, field, value, save, read
):
    """(review) Till the answers it is drawn from had come, the page said of a saved weight that it was not."""
    Workout.objects.create(owner=member, author=member, name="Old", steps=[{"kind": "power", "min": 9, "w": 90}])
    _open(page, live_server, member, part)
    if not part:
        page.get_by_role("button", name="Edit").click()
    page.locator(field).fill(value)
    held: list = []
    page.route(read, lambda route: held.append(route))  # what the page reads anew, once the save is answered
    with page.expect_request(read):
        page.get_by_role("button", name=save, exact=True).click()
    expect(page.locator(field)).to_have_value(value)
    records = page.locator(".training-parts").get_by_role("link", name="Records")
    assert _asked(page, "dismiss", records.click) == []
    page.wait_for_url("**/en/training/records/")


@pytest.mark.django_db(transaction=True)
def test_with_nothing_to_lose_another_person_comes_unasked(page: Page, live_server, member):
    mentor, steps = _mentor_of(member), [{"kind": "power", "min": 9, "w": 90}]
    ReadyWorkout.objects.create(group="base", name="R", name_en="Ready 0", steps=steps)
    Workout.objects.create(owner=mentor, author=mentor, name="Mine", steps=steps)
    _open(page, live_server, mentor)
    whose = page.get_by_label("Whose training")
    _tab(page, "Ready workouts").click()  # opened and left as they were
    expect(page.locator(".training-ready")).to_contain_text("Ready 0")
    page.get_by_role("button", name="Copy to a member").click()
    expect(page.locator(".training-copy")).to_be_visible()
    assert _asked(page, "dismiss", lambda: whose.select_option(str(member.pk))) == []
    page.wait_for_url(f"**/en/training/?member={member.pk}")
    page.get_by_label("Description").fill("Easy")
    assert _asked(page, "accept", page.get_by_role("button", name="Clear").click) == [_LOST]  # given up already
    page.get_by_label("Description").fill("Easy")
    page.get_by_label("Description").fill("")
    page.get_by_role("button", name="Add a step").click()
    page.get_by_role("button", name="Remove").last.click()  # as it was opened again
    assert _asked(page, "dismiss", lambda: whose.select_option(label="My own")) == []
    page.wait_for_url("**/en/training/?member=")


@pytest.mark.django_db(transaction=True)
def test_another_part_of_training_asks_the_same_unless_it_opens_in_a_tab_of_its_own(page: Page, live_server, member):
    _open(page, live_server, member)
    page.get_by_role("button", name="Add a step").click()  # nothing typed: the button's change counts too
    progress = page.locator(".training-parts").get_by_role("link", name="Progress")
    with page.context.expect_page():
        assert _asked(page, "dismiss", lambda: progress.click(modifiers=["ControlOrMeta"])) == []
    assert _asked(page, "dismiss", progress.click) == [_LOST]
    expect(page.locator(".training-editor fieldset")).to_have_count(2)
    assert _asked(page, "accept", progress.click) == [_LOST]
    page.wait_for_url("**/en/training/progress/")


@pytest.mark.django_db(transaction=True)
def test_a_mentor_types_their_member_s_weight_on_progress(page: Page, live_server, member):
    from training.models import WeightEntry

    _open(page, live_server, _mentor_of(member), f"progress/?member={member.pk}")
    page.get_by_label("Weight, kg").fill("68.5")
    page.get_by_role("button", name="Add", exact=True).click()
    page.get_by_text("Weight entries").click()
    expect(page.get_by_role("row").filter(has_text="68.5")).to_be_visible()
    assert [(e.user_id, float(e.kg)) for e in WeightEntry.objects.all()] == [(member.pk, 68.5)]
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("row").filter(has_text="68.5").get_by_role("button", name="Delete").click()
    expect(page.get_by_text("Weight entries")).to_have_count(0)
    assert not WeightEntry.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_a_mistaken_weight_entry_is_deleted_on_progress(page: Page, live_server, member):
    # FR-712-050 (review): the member deletes a mistaken entry on Training, not only through the API
    from training.models import WeightEntry

    today = timezone.localdate()
    WeightEntry.objects.create(user=member, day=today, kg="68.5", where="training")
    WeightEntry.objects.create(user=member, day=today + datetime.timedelta(days=1), kg="86.5", where="training")
    _open(page, live_server, member, "progress/")
    page.get_by_text("Weight entries").click()
    mistaken = page.get_by_role("row").filter(has_text="86.5")
    asked = []

    def not_after_all(dialog):
        asked.append(dialog.message)
        dialog.dismiss()

    page.once("dialog", not_after_all)
    mistaken.get_by_role("button", name="Delete").click()  # asked first, as a workout's delete is (review)
    assert asked == [f"Delete the weight entry of {today + datetime.timedelta(days=1):%d.%m.%Y}?"], asked
    assert WeightEntry.objects.filter(user=member).count() == 2  # not that one after all
    page.once("dialog", lambda dialog: dialog.accept())
    mistaken.get_by_role("button", name="Delete").click()
    expect(page.get_by_role("row").filter(has_text="86.5")).to_have_count(0)  # Progress drawn again without it
    expect(page.get_by_role("row").filter(has_text="68.5").first).to_be_visible()  # the list still open
    assert [float(e.kg) for e in WeightEntry.objects.filter(user=member)] == [68.5]
    _nothing_off_the_edge(page)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("language", ["ru", "kk", "en"])
def test_a_day_of_the_plan_is_in_words_and_a_measured_one_in_figures(page: Page, live_server, member, language: str):
    from training.models import WeightEntry

    day = datetime.date(2030, 12, 5)
    power = [{"kind": "power", "min": 30, "w": 150}]
    Workout.objects.create(owner=member, author=member, name="Spin", date=day, steps=power)
    weighed = timezone.localdate() - datetime.timedelta(days=9)
    WeightEntry.objects.create(user=member, day=weighed, kg=70)
    _open(page, live_server, member)
    page.goto(f"{live_server.url}/{language}/training/")
    with translation.override(language):
        expect(page.locator(".list-group-item")).to_contain_text(date_range_words(day))
    page.goto(f"{live_server.url}/{language}/training/progress/")
    expect(page.locator("#training-main")).to_contain_text(f"{weighed:%d.%m.%Y}")
    expect(page.locator("#training-main")).not_to_contain_text(weighed.isoformat())


@pytest.mark.django_db(transaction=True)
def test_a_mentor_s_copy_with_its_date_cleared_is_undated_and_a_refusal_says_its_reason(
    page: Page, live_server, member
):
    # (review) a cleared date was sent as ``?date=`` and answered a bare "422"
    from accounts.models import ManagedMember

    mentee = User.objects.create_user(username="kid", email="kid@example.com", password="pw", first_name="Kid")
    ManagedMember.objects.create(manager=member, member=mentee, accepted_at=timezone.now())
    Workout.objects.create(owner=member, author=member, name="Spin", steps=[{"kind": "power", "min": 30, "w": 150}])
    _open(page, live_server, member)
    page.get_by_role("button", name="Copy to a member").click()
    page.locator(".training-copy input[type=date]").fill("")
    page.get_by_role("button", name="Copy", exact=True).click()
    for _ in range(50):
        if Workout.objects.filter(owner=mentee).exists():
            break
        page.wait_for_timeout(100)
    assert list(Workout.objects.filter(owner=mentee).values_list("date", flat=True)) == [None]
    # the list is drawn anew after the copy, its box gone: one opened before that went with it on a slow machine
    expect(page.get_by_role("button", name="Copy", exact=True)).to_have_count(0)
    expect(page.locator(".alert-danger")).to_have_count(0)
    page.route(
        "**/api/v1/training/workouts/*/copy-to/**",
        lambda route: route.fulfill(status=422, json={"detail": [{"msg": "Input should be a valid date"}]}),
    )
    page.get_by_role("button", name="Copy to a member").first.click()
    page.get_by_role("button", name="Copy", exact=True).click()
    expect(page.locator(".alert-danger")).to_contain_text("Input should be a valid date")


@pytest.mark.django_db(transaction=True)
def test_with_nothing_logged_the_ride_s_kept_weight_is_logged_with_one_press(page: Page, live_server, member):
    # FR-712-051 (review): a member with no entry is asked to confirm the weight the virtual ride keeps
    from trainer.models import TrainerSettings
    from training.models import WeightEntry

    TrainerSettings.objects.create(user=member, data={"mass": 68.5}, saved_at=1000)
    _open(page, live_server, member, "progress/")
    expect(page.locator("#training-main")).to_contain_text("68.5 kg")
    page.get_by_role("button", name="Yes, log it").click()
    expect(page.get_by_role("button", name="Yes, log it")).to_have_count(0)  # drawn again, logged
    assert float(WeightEntry.objects.get(user=member).kg) == 68.5


@pytest.mark.django_db(transaction=True)
def test_a_chart_s_words_are_in_the_skin_s_own_colour(page: Page, live_server, member):
    _open(page, live_server, member, "progress/")  # Chart.js's own grey is 3 to 1 on a dark skin (audit, 2026-12-24)
    drawn, skin = page.evaluate(
        "() => [Chart.defaults.color, getComputedStyle(document.body).getPropertyValue('--bs-body-color').trim()]"
    )
    assert drawn == skin


@pytest.mark.django_db(transaction=True)
def test_a_workout_says_who_changed_it_last_to_the_one_who_did_not(page: Page, live_server, member):
    coach = User.objects.create_user(
        username="coach", email="coach@example.com", password="pw", api_token=uuid.uuid4(), first_name="Coach",
        last_name="Test", role=User.Role.PARTICIPANT,
    )  # fmt: skip
    EmailAddress.objects.create(user=coach, email=coach.email, verified=True, primary=True)
    ManagedMember.objects.create(manager=coach, member=member, accepted_at=timezone.now())
    steps = [{"kind": "power", "min": 5, "w": 150}]
    made = workouts.create(member, member, name="Steady", steps=steps)
    row = page.locator(".list-group-item")
    _open(page, live_server, member)
    expect(row).not_to_contain_text("Changed:")  # the reader's own change says nothing
    workouts.change(made, coach, name="Steadier")
    _open(page, live_server, member)
    expect(row).to_contain_text("Changed: Coach Test, ")
    page.context.clear_cookies()
    inject_session(page, live_server, coach)
    page.goto(f"{live_server.url}/en/training/?member={member.pk}")
    expect(row).to_contain_text("Steadier")
    expect(row).not_to_contain_text("Changed:")


@pytest.mark.django_db(transaction=True)
def test_training_that_did_not_load_says_why_and_loads_no_longer(page: Page, live_server, member):
    """(audit, 2026-12-24) "Loading..." stood under the words of failure for good."""
    page.route("**/api/v1/training/**", lambda route: route.abort())
    _open(page, live_server, member)  # "Loading" gone
    expect(page.locator("#training-main").get_by_role("alert")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_the_plan_says_where_its_workouts_are_ridden(page: Page, live_server, member):
    """(audit, 2026-12-24) Nothing on Training told that a workout is ridden in the virtual ride."""
    way = page.locator("#training-main a.training-ride")
    _open(page, live_server, member)
    expect(way).to_have_count(0)  # no workout, nothing waits
    Workout.objects.create(owner=member, name="Tempo", steps=[{"kind": "power", "min": 30, "w": 150}])
    _open(page, live_server, member)
    way.click()
    expect(page).to_have_url(f"{live_server.url}/en/virtual-ride/")


@pytest.mark.django_db(transaction=True)
def test_a_part_with_nothing_in_it_yet_says_so(page: Page, live_server, member):
    """(audit, 2026-12-24) Progress and Records drew an empty frame over a table's head with no rows; the words say
    what will fill each part (the maintainer, 2026-12-26)."""
    empty = page.locator("#training-main table:not(:has(tbody tr)), #training-main canvas, #training-main p:empty")
    of_days = "Nothing in the chosen period. "
    said = page.locator("#training-main p", has_text=re.compile(f"^({of_days})?(Appears|Log a weight above)"))
    ridden = "Appears after a virtual ride, not in demo mode, or with"
    progress = [
        of_days + "Appears with an FTP estimated from rides or accepted, and a weight",
        "Appears after a hard virtual ride: 20 minutes at 90% of the FTP",
        of_days + "Log a weight above: its chart appears from the second entry on.",
        of_days + ridden,
    ]
    _open(page, live_server, member, "progress/")
    expect(said).to_contain_text(progress)  # the FTP has words of its own
    expect(empty).to_have_count(0)
    today = timezone.localdate()
    # a test's FTP not accepted yet is on no chart: an empty line stood for one (review)
    FtpValue.objects.create(user=member, day=today, watts=240, kind="test", proposed=True)
    _open(page, live_server, member, "progress/")
    expect(page.locator("#training-main")).to_contain_text("Proposed: 240 W")
    expect(said).to_contain_text(progress)
    expect(empty).to_have_count(0)
    for ago in (9, 2):  # an FTP and no weight: watts per kilogram have nothing to draw still
        FtpValue.objects.create(user=member, day=today - datetime.timedelta(days=ago), watts=250, kind="estimate")
    _open(page, live_server, member, "progress/")
    expect(said).to_contain_text(progress)
    expect(empty).to_have_count(1)  # the FTP's own chart
    records = [of_days + "Appears once a route of the virtual ride", of_days + ridden, ridden]  # curves: every year's
    _open(page, live_server, member, "records/")
    expect(said).to_contain_text(records)
    expect(empty).to_have_count(0)
    # a year of rides without power has no curve: a frame, its 3D button and a head without rows stood there (review)
    VirtualRide.objects.create(
        user=member, route="center", duration_s=3600, distance_m=30000, finished_at=timezone.now(), ridden_on=today
    )
    _open(page, live_server, member, "records/")
    expect(said).to_contain_text(records)
    expect(empty).to_have_count(0)
    expect(page.get_by_role("button", name="3D")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_a_step_whose_kind_is_changed_keeps_its_length_part_and_name(page: Page, live_server, member):
    """A step left free got its power and lost its four minutes, its part and its name (2026-12-26); a gear's cadence of
    85 to 95 became one up to 95, from nothing (review)."""
    rest = {"kind": "free", "min": 4, "role": "rest", "name": "Easy", "cad": 85, "hr": 130, "hr_hi": 140}
    rest["cues"] = [{"at_s": 30, "text": "Sit down"}]
    gear = {"kind": "gear", "min": 5, "f": 2, "r": 5, "cad": 85, "cad_hi": 95}
    steps = [rest, {"kind": "power", "dist_m": 5000, "w": 200}, gear]
    workouts.create(member, member, name="Tempo", steps=steps)
    _open(page, live_server, member)
    page.locator(".list-group-item").get_by_role("button", name="Edit").click()
    cards = _editor(page).locator("fieldset")
    cards.nth(0).get_by_label("Kind").select_option("power")
    cards.nth(1).get_by_label("Kind").select_option("ramp")  # over minutes alone: its five kilometres go
    cards.nth(2).get_by_label("Kind").select_option("power")
    page.get_by_role("button", name="Save").click()
    expect(page.locator(".list-group-item")).to_be_visible()  # the plan is back in the editor's place
    power, ramp, once_gear = Workout.objects.get(owner=member).steps
    assert power == {**rest, "kind": "power", "w": 150}
    assert once_gear == {"kind": "power", "min": 5, "w": 150, "cad": 85, "cad_hi": 95}
    assert ramp["kind"] == "ramp" and ramp["min"] == 10 and "dist_m" not in ramp


# -- the steps from the member's own words (FR-712-018)

_ASKED: list[dict] = [
    {"kind": "power", "min": 10, "w": 140, "role": "warmup"},
    {
        "kind": "repeat",
        "times": 5,
        "steps": [
            {"kind": "power", "min": 4, "w": 300, "role": "interval"},
            {"min": 4, "role": "rest", "name": "easy"},
        ],
    },
]
_WORDS = "warm-up 10 min 140 W, 5 x 4 min at 300 W with 4 min easy between"


@pytest.fixture
def model(settings, monkeypatch):
    """Stands in for the model: ``model.answers`` is what it says, in turn, ``model.asked`` what it was asked."""

    class Model:
        def __init__(self):
            self.answers: list = [{"name": "5 x 4 min at 300 W", "steps": _ASKED}]
            self.asked: list[str] = []
            self.may_answer = threading.Event()  # cleared, the answer is awaited until it is set
            self.may_answer.set()

        def complete(self, messages, **_limits):
            self.asked.append(messages[-1]["content"])
            assert self.may_answer.wait(20)
            answer = self.answers[min(len(self.asked), len(self.answers)) - 1]
            if isinstance(answer, Exception):
                raise answer
            return json.loads(json.dumps(answer))

    settings.ASSISTANT_LLM_API_KEY = "sk-test"
    stand_in = Model()
    monkeypatch.setattr("assistant.llm.complete", stand_in.complete)
    yield stand_in
    stand_in.may_answer.set()  # a test failed meanwhile: its request holds the one lock no longer


@pytest.mark.django_db(transaction=True)
def test_the_words_fill_the_steps_and_what_they_do_not_name_is_set_by_hand(page: Page, live_server, member, model):
    _open(page, live_server, member)
    ask, fill = page.locator(".training-ask"), page.get_by_role("button", name="Fill the steps in")
    fill.click()
    expect(ask.get_by_role("alert")).to_have_text("Describe the workout first.")  # a press is never left unanswered
    ask.locator("textarea").fill(_WORDS)
    fill.click()
    expect(ask.get_by_role("status")).to_contain_text("look them over, then save")
    expect(ask.get_by_role("status")).to_contain_text("Steps with a note: 1.")
    assert "workout they have now" not in model.asked[0]  # the editor's own first step is nobody's workout
    expect(page.get_by_label("Name", exact=True)).to_have_value("5 x 4 min at 300 W")
    marked = page.locator(".training-editor fieldset fieldset", has=page.locator(".alert-warning"))
    expect(marked.locator(".alert-warning")).to_have_text("The power is not named in figures: the step is left free.")
    assert not Workout.objects.exists()  # nothing is saved until they save it
    _nothing_off_the_edge(page)
    # the power is given by hand: the step keeps its length, its part and its name
    marked.get_by_label("Kind").select_option("power")
    expect(page.locator(".training-editor .alert-warning")).to_have_count(0)  # nor does the field's line count it
    page.locator(".training-editor fieldset fieldset").nth(1).get_by_label("Watts", exact=True).fill("150")
    page.get_by_role("button", name="Save").click()
    expect(page.locator(".list-group-item")).to_contain_text("5 x 4 min at 300 W")
    rest = Workout.objects.get(owner=member).steps[1]["steps"][1]
    assert rest == {"kind": "power", "min": 4, "w": 150, "role": "rest", "name": "easy"}


@pytest.mark.django_db(transaction=True)
def test_a_day_in_the_words_sets_the_date_and_the_line_says_which(page: Page, live_server, member, model):
    """Issue #794: "tomorrow" became the workout's name, and its date stayed empty."""
    today = page.evaluate("() => { const d = new Date(); return [d.getFullYear(), d.getMonth() + 1, d.getDate()]; }")
    tomorrow, typed = (datetime.date(*today) + datetime.timedelta(days) for days in (1, 9))
    day = {"said": "tomorrow", "date": tomorrow.isoformat()}
    model.answers = [{**model.answers[0], "day": day}, {"steps": _ASKED}, {"steps": _ASKED, "day": day}]
    _open(page, live_server, member)
    ask, date = page.locator(".training-ask"), page.locator(".training-editor input[type=date]")
    fill, line = page.get_by_role("button", name="Fill the steps in"), ask.get_by_role("status")
    in_words = f"The date is set: {tomorrow.day} {tomorrow:%B %Y}."

    def say(words: str):
        ask.locator("textarea").fill(words)
        fill.click()
        expect(line).to_contain_text("look them over, then save")

    with page.expect_request("**/workouts/from-words") as asked:
        say(f"tomorrow: {_WORDS}")
    sent = asked.value.post_data_json or {}
    assert sent["today"] == datetime.date(*today).isoformat()  # the member's own day
    assert model.asked[0].startswith(f"Today is {datetime.date(*today):%A %Y-%m-%d}, ")
    expect(date).to_have_value(tomorrow.isoformat())
    expect(line).to_contain_text(in_words)
    say("warm-up 10 min at 140 W")  # no day in it: the date stays, and is not said as set anew
    expect(date).to_have_value(tomorrow.isoformat())
    expect(line).not_to_contain_text("The date is set")
    say("do it tomorrow")  # the same steps, and a day
    expect(line).to_contain_text(in_words)
    date.scroll_into_view_if_needed()
    stood = date.bounding_box()
    date.fill(typed.isoformat())
    expect(line).not_to_contain_text("The date is set")  # nor is another day the words' own
    assert date.bounding_box() == pytest.approx(stood, abs=1)  # the line a row shorter, the field stays put
    page.get_by_label("Name", exact=True).fill("Mine")
    page.get_by_role("button", name="Save").click()
    expect(page.locator(".list-group-item")).to_contain_text("Mine")
    assert Workout.objects.get(owner=member).date == typed


# Each order of three acts in the editor of a saved workout -- the words answered with other steps or the same ones,
# with a date (or a name) or without one, that field typed over or cleared --, then the button and one answer more.
# ``held`` is what a person should find: the button takes back what the last answer that changed the steps did, and what
# was typed or said since stays, the same day (or name) as well; said twice running, it is the answer's own still
_ORDERS = """async ([what, saved, one, other, last]) => {
    const real = window.fetch, lists = {}, faults = [], editor = () => document.querySelector('.training-editor');
    const button = (where, name) => [...where.querySelectorAll('button')].find(b => b.textContent === name);
    const turn = () => new Promise(done => {
        const c = new MessageChannel(); c.port1.onmessage = done; c.port2.postMessage(0); });
    const until = async ready => {
        for (const from = performance.now(); !ready(); await turn())
            if (performance.now() - from > 30000) throw Error(`waited 30 s: ${ready}`);
    };
    let made; window.fetch = async (url, init) => new Response(!url.includes('from-words')
        ? lists[url] = lists[url] || await (await real(url, init)).text()
        : JSON.stringify({ name: '', date: null, missing: [], ...(made.says && { [what]: made.says }),
            steps: made.steps ? [{ kind: 'power', min: made.steps, w: 200 }] : JSON.parse(init.body).steps }));
    const acts = [{ typed: one }, { typed: '' }];
    for (const steps of [true, false]) for (const says of ['', one, other]) acts.push({ steps, says });
    for (const first of acts) for (const second of acts) for (const third of acts) {
        await until(() => document.querySelector('.list-group-item'));
        button(document.querySelector('.list-group-item'), 'Edit').click();
        const field = editor().querySelector(what === 'date' ? 'input[type=date]' : 'input[required]');
        const fill = button(editor(), 'Fill the steps in');
        let n = 10, held = { steps: n, is: saved, given: '', line: '', back: null };
        editor().querySelector('textarea').value = 'words';
        const check = () => {
            const line = editor().querySelector('.training-ask [role=status]');
            const back = button(editor(), 'Put the steps back');
            const seen = [editor().querySelector('fieldset input[type=text]').value, field.value,
                !!line && line.textContent.includes('The date is set'), !!back].join(' ');
            const said = what === 'date' && !!held.line && held.line === held.is;
            const due = [`0:${held.steps}:00`, held.is, said, !!held.back].join(' ');
            if (seen !== due) faults.push(`${JSON.stringify([first, second, third])}: ${seen}, not ${due}`);
        };
        const answered = async act => {
            made = { says: act.says, steps: act.steps && ++n };
            fill.click(); await until(() => !fill.disabled);
            const theirs = what === 'name' && held.is && held.is !== held.given; // a name they typed stays
            const sets = theirs ? '' : act.says, { steps, is, given } = held;
            if (act.steps) held = { ...held, steps: n, back: { steps, ...(sets && { is, given }) } };
            else if (held.back && sets && sets !== is) held.back = { steps: held.back.steps };
            held.line = act.says; if (sets) held.is = held.given = sets;
            check();
        };
        for (const act of [first, second, third]) {
            if (!('typed' in act)) { await answered(act); continue; }
            field.value = held.is = act.typed; field.dispatchEvent(new Event('input', { bubbles: true }));
            if (held.back) held.back = { steps: held.back.steps };
            check();
        }
        if (held.back) {
            button(editor(), 'Put the steps back').click();
            held = { ...held, ...held.back, line: '', back: null }; check();
            await answered({ says: last });
        }
        button(editor(), 'Cancel').click();
    }
    return [acts.length ** 3, faults];
}"""


@pytest.mark.parametrize("what", ["date", "name"])
@pytest.mark.django_db(transaction=True)
def test_the_button_takes_back_what_its_own_answer_did_whatever_is_said_and_typed_after(
    page: Page, live_server, member, model, what
):
    """(#794, review) The steps went back and the date did not, or a date typed was wiped, by what came between; a name
    said after was wiped with the one before it, and so was a day typed over and said again."""
    dates = [timezone.localdate() + datetime.timedelta(days) for days in (9, 1, 2, 3)]
    workouts.create(member, member, name="Tempo", date=dates[0], steps=[{"kind": "power", "min": 10, "w": 200}])
    values = ["Tempo", "Long", "Short", "Last"] if what == "name" else [date.isoformat() for date in dates]
    _open(page, live_server, member)
    expect(page.locator(".list-group-item")).to_be_visible()
    orders, faults = page.evaluate(_ORDERS, [what, *values])
    assert orders == 512 and faults == []


@pytest.mark.django_db(transaction=True)
def test_a_saved_workout_is_changed_by_words_and_the_steps_are_put_back(page: Page, live_server, member, model):
    steps = [{"kind": "power", "min": 20, "w": 250}]
    workouts.create(member, member, name="Tempo", steps=steps)
    model.answers = [{"name": "Longer", "steps": [{"kind": "power", "min": least, "w": 250}]} for least in (30, 30.33)]
    _open(page, live_server, member)
    page.locator(".list-group-item").get_by_role("button", name="Edit").click()
    editor = _editor(page)
    ask, lasts = editor.locator(".training-ask"), editor.get_by_label(_LASTS)
    ask.locator("textarea").fill("make it 30 minutes")
    page.get_by_role("button", name="Fill the steps in").click()
    expect(lasts).to_have_value("0:30:00")
    assert '"w": 250' in model.asked[0]  # the workout they have goes with the words
    expect(editor.get_by_label("Name", exact=True)).to_have_value("Tempo")  # its name is theirs
    lasts.fill("0:30:20")
    ask.locator("textarea").fill("no, as it was")  # the model has not what was: the workout comes back unchanged
    page.get_by_role("button", name="Fill the steps in").click()
    expect(ask.get_by_role("status")).to_contain_text("look them over")
    page.once("dialog", lambda asked: asked.accept())  # they changed the steps since
    page.get_by_role("button", name="Put the steps back").click()
    expect(lasts).to_have_value("0:20:00")
    expect(ask.get_by_role("status")).to_have_text("The steps are as they were.")
    assert Workout.objects.get(owner=member).steps == steps


@pytest.mark.django_db(transaction=True)
def test_while_the_answer_is_awaited_nothing_is_saved_and_a_name_typed_stays(page: Page, live_server, member, model):
    """Save pressed meanwhile kept the editor's own step, and the answer wrote over the name or pushed it from under the
    finger; a second answer came over the steps just put back, and threw the page from the steps to its button
    (review)."""
    model.answers = [*model.answers * 2, *[{"no": "other"}] * 4, *model.answers]
    model.may_answer.clear()
    _open(page, live_server, member)
    page.set_viewport_size({"width": 360, "height": 640})
    ask, name = page.locator(".training-ask"), page.get_by_label("Name", exact=True)
    save, fill = page.get_by_role("button", name="Save"), page.get_by_role("button", name="Fill the steps in")
    ask.locator("textarea").fill(_WORDS)
    fill.click()
    expect(ask.get_by_role("status")).to_have_text(
        "Filling the steps in: usually a few seconds, half a minute at most."
    )
    name.fill("Tuesday with Aliya")
    expect(save).to_be_disabled()
    held = page.locator(".training-editor [inert]")
    expect(held.filter(has=page.get_by_role("button", name="Add a step"))).to_have_css("opacity", "0.5")  # and look so
    name.press("Enter")
    stood = name.bounding_box()
    model.may_answer.set()
    expect(ask.get_by_role("status")).to_contain_text("look them over")
    stands = name.bounding_box()
    assert stood and stands and abs(stands["y"] - stood["y"]) < 2
    expect(name).to_have_value("Tuesday with Aliya")
    expect(name).to_be_focused()
    expect(save).to_be_enabled()
    assert not Workout.objects.exists() and len(model.asked) == 1
    back = page.get_by_role("button", name="Put the steps back")
    expect(back).to_be_visible()
    model.may_answer.clear()
    fill.click()
    expect(ask.get_by_role("status")).to_have_text(
        "Filling the steps in: usually a few seconds, half a minute at most."
    )
    expect(held.filter(has=back)).to_have_count(1)
    page.evaluate("window.scrollTo({top: 1200, behavior: 'instant'})")
    model.may_answer.set()
    expect(ask.get_by_role("status")).to_contain_text("look them over")
    expect(fill).to_be_focused()
    assert page.evaluate("window.scrollY") > 1000
    expect(held).to_have_count(0)
    back.click()
    expect(name).to_have_value("Tuesday with Aliya")  # theirs, not the assistant's to take away
    lasts, clear = page.get_by_label(_LASTS).first, page.get_by_role("button", name="Clear")
    words, line = ask.locator("textarea"), page.locator("#training-ask-answer")
    under_the_menu = "line => window.scrollBy({top: line.getBoundingClientRect().bottom - 30, behavior: 'instant'})"

    def read_the_steps():
        lasts.evaluate("field => field.scrollIntoView({block: 'start', behavior: 'instant'})")

    def read_them_with_the_words_in_hand():
        words.click()
        read_the_steps()

    for at, go, said in (  # the name is typed in, the steps are read, or the one button left to them is in hand
        (name, name.click, "no description"),
        (lasts, read_the_steps, "no description"),
        (lasts, read_them_with_the_words_in_hand, "no description"),
        (name, lambda: line.evaluate(under_the_menu), "no description"),
        (clear, clear.focus, "look them over"),
    ):
        model.may_answer.clear()
        fill.click()
        go()
        stood = at.bounding_box()
        model.may_answer.set()
        expect(ask.locator(".alert")).to_contain_text(said)
        expect(fill).to_be_enabled()
        stands = at.bounding_box()
        assert stood and stands and abs(stands["y"] - stood["y"]) < 2, said


@pytest.mark.django_db(transaction=True)
def test_the_former_steps_stay_a_press_away_after_a_press_that_brought_none(page: Page, live_server, member, model):
    model.answers = [{"name": "5 x 4 min at 300 W", "steps": _ASKED}, {"no": "other"}]
    _open(page, live_server, member)
    lasts, fill = page.get_by_label(_LASTS), page.get_by_role("button", name="Fill the steps in")
    lasts.fill("0:37:00")  # set by hand and saved nowhere
    ask = page.locator(".training-ask")
    ask.locator("textarea").fill(_WORDS)
    fill.click()
    expect(ask.get_by_role("status")).to_contain_text("look them over")
    fill.click()
    expect(ask.get_by_role("alert")).to_contain_text("what to change")
    name = page.get_by_label("Name", exact=True)
    expect(name).to_have_value("5 x 4 min at 300 W")
    page.locator(".training-editor > div > fieldset").first.get_by_label("Watts", exact=True).fill("145")
    page.once("dialog", lambda dialog: dialog.dismiss())
    page.get_by_role("button", name="Put the steps back").click()  # it asks first: they changed one since
    expect(lasts.first).to_have_value("0:10:00")
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Put the steps back").click()
    expect(lasts).to_have_value("0:37:00")
    expect(name).to_have_value("")  # the name came with the steps, and goes with them


@pytest.mark.django_db(transaction=True)
def test_a_step_that_comes_back_as_it_was_keeps_its_note_after_a_second_request(page: Page, live_server, member, model):
    """The rest left free came back as asked for once the warm-up was changed, its mark gone, and so with a length in
    hundredths of a minute; of two blocks alike the one with no note got the other's; and the first answer's name stayed
    over the third one's steps (review)."""
    some = {"kind": "repeat", "steps": [{"kind": "power", "min": 3, "w": 400}]}
    sprint = {"kind": "power", "sec": 40, "w": 500}
    model.answers = [
        {"name": "warm up", "steps": [{"kind": "power", "w": 140}, _ASKED[1], sprint, some, {**some, "times": 2}]},
        {"name": "the intervals", "steps": []},
        {"name": "the intervals", "steps": []},
    ]
    _open(page, live_server, member)
    ask, fill = page.locator(".training-ask"), page.get_by_role("button", name="Fill the steps in")
    notes = page.locator(".training-editor fieldset .alert-warning")
    ask.locator("textarea").fill(
        "warm up at 140 W, 5 x 4 min at 300 W, 4 min easy between, sprint at 500 W, some 3 min at 400 W, "
        "2 x 3 min at 400 W"
    )
    fill.click()
    said = [re.compile(start) for start in ("The length is not", "The power is not", *["Check this step"] * 2)]
    expect(notes).to_have_text(said)
    lasts = page.get_by_label(_LASTS)
    expect(lasts.nth(2)).to_have_value("0:00:40")
    lasts.nth(1).fill("0:01:40")  # the free rest's
    easy = page.locator(".training-editor fieldset fieldset").nth(1)
    easy.get_by_label("Name").fill("Spin ")  # and no spare space
    easy.get_by_role("button", name="Add a cue").click()
    easy.get_by_label("Words").fill("Drink")
    for at in ("", "0:00:30"):  # emptied and typed anew, it stands after the words
        easy.get_by_label("Into the step").fill(at)
    page.get_by_label("Cadence").first.fill("90")  # the warm-up's, after its other keys
    interval, rest = _ASKED[1]["steps"]
    twice, cues = {"steps": some["steps"], "times": 2, "kind": "repeat"}, [{"at_s": 30, "text": "Drink"}]
    now: list[dict] = [
        {"open": True, "w": 140, "cad": 90, "kind": "power"},
        {
            "steps": [{**interval, "w": 310}, {"kind": "free", **rest, "min": 100 / 60, "name": "Spin ", "cues": cues}],
            "times": 5,
            "kind": "repeat",
        },
        {"w": 500, "min": 40 / 60, "kind": "power"},  # its 40 seconds are whole
        *[twice] * 2,
    ]
    model.answers[1]["steps"] = [{"kind": "power", "min": 5, "w": 100}, *now]
    ask.locator("textarea").fill("first 5 min at 100 W, the intervals at 310 W")
    fill.click()
    expect(page.get_by_label("Watts", exact=True).nth(2)).to_have_value("310")
    expect(notes).to_have_text(said)
    now[1]["steps"][0]["w"] = 300
    assert json.loads(re.search(r"\[.*\]", model.asked[1])[0]) == now  # type: ignore[index]
    name = page.get_by_label("Name", exact=True)
    expect(name).to_have_value("the intervals")
    page.get_by_role("button", name="Put the steps back").click()
    expect(name).to_have_value("warm up")
    model.answers[2]["steps"] = [*now[:3], {**twice, "times": 5}, twice]
    ask.locator("textarea").fill("the first of the 3 min intervals 5 times")
    fill.click()
    expect(name).to_have_value("the intervals")  # the former one was the assistant's too
    expect(notes).to_have_text(said[:3])  # the other two were said as they stand


@pytest.mark.django_db(transaction=True)
def test_a_note_goes_with_its_block(page: Page, live_server, member, model):
    """Of two blocks of as many repeats, swapped by words, the one said exactly got the other's note (review)."""

    def twice(minutes: int, watts: int) -> dict:
        return {"kind": "repeat", "times": 2, "steps": [{"kind": "power", "min": minutes, "w": watts}]}

    guessed = {"kind": "repeat", "steps": [{"kind": "power", "min": 4, "w": 300}]}
    turns = (
        ("some 4 min at 300 W, then 2 x 10 min at 250 W", [guessed, twice(10, 250)], "300", (1, 0)),
        ("swap them, the 10 min ones at 240 W", [twice(10, 240), twice(4, 300)], "300", (0, 1)),
        ("swap them back", [twice(4, 300), twice(10, 240)], "300", (1, 0)),
        ("the first at 310 W", [twice(4, 310), twice(10, 240)], "310", (1, 0)),
    )
    model.answers = [{"steps": steps} for _words, steps, _watts, _noted in turns]
    _open(page, live_server, member)
    blocks = page.locator(".training-editor fieldset:has(fieldset)")
    for words, _steps, watts, noted in turns:
        page.locator(".training-ask textarea").fill(words)
        page.get_by_role("button", name="Fill the steps in").click()
        expect(page.get_by_label("Watts", exact=True).nth(noted.index(1))).to_have_value(watts)
        for block, notes in enumerate(noted):
            expect(blocks.nth(block).locator(".alert-warning")).to_have_count(notes)
    page.get_by_role("button", name="Put the steps back").click()  # offered for a change inside a block, too
    expect(page.get_by_label("Watts", exact=True).first).to_have_value("300")


@pytest.mark.django_db(transaction=True)
def test_of_two_steps_alike_each_keeps_its_own_note(page: Page, live_server, member, model):
    """Two sets with the same rest, one rest looked over: the sets swapped or one of them gone, the note went to the
    other's (review)."""
    rest = {"kind": "power", "min": 3, "w": 150}

    def reps(times: int, watts: int, **more: int) -> dict:
        return {"kind": "repeat", "times": times, "steps": [{**rest, "min": 4, "w": watts}, {**rest, **more}]}

    both = "2 x 4 min at 300 W, 3 x 4 min at 300 W, 3 min at 150 W after each"
    turns = (
        (both, [reps(2, 300, rpm=1), reps(3, 300, rpm=1)], (0, 1, 0, 1)),
        ("the second ones at 310 W", [reps(2, 300), reps(3, 310)], (0, 0, 0, 1)),
        ("3 min at 150 W before them", [rest, reps(2, 300), reps(3, 310)], (0, 0, 0, 0, 1)),
        ("swap the sets, those 3 min after them", [reps(3, 310), reps(2, 300), rest], (0, 1, 0, 0, 0)),
        ("only the last set, at 320 W", [reps(2, 320)], (0, 0)),
    )
    model.answers = [{"steps": steps} for _words, steps, _noted in turns]
    _open(page, live_server, member)
    cards = page.locator(".training-editor fieldset:not(:has(fieldset))")
    fill = page.get_by_role("button", name="Fill the steps in")
    for words, _steps, noted in turns:
        page.locator(".training-ask textarea").fill(words)
        fill.click()
        expect(fill).to_be_enabled()  # the answer is in
        for card, notes in enumerate(noted):
            expect(cards.nth(card).locator(".alert-warning")).to_have_count(notes)
        if noted == (0, 1, 0, 1):
            cards.nth(1).get_by_label("Watts", exact=True).fill("150")  # looked over
            expect(cards.nth(1).locator(".alert-warning")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_words_not_filled_in_and_words_cut_are_told_of(page: Page, live_server, member, model):
    _open(page, live_server, member)
    page.get_by_label("Name", exact=True).fill("Tuesday")
    text = page.locator(".training-ask textarea")
    text.fill("9 " * 500)
    expect(page.locator(".training-ask").get_by_role("status")).to_contain_text("The field takes 1000 characters")
    asked: list[str] = []

    def no(dialog) -> None:
        asked.append(dialog.message)
        dialog.dismiss()

    page.once("dialog", no)
    page.get_by_role("button", name="Save").click()
    assert asked == ["The words over the steps are not filled in yet. Save without them?"]
    assert not Workout.objects.exists()
    model.answers = [llm.UnavailableError(llm.UnavailableError.BUSY)]
    page.get_by_role("button", name="Fill the steps in").click()
    expect(page.locator(".training-ask").get_by_role("alert")).to_contain_text("did not answer")
    page.once("dialog", no)
    page.get_by_role("button", name="Save").click()
    assert len(asked) == 2  # words sent in vain are not filled in either
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Save").click()
    expect(page.locator(".list-group-item")).to_contain_text("Tuesday")


@pytest.mark.django_db(transaction=True)
def test_a_note_goes_once_its_step_is_set_and_nothing_moves_under_the_finger(page: Page, live_server, member, model):
    """The field typed in jumped 60 to 100 px as the note over it went, the line that counts the notes was said again at
    every key, and a step removed was still counted (review)."""
    block = {"kind": "repeat", "steps": [{"kind": "power", "min": 4, "w": 300, "cad": 90}]}
    model.answers = [{"name": "", "steps": [{"kind": "power", "w": 140}, block, {"min": 5}, {"min": 3}]}]
    _open(page, live_server, member)
    page.set_viewport_size({"width": 360, "height": 640})
    page.locator(".training-ask textarea").fill(
        "warm up at 140 W, some 4 min intervals at 300 W, 5 min easy, 3 min easy"
    )
    page.get_by_role("button", name="Fill the steps in").click()
    notes, line = (
        page.locator(".training-editor fieldset .alert-warning"),
        page.locator(".training-ask").get_by_role("status"),
    )
    cards = page.locator(".training-editor > div > fieldset")
    expect(notes).to_have_count(5)
    drawn = line.element_handle()
    cards.nth(2).get_by_label("Name").press_sequentially("Easy")
    assert drawn.evaluate("line => line.isConnected")  # the note is still there: nothing new to say
    for left, control, settle in (
        (4, cards.nth(1).get_by_label("Watts", exact=True), lambda field: field.fill("310")),  # the block's own stays
        (3, cards.nth(0).get_by_label("Length"), lambda field: field.select_option("min")),
        (2, cards.nth(1).get_by_label("Times"), lambda field: field.fill("6")),
        (1, cards.nth(2).get_by_label("Kind"), lambda field: field.select_option("power")),
    ):
        control.evaluate("field => field.scrollIntoView({block: 'center', behavior: 'instant'})")
        stood = control.bounding_box()
        settle(control)
        expect(notes).to_have_count(left)
        expect(line).to_contain_text(f"Steps with a note: {left}.")
        stands = control.bounding_box()
        assert stood and stands and abs(stands["y"] - stood["y"]) < 2, left
    drawn = line.element_handle()
    cards.nth(0).get_by_label("Kind").select_option("ramp")
    assert drawn.evaluate("line => line.isConnected")  # as many notes as before
    cards.nth(3).get_by_role("button", name="Remove").first.click()
    expect(notes).to_have_count(0)
    expect(line).to_have_text("The steps are filled in below: look them over, then save.")


@pytest.mark.django_db(transaction=True)
def test_a_note_goes_with_the_cue_it_was_of(page: Page, live_server, member, model):
    """A cue whose second was to be checked was taken out, and the step kept its note until a field was typed in."""
    steps = [{"min": 20, "cues": [{"at_s": 600, "text": "stand up"}]}, {"min": 5, "w": 300}]
    model.answers = [{"name": "", "steps": steps}]
    _open(page, live_server, member)
    page.set_viewport_size({"width": 360, "height": 640})
    page.locator(".training-ask textarea").fill("20 min easy, halfway say stand up, then 5 min at 300 W")
    page.get_by_role("button", name="Fill the steps in").click()
    card = page.locator(".training-editor > div > fieldset").first
    notes, power = card.locator(".alert-warning"), re.compile("The power is not named")
    expect(notes).to_have_text([power, re.compile("Check this step")])
    cues, remove = card.get_by_text("Cues", exact=True), card.get_by_role("button", name="Remove").last
    remove.evaluate("button => button.scrollIntoView({block: 'center', behavior: 'instant'})")  # as a driver may itself
    stood = cues.bounding_box()
    remove.click()
    expect(notes).to_have_text([power])  # that one is not the cue's
    expect(page.locator(".training-ask").get_by_role("status")).to_have_text(
        re.compile("^The steps are filled in below")
    )
    stands = cues.bounding_box()
    assert stood and stands and abs(stands["y"] - stood["y"]) < 2


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
@pytest.mark.parametrize("width", [320, 360])
def test_a_refusal_stands_by_the_field_and_the_steps_stay(
    page: Page, live_server, member, model, settings, lang: str, width: int
):
    settings.WORKOUT_ASSISTANT_PARTICIPANT_DAILY = 1
    model.answers = [{"no": "figures"}]
    _open(page, live_server, member)
    page.set_viewport_size({"width": width, "height": 640})
    page.goto(f"{live_server.url}/{lang}/training/")
    ask = page.locator(".training-ask")
    ask.locator("textarea").fill("something new for 20 rides")
    text = ask.locator("textarea")
    room = text.evaluate("""e => { const h = e.clientHeight; e.value = e.placeholder; const need = e.scrollHeight;
        e.value = "something new for 20 rides"; return need - h; }""")
    assert room <= 0, "the example is cut"
    lines = ask.locator("#training-ask-hint").evaluate(
        "e => e.offsetHeight / parseFloat(getComputedStyle(e).lineHeight)"
    )
    assert width < 360 or lines < 1.5, "a hint takes one line"
    with translation.override(lang):
        refused = gettext(
            "The assistant makes no workouts up. Write how long each step is and its watts or % of FTP, in figures, or "
            "take a ready workout."
        )
        used_up = gettext("You can ask the assistant %(limit)s times in 24 hours. You can ask again in %(wait)s.")
        for said in (refused, (used_up % {"limit": 1, "wait": "|"}).split("|")[0]):
            ask.locator("button").first.click()
            expect(ask.get_by_role("alert")).to_contain_text(said)
            expect(ask.locator("button").first).to_be_enabled()
    assert len(model.asked) == 1  # the second one was over the day's
    expect(page.locator(".training-editor > fieldset, .training-editor > div > fieldset")).to_have_count(1)
    _nothing_off_the_edge(page)


@pytest.mark.django_db(transaction=True)
def test_without_the_model_s_key_there_is_no_such_field(page: Page, live_server, member):
    _open(page, live_server, member)
    expect(page.locator(".training-editor")).to_be_visible()
    expect(page.locator(".training-ask")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [360, 1280])
def test_a_press_in_the_steps_editor_leaves_the_page_where_it_is(page: Page, live_server, member, width):
    """The steps were taken out one by one before they were drawn anew, and as the pressed button went Chromium moved
    the page by the height of those already out: "Up" on the fifth step threw the reader to the first (2026-12-26)."""
    steps = [{"kind": "power", "min": 5, "w": 100 + 10 * k} for k in range(5)]
    block = {"kind": "repeat", "times": 3, "steps": steps[:4]}
    Workout.objects.create(owner=member, name="Long one", steps=[*steps, block, {"kind": "free", "min": 5}])
    _open(page, live_server, member)
    page.set_viewport_size({"width": width, "height": 640})
    page.get_by_role("button", name="Edit").first.click()
    editor = _editor(page)
    cards = editor.locator("> div > fieldset")
    expect(cards).to_have_count(7)
    inside = cards.nth(5).locator("fieldset")
    for where, name in (
        (cards.nth(4), "Up"),
        (cards.nth(3), "Down"),
        (inside.nth(3), "Up"),
        (inside.nth(3), "Remove"),
        (cards.nth(4), "Remove"),
        (editor, "Add a step"),
    ):
        button = where.get_by_role("button", name=name, exact=True).last
        button.evaluate("b => b.scrollIntoView({block: 'center', behavior: 'instant'})")
        was = page.evaluate("scrollY")
        button.click()
        page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
        now = page.evaluate("scrollY")
        assert was > 1000 and abs(now - was) < 2, f"{name}: {was} -> {now}"
    expect(cards).to_have_count(7)
