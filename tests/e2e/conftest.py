import base64
import contextlib
import datetime
import os
import re
import threading
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from django.core.signals import request_finished, request_started
from django.test import Client
from playwright.sync_api import Error as PlaywrightError

from accounts.models import User
from calendar_app.models import Competition, Discipline, DisciplineCategory
from registrations.models import CompetitionRegistration

# pytest-playwright creates an asyncio event loop for its fixtures; Django 4.1+
# raises SynchronousOnlyOperation when it detects a running loop. This env var
# is the official Django recommendation for running sync ORM alongside asyncio.
os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


# Every fixture event is dated from the day the suite runs rather than from a fixed 2026 date.
# Written as fixed dates they are a time bomb: the calendar shows what is still to come, so a test
# whose event sits in the past stops seeing it, and one that relies on an event being *outside* the
# default 30-day window starts seeing it the morning that window reaches it. Both have happened.
#
# UPCOMING is far enough out to sit beyond the calendar's default window, and AROUND_UPCOMING is an
# explicit range that contains it, for the tests that ask for one.
UPCOMING = datetime.date.today() + datetime.timedelta(days=90)
_FORTNIGHT = datetime.timedelta(days=14)
AROUND_UPCOMING = f"date_from={UPCOMING - _FORTNIGHT:%Y-%m-%d}&date_to={UPCOMING + _FORTNIGHT:%Y-%m-%d}"


# The skin the suite runs in (e2e.yml runs the site's tests once per skin), light unless E2E_SKIN names
# another -- set here rather than taken from DEFAULT_SKIN, which is free to change. Only the
# starting point: new members and first-time guests get it, and the tests that pick a skin still
# pick freely.
E2E_SKIN = os.environ.get("E2E_SKIN", "light")

# The virtual ride's and race's own tests open the trainer's page, a static file no skin reaches, so a skin's job
# leaves them out (#637) -- all but those marked site_pages, which open a page the site draws as well.
_TRAINER_MODULES = ("test_virtual_ride", "test_virtual_race")
_E2E_FOLDER = Path(__file__).parent


def _trainer_only(item) -> bool:
    # this folder's files only: the unit tests beside it in tests/ share the names
    return (
        item.path.parent == _E2E_FOLDER
        and item.path.name.startswith(_TRAINER_MODULES)
        and item.get_closest_marker("site_pages") is None
    )


def pytest_collection_modifyitems(config, items):
    if E2E_SKIN == "light":
        return
    left_out = [item for item in items if _trainer_only(item)]
    if left_out:
        config.hook.pytest_deselected(items=left_out)
        items[:] = [item for item in items if not _trainer_only(item)]


# The live server's threads in the middle of a request, from Django's start and end signals.
_live_requests: set[threading.Thread] = set()
_live_requests_changed = threading.Condition()
_page_closed = threading.Event()


def _live_request_started(**kwargs):
    thread = threading.current_thread()
    if "process_request_thread" in thread.name:
        with _live_requests_changed:
            if _page_closed.is_set():
                raise RuntimeError("the test's page has closed")  # answered 500, no table touched
            _live_requests.add(thread)


def _live_request_finished(**kwargs):
    with _live_requests_changed:
        _live_requests.discard(threading.current_thread())
        _live_requests_changed.notify_all()


request_started.connect(_live_request_started)
request_finished.connect(_live_request_finished)


@pytest.fixture(autouse=True)
def _finish_live_requests():
    """Let the live server finish what a closed page left running before the tables are flushed.

    A request still inside a transaction while the flush truncates its tables deadlocks the flush, and
    the next tests then fail on rows the flush left behind. ``page`` below asks for this fixture first,
    so it is set up before the page and torn down after the page has closed -- whatever fixture opens
    the page, under whatever name -- and before the database fixture, which pytest-django sets up first
    and tears down last.

    It waits for the requests in progress, not for the server's threads: a thread lives as long as the
    browser keeps its connection open, and Firefox keeps an idle one open well past the test. What the page
    had sent, and a busy server comes to only after the wait, is turned away until the next test: let in,
    it met the flush halfway all the same (iPhone 15, CI).
    """
    _page_closed.clear()
    yield
    with _live_requests_changed:
        _live_requests_changed.wait_for(lambda: not any(t.is_alive() for t in _live_requests), timeout=10)
        _page_closed.set()


