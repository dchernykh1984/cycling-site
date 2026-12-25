"""A ride the site cannot take as it ends -- the internet gone, the site deployed (issue #730): the web page keeps it in
the browser under its member and sends it by itself, never twice -- with the site's answers to the page, as the page
opens, or by "Send again" -- and the results say why it is not on the site yet."""

import pytest
from playwright.sync_api import Page, expect

from registrations.tests import make_user
from tests.e2e.conftest import inject_session
from tests.e2e.test_virtual_ride import _trainer_in_its_menu
from tests.e2e.test_virtual_ride_hidden import _riding

# a member's page (user 5) whose site answers a ride's save with `answer` -- a status, or 'ok' -- and its other calls
# as an empty lobby; the rides it was sent, by their client ids, in `rides`
_SITE = """() => {
    Records.synced = true; Records.me = Object.assign({}, Records.me, { user_id: 5, authenticated: true });
    window.rides = []; window.answer = 502; window.hold = false; window.held = [];
    Site.post = async (url, body) => {
        if (url === '/rides') {
            window.rides.push(body.client_id);
            if (window.hold) await new Promise(go => window.held.push(go)); // answered once the test lets it go
            const status = (window.answerFor || {})[body.client_id] || window.answer;
            if (status !== 'ok') throw Object.assign(new Error('HTTP ' + status), { status });
            return { ride: { id: 9, client_id: body.client_id }, records: [] };
        }
        return { server_now: new Date().toISOString(), online: [], riders: [], groups: [] };
    };
    window.who = 5; // whom the site takes the page's calls for: the browser's session (Records.stillMe)
    Site.get = async path => (path === '/me' ? { authenticated: true, user_id: window.who } : new Promise(() => {}));
}"""
# the member's kept rides, by their client ids: each under a key of its own
_KEPT = (
    "uid => Object.keys(localStorage).filter(k => k.startsWith('virtual-ride:unsent:' + uid + ':'))"
    ".map(k => JSON.parse(localStorage.getItem(k)).client_id).sort()"
)


