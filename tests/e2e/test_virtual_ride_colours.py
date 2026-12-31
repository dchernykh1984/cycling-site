"""The bike's, the helmet's, the glasses' (the maintainer, 2026-12-25) and the gloves' (#803) colours, chosen over
their own."""

from math import dist

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _PHONE_FRAME, _SIDEWAYS, _trainer_in_its_menu

_WORN = "[prev.model, playerAvatar].map(m => [m.ch.bike, m.ch.helmet, m.ch.glass])"
# the colours the figure in the menu is drawn in, whatever part of it
_DRAWN = """() => { const all = new Set();
    prev.model.g.traverse(o => { if (o.isMesh && !o.material.map) all.add(o.material.color.getHex()); });
    return [...all]; }"""
# the colours of the hands of the figure in the menu, of the rider's own on the road, and before the eyes on the bars
_HANDS = """() => [prev.model.g, playerAvatar.g, bars].map(o => { const seen = [];
    o.traverse(h => { if (h.name === 'hand') seen.push(h.material.color.getHex()); }); return seen; })"""


def _lab(colour: int) -> tuple[float, float, float]:
    def light(v: float) -> float:
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    def root(v: float) -> float:
        return v ** (1 / 3) if v > 0.008856 else 7.787 * v + 16 / 116

    r, g, b = (light((colour >> shift & 255) / 255) for shift in (16, 8, 0))
    x = root((0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047)
    y = root(0.2126 * r + 0.7152 * g + 0.0722 * b)
    z = root((0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883)
    return 116 * y - 16, 500 * (x - y), 200 * (y - z)


@pytest.mark.django_db(transaction=True)
def test_the_bike_the_helmet_and_the_glasses_take_a_colour_of_their_own_and_give_it_back(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    ubt, mint, red = page.evaluate("[KITS.ubt.over, RIDE_COLOURS.mint.c, RIDE_COLOURS.red.c]")
    black = page.evaluate("[PLAYER_CH.bike, PLAYER_CH.helmet, PLAYER_CH.glass]")
    assert "bike" not in ubt and page.evaluate(_WORN) == [black, black], "the colours everyone rode in till now"
    expect(page.locator("#bikeColourNow")).to_have_text(page.evaluate("t('colour.kit')"))
    page.click("#bikeColourBtn")
    expect(page.locator("#bikeColourBtn")).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#helmetColourPick")).to_be_hidden()
    expect(page.locator("#bikeColourPick [aria-pressed='true']")).to_have_text(page.evaluate("t('colour.kit')"))
    page.click("#bikeColourPick [data-colour='mint']")
    expect(page.locator("#bikeColourNow")).to_have_text(page.evaluate("RIDE_COLOURS.mint.name"))
    assert page.evaluate(_WORN) == [[mint, *black[1:]]] * 2
    assert mint in page.evaluate(_DRAWN)
    page.click("#helmetColourBtn")
    page.click("#helmetColourPick [data-colour='red']")
    lemon = page.evaluate("RIDE_COLOURS.lemon.c")
    expect(page.locator("#glassesColourNow")).to_have_text(page.evaluate("t('colour.dark')"))
    assert lemon not in page.evaluate(_DRAWN)
    page.click("#glassesColourBtn")
    page.click("#glassesColourPick [data-colour='lemon']")
    assert page.evaluate(_WORN) == [[mint, red, lemon]] * 2
    assert {mint, red, lemon} <= set(page.evaluate(_DRAWN))
    # over another kit too, and kept for the next visit
    page.evaluate("pickKit('sundaybike', 'male')")
    assert page.evaluate(_WORN) == [[mint, red, lemon]] * 2
    kept = page.evaluate("localStorage.getItem('virtual-ride:settings')")
    chosen = ('"bikeColour":"mint"', '"helmetColour":"red"', '"glassesColour":"lemon"')
    assert all(one in kept for one in chosen), kept
    page.click("#bikeColourPick [data-colour='']")
    pressed = page.locator("#bikeColourPick [aria-pressed='true']").evaluate_all("bs => bs.map(b => b.dataset.colour)")
    assert pressed == [""] and page.evaluate(_WORN) == [[page.evaluate("KITS.sundaybike.over.bike"), red, lemon]] * 2
    page.click("#glassesColourPick [data-colour='']")
    expect(page.locator("#glassesColourNow")).to_have_text(page.evaluate("t('colour.dark')"))
    # the account's copy, saved on another device, brings its own; an id of a newer page leaves the kit's
    page.evaluate("replaceSettings({ kit: 'ubt', bikeColour: 'sky', helmetColour: 'constructor' }, {})")
    expect(page.locator("#bikeColourNow")).to_have_text(page.evaluate("RIDE_COLOURS.sky.name"))
    expect(page.locator("#helmetColourNow")).to_have_text(page.evaluate("t('colour.kit')"))
    assert page.evaluate(_WORN) == [[page.evaluate("RIDE_COLOURS.sky.c"), *black[1:]]] * 2


@pytest.mark.django_db(transaction=True)
def test_the_gloves_take_a_colour_of_their_own_on_the_figure_and_before_the_eyes(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    dark = page.evaluate(_HANDS)
    lime = page.evaluate("RIDE_COLOURS.lime.c")
    assert [len(hands) for hands in dark] == [2, 2, 2] and all(lime not in hands for hands in dark)
    expect(page.locator("#glovesColourNow")).to_have_text(page.evaluate("t('colour.dark')"))
    page.click("#glovesColourBtn")
    page.click("#glovesColourPick [data-colour='lime']")
    expect(page.locator("#glovesColourNow")).to_have_text(page.evaluate("RIDE_COLOURS.lime.name"))
    assert page.evaluate(_HANDS) == [[lime] * 2] * 3
    # over another kit too, and kept for the next visit
    page.evaluate("pickKit('sundaybike', 'male')")
    assert page.evaluate(_HANDS) == [[lime] * 2] * 3
    assert '"glovesColour":"lime"' in page.evaluate("localStorage.getItem('virtual-ride:settings')")
    page.click("#glovesColourPick [data-colour='']")
    expect(page.locator("#glovesColourNow")).to_have_text(page.evaluate("t('colour.dark')"))
    assert page.evaluate(_HANDS) == dark


@pytest.mark.django_db(transaction=True)
def test_every_colour_the_riders_and_kits_wear_is_offered(page: Page, live_server):
    """Among the colours offered each rider's and kit's own is found, or one no eye tells from it: of two blacks one."""
    _trainer_in_its_menu(page, live_server)
    offered, worn, names = page.evaluate(
        """[Object.values(RIDE_COLOURS).map(o => o.c),
            [...CHARS, PLAYER_CH, ...Object.values(KITS).map(k => k.over)]
                .flatMap(o => [o.bike, o.helmet, o.glass]).filter(c => c != null),
            Object.values(RIDE_COLOURS).map(o => o.name)]"""
    )
    near = {c: min(dist(_lab(c), _lab(o)) for o in offered) for c in worn}
    assert len(near) > 20 and max(near.values()) < 5, {f"{c:06x}": round(d, 1) for c, d in near.items() if d >= 5}
    assert len(set(names)) == len(names) == len(set(offered)), names
    assert page.evaluate("Object.keys(RIDE_COLOURS).every(id => /^[a-z]{1,16}$/.test(id))"), "the ids /presence takes"


@pytest.mark.django_db(transaction=True)
def test_the_riders_beside_get_the_colours_and_are_drawn_in_theirs(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => { Object.assign(settings, { bikeColour: 'sky', helmetColour: 'nosuch', glassesColour: 'flame',
                glovesColour: 'lime' });
            Object.assign(settings, { mode: 'free', bots: 0 });
            startRace(); }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    sent = page.evaluate(
        """async () => { let body = null; const post = Site.post;
            Site.post = async (path, b) => { if (path.startsWith('/presence')) body = b; throw new Error('off'); };
            MP.status = 'on'; await mpPoll(); Site.post = post;  // the site is not asked here
            return body && [body.bike_colour, body.helmet_colour, body.glasses_colour, body.gloves_colour]; }"""
    )
    assert sent == ["sky", "", "flame", "lime"], sent
    drawn = page.evaluate(
        """() => {
            const chosen = [['gold', 'pink', 'scarlet', 'white'], ['', '', '', ''], ['toString']];
            MP.riders = chosen.map(([bike_colour, helmet_colour, glasses_colour, gloves_colour], i) => ({
                user_id: 7 + i, name: 'R' + i, route: world.route.id, distance_m: me.s + 10, lane_m: 2,
                speed_ms: 8, power_w: 200, cadence_rpm: 90, age_s: 0, kit: '', female: false, team: '',
                bike_colour, helmet_colour, glasses_colour, gloves_colour }));
            mpSyncRemotes();
            return [7, 8, 9].map(uid => { const ch = riderModels.get(bots.find(x => x.remote && x.uid === uid)).ch;
                return [ch.bike, ch.helmet, ch.glass, ch.glove ?? null]; });
        }"""
    )
    # one who chose none, or an id this page does not know, as before: the kit's bike, their own colour on the helmet
    assert drawn == page.evaluate(
        """[["gold", "pink", "scarlet", "white"].map(id => RIDE_COLOURS[id].c),
            ...[8, 9].map(uid => [PLAYER_CH.bike, mpColor(uid), PLAYER_CH.glass, null])]"""
    ), drawn


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_the_colours_fit_a_320_px_phone_and_each_takes_a_finger(page: Page, live_server, lang):
    page.set_viewport_size(_PHONE_FRAME)
    _trainer_in_its_menu(page, live_server, lang)
    page.click("#bikeColourBtn")
    page.click("#helmetColourBtn")
    page.click("#glassesColourBtn")
    page.click("#glovesColourBtn")
    wide, room, sticking_out = page.evaluate(_SIDEWAYS)
    assert wide <= room and not sticking_out, (wide, room, sticking_out)
    sizes = page.locator(".swatch, #bikeColourBtn, #helmetColourBtn, #glassesColourBtn, #glovesColourBtn").evaluate_all(
        "bs => bs.map(b => { const r = b.getBoundingClientRect(); return Math.min(r.width, r.height); })"
    )
    assert min(sizes) >= 44, min(sizes)
