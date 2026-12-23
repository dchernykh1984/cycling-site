"""The line said over the road against the Nearby table, the segments' windows, the map card, a workout's list of steps
and the figures and target at the top, at every size the table shows at, with one to four figures, in a race and in a
workout (specs/714-board-fields FR-714-012): one sweep over the whole matrix, so a rule made for one size cannot
move the line onto a panel at another (review, #714: cycles found one size after another, a fix for one breaking the
next)."""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import GEAR_PLAN, _ride_plan, _trainer_in_its_menu
from tests.e2e.test_virtual_ride_segments import _STUBS

_WIDTHS = (641, 761, 768, 800, 1024, 1199, 1200, 1280, 1366, 1600, 1920)
_HEIGHTS = (560, 600, 657, 700, 719, 768, 900)
_SIZES = [(w, h) for w in _WIDTHS for h in _HEIGHTS]
_ALONE = [(761, 600), (800, 600), (1024, 600), (1024, 690), (1280, 609), (1366, 657), (1280, 800), (1920, 900)]
_SEGS = [[11, "Ridden", 800, 1800], [12, "Next", 1700, 2300], [13, "Then", 1900, 2500]]
_FIGURES = ["power", "wkg", "gapT", "hr"]

# for each number of figures: ticked; the windows laid out for the size with no line said (a line said keeps them as
# they were); the table drawn and a long line said; measured at once as the page's observers measure before the next
# paint (js/board.js boardRoom, js/segments.js --seg-h) -- a 3D frame drawn without a graphics card takes too long to
# wait for at every size --; then whatever the line covers, a box null when its element is not shown. The table comes
# last (FR-714-012): kept at its least, 200 px, beside a window or a workout's list, or under 600 px tall in a workout,
# the line may run over the table's rows, as before -- the table is not counted there
_SWEEP = """({ figures, text, least }) => {
    const box = e => { if (!e) return null; const r = e.getBoundingClientRect();
        return r.width && r.height ? [r.left, r.top, r.right, r.bottom] : null; };
    const hit = (a, c) => !!(a && c && a[0] < c[2] && c[0] < a[2] && a[1] < c[3] && c[1] < a[3]);
    const hud = $('#hud'), out = [], rows = [];
    for (let n = 1; n <= figures.length; n++) {
        settings.board = { fields: Object.fromEntries(figures.slice(0, n).map(k => [k, true])) };
        $('#toast').classList.remove('show');
        updateHUD(readInput(), 0); segHUD(); toast(text, 5);
        boardRoom(); hud.style.setProperty('--seg-h', $('#segBox').offsetHeight + 'px');
        rows.push(hud.classList.contains('seg-many'));
        const line = box($('#toast'));
        if (!line) { out.push([n, 'no line']); continue; }
        const others = { card: $('.mapcard'), top: $('#hudTop'), steps: $('#planList') };
        const floor = line[2] - line[0] < 202, low = innerHeight < 600 && hud.classList.contains('plan-on');
        if (!floor && !low) others.table = $('#board');
        for (const [k, e] of Object.entries(others)) if (hit(line, box(e))) out.push([n, k, line, box(e)]);
        document.querySelectorAll('#segBox .seg-plate:not(.hidden)').forEach(e => {
            if (hit(line, box(e))) out.push([n, 'window', line, box(e)]); });
        const off = line[0] < 0 || line[2] > innerWidth || line[1] < 0 || line[3] > innerHeight;
        if (off) out.push([n, 'off screen', line]);
        if (line[2] - line[0] < least) out.push([n, 'narrow', line]);
        const names = [...document.querySelectorAll('#boardList li:not(.units) .nm')].map(e => box(e));
        if (box($('#board')) && names.some(b => !b || b[2] - b[0] < 30)) out.push([n, 'names squeezed']);
    }
    return { out, rows };
}"""
_TEXT = "() => t('seg.doneFaster', { name: 'Medeu to Shymbulak full climb', t: '3:45', d: '0:12' })"


