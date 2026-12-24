"""Every field of the virtual ride's setup and its windows looks alike -- a dropdown, a number, a date or a time,
wherever it stands (the maintainer, 2026-12-23: the Nearby table's figures and a group ride's fields had looks of
their own, the table's the browser's) -- and is tall enough to tap where a finger taps (the interface's rule 9)."""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _trainer_in_its_menu
from tests.e2e.test_virtual_ride_sources import TRAINER_AND_METER, _with

# every part of the setup and its windows shown -- the desktop app's own graphics in Appearance too, drawn by the same
# rules --, then each field's look and height, and whether a finger taps here
_FIELDS = """() => {
  document.querySelectorAll('.hidden').forEach(e => { if (!e.closest('#hud')) e.classList.remove('hidden'); });
  const kinds = 'select, input:not([type=checkbox]):not([type=radio]):not([type=range])'
    + ':not([type=hidden]):not([type=file])';
  return [...document.querySelectorAll(kinds)].filter(e => e.getBoundingClientRect().width && !e.closest('#hud'))
    .map(e => { const c = getComputedStyle(e);
      return { field: e.id || e.parentElement.className, height: e.getBoundingClientRect().height, disabled: e.disabled,
        look: [c.borderTopLeftRadius, c.borderTopWidth, c.borderTopStyle, c.borderTopColor, c.backgroundColor, c.color,
               c.paddingLeft, c.paddingTop, c.fontSize].join(' ') }; });
}"""


