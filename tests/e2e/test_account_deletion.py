"""A member deletes their own account from the cabinet (the maintainer, 2026-12-29): the button among their details, the
page that says what goes and what stays, and its one question."""

import re

import pytest
from playwright.sync_api import Page, expect

from accounts.models import User
from tests.e2e.conftest import inject_session

PASSWORD = "testpass123!"
LANGUAGES = ("ru", "kk", "en")
#: what of the page stands past the screen's right edge
SPILLS = "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"


@pytest.fixture
def member(db):
    return User.objects.create_user(
        username="leaver", email="leaver@test.local", password=PASSWORD, role=User.Role.PARTICIPANT
    )


def _button(page: Page):
    return page.locator('#details a[href$="/accounts/profile/delete/"]')


def _there(member) -> bool:
    return User.objects.filter(pk=member.pk).exists()


@pytest.mark.django_db(transaction=True)
def test_the_password_deletes_the_account_and_a_wrong_one_or_cancel_does_not(page: Page, live_server, member):
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/en/accounts/profile/")
    _button(page).click()
    expect(page.get_by_role("heading", name="Delete your account?")).to_be_visible()
    page.get_by_role("link", name="Cancel").click()
    expect(page).to_have_url(f"{live_server.url}/en/accounts/profile/")
    _button(page).click()
    page.get_by_label("Password", exact=True).fill("another")
    page.get_by_role("button", name="Delete account").click()
    expect(page.get_by_text("Incorrect password.")).to_be_visible()
    # what is wrong is read out with the field
    expect(page.get_by_label("Password", exact=True)).to_have_accessible_description(
        re.compile(r"Incorrect password\.")
    )
    assert _there(member)

    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_role("button", name="Delete account").click()
    expect(page.get_by_text("Your account is deleted.")).to_be_visible()
    assert not _there(member)
    page.goto(f"{live_server.url}/en/accounts/profile/")
    expect(page).to_have_url(f"{live_server.url}/en/accounts/login/?next=/en/accounts/profile/")


@pytest.mark.django_db(transaction=True)
def test_a_member_without_a_password_ticks_the_box_by_its_words(page: Page, live_server, member):
    member.set_unusable_password()  # as one who signs in through Google, GitHub or Strava alone
    member.save()
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/en/accounts/profile/delete/")
    expect(page.locator('input[type="password"]')).to_have_count(0)
    page.get_by_role("button", name="Delete account").click()
    expect(page.get_by_text("This field is required.")).to_be_visible()
    expect(page.get_by_role("checkbox")).to_have_accessible_description("This field is required.")
    assert _there(member)
    page.get_by_text("I understand that the account and its data cannot be restored").click()
    page.get_by_role("button", name="Delete account").click()
    expect(page.get_by_text("Your account is deleted.")).to_be_visible()
    assert not _there(member)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [320, 360, 768, 1280])
def test_its_buttons_stand_whole_in_a_row_a_finger_hits(page: Page, live_server, member, width):
    page.set_viewport_size({"width": width, "height": 800})
    inject_session(page, live_server, member)
    for language in LANGUAGES:
        for at, row in (("", "#details .card-footer .btn"), ("delete/", ".account-delete form .btn")):
            page.goto(f"{live_server.url}/{language}/accounts/profile/{at}")
            boxes = [box for button in page.locator(row).all() if (box := button.bounding_box())]
            where = (language, at, boxes)
            assert len(boxes) == 2, where
            assert all(box["height"] >= 44 for box in boxes), where
            assert page.evaluate(SPILLS) <= 0, where
            if width >= 360 or not at:  # on the narrowest phones the page's two may stand one under the other
                assert (boxes[0]["y"], boxes[0]["height"]) == (boxes[1]["y"], boxes[1]["height"]), where
                assert boxes[0]["x"] + boxes[0]["width"] + 8 <= boxes[1]["x"], where
