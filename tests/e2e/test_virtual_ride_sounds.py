"""A ride's world heard (the maintainer, 2026-12-19, tmp/tasks.txt task 25): one volume for the menu's music and the
ride's sounds, no music in a ride; a kids' route heard in its biomes' zones, one fading into the next as the rider rides
from one into the other; a real route by its land, a town's sounds rising with its buildings; nothing made at all for a
member who never raised the volume (audio/sound.js, audio/zones.js)."""

import itertools
import math

import pytest
from playwright.sync_api import BrowserContext, Page, ViewportSize, expect

from tests.e2e.test_virtual_ride import _REACH, _in_a_ride_paused, _surroundings, _trainer_in_its_menu

_COMPUTER: ViewportSize = {"width": 1280, "height": 720}
_PHONE: ViewportSize = {"width": 390, "height": 844}
# what a place on a route hears, [[zone, share], ...], by its zones' code alone
_ZONES = """([id, places]) => {
    const route = ROUTES.find(r => r.id === id);
    const T = route.biomes ? { route, L: buildTrack(route).L } : buildTrack(route);
    const at = route.biomes ? soundBiomeZones(T) : soundLandZones(T);
    // a place below 0 counts back from the loop's end
    const round = f => Math.round(f * 1000) / 1000;
    return places.map(s => Object.fromEntries(at(s < 0 ? T.L + s : s).map(([z, f]) => [z, round(f)])));
}"""


@pytest.mark.django_db(transaction=True)
def test_one_volume_sounds_the_menu_s_music_and_the_ride_s_world_its_slider_in_the_pause_too(page: Page, live_server):
    """The menu's slider is the page's one: in the pause the same slider, moved there, named in words; the ride plays
    no music; set in the pause, it is what the menu shows back in it."""
    page.set_viewport_size(_COMPUTER)
    _trainer_in_its_menu(page, live_server)
    page.locator("#musicVol").press("ArrowRight")
    _in_a_ride_paused(page)
    volume = page.get_by_role("slider", name="Sound: volume of the menu's music and the ride's sounds", exact=True)
    expect(volume).to_be_visible()
    expect(page.locator("#pauseM #musicVol")).to_have_count(1)
    expect(page.locator(".topbar #musicVol, .startbar #musicVol")).to_have_count(0)
    expect(page.locator("#rideMusicVol, #rideMusic")).to_have_count(0)  # the ride's music is gone, and its volume
    shape = "v => [...v.children].map(c => c.tagName.toLowerCase() + ':' + c.textContent.trim())"
    assert page.locator("#pauseM .vol").evaluate(shape) == ["svg:", "span:Sound", "input:"]
    expect(volume).to_have_value("5")
    wide, high = volume.evaluate(_REACH)
    assert wide >= 44 and high >= 44, (wide, high)
    assert page.locator("#music").evaluate("m => m.paused")
    volume.press("ArrowRight")
    expect(volume).to_have_value("10")
    assert page.evaluate("settings.musicVol") == 10
    page.click("#btnResume")  # shut by Resume: back among the ride's controls, as by any other way
    expect(page.locator("#rideVol #musicVol")).to_have_count(1)
    page.click("#btnPause")
    page.click("#btnQuit")
    expect(page.locator("#menu")).to_be_visible()
    page.evaluate("drawFrame(16)")
    expect(page.locator("#startVol #musicVol")).to_have_value("10")
    # the menu's music twice quieter than the volume says, the ride's sounds as it says (the maintainer, 2026-12-25)
    assert page.evaluate("[$('#music').volume, soundVolume()]") == pytest.approx([0.05, 0.1])


