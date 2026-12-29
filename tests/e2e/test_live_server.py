"""The browser tests' own server between one test's page and the next, and their pages."""

import pytest
import requests
from playwright.sync_api import Error as PlaywrightError

from tests.e2e import conftest


@pytest.mark.django_db(transaction=True)
def test_a_request_that_comes_after_the_page_has_closed_is_turned_away_until_the_next_test(live_server):
    address = live_server.url + "/api/v1/version/"
    a_test = conftest._finish_live_requests.__wrapped__()
    next(a_test)
    assert requests.get(address, timeout=30).status_code == 200
    assert next(a_test, "over") == "over"
    assert requests.get(address, timeout=30).status_code == 500
    next(conftest._finish_live_requests.__wrapped__())
    assert requests.get(address, timeout=30).status_code == 200


@pytest.mark.django_db(transaction=True)
def test_a_page_goes_at_once_where_it_scrolls_to(page, live_server):
    page.goto(f"{live_server.url}/en/")
    assert page.evaluate("getComputedStyle(document.documentElement).scrollBehavior") == "auto"


def test_a_page_webkit_failed_to_open_by_its_own_error_is_asked_for_once_more():
    answers = [PlaywrightError("Page.goto: WebKit encountered an internal error"), "opened"]
    asked = []

    def goto(url, **how):
        asked.append((url, how))
        answer = answers.pop(0)
        if isinstance(answer, PlaywrightError):
            raise answer
        return answer

    assert conftest.past_webkits_own_error(goto)("/en/", wait_until="commit") == "opened"
    assert asked == [("/en/", {"wait_until": "commit"})] * 2
    # what the site or the browser says of the page itself is the test's to hear
    answers = [PlaywrightError("Page.goto: net::ERR_CONNECTION_REFUSED"), "opened"]
    with pytest.raises(PlaywrightError, match="REFUSED"):
        conftest.past_webkits_own_error(goto)("/en/")


def test_a_page_that_reloads_itself_is_waited_for_as_a_reload_is(page, browser_name):
    asked = []

    def answer(route):
        asked.append(route.request.url)
        route.fulfill(body=f"<title>{len(asked)}</title>", content_type="text/html")

    page.route("http://a.page/", answer)
    page.goto("http://a.page/")
    assert conftest.reloaded_by_itself(page)().ok
    assert (len(asked), page.title()) == (2, "2")
    assert ("reload" in vars(page)) == (browser_name == "firefox")  # the fixture's own, there alone
