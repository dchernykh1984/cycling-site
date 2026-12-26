"""After a ride its results offer the services not connected yet, and a guest signing in, until they are or "Do not show
again" is pressed (the maintainer, 2026-12-26: nobody learnt that rides go to Strava and intervals.icu)."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

# a member's page (user 5), with the services as said, whose site takes a ride -- or answers `answer`, a status --, the
# rides it was sent counted in `taken`, the settings it was last sent for the account in `kept`
_SITE = """([strava, intervals]) => {
    window.me5 = { authenticated: true, user_id: 5, strava_available: true, strava_connected: strava,
        strava_connect_url: '/ru/virtual-ride/strava/connect/',
        intervals_available: true, intervals_connected: intervals };
    Records.synced = true; Records.me = { ...Records.me, ...window.me5 }; Records.accountUrl = '/en/accounts/profile/';
    window.taken = 0; window.answer = 'ok';
    const there = on => (on ? { status: 'done', activity_url: 'https://example.com/' } : null);
    Site.post = async url => {
        if (url !== '/rides') return { server_now: new Date().toISOString(), online: [], riders: [], groups: [] };
        window.taken++;
        if (window.answer !== 'ok') throw Object.assign(new Error('HTTP ' + window.answer), { status: window.answer });
        return { ride: { id: 9 }, records: [], strava: there(strava), intervals: there(intervals) };
    };
    Site.get = async path => (path === '/me' ? window.me5 : new Promise(() => {}));
    Site.req = async (method, path, body) => {
        if (path === '/settings') window.kept = body.settings;
        return { accepted: true, saved_at: 1 };
    };
}"""


def _ridden(page: Page, mode: str = "power") -> None:
    """A free ride of ten seconds at 36 km/h, its power measured or a demo's, ended: its results on the screen."""
    page.evaluate(
        "() => { phase = 'menu'; startMenu(); pickRoute('sokol'); settings.mode = 'free'; settings.bots = 0;"
        " startRace(); }"
    )
    page.wait_for_function("phase === 'countdown' && !!world && me.stats.dist === 0", polling=100)
    page.evaluate(
        """mode => { phase = 'race'; cdT = -1; raceT = 0; me.v = 10;
            const inp = { P: 200, cad: 90, mode, hr: 0, direct: true, wheelKmh: 36 };
            for (let i = 0; i < 600; i++) stepRide(1 / 60, inp, raceT);
            finishFree(); }""",
        mode,
    )
    expect(page.locator("#resM")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_the_results_offer_the_services_not_connected_until_told_not_to(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_SITE, [False, False])
    _ridden(page)
    expect(page.locator("#connectSaid")).to_have_text(page.evaluate("t('connect.none')"))
    strava, icu = page.locator("#connectStrava a"), page.locator("#connectIcu a")
    expect(strava).to_have_text("Connect with Strava")
    expect(strava).to_have_attribute("href", "/en/virtual-ride/strava/connect/")
    expect(icu).to_have_attribute("href", "/en/accounts/profile/#service-intervals")
    for link in (strava, icu):  # in a tab of its own: the results stay, with the snapshots and the file
        expect(link).to_have_attribute("target", "_blank")
    expect(page.locator("#connectSignIn")).to_be_hidden()
    page.wait_for_function("window.kept", polling=100)  # the start's own save gone: the next one is the button's
    page.evaluate("() => { window.kept = null; }")
    page.click("#btnConnectOff")
    expect(page.locator("#resConnect")).to_be_hidden()
    page.wait_for_function("window.kept && window.kept.servicesHintOff === true", polling=100)  # with the account
    _ridden(page)
    page.wait_for_function("window.taken === 2", polling=100)
    expect(page.locator("#resConnect")).to_be_hidden()


@pytest.mark.parametrize("connected, left", [("Strava", "intervals.icu"), ("intervals.icu", "Strava")])
@pytest.mark.django_db(transaction=True)
def test_the_one_service_left_is_offered_till_it_is_connected_on_its_own_tab(
    page: Page, live_server, connected: str, left: str
):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_SITE, [connected == "Strava", connected == "intervals.icu"])
    _ridden(page)
    said = page.locator("#connectSaid")
    expect(said).to_have_text(page.evaluate("name => t('connect.more', { name })", left))
    expect(page.locator("#connectStrava")).to_be_visible(visible=left == "Strava")
    expect(page.locator("#connectIcu")).to_be_visible(visible=left == "intervals.icu")
    back = """async () => { window.asked = 0; const get = Site.get;
        Site.get = path => { window.asked += path === '/me'; return get(path); };
        document.dispatchEvent(new Event('visibilitychange')); }"""
    # another member signed in there meanwhile: these results stay their own rider's
    connected_all = (
        "() => { Object.assign(window.me5, { user_id: 6, strava_connected: true, intervals_connected: true }); }"
    )
    page.evaluate(connected_all)
    page.evaluate(back)
    page.wait_for_function("window.asked === 1", polling=50)
    expect(said).to_be_visible()
    assert page.evaluate("Records.me.user_id") == 5
    # its own rider back with it connected: nothing left to offer
    page.evaluate("() => { window.me5.user_id = 5; }")
    page.evaluate(back)
    expect(page.locator("#resConnect")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_a_ride_no_service_takes_is_offered_none_and_one_kept_here_once_the_site_has_it(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_SITE, [False, False])
    hint = page.locator("#resConnect")
    _ridden(page, "demo")
    page.wait_for_function("window.taken === 1", polling=100)
    expect(hint).to_be_hidden()
    page.evaluate("() => { window.answer = 502; }")
    _ridden(page)
    expect(page.locator("#btnSendAgain")).to_be_visible()
    expect(hint).to_be_hidden()  # not on the site yet: nothing goes on from there
    page.evaluate("() => { window.answer = 'ok'; }")
    page.click("#btnSendAgain")
    expect(hint).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_a_guest_is_asked_to_sign_in_first_and_what_they_put_away_is_not_the_services(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _ridden(page)
    expect(page.locator("#connectSaid")).to_have_text(page.evaluate("t('connect.guest')"))
    sign_in = page.locator("#connectSignIn a")
    expect(sign_in).to_have_attribute("href", page.evaluate("Site.loginHref()"))
    assert page.evaluate("Site.loginHref()").startswith("/en/accounts/login/?next=")
    for row in ("#connectStrava", "#connectIcu"):
        expect(page.locator(row)).to_be_hidden()
    page.click("#btnConnectOff")
    _ridden(page)
    expect(page.locator("#resConnect")).to_be_hidden()
    # the same browser's rider signed in: the services were not what they put away
    page.evaluate(_SITE, [False, False])
    _ridden(page)
    expect(page.locator("#connectSaid")).to_have_text(page.evaluate("t('connect.none')"))


@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
@pytest.mark.django_db(transaction=True)
def test_the_offer_fits_a_phone_and_its_controls_take_a_finger(page: Page, live_server, lang: str):
    _trainer_in_its_menu(page, live_server, lang)
    page.evaluate(_SITE, [False, False])
    page.evaluate("() => { rideFile = {}; connectHint({}); $('#resM').classList.remove('hidden'); }")
    for who in ("member", "guest"):
        for width in (320, 360, 1280):
            page.set_viewport_size({"width": width, "height": 740})
            seen = page.evaluate(
                """() => { const card = $('#resM .card'), box = $('#resConnect').getBoundingClientRect();
                    const all = [...document.querySelectorAll('#resConnect a, #resConnect button, #resConnect .hint')]
                        .filter(e => e.offsetParent);
                    return { wide: card.scrollWidth - card.clientWidth,
                        controls: all.filter(e => e.matches('a, button')).length,
                        out: all.filter(e => { const r = e.getBoundingClientRect();
                            return r.left < box.left || r.right > box.right || e.scrollWidth > e.clientWidth + 1; })
                            .map(e => e.textContent),
                        low: all.filter(e => e.matches('a, button') && e.getBoundingClientRect().height < 44)
                            .map(e => e.textContent) }; }"""
            )
            controls = 3 if who == "member" else 2  # the services, or signing in, and putting it away
            assert seen == {"wide": 0, "controls": controls, "out": [], "low": []}, (who, width, seen)
        page.evaluate("() => { Records.me = { authenticated: false }; connectHint(); }")
