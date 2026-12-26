"""Beside the links to the desktop app's downloads: the reader's system and the release's file for it, or that the app
does not support it yet (static/trainer/app-platform.js; the maintainer, 2026-12-25)."""

import json
import re
from pathlib import Path

import pytest
from django.conf import settings
from django.template.loader import render_to_string
from django.utils.translation import override
from playwright.sync_api import Page, expect

from accounts.models import User
from tests.e2e.conftest import inject_session

SCRIPT = Path(settings.BASE_DIR) / "trainer/static/trainer/app-platform.js"

# the browser as the page sees it: the user agent, how many fingers its screen takes, what Chromium tells when asked
AS = """([ua, touch, platform, told]) => {
  const is = (name, value) => Object.defineProperty(navigator, name, { value, configurable: true });
  is('userAgent', ua); is('maxTouchPoints', touch);
  const answer = () => told ? Promise.resolve(told) : Promise.reject(new Error('refused'));
  is('userAgentData', platform ? { platform, getHighEntropyValues: answer } : undefined);
}"""

CHROME = "Mozilla/5.0 (X; Y) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36"
CHROME_ANDROID = CHROME.replace("X; Y", "Linux; Android 10; K")
FIREFOX = "Mozilla/5.0 (%s; rv:151.0) Gecko/20100101 Firefox/151.0"
SAFARI = "Mozilla/5.0 (%s) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.1 Safari/605.1.15"


def _chip(architecture: str, bitness: str = "64", wow64: bool = False) -> dict:
    return {"architecture": architecture, "bitness": bitness, "wow64": wow64}


def _file(name: str) -> str:
    return f"virtual-ride-\u2026-{name}.zip"


# the longest words, a computer's: a Mac whose browser keeps its processor to itself. A phone's width has a phone's
MAC = [SAFARI % "Macintosh; Intel Mac OS X 10_15_7", 0, None, None]
CASES = {
    "windows-x64": ((CHROME, 0, "Windows", _chip("x86")), "Windows, x64", "win-x64"),
    "windows-arm": ((CHROME, 0, "Windows", _chip("arm")), "Windows, ARM64", "win-arm64"),
    "a-32-bit-browser": ((CHROME, 0, "Windows", _chip("x86", "32", wow64=True)), "Windows, x64", "win-x64"),
    "windows-32-bit": ((CHROME, 0, "Windows", _chip("x86", "32")), "Windows, x86 (32-bit)", None),
    "mac-apple": ((CHROME, 0, "macOS", _chip("arm")), "macOS, Apple (ARM64)", "mac-arm64"),
    "mac-intel": ((CHROME, 0, "macOS", _chip("x86")), "macOS, Intel", "mac-x64"),
    "linux-x64": ((CHROME, 0, "Linux", _chip("x86")), "Linux, x64", "linux-x64"),
    "android": ((CHROME_ANDROID, 5, "Android", _chip("")), "Android", None),
    "chromeos": ((CHROME, 0, "Chrome OS", _chip("x86")), "ChromeOS", None),
    "firefox-linux": ((FIREFOX % "X11; Linux x86_64", 0, None, None), "Linux, x64", "linux-x64"),
    "firefox-linux-arm": ((FIREFOX % "X11; Linux aarch64", 0, None, None), "Linux, ARM64", "linux-arm64"),
    "firefox-android": ((FIREFOX % "Android 16; Mobile", 5, None, None), "Android", None),
    "iphone": ((SAFARI % "iPhone; CPU iPhone OS 18_7 like Mac OS X", 5, None, None), "iOS", None),
    "ipad": ((SAFARI % "Macintosh; Intel Mac OS X 10_15_7", 5, None, None), "iPadOS", None),
}


def _said(page: Page, browser: tuple) -> str:
    """What the hint says in this browser, its words the template's."""
    with override("en"):
        hint = re.sub(r"<script.*?</script>", "", render_to_string("trainer/_app_platform.html"))
    page.set_content(hint)
    page.evaluate(AS, list(browser))
    page.add_script_tag(path=SCRIPT)
    page.evaluate("() => new Promise(done => setTimeout(done, 0))")  # what Chromium tells comes by a promise
    return page.locator(".app-platform").inner_text()


@pytest.mark.parametrize("case", CASES)
def test_the_system_is_named_with_its_file_or_as_one_not_supported_yet(page: Page, case: str):
    browser, system, name = CASES[case]
    rest = f"The file for it: {_file(name)}." if name else "The app does not support it yet."
    assert _said(page, browser) == f"Your system: {system}. {rest}"


def test_a_processor_the_browser_keeps_to_itself_is_asked_of_the_reader(page: Page):
    either = f"The file for it: {_file('win-x64')}, or, with an ARM processor, \u2026-win-arm64.zip."
    assert _said(page, (FIREFOX % "Windows NT 10.0; Win64; x64", 0, None, None)) == f"Your system: Windows. {either}"
    # Chromium's own, its answer refused by a policy
    assert _said(page, (CHROME, 0, "Windows", None)) == f"Your system: Windows. {either}"
    # Safari calls every Mac an Intel one
    mac = _said(page, (SAFARI % "Macintosh; Intel Mac OS X 10_15_7", 0, None, None))
    either = f"The file for it: {_file('mac-arm64')}, or, with an Intel processor, \u2026-mac-x64.zip"
    assert mac == f"Your system: macOS. {either} (Apple menu, About This Mac)."