def _ride(page: Page, live_server, size, segs: int, scenario: str, still: bool = True) -> None:
    """A race with six bots, a workout with six riders near, or either alone, with ``segs`` segments' windows."""
    page.set_viewport_size({"width": size[0], "height": size[1]})
    _trainer_in_its_menu(page, live_server, lang="kk")  # Kazakh: the longest words
    page.evaluate(_STUBS, {"route": "center", "segs": _SEGS[:segs]})
    page.evaluate("pickRoute('center')")
    if segs:
        page.locator("#segOn").check()
    workout = scenario.startswith("plan")
    if workout:
        # sixteen steps: the list reaches down beside the line (review: six never reached it)
        _ride_plan(page, GEAR_PLAN + [GEAR_PLAN[-1]] * 10)
    mode, bots = {"race": ("race", "6"), "free": ("free", "0")}.get(scenario, ("plan", "0"))
    page.evaluate("([mode, bots]) => { settings.mode = mode; $('#bots').value = bots; startRace(); }", [mode, bots])
    page.wait_for_function(f"phase === 'countdown' && Segs.on.length === {segs}", polling=100)
    page.evaluate(
        """(near) => { phase = 'race'; cdT = -5; const m = Segs.on.find(x => x.seg.id === 11);
            if (m) Segs.step(m.s0 - 1, m.s0 + .5, .15, { P: 250 });
            me.s = 1600; if (near) spawnBots(6, 'mid', world.S0);
            bots.forEach((b, i) => { b.s = me.s + (i - 3) * 25; b.v = 10; b.P = 250; });
            for (let i = 0; i < 4; i++) drawFrame(50); }""",
        scenario == "plan",
    )
    if still:  # no more 3D frames: drawn without a graphics card each holds the page for seconds at every size swept
        page.evaluate("() => { window.requestAnimationFrame = () => 0; }")


def _sweep(page: Page, sizes, figures, least: int) -> tuple[list, bool]:
    """Every size in one page, resized in place as a window is: what the line said covers at each, and whether a row
    of windows was ever laid out."""
    text, found, row = page.evaluate(_TEXT), [], False
    for w, h in sizes:
        page.set_viewport_size({"width": w, "height": h})
        seen = page.evaluate(_SWEEP, {"figures": figures, "text": text, "least": least})
        found += [[f"{w}x{h}", *f] for f in seen["out"]]
        row = row or any(seen["rows"])
    return found, row


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("segs", [0, 1, 3], ids=["no-window", "a-window", "windows"])
@pytest.mark.parametrize("scenario", ["race", "plan"])
def test_the_line_said_keeps_clear_of_the_table_at_every_size_and_number_of_figures(
    page: Page, live_server, browser_name: str, scenario, segs
):
    if browser_name != "chromium":
        pytest.skip("the sweep runs once, in Chromium; each browser's own layout tests sample it")
    _ride(page, live_server, _SIZES[0], segs, scenario)
    found, row = _sweep(page, _SIZES, _FIGURES, 110)
    assert found == [], found
    assert row == (segs > 1)  # a row of windows where there is room for one (review: it was never laid out)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("segs", [1, 3], ids=["a-window", "windows"])
@pytest.mark.parametrize("scenario", ["free", "plan-alone"])
def test_alone_the_line_said_keeps_the_room_it_had_with_no_table(
    page: Page, live_server, browser_name: str, scenario, segs
):
    # with no rider near, no table: the line keeps the room it had before the table could be wider (review, #714: it was
    # narrowed as if the table were there, 54 px at 800 x 600), right of a workout's list of steps
    if browser_name != "chromium":
        pytest.skip("the sweep runs once, in Chromium; each browser's own layout tests sample it")
    _ride(page, live_server, _ALONE[0], segs, scenario)
    found, _ = _sweep(page, _ALONE, _FIGURES[:1], 200)
    assert found == [], found


@pytest.mark.django_db(transaction=True)
def test_the_table_s_room_is_measured_as_its_figures_change(page: Page, live_server):
    # the line said keeps clear of the table by its room as the page measures it: the table's width and 12 px either
    # side, none while it is hidden (js/board.js boardRoom, its ResizeObserver, which runs before the page's next paint)
    _ride(page, live_server, (1024, 600), 0, "race")
    room = "() => getComputedStyle($('#hud')).getPropertyValue('--board-room').trim()"
    width = "() => $('#board').getBoundingClientRect().width"
    measured = f"() => ({room})() === Math.ceil(({width})()) + 24 + 'px'"
    page.evaluate("() => { settings.board = { fields: { power: true } }; updateHUD(readInput(), 0); }")
    page.wait_for_function(measured, polling=100)
    one = page.evaluate(width)
    four = "{ power: true, wkg: true, gapT: true, hr: true }"
    page.evaluate(f"() => {{ settings.board = {{ fields: {four} }}; updateHUD(readInput(), 0); }}")
    page.wait_for_function(f"() => ({width})() > {one} && ({measured})()", polling=100)
    page.evaluate("() => { bots.length = 0; updateHUD(readInput(), 0); }")
    page.wait_for_function(f"() => ({room})() === '0px'", polling=100)
