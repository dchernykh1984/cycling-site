"""E2E for the partners' logos: the owner adds one in a browser, and it stands at the foot of every page."""

import pytest
from playwright.sync_api import Page, expect

from accounts.models import User
from home.models import Partner
from tests.e2e.conftest import inject_session
from tests.test_partners import _partner, _picture

LOADED = "[...document.querySelectorAll('.partners img')].every(img => img.complete && img.naturalWidth > 0)"


@pytest.mark.django_db(transaction=True)
def test_the_owner_adds_a_partner_and_readers_see_its_logo_on_every_page(page: Page, live_server, tmp_path):
    owner = User.objects.create_user(username="owner", email="owner@example.com", password="pw", role=User.Role.OWNER)
    logo = tmp_path / "giant.png"
    logo.write_bytes(_picture(size=(900, 300)))
    inject_session(page, live_server, owner)
    page.goto(f"{live_server.url}/en/home/edit/")
    expect(page.locator(".partners")).to_have_count(0)  # none yet: the page as it was
    page.get_by_role("link", name="Add partner").click()
    page.set_input_files("#id_logo", str(logo))
    page.fill("#id_url", "https://example.org/giant")
    page.fill("#id_name_en", "Giant")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.locator("#partners li")).to_contain_text("Giant")
    page.goto(f"{live_server.url}/en/news/")
    link = page.locator(".partners a")
    expect(link).to_have_attribute("href", "https://example.org/giant")
    expect(link.locator("img")).to_have_attribute("alt", "Giant")
    link.scroll_into_view_if_needed()
    page.wait_for_function(LOADED)
    assert Partner.objects.count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [320, 360, 768, 1280])
def test_the_logos_fit_the_screen_and_a_finger(page: Page, live_server, width):
    for name in ("Federation", "Giant", "Club", "School"):
        partner = _partner(name)
        if name == "Club":  # tall rather than wide
            from django.core.files.base import ContentFile

            partner.logo.save("logo.png", ContentFile(_picture(size=(150, 400)), name="logo.png"))
    page.set_viewport_size({"width": width, "height": 720})
    page.goto(f"{live_server.url}/en/news/")
    page.locator(".partners").scroll_into_view_if_needed()
    page.wait_for_function(LOADED)
    assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
    for box in page.evaluate(
        """[...document.querySelectorAll('.partner-logo')].map(link => {
            const plate = link.getBoundingClientRect(), img = link.querySelector('img').getBoundingClientRect();
            return {width: plate.width, height: plate.height, right: plate.right,
                    inside: img.width <= plate.width && img.height <= plate.height, seen: img.width > 10};
        })"""
    ):
        assert box["width"] >= 44 and box["height"] >= 44 and box["right"] <= width, box
        assert box["inside"] and box["seen"], box
