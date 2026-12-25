"""The riders nearby, in the ride's table: by default each with the power they ride at now and the gap to this rider;
the figures each rider chooses instead, in columns under their units (specs/714-board-fields)."""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import GEAR_PLAN, _ride_plan, _trainer_in_its_menu
from tests.e2e.test_virtual_ride_segments import _STUBS

# each rider's first figure: their row's first cell after the name
_FIRST_FIGURES = "[...document.querySelectorAll('#boardList li:not(.units) .c:nth-child(3)')].map(e => e.textContent)"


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
    rows = page.locator("#boardList li:not(.units)")
    expect(rows).to_have_count(4)
    # a rider who never chose: the power and the time gap, their units in the head row, numbers alone in the cells
    assert page.evaluate("[...document.querySelectorAll('#boardList li.units .c')].map(e => e.textContent)") == [
        page.evaluate("t('u.w')"),
        page.evaluate("t('u.s')"),
    ]
    powers = page.evaluate(_FIRST_FIGURES)
    assert all(re.fullmatch(r"\d+", p) for p in powers), powers
    # the bots' as they ride, and this rider's own, from what drives them now
    assert {str(200 + 37 * i) for i in range(3)} <= set(powers), powers
    mine = page.locator("#boardList li.me .c").first.text_content()
    assert mine == str(round(page.evaluate("readInput().P"))), mine
    # nothing spills out of a row: a long name is cut short, the power and the gap stay whole
    spilled = page.evaluate(
        "[...document.querySelectorAll('#boardList li')].filter(li => li.scrollWidth > li.clientWidth).length"
    )
    assert spilled == 0
    # a rider who finished rides at no power
    page.evaluate("() => { bots[1].finishT = 100; updateHUD(readInput(), 0); }")
    assert "\u2014" in page.evaluate(_FIRST_FIGURES)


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
    expect(page.locator("#boardList li:not(.units)")).to_have_count(7)
    board = page.locator("#board").bounding_box()
    assert board is not None and board["width"] >= 320, board
    sizes = page.evaluate(
        "[...document.querySelectorAll('#boardList li:not(.units) .nm, #boardList li:not(.units) .c')]"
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
        _ride_plan(page, GEAR_PLAN + [GEAR_PLAN[-1]] * (16 - len(GEAR_PLAN)))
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


def _race_with_bots(page: Page, live_server, size=(1280, 800), lang="en", board=None):
    page.set_viewport_size({"width": size[0], "height": size[1]})
    _trainer_in_its_menu(page, live_server, lang=lang)
    page.click("#modeSeg [data-mode='race']")
    page.select_option("#bots", "3")
    if board is not None:
        page.evaluate("board => { settings.board = board; renderBoardFields(); }", board)  # the setup's frame too
    page.evaluate("startRace()")
    page.wait_for_function("phase === 'countdown' && bots.length === 3", polling=100)
    page.evaluate(
        """() => {
            phase = 'race'; cdT = -1;
            bots.forEach((b, i) => { b.s = me.s + (i - 1) * 20; b.v = 10; });
            drawFrame(100); bots.forEach(b => { b.P = 210; }); updateHUD(readInput(), 0); // after the frame rode them
        }"""
    )


_HEADS = "[...document.querySelectorAll('#boardList li.units .c')].map(e => e.textContent)"
_ROWS = (
    "[...document.querySelectorAll('#boardList li:not(.units)')]"
    ".map(li => ({ me: li.classList.contains('me'), cells: [...li.querySelectorAll('.c')].map(e => e.textContent) }))"
)


@pytest.mark.django_db(transaction=True)
def test_four_figures_at_most_are_chosen_in_appearance(page: Page, live_server):
    # FR-714-002/003/004: the frame in Appearance, power and the time gap ticked for a rider who never chose
    page.set_viewport_size({"width": 1280, "height": 900})
    _trainer_in_its_menu(page, live_server)
    box = page.locator("#boardFields")
    ticked = "[...document.querySelectorAll('#boardFields input:checked')].map(i => i.dataset.board)"
    assert page.evaluate(ticked) == ["power", "gapT"]
    box.locator("input[data-board='wkg']").check()
    box.locator("input[data-board='hr']").check()
    assert page.evaluate(ticked) == ["power", "wkg", "gapT", "hr"]
    # four ticked: the others cannot be until one is unticked
    assert box.locator("input:not(:checked)").evaluate_all("l => l.every(i => i.disabled)")
    box.locator("input[data-board='gapT']").uncheck()
    assert box.locator("input:not(:checked)").evaluate_all("l => l.every(i => !i.disabled)")
    box.locator("select[data-board-avg='power']").select_option("10")
    assert page.evaluate("[settings.board.fields.wkg, settings.board.fields.gapT, settings.board.avg.power]") == [
        True,
        False,
        10,
    ]


@pytest.mark.django_db(transaction=True)
def test_the_columns_follow_the_figures_order_under_their_units(page: Page, live_server):
    # FR-714-001/005: ticked in any order, drawn in the figures' order; the own row's gaps and height empty; a bot has
    # no pulse, a dash in its place
    _race_with_bots(page, live_server, board={"fields": {"hr": True, "power": True, "height": True, "gapT": True}})
    assert page.evaluate(_HEADS) == page.evaluate("[t('u.w'), t('u.s'), t('u.m'), t('u.bpm')]")
    # at 1280 px four columns leave each name room for several letters
    names = page.evaluate("[...document.querySelectorAll('#boardList li:not(.units) .nm')].map(e => e.clientWidth)")
    assert min(names) >= 60, names
    rows = page.evaluate(_ROWS)
    mine = next(r for r in rows if r["me"])
    assert mine["cells"][1:3] == ["", ""], mine
    assert all(r["cells"][3] == "\u2014" and r["cells"][0] == "210" for r in rows if not r["me"]), rows


@pytest.mark.django_db(transaction=True)
def test_a_narrow_layout_shows_the_first_three_ticked(page: Page, live_server):
    # FR-714-003: 760 px and less, the first three of the four in the figures' order
    board = {"fields": {"hr": True, "power": True, "height": True, "gapT": True}}
    _race_with_bots(page, live_server, size=(720, 900), board=board)
    assert page.evaluate(_HEADS) == page.evaluate("[t('u.w'), t('u.s'), t('u.m')]")
    spilled = page.evaluate(
        "[...document.querySelectorAll('#boardList li')].filter(li => li.scrollWidth > li.clientWidth).length"
    )
    assert spilled == 0


@pytest.mark.django_db(transaction=True)
def test_an_average_is_of_the_last_seconds_since_the_rider_came_near(page: Page, live_server):
    # FR-714-006: the samples a rider has given since they came near, the last 3, 10 or 30 s of them
    _trainer_in_its_menu(page, live_server)
    means = page.evaluate(
        """() => {
            const list = [{ t: 0, power: 100 }, { t: 4000, power: 200 }, { t: 9000, power: 300 },
                          { t: 9800, power: null }];
            return [boardMean(list, 'power', 3, 10000), boardMean(list, 'power', 10, 10000),
                    boardMean(list, 'power', 30, 10000), boardMean([], 'power', 10, 10000)];
        }"""
    )
    assert means == [300, 200, 200, None], means


@pytest.mark.django_db(transaction=True)
def test_the_page_sends_its_w_per_kg_and_never_the_weight(page: Page, live_server):
    # FR-714-008: the power over the rider's own weight goes with the presence, to a tenth, over the weight to an even
    # kilogram -- 75.3 kg goes as 76 --, the weight itself never; the rider's own row shows what the others get (review)
    _race_with_bots(page, live_server, board={"fields": {"power": True, "wkg": True}})
    sent = page.evaluate(
        """() => { settings.mass = 75.3; let body = null;
            Site.post = async (url, b) => { if (url.startsWith('/presence')) body = b; return new Promise(() => {}); };
            MP.status = 'on'; MP.busy = false; MP.lastInp = { P: 200, cad: 90 }; mpPoll(); return body; }"""
    )
    assert sent["w_per_kg"] == 2.6 and sent["cadence_rpm"] == 90, sent
    assert not [k for k in sent if "mass" in k or "weight" in k], sent
    # no cadence read: none goes, not 0 -- the others saw 0 where the rider saw a dash (review)
    none = page.evaluate(
        """() => { let body = null;
            Site.post = async (url, b) => { if (url.startsWith('/presence')) body = b; return new Promise(() => {}); };
            MP.busy = false; MP.lastInp = { P: 200 }; mpPoll(); return body.cadence_rpm; }"""
    )
    assert none is None, none
    assert sent["cda"] == round(sent["cda"], 2), sent  # to a thousandth, beside the height, it told the weight (review)
    # and of the weight to an even kilogram, as the W/kg: two weights in one such band send one drag area (review)
    cdas = page.evaluate(
        "() => [73.2, 74.8, 75.2].map(kg => { settings.mass = kg; settings.height = 175; return mpCda(); })"
    )
    assert cdas[0] == cdas[1] and cdas[1] != cdas[2], cdas
    own = page.evaluate(
        """() => { updateHUD(Object.assign(readInput(), { P: 200 }), 0);
            return [...document.querySelectorAll('#boardList li.me .c')].map(e => e.textContent); }"""
    )
    assert own == ["200", "2.6"], own
    assert page.evaluate("() => { settings.mass = 64; return [mpWkg({ P: 200 }), mpWkg({})]; }") == [3.1, 0]


@pytest.mark.django_db(transaction=True)
def test_a_bib_is_shown_as_its_text_never_as_markup(page: Page, live_server):
    # (review) a bib is what an event's start list gave a rider: one holding a tag was put into the table as markup
    _race_with_bots(page, live_server, board={"fields": {"power": True, "bib": True}})
    cells = page.evaluate(
        """() => { bots[0].bib = '<b>7</b>'; updateHUD(readInput(), 0);
            return [[...document.querySelectorAll('#boardList b')].length,
                    [...document.querySelectorAll('#boardList li:not(.units) .c')].map(e => e.textContent)]; }"""
    )
    assert cells[0] == 0 and "<b>7</b>" in cells[1], cells


@pytest.mark.django_db(transaction=True)
def test_the_table_always_keeps_a_column(page: Page, live_server):
    # (review) unticking every figure left a table of no column, its rows falling apart: the last one ticked stays, and
    # a choice of none kept in the account is the default's
    _race_with_bots(page, live_server, board={"fields": {}})
    assert page.evaluate(_HEADS) == page.evaluate("[t('u.w'), t('u.s')]")
    page.evaluate("() => { settings.board = { fields: { cad: true } }; renderBoardFields(); }")
    assert page.locator("#boardFields input[data-board='cad']").is_disabled()


@pytest.mark.django_db(transaction=True)
def test_a_time_trial_shows_no_place_by_the_road(page: Page, live_server):
    # (review) its riders start apart: the one ahead on the road need not be ahead on time
    _race_with_bots(page, live_server, board={"fields": {"power": True, "place": True}})
    places = "[...document.querySelectorAll('#boardList li:not(.units) .c:nth-child(4)')].map(e => e.textContent)"
    assert sorted(page.evaluate(places)) == ["1", "2", "3", "4"]
    assert _places_in(page, {"race": {"mode": "itt"}}) == ["\u2014"] * 4
    assert _places_in(page, {"kind": "ride"}) == ["\u2014"] * 4  # a ride together names no winner either


def _places_in(page: Page, group: dict) -> list[str]:
    return page.evaluate(
        """group => { const was = groupRide; groupRide = group;
            try { updateHUD(readInput(), 0); } finally { groupRide = was; }
            const cells = document.querySelectorAll('#boardList li:not(.units) .c:nth-child(4)');
            return [...cells].map(e => e.textContent); }""",
        group,
    )


@pytest.mark.django_db(transaction=True)
def test_a_desktop_under_1280_px_shows_three_columns_with_room_for_the_names(page: Page, live_server):
    # (review) at 1200 x 720 the table is kept off the plates in the middle: four columns left a name its ellipsis
    board = {"fields": {"power": True, "speed": True, "cad": True, "bib": True}}
    _race_with_bots(page, live_server, size=(1200, 720), lang="kk", board=board)
    assert len(page.evaluate(_HEADS)) == 3
    names = page.evaluate("[...document.querySelectorAll('#boardList li:not(.units) .nm')].map(e => e.clientWidth)")
    assert min(names) >= 60, names


@pytest.mark.django_db(transaction=True)
def test_the_vertical_speed_signs_as_the_gaps_do(page: Page, live_server):
    # (review) a descent printed a hyphen beside the gaps' minus signs
    _race_with_bots(page, live_server, board={"fields": {"power": True, "vspeed": True}})
    cells = page.evaluate(
        """() => { const was = gradeAt; gradeAt = () => -0.02;
            try { updateHUD(readInput(), 0); } finally { gradeAt = was; }
            const cells = document.querySelectorAll('#boardList li:not(.units) .c:nth-child(4)');
            return [...cells].map(e => e.textContent); }"""
    )
    assert "\u2212720" in cells, cells  # 10 m/s down a 2% grade: 720 m an hour


@pytest.mark.django_db(transaction=True)
def test_one_figure_keeps_the_table_s_size(page: Page, live_server):
    # (review) one figure ticked made the desktop's words larger and the table wider than with two
    _race_with_bots(page, live_server, size=(1920, 1080), board={"fields": {"power": True}})
    size = page.evaluate("parseFloat(getComputedStyle(document.querySelector('#board')).fontSize)")
    box = page.locator("#board").bounding_box()
    assert box is not None and size == 20 and box["width"] <= 360, (size, box)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("figures", [2, 4])
def test_at_1200_by_720_the_table_with_its_units_keeps_clear_of_the_panels(page: Page, live_server, figures):
    # (review) the units' row made the table taller: at 1200 x 720 it reached the demo's panel
    board = None if figures == 2 else {"fields": {"power": True, "wkg": True, "gapT": True, "hr": True}}
    _race_with_bots(page, live_server, size=(1200, 720), board=board)
    page.evaluate("() => { bots.forEach((b, i) => { b.s = me.s + (i - 1) * 25; }); updateHUD(readInput(), 0); }")
    board_box = page.locator("#board").bounding_box()
    assert board_box is not None
    for other in ("#hudTop", ".mapcard", "#demo"):
        box = page.locator(other).first.bounding_box()
        assert box is None or not _intersect(board_box, box), (other, board_box, box)
    assert board_box["y"] + board_box["height"] <= 720


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [1200, 1280])
def test_on_a_low_desktop_a_kids_route_s_table_keeps_clear_of_the_demo_s_panel(page: Page, live_server, width):
    # (audit, 2026-12-24) its card is two lines taller, the stars' and the wind's: seven riders ran 38 px under it
    page.set_viewport_size({"width": width, "height": 720})
    _trainer_in_its_menu(page, live_server, lang="ru")
    page.evaluate("() => { pickRoute('candy-kingdom'); settings.wind = { on: true, from: 90, ms: 5 }; renderWind(); }")
    page.click("#modeSeg [data-mode='race']")
    page.select_option("#bots", "10")
    page.evaluate("startRace()")
    page.wait_for_function("phase === 'countdown' && bots.length === 10", polling=100)
    page.evaluate(
        """() => { phase = 'race'; cdT = -1; bots.forEach((b, i) => { b.s = me.s + (i - 5) * 20; b.v = 10; });
                   drawFrame(100); updateHUD(readInput(), 0); }"""
    )
    board, demo = page.locator("#board").bounding_box(), page.locator("#demo").bounding_box()
    assert board and demo and page.locator("#hudWind").is_visible()
    assert page.locator("#boardList li:not(.units)").count() == 7
    assert not _intersect(board, demo), (board, demo)


