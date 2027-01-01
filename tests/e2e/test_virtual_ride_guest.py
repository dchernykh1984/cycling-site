"""A guest's ride on the web is the open page's alone (the maintainer, 2026-12-28; a rider's race was gone once they had
signed in): the page says so in the pause and in the results, beside the ride's file and signing in on a tab of its own.
The ride goes to the cabinet of whoever signed in from there by itself; anyone else is asked whether it is theirs first,
and nothing of a guest's stays on a computer that may be anyone's."""

import json

import pytest
from allauth.account.models import EmailAddress
from playwright.sync_api import Frame, Page, Route, expect

from accounts.models import User
from tests.e2e.conftest import inject_session, open_navbar_if_collapsed
from tests.e2e.test_virtual_ride import _FRAMES, _bluetooth, _devices_of, _trainer_in_its_menu, came_to_its_menu
from tests.e2e.test_virtual_ride_connect_hint import _ridden
from tests.e2e.test_virtual_ride_hidden import _SHOWN, _riding
from trainer.models import TrainerSettings, VirtualRide

_PASSWORD = "testpass123!"
# the page looked at again, after another tab
_LOOK = "() => { document.dispatchEvent(new Event('visibilitychange')); }"
# whether closing the page asks first
_CLOSING_ASKS = (
    "() => { const e = new Event('beforeunload', { cancelable: true }); dispatchEvent(e); return e.defaultPrevented; }"
)
_RED = "e => { const s = getComputedStyle(e), of = document.createElement('i'); of.style.color = 'var(--warn-ink)';" + (
    " e.append(of); const red = getComputedStyle(of).color; of.remove(); return s.color === red; }"
)

# ten seconds more of a ride under way, its power measured
_MEASURED = """() => { for (let i = 0; i < 600; i++)
    stepRide(1 / 60, { P: 200, cad: 90, mode: 'power', hr: 0, direct: true, wheelKmh: 36 }, raceT); }"""

# what sticks out of a window's card or is cut off in it, and which of its controls are too low for a finger
_FITS = """box => { const card = $(box + ' .card'), edge = card.getBoundingClientRect();
    const all = [...card.querySelectorAll('.btn, .hint, .hist li, #keepSaid')].filter(e => e.offsetParent);
    return { wide: card.scrollWidth - card.clientWidth,
        out: all.filter(e => { const r = e.getBoundingClientRect();
            return r.left < edge.left || r.right > edge.right || e.scrollWidth > e.clientWidth + 1; })
            .map(e => e.textContent),
        low: all.filter(e => e.matches('.btn') && e.getBoundingClientRect().height < 44).map(e => e.textContent) }; }"""


def _member(name: str = "e2e_vr_guest", confirmed: bool = True) -> User:
    role = User.Role.PARTICIPANT if confirmed else User.Role.GUEST
    user = User.objects.create_user(username=name, email=f"{name}@test.local", password=_PASSWORD, role=role)
    EmailAddress.objects.create(user=user, email=user.email, verified=confirmed, primary=True)
    return user


def _signs_in(page: Page, link: str, user: User) -> Page:
    """The link pressed, and the member signed in by the site's own form on the tab it opens: that tab."""
    with page.context.expect_page() as opened:
        page.click(link)
    return _filled_in(opened.value, user)


def _filled_in(tab: Page, user: User) -> Page:
    tab.locator("input[name='login']").fill(user.email)
    # Enter, not the button: the site's font, come in the moment of the click, moved it away (CI, 2027-01-01)
    tab.locator("input[name='password']").fill(_PASSWORD)
    tab.locator("input[name='password']").press("Enter")
    # till they are signed in: the ride's page, looked at while the site was at it, found a guest and asked no more
    tab.wait_for_url("**/virtual-ride/signed-in/", wait_until="commit")
    return tab