@pytest.fixture(scope="package", autouse=True)
def _live_server_answers_after_the_last_browser_test():
    """A unit test run after the browser tests in the same process may have a live server of its own."""
    yield
    _page_closed.clear()


def past_webkits_own_error(goto):
    """``page.goto``, asked once more where WebKit gave up by "an internal error" of its own, no answer of the site's
    come: a browser job of two and a half hours was red for one page (CI, 2026-12-29)."""

    def opened(url: str, **how):
        try:
            return goto(url, **how)
        except PlaywrightError as error:
            if "WebKit encountered an internal error" not in error.message:
                raise
            return goto(url, **how)

    return opened


def reloaded_by_itself(page):
    """``page.reload`` for Firefox: the page reloads itself, and is waited for as a reload is.

    Playwright asks for the browser's own Reload, in which Firefox sets the page up anew, and on a busy machine about
    one in a hundred is lost to it there: the page opens and runs, and the test waits for a load it never hears of (CI,
    2026-12-29; any page of the site's, never one opened by ``goto``).

    It goes by the page's own timer and by the first navigation there is: not for a test that has paused the page's
    clock, nor for a page that changes its address in place at that moment."""

    def reload(**how):
        with page.expect_navigation(**how) as opened:
            page.evaluate("() => void setTimeout(() => location.reload())")
        return opened.value

    return reload


@pytest.fixture
def page(_finish_live_requests, page, browser_name):
    """pytest-playwright's page, opened only once the wait for the live server's requests is in place.

    The wait used to stand on autouse fixtures being set up in name order, and ``_cdn_files_from_memory``
    sorts before it: the page opened first and closed last, so a request it started between the wait and
    its closing could meet the flush halfway -- a deadlock, and the next test failing on the rows left.
    """
    page.goto = past_webkits_own_error(page.goto)
    if browser_name == "firefox":
        page.reload = reloaded_by_itself(page)
    return page


# every page's own style, before any of the site's
_JUMPS = """(() => { const jumps = new CSSStyleSheet(); jumps.replaceSync(':root { scroll-behavior: auto !important }');
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, jumps]; })()"""


