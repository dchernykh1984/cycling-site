"""Where a ride's readings come from when two or more devices give them (the maintainer, 2026-12-03): in the member's
order -- the first that sends a reading leads, the next takes over when it drops out -- or their average, each reading
chosen apart and kept with the member's settings; each device's own readings shown in the devices list, the readings'
block and, in a ride, on each reading's plate under the reading where two or more give it (2026-12-05)."""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _REACH, _ride_plan, _trainer_in_its_menu

# a device as the page holds one: online, its roles, its readings, each as just sent
_DEVICES = """(list) => {
  globalThis.fake = {};
  for (const [name, roles, values] of list) {
    const d = new BLEDev({ name, id: name }); d.status = 'online';
    roles.forEach(r => d.roles.add(r)); Object.assign(d, values); fake[name] = d; Sensors.devs.push(d);
  }
  globalThis.fresh = () => {
    const now = performance.now(); Object.values(fake).forEach(d => { d.at = { w: now, c: now, h: now, p: now }; });
  };
  fresh(); Sensors.changed();
}"""
TRAINER_AND_METER = [
    ["KICKR CORE", ["trainer", "power", "cadence"], {"powerV": 200, "crankRpm": 88}],
    ["Stages L", ["power", "cadence"], {"powerV": 220, "crankRpm": 90}],
]


def _with(page: Page, devices) -> None:
    page.evaluate(_DEVICES, devices)


