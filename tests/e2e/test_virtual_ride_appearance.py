"""Appearance, the setup's sixth section (the maintainer, 2026-12-23; Graphics, the desktop app's alone, until then):
what the ride's screen shows -- where each reading comes from, the segments' windows, the Nearby table's figures -- each
on a plate of its own under its name, on the web too; and "Readings" counts every device the member keeps as connected,
by what each has given, so that a device coming or going in Devices changes nothing there."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu
from tests.e2e.test_virtual_ride_hidden import _riding
from tests.e2e.test_virtual_ride_sources import TRAINER_AND_METER, _with

# each plate: whether it is framed and shaded apart from its section, and whether its name stands inside its frame
_PLATES = """() => [...document.querySelectorAll('#graphicsBox .sub')].filter(e => e.getBoundingClientRect().height)
  .map(e => {
    const c = getComputedStyle(e), box = e.getBoundingClientRect();
    const head = e.querySelector(':scope > legend, :scope > h3'), name = head.getBoundingClientRect();
    return { name: head.textContent.trim(), framed: parseFloat(c.borderTopWidth) >= 1,
      apart: c.backgroundColor !== getComputedStyle(e.closest('.box')).backgroundColor,
      inside: name.top >= box.top + parseFloat(c.borderTopWidth) && name.bottom <= box.bottom }; })"""


@pytest.mark.django_db(transaction=True)
def test_appearance_holds_what_the_ride_s_screen_shows_each_part_on_a_plate_under_its_name(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, "en")
    box = page.locator("#graphicsBox")
    expect(box.locator("h2")).to_have_text("6Appearance")
    expect(page.locator("#appLook")).to_be_hidden()  # the desktop app's own graphics
    # what matters most first (#786): the readings, there once a device gives one, then the segments' windows and the
    # Nearby table's figures
    _with(page, TRAINER_AND_METER)
    plates = page.evaluate(_PLATES)
    assert [p["name"] for p in plates] == ["Sensor readings", "Segment windows", "What the Nearby table shows"]
    assert all(p["framed"] and p["apart"] and p["inside"] for p in plates), plates
    # which windows to show stands over what they show, a name of its own between: alike, the boxes were one list
    parts = ["#segOn", "#segLaps", "#segFieldsName", "#segFields input"]
    at = page.evaluate("parts => parts.map(s => $('#segWindow').querySelector(s).getBoundingClientRect().top)", parts)
    assert at == sorted(at), at


@pytest.mark.django_db(transaction=True)
def test_the_readings_a_device_gives_are_kept_in_the_order_the_devices_first_gave_them(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, "en")
    _with(page, TRAINER_AND_METER)
    gives = dict(page.evaluate("settings.gives"))
    assert [key for key, _ in page.evaluate("settings.gives")] == ["KICKR CORE", "Stages L"], gives
    assert set(gives["KICKR CORE"]) == {"trainer", "power", "cadence"} and set(gives["Stages L"]) == {
        "power",
        "cadence",
    }


# the rows of "Readings": a reading's devices by name, each with its figure, and its dropdown kept as the same element
_ROWS = """() => [...document.querySelectorAll('#srcList .src')].map(r => ({
  reading: r.querySelector('select').id, devs: [...r.querySelectorAll('.src-name')].map(n => n.textContent),
  figures: [...r.querySelectorAll('.src-val')].map(v => v.textContent),
  same: r.querySelector('select').marked === true }))"""


@pytest.mark.django_db(transaction=True)
def test_readings_list_every_kept_device_by_what_it_gave_connected_or_away(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, "en")
    # two remembered devices, away, and what each gave when it was here -- the meter seen first, the trainer after it
    page.evaluate(
        """() => { Sensors.saved = [{ id: 'bt-kickr', name: 'KICKR CORE' }, { id: 'bt-stages', name: 'Stages L' }];
          settings.gives = [['Stages L', ['power', 'cadence']], ['KICKR CORE', ['trainer', 'power', 'cadence']]];
          Sensors.changed(); }"""
    )
    away = page.evaluate(_ROWS)
    # the power from the trainer first, as a ride takes it untouched; the cadence in the order they first gave it
    assert [(r["reading"], r["devs"]) for r in away] == [
        ("src-power", ["Bluetooth: KICKR CORE", "Bluetooth: Stages L"]),
        ("src-cadence", ["Bluetooth: Stages L", "Bluetooth: KICKR CORE"]),
    ], away
    assert all(f == "\u2014" for r in away for f in r["figures"]), away  # a dash, each away
    page.evaluate("document.querySelectorAll('#srcList select').forEach(s => { s.marked = true; })")
    # the trainer comes in: its figures, and nothing else of the block -- the same rows, the same elements
    _with(page, TRAINER_AND_METER[:1])
    here = page.evaluate(_ROWS)
    assert [(r["reading"], r["devs"]) for r in here] == [(r["reading"], r["devs"]) for r in away], here
    assert all(r["same"] for r in here), here
    expect(page.locator("#srcList .src-val").first).to_have_text("200 W")
    # and goes again: still the same rows
    page.evaluate("Sensors.devs.length = 0, Sensors.changed()")
    gone = page.evaluate(_ROWS)
    assert [(r["reading"], r["devs"]) for r in gone] == [(r["reading"], r["devs"]) for r in away], gone
    assert all(r["same"] for r in gone), gone
    # forgotten, the meter leaves the block, and what it gave goes with it
    page.evaluate("Sensors.forget(Sensors.saved.find(s => s.name === 'Stages L'))")
    left = page.evaluate(_ROWS)
    assert [(r["reading"], r["devs"]) for r in left] == [
        ("src-power", ["Bluetooth: KICKR CORE"]),
        ("src-cadence", ["Bluetooth: KICKR CORE"]),
    ], left
    assert "Stages L" not in [key for key, _ in page.evaluate("settings.gives")]


@pytest.mark.django_db(transaction=True)
def test_an_ant_sensor_kept_is_listed_by_its_kind_s_readings_while_it_is_away(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, "en")
    page.evaluate("Ant.saved = [{ id: 'ant:11:12345', type: 11, number: 12345 }]; Sensors.changed()")
    rows = page.evaluate(_ROWS)
    assert [(r["reading"], r["devs"]) for r in rows] == [("src-power", ["ANT+: 12345"])], rows


@pytest.mark.django_db(transaction=True)
def test_what_devices_gave_keeps_its_order_and_a_copy_of_any_shape_is_borne(page: Page, live_server):
    """(review) the account keeps the settings as jsonb, which sorts an object's keys by their length: kept as an
    object, the order the devices first gave anything came back shortest name first. A list keeps it; and a copy of
    another shape -- an older page's, one written through the API -- counts as none, Forget still forgetting."""
    _trainer_in_its_menu(page, live_server, "en")
    page.evaluate(
        """() => { Sensors.saved = [{ id: 'bt-h10', name: 'Polar H10 long name' }, { id: 'bt-hrm', name: 'HRM' }];
          settings.gives = JSON.parse(JSON.stringify([['Polar H10 long name', ['hr']], ['HRM', ['hr']]]));
          Sensors.changed(); }"""
    )
    rows = page.evaluate(_ROWS)
    devs = ["Bluetooth: Polar H10 long name", "Bluetooth: HRM"]  # the first to give, first: not the shorter name
    assert [(r["reading"], r["devs"]) for r in rows] == [("src-hr", devs)], rows
    page.evaluate("settings.gives = { HRM: ['hr'] }; renderSources()")  # not a list: none kept
    expect(page.locator("#srcBox")).to_be_hidden()
    page.evaluate("Sensors.forget(Sensors.saved.find(s => s.name === 'HRM'))")  # throws nothing, forgets all the same
    assert page.evaluate("Sensors.saved.map(s => s.name)") == ["Polar H10 long name"]