@pytest.mark.django_db(transaction=True)
def test_another_member_s_ridden_is_theirs_from_their_own_start(page: Page, live_server):
    # (review) a member who started elsewhere was shown the distance from this rider's start
    _race_with_bots(page, live_server, board={"fields": {"power": True, "ridden": True}})
    cells = page.evaluate(
        """() => { bots[0].remote = true; bots[0].riddenM = 4321; bots[1].remote = true; bots[1].riddenM = null;
            updateHUD(readInput(), 0);
            const rows = [...document.querySelectorAll('#boardList li:not(.units)')];
            const of = b => rows.find(li => li.querySelector('.nm').textContent === b.name)
                .querySelector('.c:nth-child(4)').textContent;
            return [of(bots[0]), of(bots[1])]; }"""
    )
    assert cells == ["4.3", "\u2014"], cells  # an older page sends none


@pytest.mark.django_db(transaction=True)
def test_another_category_s_rider_shows_no_distance_to_this_rider_s_finish(page: Page, live_server):
    # (review) the finish is where this rider's laps end: a rider of another category may ride other laps
    _race_with_bots(page, live_server, board={"fields": {"power": True, "toFinish": True}})
    cells = page.evaluate(
        """() => { me.group = 'M'; bots[0].remote = true; bots[0].group = 'W';
            bots[1].remote = true; bots[1].group = 'M';
            updateHUD(readInput(), 0);
            const rows = [...document.querySelectorAll('#boardList li:not(.units)')];
            const of = b => rows.find(li => li.querySelector('.nm').textContent === b.name)
                .querySelector('.c:nth-child(4)').textContent;
            return [of(bots[0]), of(bots[1])]; }"""
    )
    assert cells[0] == "\u2014" and cells[1] != "\u2014", cells


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("size", [(1366, 657), (1280, 600)])
def test_a_line_said_on_a_low_screen_keeps_clear_of_a_four_figure_table(page: Page, live_server, size):
    # (review) under 720 px tall the table keeps its 236 px and more with each figure: a long line ran into its rows
    board = {"fields": {"power": True, "wkg": True, "gapT": True, "hr": True}}
    _race_with_bots(page, live_server, size=size, lang="kk", board=board)
    page.evaluate(
        """() => { bots.forEach((b, i) => { b.s = me.s + (i - 1) * 25; }); updateHUD(readInput(), 0);
            toast(t('bt.trainerNoCtrl'), 8); }"""
    )
    expect(page.locator("#toast.show")).to_be_visible()
    board_box, line = page.locator("#board").bounding_box(), page.locator("#toast").bounding_box()
    assert board_box is not None and line is not None
    assert not _intersect(board_box, line), (board_box, line)