def _ridden_in_the_site_s_page(page: Page, live_server) -> Frame:
    """A guest's ride over, in the trainer's frame in the site's own page: that frame. The page draws as the test says:
    drawing on behind the results on CI's processor, it took over 5 s to say that the ride was saved (2026-12-29)."""
    page.add_init_script(_FRAMES)
    page.goto(f"{live_server.url}/en/virtual-ride/")
    ride = page.frame(url="**/trainer/virtual-ride.html*")
    assert ride
    ride.evaluate("() => { asleepS = Infinity; drawFrame(16); }")
    came_to_its_menu(ride)
    ride.wait_for_function("Guest.here()", polling=100)
    _ridden(ride)
    return ride


def _words(page: Page, *keys: str, **said) -> str:
    return " ".join(page.evaluate("([key, said]) => t(key, said)", [key, said]) for key in keys)


@pytest.mark.django_db(transaction=True)
@pytest.mark.site_pages
def test_the_ride_whose_results_led_to_signing_in_is_saved_by_itself_and_once(page: Page, live_server):
    member = _member()
    _trainer_in_its_menu(page, live_server)
    _ridden(page)
    said = page.locator("#resGuest")
    expect(said).to_have_text(_words(page, "guest.notIn", "guest.held", "guest.goesOrFile"))
    assert said.evaluate(_RED)
    expect(page.locator("#btnRideFile")).to_be_visible()
    # nothing on the page says the ride is kept anywhere else
    expect(page.locator("#resConnect")).to_be_hidden()
    expect(page.locator("#resSub")).to_have_text(page.evaluate("t('res.freeGuest', { route: world.route.name, n: 1 })"))
    tab = _signs_in(page, "#resSignIn", member)
    page.focus("#resSignIn")
    expect(tab).to_have_url(f"{live_server.url}/en/virtual-ride/signed-in/")
    expect(tab.locator("main, body").first).to_contain_text("Go back to the tab with your ride.")
    assert VirtualRide.objects.count() == 0
    page.evaluate(_LOOK)
    expect(said).to_have_text(_words(page, "guest.saved"))
    assert not said.evaluate(_RED)
    expect(page.locator("#resSignIn")).to_be_hidden()
    assert page.evaluate("document.activeElement.id") == "btnMenu"
    expect(page.locator("#keepM")).to_be_hidden()
    assert list(VirtualRide.objects.values_list("user_id", "kind")) == [(member.pk, "free")]
    assert page.evaluate(_CLOSING_ASKS) is False
    page.evaluate(_LOOK)
    page.click("#btnMenu")
    expect(page.locator("#keepM")).to_be_hidden()
    assert VirtualRide.objects.count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.site_pages
def test_the_pause_says_a_guest_s_ride_is_the_page_s_alone_and_one_signed_in_there_saves_it_as_theirs(
    page: Page, live_server
):
    member = _member()
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    page.evaluate(_MEASURED)
    page.click("#btnPause")
    said = page.locator("#pauseGuest span")
    expect(said).to_have_text(_words(page, "pause.guest"))
    assert said.evaluate(_RED)
    assert page.get_attribute("#btnFinish", "aria-describedby") == "pauseGuest"
    _signs_in(page, "#pauseGuest a", member)
    page.focus("#pauseGuest a")
    page.evaluate(_LOOK)
    expect(said).to_have_text(_words(page, "pause.signedIn"))
    assert (page.evaluate("document.activeElement.id"), said.get_attribute("role")) == ("btnResume", "status")
    assert not said.evaluate(_RED)
    expect(page.locator("#pauseGuest a")).to_be_hidden()
    assert page.evaluate(_CLOSING_ASKS) is True  # it is to be saved yet
    assert page.evaluate("JSON.parse(sessionStorage.getItem(GUEST_KEY)).rides.length") == 1  # a phone asks nothing
    page.click("#btnFinish")
    expect(page.locator("#resM")).to_be_visible()
    page.wait_for_function("!Records.sending && Records.synced", polling=100)
    expect(page.locator("#resGuest")).to_be_hidden()
    expect(page.locator("#keepM")).to_be_hidden()
    page.wait_for_function("Unsent.all(Records.me.user_id).length === 0", polling=100)
    assert page.evaluate(_CLOSING_ASKS) is False
    assert page.evaluate("sessionStorage.getItem(GUEST_KEY)") is None
    assert list(VirtualRide.objects.values_list("user_id", flat=True)) == [member.pk]