@pytest.mark.django_db(transaction=True)
def test_past_the_devices_kept_in_mind_a_device_still_kept_never_goes(page: Page, live_server):
    """(review) past 32 devices the first seen went, the member's own trainer among them: it left Readings away."""
    _trainer_in_its_menu(page, live_server, "en")
    page.evaluate(
        """() => { Sensors.saved = [{ id: 'bt-kickr', name: 'KICKR CORE' }];
          settings.gives = [['KICKR CORE', ['trainer', 'power']],
                            ...Array.from({ length: 32 }, (_, i) => ['gone ' + i, ['power']])];
          Sensors.changed(); }"""
    )
    _with(page, TRAINER_AND_METER[1:])  # one more device gives its readings: one entry too many
    kept = [key for key, _ in page.evaluate("settings.gives")]
    assert len(kept) == 32 and kept[0] == "KICKR CORE" and "gone 0" not in kept and kept[-1] == "Stages L", kept
    assert "Bluetooth: KICKR CORE" in page.evaluate(_ROWS)[0]["devs"]


@pytest.mark.django_db(transaction=True)
def test_a_kept_device_coming_in_stays_in_readings_before_it_gives_anything(page: Page, live_server):
    """(review) a remembered device opening -- connecting, or asleep and tried again -- has given nothing yet this
    visit: it left Readings until it did, the rows rebuilt; an ANT+ sensor wanted and not heard yet, likewise."""
    _trainer_in_its_menu(page, live_server, "en")
    page.evaluate(
        """() => { Sensors.saved = [{ id: 'bt-kickr', name: 'KICKR CORE' }, { id: 'bt-stages', name: 'Stages L' }];
          Ant.saved = [{ id: 'ant:11:12345', type: 11, number: 12345 }];
          settings.gives = [['Stages L', ['power', 'cadence']], ['KICKR CORE', ['trainer', 'power', 'cadence']]];
          Sensors.changed(); document.querySelectorAll('#srcList select').forEach(s => { s.marked = true; }); }"""
    )
    away = page.evaluate(_ROWS)
    page.evaluate(
        """() => { const meter = new BLEDev({ id: 'bt-stages', name: 'Stages L' }), ant = new AntDev(11, 12345);
          Sensors.devs.push(meter, ant); Sensors.changed(); }"""
    )
    coming = page.evaluate(_ROWS)
    assert [(r["reading"], r["devs"]) for r in coming] == [(r["reading"], r["devs"]) for r in away], coming
    assert all(r["same"] for r in coming), coming