@pytest.mark.django_db(transaction=True)
def test_on_a_computer_the_volume_stands_among_a_ride_s_controls_and_leaves_the_ride_its_keys(page: Page, live_server):
    """(the maintainer, 2026-12-24) The volume was in the menu's corner and, in a ride, on its pause alone: one slider
    now in both, at hand all through a ride."""
    page.set_viewport_size(_COMPUTER)
    _trainer_in_its_menu(page, live_server)
    page.click("#modeSeg [data-mode='free']")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    volume = page.locator("#rideVol #musicVol")
    expect(volume).to_be_visible()
    profile = page.locator("#profile").bounding_box()
    box = volume.bounding_box()
    assert box
    # dragged by the mouse: heard as set, and the ride's keys the ride's again -- the demo's power, the pause
    page.mouse.move(box["x"] + 8, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=4)
    page.mouse.up()
    assert page.evaluate("settings.musicVol") in range(40, 61)
    set_to, power = page.evaluate("[settings.musicVol, demoP]")
    page.keyboard.press("ArrowUp")
    assert page.evaluate("[settings.musicVol, demoP > " + str(power) + "]") == [set_to, True]
    # reached by the keyboard, its arrows are its own, and Space still pauses
    volume.press("ArrowUp")
    assert page.evaluate("settings.musicVol") == set_to + 5
    page.keyboard.press("Space")
    expect(page.locator("#pauseM #musicVol")).to_be_visible()
    assert page.locator("#profile").bounding_box() == profile  # its room kept, the profile beside it as it was
    page.keyboard.press("Space")
    expect(volume).to_be_visible()
    # a window made as narrow as a phone's row leaves it to the pause again
    page.set_viewport_size(_PHONE)
    expect(page.locator(".topbar #musicVol")).to_have_count(1)
    expect(page.locator("#musicVol")).to_be_hidden()
    page.click("#btnPause")
    expect(page.locator("#pauseM #musicVol")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_a_computer_has_the_volume_at_the_bottom_right_in_the_menu_as_in_a_ride(page: Page, live_server):
    """(the maintainer, 2026-12-25) It jumped from the menu's top corner to a ride's bottom one."""
    page.set_viewport_size(_COMPUTER)
    _trainer_in_its_menu(page, live_server)
    volume = page.locator("#musicVol")
    expect(page.locator(".startbar #musicVol")).to_be_visible()
    menu, start = volume.bounding_box(), page.locator("#btnStart").bounding_box()
    assert menu and start and menu["x"] + menu["width"] <= start["x"], (menu, start)
    page.set_viewport_size(_PHONE)  # no room there beside Start: the menu's top corner, as it was
    expect(page.locator(".topbar #musicVol")).to_be_visible()
    page.set_viewport_size({"width": 932, "height": 430})  # nor on the widest phone's side
    expect(page.locator(".topbar #musicVol")).to_be_visible()
    page.set_viewport_size(_COMPUTER)
    expect(page.locator(".startbar #musicVol")).to_be_visible()
    page.click("#modeSeg [data-mode='free']")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    expect(page.locator("#rideVol #musicVol")).to_be_visible()
    ride = volume.bounding_box()
    assert ride and abs(ride["x"] - menu["x"]) < 120 and abs(ride["y"] - menu["y"]) < 30, (menu, ride)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
@pytest.mark.parametrize("width, height", [(901, 640), (1199, 640), (1280, 640), (901, 448), (1344, 466)])
def test_the_volume_among_a_ride_s_controls_fits_its_room_in_every_language(
    page: Page, live_server, lang, width, height
):
    """The last two sizes are the site's frame on a small laptop: 466 px high in a window of 1366x650, never under
    448."""
    page.set_viewport_size({"width": width, "height": height})
    _trainer_in_its_menu(page, live_server, lang)
    # beside Start it leaves the words of what is chosen their room
    cut, room = page.evaluate("""() => {
      const bar = $('.startbar'), words = $('#startSum');
      return [Math.max(...[bar, words].map(e => e.scrollWidth - e.clientWidth)), words.clientWidth];
    }""")
    assert cut <= 0 and room >= 300, (cut, room)
    page.click("#modeSeg [data-mode='free']")
    page.click("#btnStart")
    page.wait_for_function("phase === 'countdown'", polling=100)
    expect(page.locator("#rideVol #musicVol")).to_be_visible()
    page.evaluate("document.fonts.ready.then(() => true)")
    fits, slider, tops = page.evaluate(
        """() => { const v = $('#rideVol'), row = [...$('.ctrls').children].filter(e => e.offsetWidth);
            const whole = v.scrollWidth <= v.clientWidth && $('#vol').offsetWidth === v.clientWidth;
            const tops = new Set(row.map(b => Math.round(b.getBoundingClientRect().top)));
            return [whole, $('#musicVol').offsetWidth, [...tops]]; }"""
    )
    assert fits and slider >= 90 and len(tops) == 1, (fits, slider, tops)


@pytest.mark.django_db(transaction=True)
def test_a_ride_music_volume_kept_from_before_goes_and_the_menu_s_stays_the_one(page: Page, live_server):
    page.add_init_script(
        "localStorage.setItem('virtual-ride:settings', JSON.stringify({ musicVol: 10, rideMusicVol: 40 }))"
    )
    _trainer_in_its_menu(page, live_server)
    assert page.evaluate("[settings.musicVol, 'rideMusicVol' in settings]") == [10, False]
    expect(page.locator("#musicVol")).to_have_value("10")


@pytest.mark.django_db(transaction=True)
def test_a_kids_route_is_heard_in_its_biome_s_zone_and_round_a_border_in_both(page: Page, live_server):
    """Dragon Volcano: its meadow, then the dark forest from 2200 m -- the two shared over 150 m either side of it, the
    one falling as the other rises -- and its lair fading into the meadow again round the loop's start."""
    _trainer_in_its_menu(page, live_server)
    heard = page.evaluate(_ZONES, ["dragon-volcano", [1000, 2125, 2200, 2275, 2350, -10]])
    assert heard[0] == {"meadow": 1}
    assert heard[1] == {"meadow": 0.75, "forest-dark": 0.25}
    assert heard[2] == {"meadow": 0.5, "forest-dark": 0.5}
    assert heard[3] == {"meadow": 0.25, "forest-dark": 0.75}
    assert heard[4] == {"forest-dark": 1}
    assert heard[5] == {"lair": 0.533, "meadow": 0.467}  # 10 m before the loop's end, fading into its start


@pytest.mark.django_db(transaction=True)
def test_a_real_route_is_heard_by_its_land_and_a_town_rises_with_its_buildings(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _surroundings(page)
    # a city route is a town all along, its streets' traffic -- as a park it heard jungle birds (the maintainer,
    # 2026-12-21)
    centre = page.evaluate(_ZONES, ["center", list(range(0, 6000, 250))])
    assert all(place == {"town": 1} for place in centre), centre
    # Medeu's gorge, as a route with no table of its own hears it: the mountains', a town rising here and there with the
    # buildings by the road
    page.evaluate("delete SOUND_TABLE.routes.medeu")
    up = page.evaluate(_ZONES, ["medeu", list(range(0, 12000, 250))])
    assert any(0.05 < place.get("town", 0) < 0.95 for place in up), up
    assert any(place == {"mountain": 1} for place in up), up
    steppe = page.evaluate(_ZONES, ["kyrbaltabay-tuganbay", [0, 3000, 9000]])
    assert all("steppe" in place for place in steppe), steppe


@pytest.mark.django_db(transaction=True)
def test_a_real_route_s_own_zones_are_heard_by_its_metres_and_on_the_way_back_the_same(page: Page, live_server):
    """A road whose table names its stretches (audio/zones.js routes "zones"; issue 741) is heard by them alone, no town
    rising with its houses: Ushkonyr's village, its meadows, its stream, a spring of 100 m never heard whole, its scree,
    its plateau -- and on the way back the same places the same ("back"); Polis' loop by the sea, in its forest, by the
    sea again."""
    _trainer_in_its_menu(page, live_server)
    places = [0, 2000, 4700, 5830, 7000, 11000]
    heard = page.evaluate(_ZONES, ["ushkonyr", places])
    assert heard == [
        {"hamlet": 1},
        {"foothills": 1},
        {"streamside": 1},
        {"wood-edge": 0.333, "spring": 0.333, "scree": 0.333},
        {"scree": 1},
        {"plateau": 1},
    ]
    assert page.evaluate(_ZONES, ["ushkonyr", [-m for m in places]]) == heard
    # Cosmostation's: a town through the city to the eco-post, its blocks too far from the road to be counted (the
    # maintainer, 2026-12-21), then its river, its spruces, the wind over the lake and the cold one by the snow
    gorge = page.evaluate(_ZONES, ["kosmostantsiya", [100, 7000, 10000, 15000, 18500, 25500, 32000, -7000, -15000]])
    names = [
        "town",
        "town",
        "leafy-gorge",
        "spruce-river",
        "spruces",
        "open-height",
        "snow-height",
        "town",
        "spruce-river",
    ]
    assert gorge == [{name: 1} for name in names]
    polis = page.evaluate(_ZONES, ["polis", [2000, 18500, 40000, -500]])
    assert polis == [{"shore": 1}, {"seaside": 0.5, "cicada-hills": 0.5}, {"high-pines": 1}, {"shore": 1}]


@pytest.mark.django_db(transaction=True)
def test_a_zone_come_back_to_waits_for_its_call_and_does_not_greet_the_rider_at_its_border(page: Page, live_server):
    # a road's own zones come again and again -- Olympus' fourteen villages there and back (issue 741): a call left due
    # from the last one was heard at each one's border
    _trainer_in_its_menu(page, live_server)
    heard = page.evaluate(
        """() => {
            const called = []; window.soundCall = name => called.push(name);
            Sound.spots.clear();
            const tick = now => { soundSpots([['hamlet', 1]], 0, now); return Sound.spots.get('hamlet'); };
            const due = tick(100), next = tick(due); // come into: a wait; as it ends, a call
            const later = tick(next + 600); // ten minutes on, at the next village
            return [called.length, due > 100, later >= next + 600, tick(later) > later, called.length];
        }"""
    )
    assert heard == [1, True, True, True, 2], heard


@pytest.mark.django_db(transaction=True)
def test_a_new_member_s_ride_makes_no_sound_at_all(page: Page, live_server):
    # silent for a new one, the web's and the app's alike: not even a sound context is made (the maintainer, 2026-12-19)
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { pickRoute('dragon-volcano'); settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.mouse.click(5, 5)
    for _ in range(5):
        page.evaluate("drawFrame(16)")
    assert page.evaluate("soundState()") == {
        "ctx": None,
        "riding": False,
        "beds": {},
        "shots": 0,
        "things": 0,
        "moments": 0,
        "last": None,
    }


@pytest.mark.django_db(transaction=True)
def test_a_ride_sounds_its_zone_once_the_volume_is_up_and_falls_quiet_back_in_the_menu(
    page: Page, live_server, browser_name: str
):
    if browser_name != "chromium":
        pytest.skip("Chromium is seen to play the MP3s; another browser here only asked")
    _trainer_in_its_menu(page, live_server)
    for _ in range(10):
        page.locator("#musicVol").press("ArrowRight")
    page.evaluate("() => { pickRoute('dragon-volcano'); settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { me.s = 1000; for (let i = 0; i < 5; i++) drawFrame(16); }")
    state = page.evaluate("soundState()")
    assert state["riding"], state
    # awake from the ride's start: the menu's frames had put it to sleep after Start's touch (review, 2026-12-19)
    page.wait_for_function("() => { drawFrame(16); return Sound.ctx.state === 'running'; }", polling=100, timeout=5000)
    # the meadow's beds by day, at their table's gains: its birds, its grasshoppers, its wind
    assert state["beds"] == {"birds-meadow": 1, "grasshoppers": 0.45, "wind": 0.3}, state
    page.wait_for_function(
        "() => { drawFrame(16); return [...Sound.beds.values()].every(b => b.buf); }", polling=200, timeout=20000
    )
    page.evaluate("() => { me.s = 2200; drawFrame(16); }")  # at the forest's edge: both, the forest's rising
    beds = page.evaluate("soundState().beds")
    assert beds["birds-meadow"] < 1 and beds["leaves"] > 0, beds
    page.evaluate("startMenu()")
    assert page.evaluate("() => { drawFrame(16); return soundState().riding; }") is False
    # its fade done, its world let go: by the sound's own clock, a second or two on
    page.wait_for_function(
        "() => { drawFrame(16); return !Object.keys(soundState().beds).length; }", polling=100, timeout=6000
    )


@pytest.mark.django_db(transaction=True)
def test_a_lap_or_a_segment_faster_than_its_best_is_heard_as_a_record(page: Page, live_server):
    """The lap's own window and a Strava segment's say their results (js/segments.js): one faster than its best before
    it is heard as a record -- a lap only where it counts, as the route's record has it --, a segment's other result
    as a segment ridden; a lap's other result is heard as its lap is (rideEvent 'lap')."""
    _trainer_in_its_menu(page, live_server)
    heard = page.evaluate(
        """() => {
            const heard = []; window.soundEvent = type => heard.push(type); rideWind = null;
            me.stats = me.stats || { demoT: 0 }; // a ride's figures, as its start makes them
            const kept = best => ({ best: best ? { elapsed_s: best } : null });
            const lap = best => ({ lap: true, n: 2, Ls: 1000, seg: { name: 'Lap' }, d: kept(best) });
            const seg = best => ({ lap: false, Ls: 1000, seg: { name: 'Hill', pr_s: best }, d: { best: null } });
            const run = t => ({ t, sumP: 0, times: [[0, 0]], demo: me.stats.demoT });
            Segs.finish(lap(600), run(590)); Segs.finish(lap(600), run(610)); Segs.finish(lap(null), run(600));
            // in a wind the record refuses: said, and no record's sound
            rideWind = { ms: 12, from: 0 }; Segs.finish(lap(600), run(580)); rideWind = null;
            Segs.finish(seg(300), run(290)); Segs.finish(seg(300), run(310));
            return heard;
        }"""
    )
    assert heard == ["lapRecord", "segmentBest", "segment"]


@pytest.mark.django_db(transaction=True)
def test_a_countdown_s_last_seconds_and_the_start_are_heard(page: Page, live_server, browser_name: str):
    if browser_name != "chromium":
        pytest.skip("Chromium is seen to play the MP3s; another browser here only asked")
    _trainer_in_its_menu(page, live_server)
    for _ in range(4):
        page.locator("#musicVol").press("ArrowRight")
    page.evaluate("() => { pickRoute('center'); settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    # the page's clock is the test's, the sound's its own: real time between the frames, as a ride has it -- the three
    # beeps drawn at once would be one, the same sound twice within 0.12 s heard once
    for _ in range(20):
        if page.evaluate("phase") != "countdown":
            break
        page.evaluate("drawFrame(250)")
        page.wait_for_timeout(120)
    assert page.evaluate("phase") == "race"
    # three beeps -- 3, 2, 1 -- and the start's own, once their files have come
    page.wait_for_function("Sound.moments >= 4", polling=200, timeout=15000)
    assert page.evaluate("Sound.moments") == 4


@pytest.mark.django_db(transaction=True)
def test_a_moment_in_the_menu_is_heard_whole_and_moments_told_together_heard_as_the_one_that_matters_most(
    page: Page, live_server, browser_name: str
):
    """A calibration's end in the menu wakes the sound and keeps it awake till its sound is over -- the menu's frames
    put it to sleep at once (review, 2026-12-19); a finish's line told with its checkpoint is heard as the finish, a lap
    with its record as the record."""
    if browser_name != "chromium":
        pytest.skip("Chromium is seen to play the MP3s; another browser here only asked")
    _trainer_in_its_menu(page, live_server)
    for _ in range(4):
        page.locator("#musicVol").press("ArrowRight")
    # no ride heard, nothing sounding: asleep a couple of seconds on, by the sound's own clock
    page.wait_for_function(
        "() => { drawFrame(16); return Sound.ctx.state === 'suspended'; }", polling=100, timeout=8000
    )
    page.evaluate("soundEvent('zeroDone')")
    page.wait_for_function("Sound.playing > 0", polling=50, timeout=15000)
    page.evaluate("() => { for (let i = 0; i < 130; i++) drawFrame(16); }")
    assert page.evaluate("Sound.ctx.state") == "running"  # still sounding: not put to sleep under it
    page.wait_for_function("Sound.playing === 0", polling=100, timeout=5000)
    heard = page.evaluate("Sound.moments")
    page.evaluate("() => { soundEvent('crossing'); soundEvent('finish'); }")
    page.wait_for_function(f"Sound.moments > {heard}", polling=50, timeout=15000)
    page.wait_for_timeout(400)
    assert page.evaluate("[Sound.moments, Sound.last]") == [heard + 1, "finish"]
    page.wait_for_timeout(400)  # apart from the finish by more than a step's moments
    page.evaluate("() => { soundEvent('lap'); soundEvent('lapRecord'); }")
    page.wait_for_function("Sound.last === 'record'", polling=50, timeout=15000)
    page.wait_for_timeout(400)
    page.evaluate("rideEvent('lap', 2)")  # the ride's own telling, through its hooks: heard as the hook says
    page.wait_for_function("Sound.last === 'lap'", polling=50, timeout=15000)


@pytest.mark.django_db(transaction=True)
def test_a_hidden_page_hears_the_zone_its_rider_rides_in_and_a_ride_s_results_are_quiet(page: Page, live_server):
    """A hidden page draws no frame, its rider's drawn place standing where it hid: its zone is where the rider is
    (review, 2026-12-19). Over a ride's results the world is quiet, as a ride ending is."""
    _trainer_in_its_menu(page, live_server)
    for _ in range(6):
        page.locator("#musicVol").press("ArrowRight")
    page.evaluate("() => { pickRoute('dragon-volcano'); settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    beds = page.evaluate(
        """() => {
            Object.defineProperty(document, 'hidden', { configurable: true, get: () => true });
            me.vis = Object.assign({}, me, { s: 1000 }); me.s = 3000; hiddenTick(); // a hidden page's own tick
            return soundState().beds;
        }"""
    )
    assert beds == {"wind": 0.5, "leaves": 0.5, "birds-forest": 0.25}, beds  # the dark forest's, not the meadow's
    assert page.evaluate("() => { phase = 'done'; soundTick(); return soundState().riding; }") is False


@pytest.mark.django_db(transaction=True)
def test_thumbelina_s_zones_are_heard_as_a_thumb_hears_them(page: Page, live_server):
    # (the maintainer, 2026-12-19) "everything big": its beds and calls an octave lower, the app's things too
    _trainer_in_its_menu(page, live_server)
    for _ in range(6):
        page.locator("#musicVol").press("ArrowRight")
    page.evaluate("() => { pickRoute('thumbelina'); settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { me.s = 1000; for (let i = 0; i < 3; i++) drawFrame(16); }")
    assert page.evaluate("[Sound.scale, [...Sound.beds.values()].map(b => b.rate)]") == [0.5, [0.5, 0.5, 0.5]]
    page.evaluate("() => { startMenu(); pickRoute('dragon-volcano'); settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    assert page.evaluate("() => { drawFrame(16); return Sound.scale; }") == 1


@pytest.mark.django_db(transaction=True)
def test_a_sound_that_failed_to_come_is_asked_for_again(page: Page, live_server):
    # a phone's network blinking once left a sound silent till the page was opened again (review, 2026-12-19)
    asked = []

    def first_refused(route):
        asked.append(route.request.url)
        if len(asked) == 1:
            route.fulfill(status=404, body="")
        else:
            route.continue_()

    page.route("**/virtual-ride/audio/sounds/wind.mp3", first_refused)
    _trainer_in_its_menu(page, live_server)
    page.locator("#musicVol").press("ArrowRight")
    assert page.evaluate("soundLoad('wind').then(b => !!b)") is False
    assert page.evaluate("soundLoad('wind').then(b => !!b)") is False  # not asked again at once
    page.evaluate("takeTime(31000)")
    assert page.evaluate("soundLoad('wind').then(b => !!b)") is True
    assert len(asked) == 2


@pytest.mark.django_db(transaction=True)
def test_a_bed_whose_file_failed_sounds_once_it_comes(page: Page, live_server, browser_name: str):
    # a phone's network blinking as a ride started kept the wind out of every zone till its end (review, 2026-12-19)
    if browser_name != "chromium":
        pytest.skip("Chromium is seen to play the MP3s; another browser here only asked")
    asked = []

    def first_refused(route):
        asked.append(route.request.url)
        if len(asked) == 1:
            route.fulfill(status=404, body="")
        else:
            route.continue_()

    page.route("**/virtual-ride/audio/sounds/wind.mp3", first_refused)
    _trainer_in_its_menu(page, live_server)
    for _ in range(6):
        page.locator("#musicVol").press("ArrowRight")
    page.evaluate("() => { pickRoute('dragon-volcano'); settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { me.s = 1000; drawFrame(16); }")
    page.wait_for_function(
        "() => { drawFrame(16); return Sound.buffers.get('wind') && Sound.buffers.get('wind').failedAt; }",
        polling=100,
        timeout=10000,
    )
    page.evaluate("takeTime(31000)")
    page.wait_for_function("() => { drawFrame(16); return !!Sound.beds.get('wind').buf; }", polling=200, timeout=15000)
    assert len(asked) == 2


@pytest.mark.django_db(transaction=True)
def test_a_bed_two_zones_share_is_as_loud_at_their_border_as_inside_either(page: Page, live_server):
    # summed as amplitudes, it came 3 dB up there (review, 2026-12-19): the prairie's wind 0.55, the steppe's 0.6
    _trainer_in_its_menu(page, live_server)
    for _ in range(6):
        page.locator("#musicVol").press("ArrowRight")
    page.evaluate("() => { pickRoute('around-the-world'); settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    at = page.evaluate("ROUTES.find(r => r.id === 'around-the-world').biomes.find(b => b.name.en === 'Home Steppe').m")
    beds = page.evaluate(f"() => {{ me.s = {at}; soundTick(); return soundState().beds; }}")
    assert beds["wind"] == pytest.approx((0.5 * 0.55**2 + 0.5 * 0.6**2) ** 0.5, abs=0.002), beds


@pytest.mark.django_db(transaction=True)
def test_the_ten_things_loudest_at_the_camera_sound_softer_toward_their_range_s_edge_and_none_past_it(
    page: Page, live_server
):
    """A thing on the map sounds where it stands (audio/sound.js soundThings; the app's things, desktop/page/sounds.js):
    the ten nearest the camera within their ranges, as many loops as a ride plays at once, softer toward a range's
    edge; one past its range is silent."""
    _trainer_in_its_menu(page, live_server)
    for _ in range(10):
        page.locator("#musicVol").press("ArrowRight")
    page.evaluate("() => { pickRoute('dragon-volcano'); settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    heard = page.evaluate(
        """() => {
            drawFrame(16);
            // each d metres ahead of the camera wherever it is, its loop one the page carries
            const thing = d => ({ loop: 'birds-meadow', gain: 1, range: 200, ref: 8, d,
                at: p => { const c = camera.position; p.x = c.x + d; p.y = c.y; p.z = c.z; return p; } });
            Sound.sources = [250, 190, 110, 100, 90, 80, 70, 60, 50, 40, 30, 20, 10].map(thing);
            drawFrame(16); drawFrame(16);
            const heard = [...Sound.voices.keys()].map(s => s.d).sort((a, b) => a - b);
            // a volcano far off, louder there than what stands near: not dropped for it
            Sound.sources.push({ ...thing(1400), range: 2600, ref: 300 });
            drawFrame(16);
            const volcano = [...Sound.voices].find(([s]) => s.d === 1400), panner = volcano && volcano[1].panner;
            Sound.sources = [];
            return { heard, edge: soundEdge(190, 200), inside: soundEdge(100, 200), past: soundEdge(250, 200),
                volcano: volcano && [panner.distanceModel, panner.refDistance, panner.rolloffFactor],
                nearer: [96, 48, 24, 12, 6, 3].map(d => soundFall(d, 6)), fall: SOUND_FALL };
        }"""
    )
    assert heard["heard"] == [10, 20, 30, 40, 50, 60, 70, 80, 90, 100], heard
    assert heard["inside"] == 1 and 0 < heard["edge"] < 0.25 and heard["past"] == 0, heard
    # each the browser's own panner's, by the law the loudest are picked by: some 4 dB louder at each halving of the
    # distance, not the open air's 6 -- a thing was heard beside the road alone (the maintainer, 2026-12-24)
    assert heard["volcano"] == ["exponential", 300, pytest.approx(heard["fall"])], heard
    steps = [20 * math.log10(b / a) for a, b in itertools.pairwise(heard["nearer"])]
    assert all(3 < step < 5 for step in steps[:-1]) and steps[-1] == 0, heard


# a ride through Kitty Town on the site, its clock at a moment of ours from then on (ms of the day after this one): the
# cats' calls of the next SECONDS, as each cat's own turns have them: a list a cat of [when, what, how loud, how high]
_KITTY_TOWN = """async () => {
    window.siteAt = (Math.floor(Date.now() / 86400e3) + 1) * 86400e3 + 36e6; fairySiteNow = () => siteAt;
    pickRoute('flower-kitties'); settings.mode = 'free'; settings.bots = 0; startRace();
}"""
_CATS_CALLS = """seconds => Sound.sources.map(s => {
    const calls = [], from = siteAt / 1000;
    for (let t = from; t < from + seconds; t += .5) {
        const call = soundTurn(s, t);
        if (!(calls.length && calls.at(-1).k === call.k)) calls.push(call);
    }
    return calls.slice(1).map(c => [Math.round(c.at * 1000), c.name, c.loud, c.pace]); // the first was under way
})"""


def _in_kitty_town(page: Page, live_server) -> None:
    _trainer_in_its_menu(page, live_server)
    for _ in range(10):
        page.locator("#musicVol").press("ArrowRight")
    page.evaluate(_KITTY_TOWN)
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { me.s = 8400; drawFrame(16); soundTick(); }")


@pytest.mark.django_db(transaction=True)
def test_the_cats_of_kitty_town_call_themselves_each_in_its_own_time_and_alike_on_every_page(
    page: Page, live_server, context: BrowserContext
):
    """(the maintainer, 2027-01-02: "the purring and the meowing come just from the background, and they should come in
    random order from the kitties themselves", "independently of each other", "for riders in one place the same") On the
    site the cats' voices were their zone's calls, off to one side of the rider and no cat's."""
    _in_kitty_town(page, live_server)
    assert page.evaluate(_ZONES, ["flower-kitties", [8400]]) == [{"village": 1}]
    told = page.evaluate(
        """() => {
            const cats = world.fair.animals.filter(a => a.kind === 'cat' && a.move !== 'sleep');
            const voices = SOUND_TABLE.animals.cat.calls, calls = z => Object.values(z.spots || {}).flat();
            const table = SOUND_TABLE.zones;
            const zones = Object.keys(table).filter(z => calls(table[z]).some(n => voices.includes(n)));
            cats.forEach(a => { a.g.visible = true; });
            const theirs = Sound.sources.every((s, i) => s.at() === cats[i].g.position);
            return { cats: cats.length, zones, theirs: theirs && Sound.sources.length === cats.length };
        }"""
    )
    assert told["cats"] > 30 and told["theirs"] and told["zones"] == [], told
    calls = page.evaluate(_CATS_CALLS, 600)
    least, most = page.evaluate("SOUND_TABLE.animals.cat.every.map(s => s * 1000)")
    for cat in calls:  # none falls silent, none calls sooner than a cat does, and in no set order
        assert all(least - 1 <= b - a <= most + 1 for (a, *_), (b, *_) in itertools.pairwise(cat)), cat
        assert {name for _, name, *_ in cat} == {"meow", "purr", "chirrup"}, cat
    assert len({tuple(name for _, name, *_ in cat) for cat in calls}) == len(calls)
    begun = sorted(at for cat in calls for at, *_ in cat)
    together = sum(b - a < 50 for a, b in itertools.pairwise(begun)) / len(begun)
    assert together < 0.3, together  # forty cats, each in its own time
    other = context.new_page()
    _in_kitty_town(other, live_server)
    assert other.evaluate(_CATS_CALLS, 600) == calls


@pytest.mark.django_db(transaction=True)
def test_a_cat_ridden_past_is_heard_from_the_road_more_often_than_not(page: Page, live_server):
    """(the maintainer, issue #845: "the kitties must purr and meow, and they do not") In the app one cat of Kitty
    Town's forty called beside the road on a whole ride, the rest at the edge of a range where nothing is heard; the web
    had no cat's voice at all."""
    _trainer_in_its_menu(page, live_server)
    share = page.evaluate(
        """() => {
            // a cat 8 m from the rider's line, ridden past at 8 m/s, over and over: does it call where it is heard --
            // as loud as the one of a whole ride was, 6 m off
            const def = SOUND_TABLE.animals.cat, c = camera.position, PASSES = 1000;
            const called = soundShot, clock = fairySiteNow;
            const far = p => Math.hypot(p.x - c.x, p.z - c.z);
            let heard = 0, at = 0, now = 0;
            soundShot = (name, p, gain, ref, s) => {
                at = Math.max(at, gain * soundEdge(far(p), s.range) * soundFall(far(p), ref));
            };
            fairySiteNow = () => now * 1000;
            c.set(0, 2, 0);
            for (let k = 0; k < PASSES; k++, now += 60) {
                const cat = { ...def, seed: k / 10, x: 100, at: p => { p.x = cat.x; p.y = 2; p.z = 8; return p; } };
                Sound.sources = [cat]; at = 0;
                for (; cat.x > -100; cat.x -= .8, now += .1) soundThings(now, false);
                if (at >= .4) heard++;
            }
            soundShot = called; fairySiteNow = clock; Sound.sources = [];
            return heard / PASSES;
        }"""
    )
    assert share > 0.5, share


@pytest.mark.django_db(transaction=True)
def test_a_call_under_way_as_the_rider_comes_near_is_heard_from_where_it_has_got_to_and_louder_all_the_way(
    page: Page, live_server, browser_name: str
):
    """Two riders in one place hear the same, though one of them has just come (the maintainer, 2027-01-02): a purr is
    six seconds long. One begun at the edge of its range stayed as soft as there, the rider beside the cat or not."""
    if browser_name != "chromium":
        pytest.skip("Chromium is seen to play the MP3s; another browser here only asked")
    _in_kitty_town(page, live_server)
    page.evaluate(
        """() => {
            const played = soundShot, c = camera.position;
            window.told = 0; soundShot = (...a) => { told++; played(...a); };
            window.cat = { ...SOUND_TABLE.animals.cat, calls: ['purr'], seed: 12.3, far: 60,
                at: p => { p.x = c.x + cat.far; p.y = c.y; p.z = c.z; return p; } };
            siteAt = (soundTurn(cat, siteAt / 1000).at + 2) * 1000; // two seconds into a purr
            const start = AudioBufferSourceNode.prototype.start;
            AudioBufferSourceNode.prototype.start = function (...a) {
                const purr = Sound.buffers.get('purr');
                if (purr && this.buffer === purr.buf) window.purr = [purr.buf.duration, a[1], this.playbackRate.value];
                start.apply(this, a);
            };
            Sound.sources = [cat]; soundLoad('purr');
        }"""
    )
    page.wait_for_function("() => { soundTick(); return !!Sound.buffers.get('purr').buf; }", polling=100, timeout=10000)
    assert page.evaluate("() => { soundTick(); return told; }") == 0  # out of its range
    page.evaluate("() => { cat.far = 40; soundTick(); }")
    page.wait_for_function("() => { soundTick(); return [...Sound.shots].some(x => x.s === cat); }", polling=100)
    long, offset, rate = page.evaluate("window.purr")
    assert 4 < long < 8 and offset == pytest.approx(2 * rate, abs=0.05), (long, offset, rate)
    level = "() => { soundTick(); return [...Sound.shots].find(x => x.s === cat).g.gain.value; }"
    page.wait_for_timeout(400)
    edge = page.evaluate(level)
    page.evaluate("() => { cat.far = 10; soundTick(); }")
    page.wait_for_timeout(400)
    assert page.evaluate(level) > 1.5 * edge > 0
    page.evaluate("() => { siteAt -= 30000; soundTick(); siteAt += 30000; soundTick(); }")  # its clock put right
    assert page.evaluate("told") == 1
    # one just begun is heard from its own beginning: cut into by a frame or two, it clicked
    page.evaluate("() => { siteAt = (soundTurn(cat, siteAt / 1000 + 60).at + .05) * 1000; soundTick(); }")
    page.wait_for_function("window.purr[1] === 0", polling=100)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("route", ["sea-of-monsters", "sea-of-monsters-reverse"])
def test_a_tunnel_is_heard_from_mouth_to_mouth_and_the_road_outside_it_as_its_land(page: Page, live_server, route: str):
    """(#814) A tunnel in the rock, the one of glass under the sea and the rift under it sound from their mouths on, not
    over the three hundred metres a meadow takes to turn into a wood; the same the other way round."""
    _trainer_in_its_menu(page, live_server)
    zones = page.evaluate("SOUND_TABLE.through")
    ways = page.evaluate("id => buildTrack(ROUTES.find(r => r.id === id)).route.through", route)
    stretches = [(zones[way["k"]], way["from"], way["to"]) for way in ways if way["k"] in zones]
    stretches += [(zones["tube"], *way["tube"]) for way in ways if "tube" in way]
    assert len(stretches) == 6, stretches
    for zone, start, end in stretches:
        places = [start - 30, start + 30, end - 30, end + 30]
        assert [at.get(zone, 0) for at in page.evaluate(_ZONES, [route, places])] == [0, 1, 1, 0], (zone, start)
    for at in page.evaluate(_ZONES, [route, list(range(0, 13370, 7))]):
        assert min(at.values()) >= 0 and sum(at.values()) == pytest.approx(1, abs=0.01), at


# the moments of a monster's leaps heard at a place on the road, or under the water there, as the site's clock runs
# SECONDS on: [the sound, how high the monster is just before and just after its loudest, its gain, its rate, when it
# began, whether it goes with the monster]
_LEAPS_HEARD = """([which, m, under, seconds]) => {
    const o = sampleAt(world.T, m, {}), M = world.fair.monsters[which], told = [], kept = soundShot;
    const high = t => mnAt(M, t, [])[3], place = s => s.at({}).x;
    camera.position.set(o.x, under ? -5 : o.y + 2, o.z);
    soundShot = (name, p, gain, ref, s, rate, beat, call) => {
        const t = call.at - world.fair.day / 1000 + (SOUND_TABLE.sounds[name].peak || 0) / rate;
        if (beat) told.push([[name, high(t - .1), high(t + .1), gain, rate, call.at], s, place(s)]);
    };
    for (let i = 0; i < seconds * 10; i++) { siteAt += 100; fairyTick(world, fairyClock(world)); soundTick(); }
    soundShot = kept;
    return told.map(([heard, s, x]) => [...heard, place(s) !== x]);
}"""


def _by_the_monsters(page: Page, live_server) -> None:
    _trainer_in_its_menu(page, live_server)
    for _ in range(10):
        page.locator("#musicVol").press("ArrowRight")
    page.evaluate(_KITTY_TOWN.replace("flower-kitties", "sea-of-monsters"))
    page.wait_for_function("phase === 'countdown'", polling=100)


@pytest.mark.django_db(transaction=True)
def test_a_monster_is_heard_as_it_leaps_alike_on_every_page_and_lower_from_under_the_water(
    page: Page, live_server, context: BrowserContext
):
    """(#814) The sounds are in step with what the monsters do: each moment of a leap once, its file's loudest as the
    monster drawn breaks the water or the ground, its cry going with it; by the clock every rider shares."""
    _by_the_monsters(page, live_server)
    sea = page.evaluate(_LEAPS_HEARD, [0, 3896, False, 240])  # two of its rounds, two minutes each
    assert sorted(name for name, *_ in sea) == ["sea-cry"] * 2 + ["sea-fall"] * 2 + ["sea-rise"] * 2, sea
    for name, before, after, _, rate, _, goes in sea:
        assert rate == 1 and goes == (name == "sea-cry"), sea
        assert {"sea-rise": before < 0 < after, "sea-fall": before > 0 > after, "sea-cry": before > 0 < after}[name], (
            sea
        )
    low = page.evaluate(_LEAPS_HEARD, [0, 3896, True, 120])
    assert len(low) == 3 and {(gain, rate) for _, _, _, gain, rate, *_ in low} == {(0.6, 0.7)}, low
    land = page.evaluate(_LEAPS_HEARD, [1, 5600, False, 140])
    count = {name: sum(heard[0] == name for heard in land) for name in ("land-burst", "land-roar", "land-thud")}
    assert count["land-burst"] == 4 and count["land-roar"] == 2 and count["land-thud"] > 6, land
    other = context.new_page()
    _by_the_monsters(other, live_server)
    assert other.evaluate(_LEAPS_HEARD, [0, 3896, False, 240]) == sea


@pytest.mark.django_db(transaction=True)
def test_a_device_whose_link_drops_in_a_ride_is_heard_and_again_as_it_comes_back_bluetooth_or_ant(
    page: Page, live_server
):
    """A device lost in a ride is heard as it is told, and again as it comes back -- a Bluetooth device's link and an
    ANT+ stick's sensor alike (js/bluetooth.js onDisc, js/ant.js hush and hear); in the menu neither is heard."""
    _trainer_in_its_menu(page, live_server)
    heard = page.evaluate(
        """async () => {
            const heard = []; window.soundEvent = type => heard.push(type);
            phase = 'race';
            const ble = new BLEDev({ id: 'ble-test', name: 'Trainer' });
            ble.connect = async () => {}; // it answers again at the next try
            const dropped = ble.onDisc();
            ble.wake(); // the next try at once
            await dropped;
            const ant = new AntDev(120, 4242, 0), bytes = new Uint8Array(8);
            Sensors.devs.push(ant); ant.status = 'online';
            ant.hush(performance.now()); ant.hear(bytes, performance.now());
            phase = 'menu';
            ant.hush(performance.now()); ant.hear(bytes, performance.now());
            Sensors.devs.splice(Sensors.devs.indexOf(ant), 1);
            return heard;
        }"""
    )
    assert heard == ["lost", "back", "lost", "back"]


# the robin's own sound playing, a beat or not: a zone's call fired meanwhile is another bird (review, 2026-12-19)
_ROBIN = (
    "() => {{ const e = Sound.buffers.get('robin');"
    " return !!e && [...Sound.shots].some(x => {beat} && x.src.buffer === e.buf); }}"
)


@pytest.mark.django_db(transaction=True)
def test_a_movement_s_beat_is_heard_though_the_calls_have_taken_every_shot(page: Page, live_server, browser_name: str):
    """A beat of a movement drawn -- a dragon's wing, a windmill's sail (desktop/page/sounds.js beatsDue) -- takes none
    of the shots the calls share (audio/sound.js soundShot): a dragon's wings had filled them, and a roar, a fire or its
    own beats were lost; a call past them still waits, and a zone's bird is heard though beats fill as many."""
    if browser_name != "chromium":
        pytest.skip("Chromium is seen to play the MP3s; another browser here only asked")
    _trainer_in_its_menu(page, live_server)
    for _ in range(10):
        page.locator("#musicVol").press("ArrowRight")
    page.evaluate("() => { pickRoute('dragon-volcano'); settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate(
        """() => {
            drawFrame(16);
            for (let i = 0; i < SOUND_SHOTS; i++) Sound.shots.add({ src: { stop() {} }, beat: false }); // the calls'
            const c = camera.position, p = { x: c.x + 5, y: c.y, z: c.z };
            soundShot('robin', p, 1, 8, null, 1); soundShot('robin', p, 1, 8, null, 1, true);
        }"""
    )
    page.wait_for_function(_ROBIN.format(beat="x.beat"), polling=100, timeout=10000)
    assert page.evaluate("() => [...Sound.shots].filter(x => !x.beat).length") == page.evaluate("SOUND_SHOTS")
    # and the other way: beats as many as the calls' shots leave a zone's bird its call
    page.evaluate(
        """() => {
            Sound.shots.clear();
            for (let i = 0; i < SOUND_SHOTS; i++) Sound.shots.add({ src: { stop() {} }, beat: true });
            soundCall('robin', 1);
        }"""
    )
    page.wait_for_function(_ROBIN.format(beat="!x.beat"), polling=100, timeout=10000)