@pytest.mark.django_db(transaction=True)
def test_every_field_of_the_setup_looks_alike_and_is_tall_enough_to_tap(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _with(page, TRAINER_AND_METER)  # the devices' readings, with their own dropdowns
    # the Nearby table's figures, one ticked: its box out of use (the table keeps a column), the others' averages too
    page.evaluate("settings.board = { fields: { power: true } }; renderBoardFields()")
    fields = page.evaluate(_FIELDS)
    looks = {f["look"] for f in fields}
    assert len(fields) > 40 and len(looks) == 1, {
        look: [f["field"] for f in fields if f["look"] == look] for look in looks
    }
    assert any(f["disabled"] for f in fields)  # one out of use looks as the others, only fainter
    # fainter a field alone: a box out of use -- the Nearby table's last ticked figure -- keeps the browser's own look
    faint = page.evaluate(
        """() => [...document.querySelectorAll('#menu :is(input, select):disabled')]
          .filter(e => e.getBoundingClientRect().width)
          .map(e => ({ field: e.id || e.parentElement.className, box: ['checkbox', 'radio', 'range'].includes(e.type),
                       opacity: +getComputedStyle(e).opacity }))"""
    )
    assert any(f["box"] for f in faint) and any(not f["box"] for f in faint), faint
    assert all((f["opacity"] == 1) == f["box"] for f in faint), faint
    touch = page.evaluate("matchMedia('(pointer: coarse)').matches")
    # a finger's 44 (the interface's rule 9); under a mouse the page's own 37, the maintainer's choice (2026-12-23)
    low = [(f["field"], f["height"]) for f in fields if f["height"] < (44 if touch else 37) - 0.5]
    assert not low, (touch, low)


# each dropdown's box for its words and, where the page draws the arrow itself (WebKit's), the arrow's box; and the
# Nearby table's dropdowns, as wide as their choices, against their longest choice measured in their own font
_DROPDOWNS = """() => {
  document.querySelectorAll('.hidden').forEach(e => { if (!e.closest('#hud')) e.classList.remove('hidden'); });
  const pen = document.createElement('canvas').getContext('2d');
  return [...document.querySelectorAll('select')].filter(s => s.getBoundingClientRect().width && !s.closest('#hud'))
    .map(s => { const c = getComputedStyle(s); pen.font = c.font;
      const own = c.appearance === 'none' || c.webkitAppearance === 'none';
      const at = /(?:right\\s+|100% - )([\\d.]+)px/.exec(c.backgroundPositionX || c.backgroundPosition);
      return { field: s.id || s.parentElement.className, own, board: !!s.closest('.board-field'),
        wordsEnd: s.clientWidth - parseFloat(c.paddingRight),
        arrowStart: own ? s.clientWidth - (at ? parseFloat(at[1]) : NaN) - parseFloat(c.backgroundSize) : null,
        longest: parseFloat(c.paddingLeft) + Math.max(...[...s.options].map(o => pen.measureText(o.text).width)) }; });
}"""


@pytest.mark.django_db(transaction=True)
def test_the_nearby_table_s_dropdowns_show_their_longest_choice_whole(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate("renderBoardFields()")
    board = [d for d in page.evaluate(_DROPDOWNS) if d["board"]]
    assert board
    cut = [d for d in board if not d["longest"] <= d["wordsEnd"] + 0.5]
    assert not cut, cut


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_the_rivals_level_the_cadence_s_speed_and_the_app_s_graphics_read_whole(page: Page, live_server, lang):
    # (audit, 2026-12-24) the level the page opens on was cut -- "Medium, 2.5-3.2 W..." -- as were both others' words
    _trainer_in_its_menu(page, live_server, lang)
    cut = page.evaluate(
        """() => ['level', 'cadSpeed', 'quality'].filter(id => {
          const s = document.getElementById(id);
          for (let e = s; e; e = e.parentElement) e.classList.remove('hidden');
          const free = s.cloneNode(true); // as wide as its longest choice asks
          free.style.cssText = 'position:absolute;width:auto;max-width:none'; s.after(free);
          const cut = !s.offsetWidth || free.offsetWidth > s.offsetWidth;
          free.remove();
          return cut;
        })"""
    )
    assert not cut, cut


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_a_route_s_card_and_a_section_s_name_keep_their_lines_together(page: Page, live_server, lang):
    # (audit, 2026-12-24) beside a taller card three lines stood 100 px apart, a figure ended one line and its unit
    # began the next, and a section's name of two lines was centred
    page.set_viewport_size({"width": 1280, "height": 800})
    _trainer_in_its_menu(page, live_server, lang)
    cards = page.evaluate(
        """() => [...document.querySelectorAll('.route')].filter(r => r.offsetHeight).map(r => {
          const words = c => { const all = document.createRange(); all.selectNodeContents(c);
            return all.getBoundingClientRect(); };
          const lines = [...r.children].map(words).filter(b => b.height);
          lines.sort((a, b) => a.top - b.top);
          let end = lines[0].bottom, apart = 0;
          for (const b of lines) { apart = Math.max(apart, b.top - end); end = Math.max(end, b.bottom); }
          return apart;
        })"""
    )
    assert len(cards) > 2 and max(cards) <= 12, cards
    figures = page.evaluate("t('route.meta', { d: '25,5', g: '737' })")
    assert "25,5\u00a0" in figures and "737\u00a0" in figures, figures
    page.set_viewport_size({"width": 360, "height": 800})
    lefts = page.evaluate(
        """() => [...document.querySelectorAll('.fold')].filter(f => f.offsetWidth).map(f => {
          const words = document.createRange(); words.selectNodeContents(f.lastElementChild || f);
          const at = [...words.getClientRects()].map(b => b.left);
          return Math.max(...at) - Math.min(...at);
        })"""
    )
    assert lefts and max(lefts) <= 1, lefts


@pytest.mark.django_db(transaction=True)
def test_where_the_page_draws_a_dropdown_s_arrow_its_words_stop_short_of_it(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _with(page, TRAINER_AND_METER)
    page.evaluate("renderBoardFields()")
    dropdowns = page.evaluate(_DROPDOWNS)
    if not any(d["own"] for d in dropdowns):
        pytest.skip("this browser draws a dropdown's arrow itself")  # Chromium and Firefox: their arrow, their room
    assert len(dropdowns) > 20 and all(d["own"] for d in dropdowns)
    # WebKit's words ran under the arrow drawn for it (2026-12-23); an arrow the test cannot place fails too (NaN)
    under = [d for d in dropdowns if not d["wordsEnd"] <= d["arrowStart"] + 0.5]
    assert not under, under


# the arrow's colour, read from the picture the page draws it with, against the dropdown's own background: WCAG's ratio
_ARROW_CONTRAST = """() => {
  const lum = rgb => {
    const c = rgb.map(v => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
  };
  const s = document.querySelector('.board-field select'), c = getComputedStyle(s);
  const hex = /stroke='(?:%23|#)([0-9a-fA-F]{6})'/.exec(decodeURIComponent(c.backgroundImage));
  const ink = hex ? [0, 2, 4].map(i => parseInt(hex[1].slice(i, i + 2), 16)) : null;
  const back = c.backgroundColor.match(/[\\d.]+/g).slice(0, 3).map(Number);
  if (!ink) return null;
  const [a, b] = [lum(ink), lum(back)].sort((x, y) => y - x);
  return (a + 0.05) / (b + 0.05);
}"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_arrow_the_page_draws_stands_out_from_its_dropdown(page: Page, live_server, theme):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(f"document.documentElement.dataset.theme = '{theme}'; renderBoardFields()")
    ratio = page.evaluate(_ARROW_CONTRAST)
    if ratio is None:
        pytest.skip("this browser draws a dropdown's arrow itself")
    assert ratio >= 3, ratio  # the one mark that shows a dropdown: 3:1, the interface's rule 11 (WCAG 1.4.11)