@pytest.mark.django_db(transaction=True)
def test_untouched_a_ride_takes_a_reading_in_readings_order_not_by_who_came_in_first(page: Page, live_server):
    """(the maintainer, 2026-12-23) a reading the member has not ordered is taken as Readings lists its devices -- a
    trainer first for the power, then in the order they first gave anything --, not from the first connected today:
    the two could name different leaders (review)."""
    _trainer_in_its_menu(page, live_server, "en")
    page.evaluate(
        """() => { Sensors.saved = [{ id: 'bt-h10', name: 'Polar H10' }, { id: 'bt-hrm', name: 'HRM-Pro' }];
          settings.gives = [['Polar H10', ['hr']], ['HRM-Pro', ['hr']]]; }"""
    )
    _with(page, [["HRM-Pro", ["hr"], {"hrV": 140}], ["Polar H10", ["hr"], {"hrV": 150}]])  # the HRM-Pro first today
    assert page.evaluate(_ROWS)[0]["devs"] == ["Bluetooth: Polar H10", "Bluetooth: HRM-Pro"]
    assert page.evaluate("Sensors.ranked('hr').map(d => d.name)") == ["Polar H10", "HRM-Pro"]
    assert page.evaluate("Sensors.hr()") == 150  # the H10's, first in the list


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [320, 360])
def test_on_a_phone_each_device_in_readings_keeps_its_whole_name(page: Page, live_server, width: int):
    """(review) on its plate a phone left Readings' names 74 px in Kazakh at 360, 34 at 320: two devices both read
    "Bluetoot...". There a name takes a line of its own over its figure and buttons."""
    page.set_viewport_size({"width": width, "height": 800})
    _trainer_in_its_menu(page, live_server, "kk")
    _with(page, TRAINER_AND_METER)
    cut = page.evaluate(
        """() => [...document.querySelectorAll('#srcList .src-name')]
          .filter(n => n.scrollWidth > n.clientWidth + 1).map(n => n.textContent)"""
    )
    assert cut == [], cut


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("width", "columns"), [(390, 1), (834, 1), (1280, 2)], ids=["phone", "tablet", "computer"])
def test_readings_and_the_nearby_table_s_figures_stand_in_two_columns_on_a_computer(
    page: Page, live_server, width: int, columns: int
):
    """(#786) both stood in one column beside an empty half of the plate. (review) on a 1280 px screen Readings ran the
    whole section, a reading's name 900 px from its dropdown: a row is no wider than 560 px at any width."""
    page.set_viewport_size({"width": width, "height": 900})
    _trainer_in_its_menu(page, live_server, "en")
    _with(page, TRAINER_AND_METER)
    for rows in ("#srcList .src", "#boardFields .board-field"):
        at = page.evaluate(
            """rows => [...document.querySelectorAll(rows)].map(e => e.getBoundingClientRect())
              .map(r => [Math.round(r.left), Math.round(r.width)])""",
            rows,
        )
        assert len({left for left, _ in at}) == columns and max(wide for _, wide in at) <= 560, (rows, at)
    # and on a computer the second column of every plate begins at one line
    if columns == 2:
        seconds = page.evaluate(
            """() => ['#srcList .src', '#segFields .chk', '#boardFields .board-field'].map(rows =>
              Math.max(...[...document.querySelectorAll(rows)].map(e => e.getBoundingClientRect().left)))"""
        )
        assert max(seconds) - min(seconds) < 1, seconds


