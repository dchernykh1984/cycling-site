"""The pause offers the same three whatever the ride and its moment (the maintainer, 2026-12-07): back to the ride,
save it, leave it unsaved. A race left before its line is kept as ridden, with no time on its route; a group race left
past one's own start, saved or not, asks first and is left for good -- before one's start, or from a ride together,
one may come back."""

import re

import pytest
from playwright.sync_api import Dialog, Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu
from tests.e2e.test_virtual_ride_cooldown import _GATHERED, _riding

# a member signed in, and every call the page posts to the site caught -- its position on the road aside --, answered
# as a saved ride with nothing more
_CATCH_POSTS = """() => { Records.synced = true; mpSchedule = () => {}; globalThis.posts = [];
    Site.req = (method, url, body) => {
        if (method !== 'POST') return new Promise(() => {});
        if (url !== '/presence') posts.push([url, body || null]);
        return Promise.resolve({ ride: { id: 1 }, records: [] });
    }; }"""


class _Dialogs:
    """The dialogs the page opens: their words kept, each answered as `agree` stands then."""

    def __init__(self, page: Page):
        self.said: list[str] = []
        self.agree = False
        page.on("dialog", self.answer)

    def answer(self, dialog: Dialog) -> None:
        self.said.append(dialog.message)
        if self.agree:
            dialog.accept()
        else:
            dialog.dismiss()