@pytest.mark.django_db(transaction=True)
def test_a_power_meter_takes_over_when_the_trainer_drops_out(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _with(page, TRAINER_AND_METER)
    assert page.evaluate("fresh(), Sensors.power()") == 200  # the trainer first, as before
    # the trainer reconnecting: its power was 0 while the pedals went on sending
    assert page.evaluate("fresh(), fake['KICKR CORE'].status = 'reconnecting', Sensors.power()") == 220
    # back, then silent for more than 3 s: the meter again
    page.evaluate("fake['KICKR CORE'].status = 'online'")
    assert page.evaluate("fresh(), fake['KICKR CORE'].at.p -= 3500, Sensors.power()") == 220
    # both silent: 0, and the ride stays one on power rather than turning to the demo
    assert page.evaluate("Object.values(fake).forEach(d => { d.at.p -= 3500; }), Sensors.power()") == 0
    assert page.evaluate("Sensors.mode()") == "power"


@pytest.mark.django_db(transaction=True)
def test_untouched_a_reading_is_taken_as_before_and_set_as_set(page: Page, live_server):
    """(the maintainer, 2026-12-03) the first device connected, the power from a smart trainer first and the cadence
    from the first that turns, until the member sets a reading; then as set."""
    _trainer_in_its_menu(page, live_server)
    _with(
        page,
        [
            ["Stages L", ["power", "cadence"], {"powerV": 220, "crankRpm": 0}],
            ["KICKR CORE", ["trainer", "power", "cadence"], {"powerV": 200, "crankRpm": 88}],
        ],
    )
    # the meter connected first, the trainer's power still leads; the meter's cadence 0, the turning one leads
    assert page.evaluate("fresh(), [Sensors.power(), Sensors.crank()]") == [200, 88]
    assert page.evaluate("settings.sources") is None
    # the cadence set in order: the first in it leads, turning or not -- the devices' own choice: the Nearby table's
    # figures of the same names are checkboxes beside them in Appearance (specs/714-board-fields)
    page.locator("#srcBox").get_by_label("Cadence", exact=True).select_option("mean")
    page.locator("#srcBox").get_by_label("Cadence", exact=True).select_option("order")
    assert page.evaluate("fresh(), Sensors.crank()") == 0
    assert page.evaluate("settings.sources.cadence") == {"mode": "order", "order": []}


@pytest.mark.django_db(transaction=True)
def test_each_reading_is_taken_in_order_or_as_the_average_and_kept(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _with(page, TRAINER_AND_METER)
    block = page.locator("#srcBox")
    expect(block).to_be_visible()
    power = page.locator("#srcBox").get_by_label("Power", exact=True)
    expect(power).to_have_value("order")
    # drawn as the setup page's other dropdowns, the trainer's type one (the maintainer, 2026-12-03)
    look = (
        "s => { const c = getComputedStyle(s);"
        " return [c.borderRadius, c.borderTopWidth, c.paddingLeft, c.backgroundColor,"
        " s.getBoundingClientRect().width]; }"
    )
    assert power.evaluate(look) == page.locator("#trainer").evaluate(look)
    power.select_option("mean")
    assert page.evaluate("fresh(), Sensors.power()") == 210
    assert page.evaluate("fresh(), Sensors.crank()") == 88  # the cadence apart: still in order
    page.locator("#srcBox").get_by_label("Cadence", exact=True).select_option("mean")
    assert page.evaluate("fresh(), Sensors.crank()") == 89
    assert page.evaluate("[settings.sources.power.mode, settings.sources.cadence.mode]") == ["mean", "mean"]
    _trainer_in_its_menu(page, live_server)
    assert page.evaluate("[settings.sources.power.mode, settings.sources.cadence.mode]") == ["mean", "mean"]


@pytest.mark.django_db(transaction=True)
def test_the_member_orders_the_devices_and_the_order_is_kept(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _with(page, TRAINER_AND_METER)
    up = page.get_by_role("button", name="Up: Bluetooth: Stages L").first  # the power's row comes first
    up.scroll_into_view_if_needed()
    wide, high = up.evaluate(_REACH)
    assert wide >= 44 and high >= 44, (wide, high)
    up.click()
    assert page.evaluate("fresh(), Sensors.power()") == 220  # the pedals lead now
    assert page.evaluate("settings.sources.power.order") == ["Stages L", "KICKR CORE"]
    # and the trainer takes over when they fall silent
    assert page.evaluate("fresh(), fake['Stages L'].at.p -= 3500, Sensors.power()") == 200
    expect(page.get_by_role("button", name="Up: Bluetooth: Stages L").first).to_be_disabled()  # first now
    _trainer_in_its_menu(page, live_server)
    _with(page, TRAINER_AND_METER)
    assert page.evaluate("fresh(), Sensors.power()") == 220


@pytest.mark.django_db(transaction=True)
def test_each_device_s_own_readings_are_shown_in_the_readings_block_one_device_s_too(page: Page, live_server):
    # (the maintainer, 2026-12-08) every reading shown all the time, with its way and its order, until its device goes
    _trainer_in_its_menu(page, live_server)
    _with(page, TRAINER_AND_METER[:1])
    expect(page.locator("#srcBox")).to_be_visible()
    expect(page.locator("#srcBox h3")).to_have_text(page.evaluate("t('src.title')"))
    page.evaluate("showReadings()")
    expect(page.locator("#devList .dev-vals").first).to_have_text("200 W \xb7 88 rpm")
    expect(page.locator("#srcList .src-val")).to_have_text(["200 W", "88 rpm"])
    expect(page.locator("#src-power")).to_be_visible()  # in order or the average, kept with one device too
    _with(page, TRAINER_AND_METER[1:])
    page.evaluate("fresh(), showReadings()")
    expect(page.locator("#srcBox")).to_be_visible()
    values = page.locator("#srcList .src-val")
    expect(values).to_have_text(["200 W", "220 W", "88 rpm", "90 rpm"])
    page.evaluate("fake['Stages L'].status = 'reconnecting', showReadings()")
    expect(values).to_have_text(["200 W", "\u2014", "88 rpm", "\u2014"])


@pytest.mark.django_db(transaction=True)
def test_the_pulse_and_its_rr_intervals_come_from_the_strap_that_leads(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _with(
        page,
        [
            ["HRM-Pro", ["hr"], {"hrV": 140, "rrQ": [430]}],
            ["Polar H10", ["hr"], {"hrV": 142, "rrQ": [425]}],
        ],
    )
    assert page.evaluate("fresh(), [Sensors.hr(), Sensors.takeRR()]") == [140, [430]]
    # the first strap off the chest (0): the second leads, the pulse and its beats alike
    assert page.evaluate("fresh(), fake['HRM-Pro'].hrV = 0, [Sensors.hr(), Sensors.takeRR()]") == [142, [425]]
    page.locator("#srcBox").get_by_label("Heart rate", exact=True).select_option("mean")
    assert page.evaluate("fresh(), fake['HRM-Pro'].hrV = 140, Sensors.hr()") == 141


# a sprint: the widest power, four figures, from both
SPRINT = [
    ["KICKR CORE", ["trainer", "power", "cadence"], {"powerV": 1999, "crankRpm": 118}],
    ["Stages L", ["power", "cadence"], {"powerV": 1987, "crankRpm": 120}],
]
HR_STRAPS = [
    ["HRM-Pro:123456", ["hr"], {"hrV": 148}],
    ["Polar H10 8A1B2C3D", ["hr"], {"hrV": 150}],
]
SILENT = "\u2014"  # the dash a device fallen silent shows in its place
# a plate's devices as the ride shows them, [name, value] a row
_ROWS = """sel => [...document.querySelectorAll(sel + ' li')]
    .map(li => [li.querySelector('span').textContent, li.querySelector('b').textContent])"""


def _riding(page: Page, live_server, devices, mode: str = "free", lang: str = "en") -> None:
    _trainer_in_its_menu(page, live_server, lang)
    # the page's fonts in: a plate measured in a stand-in font, then in its own, has moved (under load they come late)
    page.wait_for_function("document.fonts.status === 'loaded'", polling=100)
    _with(page, devices)
    if mode == "plan":
        _ride_plan(page)  # a workout by gears picked, as the plan screen picks one
    page.click(f"#modeSeg [data-mode='{mode}']")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("fresh(), drawFrame(120)")  # the HUD's tenth of a second
    # and the faces its words call for, fetched as they are first laid out: under load one came after a plate was
    # measured, and the plate moved
    page.evaluate("() => { document.body.getBoundingClientRect(); return document.fonts.ready.then(() => true); }")


@pytest.mark.django_db(transaction=True)
def test_each_reading_s_plate_lists_its_devices_in_order_and_a_silent_one_keeps_its_place(page: Page, live_server):
    """(the maintainer, 2026-12-05) each device's own went unseen in a ride, small and grey beside the power, and the
    cadence's with it; a device fallen silent left the line, the others moving up."""
    _riding(page, live_server, TRAINER_AND_METER + HR_STRAPS)
    assert page.evaluate(_ROWS, ".pbox #srcPower") == [["KICKR", "200"], ["Stages", "220"]]
    assert page.evaluate(_ROWS, "#cadBox #srcCadence") == [["KICKR", "88"], ["Stages", "90"]]
    assert page.evaluate(_ROWS, "#hrBox #srcHr") == [["HRM-Pro", "148"], ["Polar", "150"]]
    page.evaluate("fresh(), fake['KICKR CORE'].status = 'reconnecting', drawFrame(120)")
    assert page.evaluate(_ROWS, "#srcPower") == [["KICKR", SILENT], ["Stages", "220"]]
    assert page.evaluate(_ROWS, "#srcCadence") == [["KICKR", SILENT], ["Stages", "90"]]


@pytest.mark.django_db(transaction=True)
def test_a_plate_lists_its_devices_in_the_order_the_member_set(page: Page, live_server):
    """Every other plate test's devices came in the order a ranking gives anyway, the trainer connected first: rows
    taken in the order connected would have passed them (review, 2026-12-05)."""
    _riding(page, live_server, TRAINER_AND_METER)
    page.evaluate("settings.sources = { power: { mode: 'order', order: ['Stages L', 'KICKR CORE'] } }")
    page.evaluate("fresh(), drawFrame(120)")
    assert page.evaluate(_ROWS, "#srcPower") == [["Stages", "220"], ["KICKR", "200"]]
    expect(page.locator("#vPower")).to_have_text("220")  # the pedals lead, as set
    assert page.evaluate(_ROWS, "#srcCadence") == [["KICKR", "88"], ["Stages", "90"]]  # the cadence's left as it was
    # the pedals reconnecting: their row first still, a dash in it, the trainer leading
    page.evaluate("fake['Stages L'].status = 'reconnecting', fresh(), drawFrame(120)")
    assert page.evaluate(_ROWS, "#srcPower") == [["Stages", SILENT], ["KICKR", "200"]]
    expect(page.locator("#vPower")).to_have_text("200")


# the pedals stop turning: no new turn from them while their power goes on, the trainer's cadence 0
_COAST = "fake['KICKR CORE'].crankRpm = 0, fresh(), fake['Stages L'].at.c -= 3500"


@pytest.mark.django_db(transaction=True)
def test_pedals_coasting_read_a_cadence_of_0_not_a_dash(page: Page, live_server):
    """Pedals that stop turning send no new turn while they go on sending their power: their cadence read as fallen
    silent, a dash beside the trainer's 0, in a ride and in the readings' block (review, 2026-12-05)."""
    _riding(page, live_server, TRAINER_AND_METER)
    page.evaluate(f"{_COAST}, drawFrame(120)")
    assert page.evaluate(_ROWS, "#srcCadence") == [["KICKR", "0"], ["Stages", "0"]]
    # their power silent too: they are
    page.evaluate(f"{_COAST}, fake['Stages L'].at.p -= 3500, drawFrame(120)")
    assert page.evaluate(_ROWS, "#srcCadence") == [["KICKR", "0"], ["Stages", SILENT]]
    page.evaluate(f"{_COAST}, showReadings()")
    rpm = page.evaluate("READING_UNIT.cadence()")
    expect(page.locator("#srcList .src-val[data-metric='cadence']")).to_have_text([f"0 {rpm}", f"0 {rpm}"])


@pytest.mark.django_db(transaction=True)
def test_a_cadence_sensor_sending_the_same_turns_reads_0_not_a_dash(page: Page, live_server):
    """A cadence sensor alone, its pedals stopped, goes on sending the same count of turns: no new turn, and its row
    read as fallen silent beside the trainer's 0 (review, 2026-12-05)."""
    _riding(page, live_server, [TRAINER_AND_METER[0], ["Wahoo RPM", ["cadence"], {"crankRpm": 90}]])
    # its measurement, the crank's ten turns at the same second: as a sensor sends it while the crank stands
    page.evaluate(
        "globalThis.same = () => fake['Wahoo RPM'].onCSC(new DataView(new Uint8Array([2, 10, 0, 0, 4]).buffer))"
    )
    page.evaluate(
        "fake['KICKR CORE'].crankRpm = 0, fresh(), fake['Wahoo RPM'].at.c -= 3500, same(), same(), drawFrame(120)"
    )
    assert page.evaluate(_ROWS, "#srcCadence") == [["KICKR", "0"], ["Wahoo", "0"]]
    # nothing comes from it any more: fallen silent -- its last count 3.5 s ago (fresh() leaves the count's time out)
    page.evaluate(
        "fresh(), fake['Wahoo RPM'].at.c -= 3500, fake['Wahoo RPM'].at.k = performance.now() - 3500, drawFrame(120)"
    )
    assert page.evaluate(_ROWS, "#srcCadence") == [["KICKR", "0"], ["Wahoo", SILENT]]


@pytest.mark.django_db(transaction=True)
def test_a_ride_by_speed_shows_the_cadence_its_sensors_read(page: Page, live_server):
    """Riding by a wheel's speed, the cadence's figure showed a dash while its sensors' rows read 0 -- their cranks
    standing, the same turns still sent (review, 2026-12-05); a dash is for a ride with no cadence sensor at all."""
    speed = ["Wahoo SC", ["speed", "cadence"], {"wheelRpm": 300, "crankRpm": 0}]
    _riding(page, live_server, [speed, ["Wahoo RPM", ["cadence"], {"crankRpm": 0}]])
    stand = "fresh(), Object.values(fake).forEach(d => { d.at.c -= 3500; d.at.k = performance.now(); }), drawFrame(120)"
    page.evaluate(stand)
    assert page.evaluate("Sensors.mode()") == "speed"
    assert page.evaluate(_ROWS, "#srcCadence") == [["Wahoo SC", "0"], ["Wahoo RPM", "0"]]
    expect(page.locator("#vCad")).to_have_text("0")


@pytest.mark.django_db(transaction=True)
def test_a_ride_by_speed_with_no_cadence_sensor_shows_a_dash_for_the_cadence(page: Page, live_server):
    """Riding by a wheel's speed with no cadence sensor, the cadence's figure is a dash: a change writing 0 there passed
    every test (review, 2026-12-05)."""
    _riding(page, live_server, [["Wahoo SPEED", ["speed"], {"wheelRpm": 300}]])
    assert page.evaluate("Sensors.mode()") == "speed"
    expect(page.locator("#vCad")).to_have_text(SILENT)


@pytest.mark.django_db(transaction=True)
def test_a_reading_one_device_gives_shows_its_figure_alone(page: Page, live_server):
    _riding(page, live_server, [TRAINER_AND_METER[0], HR_STRAPS[0]])
    for rows in ("#srcPower", "#srcCadence", "#srcHr"):
        expect(page.locator(rows)).to_have_count(1)  # there, and hidden: a missing list is hidden too
        expect(page.locator(rows)).to_be_hidden()
    expect(page.locator("#vHR")).to_have_text("148")


@pytest.mark.django_db(transaction=True)
def test_a_device_is_named_by_as_few_words_as_tell_it_from_the_others(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    # as a plate names them, each a device that gives its reading
    named = """names => { const { ranked, own } = Sensors; Sensors.ranked = () => names.map(name => ({ name }));
        Sensors.own = () => null; const rows = sourcesOf('hr'); Object.assign(Sensors, { ranked, own });
        return rows.map(([name]) => name); }"""
    assert page.evaluate(named, ["Polar H10 8A1B", "Polar Verity Sense", "HRM-Pro:123456"]) == [
        "Polar H10",
        "Polar Verity",
        "HRM-Pro",
    ]
    assert page.evaluate(named, ["HRM-Pro:123456", "HRM-Pro:654321"]) == ["HRM-Pro 123456", "HRM-Pro 654321"]
    assert page.evaluate(named, ["KICKR", "KICKR"]) == ["KICKR", "KICKR"]  # one name for two: as it is
    # two of one model, told apart by their serials alone: the maker and the serial, so that the start a phone's plate
    # shows tells them apart -- whole, both read "Polar H..." there (review, 2026-12-05)
    assert page.evaluate(named, ["Polar H10 8A1B2C3D", "Polar H10 9C2D3E4F"]) == ["Polar 8A1B2C3D", "Polar 9C2D3E4F"]
    assert page.evaluate(named, ["Polar H10 8A1B", "Polar H10 9C2D", "Polar Verity Sense"]) == [
        "Polar 8A1B",
        "Polar 9C2D",
        "Polar Verity",
    ]
    # a name of blanks or a colon alone: named as a device with none, not left empty (review, 2026-12-05)
    unnamed = page.evaluate("t('dev.unnamed')")
    assert page.evaluate(named, [" ", ":", "KICKR"]) == [unnamed, unnamed, "KICKR"]


# where the plates, a workout's target and the average under them stand, [left, top, right, bottom] each, unrounded,
# null for one not shown -- a figure centred in its plate as on a tablet, its digits changing
_BOXES = """() => Object.fromEntries(['.pbox', '#cadBox', '#hrBox', '#target', '#avgLine'].map(s => {
  const e = document.querySelector(s), r = e.getBoundingClientRect();
  return [s, e.getClientRects().length ? [r.left, r.top, r.right, r.bottom] : null];
}))"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("mode", ["free", "plan"])
@pytest.mark.parametrize(
    ("width", "height", "straps", "lang"),
    [(1280, 720, 1, "en"), (852, 393, 2, "en"), (320, 640, 2, "kk"), (744, 1133, 2, "kk")],
)
def test_a_strap_fallen_silent_keeps_its_plate_with_a_dash_and_moves_no_other(
    page: Page, live_server, mode: str, width: int, height: int, straps: int, lang: str
):
    """Shown and hidden with the pulse, the pulse's plate moved the power's and the cadence's at every dropout, and on a
    computer a workout's target from over the plates to beside them and back; on a phone held sideways two straps gone
    quiet together still narrowed it, its width taken once their rows showed dashes; in Kazakh, where the plates share
    the column, the zone's words took two lines and the bare unit one, the plates' row losing 12 px and what stands
    under it moving up (review, 2026-12-05)."""
    page.set_viewport_size({"width": width, "height": height})
    worn = HR_STRAPS[:straps]
    _riding(page, live_server, [TRAINER_AND_METER[0], *worn], mode, lang)
    page.evaluate(
        "names => { globalThis.worn = names; globalThis.pulses = names.map(n => fake[n].hrV); }", [s[0] for s in worn]
    )
    before = page.evaluate(_BOXES)
    for silent in ("fake[n].hrV = 0", "fake[n].at.h -= 6000"):  # off the chest; gone quiet
        page.evaluate(f"fresh(), worn.forEach(n => {{ {silent}; }}), drawFrame(120)")
        expect(page.locator("#hrBox")).to_be_visible()
        expect(page.locator("#vHR")).to_have_text(SILENT)
        expect(page.locator("#uHR")).to_have_text(page.evaluate("t('u.bpm')"))
        assert page.evaluate(_BOXES) == before
        page.evaluate("worn.forEach((n, i) => { fake[n].hrV = pulses[i]; }), fresh(), drawFrame(120)")
        expect(page.locator("#vHR")).to_have_text("148")
    # the straps let go of: no plate for the pulse
    page.evaluate("worn.forEach(n => Sensors.devs.splice(Sensors.devs.indexOf(fake[n]), 1)), Sensors.changed()")
    page.evaluate("fresh(), drawFrame(120)")
    expect(page.locator("#hrBox")).to_be_hidden()


# where the plates stand, unrounded -- half a pixel moved is moved -- null for one not shown
_PLATES_AT = """() => [...document.querySelectorAll('.reads > .panel')].map(p => {
  const r = p.getBoundingClientRect();
  return p.getClientRects().length ? [r.left, r.top, r.right] : null;
})"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("width", "height"), [(852, 393), (1280, 720)])
def test_a_value_changing_its_figures_moves_no_plate(page: Page, live_server, width: int, height: int):
    """A device's own value going from two figures to three, to one or to a dash moves no plate: when a computer's
    plates were as wide as they showed, it moved the plates beside its own (review, 2026-12-05)."""
    page.set_viewport_size({"width": width, "height": height})
    _riding(page, live_server, TRAINER_AND_METER + HR_STRAPS)
    page.evaluate("fake['KICKR CORE'].powerV = 99, fake['Stages L'].crankRpm = 90, fresh(), drawFrame(120)")
    before = page.evaluate(_PLATES_AT)
    for change in (
        "fake['KICKR CORE'].powerV = 100",  # the power's figure and the trainer's row: two figures to three
        "fake['Stages L'].crankRpm = 105",  # the pedals' cadence: two figures to three
        "fake['Stages L'].crankRpm = 9",  # to one
        "fake['Stages L'].status = 'reconnecting'",  # to a dash
    ):
        page.evaluate(f"{change}, fresh(), drawFrame(120)")
        assert page.evaluate(_PLATES_AT) == before, change


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("mode", ["free", "plan"])
@pytest.mark.parametrize("lang", ["en", "kk"])
@pytest.mark.parametrize(("width", "height"), [(1280, 720), (320, 640), (744, 1133)])
def test_the_pulse_coming_and_changing_its_figures_moves_no_plate(
    page: Page, live_server, mode: str, lang: str, width: int, height: int
):
    """A strap silent at the start and then sending, a pulse past 100 and another zone's words move no plate, nor a
    workout's target: when a computer's plates were as wide as they showed, they did; in Kazakh, on a narrow plate, the
    zone's words take two lines the bare unit has not (review, 2026-12-05)."""
    page.set_viewport_size({"width": width, "height": height})
    _riding(page, live_server, [TRAINER_AND_METER[0], ["HRM-Pro:123456", ["hr"], {"hrV": 0}]], mode, lang)
    before = page.evaluate(_BOXES)
    for pulse in (95, 148, 99, 105, 160, 188, 0, 120):  # its first, zones 1 to 5, gone quiet, back
        page.evaluate(f"fake['HRM-Pro:123456'].hrV = {pulse}, fresh(), drawFrame(120)")
        assert page.evaluate(_BOXES) == before, pulse


# the power's figure as drawn -- its digits, after any scale -- inside its plate, and the scale it is drawn at
_FIGURE_DRAWN = """() => {
  const b = document.querySelector('#vPower'), digits = document.createRange(); digits.selectNodeContents(b);
  const r = digits.getBoundingClientRect(), p = document.querySelector('.pbox').getBoundingClientRect();
  return [r.left >= p.left && r.right <= p.right, b.style.transform];
}"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("mode", ["free", "plan"])
def test_a_sprint_past_999_w_moves_no_plate_on_a_computer(page: Page, live_server, mode: str):
    """On a computer a sprint's 1200 or 2400 W is drawn whole, as large as 243, inside its plate, and moves no plate
    nor a workout's target (the maintainer, 2026-12-05: "almost any good amateur gives 1200 W")."""
    page.set_viewport_size({"width": 1280, "height": 720})
    _riding(page, live_server, [["Assioma Duo", ["power", "cadence"], {"powerV": 999, "crankRpm": 90}]], mode, "kk")
    before = page.evaluate(_BOXES)
    for watts in (1000, 1999, 2400, 250):
        page.evaluate(f"fake['Assioma Duo'].powerV = {watts}, fresh(), drawFrame(120)")
        assert page.evaluate(_BOXES) == before, watts
        assert page.evaluate(_FIGURE_DRAWN) == [True, ""], watts


@pytest.mark.django_db(transaction=True)
def test_a_new_ride_keeps_none_of_the_last_ride_s_plates(page: Page, live_server):
    """A second ride showed the first's plates -- their kept sizes, its figures, its strap's plate -- until its HUD's
    first tenth of a second, then snapped to its own (review, 2026-12-05): a ride's HUD is drawn on its first frame."""
    page.set_viewport_size({"width": 1280, "height": 720})
    _riding(page, live_server, TRAINER_AND_METER + HR_STRAPS[:1])
    page.evaluate("fresh(), drawFrame(120)")
    # back in the menu, the strap let go of: the next ride has no pulse's plate
    page.evaluate(
        "startMenu(), Sensors.devs.splice(Sensors.devs.indexOf(fake['HRM-Pro:123456']), 1), Sensors.changed()"
    )
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("fresh(), drawFrame(16)")  # its first frame
    first = page.evaluate(_BOXES)
    assert first["#hrBox"] is None
    page.evaluate("fresh(), drawFrame(120)")  # its HUD's next tick
    assert page.evaluate(_BOXES) == first


# a plate sharing a row, its figure 120 px wide in a room of 120 px, then 150: [as drawn, as drawn wider]
_FIGURE_IN_ITS_ROOM = """() => {
  const row = document.createElement('div'); row.style.cssText = 'display:flex;width:300px';
  row.innerHTML = '<div class="panel" style="flex:1 1 0"><div style="width:120px"><b style="display:block;width:120px">'
    + '</b></div></div>';
  document.body.append(row);
  const b = row.querySelector('b'); fitFigure(b); const whole = b.style.transform;
  b.style.width = '150px'; fitFigure(b); const smaller = b.style.transform;
  row.remove(); return [whole, smaller];
}"""


@pytest.mark.django_db(transaction=True)
def test_a_figure_as_wide_as_its_room_is_drawn_whole(page: Page, live_server):
    """A figure filling its room exactly was drawn a hundredth smaller -- every figure on a phone held sideways and in a
    short window (review, 2026-12-05); one wider is drawn smaller to fit."""
    _trainer_in_its_menu(page, live_server)
    whole, smaller = page.evaluate(_FIGURE_IN_ITS_ROOM)
    assert whole == ""
    assert smaller.startswith("scale(0.8"), smaller


@pytest.mark.django_db(transaction=True)
def test_a_name_cut_short_stays_as_it_is_as_its_value_changes(page: Page, live_server):
    """Where the plates share the column, a name too long for its row was cut anew each time its value changed its
    figures: "Wahoo KICKR" at 99 W, "Wahoo KI..." at 999 W (review, 2026-12-05)."""
    page.set_viewport_size({"width": 360, "height": 740})
    wahoos = [
        ["Wahoo KICKR", ["trainer", "power", "cadence"], {"powerV": 99, "crankRpm": 88}],
        ["Wahoo POWRLINK", ["power", "cadence"], {"powerV": 99, "crankRpm": 90}],
    ]
    _riding(page, live_server, wahoos + HR_STRAPS[:1])  # three plates: the power's a third of the column
    name = "() => document.querySelector('#srcPower li span').getBoundingClientRect().width"
    before = page.evaluate(name)
    for watts in (999, 1999, 9):
        page.evaluate(f"fake['Wahoo KICKR'].powerV = {watts}, fresh(), drawFrame(120)")
        assert page.evaluate(name) == before, watts


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("width", "height"), [(393, 852), (1280, 720)])
def test_the_pulse_s_figure_stands_level_with_the_cadence_s_where_its_zone_fits_one_line(
    page: Page, live_server, width: int, height: int
):
    """In Kazakh the pulse's unit kept two lines on every screen, its zone's words on one where the plate is wide: the
    pulse's figure stood 6 px above the cadence's, an empty line under it (review, 2026-12-05)."""
    page.set_viewport_size({"width": width, "height": height})
    _riding(page, live_server, TRAINER_AND_METER + HR_STRAPS, "free", "kk")  # two rows on each plate
    tops = page.evaluate("['#vCad', '#vHR'].map(s => document.querySelector(s).getBoundingClientRect().top)")
    assert tops[0] == tops[1], tops


# what of the reading plates spills, is cut or lies over another thing on screen, and how many plates were measured
_PLATES_FIT = """() => {
  const box = el => el.getBoundingClientRect();
  const inside = (a, b) => a.left >= b.left - 0.5 && a.right <= b.right + 0.5
    && a.top >= b.top - 0.5 && a.bottom <= b.bottom + 0.5;
  const meet = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
  // a fixed box -- the steps' list -- has no offsetParent however it shows
  const shown = el => el && el.getClientRects().length > 0;
  const plates = [...document.querySelectorAll('.reads > .panel')].filter(shown);
  const others = ['#planList', '.mapcard', '#target'].map(s => document.querySelector(s)).filter(shown);
  const out = [];
  plates.forEach(p => {
    const r = box(p), name = p.id || p.className;
    if (r.left < 0 || r.right > innerWidth) out.push([name, 'off the screen']);
    // what is drawn: a sign not shown -- the lock's with its key (js/keys.js) where no power is held -- has no box
    p.querySelectorAll('.rv b, .rv span, .srcs span, .srcs b').forEach(e => {
      if (shown(e) && !inside(box(e), r)) out.push([name, e.textContent, 'spills']);
    });
    // a figure's digits as drawn, past any scale, side to side (review, 2026-12-05); a font's lines stand taller than
    // its figures, so not up and down
    p.querySelectorAll('.rv b').forEach(e => {
      const digits = document.createRange(); digits.selectNodeContents(e);
      const d = digits.getBoundingClientRect();
      if (d.left < r.left - 0.5 || d.right > r.right + 0.5) out.push([name, e.textContent, 'digits spill']);
    });
    others.forEach(o => { if (meet(r, box(o))) out.push([name, o.id || o.className, 'overlaps']); });
    plates.forEach(q => { if (q !== p && meet(r, box(q))) out.push([name, q.id || q.className, 'overlaps']); });
  });
  // a name's words against its box, unrounded: a fifth of a pixel over draws the ellipsis
  document.querySelectorAll('.srcs span').forEach(s => {
    if (!shown(s)) return;
    const words = document.createRange(); words.selectNodeContents(s);
    const over = words.getBoundingClientRect().width - s.getBoundingClientRect().width;
    if (over > 0.01) out.push([s.textContent, 'cut short']);
  });
  // and room to spare beside it, 4 px: Linux draws a name wider than a Mac does -- "HRM-Pro" with 2.75 px to spare at
  // 820 px was cut there (CI, review 2026-12-05)
  document.querySelectorAll('.srcs li').forEach(li => {
    if (!shown(li)) return;
    const s = li.querySelector('span'), words = document.createRange(); words.selectNodeContents(s);
    const spare = li.getBoundingClientRect().width - words.getBoundingClientRect().width
      - li.querySelector('b').getBoundingClientRect().width - parseFloat(getComputedStyle(li).columnGap);
    if (spare < 4) out.push([s.textContent, 'no room to spare']);
  });
  return { plates: plates.length, out };
}"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("mode", ["free", "plan"])
@pytest.mark.parametrize(
    ("width", "height"),
    [
        *[
            (1280, 720),
            (1200, 800),
            (1101, 800),
            (1024, 768),
            (820, 1180),
            (768, 1024),
            (744, 1133),
            (690, 829),
            (641, 900),
        ],
        *[(393, 852), (320, 640), (296, 700), (852, 393), (740, 360), (667, 375)],
    ],
)
def test_the_reading_plates_fit_beside_the_plan_and_the_map(page: Page, live_server, mode, width, height):
    """Three plates side by side ran under a workout's list and into the map on a tablet, and on a phone the cadence's
    unit into the pulse's plate (2026-12-05); a sprint's four figures past the power's plate on the narrowest phones,
    and up to 1150 px -- an iPad held sideways -- the plates under a workout's list, the power's first figure hidden
    there (review, 2026-12-05). In Kazakh, the longest words."""
    page.set_viewport_size({"width": width, "height": height})
    _riding(page, live_server, SPRINT + HR_STRAPS, mode, "kk")
    assert page.evaluate(_PLATES_FIT) == {"plates": 3, "out": []}


# the sprint on a trainer that holds a power: the power's plate is its lock, the sign beside the figures (js/lock.js)
SPRINT_HELD = [
    [
        "KICKR CORE",
        ["trainer", "power", "cadence"],
        {"powerV": 1999, "crankRpm": 118, "ctrl": True, "ergRange": [0, 2000]},
    ],
    SPRINT[1],
]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("mode", ["free", "plan"])
@pytest.mark.parametrize(("width", "height"), [(1280, 720), (820, 1180), (393, 852), (296, 700), (667, 375)])
def test_the_reading_plates_fit_beside_the_lock_too(page: Page, live_server, mode, width, height):
    """With a trainer that holds a power the power's plate grew for the lock's sign and cut the pulse's devices' names
    by up to 14 px, a fit no test saw: their trainer held none (review, 2026-12-17). The figures beside the sign."""
    page.set_viewport_size({"width": width, "height": height})
    _riding(page, live_server, SPRINT_HELD + HR_STRAPS, mode, "kk")
    page.evaluate("drawFrame(120)")  # the figures fitted beside the sign
    assert page.evaluate(_PLATES_FIT) == {"plates": 3, "out": []}
    beside = page.evaluate(
        """() => { const p = $('.pbox'), sign = $('.pbox .lki').getBoundingClientRect();
            const digits = document.createRange(); digits.selectNodeContents($('#vPower'));
            const lockable = p.classList.contains('lockable');
            return [lockable, !lockable || digits.getBoundingClientRect().right <= sign.left + 0.5]; }"""
    )
    assert beside[1] and (beside[0] or mode == "plan"), beside  # the plan here is ridden by its gears: no power held


# a route's best time in My records and the average power under it: [time, average] as drawn, each its box
_BEST_TIME = """() => {
  const rv = document.querySelector('#recRoutes .rv'), range = document.createRange();
  range.selectNodeContents(rv.firstChild);
  const box = r => ({ top: r.top, bottom: r.bottom, right: r.right });
  return [box(range.getBoundingClientRect()), box(rv.querySelector('small').getBoundingClientRect())];
}"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [393, 1280])
def test_a_route_s_best_time_keeps_its_average_power_under_it(page: Page, live_server, width: int):
    """The plates' rules for a reading's figure took the records' best times too, which are .rv as well: the average ran
    on in the time's line on a computer and stood centred under it on a phone (review, 2026-12-05)."""
    page.set_viewport_size({"width": width, "height": 800})
    _trainer_in_its_menu(page, live_server)
    page.evaluate("Records.data.routes[ROUTES[0].id] = { time: 3725, date: Date.now(), attempts: 2, avgPower: 221 }")
    page.click("#btnRecords")
    time, average = page.evaluate(_BEST_TIME)
    assert average["top"] >= time["bottom"] - 0.5, (time, average)  # under the time
    assert abs(average["right"] - time["right"]) <= 1, (time, average)  # both to the right


@pytest.mark.django_db(transaction=True)
def test_a_reading_is_shown_now_or_as_its_mean_over_the_seconds_chosen_and_the_choice_is_kept(page: Page, live_server):
    """(the maintainer, 2026-12-08) each reading's figures now, or their mean over the last 3, 10 or 30 s: a dropdown
    of each reading's in "Readings", the plate showing it, its devices' own figures under it alike."""
    _riding(page, live_server, TRAINER_AND_METER)
    # chosen in the menu: the mean over 10 s for the power, the cadence left as it is now
    page.click("#btnPause")
    page.click("#btnQuit")
    shown = page.locator("#src-power-shown")
    # named by the words it shows first, then by its reading's
    expect(shown).to_have_accessible_name(page.evaluate("t('src.shown') + ': ' + t('role.power')"))
    shown.select_option("10")
    assert page.evaluate("settings.avg") == {"power": 10}
    assert page.evaluate("JSON.parse(localStorage.getItem('virtual-ride:settings')).avg") == {"power": 10}  # kept
    # the figures of the last ten seconds: 100 W for five, 300 W for five -- 200 shown, the cadence as it is
    seen = page.evaluate(
        """() => { const t0 = performance.now() + 60000; Shown.past.clear();
            Shown.of('power', 'power', 100, t0); Shown.of('power', 'power', 300, t0 + 5000);
            const now = Math.round(Shown.of('power', 'power', 300, t0 + 10000));
            return [now, Shown.of('cadence', 'cadence', 90, t0 + 10000),
                    Math.round(Shown.of('power', 'power', 300, t0 + 41000))]; }"""
    )
    assert seen == [200, 90, 300], seen  # and once the old figures are past the ten seconds, the figure as it is
    # a device silent for 20 s between 300 W and 100 W: the mean over 30 s of the time it sent, not 300 W standing
    # for the silence (review, 2026-12-08)
    gap = page.evaluate(
        """() => { settings.avg = { power: 30 }; const t0 = performance.now() + 120000; Shown.past.clear();
            Shown.of('power', 'k', 300, t0); Shown.of('power', 'k', null, t0 + 5000);
            Shown.of('power', 'k', 100, t0 + 25000); return Math.round(Shown.of('power', 'k', 100, t0 + 26000)); }"""
    )
    assert gap == 267, gap


@pytest.mark.django_db(transaction=True)
def test_a_mean_chosen_is_in_force_only_while_a_device_giving_its_reading_is_listed(page: Page, live_server):
    """(review, 2026-12-08) a mean chosen with a power meter went on averaging the demo's power once the meter was
    gone, where "Readings" no longer showed the choice: kept for the device's return, not in force without it."""
    _trainer_in_its_menu(page, live_server, "en")
    page.evaluate("settings.avg = { power: 10 }")
    # 100 W for five seconds, then 300 W for five: the figure as it is, the mean of the ten seconds, as it is again
    seen = """() => { const t0 = performance.now() + 60000; Shown.past.clear();
        Shown.of('power', 'power', 100, t0); Shown.of('power', 'power', 300, t0 + 5000);
        return Math.round(Shown.of('power', 'power', 300, t0 + 10000)); }"""
    expect(page.locator("#srcBox")).to_be_hidden()
    assert page.evaluate(seen) == 300
    _with(page, TRAINER_AND_METER[:1])
    expect(page.locator("#src-power-shown")).to_have_value("10")
    assert page.evaluate(seen) == 200
    page.evaluate("Sensors.devs.length = 0, Sensors.changed()")
    expect(page.locator("#srcBox")).to_be_hidden()
    assert page.evaluate(seen) == 300
    assert page.evaluate("settings.avg") == {"power": 10}  # kept for the device's return


@pytest.mark.django_db(transaction=True)
def test_a_device_removed_and_added_again_shows_its_own_mean_afresh(page: Page, live_server):
    # (review, 2026-12-08) removed and added again within 30 s, a device's own figure showed its last before for all
    # the time it was gone, then crept to the new one over the 30 s
    _trainer_in_its_menu(page, live_server, "en")
    _with(page, TRAINER_AND_METER[:1])
    seen = page.evaluate(
        """() => { settings.avg = { power: 30 }; const t0 = performance.now() + 60000, k = 'power|KICKR CORE';
            const kickr = fake['KICKR CORE']; Shown.past.clear(); Shown.of('power', k, 300, t0);
            Sensors.remove(kickr); Sensors.devs.push(kickr); Sensors.changed();
            Shown.of('power', k, 100, t0 + 20000); return Math.round(Shown.of('power', k, 100, t0 + 21000)); }"""
    )
    assert seen == 100, seen  # what it sent since it came back, not 300 W standing for the 20 s it was gone


@pytest.mark.django_db(transaction=True)
def test_the_readings_rows_fit_a_phone_in_kazakh(page: Page, live_server):
    # the cadence's unit in Kazakh ran its rows 24 px past their block at 390 px: a long device name gives way instead
    page.set_viewport_size({"width": 390, "height": 844})
    _trainer_in_its_menu(page, live_server, lang="kk")
    _with(page, TRAINER_AND_METER)
    page.evaluate("showReadings()")
    over = page.evaluate(
        """() => { const box = document.querySelector('#srcBox').getBoundingClientRect();
            return [...document.querySelectorAll('#srcList li')]
                .map(li => Math.round(li.getBoundingClientRect().right - box.right)).filter(d => d > 0); }"""
    )
    assert over == [], over


@pytest.mark.django_db(transaction=True)
def test_a_ride_s_power_plate_shows_the_mean_chosen_not_the_figure_of_the_moment(page: Page, live_server):
    # (review, 2026-12-08) the mean was tested on its helper alone: the plate itself shows it
    _riding(page, live_server, TRAINER_AND_METER[:1])
    page.evaluate("() => { settings.avg = { power: 10 }; Shown.past.clear(); fake['KICKR CORE'].powerV = 100; }")
    page.evaluate("fresh(), drawFrame(120)")
    page.wait_for_timeout(1000)
    page.evaluate("fake['KICKR CORE'].powerV = 300, fresh(), drawFrame(120)")
    page.wait_for_timeout(300)
    page.evaluate("fresh(), drawFrame(120)")
    shown = int(page.locator("#vPower").inner_text())
    assert 100 < shown < 300, shown  # a second at 100 W, a third of one at 300 W: between, not 300


# A power meter as a browser gives one: its power service with the measurement and the control point, which answers a
# zero asked for (0x0C) as `answer` says -- the bytes after 0x20, 0x0C -- or not at all (None), after meterWait ms (30);
# named meterName (Stages 30183)
_METER = """async (answer) => {
  const written = [], heard = [];
  const point = {
    addEventListener(name, fn) { heard.push(fn); },
    removeEventListener(name, fn) { heard.splice(heard.indexOf(fn), 1); },
    async startNotifications() {},
    async writeValueWithResponse(data) {
      written.push(Array.from(data));
      if (answer) setTimeout(() => {
        const value = new DataView(new Uint8Array([0x20, 0x0C, ...answer]).buffer);
        heard.slice().forEach(fn => fn({ target: { value } }));
      }, globalThis.meterWait || 30);
    } };
  const measure = { addEventListener() {}, async startNotifications() {} };
  const chars = { [0x2A66]: point, [0x2A63]: measure };
  const power = { async getCharacteristic(uuid) {
    const found = chars[parseInt(uuid, 16)]; if (found) return found; throw new Error('none'); } };
  const server = { async getPrimaryService(uuid) {
    if (parseInt(uuid, 16) === 0x1818) return power; throw new Error('none'); } };
  const gatt = { async connect() { return server; } };
  const name = globalThis.meterName || 'Stages 30183';
  const meter = new BLEDev({ name, id: name, addEventListener() {}, gatt });
  Sensors.devs.push(meter);
  await meter.connect();
  globalThis.meter = meter; globalThis.meterWritten = written; globalThis.meterHeard = heard;
}"""
_NAME = "Stages 30183"


def _said(page: Page, key: str, **values) -> str:
    """A text of the page's, its values put in (js/i18n.js t)."""
    return page.evaluate("([key, values]) => t(key, values)", [key, values])


def _card_line(page: Page, key: str, **values) -> re.Pattern:
    """A meter card's line of its last calibration, its time any 24-hour clock's."""
    words = _said(page, key, time="@@", **values)
    return re.compile("^" + re.escape(words).replace("@@", r"\d{2}:\d{2}") + "$")


def _calibrate_button(page: Page):
    return page.locator("#devList li", has_text=_NAME).get_by_role("button", name=page.evaluate("t('dev.zero')"))


@pytest.mark.django_db(transaction=True)
def test_a_power_meter_is_calibrated_in_a_window_of_its_own_which_says_how_it_went(page: Page, live_server):
    """(the maintainer, 2026-12-13) as a bike computer's Calibrate: a press, the cranks set upright, and the meter's own
    answer -- (2026-12-16) in a window of its own, the devices' hint under the list being out of sight, and on the
    meter's card after: when, and its zero offset."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_METER, [1, 0x63, 0x03])  # done, offset 867
    row = page.locator("#devList li", has_text=_NAME)
    expect(row.get_by_role("button", name=page.evaluate("t('dev.disconnect')"))).to_be_visible()
    window = page.locator("#zeroM")
    expect(window).to_be_hidden()  # not ticked to be offered: nothing opens by itself
    _calibrate_button(page).click()
    expect(window).to_be_visible()
    expect(page.locator("#zeroTitle")).to_have_text(_said(page, "zero.title", name=_NAME))
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, "zero.ready"))
    start = page.locator("#btnZeroGo")
    expect(start).to_have_text(_said(page, "zero.start"))
    expect(start).to_be_focused()
    assert page.evaluate("meterWritten") == []  # nothing asked of the meter until Start
    start.click()
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, "zero.doneAt", name=_NAME, v=867))
    expect(page.locator("#zeroWhat")).not_to_have_class(re.compile(r"\bwarn\b"))
    expect(start).to_have_text(_said(page, "zero.again"))
    assert page.evaluate("meterWritten") == [[0x0C]]
    assert page.evaluate("meterHeard.length") == 0  # it listens for the answer no longer
    expect(row.locator(".zero-said")).to_have_text(_card_line(page, "zero.cardDoneAt", v=867))
    page.locator("#btnZeroClose").click()
    expect(window).to_be_hidden()
    expect(_calibrate_button(page)).to_be_focused()  # back where the member was, the list drawn anew meanwhile


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("answer", "words"), [([2], "zero.unknown"), ([4], "zero.failed")])
def test_a_calibration_that_did_not_go_says_why_in_a_warning(page: Page, live_server, answer, words):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_METER, answer)
    _calibrate_button(page).click()
    page.locator("#btnZeroGo").click()
    said = page.locator("#zeroWhat")
    expect(said).to_have_text(_said(page, words, name=_NAME))
    expect(said).to_have_class(re.compile(r"\bwarn\b"))
    line = page.locator("#devList li", has_text=_NAME).locator(".zero-said")
    expect(line).to_have_text(_card_line(page, "zero.cardFailed"))
    expect(line).to_have_class(re.compile(r"\bwarn\b"))


@pytest.mark.django_db(transaction=True)
def test_a_meter_that_never_answers_a_calibration_is_not_waited_for_for_ever(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_METER, None)
    assert page.evaluate("meter.setZero(200)") == {"why": "silent"}
    assert page.evaluate("meterHeard.length") == 0


@pytest.mark.django_db(transaction=True)
def test_the_calibration_window_is_worked_from_the_keyboard_and_its_news_is_read_out(page: Page, live_server):
    """Calibrate pressed from the keyboard: the window takes the focus, Enter starts, how it went is read out (its words
    polite to a screen reader), Escape closes it, and the focus is back on the button that opened it (review,
    2026-12-13: the list drawn anew, the focus fell to the page)."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_METER, [1, 0x63, 0x03])
    _calibrate_button(page).focus()
    page.keyboard.press("Enter")
    expect(page.locator("#btnZeroGo")).to_be_focused()
    expect(page.locator("#zeroWhat")).to_have_attribute("aria-live", "polite")
    # its words are its description, heard as the focus comes in (review, 2026-12-16)
    expect(page.get_by_role("dialog", name=_said(page, "zero.title", name=_NAME))).to_have_attribute(
        "aria-describedby", "zeroWhat"
    )
    # Tab goes round the window's own buttons, never on to the page under it
    page.keyboard.press("Tab")
    expect(page.locator("#btnZeroClose")).to_be_focused()
    page.keyboard.press("Tab")
    expect(page.locator("#btnZeroGo")).to_be_focused()
    page.keyboard.press("Shift+Tab")
    expect(page.locator("#btnZeroClose")).to_be_focused()
    page.keyboard.press("Shift+Tab")
    page.evaluate("globalThis.meterWait = 600")
    page.keyboard.press("Enter")
    # Start dead while the meter measures: the focus on Close, not dropped to the page (review, 2026-12-16)
    expect(page.locator("#btnZeroClose")).to_be_focused()
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, "zero.doneAt", name=_NAME, v=867))
    expect(page.locator("#btnZeroGo")).to_be_focused()  # Calibrate again, under the finger
    expect(page.locator("#btnZeroGo")).to_have_text(_said(page, "zero.again"))
    page.keyboard.press("Escape")
    expect(page.locator("#zeroM")).to_be_hidden()
    expect(_calibrate_button(page)).to_be_focused()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("answer", [[1], [1, 0xFF, 0xFF], [1, 0, 0]])  # a 0, as Stages sends it over Bluetooth
def test_a_meter_that_names_no_offset_is_calibrated_without_a_number(page: Page, live_server, answer):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_METER, answer)
    _calibrate_button(page).click()
    page.locator("#btnZeroGo").click()
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, "zero.done", name=_NAME))
    expect(page.locator("#devList li", has_text=_NAME).locator(".zero-said")).to_have_text(
        _card_line(page, "zero.cardDone")
    )


