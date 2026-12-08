"""The riders nearby, in the ride's table: each with the gap to this rider and the power they ride at now."""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu
from tests.e2e.test_virtual_ride_segments import _STUBS


@pytest.mark.django_db(transaction=True)
def test_the_table_of_riders_nearby_shows_each_one_s_power(page: Page, live_server):
    page.set_viewport_size({"width": 1280, "height": 800})
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='race']")
    page.select_option("#bots", "3")
    page.evaluate("startRace()")
    page.wait_for_function("phase === 'countdown' && bots.length === 3", polling=100)
    page.evaluate(
        """() => {
            phase = 'race'; cdT = -1;
            bots.forEach((b, i) => { b.s = me.s + (i - 1) * 20; b.v = 10; });
            bots[0].name = 'A rider with a name long enough to be cut short';
            drawFrame(100);
            bots.forEach((b, i) => { b.P = 200 + 37 * i; }); updateHUD(readInput(), 0);
        }"""
    )
    rows = page.locator("#boardList li")
    expect(rows).to_have_count(4)
    unit = page.evaluate("t('u.w')")
    powers = page.evaluate("[...document.querySelectorAll('#boardList .pw')].map(e => e.textContent)")
    assert all(re.fullmatch(rf"\d+ {unit}", p) for p in powers), powers
    # the bots' as they ride, and this rider's own, from what drives them now
    assert {f"{200 + 37 * i} {unit}" for i in range(3)} <= set(powers), powers
    mine = page.locator("#boardList li.me .pw").text_content()
    assert mine == f"{round(page.evaluate('readInput().P'))} {unit}", mine
    # nothing spills out of a row: a long name is cut short, the power and the gap stay whole
    spilled = page.evaluate(
        "[...document.querySelectorAll('#boardList li')].filter(li => li.scrollWidth > li.clientWidth).length"
    )
    assert spilled == 0
    # a rider who finished rides at no power
    page.evaluate("() => { bots[1].finishT = 100; updateHUD(readInput(), 0); }")
    assert "" in page.evaluate("[...document.querySelectorAll('#boardList .pw')].map(e => e.textContent)")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width, height", [(1280, 800), (1920, 1080)])
def test_on_a_desktop_the_table_reads_at_a_glance(page: Page, live_server, width: int, height: int):
    """The maintainer, 2026-12-05: in a race the gaps and the powers of the riders nearby were "practically not
    visible" -- on a desktop the table is half as wide again, its words half as large again, and lies over nothing."""
    page.set_viewport_size({"width": width, "height": height})
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='race']")
    page.select_option("#bots", "6")
    page.evaluate("startRace()")
    page.wait_for_function("phase === 'countdown' && bots.length === 6", polling=100)
    page.evaluate(
        """() => {
            phase = 'race'; cdT = -1;
            bots.forEach((b, i) => { b.s = me.s + (i - 3) * 25; b.v = 10; b.P = 1234; });
            drawFrame(100); updateHUD(readInput(), 0);
        }"""
    )
    expect(page.locator("#boardList li")).to_have_count(7)
    board = page.locator("#board").bounding_box()
    assert board is not None and board["width"] >= 320, board
    sizes = page.evaluate(
        "[...document.querySelectorAll('#boardList .nm, #boardList .pw, #boardList .gap')]"
        ".map(e => parseFloat(getComputedStyle(e).fontSize))"
    )
    assert min(sizes) >= 18, sizes
    spilled = page.evaluate(
        "[...document.querySelectorAll('#boardList li')].filter(li => li.scrollWidth > li.clientWidth).length"
    )
    assert spilled == 0
    # it lies over none of the HUD's other panels, and stays on the screen; never as far as the plates in the middle
    plates = page.locator("#hudTop").bounding_box()
    assert plates is not None and board["x"] >= plates["x"] + plates["width"], (board, plates)
    for other in ("#hudTop", ".mapcard", "#demo"):
        box = page.locator(other).first.bounding_box()
        if box is None:
            continue
        apart = (
            board["x"] >= box["x"] + box["width"]
            or box["x"] >= board["x"] + board["width"]
            or board["y"] >= box["y"] + box["height"]
            or box["y"] >= board["y"] + board["height"]
        )
        assert apart, (other, board, box)
    assert board["y"] + board["height"] <= height and board["x"] + board["width"] <= width


def _intersect(a, b) -> bool:
    return not (
        a["x"] >= b["x"] + b["width"]
        or b["x"] >= a["x"] + a["width"]
        or a["y"] >= b["y"] + b["height"]
        or b["y"] >= a["y"] + a["height"]
    )


