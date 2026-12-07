"""The profile's role card: each role's name stands apart from the line on what it may do, and its button counts
down with the contact card's."""

import re

import pytest
from django.utils import timezone
from playwright.sync_api import Page, expect

from accounts.models import User
from tests.e2e.conftest import inject_session

LOOK = "e => { const s = getComputedStyle(e); return {color: s.color, size: parseFloat(s.fontSize)}; }"


@pytest.mark.django_db(transaction=True)
def test_a_roles_name_reads_apart_from_its_line(page: Page, live_server):
    """The name in the page's text colour, the line smaller and in another, muted one: the line is a hint, the
    name the role -- muted alike, they read as one (seen in the dark UBT skin, 2026-11-12)."""
    member = User.objects.create_user(
        username="e2e_roles", email="e2e_roles@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/ru/accounts/profile/")
    rows = page.locator("#role .role-ladder > li")
    expect(rows).to_have_count(len(User.ROLE_HIERARCHY))
    for row in rows.all():
        name = row.locator(".role-name").evaluate(LOOK)
        line = row.locator(".role-about").evaluate(LOOK)
        assert name["color"] != line["color"] and name["size"] > line["size"], (name, line)


@pytest.mark.django_db(transaction=True)
def test_the_role_and_contact_buttons_count_the_same_seconds_down(page: Page, live_server):
    """Both write to one mailbox through one reservation. The contact card now sits above the role card
    (the maintainer's order, 2026-12-06): the script counting both down comes after both buttons."""
    member = User.objects.create_user(
        username="e2e_waits",
        email="e2e_waits@test.local",
        password="testpass123!",
        role=User.Role.PARTICIPANT,
        last_mail_action_at=timezone.now(),
    )
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/en/accounts/profile/")
    expect(page.locator("#contact-btn")).to_have_text(re.compile(r"^Write to the site owners \(\d+:[0-5]\d\)$"))
    expect(page.locator("#role-btn")).to_have_text(re.compile(r"^Request a role \(\d+:[0-5]\d\)$"))
