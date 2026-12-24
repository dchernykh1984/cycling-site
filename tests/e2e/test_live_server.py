"""The browser tests' own server between one test's page and the next, and their pages."""

import pytest
import requests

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