@pytest.mark.django_db(transaction=True)
def test_a_line_said_over_the_road_keeps_clear_of_the_table(page: Page, live_server):
    """The narrowest desktop, a long line said in Kazakh -- the trainer's warning -- and seven riders: the line wraps
    beside the larger table, not over its rows (the review of #594)."""
    page.set_viewport_size({"width": 1200, "height": 720})
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='race']")
    page.select_option("#bots", "6")
    page.evaluate("startRace()")
    page.wait_for_function("phase === 'countdown' && bots.length === 6", polling=100)
    page.evaluate(
        """() => {
            phase = 'race'; cdT = -1;
            bots.forEach((b, i) => { b.s = me.s + (i - 3) * 25; b.v = 10; b.P = 250; });
            drawFrame(100); updateHUD(readInput(), 0);
            toast(t('bt.trainerNoCtrl', {}, 'kk'), 8);
        }"""
    )
    expect(page.locator("#toast.show")).to_be_visible()
    board, line = page.locator("#board").bounding_box(), page.locator("#toast").bounding_box()
    assert board is not None and line is not None
    assert not _intersect(board, line), (board, line)


_PANELS = ["#demo", "#gear", "#planList", "#hudTop", "#hudTR", "#profile", "#segBox", "#board"]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "size",
    [{"width": 390, "height": 844}, {"width": 844, "height": 390}, {"width": 667, "height": 375}],
    ids=["upright", "sideways", "small-sideways"],
)
@pytest.mark.parametrize("ride", ["free", "plan", "segment", "kids"])
def test_a_line_said_on_a_phone_keeps_clear_of_its_panels(page: Page, live_server, size, ride):
    """(the maintainer, 2026-12-08) on a phone held sideways a long line said, in Kazakh, ran 128-172 px across the
    demo's power, beside a segment's window 214 px; held upright, over the map card, a kids' route's 16 px."""
    page.set_viewport_size(size)
    _trainer_in_its_menu(page, live_server, lang="kk")
    if ride == "segment":
        page.evaluate(_STUBS, {"route": "center", "segs": [[11, "Medeu to Shymbulak full climb", 800, 1800]]})
        page.evaluate("pickRoute('center')")
        page.locator("#segOn").check()
    if ride == "kids":
        page.evaluate("pickRoute(ROUTES.find(r => r.biomes).id)")
    if ride == "plan":  # a workout of 16 steps, its list as long as a phone lets it be
        page.evaluate("() => { const s = settings.plan.steps; while (s.length < 16) s.push({ ...s[s.length - 1] }); }")
    page.evaluate(f"() => {{ settings.mode = '{'plan' if ride == 'plan' else 'free'}'; startRace(); }}")
    page.wait_for_function("phase === 'countdown'", polling=100)
    if ride == "segment":
        page.wait_for_function("Segs.on.length === 1", polling=100)
    found = page.evaluate(
        """async ([panels, seg, plan]) => {
            phase = 'race'; cdT = -5;
            if (seg) { const m = Segs.on[0]; Segs.step(m.s0 - 1, m.s0 + .5, .15, { P: 250 }); me.s = 1600; }
            for (let i = 0; i < 4; i++) drawFrame(50);
            if (seg) segHUD();
            // a workout's steps under the longest line said, four lines held sideways: the trainer's warning
            toast(plan ? t('bt.trainerNoCtrl')
                : t('seg.doneFaster', { name: 'Medeu to Shymbulak full climb', t: '3:45', d: '0:12' }), 5);
            await new Promise(done => setTimeout(done, 100)); // the windows' and the map card's heights taken
            const shown = e => e && !e.classList.contains('hidden') && getComputedStyle(e).display !== 'none'
                && getComputedStyle(e).visibility !== 'hidden' && e.getBoundingClientRect().width > 0;
            const said = $('#toast').getBoundingClientRect();
            const seen = panels.filter(s => shown(document.querySelector(s)));
            const over = seen.filter(s => { const b = document.querySelector(s).getBoundingClientRect();
                return !(said.right <= b.left || said.left >= b.right
                    || said.bottom <= b.top || said.top >= b.bottom); });
            return { seen, over };
        }""",
        [_PANELS, ride == "segment", ride == "plan"],
    )
    assert "#hudTR" in found["seen"] and (size["width"] < size["height"] or "#demo" in found["seen"]), found
    # beside a segment's window under 760 px wide held sideways there is no room between it and the demo's power: the
    # line stands over the demo's panel, off the figures (the next test)
    narrow = ride == "segment" and size["height"] < size["width"] < 760
    assert [p for p in found["over"] if not (narrow and p == "#demo")] == [], found


