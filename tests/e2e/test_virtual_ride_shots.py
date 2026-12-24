"""Snapshots (the maintainer, 2026-12-16): the camera button and P take one at once, the ride going on -- the screen as
it is, the scene and everything over it in the ride -- and the ride's results show them, each saved as a file and all of
them together; leaving from the pause with any unsaved asks a second press. They took the photo mode's place."""

import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu
from tests.e2e.test_virtual_ride_hidden import _riding

# a mark over the scene, in the HUD: a picture of the scene's canvas alone would not hold it
_MARK = """() => {
  const m = document.createElement('div'); m.id = 'mark';
  m.style.cssText = 'position:fixed;left:40px;top:150px;width:80px;height:80px;background:#ff00ff;z-index:12';
  $('#hud').append(m);
}"""
# a snapshot's colour at a point of the screen, its picture decoded and scaled as it was taken
_PIXEL = """async ([i, x, y]) => {
  const b = await createImageBitmap(Shots.list[i].blob), c = document.createElement('canvas');
  c.width = b.width; c.height = b.height; const g = c.getContext('2d'); g.drawImage(b, 0, 0);
  const k = b.width / innerWidth;
  return [...g.getImageData(Math.round(x * k), Math.round(y * k), 1, 1).data].slice(0, 3);
}"""

# in the last snapshot, the clear columns between each figure of the ride's bar and the word after it, in screen pixels
_GAPS = """async () => {
  const b = await createImageBitmap(Shots.list[Shots.list.length - 1].blob), c = document.createElement('canvas');
  c.width = b.width; c.height = b.height; const g = c.getContext('2d'); g.drawImage(b, 0, 0);
  const k = b.width / innerWidth, box = e => { const r = document.createRange(); r.selectNodeContents(e);
    return r.getBoundingClientRect(); };
  return [...document.querySelectorAll('.tbar .m')].map(m => {
    const fig = box(m.children[0]), word = box(m.children[1]);
    let run = 0, widest = 0;
    for (let x = Math.round((fig.right - 6) * k); x < (word.left + 10) * k; x++) {
      const d = g.getImageData(x, Math.round(fig.top * k), 1, Math.round(fig.height * k)).data;
      run = d.some((v, i) => i % 4 === 0 && v + d[i + 1] + d[i + 2] > 420) ? 0 : run + 1;
      widest = Math.max(widest, run);
    }
    return widest / k;
  });
}"""


def _snap(page: Page, press=None) -> None:
    taken = page.evaluate("Shots.list.length")
    (press or (lambda: page.locator("#btnPhoto").click()))()
    # the web page draws itself into its picture, a second or so on a runner
    page.wait_for_function(f"Shots.list.length === {taken + 1} && !Shots.busy", polling=100, timeout=60000)


def _results(page: Page) -> None:
    page.locator("#btnPause").click()
    page.locator("#btnFinish").click()
    expect(page.locator("#resM")).to_be_visible(timeout=15000)


@pytest.mark.django_db(transaction=True)
def test_a_snapshot_is_the_screen_as_it_is_taken_at_once_as_the_ride_goes_on(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    page.evaluate(_MARK)
    ridden = page.evaluate("me.s")
    _snap(page)
    _snap(page, lambda: page.keyboard.press("p"))  # P as well, the first one's flash still on: it is not in the second
    page.evaluate("drawFrame(1000)")
    assert page.evaluate("[phase, me.s > " + str(ridden) + "]") == ["race", True]  # nothing stopped for them
    for i in (0, 1):
        r, g, b = page.evaluate(_PIXEL, [i, 80, 190])
        assert r > 200 and g < 70 and b > 200, (i, r, g, b)  # the HUD's mark, JPEG's rounding aside
    expect(page.locator("#shotsN")).to_have_text("2")
    assert page.evaluate("$('#btnPhoto').getAttribute('aria-label') === t('shots.taken', { n: 2 })")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("width", "height"), [(390, 844), (844, 390), (820, 1180)])
def test_a_snapshot_is_taken_on_a_phone_and_a_tablet_too(page: Page, live_server, width, height):
    """(review, 2026-12-24) Their volume is in the menu, which the picture leaves out: looked for, it broke each one."""
    page.set_viewport_size({"width": width, "height": height})
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    _snap(page)
    expect(page.locator("#shotsN")).to_have_text("1")