@pytest.fixture(autouse=True)
def _pages_jump_where_they_scroll(page):
    """A page goes at once where it scrolls to, in every test.

    Every skin scrolls smoothly (Bootswatch's Lux), and a click aimed while the page still moved landed beside its
    mark, most often in WebKit on a busy runner: "Save" pressed, nothing sent (iPhone 15, CI, 2026-12-23). It had been
    got round one test at a time, with the keyboard. A context a test opens itself scrolls smoothly still.

    What a press itself scrolls moves at once as well: WebKit brings a map that takes the focus whole into view, so a
    test has it there before it presses a mark on it, by the mouse or by the mark's own ``click()``
    (``_whole_map`` in test_tracking_map.py).
    """
    page.context.add_init_script(_JUMPS)


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    """Every page in the site's zone as a fixed offset, its offset of today (Etc/GMT-5 for Almaty).

    The browsers take the zone the suite runs in, the site's, by its name, and a browser's own copy of the
    zones' rules may be older than the server's: Playwright's WebKit still has Almaty at UTC+6, as before
    March 2024. Its day then began an hour before the site's -- on 2026-11-30 at 18:00 UTC the calendar
    named December while the list and the map named November. A fixed offset is read alike everywhere.
    """
    from django.conf import settings

    offset = int(datetime.datetime.now(ZoneInfo(settings.TIME_ZONE)).utcoffset().total_seconds() // 60)
    hours, minutes = divmod(offset, 60)
    # Etc/GMT's sign runs the other way: Etc/GMT-5 is five hours east; a zone off the whole hour keeps its name
    zone = f"Etc/GMT{-hours:+d}" if not minutes else settings.TIME_ZONE
    return {**browser_context_args, "timezone_id": zone}


@pytest.fixture(autouse=True)
def skin_under_test(settings):
    settings.DEFAULT_SKIN = E2E_SKIN


@pytest.fixture(autouse=True)
def default_language_cookie(page, live_server):
    """Force Russian locale for every e2e test via the django_language cookie.

    Without this, the browser's Accept-Language header (e.g. en-US sent by
    WebKit) activates English via LocaleMiddleware instead of the default RU.
    """
    host = live_server.url.split("//")[1].split(":")[0]
    page.context.add_cookies([{"name": "django_language", "value": "ru", "domain": host, "path": "/"}])


# Files the pages load from CDNs (Bootstrap, FullCalendar, Leaflet, fonts), kept for the whole worker.
# Fetched afresh for every test they are thousands of requests a job, and one slow answer -- 45 s once,
# for FullCalendar's bundle -- stalls a page's load past its timeout. Google Fonts' CSS is left alone:
# it differs by browser.
_CDN = re.compile(r"^https://(cdn\.jsdelivr\.net|cdnjs\.cloudflare\.com|unpkg\.com|fonts\.gstatic\.com)/")
_CDN_FILES: dict[str, tuple[int, dict[str, str], bytes]] = {}
# The bytes are kept decoded, so the headers that describe the encoded transfer are not passed on.
_TRANSFER_HEADERS = {"content-encoding", "content-length", "transfer-encoding"}


@pytest.fixture(autouse=True)
def _cdn_files_from_memory(page):
    def serve(route):
        url = route.request.url
        if url not in _CDN_FILES:
            for attempt in (1, 2):
                try:
                    response = route.fetch(timeout=20_000)
                    break
                except PlaywrightError:
                    if attempt == 2:
                        # the page closed while its file was fetched, a test that ends quickly: nothing left to abort
                        with contextlib.suppress(PlaywrightError):
                            route.abort()
                        return
            if response.status != 200:
                route.fulfill(response=response)  # a missing file stays missing, for the page to show
                return
            headers = {k: v for k, v in response.headers.items() if k.lower() not in _TRANSFER_HEADERS}
            _CDN_FILES[url] = (response.status, headers, response.body())
        status, headers, body = _CDN_FILES[url]
        route.fulfill(status=status, headers=headers, body=body)

    page.route(_CDN, serve)


# The map tiles the pages draw (OpenStreetMap, ArcGIS, CARTO: cycling_site/templates/_map_layers.html). A slow tile
# server held a map page's load past its 60 s once (Firefox, the calendar's map tab); no test looks at a tile's
# picture, only at the tiles' elements, so each is answered in the browser with a blank one -- nor do the tests then
# load the tile servers, whose usage policies ask for no bulk traffic.
_TILES = re.compile(r"^https://([a-z0-9-]+\.)*(tile\.openstreetmap\.org|arcgisonline\.com|basemaps\.cartocdn\.com)/")
_BLANK_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)


@pytest.fixture(autouse=True)
def _map_tiles_answered_in_the_browser(page):
    page.route(_TILES, lambda route: route.fulfill(status=200, content_type="image/png", body=_BLANK_PNG))


@pytest.fixture(autouse=True)
def _pings_answered_in_the_browser(page, request):
    """Every page says it was opened as it loads (issue #184), a request of its own that would land after
    the page -- one more write a flush could meet halfway. The browser answers it, except for a test of
    the counting itself (``@pytest.mark.counts_pages``)."""
    if "counts_pages" not in request.keywords:
        page.route("**/api/v1/stats/hit", lambda route: route.fulfill(status=204))


@pytest.fixture(autouse=True)
def _trainer_only_keeps_to_its_page(page, live_server, request):
    """A virtual ride test the skin jobs leave out keeps to the trainer's own page: one that opens a page the site
    draws is marked ``@pytest.mark.site_pages``, or no skin's job would run its checks of that page.

    It sees the pages of the test's own browser context: a test that looks at a page fetched another way -- a
    second context, Django's test client, ``page.request`` -- is marked by hand; a fetch for a cookie alone, as
    ``_member_on_the_trainer``'s, shows no page and needs no mark."""
    if not _trainer_only(request.node):
        yield
        return
    from django.conf import settings

    drawn: list[str] = []

    def seen(response):
        if (
            response.request.resource_type == "document"
            and not 300 <= response.status < 400  # a redirect only passes through: it draws nothing
            and response.url.startswith(live_server.url)
            and not response.url.startswith(live_server.url + settings.STATIC_URL)
            and "text/html" in (response.headers.get("content-type") or "")
        ):
            drawn.append(response.url)

    page.context.on("response", seen)
    yield
    # the browser's events reach the test only inside a call to it: a page a goto or a click in the test's last step
    # opened is waited for; one a script sends elsewhere at the very end is beyond it
    for opened in page.context.pages:
        with contextlib.suppress(PlaywrightError):
            opened.wait_for_load_state("domcontentloaded", timeout=2000)
    assert not drawn, f"it opens {drawn[0]}, a page the site draws: mark it @pytest.mark.site_pages"