@pytest.mark.django_db(transaction=True)
def test_place_counts_this_rider_s_own_category(page: Page, live_server):
    # (review) categories ride in waves: a leading woman behind the men's earlier wave read 4th
    _race_with_bots(page, live_server, board={"fields": {"power": True, "place": True}})
    places = page.evaluate(
        """() => { me.group = 'W';
            bots.forEach(b => { b.remote = true; });
            bots[2].s = me.s + 20; bots[2].group = 'M'; bots[1].s = me.s + 10; bots[1].group = 'W';
            bots[0].s = me.s - 20; bots[0].group = 'W';
            updateHUD(readInput(), 0);
            const rows = [...document.querySelectorAll('#boardList li:not(.units)')];
            const of = r => rows.find(li => li.querySelector('.nm').textContent === r.name)
                .querySelector('.c:nth-child(4)').textContent;
            return [of(bots[2]), of(bots[1]), of(me), of(bots[0])]; }"""
    )
    assert places == ["\u2014", "1", "2", "3"], places


@pytest.mark.django_db(transaction=True)
def test_riders_home_in_one_time_share_the_place_as_in_the_results(page: Page, live_server):
    _race_with_bots(page, live_server, board={"fields": {"power": True, "place": True}})
    places = page.evaluate(
        """() => { me.finishT = bots[0].finishT = 1000; bots[1].finishT = 1000.1;
            updateHUD(readInput(), 0);
            const cells = document.querySelectorAll('#boardList li:not(.units) .c:nth-child(4)');
            return [...cells].map(e => e.textContent); }"""
    )
    assert places == ["1", "1", "3", "4"], places


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("size", [(1024, 768), (1280, 800), (1440, 900)])
def test_without_subgrid_the_table_s_figures_stay_apart_and_in_line(page: Page, live_server, size):
    # (review) a browser without subgrid lays each row out alone: its fallback is put in force here as such a browser
    # would have it, the page's own rules for it taken out of their @supports; the names keep room (review: a letter at
    # 1280 x 800 with four figures)
    board = {"fields": {"power": True, "wkg": True, "gapT": True, "hr": True}}
    _race_with_bots(page, live_server, size=size, lang="kk", board=board)
    columns, names = page.evaluate(
        """() => { const rule = [...document.styleSheets].flatMap(s => { try { return [...s.cssRules]; } catch (e) {
                return []; } }).find(r => r instanceof CSSSupportsRule && r.conditionText.includes('subgrid'));
            const style = document.createElement('style');
            style.textContent = [...rule.cssRules].map(r => r.cssText).join('\\n'); document.head.append(style);
            bots.forEach(b => { b.remote = true; b.wkgNow = 2.8; b.hrNow = 150; });
            updateHUD(readInput(), 0);
            const ed = c => { const b = c.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.right)]; };
            const rows = [...document.querySelectorAll('#boardList li')];
            return [rows.map(li => [...li.querySelectorAll('.c')].map(ed)),
                    [...document.querySelectorAll('#boardList .nm')].map(e => e.getBoundingClientRect().width)]; }"""
    )
    assert len(columns) >= 4, columns
    for row in columns:
        assert len(row) == 4, columns
        assert all(row[i + 1][0] - row[i][1] >= 6 for i in range(3)), columns  # apart
    assert all(abs(row[i][1] - columns[0][i][1]) <= 1 for row in columns for i in range(4)), columns  # in line
    assert min(names) >= 40, names