@pytest.mark.django_db(transaction=True)
def test_a_race_with_bots_left_before_its_line_is_kept_as_ridden_with_no_time_on_its_route(page: Page, live_server):
    """A race had no Save before its line, and a member who paused one lost the ride: the pause saves it as ridden --
    not on its start line, where nothing is ridden yet, as it says -- finishing where it was left, so it sets no time
    on its route and takes no place; alone with bots it asks nothing."""
    _trainer_in_its_menu(page, live_server)
    dialogs = _Dialogs(page)
    page.evaluate(_CATCH_POSTS)
    page.evaluate("() => { settings.mode = 'race'; settings.bots = 2; routeSel = 'center'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.click("#btnPause")
    expect(page.locator("#btnFinish")).to_be_disabled()
    expect(page.locator("#pauseNothing")).to_have_text(page.evaluate("t('pause.nothing')"))
    # read out with it, after the words on a guest's ride
    expect(page.locator("#btnFinish")).to_have_attribute("aria-describedby", "pauseGuest pauseNothing")
    page.click("#btnResume")
    # two minutes in, 900 m past its line
    page.evaluate(
        """() => { phase = 'race'; cdT = -1; raceT = 120; me.stats.t = 120; me.stats.dist = 900; me.s = world.S0 + 900;
            me.stats.sumP = 120 * 250; }"""
    )
    page.click("#btnPause")
    expect(page.locator("#btnFinish")).to_be_enabled()
    expect(page.locator("#pauseNothing")).to_be_hidden()
    expect(page.locator("#btnFinish")).to_have_attribute("aria-describedby", "pauseGuest")  # no more why it waits
    page.click("#btnFinish")
    expect(page.locator("#resM")).to_be_visible()
    expect(page.locator("#resTitle")).to_have_text(page.evaluate("t('res.unfinished')"))
    assert dialogs.said == []
    sent = page.evaluate("posts.map(([url, b]) => [url, b.kind, b.group_id, b.start_m, b.finish_m, b.place])")
    assert sent == [["/rides", "race", None, 0, 900, None]], sent
    kept = page.evaluate("[phase, Records.data.history[0].finishM, Records.best('center'), Records.data.routes.center]")
    assert kept == ["done", 900, None, {"attempts": 0}], kept  # nor its best average power: 250 W over 900 m


@pytest.mark.django_db(transaction=True)
def test_a_race_left_a_lap_on_names_where_it_was_left_on_the_loop(page: Page, live_server):
    """Left past its line a lap on -- a race of laps, or one started from a km on -- it ended on the loop, not
    further than the loop is long."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_CATCH_POSTS)
    page.evaluate("() => { settings.mode = 'race'; settings.bots = 0; routeSel = 'center'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate(
        """() => { phase = 'race'; cdT = -1; raceT = 900; me.stats.t = 900; me.stats.dist = world.T.L + 700;
            me.s = world.S0 + world.T.L + 700; }"""
    )
    page.click("#btnPause")
    page.click("#btnFinish")
    expect(page.locator("#resM")).to_be_visible()
    assert page.evaluate("posts[0][1].finish_m") == 700


# what the pause says a press of the button `key` names would do: leave the race for good
_ASKED = "key => t('pause.leaveRace', { button: t(key) })"


@pytest.mark.django_db(transaction=True)
def test_a_group_race_saved_before_its_line_asks_first_and_is_left_for_good(page: Page, live_server):
    """Saved by hand past one's own start, a group race is over for its rider, as telling its judges "I'm done": did
    not finish in its protocol, no way back. The pause asks first, in itself -- a browser's dialog stopped the ride
    behind it --: a first press says so, Resume forgets it, a second press of the same button keeps the ride as
    ridden, out of the group's places, and tells the site the rider left."""
    _trainer_in_its_menu(page, live_server)
    dialogs = _Dialogs(page)
    _riding(page, "race", "center")
    page.evaluate(_CATCH_POSTS)
    page.evaluate("() => { me.s = world.S0 + 1500; me.stats.dist = 1500; }")
    said = page.locator("#pauseLeave")
    page.click("#btnPause")
    expect(said).to_be_hidden()
    page.click("#btnFinish")
    expect(said).to_have_text(page.evaluate(_ASKED, "pause.finish"))
    assert page.evaluate("[phase, posts.length]") == ["race", 0]
    page.click("#btnResume")  # not now: asked anew the next time
    page.click("#btnPause")
    expect(said).to_be_hidden()
    page.dblclick("#btnFinish")  # a double click answers nothing: its second half came before the words were read
    expect(said).to_be_visible()
    assert page.evaluate("posts.length") == 0
    page.wait_for_timeout(900)
    page.click("#btnFinish")
    expect(page.locator("#resTitle")).to_have_text(page.evaluate("t('res.unfinished')"))
    sent = page.evaluate("posts.map(([url, b]) => [url, b && b.group_id, b && b.finish_m])")
    assert sent == [["/rides", None, 1500], ["/groups/9/leave", None, None]], sent
    assert dialogs.said == []


@pytest.mark.django_db(transaction=True)
def test_a_group_race_left_unsaved_past_one_s_start_asks_first_and_is_left_for_good(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    dialogs = _Dialogs(page)
    _riding(page, "race", "center")
    page.evaluate(_CARD, {"left": False, "abandons": True})  # the lobby's list, its card in it
    page.evaluate(_CATCH_POSTS)
    page.evaluate("localStorage.setItem('virtual-ride:resume', JSON.stringify({ gid: 9, uid: 1, s: 3000 }))")
    said = page.locator("#pauseLeave")
    page.click("#btnPause")
    page.click("#btnFinish")  # Save pressed once, then the other button: that one is asked for
    page.click("#btnQuit")
    expect(said).to_have_text(page.evaluate(_ASKED, "pause.quit"))
    assert page.evaluate("[phase, posts.length]") == ["race", 0]
    page.wait_for_timeout(900)  # a press of its own, not a double click's second half
    page.click("#btnQuit")
    got = page.evaluate("[phase, Records.data.history.length, posts.map(p => p[0])]")
    assert got == ["menu", 0, ["/groups/9/leave"]], got
    assert dialogs.said == []
    # nothing of it kept to come back to, and its card says so at once
    assert page.evaluate("localStorage.getItem('virtual-ride:resume')") is None
    expect(page.locator('#mpGroups .mp-group[data-gid="9"] .go')).to_have_text(page.evaluate("t('mp.left')"))


@pytest.mark.django_db(transaction=True)
def test_a_group_race_left_on_its_line_before_its_start_asks_nothing_and_takes_one_back(page: Page, live_server):
    """Left on its line a minute before its start: nothing asked, nothing told the site, and the race waits for its
    rider again -- its line takes them by itself before the start."""
    _trainer_in_its_menu(page, live_server)
    dialogs = _Dialogs(page)
    page.evaluate(_GATHERED, ["race", "center", False])
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { groupRide.startAt = groupRide.raceAt = Date.now() + 60e3; MP.started.add(9); }")
    page.evaluate(_CATCH_POSTS)
    page.click("#btnPause")
    expect(page.locator("#btnFinish")).to_be_disabled()
    page.click("#btnQuit")
    assert dialogs.said == []
    assert page.evaluate("[phase, posts.length, MP.started.has(9)]") == ["menu", 0, False]


@pytest.mark.django_db(transaction=True)
def test_a_group_s_start_passing_with_the_pause_open_brings_its_save_alive(page: Page, live_server):
    """A group's pause stops nothing: its start passes with the pause open, and Save comes alive with it."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_GATHERED, ["race", "center", False])
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.click("#btnPause")
    expect(page.locator("#btnFinish")).to_be_disabled()
    page.evaluate("() => { groupRide.startAt = groupRide.raceAt = Date.now() - 100; cdT = .05; drawFrame(100); }")
    assert page.evaluate("phase") == "race"
    expect(page.locator("#pauseM")).to_be_visible()
    expect(page.locator("#btnFinish")).to_be_enabled()
    expect(page.locator("#pauseNothing")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_a_ride_together_left_unsaved_asks_nothing_and_keeps_it_to_carry_on(page: Page, live_server):
    """Left unsaved, a ride together is not left: nothing asked, nothing told the site, and what the browser kept of
    it stays for its card's "Continue" to carry on, track and all."""
    _trainer_in_its_menu(page, live_server)
    dialogs = _Dialogs(page)
    _riding(page, "ride", "center")
    page.evaluate(_CATCH_POSTS)
    page.evaluate("localStorage.setItem('virtual-ride:resume', JSON.stringify({ gid: 9, uid: 1, s: 3000 }))")
    page.click("#btnPause")
    page.click("#btnQuit")
    assert dialogs.said == []
    assert page.evaluate("[phase, posts.length, JSON.parse(localStorage.getItem('virtual-ride:resume')).gid]") == [
        "menu",
        0,
        9,
    ]


# a race on the Central loop under way for ten minutes, its member the page's rider: `left` whether they left it by
# hand, `abandons` whether leaving it now would be that (the site says)
_CARD = """({ left, abandons }) => {
    MP.offset = 0; MP.status = 'on'; mpSchedule = () => {};
    Records.me = Object.assign({}, Records.me || {}, { authenticated: true, user_id: 1 });
    MP.groups = [{ id: 9, route: 'center', route_name: 'Center', host: { user_id: 2, name: 'Organizer' },
        is_member: true, is_host: false, members: [{ user_id: 1, name: 'Anna' }, { user_id: 2, name: 'Organizer' }],
        cancelled: false, wind_ms: 0, wind_from_deg: 0, start_at: new Date(Date.now() - 600e3).toISOString(),
        kind: 'race', mode: 'group', group_gap_s: 0, itt_interval_s: 30, draft_between_groups: true, loop: true,
        start_m: 0, finish_m: null, controls: [], resume_m: abandons ? 3020 : null, resume_finished_s: null, left,
        abandons }];
    renderMP();
}"""


@pytest.mark.django_db(transaction=True)
def test_the_card_of_a_race_left_says_so_and_takes_its_rider_no_more(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_CARD, {"left": True, "abandons": False})
    card = page.locator('#mpGroups .mp-group[data-gid="9"]')
    expect(card).to_be_visible()
    expect(card.locator(".go")).to_have_text(page.evaluate("t('mp.left')"))
    expect(card.locator(".go")).to_be_disabled()
    expect(card.locator(".act")).to_have_class(re.compile(r"\bhidden\b"))  # nothing to leave again
    assert page.evaluate("[mpMyGroup() || null, mpStartTarget()]") == [None, None]  # no line takes them by itself


@pytest.mark.django_db(transaction=True)
def test_a_race_left_for_good_keeps_its_rider_from_no_other_race_within_the_hour(page: Page, live_server):
    """Its rider stays its member, marked left: it greyed out Join on another race starting within an hour of it."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_CARD, {"left": True, "abandons": False})
    page.evaluate(
        """() => { const at = new Date(Date.now() + 20 * 60e3).toISOString();
            MP.groups.push(Object.assign({}, MP.groups[0], { id: 10, is_member: false, left: false, start_at: at,
                members: [{ user_id: 2, name: 'Organizer' }] }));
            renderMP(); }"""
    )
    join = page.locator('#mpGroups .mp-group[data-gid="10"] .act')
    expect(join).to_have_text(page.evaluate("t('mp.join')"))
    expect(join).to_be_enabled()


@pytest.mark.django_db(transaction=True)
def test_the_lobby_s_next_list_keeps_a_race_left_until_the_site_answers(page: Page, live_server):
    """The lobby asks again moments after leaving: an answer from before the site took the leave put "Continue" back
    on the card for a call, a way back into the race."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_CARD, {"left": False, "abandons": True})
    page.evaluate(
        """async () => {
            Site.req = (method, url) => url.endsWith('/leave') ? new Promise(() => {}) : Promise.resolve({
                server_now: new Date().toISOString(), online: [], riders: [],
                groups: MP.groups.map(g => Object.assign({}, g, { left: false })) });
            mpLeave(9); await mpPoll(); renderMP(); }"""
    )
    expect(page.locator('#mpGroups .mp-group[data-gid="9"] .go')).to_have_text(page.evaluate("t('mp.left')"))


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("abandons", [True, False])
def test_leaving_from_its_card_a_race_one_rode_asks_first(page: Page, live_server, abandons: bool):
    """Leaving from its card a race one rode past one's start and has not finished is leaving it for good too: asked
    as the pause asks -- refused, nothing sent; agreed, left. One the site says is not that is left at once."""
    _trainer_in_its_menu(page, live_server)
    dialogs = _Dialogs(page)
    page.evaluate(_CARD, {"left": False, "abandons": abandons})
    page.evaluate(_CATCH_POSTS)
    leave = page.locator('#mpGroups .mp-group[data-gid="9"] .act')
    expect(leave).to_have_text(page.evaluate("t('mp.leave')"))
    if abandons:
        leave.evaluate("b => b.click()")
        assert dialogs.said == [page.evaluate("t('mp.leaveRace')")]
        assert page.evaluate("posts.length") == 0
        dialogs.agree = True
    leave.evaluate("b => b.click()")
    page.wait_for_function("posts.length > 0", polling=100)
    assert page.evaluate("posts.map(p => p[0])") == ["/groups/9/leave"]
    assert len(dialogs.said) == (2 if abandons else 0), dialogs.said  # refused, then agreed


@pytest.mark.django_db(transaction=True)
def test_a_ride_after_a_race_its_event_holds_shows_no_link_to_that_event(page: Page, live_server):
    """The results of a race an event holds link its page; a free ride after it kept showing that link."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "center", event=True)
    page.evaluate("() => { me.s = world.FIN - .5; drawFrame(200); }")  # over its line, cooling down
    page.click("#btnPause")
    page.click("#btnFinish")
    expect(page.locator("#resEvent")).to_be_visible()
    page.evaluate("() => { startMenu(); settings.mode = 'free'; settings.bots = 0; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { phase = 'race'; raceT = 30; me.stats.t = 30; me.stats.dist = 200; }")
    page.click("#btnPause")
    page.click("#btnFinish")
    expect(page.locator("#resM")).to_be_visible()
    expect(page.locator("#resEvent")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_what_leaving_does_is_in_view_on_a_phone_held_sideways(page: Page, live_server):
    """On a small phone held sideways the pause's card scrolls: the words a first press says were below its edge."""
    page.set_viewport_size({"width": 667, "height": 320})
    _trainer_in_its_menu(page, live_server, "kk")
    _riding(page, "race", "center")
    page.click("#btnPause")
    page.evaluate("document.getElementById('btnFinish').click()")
    box = page.evaluate(
        """() => { const s = $('#pauseLeave').getBoundingClientRect(), c = $('#pauseLeave').closest('.card');
            const r = c.getBoundingClientRect(); return [s.bottom <= r.bottom + 1, s.top >= r.top - 1]; }"""
    )
    assert box == [True, True], box


# the page's devices reading as a meter, a cadence sensor and a strap would, whatever is connected
_READING = "() => { Sensors.reading = metric => ({ power: 180, cadence: 77, hr: 121 })[metric] ?? null; }"
# ten seconds of frames on a pause: [points in the track, metres ridden, the place on the road] before and after
_PAUSED_TEN_SECONDS = """() => { paused = true; drawFrame(200);
    const state = () => [me.track.length, me.stats.dist, me.s], before = state();
    for (let i = 0; i < 50; i++) drawFrame(200);
    return [before, state()]; }"""


@pytest.mark.django_db(transaction=True)
def test_a_pause_shows_what_the_devices_read_while_the_ride_stands_and_writes_nothing(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page, "ride", "center")
    page.evaluate(_READING)
    before, after = page.evaluate(_PAUSED_TEN_SECONDS)
    assert before == after
    # the plates say the pedals, the meter and the strap as they read: no zeros, nothing of the demo's
    expect(page.locator("#vPower")).to_have_text("180")
    expect(page.locator("#vCad")).to_have_text("77")
    expect(page.locator("#vHR")).to_have_text("121")
    # with no device the demo rides by itself, and stands with the ride it pauses: 215 W would turn its pedals at 88
    page.evaluate("() => { Sensors.reading = () => null; setDemo(demoPos(215)); }")
    page.evaluate(_PAUSED_TEN_SECONDS)
    expect(page.locator("#vPower")).to_have_text("0")
    expect(page.locator("#vCad")).to_have_text("0")
