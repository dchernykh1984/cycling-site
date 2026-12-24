"""E2E tests for participant list button visibility and approve/reject workflow."""

import pytest
from django.utils.translation import gettext, override
from playwright.sync_api import Page, expect

from calendar_app.models import Competition
from tests.e2e.conftest import UPCOMING, inject_session
from tests.e2e.test_interface_rules import _REACH


def _goto_participants(page, live_server, user, competition):
    inject_session(page, live_server, user)
    page.goto(f"{live_server.url}/ru/competitions/{competition.pk}/participants/")


# ---------------------------------------------------------------------------
# approve / reject button visibility
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_approve_reject_buttons_visible_when_approval_required(
    page: Page, live_server, organizer, competition_with_approval, registration
):
    _goto_participants(page, live_server, organizer, competition_with_approval)
    # Approve button is visible for a pending registration
    expect(page.locator("form[action*='/approve/'] button")).to_be_visible()
    # Reject button is visible
    expect(page.locator("button[data-bs-target*='reject']")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_approve_reject_buttons_hidden_without_approval(page: Page, live_server, organizer, db):
    """When require_approval=False, approve/reject buttons must not appear."""

    comp = Competition.objects.create(
        title_ru="No Approval RU",
        title_en="No Approval",
        date_start=UPCOMING,
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
        registration_enabled=True,
        registration_mode=Competition.RegistrationMode.FREE,
        require_approval=False,
        require_payment=False,
    )
    import datetime as dt

    from registrations.models import CompetitionRegistration

    CompetitionRegistration.objects.create(
        competition=comp,
        first_name="Test",
        last_name="User",
        birth_date=dt.date(1990, 1, 1),
        gender="M",
    )
    _goto_participants(page, live_server, organizer, comp)
    expect(page.locator("form[action*='/approve/'] button")).to_have_count(0)
    expect(page.locator("button[data-bs-target*='reject']")).to_have_count(0)


# ---------------------------------------------------------------------------
# mark paid button visibility
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_mark_paid_visible_when_payment_required(
    page: Page, live_server, organizer, competition_with_approval, registration
):
    _goto_participants(page, live_server, organizer, competition_with_approval)
    expect(page.locator("form[action*='/mark-paid/'] button")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_mark_paid_hidden_without_payment(page: Page, live_server, organizer, db):
    import datetime as dt

    comp = Competition.objects.create(
        title_ru="No Payment RU",
        title_en="No Payment",
        date_start=UPCOMING,
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
        registration_enabled=True,
        registration_mode=Competition.RegistrationMode.FREE,
        require_approval=False,
        require_payment=False,
    )
    from registrations.models import CompetitionRegistration

    CompetitionRegistration.objects.create(
        competition=comp,
        first_name="Test",
        last_name="User",
        birth_date=dt.date(1990, 1, 1),
        gender="M",
    )
    _goto_participants(page, live_server, organizer, comp)
    expect(page.locator("form[action*='/mark-paid/'] button")).to_have_count(0)


# ---------------------------------------------------------------------------
# approve button visible for rejected participant
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_approve_button_visible_for_rejected_participant(
    page: Page, live_server, organizer, competition_with_approval, rejected_registration
):
    """After rejection, Approve button must remain available (to undo rejection)."""
    _goto_participants(page, live_server, organizer, competition_with_approval)
    # Rejected row: approve button must exist
    expect(page.locator("form[action*='/approve/'] button")).to_be_visible()
    # Reject button must NOT be shown for already-rejected participant
    expect(page.locator("button[data-bs-target*='reject']")).to_have_count(0)


# ---------------------------------------------------------------------------
# approved / paid columns only shown when feature is enabled
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_approved_column_hidden_without_approval(page: Page, live_server, organizer, db):

    comp = Competition.objects.create(
        title_ru="No Approval Col RU",
        title_en="No Approval Col",
        date_start=UPCOMING,
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
        registration_enabled=True,
        registration_mode=Competition.RegistrationMode.FREE,
        require_approval=False,
        require_payment=False,
    )
    _goto_participants(page, live_server, organizer, comp)
    # "Approved" column header must not appear for manager when require_approval=False
    header_texts = page.locator("table thead th").all_inner_texts()
    assert not any("approved" in t.lower() for t in header_texts)


@pytest.mark.django_db(transaction=True)
def test_participant_list_no_horizontal_scroll_with_long_values(page: Page, live_server, organizer, db):
    """Long names / city values must wrap (overflow-wrap), not push the participant table past
    its container and produce a horizontal scrollbar."""
    import datetime

    from registrations.models import CompetitionRegistration

    long = "Averyveryverylongunbreakableplaceholdervalueforlayouttest"
    comp = Competition.objects.create(
        title_ru="Scroll Test RU",
        title_en="Scroll Test",
        date_start=UPCOMING,
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
        registration_enabled=True,
        registration_mode=Competition.RegistrationMode.FREE,
    )
    CompetitionRegistration.objects.create(
        competition=comp,
        first_name=long,
        last_name=long,
        city=long,
        birth_date=datetime.date(1990, 1, 1),
        gender="M",
    )
    inject_session(page, live_server, organizer)
    page.set_viewport_size({"width": 1200, "height": 800})
    page.goto(f"{live_server.url}/ru/competitions/{comp.pk}/participants/")
    expect(page.locator(".participant-list-table")).to_be_visible()
    overflow = page.evaluate(
        "() => { const el = document.querySelector('.table-responsive'); return el.scrollWidth - el.clientWidth; }"
    )
    assert overflow <= 1, f"participant list overflows horizontally by {overflow}px"


@pytest.mark.django_db(transaction=True)
def test_participant_list_stacks_into_cards_on_mobile(page: Page, live_server, organizer, db):
    """On a phone-width viewport the participant table renders as stacked cards: the header row
    is hidden, every data cell exposes its column name via data-label, and there is no
    horizontal scroll (mirrors the calendar list's mobile card layout)."""
    import datetime

    from registrations.models import CompetitionRegistration

    comp = Competition.objects.create(
        title_ru="Cards Test RU",
        title_en="Cards Test",
        date_start=UPCOMING,
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
        registration_enabled=True,
        registration_mode=Competition.RegistrationMode.FREE,
    )
    CompetitionRegistration.objects.create(
        competition=comp,
        first_name="Denis",
        last_name="Chernykh",
        city="Almaty",
        birth_date=datetime.date(1984, 1, 1),
        gender="M",
    )
    inject_session(page, live_server, organizer)
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{live_server.url}/ru/competitions/{comp.pk}/participants/")

    expect(page.locator(".participant-list-table thead")).to_be_hidden()
    expect(page.locator(".participant-list-table td[data-label]").first).to_be_visible()
    overflow = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    assert overflow <= 1, f"mobile participant list overflows horizontally by {overflow}px"


# ---------------------------------------------------------------------------
# no word split in the organizer's table
# ---------------------------------------------------------------------------

_SPLIT_WORDS = """
() => {
  const split = [];
  document.querySelectorAll('.participant-list-table th, .participant-list-table td').forEach(cell => {
    const walk = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
    for (let node = walk.nextNode(); node; node = walk.nextNode()) {
      if (!node.parentElement.offsetParent) continue;
      for (const word of node.textContent.matchAll(/[^\\s\\-]{4,}/g)) {
        const range = document.createRange();
        range.setStart(node, word.index); range.setEnd(node, word.index + word[0].length);
        const lines = new Set([...range.getClientRects()].filter(q => q.width > 0).map(q => Math.round(q.top)));
        if (lines.size > 1) split.push(word[0]);
      }
    }
  });
  const root = document.scrollingElement;
  return {split, pageFits: root.scrollWidth <= root.clientWidth};
}
"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [768, 1200, 1280])
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_the_organizers_table_splits_no_word_and_never_widens_the_page(
    page: Page, live_server, organizer, competition_with_approval, registration, width, lang
):
    """Every column an organizer sees, each heading and value whole: a table from 1200px, where
    the headings were split inside words at 1280px, and cards below it."""
    page.set_viewport_size({"width": width, "height": 900})
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/{lang}/competitions/{competition_with_approval.pk}/participants/")
    result = page.evaluate(_SPLIT_WORDS)
    assert result["split"] == [], f"words split across lines: {result['split']}"
    assert result["pageFits"], "the page scrolls sideways"


_NUMBERS_ON_TWO_LINES = """
() => [...document.querySelectorAll('.participant-list-table tbody td:first-child')].map(cell => {
  const range = document.createRange();
  range.selectNodeContents(cell);
  const lines = new Set([...range.getClientRects()].filter(r => r.width > 0).map(r => Math.round(r.top)));
  return {number: cell.textContent.trim(), lines: lines.size};
}).filter(row => row.lines > 1)
"""


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [1200, 1440])
def test_a_number_stays_on_one_line_however_crowded_the_table(page: Page, live_server, organizer, width):
    """An organizer's crowded table -- dates of birth, long team names, entries made by somebody else --
    squeezed the number column to one digit, and 22 stood as a 2 over a 2."""
    import datetime

    from registrations.models import CompetitionRegistration, RegistrationCategory, Team

    comp = Competition.objects.create(
        title_ru="Crowded RU",
        title_en="Crowded",
        date_start=UPCOMING,
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
        registration_enabled=True,
        registration_mode=Competition.RegistrationMode.FREE,
        birth_date_mode=Competition.BirthDateMode.DATE,
    )
    boys = RegistrationCategory.objects.create(competition=comp, name="Boys 2014-2015", bib_from=22, bib_to=99)
    team = Team.objects.create(name="Tuzy jol - Verkhovykh E.A, Nalyotov M.A, Mikhramova O.A, Bekova D.A")
    for last, first in (("Aitkulov", "Alkarim"), ("Almasuly", "Alizhan"), ("Bazarov", "Timofei")):
        CompetitionRegistration.objects.create(
            competition=comp,
            category=boys,
            first_name=first,
            last_name=last,
            gender="M",
            birth_date=datetime.date(2015, 2, 8),
            team=team,
            city="Almaty",
            registered_by=organizer,
        )
    page.set_viewport_size({"width": width, "height": 900})
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/ru/competitions/{comp.pk}/participants/")
    expect(page.locator(".participant-list-table")).to_be_visible()
    assert page.evaluate(_NUMBERS_ON_TWO_LINES) == []


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width, least", [(360, 44), (1280, 24)])
def test_an_entry_s_buttons_answer_a_tap_and_a_refusal_s_reason_is_seen_as_it_is_typed(
    page: Page, live_server, organizer, competition_with_approval, registration, width, least
):
    """A row's buttons answered across 22-26 px, and on a computer the reason was typed into a box 34 px wide, with no
    room for a letter (audit, 2026-12-24)."""
    page.set_viewport_size({"width": width, "height": 900})
    _goto_participants(page, live_server, organizer, competition_with_approval)
    page.locator("button[data-bs-target*='reject']").click()
    with override("ru"):
        reason = page.get_by_label(gettext("Reason (optional)"))
    expect(reason).to_be_visible()
    box = reason.bounding_box()
    assert box and box["width"] >= 180, box
    assert box["x"] + box["width"] <= width, box
    expect(page.locator(".reg-actions .collapsing")).to_have_count(0)
    buttons = page.locator(".reg-actions .btn").all()
    assert len(buttons) >= 5
    for button in buttons:
        button.scroll_into_view_if_needed()
        assert button.evaluate(_REACH)[1] >= least, button.inner_text()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [360, 1280])
def test_the_list_stays_at_the_entry_just_approved(
    page: Page, live_server, organizer, competition_with_approval, registration, width
):
    """It opened at its top after every one, and its organizer looked for the place again (audit, 2026-12-24)."""
    for number in range(30):
        registration.pk = None
        registration.first_name, registration.user = f"Rider {number}", None
        registration.save()
        if number == 20:
            chosen = registration.pk
    page.set_viewport_size({"width": width, "height": 800})
    _goto_participants(page, live_server, organizer, competition_with_approval)
    row = page.locator(f"#entry-{chosen}")
    row.locator("form[action*='/approve/'] button").click()
    expect(row.locator("form[action*='/approve/']")).to_have_count(0)
    page.wait_for_function("() => scrollY > 0")
    box = row.bounding_box()
    assert box and 200 < box["y"] < 500, box


@pytest.mark.django_db(transaction=True)
def test_an_entry_s_button_takes_a_finger_however_short_its_word(
    page: Page, live_server, organizer, competition_with_approval, registration
):
    """The English "Edit" was 42 px wide of a finger's 44 (audit, 2026-12-24)."""
    page.set_viewport_size({"width": 360, "height": 900})
    _goto_participants(page, live_server, organizer, competition_with_approval)
    button = page.locator(".reg-actions a.btn")
    button.evaluate("b => { b.textContent = 'i'; }")
    button.scroll_into_view_if_needed()
    assert min(button.evaluate(_REACH)) >= 44


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_a_card_s_caption_keeps_its_words_whole_on_a_phone(
    page: Page, live_server, organizer, competition_with_approval, registration, lang: str
):
    """The Kazakh one over a refusal, wider than the captions' column, lost its last letter to a line of its own."""
    page.set_viewport_size({"width": 360, "height": 900})
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/{lang}/competitions/{competition_with_approval.pk}/participants/")
    torn = page.evaluate(
        r"""async () => { await document.fonts.ready;
            return [...document.querySelectorAll('.participant-list-table td[data-label]')].flatMap(td => {
                const look = getComputedStyle(td, '::before'), word = document.createElement('span');
                if (look.content === 'none' || !td.offsetWidth) return [];
                word.style.cssText = `position: absolute; white-space: nowrap; font: ${look.font};`
                    + `letter-spacing: ${look.letterSpacing}; text-transform: ${look.textTransform}`;
                document.body.append(word);
                const wide = td.dataset.label.split(/\s+/).filter(w => {
                    word.textContent = w; return word.getBoundingClientRect().width > parseFloat(look.width) + .5; });
                word.remove(); return wide; }); }"""
    )
    assert torn == []
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