@pytest.mark.django_db(transaction=True)
def test_a_figure_shown_as_its_average_is_the_mean_of_the_rider_s_last_seconds(page: Page, live_server):
    # FR-714-006 (review: only a list made by hand was averaged): power chosen as its 10 s average shows the mean of
    # what the rider rode since they came near, not the power now
    _race_with_bots(page, live_server, board={"fields": {"power": True}, "avg": {"power": 10}})
    shown = page.evaluate(
        """() => { const real = performance.now; let at = real.call(performance); performance.now = () => at;
            try {
                boardSamples.clear();
                for (const P of [100, 200, 300]) { bots[0].P = P; updateHUD(readInput(), 0); at += 1000; }
                const rows = [...document.querySelectorAll('#boardList li:not(.units)')];
                const row = rows.find(li => li.querySelector('.nm').textContent === bots[0].name);
                return row.querySelector('.c').textContent;
            } finally { performance.now = real; } }"""
    )
    assert shown == "200", shown


@pytest.mark.django_db(transaction=True)
def test_a_screen_reader_hears_each_figure_with_its_unit(page: Page, live_server):
    # (review) the units went to the head row, hidden from a screen reader: the cells read bare numbers; one unseen line
    # last in the row says each figure by its name with its unit, the cells as they are -- two of one unit told apart
    _race_with_bots(page, live_server)
    read = page.evaluate(
        """() => { const row = [...document.querySelectorAll('#boardList li:not(.units)')]
                .find(li => li.querySelector('.nm').textContent === bots[0].name);
            return [row.textContent, [...row.querySelectorAll('.c')].map(e => e.textContent),
                    [...row.querySelectorAll('.vh')].map(e => e.getBoundingClientRect().width)]; }"""
    )
    text, cells, widths = read
    assert f"Power {cells[0]} W" in text and f"Time gap {cells[1]} s" in text, read
    assert len(widths) == 1 and widths[0] <= 1, read


