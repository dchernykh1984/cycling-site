"""Progress and Records in a browser (issue #813): the period they are of, kept with the member; the ride a power was
set on, its power counted no more and again; the years' curves as a surface turned about."""

import datetime
import re

import pytest
from django.utils import timezone
from playwright.sync_api import Page, Route, expect

from accounts.models import User
from tests.e2e.conftest import inject_session
from tests.e2e.test_training_page import _nothing_off_the_edge, _open, member  # noqa: F401 -- the fixture, by name
from tests.test_virtual_ride_intervals import _connected
from trainer.models import IntervalsUpload, StravaUpload, VirtualRide
from trainer.records import PEAK_FIELDS
from training.models import FtpValue, ServiceRide, ThresholdHr, WeightEntry

_TOP = "e => e.getBoundingClientRect().top"
# the second press of a double one: where the first was, as soon as what came of that one is there
_TWICE = """() => { let at;
    addEventListener('click', e => { if (e.isTrusted && e.detail) at = [e.clientX, e.clientY]; }, true);
    new MutationObserver(() => setTimeout(() => { if (at) document.elementFromPoint(...at).click(); }))
        .observe(document.getElementById('training-main'), { childList: true }); }"""
_LEFT_OUT = '[data-fold="uncounted"]'


def _day(ago: int) -> datetime.date:
    return timezone.localdate() - datetime.timedelta(days=ago)


def _ride(member, ago, watts, **more):  # noqa: F811
    """An hour with a power meter ``ago`` days ago, ``watts`` its best over every length."""
    fields = {
        "route": "center", "route_name": f"Ride of {watts} W", "duration_s": 3600, "distance_m": 31400,
        "avg_power_w": 201, "power_source": "measured", "finished_at": timezone.now() - datetime.timedelta(days=ago),
        "ridden_on": _day(ago), **dict.fromkeys(PEAK_FIELDS, watts), **more,
    }  # fmt: skip
    return VirtualRide.objects.create(user=member, **fields)


def _best(page: Page):
    return page.locator("table .training-power").first


def _pressable(page: Page):
    """Not in the moment after a ride was left out or given back: a click that waits for its end scrolls the page, in
    WebKit."""
    expect(page.locator(".training-data")).to_have_css("pointer-events", "auto")


def _choose(page: Page, period: str):
    with page.expect_response("**/training/display") as kept:
        page.get_by_label("Period").select_option(period)
    assert kept.value.ok


@pytest.mark.django_db(transaction=True)
def test_the_period_chosen_is_both_parts_and_is_there_on_the_next_visit(page: Page, live_server, member):  # noqa: F811
    for ago, watts in ((5, 600), (200, 800), (800, 900)):
        _ride(member, ago, watts)
    _open(page, live_server, member, "records/")
    period, days = page.get_by_label("Period"), page.locator("#training-days")
    expect(period).to_have_value("quarter")
    expect(days).to_have_text(f"{_day(89):%d.%m.%Y} \u2013 {_day(0):%d.%m.%Y}")
    expect(_best(page)).to_have_text("600")
    _choose(page, "year")
    expect(days).to_have_text(f"{_day(364):%d.%m.%Y} \u2013 {_day(0):%d.%m.%Y}")
    expect(_best(page)).to_have_text("800")
    page.locator(".training-parts").get_by_role("link", name="Progress").click()
    expect(period).to_have_value("year")
    volume = page.locator('[data-fold="volume_table"]')
    expect(volume.locator("tbody tr")).to_have_count(2)  # its table open unasked
    expect(page.get_by_role("heading", name="Weekly volume")).to_be_visible()
    # longer than a year, the volume goes by months: a history of years was a table of hundreds of weeks
    _choose(page, "all")
    expect(page.get_by_role("heading", name="Monthly volume")).to_be_visible()
    expect(volume.locator("tbody tr")).to_have_count(3)
    expect(volume.locator("tbody td").first).to_have_text(f"{_day(5):%m.%Y}")
    _nothing_off_the_edge(page)
    page.reload()
    expect(period).to_have_value("all")
    expect(volume.locator("tbody tr")).to_have_count(3)


