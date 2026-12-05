"""The others drawn where they are, without jerks (tmp/tasks.txt task 7: in a group the others jerked, and the rider
against them): each page says when it read the state it sends, by the site's clock as it reckons it from its quickest
answers, and a rider's state is aged from that moment to now -- their way to the site, the site's own time and the
answer's way back all in it."""

import itertools

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _trainer_in_its_menu
from tests.e2e.test_virtual_ride_hidden import _riding

# a rider beside the page's own, as the site gives them
_BORIS = """(extra) => Object.assign({ user_id: 5, name: 'Boris', route: world.route.id, distance_m: me.s + 50,
    speed_ms: 10, lane_m: 2, power_w: 200, cadence_rpm: 90, age_s: 0 }, extra || {})"""


@pytest.mark.django_db(transaction=True)
def test_the_site_s_clock_is_taken_from_the_quickest_of_the_last_answers(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    offsets = page.evaluate(
        """() => {
            MP.clock = []; const seen = [];
            mpClock(0, 100, 1050); seen.push(MP.offset);   // 0.1 s there and back: the site's clock 1 s ahead
            mpClock(1000, 1900, 2750); seen.push(MP.offset); // held up on the way: its middle 0.3 s off
            // the quick one gone from the last answers, the quickest of those left
            for (let i = 0; i < MP_CLOCK_N - 1; i++) mpClock(0, 500, 1350);
            seen.push(MP.offset);
            return seen;
        }"""
    )
    assert offsets == [1000, 1000, 1100]


@pytest.mark.django_db(transaction=True)
def test_the_answers_from_before_the_page_s_clock_was_set_are_left_out(page: Page, live_server):
    """Kept, the quickest of them held the old offset for 20 answers, and the race's crossings went to its protocol
    that far off (review, 2026-12-06)."""
    _trainer_in_its_menu(page, live_server)
    after = page.evaluate(
        """() => {
            MP.clock = [];
            for (let i = 0; i < 3; i++) mpClock(0, 100, 1050);  // the site's clock 1 s ahead, 0.1 s there and back
            // the page's clock set 2 s back: the site's 3 s ahead now, by a slower answer
            mpClock(0, 300, 3150);
            return [MP.offset, MP.clock.length];
        }"""
    )
    assert after == [3000, 1]


@pytest.mark.django_db(transaction=True)
def test_a_call_while_the_page_s_clock_was_set_back_is_timed_by_the_page_s_own(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    got = page.evaluate(
        """async () => {
            MP.status = 'on'; MP.clock = []; mpSchedule = () => {}; const real = Date.now; let shift = 0;
            Date.now = () => real() + shift;
            // the site's clock 5 s ahead of the real one, read in the middle of a call of 0.2 s by the page's own
            // clock, during which the page's real one was set 2 s back
            Site.post = async () => { shift -= 2000; takeTime(200); const at = new Date(real() + 5000 - 100);
                return { server_now: at.toISOString(), online: [], riders: [], groups: [] }; };
            MP.busy = false; await mpPoll(); Date.now = real;
            return [MP.clock[0].rtt, MP.offset];
        }"""
    )
    # 0.2 s there and back, not a time below nothing that stood the quickest for 20 answers, half the step off
    assert got[0] == 200 and got[1] == pytest.approx(7000, abs=30), got


@pytest.mark.django_db(transaction=True)
def test_a_riding_page_says_when_it_read_the_state_it_sends_once_it_knows_the_site_s_clock(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    said = page.evaluate(
        """async () => {
            MP.status = 'on'; MP.clock = []; mpSchedule = () => {}; const sent = [], real = Date.now; let shift = 0;
            Date.now = () => real() + shift;
            // the site's clock 5 s ahead of the page's
            Site.post = async (url, body) => { sent.push([body.at_ms, lastWall]);
                return { server_now: new Date(Date.now() + 5000).toISOString(), online: [], riders: [], groups: [] }; };
            MP.busy = false; await mpPoll();
            // the next call goes half a second after the ride's last step
            shift = 500; MP.busy = false; await mpPoll(); Date.now = real;
            return sent.map(([at, stepped]) => at == null ? null : at - stepped);
        }"""
    )
    # the first call knows nothing of the site's clock yet, and says nothing; the next one the moment of the ride's
    # last step, which its state is of, not the moment it went
    assert said[0] is None and said[1] == pytest.approx(5000, abs=15), said


@pytest.mark.django_db(transaction=True)
def test_a_rider_s_state_is_aged_to_now_the_answer_s_way_here_counted(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    age = page.evaluate(
        f"""() => {{
            // read 0.5 s before the answer's own time on the site, which was 0.3 s ago
            MP.offset = 0; MP.serverNow = Date.now() - 300; MP.riders = [({_BORIS})({{ age_s: .5 }})];
            mpSyncRemotes(); const b = bots.find(x => x.uid === 5);
            return (performance.now() - b.sampleT) / 1000;
        }}"""
    )
    assert age == pytest.approx(0.8, abs=0.03)


# Boris met at 10 m/s, then the page's frames stepped on, its clock with them: steps of 1/60 s -> his metres past his
# last state, each step
_FOLLOW = """(steps) => {
    const b = bots.find(x => x.uid === 5), at = [];
    for (let i = 1; i <= steps; i++) { takeTime(1000 / 60); mpStepRemote(b, 1 / 60); at.push(b.s - b.sampleS); }
    return at;
}"""


@pytest.mark.django_db(transaction=True)
def test_a_rider_is_drawn_where_they_are_reckoned_to_be_not_a_quarter_second_of_their_speed_behind(
    page: Page, live_server
):
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    page.evaluate(f"() => {{ MP.serverNow = null; MP.riders = [({_BORIS})()]; mpSyncRemotes(); }}")
    ridden = page.evaluate(_FOLLOW, 60)
    # a second on at 10 m/s: 10 m, not the 7.5 m an easing towards it left him at (2.4 m behind, as the others saw him)
    assert ridden[-1] == pytest.approx(10, abs=0.01)
    assert all(b - a == pytest.approx(10 / 60, abs=1e-6) for a, b in itertools.pairwise(ridden))


@pytest.mark.django_db(transaction=True)
def test_a_new_state_s_difference_fades_out_instead_of_moving_the_rider_at_once(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    page.evaluate(f"() => {{ MP.serverNow = null; MP.riders = [({_BORIS})()]; mpSyncRemotes(); }}")
    page.evaluate(_FOLLOW, 60)
    moved = page.evaluate(
        f"""() => {{
            const b = bots.find(x => x.uid === 5), drawn = b.s;
            // his next state puts him 1.5 m further on than he was reckoned to be
            MP.riders = [({_BORIS})({{ distance_m: drawn + 1.5 }})]; mpSyncRemotes();
            return [b.s - drawn, b.off];
        }}"""
    )
    # where he is drawn stays as it was; the difference is what fades
    assert moved[0] == 0 and moved[1] == pytest.approx(-1.5, abs=0.01), moved
    ahead = page.evaluate(_FOLLOW, 90)
    # a frame on he has moved from where he was drawn (1.5 m short of his new metres) his own sixth of a metre and a
    # sliver of the 1.5 m, not all of it; 1.5 s on, nearly none of it is left
    assert ahead[0] + 1.5 == pytest.approx(10 / 60 + 1.5 * (1 - 2.718281828 ** (-1 / 30)), abs=0.01), ahead[:3]
    assert ahead[-1] == pytest.approx(15 - 1.5 * 2.718281828**-3, abs=0.01)


@pytest.mark.django_db(transaction=True)
def test_a_rider_further_off_than_the_fade_takes_is_put_where_their_state_says(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    put = page.evaluate(
        f"""() => {{
            MP.serverNow = null; MP.riders = [({_BORIS})()]; mpSyncRemotes();
            const b = bots.find(x => x.uid === 5), drawn = b.s;
            MP.riders = [({_BORIS})({{ distance_m: drawn + MP_SNAP_M + 40 }})]; mpSyncRemotes();
            return [b.s - drawn, b.off];
        }}"""
    )
    assert put == [pytest.approx(100, abs=0.01), 0], put


@pytest.mark.django_db(transaction=True)
def test_a_rider_whose_page_went_off_stands_where_the_site_has_them_as_they_turn_grey(page: Page, live_server):
    """Carried on past their last state while their page was silent, a rider gone glided backwards to where the site
    stood them grey, 35 m at 36 km/h (review, 2026-12-06): they stand there as they turn grey, as if fallen there."""
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    moved = page.evaluate(
        f"""() => {{
            MP.serverNow = null; MP.riders = [({_BORIS})()]; mpSyncRemotes();
            const b = bots.find(x => x.uid === 5), last = b.sampleS;
            takeTime(15000); mpStepRemote(b, 15);  // silent for 15 s: carried on, then slowed to a stand
            const carried = b.s - last;
            MP.riders = [({_BORIS})({{ distance_m: last, speed_ms: 0, away: true }})]; mpSyncRemotes();
            return [carried, b.s - last, b.off, b.away];
        }}"""
    )
    assert moved == [pytest.approx(35), 0, 0, True], moved


@pytest.mark.django_db(transaction=True)
def test_a_rider_whose_states_are_exact_is_drawn_where_they_are_not_behind(page: Page, live_server):
    """Measured from where he was drawn at the frame before an answer, his ride since that frame was taken for a
    difference and faded out: behind with every state (review, 2026-12-06)."""
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    behind = page.evaluate(
        f"""() => {{
            MP.serverNow = null; MP.riders = [({_BORIS})()]; mpSyncRemotes();
            const b = bots.find(x => x.uid === 5), t0 = performance.now(), s0 = b.sampleS;
            const there = () => s0 + 10 * (performance.now() - t0) / 1000;
            // frames of 1/60 s, and each second a state saying exactly where he is, 10 ms after a frame
            for (let k = 0; k < 5; k++) {{
                for (let i = 0; i < 60; i++) {{ takeTime(1000 / 60); mpStepRemote(b, 1 / 60); }}
                takeTime(10); MP.riders = [({_BORIS})({{ distance_m: there() }})]; mpSyncRemotes();
            }}
            takeTime(1000 / 60); mpStepRemote(b, 1 / 60);
            return there() - b.s;
        }}"""
    )
    assert behind == pytest.approx(0, abs=1e-6)


@pytest.mark.django_db(transaction=True)
def test_on_a_paused_screen_the_others_stand_where_they_were_drawn(page: Page, live_server):
    """A paused ride, or one taking a photo, takes no steps: the others stood still on it, but measured from where they
    stood, each state's difference grew with their ride until they were put 60 m on, every 6 s (review, 2026-12-06)."""
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    drawn = page.evaluate(
        f"""() => {{
            MP.serverNow = null; MP.riders = [({_BORIS})()]; mpSyncRemotes();
            const b = bots.find(x => x.uid === 5), at = [b.s];
            paused = true;
            for (let i = 0; i < 10; i++) {{
                drawFrame(1000); MP.riders = [({_BORIS})({{ distance_m: b.sampleS + 10 }})];
                mpSyncRemotes(); at.push(b.s);
            }}
            return at;
        }}"""
    )
    assert drawn == [drawn[0]] * 11, drawn


@pytest.mark.django_db(transaction=True)
def test_each_step_of_a_long_frame_reckons_the_others_at_its_own_moment(page: Page, live_server):
    """A frame is ridden in steps of 50 ms; each reckoned the others at the frame's end, its wakes and checkpoints
    measured against where they would be later (review, 2026-12-06)."""
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    before_end = page.evaluate(
        f"""() => {{
            MP.serverNow = null; MP.riders = [({_BORIS})()]; mpSyncRemotes();
            const seen = [], real = mpStepRemote;
            mpStepRemote = (b, dt, now) => {{ seen.push(now); real(b, dt, now); }};
            drawFrame(200); mpStepRemote = real;  // four steps
            return seen.map(at => at == null ? null : performance.now() - at);
        }}"""
    )
    assert before_end == pytest.approx([150, 100, 50, 0]), before_end


@pytest.mark.django_db(transaction=True)
def test_a_call_the_site_does_not_answer_in_time_is_given_up(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.route("**/api/v1/virtual-ride/presence", lambda route: None)  # never answered
    gave_up = page.evaluate(
        """async () => {
            const t0 = Date.now();  // the real clock: the page's own is the test's (_FRAMES)
            try { await Site.post('/presence', {}, 300); return 'answered'; }
            catch (e) { return [e.name, Date.now() - t0]; }
        }"""
    )
    # given up once its wait was over, and not long after: a busy runner's timer may fire tens of ms late
    assert gave_up[0] == "AbortError" and 250 <= gave_up[1] < 2000, gave_up


@pytest.mark.django_db(transaction=True)
def test_a_call_given_up_is_made_again_at_once_each_next_one_waited_for_twice_as_long(page: Page, live_server):
    """One never answered held every later call back: the others stood still on the rider's screen, and the rider on
    theirs (tmp/tasks.txt task 7). Doubling the wait each time, a slow line still gets its answers."""
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    seen = page.evaluate(
        """async () => {
            MP.status = 'on'; const waited = [], next = []; mpSchedule = ms => next.push(ms);
            Site.post = async (url, body, patience) => {
                waited.push(patience); throw new DOMException('late', 'AbortError'); };
            for (let i = 0; i < 4; i++) { MP.busy = false; await mpPoll(); }
            Site.post = async (url, body, patience) => { waited.push(patience);
                return { server_now: new Date().toISOString(), online: [], riders: [], groups: [] }; };
            for (let i = 0; i < 2; i++) { MP.busy = false; await mpPoll(); }
            return { waited, next };
        }"""
    )
    assert seen == {"waited": [3000, 6000, 12000, 12000, 12000, 3000], "next": [0, 0, 0, 0, 1000, 1000]}, seen


@pytest.mark.django_db(transaction=True)
def test_after_an_answer_the_next_call_is_waited_for_twice_as_long_as_it_took(page: Page, live_server):
    """Put back to 3 s after every answer, a site answering in 4 s had every other call given up: fewer answers, and
    more calls for it to serve (review, 2026-12-06)."""
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    waited = page.evaluate(
        """async () => {
            MP.status = 'on'; mpSchedule = () => {}; const waited = [], real = Date.now; let shift = 0;
            Date.now = () => real() + shift;
            for (const took of [2500, 4000, 7000, 200, 0]) {
                Site.post = async (url, body, patience) => { waited.push(patience); shift += took;
                    return { server_now: new Date(Date.now()).toISOString(), online: [], riders: [], groups: [] }; };
                MP.busy = false; await mpPoll();
            }
            Date.now = real; return waited;
        }"""
    )
    # the calls' own real time aside: a millisecond or two of it
    assert waited == pytest.approx([3000, 5000, 8000, 12000, 3000], abs=50), waited


@pytest.mark.django_db(transaction=True)
def test_a_rider_whose_states_stop_coming_slows_to_a_stop_instead_of_standing_at_once(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    ahead = page.evaluate("() => [2.5, 2.501, 3.5, 3.501, 4.5, 30].map(age => mpAhead(10, age))")
    # at their speed for 2.5 s, and on at it past them, not stood still at once
    assert ahead[0] == 25 and (ahead[1] - ahead[0]) / 0.001 == pytest.approx(10, abs=0.01), ahead
    # then slowing evenly: a second on, at half their speed, 7.5 m further
    assert ahead[2] == pytest.approx(32.5) and (ahead[3] - ahead[2]) / 0.001 == pytest.approx(5, abs=0.01), ahead
    # and standing 2 s on, a second of their speed further, there for good -- not creeping on 6 s later
    assert ahead[4] == pytest.approx(35) and ahead[5] == pytest.approx(35), ahead