@pytest.mark.django_db(transaction=True)
def test_a_snapshot_shows_the_ride_s_sliders_and_keeps_the_figures_off_their_words(page: Page, live_server):
    """The page draws itself into the picture: a slider came out a white box, and "0:06" ran into the word after it
    (audit, 2026-12-24)."""
    page.set_viewport_size({"width": 1280, "height": 720})
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    page.evaluate("() => { setDemo(500); $('#musicVol').value = 50; raceT = 600; updateHUD(readInput(), 0); }")
    _snap(page)
    for name in ("#demoP", "#musicVol"):  # the demo's power, and the volume among the ride's controls
        slider = page.locator(name).bounding_box()
        assert slider
        middle = slider["y"] + slider["height"] / 2
        ridden, left = (page.evaluate(_PIXEL, [0, slider["x"] + slider["width"] * k, middle]) for k in (0.25, 0.75))
        assert ridden[0] - ridden[1] > 60, (name, ridden)  # the slider's red, no more on its other side
        assert left[0] - left[1] < 30 and left != [255, 255, 255], (name, left)
    gaps = page.evaluate(_GAPS)
    assert len(gaps) == 4 and min(gaps) >= 3, gaps  # 1-2 where they ran together


@pytest.mark.django_db(transaction=True)
def test_the_results_show_the_snapshots_each_saved_as_a_file_and_all_of_them_one_by_one(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    _snap(page)
    _snap(page)
    _results(page)
    expect(page.locator("#shotList li")).to_have_count(2)
    expect(page.locator("#shotList img").first).to_have_attribute("alt", page.evaluate("t('shots.alt', { n: 1 })"))
    with page.expect_download() as got:
        page.locator("#shotList li").nth(1).locator("button").click()
    assert re.fullmatch(r"virtual-ride-center-\d{8}-\d{4}-02\.jpg", got.value.suggested_filename)
    assert Path(got.value.path()).read_bytes()[:3] == b"\xff\xd8\xff"
    # all of them, where the browser lets no folder be chosen: one by one into its downloads
    page.evaluate("() => { window.showDirectoryPicker = undefined; }")
    names = []
    page.on("download", lambda d: names.append(d.suggested_filename))
    page.locator("#btnShotsAll").click()
    expect(page.locator("#shotsSaid")).to_have_text(page.evaluate("t('shots.saved', { n: 2 })"), timeout=15000)
    assert sorted(names) == sorted(page.evaluate("[shotName(0), shotName(1)]")), names
    # and Strava takes none: where the results say the ride goes there, they say so
    expect(page.locator("#shotsStrava")).to_be_hidden()
    page.evaluate("stravaShow(1, { status: 'done', activity_url: 'https://www.strava.com/activities/1' })")
    expect(page.locator("#shotsStrava")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_all_of_them_go_into_the_folder_chosen_and_a_file_there_keeps_its_name(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    _snap(page)
    _snap(page)
    _results(page)
    # a browser's folder, as Chrome and Edge give one: here a folder of the test's own, one snapshot's name in it
    page.evaluate(
        """() => {
            window.folder = { [shotName(0)]: 1 };
            const missing = () => Object.assign(new Error('none'), { name: 'NotFoundError' });
            window.showDirectoryPicker = async () => ({
                getFileHandle: async (name, o) => {
                    if (!(name in folder) && !(o && o.create)) throw missing();
                    const write = async blob => { folder[name] = blob.size; };
                    return { createWritable: async () => ({ write, close: async () => {} }) };
                },
            });
        }"""
    )
    page.locator("#btnShotsAll").click()
    expect(page.locator("#shotsSaid")).to_have_text(page.evaluate("t('shots.saved', { n: 2 })"), timeout=15000)
    kept = page.evaluate("folder")
    first, second = page.evaluate("[shotName(0), shotName(1)]")
    assert kept[first] == 1  # the file the folder had
    assert kept[first.replace(".jpg", "-2.jpg")] > 1000 and kept[second] > 1000, kept


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("phase", ["race", "countdown"])
def test_leaving_from_the_pause_with_snapshots_unsaved_asks_a_second_press(page: Page, live_server, phase):
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    _snap(page)
    page.evaluate(f"phase = '{phase}'")  # on a start line, its countdown, there is no Finish to keep them with
    page.locator("#btnPause").click()
    page.keyboard.press("p")  # in the pause none is taken: its window is not the ride
    page.wait_for_timeout(300)
    assert page.evaluate("Shots.list.length") == 1
    page.locator("#btnQuit").click()
    said = {
        "race": "t('shots.unsaved', { n: 1, button: $('#btnQuit').textContent, finish: $('#btnFinish').textContent })",
        "countdown": "t('shots.unsavedLeave', { n: 1, button: $('#btnQuit').textContent })",
    }[phase]
    expect(page.locator("#pauseLeave")).to_have_text(page.evaluate(said))
    assert page.evaluate("phase") != "menu"
    page.wait_for_timeout(page.evaluate("LEAVE_SURE_MS") + 100)
    page.locator("#btnQuit").click()
    page.wait_for_function("phase === 'menu'", polling=100)
    assert page.evaluate("[Shots.list.length, $('#shotsN').textContent]") == [0, ""]
