"""The wheel (the maintainer, 2026-11-29): the common road tyres, mountain and children's ones of 2.1 and 2.25 inches
on 29 to 20 inch rims, and three of the rider's own -- a 700C tyre's width, a tyre in inches, the circumference itself.
A circumference is Garmin's chart where it has the tyre, the line between its rows, past them what the tyre's height
adds, and on a rim it has no row for, pi times the rim's bead seat diameter plus twice the tyre's height."""

import json

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _PHONE_FRAME, _trainer_in_its_menu


def _choose(page: Page, field: str, value: str) -> None:
    if page.locator(field).evaluate("e => e.tagName") == "SELECT":
        page.select_option(field, value)
    else:
        page.fill(field, value)
    page.dispatch_event(field, "change")


@pytest.mark.django_db(transaction=True)
def test_the_list_holds_road_mountain_and_children_s_tyres_each_its_circumference(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    listed = page.evaluate("WHEEL_LIST.map(x => [x.tyre, x.mm])")
    assert dict(listed) == {
        # Garmin's chart, as the menu had them
        "700\u00d723C": 2096,
        "700\u00d725C": 2105,
        "700\u00d728C": 2136,
        "700\u00d730C": 2146,
        "700\u00d732C": 2155,
        "700\u00d740C": 2200,
        "29\u00d72.1": 2288,
        "27.5\u00d72.1": 2148,
        "26\u00d72.1": 2068,
        # between its rows (29 x 2.2 and 2.3; 26 x 2.125 and 2.35; 24 x 2.00 and 2.125) or past them
        "29\u00d72.25": 2312,
        "26\u00d72.25": 2077,
        "24\u00d72.1": 1957,
        "27.5\u00d72.25": 2172,
        "24\u00d72.25": 1985,
        "20\u00d72.1": 1571,
        "20\u00d72.25": 1595,
    }, listed
    options = page.locator("#circ option").evaluate_all("os => os.map(o => o.textContent)")
    assert options[:2] == ["700\u00d723C", "700\u00d725C"], options
    assert options[-3:] == page.evaluate("[t('wheel.byRoad'), t('wheel.byInch'), t('wheel.byMm')]"), options
    expect(page.locator("#circ")).to_have_value("700\u00d725C")
    assert page.evaluate("settings.circ") == 2105
    # the circumference under the menu, a tyre from the list too
    _choose(page, "#circ", "24\u00d72.25")
    expect(page.locator("#wheelHint")).to_have_text(page.evaluate("t('wheel.got', { mm: 1985 })"))


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("width", "mm"), [("35", 2168), ("33", 2159), ("5", 2070)])
def test_a_700c_tyre_of_one_s_own_width(page: Page, live_server, width, mm):
    # on the chart (35), between its rows (33), and below the narrowest a field takes, held at 18 mm
    _trainer_in_its_menu(page, live_server)
    _choose(page, "#circ", "road")
    expect(page.locator("#wheelRoadF")).to_be_visible()
    _choose(page, "#wheelRoad", width)
    assert page.evaluate("[settings.circ, settings.wheel.by]") == [mm, "road"]
    expect(page.locator("#wheelHint")).to_have_text(page.evaluate(f"t('wheel.got', {{ mm: {mm} }})"))
    expect(page.locator("#wheelRoad")).to_have_value(str(max(18, int(width))))  # the width reckoned with
    # kept: the page opens on it again
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#circ")).to_have_value("road")
    expect(page.locator("#wheelRoad")).to_have_value(str(max(18, int(width))))
    assert page.evaluate("settings.circ") == mm


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("rim", "width", "mm"), [("27.5", "2.6", 2228), ("16", "2", 1277)])
def test_a_tyre_in_inches_of_one_s_own(page: Page, live_server, rim, width, mm):
    # a rim on the chart, past its row; a rim it has none for, by its bead seat diameter (305 mm for 16 inches)
    _trainer_in_its_menu(page, live_server)
    _choose(page, "#circ", "inch")
    expect(page.locator("#wheelInchF")).to_be_visible()
    _choose(page, "#wheelRim", rim)
    _choose(page, "#wheelInch", width)
    assert page.evaluate("[settings.circ, settings.wheel.rim, settings.wheel.inch]") == [mm, float(rim), float(width)]
    expect(page.locator("#wheelRoadF")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_one_s_own_circumference_starts_from_the_wheel_s(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _choose(page, "#circ", "29\u00d72.1")
    _choose(page, "#circ", "mm")
    expect(page.locator("#wheelMm")).to_have_value("2288")
    expect(page.locator("#wheelHint")).to_be_hidden()  # the number is the circumference itself
    _choose(page, "#wheelMm", "2190")
    assert page.evaluate("[settings.circ, settings.wheel.by]") == [2190, "mm"]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("circ", "shown"), [(2146, "700\u00d730C"), (2190, "mm")])
def test_settings_kept_before_are_read_from_their_circumference(page: Page, live_server, circ, shown):
    page.add_init_script(f"localStorage.setItem('virtual-ride:settings', {json.dumps(json.dumps({'circ': circ}))})")
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#circ")).to_have_value(shown)
    assert page.evaluate("settings.circ") == circ


@pytest.mark.django_db(transaction=True)
def test_choosing_a_bike_type_leaves_the_wheel_and_the_bike_s_weight_as_they_were(page: Page, live_server):
    """The maintainer, 2026-12-15: a bike's type set the wheel and the weight to its own, the rider's lost."""
    _trainer_in_its_menu(page, live_server)
    _choose(page, "#circ", "mm")
    _choose(page, "#wheelMm", "2150")
    _choose(page, "#bikeKg", "10.4")
    _choose(page, "#bikeType", "mtb")
    expect(page.locator("#circ")).to_have_value("mm")
    expect(page.locator("#wheelMm")).to_have_value("2150")
    expect(page.locator("#bikeKg")).to_have_value("10.4")
    assert page.evaluate("[settings.bikeType, settings.circ, settings.bikeKg]") == ["mtb", 2150, 10.4]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_a_closed_menu_of_bikes_names_the_chosen_one_whole_and_the_open_one_tells_the_others_weight(
    page: Page, live_server, lang
):
    """The menu has room for a name alone and cut its weight off; the chosen bike's own weight is the field under it."""
    page.set_viewport_size({"width": 1100, "height": 800})
    _trainer_in_its_menu(page, live_server, lang=lang)
    for chosen in page.evaluate("Object.keys(BIKE_TYPES)"):
        _choose(page, "#bikeType", chosen)
        bikes = page.evaluate(
            """() => { const sel = $('#bikeType'), c = getComputedStyle(sel);
                const g = document.createElement('canvas').getContext('2d');
                g.font = c.fontWeight + ' ' + c.fontSize + ' ' + c.fontFamily;
                return { room: sel.clientWidth - parseFloat(c.paddingLeft) - parseFloat(c.paddingRight),
                         named: g.measureText(sel.selectedOptions[0].text).width,
                         bare: [...sel.options].filter(o => !/[0-9]/.test(o.text)).map(o => o.value) }; }"""
        )
        assert bikes["bare"] == [chosen] and bikes["named"] <= bikes["room"], bikes


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
@pytest.mark.parametrize("width", [_PHONE_FRAME["width"], 1100])
def test_every_wheel_fits_its_menu_on_a_phone_and_a_desktop(page: Page, live_server, lang, width):
    """A select cuts the words it shows at its edge: each choice, measured in the select's own font, fits inside it."""
    page.set_viewport_size({"width": width, "height": 800})
    _trainer_in_its_menu(page, live_server, lang=lang)
    cut = page.evaluate(
        """() => {
            const sel = document.querySelector('#circ'), c = getComputedStyle(sel);
            // the browser's arrow 16 px past the padding; one the page draws (WebKit's) lies in the padding itself
            const own = c.appearance === 'none' || c.webkitAppearance === 'none';
            const room = sel.clientWidth - parseFloat(c.paddingLeft) - parseFloat(c.paddingRight) - (own ? 0 : 16);
            const g = document.createElement('canvas').getContext('2d');
            g.font = c.fontWeight + ' ' + c.fontSize + ' ' + c.fontFamily;
            return [...sel.options].filter(o => g.measureText(o.textContent).width > room).map(o => o.textContent);
        }"""
    )
    assert cut == [], cut