@pytest.mark.django_db(transaction=True)
@pytest.mark.site_pages
def test_one_signed_in_over_the_results_rides_next_with_their_own_settings_from_the_menu(page: Page, live_server):
    member = _member()
    TrainerSettings.objects.create(user=member, data={"mass": 62}, saved_at=1000)
    _trainer_in_its_menu(page, live_server)
    _ridden(page)
    expect(page.locator("#btnAgain")).to_be_visible()
    _signs_in(page, "#resSignIn", member)
    page.evaluate(_LOOK)
    expect(page.locator("#resGuest")).to_have_text(_words(page, "guest.saved"))
    expect(page.locator("#btnAgain")).to_be_hidden()  # it rode on with the guest's 75 kg
    # nor are the services offered yet: "Do not show again" went into the guest's settings, and was lost with them
    page.evaluate("() => { Records.me.strava_available = true; connectHint(); }")
    expect(page.locator("#resConnect")).to_be_hidden()
    page.click("#btnMenu")
    expect(page.locator("#mass")).to_have_value("62")
    _ridden(page)
    expect(page.locator("#btnAgain")).to_be_visible()
    expect(page.locator("#resConnect")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_one_who_signed_in_over_an_open_page_has_their_own_devices_and_those_connected(page: Page, live_server):
    member = _member()
    mine = [{"id": "m", "name": "My trainer"}]
    _devices_of(page, {"devices": [{"id": "g", "name": "Guest strap"}], f"devices:{member.pk}": mine})
    page.add_init_script(_bluetooth(reopens=False))
    _trainer_in_its_menu(page, live_server)
    page.wait_for_function("Sensors.known", polling=100)
    page.click("#btnConnect")
    expect(page.locator("#devList li", has_text="HRM Pro").locator("small")).to_have_text("connected")
    _riding(page)
    inject_session(page, live_server, member)
    page.evaluate(_LOOK)
    page.wait_for_function("Records.synced", polling=100)
    page.evaluate("startMenu()")
    expect(page.locator("#devList li", has_text="My trainer")).to_have_count(1)
    expect(page.locator("#devList li", has_text="HRM Pro").locator("small")).to_have_text("connected")
    expect(page.locator("#devList li", has_text="Guest strap")).to_have_count(0)
    kept = json.loads(page.evaluate("localStorage.getItem('virtual-ride:devices:' + Records.rider)"))
    assert kept == [{"id": "hr-1", "name": "HRM Pro"}, *mine], kept


@pytest.mark.django_db(transaction=True)
@pytest.mark.site_pages
def test_what_came_of_a_ride_is_not_said_of_the_next_one(page: Page, live_server):
    member = _member()
    _trainer_in_its_menu(page, live_server)
    _ridden(page)
    held: list[Route] = []
    page.route("**/virtual-ride/rides", lambda r: held.append(r) if r.request.method == "POST" else r.continue_())
    _signs_in(page, "#resSignIn", member)
    with page.expect_request(lambda r: r.method == "POST" and r.url.endswith("/virtual-ride/rides")):
        page.evaluate(_LOOK)
    expect(page.locator("#resGuest")).to_have_text(_words(page, "rec.sending"))
    _ridden(page)  # the site slow to answer, the next ride is over by then
    page.unroute("**/virtual-ride/rides")
    for route in held:
        route.continue_()
    page.wait_for_function("Guest.told.results && Guest.told.results.words === t('guest.saved')", polling=100)
    expect(page.locator("#resGuest")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
@pytest.mark.site_pages
def test_a_site_away_as_the_rider_comes_back_signed_in_is_asked_again_by_itself(page: Page, live_server):
    member = _member()
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        "() => { const wait = window.setTimeout;"
        " window.setTimeout = (f, ms, ...rest) => wait(f, ms === 30000 ? 50 : ms, ...rest); }"  # half a minute, at once
    )
    _ridden(page)
    _signs_in(page, "#resSignIn", member)
    asked: list[str] = []

    def away_once(route: Route) -> None:
        asked.append(route.request.url)
        if len(asked) == 1:
            route.abort()
        else:
            route.continue_()

    page.route("**/virtual-ride/me", away_once)
    page.evaluate(_LOOK)
    expect(page.locator("#resGuest")).to_have_text(_words(page, "guest.saved"))
    assert VirtualRide.objects.filter(user=member).count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("theirs", [True, False])
def test_one_who_signed_in_elsewhere_is_asked_whose_rides_they_are(page: Page, live_server, theirs: bool):
    member = _member()
    _trainer_in_its_menu(page, live_server)
    _ridden(page)
    page.click("#btnMenu")
    _ridden(page)
    inject_session(page, live_server, member)  # "Sign in" never pressed here: it may be another person
    page.request.get(f"{live_server.url}/en/accounts/profile/")  # the site's CSRF cookie, as its sign-in page gives it
    page.focus("#btnMenu")
    page.evaluate(_LOOK)
    window = page.locator("#keepM")
    expect(window).to_be_visible()
    expect(page.locator("#keepSaid")).to_have_text(
        page.evaluate("name => t('guest.askMany', { name })", member.email)  # they gave no name
    )
    expect(page.locator("#keepList li")).to_have_count(2)
    page.keyboard.press("Escape")  # no key loses the rides
    expect(window).to_be_visible()
    assert VirtualRide.objects.count() == 0
    page.click("#btnKeep" if theirs else "#btnKeepNot")
    if theirs:
        expect(page.locator("#keepSaid")).to_have_text(_words(page, "guest.savedMany"))
        expect(page.locator("#keepList li")).to_have_count(2)  # which ones: another may have been ridden since
        page.keyboard.press("Escape")
    expect(window).to_be_hidden()
    assert page.evaluate("document.activeElement.id") == "btnMenu"
    assert VirtualRide.objects.filter(user=member).count() == (2 if theirs else 0)
    assert page.evaluate("Guest.rides.length") == 0 and page.evaluate(_CLOSING_ASKS) is False


@pytest.mark.django_db(transaction=True)
def test_closing_the_page_asks_first_unless_the_ride_is_in_a_file_or_was_a_demo(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _ridden(page, "demo")
    assert page.evaluate(_CLOSING_ASKS) is False
    page.click("#btnMenu")
    _ridden(page)
    assert page.evaluate(_CLOSING_ASKS) is True
    with page.expect_download():
        page.click("#btnRideFile")
    assert page.evaluate(_CLOSING_ASKS) is False
    page.click("#btnMenu")
    _riding(page)
    page.evaluate(_MEASURED)
    page.click("#btnPause")  # where the page says that the ride is its alone
    assert page.evaluate(_CLOSING_ASKS) is True


@pytest.mark.django_db(transaction=True)
def test_a_ride_the_page_alone_holds_is_not_said_to_be_in_the_history(page: Page, live_server):
    page.route("**/virtual-ride/me", lambda route: route.abort())  # the site away: who rides is not known
    _trainer_in_its_menu(page, live_server)
    _ridden(page)
    expect(page.locator("#resSub")).to_have_text(page.evaluate("t('res.freeGuest', { route: world.route.name, n: 1 })"))
    assert page.evaluate(_CLOSING_ASKS) is True
    page.unroute("**/virtual-ride/me")
    page.evaluate("Records.connect()")  # the site back: a guest rides, and the ride stays in the page's own list
    page.wait_for_function("Guest.here()", polling=100)
    assert page.evaluate("[Records.data.history.length, Guest.rides.length]") == [1, 1]


@pytest.mark.django_db(transaction=True)
def test_a_guest_leaves_nothing_in_the_browser(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _ridden(page)
    page.click("#btnMenu")
    page.click("#btnRecords")
    expect(page.locator("#recSync")).to_contain_text(_words(page, "guest.notIn", "records.guest"))
    expect(page.locator("#recHist li")).to_have_count(1)
    left = page.evaluate("() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }])")
    assert page.evaluate("Guest.rides[0].client_id") not in left and '\\"history\\"' not in left, left[:600]
    page.evaluate("store.set('records', { v: 1, history: Records.data.history })")  # as an older page left it here
    page.reload()
    page.wait_for_function("Records.me && MP.status !== 'connecting'", polling=100)
    assert page.evaluate("[Records.data.history.length, Guest.rides.length]") == [0, 0]
    assert page.evaluate("(store.get('records', null) || { history: [] }).history") == []


@pytest.mark.django_db(transaction=True)
@pytest.mark.site_pages
@pytest.mark.parametrize("link", ["#setup-hint a.btn-primary", "nav a[href*='/accounts/login/']"])
def test_the_site_s_own_log_in_over_the_ride_keeps_it_too(page: Page, live_server, link: str):
    """It led away from the page, and the ride went with it: the nearest "Log in" to a guest who has just ridden."""
    member = _member()
    ride = _ridden_in_the_site_s_page(page, live_server)
    open_navbar_if_collapsed(page)
    tab = _signs_in(page, link, member)
    expect(tab).to_have_url(f"{live_server.url}/en/virtual-ride/signed-in/")
    ride.evaluate(_LOOK)
    expect(ride.locator("#resGuest")).to_have_text("You are signed in, the ride is saved to your profile.")
    assert list(VirtualRide.objects.values_list("user_id", flat=True)) == [member.pk]
    # drawn for a guest, the page round the ride no longer asks one signed in to sign in
    expect(page.locator("#setup-hint, nav a[href*='/accounts/']")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
@pytest.mark.site_pages
def test_the_site_s_hint_to_confirm_the_address_over_the_ride_keeps_it_too(page: Page, live_server):
    inject_session(page, live_server, _member(confirmed=False))
    ride = _ridden_in_the_site_s_page(page, live_server)
    with page.context.expect_page() as opened:
        page.click("#setup-hint a")
    expect(opened.value).to_have_url(f"{live_server.url}/en/accounts/profile/")
    assert ride.evaluate("Guest.rides.length") == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.site_pages
def test_a_page_the_browser_put_away_during_the_sign_in_has_its_ride_back(page: Page, live_server):
    member = _member()
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    page.click("#btnPause")
    with page.context.expect_page() as opened:
        page.click("#pauseGuest a")
    with page.expect_response("**/virtual-ride/me"):
        page.evaluate(_LOOK)  # a glance back at the ride with nobody signed in yet: its copy stays
    at_press = page.evaluate("me.stats.dist")
    page.click("#btnResume")
    page.evaluate(_MEASURED)  # ridden on, then out of sight
    ridden = page.evaluate("me.stats.dist")
    page.evaluate(_SHOWN, True)
    tab = _filled_in(opened.value, member)
    expect(tab).to_have_url(f"{live_server.url}/en/virtual-ride/signed-in/")
    page.reload()  # a phone's browser, short of memory
    said = page.locator("#keepSaid")
    expect(said).to_have_text(_words(page, "guest.saved"))
    ride = VirtualRide.objects.get()
    assert ride.user_id == member.pk
    # all of it, not as it was when the link was pressed
    assert ridden > at_press + 30 and abs(ride.distance_m - ridden) < 15, (at_press, ridden, ride.distance_m)
    page.click("#btnKeepClose")
    page.reload()
    page.wait_for_function("Records.synced", polling=100)
    expect(page.locator("#keepM")).to_be_hidden()
    assert VirtualRide.objects.count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.site_pages
def test_a_ride_begun_after_sign_in_was_pressed_is_copied_too(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { pickRoute('center'); settings.mode = 'free'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.click("#btnPause")
    with page.context.expect_page():
        page.click("#pauseGuest a")  # nothing ridden yet
    page.click("#btnResume")
    page.evaluate("() => { phase = 'race'; cdT = -1; }")
    page.evaluate(_MEASURED)
    page.evaluate(_SHOWN, True)
    assert page.evaluate("(JSON.parse(sessionStorage.getItem(GUEST_KEY)) || { rides: [] }).rides.length") == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.site_pages
def test_a_browser_with_no_tabs_comes_back_from_the_sign_in_to_the_ride(page: Page, live_server):
    member = _member()
    _trainer_in_its_menu(page, live_server)
    _ridden(page)
    # an app's own browser follows a link to a new tab in place
    page.evaluate("() => { $('#resSignIn').addEventListener('click', () => { $('#resSignIn').target = '_top'; }); }")
    page.on("dialog", lambda dialog: dialog.accept())  # the page closing asks first
    page.click("#resSignIn")
    page.locator("input[name='login']").fill(member.email)
    page.locator("input[name='password']").fill(_PASSWORD)
    page.locator("input[name='password']").press("Enter")
    expect(page.locator("#keepSaid")).to_have_text("You are signed in, the ride is saved to your profile.")
    assert list(VirtualRide.objects.values_list("user_id", flat=True)) == [member.pk]


@pytest.mark.django_db(transaction=True)
@pytest.mark.site_pages
def test_one_whose_address_is_not_confirmed_is_sent_to_confirm_it_and_the_ride_waits(page: Page, live_server):
    member = _member(confirmed=False)
    inject_session(page, live_server, member)
    _trainer_in_its_menu(page, live_server)
    _riding(page)
    page.click("#btnPause")
    expect(page.locator("#pauseGuest span")).to_have_text(_words(page, "pause.unconfirmed"))
    page.click("#btnFinish")
    expect(page.locator("#resGuest")).to_have_text(_words(page, "guest.held", "mail.confirm"))
    link = page.locator("#resSignIn")
    expect(link).to_have_text(_words(page, "openProfile"))
    with page.context.expect_page() as opened:
        link.click()
    expect(opened.value).to_have_url(f"{live_server.url}/en/accounts/profile/")
    EmailAddress.objects.filter(user=member).update(verified=True)
    User.objects.filter(pk=member.pk).update(role=User.Role.PARTICIPANT)
    page.evaluate(_LOOK)
    expect(page.locator("#resGuest")).to_have_text(_words(page, "guest.saved"))
    assert VirtualRide.objects.filter(user=member).count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_what_a_guest_is_told_fits_a_phone_and_its_controls_take_a_finger(page: Page, live_server, lang: str):
    _trainer_in_its_menu(page, live_server, lang)

    def fits(box: str, *controls: str) -> None:
        for control in controls:
            expect(page.locator(control)).to_be_visible()
        for width in (320, 360, 1280):
            page.set_viewport_size({"width": width, "height": 740})
            assert page.evaluate(_FITS, box) == {"wide": 0, "out": [], "low": []}, (box, width)

    _riding(page)
    page.click("#btnPause")
    fits("#pauseM", "#pauseGuest a")
    for width, height in ((667, 375), (844, 390)):  # a phone held sideways: in sight with nothing scrolled
        page.set_viewport_size({"width": width, "height": height})
        assert page.evaluate(
            """() => { const card = $('#pauseM .card'), a = $('#pauseGuest a').getBoundingClientRect();
                return card.scrollTop === 0 && a.bottom <= card.getBoundingClientRect().bottom; }"""
        ), (width, height)
    for _ in range(2):
        _ridden(page)
    fits("#resM", "#btnRideFile", "#resSignIn")
    page.evaluate(
        """() => { const me = { authenticated: true, user_id: 5, signed_in_as: 'A'.repeat(40) };
            Object.assign(Records, { synced: true, me }); Guest.draw(); }"""
    )
    fits("#keepM", "#btnKeep", "#btnKeepNot")
