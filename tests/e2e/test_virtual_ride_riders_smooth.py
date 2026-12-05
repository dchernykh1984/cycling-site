"""The others drawn where they are, without jerks (tmp/tasks.txt task 7: in a group the others jerked, and the rider
against them): each page says when it read the state it sends, by the site's clock as it reckons it from its quickest
answers, and a rider's state is aged from that moment to now -- their way to the site, the site's own time and the
answer's way back all in it."""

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
def test_a_riding_page_says_when_it_read_the_state_it_sends_once_it_knows_the_site_s_clock(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    said = page.evaluate(
        """async () => {
            MP.status = 'on'; MP.clock = []; mpSchedule = () => {}; const sent = [];
            // the site's clock 5 s ahead of the page's
            Site.post = async (url, body) => { sent.push([body.at_ms, Date.now()]);
                return { server_now: new Date(Date.now() + 5000).toISOString(), online: [], riders: [], groups: [] }; };
            MP.busy = false; await mpPoll(); MP.busy = false; await mpPoll();
            return sent.map(([at, now]) => at == null ? null : at - now);
        }"""
    )
    # the first call knows nothing of the site's clock yet, and says nothing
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
