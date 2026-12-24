"""The cabinet's sections fold by their headers and the account keeps each fold, in any browser the member signs in on
(the maintainer, 2026-12-07); a link into a folded section opens it; the filters of the people a member handles are
folded until opened, and folded still say how many narrow the list."""

import datetime

import pytest
from playwright.sync_api import Page, expect

from accounts import virtual_members
from accounts.cabinet import Section
from accounts.models import User, VirtualMember
from tests.e2e.conftest import inject_session

PROFILE = "/en/accounts/profile/"


@pytest.fixture
def member(db):
    return User.objects.create_user(
        username="folder", email="folder@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )


def _kept(response) -> bool:
    return "/api/v1/cabinet/sections/" in response.url


def _as_another_browser(page: Page, live_server, member) -> None:
    """All this browser kept -- its cookies, its storage -- forgotten and the member signed in again: what the page
    shows then is the account's. The same page, so the suite's routes and timeouts stay with it."""
    page.evaluate("() => { localStorage.clear(); sessionStorage.clear(); }")
    page.context.clear_cookies()
    inject_session(page, live_server, member)


@pytest.mark.django_db(transaction=True)
def test_a_section_folded_is_folded_in_another_browser_and_opened_again_is_open(page: Page, live_server, member):
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}{PROFILE}")
    expect(page.locator("#role")).to_have_attribute("open", "")
    with page.expect_response(_kept):
        page.locator("#role > summary").click()
    expect(page.locator("#role .card-body")).to_be_hidden()

    _as_another_browser(page, live_server, member)
    page.goto(f"{live_server.url}{PROFILE}")
    expect(page.locator("#role")).not_to_have_attribute("open", "")
    expect(page.locator("#details")).to_have_attribute("open", "")  # the others as they were
    with page.expect_response(_kept):
        page.locator("#role > summary").click()
    _as_another_browser(page, live_server, member)
    page.goto(f"{live_server.url}{PROFILE}")
    expect(page.locator("#role")).to_have_attribute("open", "")


@pytest.mark.django_db(transaction=True)
def test_a_link_into_a_folded_section_opens_it_and_the_fold_stays(page: Page, live_server, member):
    # where connecting or disconnecting a service comes back to: a page loaded at the anchor, as a redirect lands
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}{PROFILE}")
    with page.expect_response(_kept):
        page.locator("#services > summary").click()
    page.goto(f"{live_server.url}/en/calendar/")
    page.goto(f"{live_server.url}{PROFILE}#services")
    expect(page.locator("#services")).to_have_attribute("open", "")
    page.goto(f"{live_server.url}{PROFILE}")
    expect(page.locator("#services")).not_to_have_attribute("open", "")
    page.goto(f"{live_server.url}{PROFILE}#services")  # the same page, its anchor changed
    expect(page.locator("#services")).to_have_attribute("open", "")


@pytest.mark.django_db(transaction=True)
def test_the_filters_are_folded_until_opened_and_folded_still_say_how_many_narrow_the_list(
    page: Page, live_server, member
):
    virtual_members.consent(member)
    for last_name, team in (("Sokolova", "Eagles"), ("Kim", "")):
        born = datetime.date(2012, 3, 4)
        VirtualMember.objects.create(
            owner=member, last_name=last_name, first_name="A", gender="F", birth_date=born, team=team
        )
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}{PROFILE}")
    card = page.locator("#managing")
    filters = card.locator("#people-filters")
    in_force = filters.locator(".people-filter-count")
    expect(filters).not_to_have_attribute("open", "")
    expect(card.locator("#vm-name")).to_be_hidden()
    expect(in_force).to_be_hidden()
    filters.locator("> summary").click()
    card.locator("#vm-team").select_option("Eagles")
    expect(in_force).to_have_text("1")
    filters.locator("> summary").click()  # folded again: the list stays narrowed, and the header says so
    expect(card.locator("#vm-team")).to_be_hidden()
    expect(in_force).to_be_visible()
    expect(in_force).to_have_text("1")
    expect(card.locator(".virtual-people > li:visible")).to_have_count(1)
    expect(card.locator(".vm-shown")).to_have_text("1")


