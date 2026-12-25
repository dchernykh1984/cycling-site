"""The bike's and the helmet's colours, chosen over the kit's (the maintainer, 2026-12-25)."""

from math import dist

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _PHONE_FRAME, _SIDEWAYS, _trainer_in_its_menu

_WORN = "[prev.model, playerAvatar].map(m => [m.ch.bike, m.ch.helmet])"
# the colours the figure in the menu is drawn in, whatever part of it
_DRAWN = """() => { const all = new Set();
    prev.model.g.traverse(o => { if (o.isMesh && !o.material.map) all.add(o.material.color.getHex()); });
    return [...all]; }"""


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
def test_the_bike_and_the_helmet_take_a_colour_of_their_own_and_the_kit_s_back(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    ubt, mint, red = page.evaluate("[KITS.ubt.over, RIDE_COLOURS.mint.c, RIDE_COLOURS.red.c]")
    black = page.evaluate("[PLAYER_CH.bike, PLAYER_CH.helmet]")
    assert "bike" not in ubt and page.evaluate(_WORN) == [black, black], "the colours everyone rode in till now"
    expect(page.locator("#bikeColourNow")).to_have_text(page.evaluate("t('colour.kit')"))
    page.click("#bikeColourBtn")
    expect(page.locator("#bikeColourBtn")).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#helmetColourPick")).to_be_hidden()
    expect(page.locator("#bikeColourPick [aria-pressed='true']")).to_have_text(page.evaluate("t('colour.kit')"))
    page.click("#bikeColourPick [data-colour='mint']")
    expect(page.locator("#bikeColourNow")).to_have_text(page.evaluate("RIDE_COLOURS.mint.name"))
    assert page.evaluate(_WORN) == [[mint, black[1]]] * 2
    assert mint in page.evaluate(_DRAWN)
    page.click("#helmetColourBtn")
    page.click("#helmetColourPick [data-colour='red']")
    assert page.evaluate(_WORN) == [[mint, red]] * 2
    assert {mint, red} <= set(page.evaluate(_DRAWN))
    # over another kit too, and kept for the next visit
    page.evaluate("pickKit('sundaybike', 'male')")
    assert page.evaluate(_WORN) == [[mint, red]] * 2
    kept = page.evaluate("localStorage.getItem('virtual-ride:settings')")
    assert '"bikeColour":"mint"' in kept and '"helmetColour":"red"' in kept, kept
    page.click("#bikeColourPick [data-colour='']")
    pressed = page.locator("#bikeColourPick [aria-pressed='true']").evaluate_all("bs => bs.map(b => b.dataset.colour)")
    assert pressed == [""] and page.evaluate(_WORN) == [[page.evaluate("KITS.sundaybike.over.bike"), red]] * 2
    # the account's copy, saved on another device, brings its own; an id of a newer page leaves the kit's
    page.evaluate("replaceSettings({ kit: 'ubt', bikeColour: 'sky', helmetColour: 'constructor' }, {})")
    expect(page.locator("#bikeColourNow")).to_have_text(page.evaluate("RIDE_COLOURS.sky.name"))
    expect(page.locator("#helmetColourNow")).to_have_text(page.evaluate("t('colour.kit')"))
    assert page.evaluate(_WORN) == [[page.evaluate("RIDE_COLOURS.sky.c"), black[1]]] * 2


@pytest.mark.django_db(transaction=True)
def test_every_bike_s_and_helmet_s_colour_of_the_riders_and_kits_is_offered(page: Page, live_server):
    """Among the colours offered each rider's and kit's own is found, or one no eye tells from it: of two blacks one."""
    _trainer_in_its_menu(page, live_server)
    offered, worn, names = page.evaluate(
        """[Object.values(RIDE_COLOURS).map(o => o.c),
            [...CHARS, PLAYER_CH, ...Object.values(KITS).map(k => k.over)]
                .flatMap(o => [o.bike, o.helmet]).filter(c => c != null),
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
        """() => { Object.assign(settings, { bikeColour: 'sky', helmetColour: 'nosuch', mode: 'free', bots: 0 });
            startRace(); }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    sent = page.evaluate(
        """async () => { let body = null; const post = Site.post;
            Site.post = async (path, b) => { if (path.startsWith('/presence')) body = b; throw new Error('off'); };
            MP.status = 'on'; await mpPoll(); Site.post = post;  // the site is not asked here
            return body && [body.bike_colour, body.helmet_colour]; }"""
    )
    assert sent == ["sky", ""], sent
    drawn = page.evaluate(
        """() => {
            const chosen = [['gold', 'pink'], ['', ''], ['toString', undefined]];
            MP.riders = chosen.map(([bike_colour, helmet_colour], i) => ({ user_id: 7 + i, name: 'R' + i,
                route: world.route.id, distance_m: me.s + 10, lane_m: 2, speed_ms: 8, power_w: 200, cadence_rpm: 90,
                age_s: 0, kit: '', female: false, team: '', bike_colour, helmet_colour }));
            mpSyncRemotes();
            return [7, 8, 9].map(uid => { const ch = riderModels.get(bots.find(x => x.remote && x.uid === uid)).ch;
                return [ch.bike, ch.helmet]; });
        }"""
    )
    # one who chose none, or an id this page does not know, as before: the kit's bike, their own colour on the helmet
    assert drawn == page.evaluate(
        "[[RIDE_COLOURS.gold.c, RIDE_COLOURS.pink.c], [PLAYER_CH.bike, mpColor(8)], [PLAYER_CH.bike, mpColor(9)]]"
    ), drawn


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_the_colours_fit_a_320_px_phone_and_each_takes_a_finger(page: Page, live_server, lang):
    page.set_viewport_size(_PHONE_FRAME)
    _trainer_in_its_menu(page, live_server, lang)
    page.click("#bikeColourBtn")
    page.click("#helmetColourBtn")
    wide, room, sticking_out = page.evaluate(_SIDEWAYS)
    assert wide <= room and not sticking_out, (wide, room, sticking_out)
    sizes = page.locator(".swatch, #bikeColourBtn, #helmetColourBtn").evaluate_all(
        "bs => bs.map(b => { const r = b.getBoundingClientRect(); return Math.min(r.width, r.height); })"
    )
    assert min(sizes) >= 44, min(sizes)