@pytest.mark.django_db(transaction=True)
def test_two_days_of_one_s_own_are_asked_for_once_both_are_there_in_their_order(page: Page, live_server, member):  # noqa: F811
    for ago, watts in ((5, 600), (40, 700), (200, 800)):
        _ride(member, ago, watts)
    _open(page, live_server, member, "records/")
    since, until, said = page.get_by_label("From date"), page.get_by_label("To date"), page.locator("#training-days")
    expect(since).to_be_hidden()
    _choose(page, "custom")
    # the days to begin with are the ones looked at
    expect(since).to_have_value(_day(89).isoformat())
    expect(until).to_have_value(_day(0).isoformat())
    until.fill(_day(30).isoformat())
    expect(_best(page)).to_have_text("700")
    asked: list = []
    page.on("request", lambda request: asked.append(request.url))
    since.fill(_day(1).isoformat())
    expect(said).to_have_text("The period ends before it begins")
    since.fill("")
    expect(said).to_have_text("A period of your own needs its first and its last day")
    expect(_best(page)).to_have_text("700")  # those looked at stay
    assert [url for url in asked if "/training/records" in url] == []
    # kept once the numbers have come: opened anew before that, the page has the days before
    with page.expect_response(lambda answer: _day(300).isoformat() in (answer.request.post_data or "")):
        since.fill(_day(300).isoformat())
    expect(_best(page)).to_have_text("800")
    expect(said).to_have_text("\u00a0", use_inner_text=True)
    _nothing_off_the_edge(page)
    page.reload()
    expect(since).to_have_value(_day(300).isoformat())
    expect(until).to_have_value(_day(30).isoformat())
    expect(_best(page)).to_have_text("800")
    # and after the whole history: the last three months
    _choose(page, "all")
    _choose(page, "custom")
    expect(since).to_have_value(_day(89).isoformat())


@pytest.mark.django_db(transaction=True)
def test_the_numbers_shown_are_of_the_period_named_whenever_an_answer_comes(page: Page, live_server, member):  # noqa: F811
    for ago, watts in ((5, 600), (200, 800)):
        _ride(member, ago, watts)
    _open(page, live_server, member, "records/")
    period, held = page.get_by_label("Period"), []
    page.route("**/training/records?since=*", lambda route: held.append(route))
    with page.expect_request("**/training/records?since=*"):
        period.select_option("week")
    expect(page.locator(".training-data[inert]")).to_have_count(1)  # the old numbers wait greyed
    _choose(page, "all")
    expect(_best(page)).to_have_text("800")
    with page.expect_response("**/training/records?since=*"):
        held.pop().continue_()
    page.wait_for_timeout(100)
    expect(_best(page)).to_have_text("800")  # the week's, late, are not of the period named
    # days the site did not give: said, the numbers and the period as they were
    page.unroute_all()
    page.route("**/training/records?since=*", lambda route: route.abort())
    period.select_option("month")
    expect(page.get_by_role("alert")).to_contain_text("no connection with the site")
    expect(period).to_have_value("all")
    expect(page.locator(".training-data[inert]")).to_have_count(0)
    expect(_best(page)).to_have_text("800")
    page.unroute_all()
    assert User.objects.get(pk=member.pk).training_display["period"] == "all"
    _choose(page, "month")
    expect(page.get_by_role("alert")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_a_press_that_failed_is_told_on_once_the_numbers_asked_for_before_it_have_come(page: Page, live_server, member):  # noqa: F811
    WeightEntry.objects.create(user=member, day=_day(3), kg="71.5", where="training")
    _open(page, live_server, member, "progress/")
    page.get_by_text("Weight entries").click()
    late: list[Route] = []
    for held in ("**/training/weight/*", "**/training/progress?*"):
        page.route(held, lambda route: late.append(route))
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_request("**/training/weight/*"):
        page.get_by_role("row").filter(has_text="71.5").get_by_role("button", name="Delete").click()
    with page.expect_request("**/training/progress?*"):
        page.get_by_label("Period").select_option("month")
    told = page.get_by_role("alert")
    late[0].abort()
    expect(told).to_contain_text("no connection with the site")
    late[1].continue_()
    expect(page.locator(".training-data[inert]")).to_have_count(0)
    expect(told).to_contain_text("no connection with the site")
    page.unroute_all()
    _choose(page, "year")
    expect(told).to_have_count(0)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("part", "drawn"), [("progress/", 2), ("records/", 1)])