# the desktop app's bridge as far as the page asks it before a ride: its calls go to the test's site; a site of the
# night before is played by taking one feature off its answer
_APP = """(behind) => { window.desktop = {
    quality: 'low', siteAddress: location.origin, asset: () => null, expectDevice() {}, onFocus() {},
    guestSettings: async () => null, waitingRides: async () => [],
    site: async ({ method, path, body }) => {
        const headers = { Accept: 'application/json' }, token = document.cookie.match(/(?:^|;\\s*)csrftoken=([^;]+)/);
        if (body) headers['Content-Type'] = 'application/json';
        if (method !== 'GET' && token) headers['X-CSRFToken'] = decodeURIComponent(token[1]);
        const sent = body ? JSON.stringify(body) : undefined;
        const r = await fetch(path, { method, credentials: 'same-origin', headers, body: sent });
        const data = r.status === 204 ? null : await r.json().catch(() => null);
        if (behind && data && Array.isArray(data.features)) {
            data.features = data.features.filter(f => f !== 'nearby_figures');
        }
        return { status: r.status, data };
    } }; }"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("app", ["web", "app-site-current", "app-site-behind"])
def test_an_app_newer_than_its_site_says_others_new_figures_come_with_its_update(page: Page, live_server, app):
    # FR-DSK-007 (review): released at the merge, the app meets a site of the night before, which sends no W/kg, pulse
    # nor metres of other riders: the setup says so once the site has answered, as the app starts -- not before, when
    # it was said on a current site too and never taken back (review) --; a web page never says it
    if app != "web":
        page.add_init_script(f"({_APP})({'true' if app.endswith('behind') else 'false'})")
    _trainer_in_its_menu(page, live_server)
    page.wait_for_function("Records.me !== null", polling=100)
    said = page.evaluate("() => $('#boardBehind').classList.contains('hidden') ? null : $('#boardBehind').textContent")
    assert said == (page.evaluate("t('board.siteBehind')") if app == "app-site-behind" else None), said


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["en", "ru", "kk"])
def test_a_screen_reader_hears_no_word_twice_where_a_figure_s_name_is_its_unit(page: Page, live_server, lang):
    # (review) "W/kg 2.7 W/kg", "Place 1 Place": a head word the name already says is not said again
    _race_with_bots(page, live_server, lang=lang, board={"fields": {"wkg": True, "place": True}})
    said = page.evaluate(
        """() => { const row = [...document.querySelectorAll('#boardList li:not(.units)')]
                .find(li => li.querySelector('.nm').textContent === bots[0].name);
            const cells = [...row.querySelectorAll('.c')].map(e => e.textContent);
            return [row.querySelector('.vh').textContent, cells, t('board.f.wkg'), t('board.f.place')]; }"""
    )
    line, cells, wkg, place = said
    assert line == f"{wkg} {cells[0]}, {place} {cells[1]}", said


@pytest.mark.django_db(transaction=True)
def test_a_rider_s_figures_as_the_site_answers_them_reach_the_table(page: Page, live_server):
    # (review) a rider's W/kg and metres as /presence answers them to another member -- the site's own JSON -- into the
    # table's cells: the names on both sides held by one test; the pulse of a rider of no shared event stays a dash
    import json

    from django.test import Client

    from tests.test_virtual_ride_api import API, _user
    from trainer import protocol

    def member(name):
        client = Client()
        client.force_login(_user(name))
        return client

    anna, boris = member("anna"), member("boris")
    state = {"status": "ride", "route": "center", "mode": "free", "distance_m": 1500}
    figures = {"w_per_kg": 3.4, "heart_rate_bpm": 151, "ridden_m": 4200, "cadence_rpm": None}
    for client, extra in ((anna, figures), (boris, {})):
        sent = client.post(
            f"{API}/presence?protocol={protocol.CURRENT}",
            json.dumps({**state, **extra}),
            content_type="application/json",
        )
        assert sent.status_code == 200, sent.content
    riders = sent.json()["riders"]
    # the four figures side by side, as on a computer: under 761 px the table is built narrow, of the first three
    # (FR-714-003), and a phone under 641 px hides it
    page.set_viewport_size({"width": 1280, "height": 800})
    _trainer_in_its_menu(page, live_server)
    page.evaluate("pickRoute('center')")
    page.evaluate(
        "board => { settings.board = board; renderBoardFields(); }",
        {"fields": {"wkg": True, "cad": True, "hr": True, "ridden": True}},
    )
    page.evaluate("() => { settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    cells = page.evaluate(
        """(riders) => { phase = 'race'; cdT = -5; MP.riders = riders; mpSyncRemotes(); updateHUD(readInput(), 0);
            const rows = [...document.querySelectorAll('#boardList li:not(.units)')];
            const row = rows.find(li => !li.classList.contains('me'));
            return row ? [...row.querySelectorAll('.c')].map(e => e.textContent) : null; }""",
        riders,
    )
    assert cells == ["3.4", "\u2014", "\u2014", "4.2"], (cells, riders)  # no cadence read: a dash, not 0 (review)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("size", [(1280, 800), (1024, 768), (800, 600)])
def test_a_long_bib_is_shortened_and_leaves_the_names_their_room(page: Page, live_server, size):
    # (review) a bib from an event's start list may be 32 characters: it squeezed the names to nothing and ran the cells
    # off the screen; shortened, the table keeps its names and its cells, and a screen reader hears it whole
    board = {"fields": {"power": True, "wkg": True, "gapT": True, "bib": True}}
    _race_with_bots(page, live_server, size=size, lang="ru", board=board)
    seen = page.evaluate(
        """() => { bots[0].bib = 'Elite-M-00123-' + 'X'.repeat(18); updateHUD(readInput(), 0);
            const table = $('#board').getBoundingClientRect();
            const rows = [...document.querySelectorAll('#boardList li:not(.units)')];
            const row = rows.find(li => li.querySelector('.nm').textContent === bots[0].name);
            return { names: rows.map(li => li.querySelector('.nm').getBoundingClientRect().width),
                     out: [...document.querySelectorAll('#boardList .c')]
                         .filter(c => c.getBoundingClientRect().right > table.right + 1).length,
                     said: row.querySelector('.vh').textContent }; }"""
    )
    assert min(seen["names"]) >= 40 and seen["out"] == 0, seen
    assert "Elite-M-00123-" + "X" * 18 in seen["said"], seen


@pytest.mark.django_db(transaction=True)
# a ride together runs as a race with no winner (rideTogether): the one case of a 'race' that takes the nearer way
@pytest.mark.parametrize("mode", ["race", "free", "together"])
def test_a_rider_laps_ahead_and_just_ahead_on_the_road_is_just_ahead_outside_a_race(page: Page, live_server, mode):
    """(the maintainer, 2026-12-23) in a ride of one's own a rider 100 m ahead read +1692 s, the laps between counted.
    A race counts them -- who leads by a lap leads --; any other ride gives the nearer way round the loop, in the table
    -- its order too -- and over the rider alike."""
    _race_with_bots(page, live_server, board={"fields": {"gapT": True, "gapM": True}})
    seen = page.evaluate(
        """mode => {
            if (mode === 'together') { groupRide = { kind: 'ride' }; rideMode = 'race'; } else rideMode = mode;
            const L = world.T.L; me.v = 10;
            // a lap and 100 m ahead, 30 m behind, two laps less 60 m ahead
            [L + 100, -30, 2 * L - 60].forEach((d, i) => { bots[i].s = me.s + d; bots[i].v = 10; });
            try { updateHUD(readInput(), 0); updateTagText(); } finally { groupRide = null; }
            const rows = [...document.querySelectorAll('#boardList li:not(.units)')].map(li => ({
              who: li.classList.contains('me') ? 'me'
                : bots.findIndex(b => b.name === li.querySelector('.nm').textContent),
              cells: [...li.querySelectorAll('.c')].map(e => e.textContent) }));
            return { L, rows, tag: tagEls.find(t => t.b === bots[0]).g.textContent };
        }""",
        mode,
    )
    lap, rows = seen["L"], seen["rows"]
    if mode == "race":
        assert [r["who"] for r in rows] == [2, 0, "me", 1], rows
        assert rows[1]["cells"] == [f"+{round((lap + 100) / 10)}", f"+{round(lap + 100)}"], rows
        assert seen["tag"] == f"+{round((lap + 100) / 10)}"
    else:
        assert [r["who"] for r in rows] == [0, "me", 1, 2], rows
        assert rows[0]["cells"] == ["+10", "+100"], rows
        assert [r["cells"][1] for r in rows[2:]] == ["\u221230", "\u221260"], rows  # behind: a minus sign, as drawn
        assert seen["tag"] == "+10"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("kind", "where"), [("together", 0.25), ("race", 0.0)])
def test_the_profile_strip_shows_a_rider_on_the_lap_or_along_the_race(page: Page, live_server, kind, where):
    """(review) a ride together runs as a race with no finish, its strip one lap: from the second lap on a rider's mark
    stood at the strip's right end, though the table says how near they are. A race ridden to its finish once goes
    along it all: a rider still behind its line is at the strip's start, not wrapped round to its end."""
    _race_with_bots(page, live_server)
    marks = page.evaluate(
        """kind => {
            const L = world.T.L;
            if (kind === 'together') {
              groupRide = { kind: 'ride' }; world.endless = true; world.FIN = world.S0 + L; me.s = world.S0 + L + L / 4;
            } else { world.endless = false; world.FIN = world.S0 + 2 * L; me.s = world.S0 - 19; } // behind the line
            const drawn = [], arc = CanvasRenderingContext2D.prototype.arc;
            CanvasRenderingContext2D.prototype.arc = function (x, y, r, ...rest) {
              if (this.canvas.id === 'profile') drawn.push([x / this.canvas.width, r]);
              return arc.call(this, x, y, r, ...rest);
            };
            try { drawProfile(); } finally { CanvasRenderingContext2D.prototype.arc = arc; groupRide = null; }
            const big = Math.max(...drawn.map(d => d[1]));
            return drawn.filter(d => d[1] === big).map(d => d[0]); // one's own mark, the largest
        }""",
        kind,
    )
    assert marks and abs(marks[0] - where) < 0.02, marks