@pytest.mark.django_db(transaction=True)
def test_a_race_s_checkpoints_stand_on_the_same_plate_as_appearance_s_parts(page: Page, live_server):
    """(the maintainer, 2026-12-23) the checkpoints were the one named group of settings left a bold line over
    boxes: one kind, one look."""
    _trainer_in_its_menu(page, live_server, "en")
    look = """e => { const c = getComputedStyle(e);
      return [c.borderTopWidth, c.borderTopStyle, c.borderTopColor, c.backgroundColor, c.borderTopLeftRadius]
        .join(' '); }"""
    page.evaluate("$('#routeControls').classList.remove('hidden')")
    assert page.locator("#routeControls").evaluate(look) == page.locator("#graphicsBox .board-fields").evaluate(look)
    inside = page.evaluate(
        """() => { const box = $('#routeControls').getBoundingClientRect(), name = $('#routeControls > legend');
          return name.getBoundingClientRect().top >= box.top + 1; }"""
    )
    assert inside  # its name within its frame, not on the line


@pytest.mark.django_db(transaction=True)
def test_an_ant_power_meter_that_gave_its_cadence_keeps_both_rows_away_or_here(page: Page, live_server):
    """(review) an ANT+ power meter sends its cadence too: away it was listed by its kind alone, the power, so taking it
    off took it out of the cadence's row, the block rebuilt."""
    _trainer_in_its_menu(page, live_server, "en")
    page.evaluate(
        """() => { Ant.saved = [{ id: 'ant:11:12345', type: 11, number: 12345 }];
          settings.gives = [['ant:11:12345', ['power', 'cadence']]]; Sensors.changed(); }"""
    )
    away = page.evaluate(_ROWS)
    assert [(r["reading"], r["devs"]) for r in away] == [
        ("src-power", ["ANT+: 12345"]),
        ("src-cadence", ["ANT+: 12345"]),
    ]
    page.evaluate("document.querySelectorAll('#srcList select').forEach(s => { s.marked = true; })")
    page.evaluate(
        """() => { const m = new AntDev(11, 12345); ['power', 'cadence'].forEach(r => m.roles.add(r));
          Sensors.devs.push(m); Sensors.changed(); }"""
    )
    page.evaluate("Sensors.remove(Sensors.devs[0])")
    after = page.evaluate(_ROWS)
    assert [(r["reading"], r["devs"]) for r in after] == [(r["reading"], r["devs"]) for r in away], after
    assert all(r["same"] for r in after), after