def test_a_chart_drawn_anew_leaves_none_behind(page: Page, live_server, member, part, drawn):  # noqa: F811
    """(review) Chart.js holds on to every chart till it is told: 24 periods chosen on Progress had left 96 of them."""
    for ago in (3, 20):  # of two weeks whatever the day today is
        _ride(member, ago, 600)
        FtpValue.objects.create(user=member, day=_day(ago), watts=250, kind="estimate")
    _open(page, live_server, member, part)
    held = "Object.keys(Chart.instances).length"
    assert page.evaluate(held) == drawn
    for period in ("year", "all", "month"):
        _choose(page, period)
        assert page.evaluate(held) == drawn == page.locator(".training-chart canvas").count()
    if part == "records/":
        for name, left in (("3D", 0), ("2D", 1)):
            page.get_by_role("button", name=name).click()
            assert page.evaluate(held) == left


@pytest.mark.django_db(transaction=True)
def test_the_numbers_of_any_period_are_drawn_once_with_the_week_s_rides_in_them(page: Page, live_server, member):  # noqa: F811
    """(review) The week is read from intervals.icu as Progress opens. Another period chosen meanwhile, its numbers were
    drawn at once, and again as the read was answered: a weight typed went, the keyboard with it, and the page moved."""
    _connected(member)
    _ride(member, 100, 300)
    week: list = []
    asked: list[str] = []
    page.route("**/training/sync/week*", lambda route: week.append(route))
    page.on("request", lambda request: asked.append(request.url) if "/training/progress?" in request.url else None)
    page.set_viewport_size({"width": 390, "height": 844})
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/en/training/progress/")
    _choose(page, "year")  # kept at once, for whoever goes on to Records before the week is read
    page.wait_for_timeout(200)  # what would be asked for and drawn
    assert not asked and not page.locator(".training-ftp, .training-data[inert]").count()
    page.evaluate("""() => { window.drawn = 0; new MutationObserver(() => { drawn += 1; })
      .observe(document.querySelector('.training-data').parentNode, { childList: true }); }""")
    week.pop().fulfill(json={"came": 2, "already": 0, "failed": []})
    expect(page.locator(".training-data .alert-success")).to_have_text("From intervals.icu: 2 new rides.")
    expect(page.get_by_label("Period")).to_have_value("year")
    expect(page.locator(".training-data")).to_contain_text(re.compile(r"31\.4"))  # the year's ride is in them
    kg = page.locator(".training-data form input[type=number]")
    kg.click()
    drawn = page.evaluate("drawn")
    page.keyboard.type("71.5")
    page.wait_for_timeout(300)
    expect(kg).to_be_focused()
    expect(kg).to_have_value("71.5")
    assert page.evaluate("drawn") == drawn


@pytest.mark.django_db(transaction=True)
def test_the_history_goes_on_being_read_as_another_period_is_chosen(page: Page, live_server, member):  # noqa: F811
    """Its button and its lines were drawn anew with the numbers: the years read so far were gone from the page, and
    pressed again it was refused, that year having been asked for a moment before."""
    _connected(member)
    years: list = []
    page.route("**/training/sync/week*", lambda route: route.fulfill(json={"came": 0, "already": 0, "failed": []}))
    page.route("**/training/sync/year/*", lambda route: years.append(route))
    _open(page, live_server, member, "progress/")
    go, line = page.get_by_role("button", name="Fetch the whole history"), page.locator("#training-history p")
    with page.expect_request("**/training/sync/year/*"):
        go.click()
    _choose(page, "year")
    expect(go).to_be_disabled()  # still at it
    years.pop().fulfill(json={"came": 1, "already": 0, "failed": [], "older": False})
    expect(line).to_contain_text("The whole history is here.")
    _choose(page, "all")
    expect(line).to_contain_text("The whole history is here.")
    expect(go).to_be_enabled()
    page.unroute_all()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [360, 1280])