@pytest.fixture(autouse=True)
def _generous_ci_timeouts(page):
    """Raise Playwright's default 30s navigation/action timeout.

    Each browser job runs two xdist workers on a two-core CI runner, so two browser instances and
    two threaded ``live_server``s compete for the same cores. Under that contention the slowest
    engine (firefox) sometimes needs more than 30s for an otherwise-fine page load, which showed up
    as spurious ``Page.goto: Timeout 30000ms exceeded`` failures on random pages. A genuinely broken
    page still fails, just at the higher bound.
    """
    page.set_default_navigation_timeout(60_000)
    page.set_default_timeout(60_000)


def inject_session(page, live_server, user):
    # django_language=ru cookie is read by LocaleMiddleware so CI browsers with
    # Accept-Language: en-US see Russian content by default.
    client = Client()
    client.force_login(user)
    session_value = client.cookies["sessionid"].value
    host = live_server.url.split("//")[1].split(":")[0]
    # the site has renewed its own session's cookie by now, and WebKit would keep both and send whoever was in before
    page.context.clear_cookies(name="sessionid")
    page.context.add_cookies(
        [
            {"name": "sessionid", "value": session_value, "domain": host, "path": "/"},
            {"name": "django_language", "value": "ru", "domain": host, "path": "/"},
        ]
    )


def choose_place(page, level: str, name: str) -> None:
    """Pick a place on the event form as a person does: open the level's menu, type, click the row.

    ``level`` is "country", "region", "city" or "venue".
    """
    page.locator(f"#loc-{level}").click()
    page.locator(f"#loc-{level}-menu .loc-pick-search").fill(name)
    row = page.locator(f"#loc-{level}-menu .loc-pick-row .dropdown-item", has_text=re.compile(f"^{re.escape(name)}$"))
    row.click()


def place_rows(page, level: str) -> list[str]:
    """The names a level's menu on the event form lists, the menu opened for it and closed again."""
    page.locator(f"#loc-{level}").click()
    rows = page.locator(f"#loc-{level}-menu .loc-pick-row .dropdown-item").all_inner_texts()
    page.keyboard.press("Escape")
    return rows


def open_filter_panel(page) -> None:
    """Expand the filter panel if it is collapsed (a phone folds it away on the calendar, list and map).

    No-op where the panel is already open: on a wide screen, or once opened earlier in the visit.
    """
    toggle = page.locator("button[data-bs-target='#filter-panel']")
    if toggle.count() == 0:
        return
    panel = page.locator("#filter-panel")
    if panel.is_visible():
        return
    # Visible already as it starts to unfold; wait for the unfolding to end, or a click lands on a
    # control that is still moving (seen on iPhone: "clicking the checkbox did not change its state").
    unfolded = page.locator("#filter-panel.show:not(.collapsing)")
    # WebKit on a phone now and then drops the tap on the toggle (seen in CI: the panel had not
    # unfolded after 60 s). Tap again while nothing has started to unfold, rather than wait on a tap
    # that did nothing; a second tap on a panel already unfolding would fold it back.
    for _ in range(3):
        toggle.click()
        try:
            unfolded.wait_for(state="visible", timeout=5000)
            return
        except PlaywrightError:
            if panel.evaluate("el => el.classList.contains('show') || el.classList.contains('collapsing')"):
                break
    unfolded.wait_for(state="visible")


def open_navbar_if_collapsed(page) -> None:
    """Open the hamburger menu on mobile if the navbar is collapsed."""
    nav = page.locator("#mainNav")
    if not nav.is_visible():
        page.locator(".navbar-toggler").click()
        # Bootstrap adds .show only after the collapse animation finishes;
        # waiting for visible would resolve mid-animation while overflow:hidden
        # still clips the buttons inside.
        page.locator(".navbar-collapse.show").wait_for(state="visible")


