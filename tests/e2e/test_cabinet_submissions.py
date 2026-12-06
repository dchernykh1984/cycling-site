"""The cabinet's one table of what a member sent -- events, articles and news (the maintainer, 2026-12-06) -- fits the
profile's column at every width: its rows read as cards, an event's buttons inside the section, nothing sideways."""

import pytest
from playwright.sync_api import Page, expect

from accounts.models import User
from calendar_app.models import Competition
from knowledge.models import DraftSubmission
from tests.e2e.conftest import UPCOMING, inject_session


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [360, 1280])
def test_an_event_s_buttons_stay_in_the_section_and_nothing_scrolls_sideways(page: Page, live_server, width):
    member = User.objects.create_user(
        username="sender",
        email="sender@test.local",
        password="testpass123!",
        role=User.Role.PARTICIPANT,
        theme="orange",  # the site's own skin, where a small button is 32 px tall
    )
    Competition.objects.create(
        title_ru="A race turned down with a long name to wrap over its lines",
        submitted_by=member,
        date_start=UPCOMING,
        status=Competition.Status.REJECTED,
        rejection_reason="No start point",
    )
    DraftSubmission.objects.create(
        author=member,
        submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE,
        locale="kk",
        title="An article",
        body="Text",
    )
    page.set_viewport_size({"width": width, "height": 900})
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/kk/accounts/profile/")
    table = page.locator(".my-submissions")
    expect(table.locator("tbody tr")).to_have_count(2)
    assert page.evaluate("document.scrollingElement.scrollWidth <= document.scrollingElement.clientWidth")
    box = page.locator(".table-responsive", has=table).bounding_box()  # what is seen of it, not the table's own width
    assert box
    buttons = table.locator(".reg-actions .btn").all()
    assert len(buttons) == 3, len(buttons)  # edit, resubmit, delete
    for button in buttons:
        own = button.bounding_box()
        assert own and own["x"] >= box["x"] - 1 and own["x"] + own["width"] <= box["x"] + box["width"] + 1, (
            button.inner_text(),
            own,
            box,
        )
        assert round(own["height"], 1) >= 44, (button.inner_text(), own)  # a finger's room (review, 2026-12-06)
    # each value named beside it, the type a column of its own
    expect(table.locator("tbody tr").first.locator("td[data-label]")).to_have_count(4)
