"""The riders nearby, in the ride's table: each with the gap to this rider and the power they ride at now."""

import re

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu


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