@pytest.mark.django_db(transaction=True)
def test_a_trainer_known_as_one_leads_the_power_in_the_ride_as_in_readings_on_a_lesser_connect(page: Page, live_server):
    """(review) a trainer that connects this time without its control (its FTMS not found) is still a trainer by what it
    gave: first in Readings' power, it came behind the meter in the ride, which read the meter's 220 W."""
    _trainer_in_its_menu(page, live_server, "en")
    page.evaluate(
        """() => { Sensors.saved = [{ id: 'KICKR CORE', name: 'KICKR CORE' }, { id: 'Stages L', name: 'Stages L' }];
          settings.gives = [['Stages L', ['power', 'cadence']], ['KICKR CORE', ['trainer', 'power', 'cadence']]]; }"""
    )
    _with(page, [["Stages L", ["power"], {"powerV": 220}], ["KICKR CORE", ["power"], {"powerV": 200}]])
    assert page.evaluate(_ROWS)[0]["devs"] == ["Bluetooth: KICKR CORE", "Bluetooth: Stages L"]
    assert page.evaluate("Sensors.ranked('power').map(d => d.name)") == ["KICKR CORE", "Stages L"]
    assert page.evaluate("Sensors.power()") == 200


@pytest.mark.django_db(transaction=True)
def test_what_a_device_gave_is_its_own_whatever_the_spelling_of_its_name(page: Page, live_server):
    """(review) the account's spelling of a name and a browser's or the app's may differ by a space or a letter's case,
    as the saved list allows: what the device gave was matched letter for letter, and it left Readings as it came in."""
    _trainer_in_its_menu(page, live_server, "en")
    page.evaluate(
        """() => { Sensors.saved = [{ id: 'account:KICKR CORE 5D9A', name: 'KICKR CORE 5D9A' }];
          settings.gives = [['KICKR CORE 5D9A', ['trainer', 'power', 'cadence']]]; Sensors.changed(); }"""
    )
    away = [(r["reading"], len(r["devs"])) for r in page.evaluate(_ROWS)]
    assert away == [("src-power", 1), ("src-cadence", 1)], away
    _with(page, [["Kickr Core  5D9A", ["power"], {"powerV": 200}]])  # read by this browser so
    here = [(r["reading"], len(r["devs"])) for r in page.evaluate(_ROWS)]
    assert here == away, here
    assert [key for key, _ in page.evaluate("settings.gives")] == ["KICKR CORE 5D9A"]  # one device, one entry


@pytest.mark.django_db(transaction=True)
def test_what_devices_gave_goes_only_into_the_settings_of_the_rider_whose_devices_they_are(page: Page, live_server):
    """(review) the site away at the start, the devices are one member's while the settings taken later are another's:
    the first member's device names went into the second's settings, and to their account."""
    _trainer_in_its_menu(page, live_server, "en")
    page.evaluate("Sensors.rider = 111; settings.owner = 222; settings.gives = []; settings.unsent = false")
    _with(page, [["HRM-Pro", ["hr"], {"hrV": 140}]])
    assert page.evaluate("[settings.gives, settings.unsent]") == [[], False]
    page.evaluate("settings.owner = 111; Sensors.changed()")  # the settings are this rider's: kept
    assert [key for key, _ in page.evaluate("settings.gives")] == ["HRM-Pro"]


@pytest.mark.django_db(transaction=True)
def test_devices_here_are_noted_again_when_another_copy_of_the_settings_takes_its_place(page: Page, live_server):
    """(review) a copy of the settings taken whole -- the account's, a push refused -- lacked what the devices here had
    given, and nothing noted it again until a device's next event."""
    _trainer_in_its_menu(page, live_server, "en")
    page.evaluate("Sensors.saved = [{ id: 'HRM-Pro', name: 'HRM-Pro' }]")
    _with(page, [["HRM-Pro", ["hr"], {"hrV": 140}]])
    page.evaluate("replaceSettings({}, {})")  # a copy that knows nothing of the strap
    assert [key for key, _ in page.evaluate("settings.gives")] == ["HRM-Pro"]


@pytest.mark.django_db(transaction=True)
def test_a_device_taken_off_is_noted_before_it_goes(page: Page, live_server):
    """(review) a device's readings were noted after it had left the devices: one whose note the settings lacked left
    Readings as it was taken off."""
    _trainer_in_its_menu(page, live_server, "en")
    page.evaluate("Sensors.saved = [{ id: 'HRM-Pro', name: 'HRM-Pro' }]")
    _with(page, [["HRM-Pro", ["hr"], {"hrV": 140}]])
    page.evaluate("settings.gives = []")  # its note lost, the strap still here
    page.evaluate("Sensors.remove(fake['HRM-Pro'])")
    assert [(r["reading"], r["devs"]) for r in page.evaluate(_ROWS)] == [("src-hr", ["Bluetooth: HRM-Pro"])]


