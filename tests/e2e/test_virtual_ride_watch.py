"""Watching another rider through their eyes (specs/715-watching-riders): a rider the site says the member may watch is
a button in the table of riders nearby; pressed, the camera and the HUD are that rider's, a line says whom with "Back to
me", and the watcher's own ride goes on with its controls put away -- watching only (the maintainer, 2026-12-22)."""

import pytest
from playwright.sync_api import Page, expect

from api.endpoints.virtual_ride import PresenceIn
from tests.e2e.test_virtual_ride import _trainer_in_its_menu
from tests.e2e.test_virtual_ride_hidden import _riding

# Boris, whom the member may watch, 40 m ahead, and Vera, whom they may not, 30 m behind, as the site gives them
_OTHERS = """(boris) => {
    MP.serverNow = null;
    MP.riders = [
        Object.assign({ user_id: 5, name: 'Boris', route: world.route.id, distance_m: me.s + 40, speed_ms: 10,
            lane_m: 2, power_w: 250, cadence_rpm: 92, age_s: 0, watchable: true, group_id: null }, boris || {}),
        { user_id: 6, name: 'Vera', route: world.route.id, distance_m: me.s - 30, speed_ms: 9, lane_m: 2,
            power_w: 180, cadence_rpm: 85, age_s: 0, watchable: false, group_id: null },
    ].filter(r => !(boris && boris.gone && r.user_id === 5));
    mpSyncRemotes(); drawFrame(100); drawFrame(100);
}"""
_BORIS = "bots.find(b => b.uid === 5)"


def _riding_beside_them(page: Page, live_server) -> None:
    page.set_viewport_size({"width": 1280, "height": 800})
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    page.evaluate("setView('fpv', true)")
    page.evaluate(_OTHERS)


_CAMERA_FROM = """R => { const o = riderPos(R.vis || R, {});
    return camera.position.distanceTo(new THREE.Vector3(o.px, o.py, o.pz)); }"""


def _camera_from(page: Page, who: str) -> float:
    """How far the camera is from where the rider ``who`` (an expression) is drawn on the road, metres."""
    return page.evaluate(f"({_CAMERA_FROM})({who})")


@pytest.mark.django_db(transaction=True)
def test_a_rider_the_member_may_watch_is_watched_through_their_eyes_and_left_by_back_to_me(page: Page, live_server):
    _riding_beside_them(page, live_server)
    rows = page.locator("#boardList li:not(.units)")
    expect(rows).to_have_count(3)
    # Boris's row alone is a button; Vera's and the member's own are rows to read
    expect(page.locator("#boardList button.row")).to_have_count(1)
    assert page.locator("#boardList button.row").get_attribute("data-uid") == "5"
    assert page.locator("#boardList button.row .nm").text_content() == "Boris"
    page.locator("#boardList button.row").click()
    page.evaluate("drawFrame(100); drawFrame(100)")

    assert page.evaluate("Watch.who && Watch.who.uid") == 5
    bar = page.locator("#watchBar")
    expect(bar).to_be_visible()
    expect(page.locator("#watchWho")).to_have_text("You are watching: Boris")
    expect(page.locator("#watchBack")).to_have_text("Back to me")
    # the camera at his eyes, his figure giving way to the bars as one's own does; the member's own on the road
    assert _camera_from(page, _BORIS) < 3
    assert _camera_from(page, "me") > 30
    assert page.evaluate(f"[riderModels.get({_BORIS}).g.visible, playerAvatar.g.visible, bars.visible]") == [
        False,
        True,
        True,
    ]
    # his figures on the HUD, the table marking him, its gaps his
    assert page.evaluate("[$('#vSpeed').textContent, $('#vPower').textContent, $('#vCad').textContent]") == [
        "36",
        "250",
        "92",
    ]
    assert page.locator("#boardList li.me .nm").text_content() == "Boris"
    # the columns as a member who never chose sees them: the power, then the time gap
    assert page.locator("#boardList li.me .c").nth(1).text_content() == ""
    # the time and the climbing the site does not send: a dash
    assert page.evaluate("[$('#vTime').textContent, $('#vGain').textContent]") == ["\N{EM DASH}"] * 2
    # the member's own ride goes on, its controls put away
    expect(page.locator("#demo")).to_be_hidden()
    expect(page.locator("#hrBox")).to_be_hidden()
    ridden = page.evaluate("me.s")
    page.evaluate("for (let i = 0; i < 10; i++) drawFrame(100)")
    # a second soon after the start: 0.98 m by the street's grade, 0.52 m coasting with the watts lost
    assert page.evaluate("me.s") > ridden + 0.7
    # the views go round him
    page.keyboard.press("v")
    assert page.evaluate("viewMode") == "steady"
    page.evaluate("setView('chase', true); drawFrame(100)")
    assert 3 < _camera_from(page, _BORIS) < 10

    page.locator("#watchBack").click()
    page.evaluate("drawFrame(100); drawFrame(100)")
    assert page.evaluate("Watch.who") is None
    expect(bar).to_be_hidden()
    expect(page.locator("#demo")).to_be_visible()
    assert page.locator("#boardList li.me .nm").text_content() == page.evaluate("me.name")
    assert 3 < _camera_from(page, "me") < 10