def test_a_mistaken_power_leaves_the_records_and_comes_back(page: Page, live_server, member, width):  # noqa: F811
    """The next ride that counts stands in the place of the one left out, and may be left out in its turn: the page had
    to be loaded anew for every one of them (the maintainer, 2026-12-31)."""
    wrong = _ride(member, 5, 1900, elevation_gain_m=321)
    StravaUpload.objects.create(ride=wrong, status="done", activity_id="77")
    IntervalsUpload.objects.create(ride=wrong, status="done", activity_id="i88")
    second, right = _ride(member, 7, 1500), _ride(member, 9, 640)
    page.set_viewport_size({"width": width, "height": 800})
    _open(page, live_server, member, "records/")
    page.set_viewport_size({"width": width, "height": 800})
    power, card = page.locator("table .training-power").nth(3), page.locator(".training-looked")
    expect(power).to_have_text("1900")
    # as dark as the column's words, not in a link's colour: 3.8:1 on the dark skin
    assert power.evaluate("e => getComputedStyle(e).color === getComputedStyle(e.closest('tr').cells[0]).color")
    power.click()
    expect(power).to_have_attribute("aria-expanded", "true")
    expect(card).to_contain_text("Ride of 1900 W")
    expect(card).to_contain_text("1:00:00, 31.4 km, 321 m of climb, 201 W on average")
    expect(card).to_contain_text("5 s \u2013 1900 W")
    expect(card.get_by_role("link", name="View on Strava")).to_have_attribute("href", wrong.strava.activity_url)
    expect(card.get_by_role("link", name="View on intervals.icu")).to_have_attribute(
        "href", wrong.intervals.activity_url
    )
    _nothing_off_the_edge(page)
    leave, name = card.get_by_role("button", name="Do not count its power"), card.locator(".training-ride-name")
    before = leave.evaluate(_TOP)
    page.evaluate(_TWICE)
    for watts in (1500, 640):
        _pressable(page)
        leave.click()
        expect(name).to_contain_text(f"Ride of {watts} W")
        expect(name).to_be_focused()  # read out, and no key held down goes on to the next ride's button
        expect(power).to_have_text(str(watts))
        expect(power).to_have_attribute("aria-expanded", "true")
        assert leave.evaluate(_TOP) == pytest.approx(before, abs=2)  # nothing moved under the finger
    for ride, still in ((wrong, False), (second, False), (right, True)):
        ride.refresh_from_db()
        assert ride.power_counts is still
    page.reload()
    expect(power).to_have_text("640")
    head, listed = page.locator(f"{_LEFT_OUT} > summary"), page.locator(f"{_LEFT_OUT} li")
    expect(head).to_have_text("Rides whose power is not counted 2")
    expect(listed.first).to_be_hidden()  # folded till it is asked for (the maintainer, 2026-12-31)
    with page.expect_response("**/training/display"):
        head.click()
    page.reload()
    expect(listed.first).to_be_visible()
    power.click()
    expect(name).to_contain_text("Ride of 640 W")
    page.evaluate(_TWICE)
    for left, watts in ((1, 1500), (0, 1900)):  # and back: the ride of the power pressed is always the one it is set on
        listed.filter(has_text=f"Ride of {watts} W").get_by_role("button", name="Count its power again").click()
        expect(listed).to_have_count(left)
        expect(power).to_have_text(str(watts))
        expect(name).to_contain_text(f"Ride of {watts} W")
    wrong.refresh_from_db()
    assert wrong.power_counts is True


@pytest.mark.django_db(transaction=True)
def test_a_ride_given_back_from_the_list_leaves_the_next_one_in_its_place(page: Page, live_server, member):  # noqa: F811
    """(review) The keyboard went to the first ride of the list, off the screen, whichever was given back; Safari, at
    the end of a page grown shorter, past its end."""
    for ago in range(2, 8):
        _ride(member, ago, 600 + ago, power_counts=ago == 7)
    User.objects.filter(pk=member.pk).update(training_display={"folds": {"uncounted": True}})
    _open(page, live_server, member, "records/")
    names, back = (page.locator(f"{_LEFT_OUT} {what}") for what in (".training-ride-name", "button"))
    listed = names.all_inner_texts()
    assert len(listed) == 5
    for k in (3, 3, 0):  # the last but one, the last, the first
        _pressable(page)
        page.evaluate("scrollTo(0, document.documentElement.scrollHeight)")
        page.evaluate(_FRAME)
        back.nth(k).click()
        listed.pop(k)
        expect(names).to_have_text(listed)
        going_on = names.nth(min(k, len(listed) - 1))
        expect(going_on).to_be_focused()
        expect(going_on).to_be_in_viewport()
        page.evaluate(_FRAME)
        assert page.evaluate("scrollY + innerHeight - document.documentElement.scrollHeight") <= 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("pressed", ["the table", "the lines", "the surface"])