@pytest.mark.django_db(transaction=True)
def test_a_line_said_on_a_short_phone_held_upright_stays_centred(page: Page, live_server):
    # (review, 2026-12-08) 520 px tall or less, a phone held upright takes the sideways rule as well: the line said
    # began 102 px off the screen's left edge
    page.set_viewport_size({"width": 360, "height": 500})
    _trainer_in_its_menu(page, live_server, lang="kk")
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    said = page.evaluate(
        """() => { phase = 'race'; cdT = -5; drawFrame(50); toast(t('bt.trainerNoCtrl'), 5);
            const b = $('#toast').getBoundingClientRect(); return [b.left, b.right]; }"""
    )
    assert said[0] >= 0 and said[1] <= 360 and abs((said[0] + said[1]) / 2 - 180) < 2, said


@pytest.mark.django_db(transaction=True)
def test_a_line_said_on_a_phone_held_upright_keeps_its_place_as_the_map_card_changes(page: Page, live_server):
    # (review, 2026-12-08) standing over the map card as tall as it was, a line jumped 35 px while read as a street's
    # name under the map came and went; kept in place, the card then grew 13-27 px up under it as a name came: the
    # line keeps its place, clear of the card as a name comes, and the next one stands over the card as it is then
    page.set_viewport_size({"width": 390, "height": 844})
    _trainer_in_its_menu(page, live_server, lang="ru")
    page.evaluate("() => { pickRoute('institute'); settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    seen = page.evaluate(
        """async () => {
            phase = 'race'; cdT = -5; drawFrame(50);
            const wait = () => new Promise(done => setTimeout(done, 30)), box = s => $(s).getBoundingClientRect();
            const named = () => !$('#hudStreet').classList.contains('hidden');
            let s = world.S0 + 5;
            const walk = async until => {
                while (s < world.S0 + 20000 && !until()) { me.s = s += 25; updateHUD(readInput(), 0); await wait(); }
            };
            await walk(() => !named()); toast(t('bt.trainerNoCtrl'), 1e9); await wait();
            const said = box('#toast').bottom, before = $('#hudTR').offsetHeight;
            await walk(named);
            const kept = box('#toast').bottom, card = box('#hudTR').top, grew = $('#hudTR').offsetHeight > before;
            toast(t('bt.trainerNoCtrl'), 1e9); await wait();
            return { said, kept, card, grew, again: box('#toast').bottom, cardTop: box('#hudTR').top };
        }"""
    )
    assert seen["grew"], seen  # a street's name came under the map on the way
    # kept within a pixel -- Linux's Chromium and WebKit moved it half of one -- where it jumped 35
    assert abs(seen["kept"] - seen["said"]) < 1 and seen["kept"] <= seen["card"], seen
    assert seen["again"] <= seen["cardTop"], seen


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "size, mode",
    [((568, 320), "free"), ((667, 375), "plan"), ((740, 360), "plan")],
    ids=["568-free", "667-workout", "740-workout"],
)
def test_a_line_said_beside_a_segment_s_window_on_a_small_phone_held_sideways_keeps_off_the_figures(
    page: Page, live_server, size, mode
):
    # (review, 2026-12-08) between the window and the demo's power a small phone held sideways had 120 px at 568 by
    # 320, 219-292 px at 667-740 in a workout: a long line took 5 to 13 lines over the figures. Under 760 px wide it
    # stands right of the window, over the demo's panel as before
    page.set_viewport_size({"width": size[0], "height": size[1]})
    _trainer_in_its_menu(page, live_server, lang="kk")
    page.evaluate(_STUBS, {"route": "center", "segs": [[11, "Medeu to Shymbulak full climb", 800, 1800]]})
    page.evaluate("pickRoute('center')")
    page.locator("#segOn").check()
    page.evaluate(f"() => {{ settings.mode = '{mode}'; startRace(); }}")
    page.wait_for_function("phase === 'countdown' && Segs.on.length === 1", polling=100)
    seen = page.evaluate(
        """async () => {
            phase = 'race'; cdT = -5; const m = Segs.on[0]; Segs.step(m.s0 - 1, m.s0 + .5, .15, { P: 250 });
            me.s = 1600; for (let i = 0; i < 4; i++) drawFrame(50); segHUD();
            toast(t('bt.trainerNoCtrl'), 5); // the longest line said
            await new Promise(done => setTimeout(done, 100));
            const b = s => $(s).getBoundingClientRect(), said = b('#toast');
            return { said: [said.left, said.top, said.right], figures: b('#hudTop').bottom, win: b('#segBox').right };
        }"""
    )
    left, top, right = seen["said"]
    assert top >= seen["figures"] and left >= seen["win"] and right <= size[0], seen