def close_navbar_if_open(page) -> None:
    """Close the hamburger menu a phone test opened: open, the sticky navbar covers the page below it."""
    if page.locator(".navbar-toggler").is_visible() and page.locator(".navbar-collapse.show").count():
        page.locator(".navbar-toggler").click()
        page.locator("#mainNav").wait_for(state="hidden")


def switch_locale(page, locale):
    """Switch locale by clicking the language-switcher form button in the navbar.

    All pages use a unified cookie-based locale via set_language form POSTs.
    Clicking the button sets the django_language cookie and redirects back to
    the current page with the new locale active.
    On mobile the navbar is collapsed; it is opened automatically before clicking.
    """
    open_navbar_if_collapsed(page)
    with page.expect_response(
        lambda response: response.request.method == "POST" and response.url.endswith("/i18n/set_language/")
    ):
        page.locator(f"form:has(input[name='language'][value='{locale}']) button[type='submit']").first.click()
    page.locator(f"html[lang='{locale}']").wait_for()
    page.wait_for_load_state("networkidle")


# ---------------------------------------------------------------------------
# DB state fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def wagtail_locales(db):
    """Ensure Wagtail Locale rows exist for all supported languages.

    With transaction=True tests the DB is flushed between tests, so migration-
    created rows are gone. This fixture recreates them for every test so that
    templates using Locale.get_active() don't raise DoesNotExist / 500.
    """
    from wagtail.models import Locale

    for lang_code in ("ru", "en", "kk"):
        Locale.objects.get_or_create(language_code=lang_code)


@pytest.fixture(autouse=True)
def wagtail_home_page(db, wagtail_locales):
    from wagtail.models import Page, Site

    from home.models import HomePage

    if Page.objects.filter(depth=1).exists():
        return

    root = Page.add_root(title="Root", slug="root")
    home = root.add_child(instance=HomePage(title="Home", slug="home", live=True))
    Site.objects.get_or_create(
        hostname="localhost",
        defaults={"root_page": home, "is_default_site": True, "port": 80},
    )
    # No per-locale page copies needed: HomePage.get_context() and the get_site_content
    # template tag now use request.LANGUAGE_CODE (set by Django's LocaleMiddleware) to
    # resolve SiteContent locale fields, bypassing Wagtail's translation.override(page.locale).


# ---------------------------------------------------------------------------
# user fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def organizer(db):
    return User.objects.create_user(
        username="e2e_organizer",
        email="e2e_organizer@test.local",
        password="testpass123!",
        role=User.Role.ORGANIZER,
    )


@pytest.fixture
def superuser(db):
    return User.objects.create_superuser(
        username="e2e_admin",
        email="e2e_admin@test.local",
        password="testpass123!",
        role=User.Role.OWNER,
    )


@pytest.fixture
def owner(db):
    """Non-superuser with OWNER role - can edit home page / site content."""
    return User.objects.create_user(
        username="e2e_owner",
        email="e2e_owner@test.local",
        password="testpass123!",
        role=User.Role.OWNER,
    )


@pytest.fixture
def admin_user(db):
    """Non-superuser with ADMIN role - can manage locations."""
    return User.objects.create_user(
        username="e2e_loc_admin",
        email="e2e_loc_admin@test.local",
        password="testpass123!",
        role=User.Role.ADMIN,
    )


# ---------------------------------------------------------------------------
# competition fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def approved_competition(db, organizer):
    return Competition.objects.create(
        title_ru="E2E Test Race RU",
        title_en="E2E Test Race",
        date_start=UPCOMING,
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
    )


@pytest.fixture
def competition_with_approval(db, organizer):
    return Competition.objects.create(
        title_ru="E2E Approval Race RU",
        title_en="E2E Approval Race",
        date_start=UPCOMING,
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
        registration_enabled=True,
        registration_mode=Competition.RegistrationMode.FREE,
        require_approval=True,
        require_payment=True,
    )