def test_a_year_s_next_ride_stands_in_the_place_of_the_one_left_out(page: Page, live_server, member, pressed):  # noqa: F811
    for ago, watts in ((800, 1900), (800, 700), (5, 900)):  # the year's next best, not the best of any other
        _ride(member, ago, watts)
    if pressed == "the surface":
        User.objects.filter(pk=member.pk).update(training_display={"curves": "surface", "turn": 0, "tilt": 30})
    _open(page, live_server, member, "records/")
    card = page.locator(".training-looked")
    if pressed == "the table":
        page.get_by_text("As a table").click()
        page.get_by_role("button", name="1900", exact=True).first.click()
    elif pressed == "the lines":
        lines = page.locator(".training-chart canvas")
        lines.scroll_into_view_if_needed()
        lines.click(
            position=lines.evaluate(
                "c => { const p = Chart.getChart(c).getDatasetMeta(0).data[4]; return { x: p.x, y: p.y }; }"
            )
        )
    else:
        canvas, said = page.locator("canvas.training-3d"), page.locator(".training-3d-said")
        canvas.scroll_into_view_if_needed()
        box = canvas.bounding_box()
        assert box
        places = [(x / 20, y / 20) for y in range(1, 20) for x in range(1, 20)]
        for x, y in places:
            page.mouse.move(box["x"] + box["width"] * x, box["y"] + box["height"] * y)
            if said.is_visible() and said.inner_text().endswith(": 1900 W"):
                break
        page.mouse.down()
        page.mouse.up()
    expect(card).to_contain_text("Ride of 1900 W")
    card.get_by_role("button", name="Do not count its power").click()
    expect(card).to_contain_text("Ride of 700 W")
    expect(card.get_by_role("button", name="Do not count its power")).to_be_in_viewport()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("held", [False, True])
def test_the_only_ride_of_a_period_left_out_is_still_there_to_be_given_back(page: Page, live_server, member, held):  # noqa: F811
    """No power is left to stand its card under: the list at the end has it, and a keyboard goes on from there. Nothing
    more of the press folds the header now in the button's place, to be kept so: a double click's second did, and a key
    held down (review)."""
    ride = ServiceRide.objects.create(
        user=member, service="intervals", external_id="i5", ridden_on=_day(5), measured_power=True, elapsed_s=3700,
        started_at=timezone.now() - datetime.timedelta(days=5), duration_s=3600, distance_m=40000, climb_m=0,
        **dict.fromkeys(PEAK_FIELDS, 1900),
    )  # fmt: skip
    _open(page, live_server, member, "records/")
    page.evaluate(_TWICE)
    _best(page).click()
    expect(page.locator(".training-looked")).to_contain_text("A ride from intervals.icu")
    left, curves = page.locator(_LEFT_OUT), page.locator('[data-fold="curves"]')

    def press(name, gone_to):
        button, head = page.get_by_role("button", name=name), gone_to.locator("> summary")
        if held:
            button.focus()
            page.keyboard.down("Enter")
        else:
            button.click()
        expect(head).to_be_focused()
        expect(head).to_be_in_viewport()
        if held:
            for _ in range(3):
                page.keyboard.down("Enter")  # held, it comes again and again
            page.keyboard.up("Enter")
        page.evaluate(_FRAME)
        ride.refresh_from_db()

    press("Do not count its power", left)
    assert ride.power_counts is False
    expect(page.locator("table .training-power")).to_have_count(0)
    expect(left).to_have_js_property("open", False)
    page.keyboard.press("Enter")
    press("Count its power again", curves)  # the list gone, the curves over it
    assert ride.power_counts is True
    expect(left).to_have_count(0)
    expect(curves).to_have_js_property("open", True)
    assert User.objects.get(pk=member.pk).training_display["folds"] == {"uncounted": True}


@pytest.mark.django_db(transaction=True)
def test_a_point_of_the_lines_opens_its_ride_and_a_year_hidden_stays_so(page: Page, live_server, member):  # noqa: F811
    _ride(member, 5, 600)
    _ride(member, 800, 900)
    _open(page, live_server, member, "records/")
    chart = page.locator(".training-chart canvas")
    chart.scroll_into_view_if_needed()
    at = chart.evaluate("c => { const p = Chart.getChart(c).getDatasetMeta(0).data[4]; return { x: p.x, y: p.y }; }")
    chart.click(position=at)
    expect(page.locator(".training-looked")).to_contain_text("Ride of 900 W")  # of another year than the period's
    legend = "c => Chart.getChart(c).legend.legendHitBoxes.map(b => ({ x: b.left + b.width / 2, y: b.top + 6 }))"
    seen = "c => [0, 1].map(k => Chart.getChart(c).isDatasetVisible(k))"
    with page.expect_response("**/training/display"):
        chart.click(position=chart.evaluate(legend)[1])
    assert chart.evaluate(seen) == [True, False]
    page.reload()
    chart.wait_for()
    assert chart.evaluate(seen) == [True, False]