@pytest.mark.django_db(transaction=True)
def test_a_calibration_ends_with_its_meter_s_link_and_says_so_not_that_it_was_silent(page: Page, live_server):
    """A meter that dropped, or was disconnected, mid-way was waited for half a minute, its button dead, and then
    warned of as silent (review, 2026-12-13): the window says the link dropped, at once."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_METER, None)
    _calibrate_button(page).click()
    page.locator("#btnZeroGo").click()
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, "zero.doing", name=_NAME))
    page.evaluate("meter.manual = true, meter.onDisc()")  # the link gone, as the browser tells it
    page.wait_for_function("!meter.zeroing", polling=50, timeout=3000)
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, "zero.gone", name=_NAME))
    expect(page.locator("#btnZeroGo")).to_be_disabled()
    assert page.evaluate("meterHeard.length") == 0


@pytest.mark.django_db(transaction=True)
def test_a_trainer_and_a_sensor_without_a_control_point_have_no_calibration(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _with(page, TRAINER_AND_METER)
    expect(page.locator("#devList li.dev").first).to_be_visible()
    assert page.locator("#devList").get_by_role("button", name=page.evaluate("t('dev.zero')")).count() == 0
    assert page.locator("#devList .zero-ask").count() == 0


@pytest.mark.django_db(transaction=True)
def test_a_meter_ticked_so_offers_its_calibration_each_time_it_connects_but_not_as_it_wakes(page: Page, live_server):
    """(the maintainer, 2026-12-16) a box on the meter's card, kept with the member's settings: each connection opens
    the window by itself -- the member's or the page's --, not the meter's waking from sleep, which comes each time its
    cranks stop a while."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_METER, [1, 0x63, 0x03])
    ask = page.locator("#devList li", has_text=_NAME).get_by_role("checkbox", name=_said(page, "zero.ask"))
    expect(ask).not_to_be_checked()
    ask.check()
    assert page.evaluate("settings.zeroOnConnect") == [_NAME]
    assert page.evaluate("JSON.parse(localStorage.getItem('virtual-ride:settings')).zeroOnConnect") == [_NAME]
    # disconnected, and connected again: the window opens
    page.evaluate("Sensors.remove(meter)")
    page.evaluate(_METER, [1, 0x63, 0x03])
    expect(page.locator("#zeroM")).to_be_visible()
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, "zero.ready"))
    page.locator("#btnZeroClose").click()
    # its link dropped and back, as a meter asleep wakes (the page's own reconnecting, BLEDev.onDisc): no window
    page.evaluate("meter.onDisc()")
    page.wait_for_function("meter.status === 'online' && !meter.reconnecting", polling=100, timeout=10000)
    expect(page.locator("#zeroM")).to_be_hidden()
    expect(
        page.locator("#devList li", has_text=_NAME).get_by_role("checkbox", name=_said(page, "zero.ask"))
    ).to_be_checked()