@pytest.fixture
def registration(db, competition_with_approval):
    return CompetitionRegistration.objects.create(
        competition=competition_with_approval,
        first_name="Ivan",
        last_name="Testov",
        birth_date=datetime.date(1990, 6, 15),
        gender="M",
    )


@pytest.fixture
def rejected_registration(db, competition_with_approval):
    return CompetitionRegistration.objects.create(
        competition=competition_with_approval,
        first_name="Pyotr",
        last_name="Rejected",
        birth_date=datetime.date(1985, 3, 10),
        gender="M",
        is_rejected=True,
        rejection_note="Test rejection",
    )


# ---------------------------------------------------------------------------
# discipline fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def road_category(db):
    return DisciplineCategory.objects.create(name_ru="Road", name_en="Road Cycling", order=1)


@pytest.fixture
def mtb_category(db):
    return DisciplineCategory.objects.create(name_ru="MTB", name_en="Mountain Bike", order=2)


@pytest.fixture
def road_discipline(db, road_category):
    return Discipline.objects.create(name_ru="Road Race", name_en="Road Race", category=road_category, order=1)


@pytest.fixture
def mtb_discipline(db, mtb_category):
    return Discipline.objects.create(
        name_ru="Cross-Country Olympic (XCO)",
        name_en="Cross-Country Olympic (XCO)",
        category=mtb_category,
        order=1,
    )


@pytest.fixture
def race_event_type(db):
    from calendar_app.models import EventType

    return EventType.objects.create(name_ru="Race", name_en="Race", order=1)


@pytest.fixture
def training_event_type(db):
    from calendar_app.models import EventType

    return EventType.objects.create(name_ru="Training", name_en="Training", order=2)


# ---------------------------------------------------------------------------
# location fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def location_tree(db):
    """Minimal 4-level tree: KZ > Region > Almaty > [hidden+real] + RU subtree."""
    from locations.models import Location

    kz = Location.add_root(name="KZ", name_ru="KZ", name_kk="KZ", name_en="KZ", sort_order=1)
    region = kz.add_child(name="KZ Region", name_ru="KZ Region", name_kk="KZ Region", name_en="KZ Region", sort_order=1)
    city = region.add_child(name="Almaty", name_ru="Almaty", name_kk="Almaty", name_en="Almaty", sort_order=1)
    hidden = city.add_child(
        name="Other Venue",
        name_ru="Other Venue",
        name_kk="Other Venue",
        name_en="Other Venue",
        sort_order=9999,
        is_hidden=True,
    )
    real = city.add_child(name="Velodrome", name_ru="Velodrome", name_kk="Velodrome", name_en="Velodrome", sort_order=1)
    ru = Location.add_root(name="RU", name_ru="RU", name_kk="RU", name_en="RU", sort_order=2)
    ru_region = ru.add_child(
        name="RU Region", name_ru="RU Region", name_kk="RU Region", name_en="RU Region", sort_order=1
    )
    ru_city = ru_region.add_child(name="Moscow", name_ru="Moscow", name_kk="Moscow", name_en="Moscow", sort_order=1)
    ru_hidden = ru_city.add_child(
        name="Other Venue",
        name_ru="Other Venue",
        name_kk="Other Venue",
        name_en="Other Venue",
        sort_order=9999,
        is_hidden=True,
    )
    return {
        "kz": Location.objects.get(pk=kz.pk),
        "region": Location.objects.get(pk=region.pk),
        "city": Location.objects.get(pk=city.pk),
        "hidden": Location.objects.get(pk=hidden.pk),
        "real": Location.objects.get(pk=real.pk),
        "ru": Location.objects.get(pk=ru.pk),
        "ru_hidden": Location.objects.get(pk=ru_hidden.pk),
    }


@pytest.fixture
def kz_competition(db, location_tree, organizer):
    """Approved competition in KZ / Almaty (hidden fallback venue)."""
    return Competition.objects.create(
        title_ru="KZ Race",
        date_start=UPCOMING,
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
        location=location_tree["hidden"],
    )


@pytest.fixture
def ru_competition(db, location_tree, organizer):
    """Approved competition in RU / Moscow (hidden fallback venue)."""
    return Competition.objects.create(
        title_ru="RU Race",
        date_start=UPCOMING,
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
        location=location_tree["ru_hidden"],
    )