@pytest.mark.django_db(transaction=True)
def test_a_choice_of_what_a_reading_shows_keeps_the_block_through_the_next_device_event(page: Page, live_server):
    """(review) the choice of "Shown" was saved without the block's own note of what it says: the next device event drew
    the block again, its dropdowns new, an open one shut and the keyboard's focus dropped to the page."""
    _trainer_in_its_menu(page, live_server, "en")
    _with(page, TRAINER_AND_METER)
    page.locator("#src-power-shown").select_option("10")
    page.locator("#src-power-shown").focus()
    page.evaluate("document.querySelectorAll('#srcList select').forEach(s => { s.marked = true; }); Sensors.changed()")
    assert all(r["same"] for r in page.evaluate(_ROWS))
    assert page.evaluate("document.activeElement.id") == "src-power-shown"


_WIDTHS = [320, 340, 360, 375, 390, 412, 420, 428, 430, 440, 460, 470, 480, 500, 540, 600, 700, 768, 1024, 1280]
# each width's names cut, the block's rows laid out (whether a name has a line of its own), and its rows' heights --
# read after the browser has laid the page out at the width (the page's own frames are the test's, js _FRAMES)
_FIT = """() => { const list = $('#srcList');
  return { cut: [...list.querySelectorAll('.src-name')].filter(n => n.scrollWidth > n.clientWidth + 1)
             .map(n => n.textContent),
           wrap: list.classList.contains('src-wrap'),
           rows: [...list.querySelectorAll('.src-devs li')]
             .map(li => Math.round(li.getBoundingClientRect().height)) }; }"""


# the block fitted at its new width by the page's own watcher of its size, a moment after that watcher is told: one
# begun later is told later, and its timeout comes after the page's -- 120 ms were too few on a busy runner (iPhone 15)
_FITTED = """() => new Promise(done => {
  const told = new ResizeObserver(() => { told.disconnect(); setTimeout(done); }); told.observe($('#srcList')); })"""


def _fit_at(page: Page, width: int) -> dict:
    page.set_viewport_size({"width": width, "height": 900})
    page.evaluate(_FITTED)
    return page.evaluate(_FIT)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_every_width_shows_each_device_s_whole_name_and_a_device_going_moves_no_line(page: Page, live_server, lang):
    """(review) the names were given a line of their own under 420 px only: on the larger phones, 421 to 470 px, the
    plate's padding still cut them. Measured now, at every width -- and each figure as wide as its widest, so that a
    device going, its figure a dash, moves no line (the maintainer's rule for a layout that hangs on a size)."""
    _trainer_in_its_menu(page, live_server, lang)
    names = ["KICKR CORE", "Stages L", "HRM-Pro Plus"]
    page.evaluate("names => { Sensors.saved = names.map(n => ({ id: n, name: n })); }", names)
    _with(
        page,
        [
            ["KICKR CORE", ["trainer", "power", "cadence"], {"powerV": 200, "crankRpm": 88}],
            ["Stages L", ["power", "cadence"], {"powerV": 220, "crankRpm": 90}],
            ["HRM-Pro Plus", ["hr"], {"hrV": 140}],
        ],
    )
    # the fonts in first: WebKit's load does not wait for them, and one come late turns a line between the two sweeps
    page.evaluate("() => { document.body.offsetHeight; return document.fonts.ready.then(() => true); }")
    here = {width: _fit_at(page, width) for width in _WIDTHS}
    cut = {width: seen["cut"] for width, seen in here.items() if seen["cut"]}
    assert cut == {}, cut
    page.evaluate("Sensors.devs.length = 0, Sensors.changed()")  # all of them away: their figures dashes
    for width in _WIDTHS:
        away = _fit_at(page, width)
        assert (away["wrap"], away["rows"]) == (here[width]["wrap"], here[width]["rows"]), (width, away, here[width])