@pytest.mark.django_db(transaction=True)
def test_a_sleeping_meter_s_card_keeps_its_calibration_line_and_box(page: Page, live_server):
    """A meter sleeps when its cranks stop a while: its card lost the line and the box, and all under them moved up
    (review, 2026-12-16). Calibrate alone goes, the meter not answering."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_METER, [1, 0x63, 0x03])
    _calibrate_button(page).click()
    page.locator("#btnZeroGo").click()
    page.locator("#btnZeroClose").click()
    row = page.locator("#devList li", has_text=_NAME)
    expect(row.locator(".zero-said")).to_have_text(_card_line(page, "zero.cardDoneAt", v=867))
    page.evaluate("meter.zero = null, meter.status = 'reconnecting', Sensors.changed()")  # asleep, as onDisc leaves it
    expect(row.locator(".zero-said")).to_have_text(_card_line(page, "zero.cardDoneAt", v=867))
    expect(row.get_by_role("checkbox", name=_said(page, "zero.ask"))).to_be_visible()
    expect(_calibrate_button(page)).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_the_account_s_copy_ticks_the_box_and_offers_a_meter_that_connected_before_it(page: Page, live_server):
    """Ticked in the desktop app, a meter that connected on the web before the account's copy came was not offered, and
    its box read unticked (review, 2026-12-16). A box ticked by the member here offers nothing this connection."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_METER, [1, 0x63, 0x03])
    ask = page.locator("#devList li", has_text=_NAME).get_by_role("checkbox", name=_said(page, "zero.ask"))
    expect(ask).not_to_be_checked()
    page.evaluate(f"replaceSettings({{ ...settings, zeroOnConnect: ['{_NAME}'] }}, {{}})")  # the account's copy
    expect(ask).to_be_checked()
    expect(page.locator("#zeroM")).to_be_visible()
    page.locator("#btnZeroClose").click()
    page.evaluate("replaceSettings({ ...settings }, {})")  # once is enough
    expect(page.locator("#zeroM")).to_be_hidden()
    # a meter ticked by hand: no window as it is ticked, nor when the account's copy comes back with it
    page.evaluate("Sensors.remove(meter), settings.zeroOnConnect = []")
    page.evaluate(_METER, [1, 0x63, 0x03])
    ask.check()
    page.evaluate("replaceSettings({ ...settings }, {})")
    expect(page.locator("#zeroM")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_a_ticked_meter_that_connects_on_a_ride_s_results_gets_its_window_over_them(page: Page, live_server):
    """The rider stopped, the ride over: the window opens there, over the results -- it was offered nowhere (review,
    2026-12-16)."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(f"settings.zeroOnConnect = ['{_NAME}'], phase = 'done', $('#resM').classList.remove('hidden')")
    page.evaluate(_METER, [1, 0x63, 0x03])
    expect(page.locator("#zeroM")).to_be_visible()
    page.locator("#btnZeroGo").click()  # over the results, not under them
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, "zero.doneAt", name=_NAME, v=867))


@pytest.mark.django_db(transaction=True)
def test_a_window_that_opened_by_itself_gives_the_focus_back_where_it_was(page: Page, live_server):
    """Closed, it left the focus nowhere (review, 2026-12-16); a meter disconnected meanwhile closes it."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(f"settings.zeroOnConnect = ['{_NAME}']")
    page.locator("#btnConnect").focus()
    page.evaluate(_METER, [1, 0x63, 0x03])
    expect(page.locator("#btnZeroGo")).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.locator("#btnConnect")).to_be_focused()
    _calibrate_button(page).click()
    page.evaluate("Sensors.remove(meter)")
    expect(page.locator("#zeroM")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_no_window_opens_over_a_ride_as_it_starts(page: Page, live_server):
    """Closed as a ride started, the window opened the next waiting meter's, over the ride (review, 2026-12-16): a meter
    ticked so that connected in one ride and was not calibrated, the next ride started from the menu; and two meters
    that connected together, a group race starting at its time with the first one's window open."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(f"settings.zeroOnConnect = ['{_NAME}', 'Assioma Duo 123']")
    page.click("#modeSeg [data-mode='free']")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate(_METER, [1, 0x63, 0x03])  # connects in the ride, offered on its pause
    page.evaluate("startMenu()")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    expect(page.locator("#zeroM")).to_be_hidden()
    page.evaluate("startMenu()")
    page.evaluate("globalThis.meterName = 'Assioma Duo 123'")
    page.evaluate(_METER, [1, 0x10, 0x00])  # in the menu: its window opens, the first meter's waiting behind it
    expect(page.locator("#zeroM")).to_be_visible()
    page.evaluate("startRace()")  # as a group race starts at its time
    expect(page.locator("#zeroM")).to_be_hidden()
    page.wait_for_function("phase === 'countdown'", polling=100)
    expect(page.locator("#zeroM")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_words_kept_to_be_read_come_back_after_others_and_end_with_their_ride(page: Page, live_server):
    """A word kept to be read whole (js/hud.js toast's keep) comes back after words that took its place before it was
    read; and it ends with its ride -- one came back in the next ride (review, 2026-12-16)."""
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='free']")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("toast('kept news', 3, true), toast('other words', 1)")
    assert page.evaluate("$('#toast').textContent") == "other words"
    _ride_until(page, "$('#toast').textContent === 'kept news' && $('#toast').classList.contains('show')")
    page.evaluate("startMenu()")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("toast('the next ride says', 1)")
    for _ in range(30):  # three seconds of the next ride: the first one's word never back
        page.evaluate("drawFrame(100)")
        assert page.evaluate("$('#toast').textContent") != "kept news"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("kept", ["'Stages 30183'", "{ a: 1 }", "[null, 7, 'Stages 30183']"])
def test_a_ticked_list_of_any_shape_from_the_account_leaves_the_devices_list_whole(page: Page, live_server, kept):
    """The settings come back from the account as any JSON: a list of something else broke the devices' list (review,
    2026-12-16). Names in it still count."""
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    _trainer_in_its_menu(page, live_server)
    page.evaluate(f"replaceSettings({{ ...settings, zeroOnConnect: {kept} }}, {{}})")
    page.evaluate(_METER, [1, 0x63, 0x03])
    ask = page.locator("#devList li", has_text=_NAME).get_by_role("checkbox", name=_said(page, "zero.ask"))
    expect(ask).to_be_visible()
    if kept.startswith("["):
        expect(ask).to_be_checked()
    else:
        expect(ask).not_to_be_checked()
    assert errors == []


@pytest.mark.django_db(transaction=True)
def test_a_meter_connected_anew_keeps_its_last_calibration_on_its_card(page: Page, live_server):
    """Disconnected and connected again, a meter is a new device: its card lost the visit's last result (review,
    2026-12-16)."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_METER, [1, 0x63, 0x03])
    _calibrate_button(page).click()
    page.locator("#btnZeroGo").click()
    page.locator("#btnZeroClose").click()
    page.evaluate("Sensors.remove(meter)")
    page.evaluate(_METER, [1, 0x63, 0x03])
    expect(page.locator("#devList li", has_text=_NAME).locator(".zero-said")).to_have_text(
        _card_line(page, "zero.cardDoneAt", v=867)
    )