@pytest.mark.django_db(transaction=True)
def test_the_member_s_own_row_brings_them_back(page: Page, live_server):
    _riding_beside_them(page, live_server)
    page.locator("#boardList button.row").click()
    page.evaluate("drawFrame(100); drawFrame(100)")
    # watching, their own row is the way back and Boris's is a row to read
    own = page.locator("#boardList button.row[data-uid='me']")
    expect(own).to_have_count(1)
    expect(page.locator("#boardList button.row[data-uid='5']")).to_have_count(0)
    own.click()
    page.evaluate("drawFrame(100); drawFrame(100)")
    assert page.evaluate("Watch.who") is None
    expect(page.locator("#watchBar")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_a_rider_the_site_does_not_name_watchable_is_not_watched(page: Page, live_server):
    _riding_beside_them(page, live_server)
    page.evaluate("Watch.start(bots.find(b => b.uid === 6)); drawFrame(100); drawFrame(100)")
    assert page.evaluate("Watch.who") is None
    expect(page.locator("#watchBar")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_while_watching_the_member_s_own_ride_takes_no_key_but_the_view_the_snapshot_and_the_pause(
    page: Page, live_server
):
    _riding_beside_them(page, live_server)
    page.locator("#boardList button.row").click()
    before = page.evaluate("[+$('#demoP').value, PowerLock.on]")
    for key in ("w", "ArrowUp", "e", "]"):
        page.keyboard.press(key)
    assert page.evaluate("[+$('#demoP').value, PowerLock.on]") == before
    # back with their own controls, their keys work again
    page.locator("#watchBack").click()
    page.keyboard.press("w")
    assert page.evaluate("+$('#demoP').value") == before[0] + 10


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("how", ["gone", "grey"])
def test_a_watched_rider_who_goes_brings_the_camera_back_with_a_word(page: Page, live_server, how):
    _riding_beside_them(page, live_server)
    page.locator("#boardList button.row").click()
    page.evaluate("drawFrame(100); drawFrame(100)")
    if how == "gone":
        # his page closed: his state stops coming; drawn on for 20 s as any rider's, watched no longer than 6
        page.evaluate(_OTHERS, {"gone": True})
        page.evaluate("takeTime(5000); drawFrame(100); drawFrame(100)")
        assert page.evaluate("Watch.who && Watch.who.uid") == 5
        page.evaluate("takeTime(1500); drawFrame(100); drawFrame(100)")
    else:
        # as the site names a grey rider: away, and not to be watched (api/endpoints/virtual_ride.py _away_out)
        page.evaluate(_OTHERS, {"away": True, "watchable": False})
    assert page.evaluate("Watch.who") is None
    expect(page.locator("#watchBar")).to_be_hidden()
    expect(page.locator("#toast")).to_have_text("Boris: no connection")
    # at the member's own eyes again, their figure giving way to the bars
    page.evaluate("drawFrame(100)")
    assert _camera_from(page, "me") < 3
    assert page.evaluate("[playerAvatar.g.visible, bars.visible]") == [False, True]


@pytest.mark.django_db(transaction=True)
def test_watching_ends_with_the_member_s_ride(page: Page, live_server):
    _riding_beside_them(page, live_server)
    page.locator("#boardList button.row").click()
    page.evaluate("drawFrame(100); startMenu(); drawFrame(16)")
    assert page.evaluate("[Watch.who, $('#hud').classList.contains('watching')]") == [None, False]


@pytest.mark.django_db(transaction=True)
def test_a_watchable_row_and_the_way_back_are_big_enough_to_click(page: Page, live_server):
    """The interface's rule 9: a click across 24 px at least on a desktop, the button a finger takes 44 px."""
    _riding_beside_them(page, live_server)
    heights = page.evaluate(
        "[...document.querySelectorAll('#boardList li:not(.units) .row')].map(r => r.getBoundingClientRect().height)"
    )
    assert min(heights) >= 24, heights
    page.locator("#boardList button.row").click()
    back = page.locator("#watchBack").bounding_box()
    assert back is not None and back["height"] >= 44, back
    # nothing spills out of a row, the eye's column too
    spilled = page.evaluate(
        "[...document.querySelectorAll('#boardList li')].filter(li => li.scrollWidth > li.clientWidth).length"
    )
    assert spilled == 0


@pytest.mark.django_db(transaction=True)
def test_on_an_upright_tablet_the_line_of_whom_one_watches_lies_beside_the_table_not_under_it(page: Page, live_server):
    # (audit, 2026-12-24) from 641 to 959 px the line ran under the table's corner; on a computer the table stays put
    _riding_beside_them(page, live_server)
    top = "document.querySelector('#board').getBoundingClientRect().top"
    before = page.evaluate(top)
    page.locator("#boardList button.row").click()
    page.evaluate("drawFrame(100); drawFrame(100)")
    page.wait_for_timeout(200)  # the page measures the line and the table as their sizes change
    assert page.evaluate(top) == before
    for width in (700, 768, 834):
        page.set_viewport_size({"width": width, "height": 1024})
        page.wait_for_timeout(200)
        line, table = page.locator("#watchBar").bounding_box(), page.locator("#board").bounding_box()
        assert line and table
        apart = line["x"] + line["width"] <= table["x"] or line["y"] + line["height"] <= table["y"]
        assert apart, f"{width}: {line} {table}"


@pytest.mark.django_db(transaction=True)
def test_the_table_keeps_its_eye_column_while_a_watchable_rider_rides_beyond_its_rows(page: Page, live_server):
    """Review of #715, cycle 1: the column came and went as a watchable rider rode in and out of the seven rows, the
    names narrowing under the eye."""
    _riding_beside_them(page, live_server)
    page.evaluate(
        """() => {
            // six riders just ahead of the member, Boris far ahead of them: out of the seven rows around the member
            MP.riders.push(...[1, 2, 3, 4, 5, 6].map(i => ({ user_id: 10 + i, name: 'R' + i, route: world.route.id,
                distance_m: me.s + 10 * i, speed_ms: 9, lane_m: 2, power_w: 150, cadence_rpm: 80, age_s: 0,
                watchable: false, group_id: null })));
            MP.riders[0].distance_m = me.s + 2000;
            mpSyncRemotes(); drawFrame(100); drawFrame(100);
        }"""
    )
    expect(page.locator("#boardList li:not(.units)")).to_have_count(7)
    expect(page.locator("#boardList button.row")).to_have_count(0)
    assert page.evaluate("$('#board').classList.contains('can-watch')")


@pytest.mark.django_db(transaction=True)
def test_a_press_watches_the_rider_it_began_on_however_the_rows_move_under_it(page: Page, live_server):
    """Review of #715, cycle 1: a row is kept by its place and the table sorted anew ten times a second; a press begun
    on one rider and let go as another took the row watched the other."""
    _riding_beside_them(page, live_server)
    page.evaluate("() => { MP.riders[1].watchable = true; mpSyncRemotes(); drawFrame(100); drawFrame(100); }")
    row = page.locator("#boardList li:not(.units)").first.bounding_box()
    assert row is not None
    page.mouse.move(row["x"] + row["width"] / 2, row["y"] + row["height"] / 2)
    page.mouse.down()
    # Vera rides to the front meanwhile: the first row is hers when the press is let go
    page.evaluate("() => { bots.find(b => b.uid === 6).s = me.s + 400; updateHUD(readInput(), 0); }")
    assert page.locator("#boardList li:not(.units)").first.locator(".nm").text_content() == "Vera"
    page.mouse.up()
    assert page.evaluate("Watch.who && Watch.who.uid") == 5


@pytest.mark.django_db(transaction=True)
def test_a_rider_the_member_may_no_longer_watch_is_left(page: Page, live_server):
    """Review of #715, cycle 1: watching was asked of the site once, at the press."""
    _riding_beside_them(page, live_server)
    page.locator("#boardList button.row").click()
    page.evaluate(_OTHERS, {"watchable": False})
    assert page.evaluate("Watch.who") is None
    expect(page.locator("#watchBar")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_watching_gives_a_segment_window_s_room_back(page: Page, live_server):
    """Review of #715, cycle 1: the windows of the member's segments are put away while watching; the lines said kept
    their room beside them."""
    _riding_beside_them(page, live_server)
    page.evaluate("() => { $('#hud').classList.add('seg-on', 'seg-many'); }")
    page.locator("#boardList button.row").click()
    page.evaluate("drawFrame(100); drawFrame(100)")
    assert page.evaluate("['seg-on', 'seg-many'].filter(c => $('#hud').classList.contains(c))") == []


@pytest.mark.django_db(transaction=True)
def test_the_member_s_own_lap_is_not_said_over_another_s_ride(page: Page, live_server):
    """Review of #715, cycle 1: a sight beside the member's own road waited while another's ride was on the screen, and
    their own lap's number was said over it all the same."""
    _riding_beside_them(page, live_server)
    page.locator("#boardList button.row").click()
    page.evaluate("() => { toast('', 0.01); drawFrame(100); rideHooks.lap(2); }")
    assert page.evaluate("$('#toast').textContent") != page.evaluate("t('hud.lapToast', { n: 2 })")


@pytest.mark.django_db(transaction=True)
def test_a_sight_by_the_member_s_own_road_waits_for_them_to_look_at_it_again(page: Page, live_server):
    """Its words' turn come while another's ride was on the screen, a sight was told of over that ride (review of
    #820): it waits, and one still ahead is said to the member back at their own ride, one passed meanwhile is not."""
    _riding_beside_them(page, live_server)
    page.evaluate(
        """() => { world.lms = []; me.sightsDue = []; toast('', 0.01);
            rideHooks.sight({ name: 'Passed', side: 'right', s: me.s + 3 });
            rideHooks.sight({ name: 'Tower', side: 'right', s: me.s + 400 }); }"""
    )
    page.locator("#boardList button.row").click()
    page.evaluate(
        """() => { me.v = 8;
            for (let i = 0; i < 10; i++) { takeTime(200); rideStep(performance.now()); toastTick(.2); } }"""
    )
    assert page.evaluate("$('#toast').textContent") not in page.evaluate(
        "['Passed', 'Tower'].map(name => t('sight.right', { name }))"
    )
    page.locator("#watchBack").click()
    page.evaluate("drawFrame(200)")
    assert page.evaluate("$('#toast').textContent") == page.evaluate("t('sight.right', { name: 'Tower' })")


@pytest.mark.django_db(transaction=True)
def test_the_eye_is_said_in_words_over_the_table(page: Page, live_server):
    """Review of #715, cycle 1: the interface's rule 8 -- an icon never carries its meaning alone."""
    _riding_beside_them(page, live_server)
    legend = page.locator("#board .bh-watch")
    expect(legend).to_be_visible()
    expect(legend).to_contain_text(page.evaluate("t('watch.row')"))
    # watching the one rider there is to watch, no eye shows: no word for one (review of #715, cycle 2); the member's
    # own row, a way back, wears no sign of its own -- "Back to me" says it in words under the figures
    page.locator("#boardList button.row").click()
    page.evaluate("drawFrame(100); drawFrame(100)")
    expect(legend).to_be_hidden()
    assert page.locator("#boardList button.row[data-uid='me'] .act").inner_html() == ""
    page.locator("#watchBack").click()
    page.evaluate("drawFrame(100); drawFrame(100)")
    expect(legend).to_be_visible()
    page.evaluate("() => { bots.forEach(b => { b.watchable = false; }); updateHUD(readInput(), 0); }")
    expect(legend).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_a_row_pressed_by_the_keyboard_leads_on_to_back_to_me_and_back_to_the_row(page: Page, live_server):
    """Review of #715, cycle 1: the row pressed became the rider in view, a row to read, and "Back to me" pressed was
    put away: the focus fell to the page each time."""
    _riding_beside_them(page, live_server)
    page.locator("#boardList button.row").focus()
    page.keyboard.press("Enter")
    assert page.evaluate("Watch.who && Watch.who.uid") == 5
    assert page.evaluate("document.activeElement.id") == "watchBack"
    page.keyboard.press("Enter")
    assert page.evaluate("Watch.who") is None
    assert page.evaluate("document.activeElement.dataset.uid") == "5"


def _watching_on_a_kids_map(page: Page, live_server, route: str) -> None:
    """A free ride on a kids' route, its world from a seed of the test's own and its time from its day (as
    tests/e2e/test_virtual_ride_fairyland.py rides one), Boris watched 300 m ahead in first person."""
    page.set_viewport_size({"width": 1280, "height": 800})
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        f"""() => {{
          window.rideSeed = r => r.biomes ? 11 : null;
          const day = fairyDay(), p0 = performance.now(); fairySiteNow = () => day + (performance.now() - p0);
          pickRoute('{route}'); settings.mode = 'free'; $('#bots').value = '0'; startRace();
        }}"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { setDemo(200); phase = 'race'; cdT = -1; drawFrame(16); setView('fpv', true); }")
    page.evaluate(_OTHERS, {"distance_m": page.evaluate("me.s + 300")})
    page.locator("#boardList button.row").click()


@pytest.mark.django_db(transaction=True)
def test_on_a_kids_map_the_animals_heed_the_rider_in_view_and_the_own_stars_are_put_away(page: Page, live_server):
    """Review of #715, cycle 1: what the screen shows counts from the rider in view -- an animal turned to the member's
    own rider far off, and the member's own count of stars stood over another's ride."""
    _watching_on_a_kids_map(page, live_server, "around-the-world")
    page.evaluate("() => { $('#hudStars').classList.remove('hidden'); drawFrame(100); drawFrame(100); }")
    expect(page.locator("#hudStars")).to_be_hidden()
    heeded = page.evaluate(
        """() => {
          const a = world.fair.animals.find(x => x.react), b = bots.find(x => x.uid === 5), o = riderPos(b.vis, {});
          a.x = o.px + 15; a.z = o.pz;  // beside the rider watched, where the camera is
          const real = fairyReact; let r = null;
          window.fairyReact = (an, p, now, rider) => { if (an === a) r = rider; return real(an, p, now, rider); };
          drawFrame(100); window.fairyReact = real;
          return [r && r.s, b.vis.s, me.vis.s];
        }"""
    )
    assert heeded[0] == pytest.approx(heeded[1], abs=1), heeded


@pytest.mark.django_db(transaction=True)
def test_back_to_me_the_member_s_figures_are_their_own_now_not_from_before_watching(page: Page, live_server):
    """Review of #715, cycle 2: a figure shown as its mean over the last seconds took no figure while another's were
    shown; back, the last one from before watching stood for the whole time watched."""
    _riding_beside_them(page, live_server)
    shown = page.evaluate(
        """() => {
            settings.avg = { power: 3 }; Sensors.ranked = () => [{}];  // a meter's power shown as its 3 s mean
            const t0 = performance.now();
            Shown.of('power', 'power', 100, t0);
            Watch.start(bots.find(b => b.uid === 5)); Watch.stop(false);  // twenty seconds of another's ride
            return Math.round(Shown.of('power', 'power', 300, t0 + 20000));
        }"""
    )
    assert shown == 300


@pytest.mark.django_db(transaction=True)
def test_the_member_s_own_segment_result_is_kept_not_said_over_another_s_ride(page: Page, live_server):
    """Review of #715, cycle 2: a Strava segment's or a lap's result of the member's own ride was said, and heard, over
    the watched rider's, its window put away."""
    _riding_beside_them(page, live_server)
    page.locator("#boardList button.row").click()
    kept = page.evaluate(
        """() => {
            toast('', 0.01); drawFrame(100);
            const m = { d: { best: null, efforts: [] }, seg: { name: 'The climb', pr_s: null }, n: 1, lap: false,
                Ls: 1000 };
            Segs.finish(m, { t: 120, sumP: 24000, demo: 0, times: [] });
            return [$('#toast').textContent, m.d.efforts];
        }"""
    )
    assert "The climb" not in kept[0]
    assert kept[1] == [120]  # the try counts all the same


@pytest.mark.django_db(transaction=True)
def test_on_a_kids_map_the_stars_go_as_the_rider_in_view_rides_through_them(page: Page, live_server):
    """Review of #715, cycle 2: the stars were drawn taken behind the member's own rider, off the screen, not as the
    watched one rode through them; their count stays the member's own."""
    _watching_on_a_kids_map(page, live_server, "dragon-volcano")
    drawn = page.evaluate(
        """() => {
          const real = fairyStarsDraw; let at = null;
          window.fairyStarsDraw = (fair, t, s) => { at = s; return real(fair, t, s); };
          drawFrame(100); window.fairyStarsDraw = real;
          return [at, bots.find(b => b.uid === 5).s, me.s];
        }"""
    )
    assert drawn[0] == pytest.approx(drawn[1], abs=1), drawn


@pytest.mark.django_db(transaction=True)
def test_what_the_app_draws_round_the_rider_is_drawn_round_the_rider_in_view(page: Page, live_server):
    """Review of #715, cycle 3: the desktop app's sun shadows and far shade are laid round a figure; it was one's own
    while another's ride was on the screen, the scene round them without shadows (desktop/page/post.js, farsun.js)."""
    _riding_beside_them(page, live_server)
    assert page.evaluate("figureInView() === playerAvatar")
    page.locator("#boardList button.row").click()
    assert page.evaluate(f"figureInView() === riderModels.get({_BORIS})")
    page.locator("#watchBack").click()
    assert page.evaluate("figureInView() === playerAvatar")


@pytest.mark.django_db(transaction=True)
def test_on_a_kids_map_a_star_is_heard_as_the_rider_in_view_rides_through_it(page: Page, live_server):
    """Review of #715, cycle 3: while watching, a star the member's own rider took far off was heard, none popping on
    the screen, and the stars the watched rider rode through were silent; the member's own count goes on all the
    same."""
    _watching_on_a_kids_map(page, live_server, "dragon-volcano")
    heard = page.evaluate(
        """() => {
          const real = soundEvent, said = []; window.soundEvent = name => { said.push(name); };
          const p = world.fair.stars.list[0], L = world.fair.T.L, b = bots.find(x => x.uid === 5);
          const own = Math.floor(me.s / L) * L + p.s, got = world.fair.starsGot;
          fairyRidden(world, own - 1, own + 1);  // the member's own rider takes a star, far from the screen
          const ownHeard = said.length, gotNow = world.fair.starsGot;
          const at = Math.floor(b.s / L) * L + p.s + L;  // the watched rider rides through one
          b.v = 0; b.sampleT = performance.now(); b.sampleS = at - 2; drawFrame(100);
          b.sampleT = performance.now(); b.sampleS = at + 2; drawFrame(100);
          window.soundEvent = real;
          return [ownHeard, gotNow - got, said.filter(n => n === 'star').length];
        }"""
    )
    assert heard == [0, 1, 1], heard


@pytest.mark.django_db(transaction=True)
def test_the_member_s_own_finish_brings_them_back_to_their_own_ride_its_result_said_there(page: Page, live_server):
    """Review of #715, cycle 3: the member's race over at its line, its result was said over the watched rider's ride,
    under "You are watching", and read as theirs."""
    _riding_beside_them(page, live_server)
    page.locator("#boardList button.row").click()
    said = page.evaluate(
        """() => { me.finishT = raceT || 1; finishRace();
            return [Watch.who, $('#toast').textContent, fmtTime(me.finishT)]; }"""
    )
    assert said[0] is None
    assert said[2] in said[1], said  # the member's own time said, in their own view
    expect(page.locator("#watchBar")).to_be_hidden()


_OPACITIES = """b => { const out = new Set();
    riderModels.get(b).g.traverse(o => { if (o.isMesh) out.add(o.material.opacity); }); return [...out]; }"""


@pytest.mark.django_db(transaction=True)
def test_a_time_trial_s_ghost_watched_is_drawn_whole_while_watched(page: Page, live_server):
    """Review of #715, cycle 3: a time trial draws the others as see-through ghosts; the rider watched, the one in view,
    stood see-through before the camera while the member's own figure was whole."""
    _riding_beside_them(page, live_server)
    page.evaluate(f"() => {{ const b = {_BORIS}; b.ghost = true; ghostModel(riderModels.get(b)); }}")
    page.locator("#boardList button.row").click()
    assert page.evaluate(f"({_OPACITIES})({_BORIS})") == [1]
    page.locator("#watchBack").click()
    assert page.evaluate(f"({_OPACITIES})({_BORIS})") == [0.35]


@pytest.mark.django_db(transaction=True)
def test_a_press_let_go_on_a_row_no_longer_a_button_still_watches_the_rider_it_began_on(page: Page, live_server):
    """Review of #715, cycle 3: a rider who may not be watched took the row between the press and its letting go, the
    button became a row to read, and the press was lost."""
    _riding_beside_them(page, live_server)
    row = page.locator("#boardList li:not(.units)").first.bounding_box()
    assert row is not None
    page.mouse.move(row["x"] + row["width"] / 2, row["y"] + row["height"] / 2)
    page.mouse.down()
    page.evaluate("() => { bots.find(b => b.uid === 6).s = me.s + 400; updateHUD(readInput(), 0); }")
    # Vera's row now, none to press
    assert page.locator("#boardList li:not(.units)").first.locator("button").count() == 0
    page.mouse.up()
    assert page.evaluate("Watch.who && Watch.who.uid") == 5


@pytest.mark.django_db(transaction=True)
def test_the_member_s_own_lap_and_checkpoint_are_neither_said_nor_heard_over_another_s_ride(page: Page, live_server):
    """Review of #715, cycle 4: each moment of the ride is heard after it is told (audio/sound.js), so the own lap
    unsaid was heard still, and the own checkpoint's time and place were said over the watched rider's ride."""
    _riding_beside_them(page, live_server)
    page.locator("#boardList button.row").click()
    told = page.evaluate(
        """() => {
            toast('', 0.01); drawFrame(100);
            const real = soundEvent, heard = []; window.soundEvent = name => { heard.push(name); };
            rideHooks.lap(2); rideHooks.control(0, me.s, 0);
            window.soundEvent = real;
            return [heard, $('#toast').textContent];
        }"""
    )
    assert told[0] == [], told
    assert told[1] == "", told


@pytest.mark.django_db(transaction=True)
def test_a_press_let_go_off_the_table_leaves_no_focus_for_space_and_a_cancelled_one_watches_nobody(
    page: Page, live_server
):
    """Review of #715, cycle 4: a press let go off the table left the row in focus, and Space -- the pause -- pressed
    it, watching its rider; a touch the browser took for a pan kept its press, and a later letting go watched its
    rider."""
    _riding_beside_them(page, live_server)
    row = page.locator("#boardList button.row").bounding_box()
    assert row is not None
    page.mouse.move(row["x"] + row["width"] / 2, row["y"] + row["height"] / 2)
    page.mouse.down()
    page.mouse.move(640, 420)
    page.mouse.up()
    assert page.evaluate("[Watch.who, !!document.activeElement.closest('#boardList')]") == [None, False]
    page.keyboard.press(" ")
    assert page.evaluate("Watch.who") is None
    expect(page.locator("#pauseM")).to_be_visible()
    page.keyboard.press(" ")  # the ride on again
    # a touch cancelled, then a letting go over the table that no press began
    watched = page.evaluate(
        """() => {
            const b = document.querySelector('#boardList button.row'), r = b.getBoundingClientRect();
            const at = { bubbles: true, clientX: r.x + r.width / 2, clientY: r.y + r.height / 2, button: 0,
                pointerType: 'touch' };
            b.dispatchEvent(new PointerEvent('pointerdown', at));
            b.dispatchEvent(new PointerEvent('pointercancel', at));
            document.body.dispatchEvent(new PointerEvent('pointerup', at));
            return Watch.who;
        }"""
    )
    assert watched is None


# Boris's HUD as his page sends it and the site gives it to a member who may watch him (the maintainer, 2026-12-23: all
# of it to see): his time and climbing, his pulse's zone, the gear his shifter tells, the power his trainer holds and
# his average; with _PLAN, a workout's fifth step of nine -- a sprint at 300 W, 31.5 s of it left
_HUD = {
    "ride_s": 754.2,
    "gain_m": 81,
    "hr_zone": 3,
    "gear": [2, 50, 6, 17],
    "lock": "shut",
    "lock_w": 300,
    "hold": "act-off",
    "avg_w": 187,
}
_PLAN = {
    "named": True,
    "i": 4,
    "n": 9,
    "base": 1,
    "steps": [
        {"min": 5, "w": 150, "role": "warmup"},
        {"min": 2, "w": 200},
        {"min": 1, "w": 250, "cad": 90},
        {"min": 1, "w": 300, "cad": 95, "name": "Sprint"},
        {"min": 2, "w": 150, "role": "rest"},
        {"min": 1, "w": 300, "name": "Sprint"},
        {"min": 2, "w": 150, "role": "rest"},
        {"min": 5, "w": 120, "role": "cooldown"},
    ],
    "target_w": 300,
    "left_s": 31.5,
    "sd": 0,
    "st": 28.5,
    "started": True,
    "erg": True,
    "remaining_s": 900,
    "more": False,
    "progress": 0.4,
    "zone_pct": 80,
    "aims": True,
    "asks": True,
    "avg_cad": 93,
}
# whether a control can be seen: not put away, nor in a box put away
_SHOWN = (
    "s => getComputedStyle(document.querySelector(s)).visibility === 'visible'"
    " && !document.querySelector(s).closest('.hidden')"
)


def _watching_boris_with(page: Page, live_server, hud: dict) -> None:
    _riding_beside_them(page, live_server)
    page.evaluate(_OTHERS, {"heart_rate_bpm": 151, "watch": hud})
    page.locator("#boardList button.row").click()
    page.evaluate("drawFrame(100); drawFrame(100)")
    assert page.evaluate("Watch.who && Watch.who.uid") == 5


@pytest.mark.django_db(transaction=True)
def test_the_watched_rider_s_hud_shows_all_their_page_sends_and_none_of_it_to_press(page: Page, live_server):
    _watching_boris_with(page, live_server, _HUD)
    said = page.evaluate(
        """() => ['#vTime', '#vGain', '#vHR', '#uHR', '#vGear', '#uGear', '#lockW', '#avgLine']
                 .map(s => document.querySelector(s).textContent)"""
    )
    assert said == page.evaluate(
        """() => [fmtTime(754.2), '81', '151', t('hud.hrZone', { z: 3 }), gearLabel(2, 6), gearLabel(50, 17),
                  '300 ' + t('u.w'), t('hud.avgPower', { w: 187 })]"""
    )
    for plate in ("#hrBox", "#gearBox", "#lockRow"):
        expect(page.locator(plate)).to_be_visible()
    # his lock shut, coloured by how his trainer keeps it: 250 W ridden against 300 held; its steps not the member's
    pbox = page.locator(".pbox")
    assert "shut" in (pbox.get_attribute("class") or "") and pbox.get_attribute("data-hold") == "act-off"
    assert page.evaluate(f"[({_SHOWN})('#lockDown'), ({_SHOWN})('#lockUp'), ({_SHOWN})('#btnLock')]") == [False] * 3
    # no workout of his: no target, no list
    expect(page.locator("#target")).to_be_hidden()
    expect(page.locator("#planList")).to_be_hidden()

    page.locator("#watchBack").click()
    page.evaluate("drawFrame(100); drawFrame(100)")
    # the member's own HUD again: no strap, no shifter, no lock of theirs
    for plate in ("#hrBox", "#gearBox", "#lockRow"):
        expect(page.locator(plate)).to_be_hidden()
    assert "shut" not in (pbox.get_attribute("class") or "") and not pbox.get_attribute("data-hold")


@pytest.mark.django_db(transaction=True)
def test_the_watched_rider_s_pulse_and_its_zone_go_where_the_site_gives_the_pulse(page: Page, live_server):
    # the site gives no pulse -- the member rides no event with him --, the zone sent with his HUD none of it either
    _riding_beside_them(page, live_server)
    page.evaluate(_OTHERS, {"watch": _HUD})
    page.locator("#boardList button.row").click()
    page.evaluate("drawFrame(100); drawFrame(100)")
    expect(page.locator("#hrBox")).to_be_hidden()
    expect(page.locator("#vTime")).to_have_text(page.evaluate("fmtTime(754.2)"))


@pytest.mark.django_db(transaction=True)
def test_the_watched_rider_s_workout_shows_its_step_s_target_and_its_list(page: Page, live_server):
    _watching_boris_with(page, live_server, {**_HUD, "lock_w": None, "hold": "act-off", "plan": _PLAN})
    expect(page.locator("#target")).to_be_visible()
    expect(page.locator("#planList")).to_be_visible()
    shown = page.evaluate(
        """() => [$('#tTitle').textContent, $('#tVal').textContent, $('#tUnit').textContent, $('#tCad').textContent,
                  $('#tSub').textContent, $('#plLeft').textContent, $('#plFoot').textContent, $('#avgLine').textContent,
                  $('#vPower').className]"""
    )
    assert shown == page.evaluate(
        """() => [headed({ name: 'Sprint' }, t('plan.ergHolds')), '300', t('u.w'), t('plan.cadLine', { c: 95 }),
                  t('plan.leftThen', { t: '0:32', what: '150 ' + t('u.w') }), t('plan.toEnd', { t: '15:00' }),
                  t('plan.footerW', { i: 5, n: 9, p: 80 }), t('hud.avgCad', { c: 93 }), 'act-off']"""
    )
    # his steps from three before the one ridden, that one marked; his lock his workout's, its power on the target
    items = page.evaluate("[...document.querySelectorAll('#plItems li')].map(li => li.className)")
    assert items == ["done", "done", "done", "cur", "", "", "", ""], items
    expect(page.locator("#lockRow")).to_be_hidden()
    assert page.evaluate(f"[({_SHOWN})('#stepBack'), ({_SHOWN})('#stepNext')]") == [False, False]

    page.locator("#watchBack").click()
    page.evaluate("drawFrame(100); drawFrame(100)")
    # the member rides free: no workout of theirs to show
    expect(page.locator("#target")).to_be_hidden()
    expect(page.locator("#planList")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_back_from_a_watched_workout_the_member_s_own_is_shown_again_running_or_over(page: Page, live_server):
    page.set_viewport_size({"width": 1280, "height": 800})
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => {
            Records.me = { authenticated: true, intervals_connected: true };
            settings.mode = 'plan'; settings.planIcu = 9;
            Icu.plan = { name: 'Own', ftp: 250, cues: [], steps: [{ min: 1, w: 180 }, { min: 1, w: 220 }] };
            pickRoute('center'); $('#bots').value = '0'; startRace();
        }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { setDemo(200); phase = 'race'; cdT = -1; drawFrame(16); setView('fpv', true); }")
    page.evaluate(_OTHERS, {"watch": {**_HUD, "lock_w": None, "hold": "act-off", "plan": _PLAN}})
    page.locator("#boardList button.row").click()
    page.evaluate("drawFrame(100); drawFrame(100)")
    expect(page.locator("#plItems li")).to_have_count(8)  # his

    page.locator("#watchBack").click()
    page.evaluate("drawFrame(100); drawFrame(100)")
    expect(page.locator("#plItems li")).to_have_count(2)  # the member's own again
    expect(page.locator("#tVal")).to_have_text("180")

    # the member's own workout over while watching: back, its list as it ended
    page.locator("#boardList button.row").click()
    page.evaluate("() => { drawFrame(100); Work.active = false; planOver(); drawFrame(100); }")
    expect(page.locator("#plItems li")).to_have_count(8)  # his still
    page.locator("#watchBack").click()
    page.evaluate("drawFrame(100); drawFrame(100)")
    expect(page.locator("#plItems li")).to_have_count(2)
    expect(page.locator("#plLeft")).to_have_text(page.evaluate("t('plan.overLeft')"))
    expect(page.locator("#target")).to_be_hidden()
    assert page.evaluate("document.querySelectorAll('#plItems li.cur').length") == 0


@pytest.mark.django_db(transaction=True)
def test_the_rider_s_page_sends_its_hud_for_a_member_who_may_watch_them(page: Page, live_server):
    page.set_viewport_size({"width": 1280, "height": 800})
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        """() => {
            Records.me = { authenticated: true, intervals_connected: true };
            settings.mode = 'plan'; settings.planIcu = 9;
            const steps = [{ min: 5, w: 150, role: 'warmup' }];
            for (let i = 0; i < 20; i++) {
                steps.push({ min: 1, w: 300, cad: 95, name: 'Sprint ' + i + ' ' + 'x'.repeat(90) });
            }
            Icu.plan = { name: 'Many', ftp: 250, cues: [], steps };
            pickRoute('center'); $('#bots').value = '0'; startRace();
        }"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    body = page.evaluate(
        """() => {
            setDemo(200); phase = 'race'; cdT = -1; drawFrame(16);
            Work.goTo(9); me.stats.gain = 42.4; raceT = 61.25;
            let body = null;
            Site.post = async (url, b) => { if (url.startsWith('/presence')) body = b; return new Promise(() => {}); };
            MP.status = 'on'; MP.busy = false; MP.lastInp = { P: 200, cad: 90 }; mpPoll(); return body; }"""
    )
    sent = body["watch"]
    assert (sent["ride_s"], sent["gain_m"], sent["plan"]["i"], sent["plan"]["base"], sent["plan"]["n"]) == (
        61.3,
        42,
        9,
        6,
        21,
    ), sent
    steps = sent["plan"]["steps"]
    # the dozen the list shows, each name cut to the site's 80 letters, what a step leaves out its own default
    assert len(steps) == 12 and max(len(s["name"]) for s in steps) == 80, steps
    assert steps[0] == {"min": 1, "w": 300, "cad": 95, "name": ("Sprint 5 " + "x" * 90)[:80]}, steps[0]
    assert sent["plan"]["target_w"] == 300 and sent["lock_w"] is None
    # (review, cycle 5) the workout over, its list is still sent: the rider's own page keeps it as it ended
    # (review, cycle 8) the HUD as the page builds it is one the site takes: one it cannot, it drops without a word
    assert PresenceIn.model_validate(body).watch is not None
    over = page.evaluate("() => { Work.active = false; return hudSent({}); }")
    assert over["plan"]["over"] is True and PresenceIn.model_validate({"watch": over}).watch is not None


@pytest.mark.django_db(transaction=True)
def test_a_step_s_name_is_cut_to_eighty_letters_never_inside_one(page: Page, live_server):
    """Review of #715, cycle 5: the name was cut by UTF-16 units, an emoji at its 80th letter halved -- and the half
    letter left made the site drop the whole HUD sent."""
    page.set_viewport_size({"width": 1280, "height": 800})
    _trainer_in_its_menu(page, live_server)
    cut = page.evaluate(
        """() => {
            const bike = String.fromCodePoint(0x1F6B4), name = 'y'.repeat(79) + bike + 'z';
            Work.start([{ min: 1, w: 200, name }], 'Named');
            const sent = planSent().steps[0].name;
            return [Array.from(sent).length, sent === 'y'.repeat(79) + bike];
        }"""
    )
    assert cut == [80, True], cut


@pytest.mark.django_db(transaction=True)
def test_the_page_names_the_rider_it_watches_for_their_hud_alone(page: Page, live_server):
    """Review of #715, cycle 5: the site gives a rider's HUD to the member who watches them alone, so the page says
    whom -- none while it watches nobody."""
    _riding_beside_them(page, live_server)
    sent = """() => { let body = null;
        Site.post = async (url, b) => { if (url.startsWith('/presence')) body = b; return new Promise(() => {}); };
        MP.status = 'on'; MP.busy = false; MP.lastInp = { P: 200, cad: 90 }; mpPoll(); return body.watching; }"""
    assert page.evaluate(sent) is None
    page.locator("#boardList button.row").click()
    assert page.evaluate(sent) == 5


@pytest.mark.django_db(transaction=True)
def test_the_watched_rider_s_pulse_and_gear_plates_stay_while_their_strap_and_shifter_are_silent(
    page: Page, live_server
):
    """Review of #715, cycle 5: the plates came and went with every dropout of the watched rider's strap, all the plates
    moving, where one's own HUD keeps the plate with a dash while the strap is on (2026-12-05); so the gear's."""
    _watching_boris_with(page, live_server, {**_HUD, "hr_strap": True, "gear": [0, 0, 0, 0]})
    page.evaluate(_OTHERS, {"heart_rate_bpm": None, "watch": {**_HUD, "hr_strap": True, "gear": [0, 0, 0, 0]}})
    page.evaluate("drawFrame(100); drawFrame(100)")
    expect(page.locator("#hrBox")).to_be_visible()
    expect(page.locator("#vHR")).to_have_text("\N{EM DASH}")
    expect(page.locator("#gearBox")).to_be_visible()
    expect(page.locator("#vGear")).to_have_text("\N{EM DASH}")
    # no strap on them at all: no plate
    page.evaluate(_OTHERS, {"heart_rate_bpm": None, "watch": {**_HUD, "hr_strap": False}})
    page.evaluate("drawFrame(100); drawFrame(100)")
    expect(page.locator("#hrBox")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_the_watched_rider_s_lock_keeps_its_room_as_their_own_plate_does(page: Page, live_server):
    """Review of #715, cycle 5: the lock's room followed the power held, so the plates moved by 14-42 px each time the
    watched rider's lock opened or shut -- their own plate keeps it wherever the lock may hold (js/lock.js)."""
    _watching_boris_with(page, live_server, {**_HUD, "lock": "shut", "lock_w": 300, "hold": "act-off"})
    pbox = page.locator(".pbox")
    shut_at = page.locator("#cadBox").bounding_box()
    page.evaluate(_OTHERS, {"heart_rate_bpm": 151, "watch": {**_HUD, "lock": "open", "lock_w": None, "hold": ""}})
    page.evaluate("drawFrame(100); drawFrame(100)")
    assert page.evaluate("[...document.querySelector('.pbox').classList].filter(c => /lock|shut/.test(c))") == [
        "lockable",
        "lockshown",
    ]
    assert pbox.get_attribute("data-hold") == ""
    expect(page.locator("#lockRow")).to_be_hidden()
    assert page.locator("#cadBox").bounding_box() == shut_at  # nothing moved
    # a lock their trainer cannot hold now, its room kept as their page keeps it
    page.evaluate(_OTHERS, {"heart_rate_bpm": 151, "watch": {**_HUD, "lock": "room", "lock_w": None, "hold": ""}})
    page.evaluate("drawFrame(100); drawFrame(100)")
    assert page.evaluate("[...document.querySelector('.pbox').classList].filter(c => /lock|shut/.test(c))") == [
        "lockable"
    ]
    assert page.locator("#cadBox").bounding_box() == shut_at


@pytest.mark.django_db(transaction=True)
def test_a_watched_rider_s_workout_over_keeps_its_list_as_it_ended(page: Page, live_server):
    """Review of #715, cycle 5: their own page keeps the list of a workout over, every step done; the watcher's dropped
    it with the target, the line said moving across."""
    _watching_boris_with(page, live_server, {**_HUD, "lock_w": None, "plan": {**_PLAN, "over": True}})
    expect(page.locator("#planList")).to_be_visible()
    expect(page.locator("#target")).to_be_hidden()
    expect(page.locator("#plLeft")).to_have_text(page.evaluate("t('plan.overLeft')"))
    assert page.evaluate("document.querySelectorAll('#plItems li.cur').length") == 0
    # under the power the ride's average, as their own page says it once the workout is over
    expect(page.locator("#avgLine")).to_have_text(page.evaluate("t('hud.avgPower', { w: 187 })"))
    assert page.evaluate("$('#hud').classList.contains('plan-on')")


# the site played by a stub: each /presence call kept, answered when the test says, Boris given his HUD -- `hud`, or
# none as from an older page -- in an answer to a call that names him watched, as the site does
_SITE = """(hud) => {
    window.calls = []; window.answer = null;
    Site.post = (url, body) => new Promise(done => {
        if (!url.startsWith('/presence')) return;
        calls.push(body.watching);
        // the riders as they are when the answer comes: a test may change them meanwhile
        window.answer = () => done({ server_now: new Date().toISOString(), online: [], groups: [], riders:
            MP.riders.map(r => Object.assign({}, r, { watch: r.user_id === body.watching ? hud : null })) });
    });
    clearTimeout(MP.timer); MP.status = 'on'; MP.busy = false;
}"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("old", [False, True])
def test_a_press_asks_the_site_at_once_and_watches_once_its_answer_comes(page: Page, live_server, old):
    """Review of #715, cycle 6: the site gives a rider's HUD once the page names them watched, and the page watched from
    the press on -- for a second or two the HUD stood as an older page's, then every plate moved as their own came."""
    _riding_beside_them(page, live_server)
    page.evaluate(_SITE, None if old else {**_HUD, "lock_w": None, "plan": _PLAN})
    page.locator("#boardList button.row").click()
    page.wait_for_function("calls.length === 1", polling=50)
    # asked at once, naming him; nothing changes until the answer
    assert page.evaluate("[calls, Watch.who, Watch.asked && Watch.asked.uid]") == [[5], None, 5]
    expect(page.locator("#watchBar")).to_be_hidden()
    page.evaluate("answer()")
    page.wait_for_function("!!Watch.who", polling=50)
    page.evaluate("drawFrame(100); drawFrame(100)")
    expect(page.locator("#watchBar")).to_be_visible()
    if old:  # an older page sends no HUD: watched with what the table shows of him
        expect(page.locator("#vTime")).to_have_text("\N{EM DASH}")
        expect(page.locator("#target")).to_be_hidden()
    else:  # his whole HUD from the first frame watched
        expect(page.locator("#vTime")).to_have_text(page.evaluate("fmtTime(754.2)"))
        expect(page.locator("#gearBox")).to_be_visible()
        expect(page.locator("#target")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_a_press_whose_answer_does_not_come_watches_all_the_same(page: Page, live_server):
    _riding_beside_them(page, live_server)
    page.evaluate(_SITE, _HUD)
    page.locator("#boardList button.row").click()
    page.wait_for_function("calls.length === 1", polling=50)
    page.evaluate("() => { Watch.askedAt -= WATCH_WAIT_MS + 1; drawFrame(100); drawFrame(100); }")
    assert page.evaluate("Watch.who && Watch.who.uid") == 5
    expect(page.locator("#watchBar")).to_be_visible()


def _watching_boris_through_the_site(page: Page, live_server) -> None:
    """Boris watched as a press does it with the site there: asked, answered with his HUD; Vera made watchable too, and
    the page's own calls stopped, so a test makes each call itself."""
    _riding_beside_them(page, live_server)
    page.evaluate("() => { MP.riders.find(r => r.user_id === 6).watchable = true; mpSyncRemotes(); drawFrame(100); }")
    page.evaluate(_SITE, _HUD)
    page.locator("#boardList button.row[data-uid='5']").click()
    page.wait_for_function("calls.length === 1", polling=50)
    page.evaluate("answer()")
    page.wait_for_function("!!Watch.who", polling=50)
    page.evaluate("() => { clearTimeout(MP.timer); drawFrame(100); drawFrame(100); }")


@pytest.mark.django_db(transaction=True)
def test_switching_to_a_rider_no_longer_watchable_keeps_the_one_watched_whole(page: Page, live_server):
    """Review of #715, cycle 7: pressed while watching Boris, Vera no longer watchable when the answer came -- the
    answer, naming her, brought no HUD of Boris, and his stood as an older page's for a second, the plates moving."""
    _watching_boris_through_the_site(page, live_server)
    expect(page.locator("#vTime")).to_have_text(page.evaluate("fmtTime(754.2)"))
    page.locator("#boardList button.row[data-uid='6']").click()
    page.wait_for_function("calls.length === 2", polling=50)
    page.evaluate("() => { MP.riders.find(r => r.user_id === 6).watchable = false; answer(); }")
    page.wait_for_function("!Watch.asked", polling=50)
    page.evaluate("drawFrame(100); drawFrame(100)")
    assert page.evaluate("Watch.who && Watch.who.uid") == 5
    expect(page.locator("#vTime")).to_have_text(page.evaluate("fmtTime(754.2)"))
    expect(page.locator("#gearBox")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_a_press_waiting_for_the_site_shows_its_row_taken_and_a_second_press_waits_no_longer(page: Page, live_server):
    """Review of #715, cycle 7: nothing showed a press was taken while its answer was on the way, and each press again
    put the 3 s it waits at most off anew."""
    _riding_beside_them(page, live_server)
    page.evaluate(_SITE, _HUD)
    row = page.locator("#boardList button.row[data-uid='5']")
    row.click()
    page.wait_for_function("calls.length === 1", polling=50)
    page.evaluate("drawFrame(100); drawFrame(100)")
    assert "asked" in (row.get_attribute("class") or "") and row.get_attribute("aria-busy") == "true"
    asked_at = page.evaluate("Watch.askedAt")
    row.click()
    assert page.evaluate("[Watch.askedAt, calls.length]") == [asked_at, 1]
    page.evaluate("answer()")
    page.wait_for_function("!!Watch.who", polling=50)
    page.evaluate("drawFrame(100); drawFrame(100)")
    assert page.locator("#boardList button.row.asked").count() == 0


@pytest.mark.django_db(transaction=True)
def test_a_press_while_a_call_is_out_names_the_rider_in_the_next_call_at_once(page: Page, live_server):
    """Review of #715, cycle 7: a press while a call was on its way (a third of presses at a call a second) had no
    test -- that call's answer starts nothing, the next goes at once naming the rider."""
    _riding_beside_them(page, live_server)
    page.evaluate(_SITE, _HUD)
    page.evaluate("() => { mpPoll(); }")  # a call out, naming nobody
    page.wait_for_function("calls.length === 1 && MP.busy", polling=50)
    page.locator("#boardList button.row[data-uid='5']").click()
    page.evaluate("answer()")
    page.wait_for_function("calls.length === 2", polling=50)
    assert page.evaluate("[calls, Watch.who]") == [[None, 5], None]
    page.evaluate("answer()")
    page.wait_for_function("!!Watch.who", polling=50)
    assert page.evaluate("Watch.who.uid") == 5


@pytest.mark.django_db(transaction=True)
def test_a_press_by_the_keyboard_waits_for_the_answer_and_leads_the_focus_to_back_to_me(page: Page, live_server):
    """Review of #715, cycle 7: the focus on to "Back to me" once the site answers had no test with a site there."""
    _riding_beside_them(page, live_server)
    page.evaluate(_SITE, _HUD)
    page.locator("#boardList button.row[data-uid='5']").focus()
    page.keyboard.press("Enter")
    page.wait_for_function("calls.length === 1", polling=50)
    page.evaluate("answer()")
    page.wait_for_function("!!Watch.who", polling=50)
    assert page.evaluate("document.activeElement.id") == "watchBack"


@pytest.mark.django_db(transaction=True)
def test_the_no_connection_line_follows_the_site_while_watching(page: Page, live_server):
    """Review of #715, cycle 8: the line "no connection to the site" stood on through the whole watching once it showed
    at the press -- the watched HUD returned before the line was drawn, though the site answered again (#730)."""
    _riding_beside_them(page, live_server)
    page.evaluate(_SITE, _HUD)
    page.evaluate("() => { MP.recv = MP.since = Date.now() - MP_NO_SITE_MS - 1000; drawFrame(100); drawFrame(100); }")
    expect(page.locator("#noSiteBanner")).to_be_visible()
    page.locator("#boardList button.row[data-uid='5']").click()
    page.wait_for_function("calls.length === 1", polling=50)
    page.evaluate("answer()")
    page.wait_for_function("!!Watch.who", polling=50)
    page.evaluate("drawFrame(100); drawFrame(100)")
    expect(page.locator("#noSiteBanner")).to_be_hidden()  # the site answered: the line goes, watching or not