@pytest.mark.django_db(transaction=True)
def test_a_table_opened_or_folded_is_so_on_the_next_visit(page: Page, live_server, member):  # noqa: F811
    for ago in (3, 2):
        FtpValue.objects.create(user=member, day=_day(ago), watts=250, kind="estimate")
    _ride(member, 5, 600)
    _open(page, live_server, member, "progress/")
    ftp, volume = (page.locator(f'[data-fold="{key}_table"]') for key in ("ftp", "volume"))
    for fold in (ftp, volume):
        with page.expect_response("**/training/display"):
            fold.locator("summary").click()
    page.reload()
    expect(ftp).to_have_attribute("open", "")
    expect(volume).to_be_visible()
    expect(volume).not_to_have_attribute("open", "")


_SECTIONS = {
    "progress/": ["ftp", "w_per_kg", "threshold", "weight", "volume"],
    "records/": ["routes", "peaks", "curves", "uncounted"],
}
# a chart as wide as its box, in the screen's own pixels, with something drawn on it
_WHOLE = """all => all.map(c => c.offsetWidth === c.parentNode.clientWidth
    && Math.abs(c.width - c.offsetWidth * devicePixelRatio) < 3
    && c.getContext('2d').getImageData(0, 0, c.width, c.height).data.some(one => one))"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("part", "curves", "charts"), [("progress/", "lines", 5), ("records/", "lines", 1), ("records/", "surface", 1)]
)
def test_every_section_folds_with_its_chart_and_is_so_on_the_next_visit(
    page: Page, live_server, member, part, curves, charts  # noqa: F811
):  # fmt: skip
    """The maintainer, 2026-12-31: the charts too, not the tables alone. One folded as the page opens, the phone turned
    on its side since, is as wide as its box once it is unfolded."""
    WeightEntry.objects.create(user=member, day=_day(40), kg="70", where="training")
    for ago, watts in ((3, 600), (20, 800)):  # of two weeks whatever the day today is
        _ride(member, ago, watts)
        FtpValue.objects.create(user=member, day=_day(ago), watts=250, kind="estimate")
        ThresholdHr.objects.create(user=member, day=_day(ago), bpm=170)
        WeightEntry.objects.create(user=member, day=_day(ago), kg="71", where="training")
    _ride(member, 5, 1900, power_counts=False)
    User.objects.filter(pk=member.pk).update(training_display={"curves": curves})
    _open(page, live_server, member, part)
    parts, heads = page.locator(".training-data > *"), page.locator(".cabinet-section > summary")
    expect(parts).to_have_count(len(_SECTIONS[part]))
    assert parts.evaluate_all("all => all.map(one => one.dataset.fold)") == _SECTIONS[part]  # nothing is outside one
    for head in heads.all():
        with page.expect_response("**/training/display"):
            head.click()
    page.reload()
    expect(parts).to_have_count(len(_SECTIONS[part]))
    assert parts.evaluate_all("all => all.map(one => one.open)") == [key == "uncounted" for key in _SECTIONS[part]]
    page.evaluate(_FRAME)
    page.set_viewport_size({"width": 844, "height": 390})
    drawn = page.locator("#training-main canvas")
    for head in heads.all()[: 5 if part == "progress/" else 3]:
        head.click()
    expect(drawn).to_have_count(charts)
    for chart in drawn.all():
        expect(chart).to_be_visible()
    page.evaluate(_FRAME)
    assert drawn.evaluate_all(_WHOLE) == [True] * charts


# every word the surface draws, with its place and whether an outline parts it from what it lies on: what is drawn since
# the canvas was last cleared
_WORDS = """() => { window.words = []; let outlined = ''; const draw = CanvasRenderingContext2D.prototype.fillText;
    const line = CanvasRenderingContext2D.prototype.strokeText;
    CanvasRenderingContext2D.prototype.strokeText = function (text, x, y) {
        outlined = this.lineWidth >= 3 && this.strokeStyle !== this.fillStyle ? [text, x, y].join() : '';
        return line.apply(this, arguments); };
    const wide = Object.getOwnPropertyDescriptor(HTMLCanvasElement.prototype, 'width');
    Object.defineProperty(HTMLCanvasElement.prototype, 'width', { get: wide.get, set(value) {
        if (this.classList.contains('training-3d')) window.words = [];
        wide.set.call(this, value); } });
    CanvasRenderingContext2D.prototype.fillText = function (text, x, y) {
        const wide = this.measureText(text).width;
        const parted = outlined === [text, x, y].join();
        if (this.canvas.classList.contains('training-3d')) window.words.push([text, x, y, wide, parted]);
        return draw.apply(this, arguments); }; }"""
_FRAME = "() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("lang", "width"), [("en", 1280), ("kk", 360)])
def test_the_surface_s_words_are_whole_and_apart_from_every_side(page: Page, live_server, member, lang, width):  # noqa: F811
    for ago, watts in ((2, 600), (400, 1400), (800, 900), (1200, 700)):
        _ride(member, ago, watts, peak_5s_w=watts * 2)
    years = {str(_day(2).year), str(_day(1200).year)}
    User.objects.filter(pk=member.pk).update(training_display={"curves": "surface", "turn": 0, "tilt": 5})
    page.add_init_script(f"({_WORDS})()")
    _open(page, live_server, member)
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(f"{live_server.url}/{lang}/training/records/")
    canvas = page.locator("canvas.training-3d")
    canvas.wait_for()
    page.wait_for_function("window.words && window.words.length")  # drawn: till then it is a canvas's own 300 px wide
    size = canvas.evaluate("c => [c.clientWidth, c.clientHeight, c.width / devicePixelRatio]")
    assert size[2] == pytest.approx(size[0], abs=1)  # its words are as large as its font says
    left, down = page.locator(".training-surface button").nth(0), page.locator(".training-surface button").nth(3)
    for _tilt in range(5):
        for _turn in range(24):
            page.evaluate(_FRAME)
            words = page.evaluate("window.words")
            assert years <= {word[0] for word in words}, words
            for k, (text, x, y, wide, outlined) in enumerate(words):
                assert outlined, text  # read over a corner of the surface as well
                assert x >= 0 and x + wide <= size[0] and 6 <= y <= size[1] - 6, (text, x, y, size)
                for other, x2, y2, wide2, _outlined in words[:k]:
                    assert x >= x2 + wide2 or x2 >= x + wide or abs(y - y2) >= 12, (text, other)
            left.click()
        down.click()
        down.click()
    _nothing_off_the_edge(page)


@pytest.mark.django_db(transaction=True)
def test_the_surface_is_turned_by_the_mouse_the_keys_and_its_buttons_and_stays_so(page: Page, live_server, member):  # noqa: F811
    for ago, watts in ((2, 600), (400, 1400), (800, 900)):
        _ride(member, ago, watts, peak_5s_w=watts * 2)
    _open(page, live_server, member, "records/")
    page.set_viewport_size({"width": 1280, "height": 900})
    page.get_by_role("button", name="3D").click()
    canvas, said = page.locator("canvas.training-3d"), page.locator(".training-3d-said")
    canvas.scroll_into_view_if_needed()

    def view():
        kept = User.objects.get(pk=member.pk).training_display
        return kept["turn"], kept["tilt"]

    box = canvas.bounding_box()
    assert box
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 60, y + 40, steps=4)
    with page.expect_response("**/training/display"):
        page.mouse.up()
    assert view() == (355, 45)  # half a degree a pixel, from 325 and 25
    expect(page.locator(".training-looked")).to_have_count(0)  # a turn is no press on a point
    with page.expect_response("**/training/display"):
        page.get_by_role("button", name="Turn to the right").click()
    assert view() == (10, 45)
    with page.expect_response("**/training/display"):
        page.get_by_role("button", name="Turn to the right").press("ArrowDown")  # Safari's press gives it no focus
    assert view() == (10, 50)
    # the pointer over a point says it, a press opens its ride
    box = canvas.bounding_box()  # its buttons brought into view, the page has scrolled
    assert box
    for step in range(40):
        page.mouse.move(box["x"] + box["width"] * step / 40, box["y"] + box["height"] / 2)
        if said.is_visible():
            break
    expect(said).to_be_visible()
    expect(said).to_have_text(re.compile(r"^\d{4}, .+: \d+ W$"))
    power = said.inner_text().rsplit(": ", 1)[1]
    page.mouse.down()
    page.mouse.up()
    expect(page.locator(".training-looked")).to_contain_text(power)
    page.reload()
    expect(page.get_by_role("button", name="2D")).to_have_attribute("aria-pressed", "true")
    assert view() == (10, 50)
    expect(canvas).to_be_visible()
    assert canvas.evaluate("c => getComputedStyle(c).touchAction") == "pan-y"  # a finger up or down scrolls the page


@pytest.mark.django_db(transaction=True)
def test_a_year_with_power_at_one_length_alone_is_a_dot_on_the_surface(page: Page, live_server, member):  # noqa: F811
    """(review) A line through one point draws nothing: a ride of half a minute, the only one, left the box empty."""
    _ride(member, 5, None, peak_5s_w=600)
    User.objects.filter(pk=member.pk).update(training_display={"curves": "surface"})
    page.add_init_script(
        "window.dots = new Set(); const arc = CanvasRenderingContext2D.prototype.arc;"
        "CanvasRenderingContext2D.prototype.arc = function (x, y) {"
        "    window.dots.add(Math.round(x) + ' ' + Math.round(y)); return arc.apply(this, arguments); };"
    )
    _open(page, live_server, member, "records/")
    page.locator("canvas.training-3d").wait_for()
    page.evaluate(_FRAME)
    assert page.evaluate("window.dots.size") == 1


_PRESSES = {
    # it took the first one's place: as that one moved on by a pixel, the surface jumped by 99 degrees
    "a second finger let go": """tell('pointerdown', 1, 100); tell('pointermove', 1, 120);
        tell('pointerdown', 2, 300); tell('pointermove', 2, 290); tell('pointermove', 1, 121);
        tell('pointerup', 2, 290); tell('pointermove', 1, 140); tell('pointerup', 1, 140);""",
    "a second finger the page's scroll took": """tell('pointerdown', 1, 100); tell('pointermove', 1, 120);
        tell('pointerdown', 2, 300); tell('pointermove', 1, 121); tell('pointercancel', 2, 290);
        tell('pointermove', 1, 140); tell('pointerup', 1, 140);""",
    # ctrl and a click on a Mac opens the browser's menu, which keeps the button's end to itself: no button down, the
    # mouse turned the surface, and the next press was taken for the one before
    "a press whose end was not told": """tell('pointerdown', 1, 100); tell('pointermove', 1, 200, 0);
        tell('pointerdown', 1, 300); tell('pointermove', 1, 340); tell('pointerup', 1, 340);""",
}


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("presses", _PRESSES)
def test_the_surface_is_turned_by_the_one_press_that_holds_it(page: Page, live_server, member, presses):  # noqa: F811
    """(review)"""
    _ride(member, 5, 600)
    User.objects.filter(pk=member.pk).update(training_display={"curves": "surface", "turn": 100})
    _open(page, live_server, member, "records/")
    with page.expect_response("**/training/display"):
        page.locator("canvas.training-3d").evaluate(
            """canvas => {
                canvas.setPointerCapture = () => {}; // refuses a pointer the browser does not know
                const tell = (kind, pointerId, clientX, buttons = kind === 'pointerup' ? 0 : 1) => canvas.dispatchEvent(
                    new PointerEvent(kind, { pointerId, clientX, clientY: 300, buttons, pointerType: 'touch' }));
                """
            + _PRESSES[presses]
            + "}"
        )
    kept = User.objects.get(pk=member.pk).training_display
    assert (kept["turn"], kept["tilt"]) == (120, 25)  # that press's 40 pixels, half a degree each


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
@pytest.mark.parametrize("width", [320, 360])
def test_the_period_and_a_ride_s_card_fit_a_narrow_phone(page: Page, live_server, member, lang, width):  # noqa: F811
    _ride(member, 5, 1900)
    _ride(member, 800, 900)
    User.objects.filter(pk=member.pk).update(
        training_display={"period": "custom", "since": _day(89).isoformat(), "until": _day(0).isoformat()}
    )
    _open(page, live_server, member)
    page.set_viewport_size({"width": width, "height": 780})
    page.goto(f"{live_server.url}/{lang}/training/records/")
    _best(page).click()
    page.locator("#training-main button[aria-pressed]").click()
    page.locator("canvas.training-3d").wait_for()
    small = page.evaluate(
        """() => [...document.querySelectorAll('#training-main :is(button, summary, select, input)')]
            .map(e => [e.textContent.trim().slice(0, 20), e.offsetWidth, e.offsetHeight])
            .filter(([, wide, high]) => high && (wide < 44 || high < 44))"""
    )
    assert small == []
    past = page.locator(".training-ride").first.evaluate("e => e.getBoundingClientRect().right - innerWidth")
    assert past <= 0, past
    _nothing_off_the_edge(page)