@pytest.mark.django_db(transaction=True)
def test_an_unticked_meter_is_offered_no_more_on_the_pause(page: Page, live_server):
    """Unticked after its window was closed, it was still offered on the pause for that connection (review,
    2026-12-16)."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(f"settings.zeroOnConnect = ['{_NAME}']")
    page.evaluate(_METER, [1, 0x63, 0x03])
    page.locator("#btnZeroClose").click()
    page.locator("#devList li", has_text=_NAME).get_by_role("checkbox", name=_said(page, "zero.ask")).uncheck()
    page.click("#modeSeg [data-mode='free']")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.click("#btnPause")
    expect(page.locator("#pauseM")).to_be_visible()
    expect(page.locator("#pauseZero")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_two_meters_ticked_so_that_connect_together_each_get_the_window_in_turn(page: Page, live_server):
    """The second waited on the pause alone, nothing said in the menu (review, 2026-12-16)."""
    _trainer_in_its_menu(page, live_server)
    other = "Assioma Duo 123"
    page.evaluate(f"settings.zeroOnConnect = ['{_NAME}', '{other}']")
    page.evaluate(_METER, [1, 0x63, 0x03])
    page.evaluate(f"globalThis.meterName = '{other}'")
    page.evaluate(_METER, [1, 0x10, 0x00])
    expect(page.locator("#zeroTitle")).to_have_text(_said(page, "zero.title", name=_NAME))
    page.locator("#btnZeroClose").click()
    expect(page.locator("#zeroM")).to_be_visible()
    expect(page.locator("#zeroTitle")).to_have_text(_said(page, "zero.title", name=other))
    page.locator("#btnZeroClose").click()
    expect(page.locator("#zeroM")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_a_ticked_meter_that_connects_in_a_ride_is_offered_on_the_pause_not_in_the_ride(page: Page, live_server):
    """(the maintainer, 2026-12-16) no window in a ride, the rider pedalling: the screen says it, and the pause offers
    the calibration until it is done."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(f"settings.zeroOnConnect = ['{_NAME}']")
    page.click("#modeSeg [data-mode='free']")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate(_METER, [1, 0x63, 0x03])
    expect(page.locator("#zeroM")).to_be_hidden()
    # said once the countdown's digits are gone, the ride's frames drawn as a browser draws them (review, 2026-12-16:
    # the test's held clock had it said over the digits)
    later = _said(page, "zero.later", name=_NAME)
    _ride_until(page, f"$('#toast').textContent === {later!r} && $('#toast').classList.contains('show')")
    assert not page.evaluate("$('#hud').classList.contains('counting')")
    expect(page.locator("#zeroM")).to_be_hidden()
    page.click("#btnPause")
    offer = page.locator("#pauseZero").get_by_role("button", name=_said(page, "zero.pause", name=_NAME))
    expect(offer).to_be_visible()
    offer.click()
    expect(page.locator("#zeroM")).to_be_visible()  # over the pause
    page.locator("#btnZeroGo").click()
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, "zero.doneAt", name=_NAME, v=867))
    page.locator("#btnZeroClose").click()
    expect(page.locator("#pauseZero")).to_be_hidden()  # calibrated: offered no more
    expect(page.locator("#pauseM")).to_be_visible()
    expect(page.locator("#btnResume")).to_be_focused()  # its offer gone, the focus on the pause, not the page