def _ride_ended_unsent(page: Page, live_server) -> str:
    """A member's free ride ended while the site answers 502: its client id."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_SITE)
    _riding(page)
    page.click("#btnPause")
    page.click("#btnFinish")
    expect(page.locator("#btnSendAgain")).to_be_visible()
    return page.evaluate("window.rides[0]")


@pytest.mark.django_db(transaction=True)
def test_a_ride_the_site_cannot_take_is_kept_said_and_sent_once_the_site_answers(page: Page, live_server):
    sent = _ride_ended_unsent(page, live_server)
    box = page.locator("#resRec")
    for said in ("t('rec.notOnSite')", "t('rec.whySite')", "t('rec.keptHere')"):
        expect(box).to_contain_text(page.evaluate(said))
    assert page.evaluate(_KEPT, 5) == [sent]
    assert page.evaluate("Records.data.history[0].waiting") is True  # the history says it is not sent yet
    # the site back: its first answer to the page takes the ride there, the same one
    page.evaluate("() => { window.answer = 'ok'; MP.status = 'on'; mpPoll(); }")
    expect(box).to_contain_text(page.evaluate("t('rec.sentNow')"))
    assert page.evaluate("window.rides") == [sent, sent]
    assert page.evaluate(_KEPT, 5) == []


@pytest.mark.django_db(transaction=True)
def test_send_again_sends_it_at_once_and_a_failure_says_why_again(page: Page, live_server):
    sent = _ride_ended_unsent(page, live_server)
    page.evaluate("() => { window.answer = 401; }")  # signed out on another page meanwhile
    page.click("#btnSendAgain")
    expect(page.locator("#resRec")).to_contain_text(page.evaluate("t('rec.whySignedOut')"))
    assert page.evaluate(_KEPT, 5) == [sent]
    page.evaluate("() => { window.answer = 'ok'; }")
    page.click("#btnSendAgain")
    expect(page.locator("#resRec")).to_contain_text(page.evaluate("t('rec.sentNow')"))
    assert page.evaluate(_KEPT, 5) == []


@pytest.mark.django_db(transaction=True)
def test_a_ride_the_site_refuses_for_itself_is_not_kept_and_its_reason_is_said(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_SITE)
    page.evaluate("() => { window.answer = 422; }")
    _riding(page)
    page.click("#btnPause")
    page.click("#btnFinish")
    expect(page.locator("#resRec")).to_contain_text(page.evaluate("t('rec.notSaved')"))
    expect(page.locator("#btnSendAgain")).to_have_count(0)
    assert page.evaluate(_KEPT, 5) == []


@pytest.mark.django_db(transaction=True)
def test_a_ride_the_browser_cannot_keep_asks_before_the_page_closes_until_it_is_sent(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_SITE)
    page.evaluate(
        """() => { const put = Storage.prototype.setItem;  // the browser's storage full
            Storage.prototype.setItem = function (k, v) {
                if (k.includes('unsent')) throw new Error('QuotaExceededError');
                return put.call(this, k, v);
            }; }"""
    )
    _riding(page)
    page.click("#btnPause")
    page.click("#btnFinish")
    expect(page.locator("#resRec")).to_contain_text(page.evaluate("t('rec.notKept')"))
    # closing the page: whether it asks first
    closing = (
        "() => { const e = new Event('beforeunload', { cancelable: true }); "
        "dispatchEvent(e); return e.defaultPrevented; }"
    )
    assert page.evaluate(closing) is True
    page.evaluate("() => { window.answer = 'ok'; }")
    page.click("#btnSendAgain")
    expect(page.locator("#resRec")).to_contain_text(page.evaluate("t('rec.sentNow')"))
    assert page.evaluate(closing) is False


@pytest.mark.django_db(transaction=True)
def test_a_member_s_kept_ride_goes_only_as_that_member(page: Page, live_server):
    # the page's member stays as it opened; the browser's session may be another's by now -- signed out on another
    # page and another signed in there: their rides went to that one (review, cycle 1)
    sent = _ride_ended_unsent(page, live_server)
    page.evaluate("() => { window.answer = 'ok'; window.who = 6; }")
    page.click("#btnSendAgain")
    expect(page.locator("#resRec")).to_contain_text(page.evaluate("t('rec.whySignedOut')"))
    assert page.evaluate("window.rides") == [sent]  # none of it as another member
    page.evaluate("() => { window.who = 5; }")
    page.click("#btnSendAgain")
    page.wait_for_function("window.rides.length === 2", polling=100)
    assert page.evaluate("window.rides") == [sent, sent]


@pytest.mark.django_db(transaction=True)
def test_the_results_say_why_a_ride_is_not_on_the_site(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    why = page.evaluate(
        """() => [whyUnsent({ status: 503 }), whyUnsent({ status: 429 }), whyUnsent({ status: 401 }),
                  whyUnsent({ name: 'AbortError' }), whyUnsent(new TypeError('Failed to fetch'))]"""
    )
    assert why == page.evaluate(
        "[t('rec.whySite'), t('rec.whySite'), t('rec.whySignedOut'), t('rec.whyLate'), t('rec.whyUnreachable')]"
    )
    page.context.set_offline(True)
    assert page.evaluate("whyUnsent(new TypeError('Failed to fetch'))") == page.evaluate("t('rec.whyOffline')")
    page.context.set_offline(False)


@pytest.mark.django_db(transaction=True)
def test_every_ride_the_browser_cannot_keep_stays_in_the_page_till_it_is_sent(page: Page, live_server):
    # one slot: a second ride the browser could not keep took the first one's place, its only copy (review, cycle 1)
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_SITE)
    page.evaluate(
        """() => { const put = Storage.prototype.setItem;  // the browser's storage full
            Storage.prototype.setItem = function (k, v) {
                if (k.includes('unsent')) throw new Error('QuotaExceededError');
                return put.call(this, k, v);
            }; }"""
    )
    for _ride in range(2):
        _riding(page)
        page.click("#btnPause")
        page.click("#btnFinish")
        expect(page.locator("#btnSendAgain")).to_be_visible()
        page.evaluate("() => startMenu()")
    two = page.evaluate("window.rides")
    assert len(set(two)) == 2 and page.evaluate("Records.unkept.map(b => b.client_id)") == two
    page.evaluate("() => { window.answer = 'ok'; Records.sendWaiting(true); }")
    page.wait_for_function("Records.unkept.length === 0", polling=100)
    assert sorted(page.evaluate("window.rides")[2:]) == sorted(two)


@pytest.mark.django_db(transaction=True)
def test_closing_asks_while_the_first_try_of_a_ride_the_browser_cannot_keep_is_out(page: Page, live_server):
    # it asked only once that try had failed: a page closed at once lost the ride (review, cycle 1)
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_SITE)
    page.evaluate(
        """() => { const put = Storage.prototype.setItem;  // the browser's storage full
            Storage.prototype.setItem = function (k, v) {
                if (k.includes('unsent')) throw new Error('QuotaExceededError');
                return put.call(this, k, v);
            };
            const post = Site.post;  // the save's first try out till the test lets it answer
            Site.post = (url, body) => url !== '/rides' ? post(url, body)
                : new Promise(done => { window.release = () => done(post(url, body)); }); }"""
    )
    _riding(page)
    page.click("#btnPause")
    page.click("#btnFinish")
    page.wait_for_function("typeof window.release === 'function'", polling=100)
    closing = (
        "() => { const e = new Event('beforeunload', { cancelable: true }); "
        "dispatchEvent(e); return e.defaultPrevented; }"
    )
    assert page.evaluate(closing) is True
    page.evaluate("() => { window.answer = 'ok'; window.release(); }")
    page.wait_for_function("Records.unkept.length === 0", polling=100)
    assert page.evaluate(closing) is False


@pytest.mark.django_db(transaction=True)
def test_a_ride_the_site_cannot_take_now_keeps_no_other_back(page: Page, live_server):
    # the round stopped at the first ride the site answered 5xx: one it could never write held every later one back,
    # and went again with its whole track every minute (review, cycle 1)
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_SITE)
    for _ride in range(2):
        _riding(page)
        page.click("#btnPause")
        page.click("#btnFinish")
        expect(page.locator("#btnSendAgain")).to_be_visible()
        page.evaluate("() => startMenu()")
    first, _second = page.evaluate("window.rides")
    page.evaluate(
        "ids => { window.answer = 'ok'; window.answerFor = { [ids[0]]: 503 }; Records.sendWaiting(true); }", [first]
    )
    page.wait_for_function("window.rides.length === 4", polling=100)
    assert page.evaluate(_KEPT, 5) == [first]


@pytest.mark.django_db(transaction=True)
def test_send_again_says_a_ride_sent_from_another_page_is_on_the_site(page: Page, live_server):
    # gone from the browser's kept rides -- another page of it sent the ride -- "Send again" stood at "Sending..."
    # (review, cycle 1)
    sent = _ride_ended_unsent(page, live_server)
    page.evaluate(
        "() => Object.keys(localStorage).filter(k => k.startsWith('virtual-ride:unsent:5:'))"
        ".forEach(k => localStorage.removeItem(k))"
    )
    page.click("#btnSendAgain")
    expect(page.locator("#resRec")).to_contain_text(page.evaluate("t('rec.sentNow')"))
    expect(page.locator("#btnSendAgain")).to_have_count(0)
    assert page.evaluate("window.rides") == [sent]


@pytest.mark.django_db(transaction=True)
def test_send_again_pressed_while_a_round_without_its_ride_is_out_sends_it_after(page: Page, live_server):
    # a round begun while the ride's first try was out holds another ride alone: "Send again" pressed then did nothing
    # and stood at "Sending..." (review, cycle 1)
    first = _ride_ended_unsent(page, live_server)
    page.evaluate("() => startMenu()")
    page.evaluate("() => { window.hold = true; }")
    _riding(page)
    page.click("#btnPause")
    page.click("#btnFinish")
    page.wait_for_function("window.held.length === 1", polling=100)  # the second ride's first try, out
    page.evaluate("() => { Records.sendWaiting(true); }")  # a round, the first ride alone in it
    page.wait_for_function("window.held.length === 2", polling=100)
    page.evaluate("() => window.held.shift()()")  # the first try answered 502
    expect(page.locator("#btnSendAgain")).to_be_visible()
    page.click("#btnSendAgain")
    page.evaluate(
        "() => { window.answer = 'ok'; window.hold = false; window.held.shift()(); }"
    )  # the round's ride sent
    expect(page.locator("#resRec")).to_contain_text(page.evaluate("t('rec.sentNow')"))
    second = page.evaluate("window.rides[1]")
    assert page.evaluate(_KEPT, 5) == [] and page.evaluate("window.rides").count(second) == 2 and first != second


@pytest.mark.django_db(transaction=True)
def test_a_kept_ride_the_site_refuses_later_is_listed_refused_with_its_reason(page: Page, live_server):
    # refused in a round out of the results' sight, it went without a word, the history saying "not sent yet" on
    # (review, cycle 1)
    sent = _ride_ended_unsent(page, live_server)
    page.evaluate("() => startMenu()")
    page.evaluate(
        """() => { window.answer = 422;
            const sum = { routes: [], peaks: {}, rides: 0, distance_km: 0, elevation_m: 0, time_s: 0 };
            Site.get = async path => (path === '/me' ? { authenticated: true, user_id: 5 }
                : path === '/records' ? sum : path.startsWith('/rides') ? [] : new Promise(() => {}));
            Records.sendWaiting(true); }"""
    )
    page.wait_for_function("Records.data.history.some(h => h.refused)", polling=100)
    assert page.evaluate("Records.data.history.filter(h => h.refused).map(h => [h.id, h.refused])") == [
        ["c" + sent, "HTTP 422"]
    ]
    assert page.evaluate(_KEPT, 5) == []


@pytest.mark.django_db(transaction=True)
def test_the_page_names_its_member_on_its_calls_so_the_site_refuses_another_s_session(page: Page, live_server):
    # the first try of a ride went with the browser's session, another member's by then (review, cycle 2): the site
    # refuses a call naming a member its session is not (api/auth.py PAGE_MEMBER_HEADER)
    _trainer_in_its_menu(page, live_server)
    named = page.evaluate(
        """async () => {
            const said = [];
            window.fetch = async (url, options) => { said.push(options.headers['X-Page-Member'] || null);
                                                     return new Response('{}', { status: 200 }); };
            Records.me = Object.assign({}, Records.me, { user_id: 5, authenticated: true });
            await Site.post('/rides', {});
            Records.me = { authenticated: false, user_id: null };
            await Site.post('/rides', {});
            return said;
        }"""
    )
    assert named == ["5", None]


@pytest.mark.django_db(transaction=True)
def test_send_again_for_a_ride_refused_meanwhile_says_the_refusal_not_that_it_is_on_the_site(page: Page, live_server):
    # refused by a round out as "Send again" was pressed, or by another page's, it was said to be on the site
    # (review, cycle 2)
    _ride_ended_unsent(page, live_server)
    page.evaluate(
        "() => { const b = Unsent.all(5)[0]; Unsent.drop(5, b.client_id); Unsent.refuse(5, b, 'Its route is gone'); }"
    )
    page.click("#btnSendAgain")
    box = page.locator("#resRec")
    expect(box).to_contain_text(page.evaluate("t('rec.notSaved')"))
    expect(box).to_contain_text("Its route is gone")
    expect(box).not_to_contain_text(page.evaluate("t('rec.sentNow')"))


@pytest.mark.django_db(transaction=True)
def test_send_again_while_the_site_is_deployed_says_so_not_that_it_was_late(page: Page, live_server):
    # the site's word on whom it takes the page for, a 502 as it is deployed, was said as "did not answer in time"
    # (review, cycle 2)
    _ride_ended_unsent(page, live_server)
    page.evaluate(
        """() => { Site.get = async path => {
                if (path === '/me') throw Object.assign(new Error('HTTP 502'), { status: 502 });
                return new Promise(() => {});
            }; }"""
    )
    page.click("#btnSendAgain")
    expect(page.locator("#resRec")).to_contain_text(page.evaluate("t('rec.whySite')"))


@pytest.mark.django_db(transaction=True)
def test_a_refusal_s_list_of_reasons_is_said_as_text(page: Page, live_server):
    # a validation's 422 names its reasons in a list: the history and the results said "[object Object]" (review)
    _trainer_in_its_menu(page, live_server)
    said = page.evaluate(
        """() => {
            const detail = [{ msg: 'Field required', loc: ['body', 'route'] }];
            try { Site.answer({ status: 422, data: { detail } }); } catch (e) { return e.message; }
        }"""
    )
    assert "Field required" in said and "[object Object]" not in said


@pytest.mark.django_db(transaction=True)
def test_a_ride_before_sent_during_the_next_one_s_results_writes_nothing_into_them(page: Page, live_server):
    # a race's cool-down shows its results: the ride before, sent then, wrote its own word into them (review, cycle 2)
    _ride_ended_unsent(page, live_server)
    page.evaluate("() => startMenu()")
    _riding(page)
    page.evaluate(
        "() => { $('#resRec').innerHTML = ''; me.cooling = true; window.answer = 'ok'; Records.sendWaiting(true); }"
    )
    page.wait_for_function("window.rides.length === 2", polling=100)
    page.wait_for_timeout(300)
    expect(page.locator("#resRec")).not_to_contain_text(page.evaluate("t('rec.sentNow')"))


@pytest.mark.django_db(transaction=True)
def test_an_answer_naming_no_ride_takes_nothing_and_the_ride_stays_kept(page: Page, live_server):
    # any 2xx counted as taken: an empty one -- a 204, a page that is no JSON -- let the kept ride go (review, cycle 2)
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_SITE)
    page.evaluate(
        """() => { const post = Site.post;
            Site.post = (url, body) => (url === '/rides' ? (window.rides.push(body.client_id), Promise.resolve(null))
                                                         : post(url, body)); }"""
    )
    _riding(page)
    page.click("#btnPause")
    page.click("#btnFinish")
    expect(page.locator("#btnSendAgain")).to_be_visible()
    assert page.evaluate(_KEPT, 5) == page.evaluate("window.rides")


@pytest.mark.django_db(transaction=True)
def test_a_ride_sent_by_another_page_of_the_browser_is_said_on_the_site_here(page: Page, live_server):
    # the results said "not on the site yet" after another page sent the ride, till "Send again" was pressed; and two
    # pages keeping and sending at once wrote over one list (review, cycle 2)
    _ride_ended_unsent(page, live_server)
    other = page.context.new_page()  # another page of the same browser, the same storage
    other.goto(page.url)
    other.evaluate(
        "() => Object.keys(localStorage).filter(k => k.startsWith('virtual-ride:unsent:5:'))"
        ".forEach(k => localStorage.removeItem(k))"  # it sent the ride
    )
    expect(page.locator("#resRec")).to_contain_text(page.evaluate("t('rec.sentNow')"))
    other.close()


@pytest.mark.django_db(transaction=True)
def test_dropping_one_kept_ride_never_takes_another_with_it(page: Page, live_server):
    # a drop on a list read before another page kept a ride wrote the list back without it (review, cycle 2)
    _trainer_in_its_menu(page, live_server)
    left = page.evaluate(
        """() => {
            Unsent.keep(5, { client_id: 'ride-a-0001', finished_at: '2026-12-23T10:00:00Z' });
            const read = Unsent.all;  // the other page read its list before this one kept the second ride
            const stale = read.call(Unsent, 5);
            Unsent.keep(5, { client_id: 'ride-b-0002', finished_at: '2026-12-23T11:00:00Z' });
            Unsent.all = () => stale;
            Unsent.drop(5, 'ride-a-0001');
            Unsent.all = read;
            return Unsent.all(5).map(b => b.client_id);
        }"""
    )
    assert left == ["ride-b-0002"]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("status, body", [(502, "Bad Gateway"), (200, '{"authenticated": tr')], ids=["away", "cut off"])
def test_a_page_whose_site_did_not_say_who_rides_as_it_opened_asks_again(page: Page, live_server, status, body):
    # deployed between the page and its first call: it rode as no one for good, its ride neither kept nor sent (review)
    page.add_init_script(  # half a minute, at once
        "(() => { const wait = window.setTimeout;"
        " window.setTimeout = (f, ms, ...rest) => wait(f, ms === 30000 ? 300 : ms, ...rest); })()"
    )
    page.route("**/api/v1/virtual-ride/me", lambda route: route.fulfill(status=status, body=body))
    _trainer_in_its_menu(page, live_server)
    assert page.evaluate("Records.me") is None
    page.unroute("**/api/v1/virtual-ride/me")  # the site back
    page.wait_for_function("Records.me !== null", polling=100, timeout=10000)


@pytest.mark.django_db(transaction=True)
def test_a_member_whose_records_did_not_come_as_the_page_opened_stays_its_member(page: Page, live_server):
    # the site said who rides, then its records failed (deployed a moment later): the page went on as no one's, its
    # rides neither kept nor named for their member (review, cycle 3)
    rider = make_user("e2e_vr_unsent_records")  # its address confirmed: /me takes no other for a member
    inject_session(page, live_server, rider)
    page.route("**/api/v1/virtual-ride/records", lambda route: route.fulfill(status=502, body="Bad Gateway"))
    _trainer_in_its_menu(page, live_server)
    page.wait_for_function("Records.synced", polling=100, timeout=10000)
    assert page.evaluate("Records.me && Records.me.user_id") == rider.pk


@pytest.mark.django_db(transaction=True)
def test_a_ride_taken_whose_records_then_fail_is_not_said_unsaved(page: Page, live_server):
    # saved, then the records' read failed (the site deployed a moment later): "not saved" stood over a saved ride
    # (review, cycle 3)
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_SITE)
    page.evaluate(
        """() => { window.answer = 'ok';
            Site.get = async path => { if (path === '/me') return { authenticated: true, user_id: 5 };
                                       throw Object.assign(new Error('HTTP 502'), { status: 502 }); }; }"""
    )
    _riding(page)
    page.click("#btnPause")
    page.click("#btnFinish")
    page.wait_for_function("window.rides.length === 1", polling=100)
    page.wait_for_timeout(500)
    expect(page.locator("#resRec")).not_to_contain_text(page.evaluate("t('rec.notSaved')"))


@pytest.mark.django_db(transaction=True)
def test_a_late_answer_for_a_ride_before_writes_nothing_into_the_next_one_s_results(page: Page, live_server):
    # the first ride's first try answered 502 after the second ride ended: "not on the site yet" and its button stood
    # over the second ride's results (review, cycle 3)
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_SITE)
    page.evaluate("() => { window.hold = true; }")
    _riding(page)
    page.click("#btnPause")
    page.click("#btnFinish")
    page.wait_for_function("window.held.length === 1", polling=100)  # the first ride's first try, out
    page.evaluate("() => startMenu()")
    page.evaluate("() => { window.hold = false; window.answer = 'ok'; }")
    _riding(page)
    page.click("#btnPause")
    page.click("#btnFinish")
    page.wait_for_function("window.rides.length === 2", polling=100)
    page.evaluate("() => { window.answer = 502; window.held.shift()(); }")  # the first ride's answer, late
    page.wait_for_timeout(500)
    expect(page.locator("#btnSendAgain")).to_have_count(0)
    expect(page.locator("#resRec")).not_to_contain_text(page.evaluate("t('rec.notOnSite')"))


@pytest.mark.django_db(transaction=True)
def test_a_guest_the_site_names_only_on_asking_again_lets_the_last_member_s_records_go(page: Page, live_server):
    # the site not answering as the page opened, then naming a guest: the last member's records and settings stayed,
    # against the rule a page opening as a guest keeps (review, cycle 3)
    page.add_init_script(
        "(() => { const wait = window.setTimeout;"
        " window.setTimeout = (f, ms, ...rest) => wait(f, ms === 30000 ? 300 : ms, ...rest);"
        " localStorage.setItem('virtual-ride:settings', JSON.stringify({ owner: 7, mode: 'free' }));"
        " localStorage.setItem('virtual-ride:records', JSON.stringify({ v: 1, owner: 7, routes: {}, peaks: {},"
        " totals: { rides: 1, dist: 10, gain: 0, time: 600 },"
        " history: [{ date: 1, route: 'center', time: 600 }] })); })()"
    )
    page.route("**/api/v1/virtual-ride/me", lambda route: route.fulfill(status=502, body="Bad Gateway"))
    _trainer_in_its_menu(page, live_server)
    page.unroute("**/api/v1/virtual-ride/me")  # the site back: a guest
    page.wait_for_function("Records.me !== null", polling=100, timeout=10000)
    assert page.evaluate("[Records.data.history.length, settings.owner ?? null]") == [0, None]


@pytest.mark.django_db(transaction=True)
def test_send_again_pressed_while_a_round_sends_the_ride_keeps_what_the_site_made_of_it(page: Page, live_server):
    # the round drew the ride's FTP test and "on the site now"; the press's own pass after it put "on the site now"
    # alone in their place (review, cycle 4)
    _ride_ended_unsent(page, live_server)
    page.evaluate(
        """() => { const post = Site.post;
            Site.post = async (url, body) => {
                const res = await post(url, body);
                const test = { watts: 250, proposed: true, why: null };
                return url === '/rides' ? Object.assign({}, res, { ftp_test: test }) : res;
            };
            window.answer = 'ok'; window.hold = true; Records.sendWaiting(true); }"""
    )
    page.wait_for_function("window.held.length === 1", polling=100)  # the round's send, out
    page.click("#btnSendAgain")
    page.evaluate("() => { window.hold = false; window.held.shift()(); }")
    box = page.locator("#resRec")
    expect(box).to_contain_text(page.evaluate("t('rec.sentNow')"))
    page.wait_for_timeout(500)  # the press's pass, after the round
    expect(box).to_contain_text(page.evaluate("t('res.ftpProposed', { w: 250 })"))


# the page opened as the site was deployed, asking again who rides every 0.3 s (not 30 s) until it answers
_SITE_AWAY = (
    "(() => { const wait = window.setTimeout;"
    " window.setTimeout = (f, ms, ...rest) => wait(f, ms === 30000 ? 300 : ms, ...rest); })()"
)


def _site_back_mid_ride(page: Page, live_server) -> None:
    """A free ride started while the site did not say who rides, the site back during it: its member named."""
    page.route("**/api/v1/virtual-ride/me", lambda route: route.fulfill(status=502, body="Bad Gateway"))
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    page.evaluate("window.figure = playerAvatar")
    page.unroute("**/api/v1/virtual-ride/me")
    page.wait_for_function("Records.me !== null", polling=100, timeout=10000)


@pytest.mark.django_db(transaction=True)
def test_a_guest_named_mid_ride_keeps_the_ride_s_settings_and_figure_till_the_menu(page: Page, live_server):
    # the site back during a ride as the page opened without it: a guest's settings were swapped for the defaults and
    # the figure rebuilt under the rider (review, cycle 5)
    page.add_init_script(_SITE_AWAY)
    page.add_init_script("localStorage.setItem('virtual-ride:settings', JSON.stringify({ owner: 7, mode: 'free' }))")
    _site_back_mid_ride(page, live_server)
    assert page.evaluate("[settings.owner, playerAvatar === window.figure]") == [7, True]
    page.click("#btnPause")
    page.click("#btnFinish")
    page.click("#btnMenu")
    assert page.evaluate("[settings.owner ?? null, playerAvatar === window.figure]") == [None, False]


@pytest.mark.django_db(transaction=True)
def test_a_member_named_mid_ride_keeps_the_figure_and_sends_no_settings_till_the_menu(page: Page, live_server):
    # the member named during the ride: their figure rebuilt in their kit under them, and a change made in the ride sent
    # the browser's settings -- another member's perhaps -- before the account's copy was read (review, cycle 5)
    rider = make_user("e2e_vr_unsent_mid_ride")
    inject_session(page, live_server, rider)
    page.add_init_script(_SITE_AWAY)
    puts = []
    page.on("request", lambda r: puts.append(r.url) if r.method == "PUT" and r.url.endswith("/settings") else None)
    _site_back_mid_ride(page, live_server)
    page.wait_for_function("Records.synced", polling=100, timeout=10000)  # its ride kept and sent as theirs
    page.evaluate("saveSettings()")  # a change in the ride
    page.wait_for_timeout(2500)  # the push's 1.5 s gone by
    assert (page.evaluate("playerAvatar === window.figure"), puts) == (True, [])
    page.click("#btnPause")
    page.click("#btnFinish")
    page.click("#btnMenu")
    page.wait_for_function("!SettingsSync.held && playerAvatar !== window.figure", polling=100, timeout=10000)