@pytest.mark.django_db(transaction=True)
def test_the_checkpoints_boxes_are_the_setup_s_own_as_on_every_other_plate(page: Page, live_server):
    """(the maintainer, 2026-12-23) on plates of one kind the checkpoints' boxes were a group ride window's, 22 px, the
    Nearby table's and the rest of the setup's the page's own."""
    from tests.e2e.test_virtual_ride_points import _choose

    _trainer_in_its_menu(page, live_server, lang="en")
    page.click("#modeSeg [data-mode='race']")
    _choose(page, "center", at="point", point="almaty-museum-of-arts")
    expect(page.locator("#routeControls")).to_be_visible()
    box = """e => { const c = getComputedStyle(e), l = getComputedStyle(e.closest('label'));
      return [Math.round(e.getBoundingClientRect().width), Math.round(e.getBoundingClientRect().height), l.fontSize,
              l.minHeight].join(' '); }"""
    page.evaluate("renderBoardFields()")
    assert page.locator("#routeControlList input").first.evaluate(box) == page.locator(
        "#boardFields input"
    ).first.evaluate(box)


@pytest.mark.django_db(transaction=True)
def test_the_member_s_order_holds_a_device_whatever_the_spelling_it_comes_in_under(page: Page, live_server):
    """(review) ordered while away under the account's spelling, a device that came in under this browser's lost its
    place: the rows turned round and the ride took the other device's cadence."""
    _trainer_in_its_menu(page, live_server, "en")
    page.evaluate(
        """() => { const k = 'KICKR CORE 5D9A';
          Sensors.saved = [{ id: 'account:' + k, name: k }, { id: 'Stages L', name: 'Stages L' }];
          settings.gives = [['Stages L', ['power', 'cadence']], [k, ['trainer', 'power', 'cadence']]];
          settings.sources = { cadence: { mode: 'order', order: [k, 'Stages L'] } }; Sensors.changed(); }"""
    )
    _with(
        page,
        [
            ["Kickr Core 5D9A", ["trainer", "power", "cadence"], {"powerV": 200, "crankRpm": 88}],
            ["Stages L", ["power", "cadence"], {"powerV": 220, "crankRpm": 90}],
        ],
    )
    rows = {r["reading"]: r["devs"] for r in page.evaluate(_ROWS)}
    assert rows["src-cadence"][0].lower().startswith("bluetooth: kickr core"), rows
    assert page.evaluate("Sensors.crank()") == 88  # the trainer's, first in the member's order


@pytest.mark.django_db(transaction=True)
def test_a_new_member_s_devices_are_noted_in_settings_no_one_owns_yet(page: Page, live_server):
    """(review) a member signed in on a browser that kept no settings, with an account that keeps none: the copy has no
    owner until it is first saved, and the devices' readings went unnoted -- a strap taken off left Readings."""
    _trainer_in_its_menu(page, live_server, "en")
    page.evaluate("Sensors.rider = 111; delete settings.owner; settings.gives = []")
    _with(page, [["HRM-Pro", ["hr"], {"hrV": 140}]])
    assert [key for key, _ in page.evaluate("settings.gives")] == ["HRM-Pro"]


@pytest.mark.django_db(transaction=True)
def test_an_order_of_another_shape_written_through_the_api_breaks_no_reading(page: Page, live_server):
    """(review) the settings are kept as any object the API is sent: an order holding a number threw as it was matched
    by name, and the ride's readings, the devices' list and Readings broke with it."""
    _trainer_in_its_menu(page, live_server, "en")
    page.evaluate("settings.sources = { power: { mode: 'order', order: [5, {}, null, 'KICKR CORE'] } }")
    _with(page, TRAINER_AND_METER)
    assert page.evaluate("Sensors.power()") == 200  # the trainer's, the one name the order holds
    assert page.evaluate(_ROWS)[0]["devs"][0] == "Bluetooth: KICKR CORE"