@pytest.mark.django_db(transaction=True)
def test_a_ride_started_with_the_window_open_closes_it_and_says_how_the_calibration_went(page: Page, live_server):
    """(the maintainer, 2026-12-16) a ride's start waits for nothing: the window closes, a calibration under way goes
    on, and how it went is said on the screen once the ride is under way. The member's Start lies under the window: a
    ride that starts by itself does it -- a group race at its time."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate("globalThis.meterWait = 1500")
    page.evaluate(_METER, [1, 0x63, 0x03])
    page.click("#modeSeg [data-mode='free']")
    _calibrate_button(page).click()
    page.locator("#btnZeroGo").click()
    page.evaluate("startRace()")  # as a group race starts at its time
    expect(page.locator("#zeroM")).to_be_hidden()
    page.wait_for_function("phase === 'countdown'", polling=100)
    # the ride's own words at its start -- a race's bib -- keep their place: said as the countdown began, the news was
    # replaced a moment later, and on a phone it ran over the digits (review, 2026-12-16)
    page.evaluate("toast('the race says its own', 2)")
    news = _said(page, "zero.doneAt", name=_NAME, v=867)
    _ride_until(page, f"$('#toast').textContent === {news!r} && $('#toast').classList.contains('show')")
    assert not page.evaluate("$('#hud').classList.contains('counting')")
    assert page.evaluate("meterWritten") == [[0x0C]]


def _ride_until(page: Page, said: str, frames: int = 400) -> None:
    """The ride's frames drawn a tenth of a second each -- the test holds the page's clock -- until `said` holds, the
    real clock let run a little between them for what it times (a meter's answer, the ride's own words)."""
    for _ in range(frames):
        if page.evaluate(said):
            return
        page.evaluate("drawFrame(100)")
        page.wait_for_timeout(20)
    raise AssertionError(f"never: {said}")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_the_calibration_window_fits_a_narrow_phone_in_every_language(page: Page, live_server, lang):
    """The interface's rules: nothing sideways at 320 px, the window's buttons a finger's tap, the card's box too."""
    page.set_viewport_size({"width": 320, "height": 640})
    _trainer_in_its_menu(page, live_server, lang)
    page.evaluate(_METER, [1, 0x63, 0x03])
    _calibrate_button(page).click()
    page.locator("#btnZeroGo").click()
    expect(page.locator("#zeroWhat")).to_have_text(_said(page, "zero.doneAt", name=_NAME, v=867))
    for sel in ("#btnZeroGo", "#btnZeroClose", "#devList .zero-ask"):
        box = page.locator(sel).bounding_box()
        assert box is not None and box["height"] >= 44 and box["x"] >= 0 and box["x"] + box["width"] <= 320, (sel, box)
    assert page.evaluate("document.documentElement.scrollWidth") <= 320


# each word of the devices' cards that breaks inside -- after a hyphen it may --, and each card wider than its room
_BROKEN = """() => { const at = document.createRange(), cut = [], lists = ':is(#devList, #antList)';
  if (globalThis.fresh) { fresh(); showReadings(); }
  for (const e of document.querySelectorAll(lists + ' :is(b, small, .dev-vals, .tag, .btn)')) {
    const texts = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
    while (texts.nextNode()) for (const word of texts.currentNode.data.matchAll(/[^\\s-]+/g)) {
      at.setStart(texts.currentNode, word.index); at.setEnd(texts.currentNode, word.index + word[0].length);
      if (new Set([...at.getClientRects()].map(b => Math.round(b.top))).size > 1) cut.push(word[0]);
    }
  }
  const wide = c => c.scrollWidth > c.clientWidth + 1;
  cut.push(...[...document.querySelectorAll(lists + ' .dev')].filter(wide).map(c => c.textContent));
  return cut; }"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_a_device_s_card_breaks_no_word_at_any_width(page: Page, live_server, lang):
    """(the maintainer, 2026-12-24) A connected trainer's readings stood in one row: on a phone each broke into letters
    beside Disconnect, and one without control on a computer too; at 320 px a remembered device's name stood a letter
    a line beside its two buttons. A calibrated meter's words broke where the setup's two columns begin, its card as
    narrow as a phone's there, and a reading after its unit's slash (review)."""
    _trainer_in_its_menu(page, live_server, lang)
    page.evaluate("Sensors.saved = [{ id: 'away', name: 'Tacx Neo 2T 1234' }]")
    roles = ["trainer", "power", "cadence", "speed"]
    _with(
        page,
        [
            [
                "KICKR CORE 5D9A",
                roles,
                {"ctrl": True, "ergRange": [0, 2000], "powerV": 1234, "crankRpm": 101, "wheelRpm": 300},
            ],
            ["Elite Suito 1234", roles, {}],  # gave no control: a tag of its own says so
            ["Tacx Flux 2 1234", roles, {"status": "reconnecting"}],
            [
                "Assioma Duo 2345",
                ["power", "cadence"],
                {"zero": {}, "zeroable": True, "zeroed": {"at": 0, "offset": 867}},
            ],
            ["HRM-Pro Plus", ["hr"], {"hrV": 188}],
        ],
    )
    expect(page.locator("#devList .dev")).to_have_count(6)
    # the fonts in first: WebKit's load does not wait for them, and the first width was measured in a stand-in (review)
    page.evaluate("() => { document.body.offsetHeight; return document.fonts.ready.then(() => true); }")
    broken: dict[object, list[str]] = {}
    for width in [
        296,  # a phone of 320 px: the site's page keeps the ride's in a frame 24 px narrower (review)
        320,
        340,
        360,
        375,
        390,
        412,
        430,
        480,
        520,
        521,
        600,
        700,
        768,
        820,
        821,
        900,
        1000,
        1001,
        1100,
        1280,
    ]:
        page.set_viewport_size({"width": width, "height": 900})
        broken[width] = page.evaluate(_BROKEN)
    # a browser that knows no containers, Chrome before 105: a phone's buttons stacked by its window (review)
    page.evaluate(
        """() => { const s = [...document.styleSheets].find(s => (s.href || '').includes('virtual-ride.css'));
            for (let i = s.cssRules.length; i--;) if (s.cssRules[i] instanceof CSSContainerRule) s.deleteRule(i); }"""
    )
    for width in [360, 412, 520]:
        page.set_viewport_size({"width": width, "height": 900})
        broken[width, "no containers"] = page.evaluate(_BROKEN)
    assert not any(broken.values()), broken