def test_a_system_the_browser_does_not_name_leaves_the_line_empty(page: Page):
    assert _said(page, (FIREFOX % "X11; FreeBSD amd64", 0, None, None)) == ""


def _without_its_words(page: Page, address: str, asked: str):
    """What is asked of the page before the hint's words come; it is left with them. Two loads, not one with the script
    held: WebKit and Firefox say a skin's own fonts are in -- they change every width -- once the page has loaded whole,
    and a page whose script is held never does: the pipeline's jobs stood for good (review, 2026-12-26)."""
    fonts, empty = "document.fonts.ready.then(() => null)", {"body": "", "content_type": "text/javascript"}
    come: list[bool] = []
    page.route("**/app-platform.js", lambda route: route.continue_() if come else route.fulfill(**empty))
    page.goto(address)
    page.evaluate(fonts)
    expect(page.locator(".app-platform")).to_be_empty()
    before = page.evaluate(asked)
    come.append(True)
    page.reload()
    page.evaluate(fonts)
    expect(page.locator(".app-platform")).not_to_be_empty()
    return before


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
@pytest.mark.parametrize("width", [360, 768, 1024, 1280])
def test_the_ride_s_page_has_the_hint_by_its_link_and_nothing_moves_as_it_comes(
    page: Page, live_server, lang: str, width: int
):
    page.set_viewport_size({"width": width, "height": 800})
    page.add_init_script(f"({AS})({json.dumps(MAC if width >= 768 else CASES['android'][0])})")
    page.route("**/virtual-ride.html*", lambda route: route.fulfill(body=""))  # the ride itself is not this test's
    places = """['#virtual-ride-app', '.virtual-ride-frame'].map(at => {
      const { x, y, width, height } = document.querySelector(at).getBoundingClientRect(); return [x, y, width, height];
    })"""
    before = _without_its_words(page, f"{live_server.url}/{lang}/virtual-ride/", places)
    assert page.evaluate(places) == before
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if width < 768:
        return
    # in any font: a skin's wider letters took a line more than was kept (CI's dark, orange and ubt-dark, 2026-12-26)
    moved = page.evaluate(
        """() => {
          const line = document.querySelector('.app-platform'), words = line.textContent, out = [];
          for (let k = 0; k <= 30; k++) {
            line.style.letterSpacing = k / 100 + 'em';
            line.textContent = ''; const kept = line.offsetHeight; line.textContent = words;
            if (line.offsetHeight !== kept) out.push(k / 100);
          }
          return out;
        }"""
    )
    assert not moved, moved


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("case", ["iphone", "ipad", "android", "firefox-android", "windows-x64"])
def test_over_the_ride_a_phone_is_not_said_to_be_unsupported(page: Page, live_server, case: str):
    """The app has none for a phone, and over the ride that read as the ride's own, which works there (riders' letters,
    2026-12-26): no line, nor its room, from the first. A computer has it, and the member's page says it to all."""
    page.set_viewport_size({"width": 390, "height": 800})
    page.add_init_script(f"({AS})({json.dumps(CASES[case][0])})")
    page.route("**/virtual-ride.html*", lambda route: route.fulfill(body=""))
    page.goto(f"{live_server.url}/en/virtual-ride/")
    line, gives = page.locator(".virtual-ride .app-platform"), page.locator(".virtual-ride .app-gives")
    if case == "windows-x64":
        expect(line).to_contain_text("Your system: Windows, x64.")
        expect(gives).to_contain_text("rides with no internet")
        # under the app's own link, the last: under the full screen's they read as what that gives (review)
        expect(page.locator("#virtual-ride-fullscreen + #virtual-ride-app")).to_have_count(1)
        return
    expect(line).to_be_hidden()
    expect(gives).to_be_hidden()
    gap = """() => document.querySelector('.virtual-ride-frame').getBoundingClientRect().top
      - document.querySelector('#virtual-ride-app').getBoundingClientRect().bottom"""
    assert page.evaluate(gap) < 16  # the row's own margin; the line's room is 48 px


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
@pytest.mark.parametrize("width", [360, 768, 1280])
def test_nothing_of_the_profile_moves_as_the_hint_comes(page: Page, live_server, lang: str, width: int):
    # the ride's page alone kept the hint's room: the profile's cards under it went down 42 px (review, 2026-12-26)
    page.set_viewport_size({"width": width, "height": 800})
    page.add_init_script(f"({AS})({json.dumps(MAC if width >= 768 else CASES['android'][0])})")
    member = User.objects.create_user(
        username="platform", email="platform@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )
    inject_session(page, live_server, member)
    height = "document.querySelector('.app-platform').offsetHeight"
    before = _without_its_words(page, f"{live_server.url}/{lang}/accounts/profile/", height)
    assert page.evaluate(height) == before > 0
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    # its words begin where the card's other lines do
    assert page.evaluate("""() => {
      const line = document.querySelector('.app-platform'), words = document.createRange();
      words.selectNodeContents(line);
      return Math.abs(words.getBoundingClientRect().left - line.getBoundingClientRect().left) < 1;
    }""")