@pytest.mark.django_db(transaction=True)
def test_a_width_that_turns_the_names_lines_raises_no_resize_loop_error(page: Page, live_server):
    """(review) the names fitted inside the watcher of the block's own size: each width that gave a name a line of its
    own or took it back changed that size in its own report, and the browser said "ResizeObserver loop" on the page."""
    _trainer_in_its_menu(page, live_server, "kk")
    names = ["KICKR CORE 5D9A", "HRM-Pro Plus"]
    page.evaluate("names => { Sensors.saved = names.map(n => ({ id: n, name: n })); }", names)
    _with(page, [["KICKR CORE 5D9A", ["trainer", "power"], {"powerV": 200}], ["HRM-Pro Plus", ["hr"], {"hrV": 140}]])
    page.evaluate("window.loops = []; addEventListener('error', e => loops.push(String(e.message)))")
    for width in [1280, 320, 1024, 360, 1280]:
        _fit_at(page, width)
    assert [m for m in page.evaluate("loops") if "ResizeObserver" in m] == []


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_the_hint_of_what_erg_holds_names_readings_and_the_section_it_is_in(page: Page, live_server, lang):
    """(the maintainer, 2026-12-24) It sent the rider to a block "Readings" beside it, which stands in Appearance."""
    _trainer_in_its_menu(page, live_server, lang)
    hint = page.locator("#ergByHint").inner_text()
    # the section as the page heads it where the block stands: moved on, the hint would send the rider astray again
    where = "$('#srcBox').closest('section').querySelector('h2 [data-t]').textContent"
    assert all(name in hint for name in page.evaluate(f"[t('src.title'), {where}]")), hint


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_the_ride_s_row_of_figures_reads_whole_past_an_hour_and_a_thousand_metres(page: Page, live_server, lang):
    # (audit, 2026-12-24) from 1:00:00 on the word for time was cut to a letter at every width, from 1000 m "m climbed"
    # too, and on a small phone on its side "of 32.3 km" at any time
    _trainer_in_its_menu(page, live_server, lang)
    _riding(page)
    cut = {}
    for width, height in ((1280, 800), (1000, 700), (844, 390), (667, 375), (390, 844)):
        page.set_viewport_size({"width": width, "height": height})
        # a phone's row holds a ride under an hour and a thousand metres, no more
        ridden, climbed = (4201, 1512) if width > 700 else (3599, 737)
        cut[f"{width}x{height}"] = page.evaluate(
            """([ridden, climbed]) => {
              raceT = ridden; me.stats.gain = climbed; drawFrame(100); drawFrame(100);
              $('#vDist').textContent = fmt1(25.5); $('#uDist').textContent = t('hud.ofKm', { total: fmt1(32.3) });
              fitPlates();  // as the ride does with the words it writes
              return [...document.querySelectorAll('.tbar .m, .tbar .m span')]
                .filter(e => e.offsetWidth && e.scrollWidth > e.clientWidth + 1).map(e => e.textContent.trim());
            }""",
            [ridden, climbed],
        )
    assert not any(cut.values()), cut


@pytest.mark.django_db(transaction=True)
def test_the_ride_s_time_past_an_hour_stands_in_line_and_clear_of_the_climb(page: Page, live_server):
    # (audit, 2026-12-24) where the row's words stand under their figures the time, its word gone, stood half a line
    # lower than the rest, and on an upright tablet of 768 px it ran into the metres climbed
    _trainer_in_its_menu(page, live_server, "ru")
    _riding(page)
    wrong = {}
    sizes = ((320, 568), (360, 640), (390, 844), (667, 375), (768, 1024), (820, 1180), (1280, 800))
    for width, height in sizes:
        page.set_viewport_size({"width": width, "height": height})
        tops, gap, past = page.evaluate(
            """() => {
              raceT = 5400; me.stats.gain = 1843; drawFrame(100); drawFrame(100);
              const at = [...document.querySelectorAll('.tbar .m b')].filter(e => e.offsetWidth).map(e => {
                const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); });
              return [at.map(r => Math.round(r.top)), at[3].left - at[2].right,
                at[3].right - document.querySelector('.tbar').getBoundingClientRect().right];
            }"""
        )
        if len(set(tops)) > 1 or gap < 2 or past > 0:
            wrong[f"{width}x{height}"] = (tops, round(gap, 1), round(past, 1))
    assert not wrong, wrong