@pytest.mark.django_db(transaction=True)
def test_the_cabinet_with_people_loads_without_a_script_error(page: Page, live_server, member):
    # the filters' count was set before the page's own scripts had loaded (review, 2026-12-07)
    virtual_members.consent(member)
    born = datetime.date(2012, 3, 4)
    VirtualMember.objects.create(owner=member, last_name="Kim", first_name="A", gender="F", birth_date=born)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}{PROFILE}")
    page.wait_for_load_state("load")
    expect(page.locator("#people-filters")).to_be_attached()
    assert not errors, errors


@pytest.mark.django_db(transaction=True)
def test_the_filters_a_browser_brings_back_on_back_still_narrow_the_list(page: Page, live_server, member):
    # Chromium fills the fields back in only after the page's load (review, 2026-12-07)
    virtual_members.consent(member)
    for last_name, team in (("Sokolova", "Eagles"), ("Kim", "")):
        born = datetime.date(2012, 3, 4)
        VirtualMember.objects.create(
            owner=member, last_name=last_name, first_name="A", gender="F", birth_date=born, team=team
        )
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}{PROFILE}")
    card = page.locator("#managing")
    card.locator("#people-filters > summary").click()
    card.locator("#vm-team").select_option("Eagles")
    expect(card.locator(".vm-shown")).to_have_text("1")
    page.goto(f"{live_server.url}/en/calendar/")
    page.go_back()
    expect(card.locator("#vm-team")).to_have_value("Eagles")  # the browser brings it back
    expect(card.locator(".virtual-people > li:visible")).to_have_count(1)
    expect(card.locator(".vm-shown")).to_have_text("1")
    expect(card.locator(".people-filter-count")).to_have_text("1")


@pytest.mark.django_db(transaction=True)
def test_a_link_to_the_section_the_address_already_names_opens_it_again(page: Page, live_server, owner):
    # the owners' banner leads to the service accounts; folded there, its link tapped again fires no hashchange
    inject_session(page, live_server, owner)
    page.goto(f"{live_server.url}{PROFILE}")
    choose = page.get_by_role("region", name="Service accounts").get_by_role("link", name="Choose")
    choose.click()
    expect(page.locator("#service-accounts")).to_have_attribute("open", "")
    # by the keyboard, both: a click landed beside its mark while the page still scrolled to the anchor (webkit, CI),
    # until the tests' pages jumped there (conftest.py)
    with page.expect_response(_kept):
        page.locator("#service-accounts > summary").press("Enter")
    expect(page.locator("#service-accounts")).not_to_have_attribute("open", "")
    choose.press("Enter")
    expect(page.locator("#service-accounts")).to_have_attribute("open", "")


@pytest.mark.django_db(transaction=True)
def test_two_quick_taps_on_a_header_reach_the_account_in_their_order(page: Page, live_server, member):
    # a fold's PUT goes once the one before it has answered: the account ends as the last tap left the section
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}{PROFILE}")
    held = []
    page.route(f"**/api/v1/cabinet/sections/{Section.ROLE.value}", lambda route: held.append(route))
    header = page.locator("#role > summary")
    header.click()  # folded, its PUT held on the way
    header.click()  # open again at once
    expect(page.locator("#role")).to_have_attribute("open", "")
    page.wait_for_timeout(500)
    assert len(held) == 1  # the second waits for the first's answer
    held[0].continue_()
    for _ in range(100):
        if len(held) == 2:
            break
        page.wait_for_timeout(100)
    with page.expect_response(_kept):
        held[1].continue_()
    member.refresh_from_db()
    assert member.cabinet_sections == {}  # open: the section's default, nothing kept
