"""The line said over the road against the Nearby table, the segments' windows, the map card and the figures at the top,
at every size the table shows at, with one to four figures (specs/714-board-fields): one sweep over the whole matrix, so
a rule made for one size cannot move the line onto the table at another (review, #714: five cycles found one size after
another, a fix for one breaking the next)."""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _trainer_in_its_menu
from tests.e2e.test_virtual_ride_segments import _STUBS

_WIDTHS = (641, 761, 768, 800, 1024, 1199, 1200, 1280, 1366, 1600, 1920)
_HEIGHTS = (600, 657, 700, 719, 768, 900)  # under 600 px a window and the table leave the line what room is left
_SIZES = [(w, h) for w in _WIDTHS for h in _HEIGHTS]
_ALONE = [(761, 600), (800, 600), (1024, 600), (1024, 690), (1280, 657), (1366, 657), (1280, 800), (1920, 900)]
_SEGS = [[11, "Ridden", 800, 1800], [12, "Next", 1700, 2300], [13, "Then", 1900, 2500]]
_FIGURES = ["power", "wkg", "gapT", "hr"]

# for each number of figures: ticked, drawn and a long line said, measured at once as the page's observers measure
# before the next paint (js/board.js boardRoom, js/segments.js --seg-h) -- a 3D frame drawn without a graphics card
# takes too long to wait for at every size -- then whatever the line covers; a box is null when its element is not shown
_SWEEP = """({ figures, text, least }) => {
    const box = e => { if (!e) return null; const r = e.getBoundingClientRect();
        return r.width && r.height ? [r.left, r.top, r.right, r.bottom] : null; };
    const hit = (a, c) => !!(a && c && a[0] < c[2] && c[0] < a[2] && a[1] < c[3] && c[1] < a[3]);
    const out = [];
    for (let n = 1; n <= figures.length; n++) {
        settings.board = { fields: Object.fromEntries(figures.slice(0, n).map(k => [k, true])) };
        updateHUD(readInput(), 0); segHUD(); toast(text, 5);
        boardRoom(); $('#hud').style.setProperty('--seg-h', $('#segBox').offsetHeight + 'px');
        const line = box($('#toast'));
        if (!line) { out.push([n, 'no line']); continue; }
        const others = { table: $('#board'), card: $('.mapcard'), top: $('#hudTop') };
        for (const [k, e] of Object.entries(others)) if (hit(line, box(e))) out.push([n, k, line, box(e)]);
        document.querySelectorAll('#segBox .seg-plate:not(.hidden)').forEach(e => {
            if (hit(line, box(e))) out.push([n, 'window', line, box(e)]); });
        const off = line[0] < 0 || line[2] > innerWidth || line[1] < 0 || line[3] > innerHeight;
        if (off) out.push([n, 'off screen', line]);
        if (line[2] - line[0] < least) out.push([n, 'narrow', line]);
        const names = [...document.querySelectorAll('#boardList li:not(.units) .nm')].map(e => box(e));
        if (box($('#board')) && names.some(b => !b || b[2] - b[0] < 30)) out.push([n, 'names squeezed']);
    }
    return out;
}"""
_TEXT = "() => t('seg.doneFaster', { name: 'Medeu to Shymbulak full climb', t: '3:45', d: '0:12' })"


def _ride(page: Page, live_server, size, segs: int, mode: str, bots: str, still: bool = True) -> None:
    page.set_viewport_size({"width": size[0], "height": size[1]})
    _trainer_in_its_menu(page, live_server, lang="kk")  # Kazakh: the longest words
    page.evaluate(_STUBS, {"route": "center", "segs": _SEGS[:segs]})
    page.evaluate("pickRoute('center')")
    if segs:
        page.locator("#segOn").check()
    page.evaluate("([mode, bots]) => { settings.mode = mode; $('#bots').value = bots; startRace(); }", [mode, bots])
    page.wait_for_function(f"phase === 'countdown' && Segs.on.length === {segs}", polling=100)
    page.evaluate(
        """() => { phase = 'race'; cdT = -5; const m = Segs.on.find(x => x.seg.id === 11);
            if (m) Segs.step(m.s0 - 1, m.s0 + .5, .15, { P: 250 });
            me.s = 1600; for (let i = 0; i < 4; i++) drawFrame(50); }"""
    )
    if still:  # no more 3D frames: drawn without a graphics card each holds the page for seconds at every size swept
        page.evaluate("() => { window.requestAnimationFrame = () => 0; }")


def _sweep(page: Page, sizes, figures, least: int) -> list:
    """Every size in one page, resized in place as a window is: what the line said covers at each."""
    text, found = page.evaluate(_TEXT), []
    for w, h in sizes:
        page.set_viewport_size({"width": w, "height": h})
        found += [[f"{w}x{h}", *f] for f in page.evaluate(_SWEEP, {"figures": figures, "text": text, "least": least})]
    return found


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("segs", [0, 1, 3], ids=["no-window", "a-window", "windows"])
def test_the_line_said_keeps_clear_of_the_table_at_every_size_and_number_of_figures(
    page: Page, live_server, browser_name: str, segs
):
    if browser_name != "chromium":
        pytest.skip("the sweep runs once, in Chromium; each browser's own layout tests sample it")
    _ride(page, live_server, _SIZES[0], segs, "race", "6")
    found = _sweep(page, _SIZES, _FIGURES, 120)
    assert found == [], found


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("segs", [1, 3], ids=["a-window", "windows"])
def test_alone_the_line_said_keeps_the_room_it_had_with_no_table(page: Page, live_server, browser_name: str, segs):
    # with no rider near, no table: the line keeps the room it had before the table could be wider (review, #714: it was
    # narrowed as if the table were there, 54 px at 800 x 600)
    if browser_name != "chromium":
        pytest.skip("the sweep runs once, in Chromium; each browser's own layout tests sample it")
    _ride(page, live_server, _ALONE[0], segs, "free", "0")
    found = _sweep(page, _ALONE, _FIGURES[:1], 300)
    assert found == [], found


@pytest.mark.django_db(transaction=True)
def test_the_table_s_room_is_measured_as_its_figures_change(page: Page, live_server):
    # the line said keeps clear of the table by its room as the page measures it: the table's width and 12 px either
    # side, none while it is hidden (js/board.js boardRoom, its ResizeObserver, which runs before the page's next paint)
    _ride(page, live_server, (1024, 600), 0, "race", "6")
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
