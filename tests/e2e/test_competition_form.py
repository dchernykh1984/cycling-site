"""E2E tests for the competition submit/edit form JS behaviour."""

import datetime
import re

import pytest
from playwright.sync_api import Page, expect

from calendar_app.models import Competition
from registrations.models import RegistrationCategory
from tests.e2e.conftest import inject_session

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _goto_submit(page: Page, live_server, user):
    inject_session(page, live_server, user)
    page.goto(f"{live_server.url}/ru/calendar/submit/")


# ---------------------------------------------------------------------------
# the texts in three languages
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_the_form_opens_on_the_pages_language_and_comes_to_the_russian_title_left_empty(
    page: Page, live_server, organizer, lang
):
    """Opened on Russian everywhere, an English page's words went into the Russian fields (the maintainer, 2026-12-24).
    The Russian title is the one asked for: out of sight, the browser refused the form without a word."""
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/{lang}/calendar/submit/")
    titles = {code: page.locator(f"#id_title_{code}") for code in ("ru", "kk", "en")}
    for code, title in titles.items():
        expect(title).to_be_visible(visible=code == lang)
    expect(page.locator("#event-texts .nav-link.active")).to_have_text(lang.upper())
    if lang != "ru":
        titles[lang].fill("Race")
    page.locator("form:has(#event-texts) button[type=submit]").last.click()
    expect(titles["ru"]).to_be_focused()
    expect(titles["ru"]).to_be_visible()
    expect(page.locator("#event-texts .nav-link.active")).to_have_text("RU")


@pytest.mark.django_db(transaction=True)
def test_a_mistake_the_site_found_opens_its_language(page: Page, live_server, organizer):
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    page.locator("form:has(#event-texts)").evaluate("form => { form.noValidate = true; form.submit(); }")
    expect(page.locator("#tab-ru .text-danger")).to_be_visible()
    expect(page.locator("#id_title_en")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_another_field_left_empty_leaves_the_language_as_it_is(page: Page, live_server, organizer):
    _goto_submit(page, live_server, organizer)
    page.locator("#id_title_ru").fill("Race")
    page.locator("#event-texts .nav-link", has_text="EN").click()
    page.locator("form:has(#event-texts) button[type=submit]").last.click()
    expect(page.locator("#id_date_start")).to_be_focused()
    expect(page.locator("#id_title_en")).to_be_visible()


# ---------------------------------------------------------------------------
# registration section toggle
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_registration_section_hidden_by_default(page: Page, live_server, organizer):
    _goto_submit(page, live_server, organizer)
    expect(page.locator("#reg-collapse")).not_to_have_class(re.compile(r"\bshow\b"))


@pytest.mark.django_db(transaction=True)
def test_registration_section_expands_on_check(page: Page, live_server, organizer):
    _goto_submit(page, live_server, organizer)
    page.locator("#reg_enabled").check()
    expect(page.locator("#reg-collapse")).to_have_class(re.compile(r"\bshow\b"))


# ---------------------------------------------------------------------------
# url_registration field visibility
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_url_registration_visible_by_default(page: Page, live_server, organizer):
    _goto_submit(page, live_server, organizer)
    expect(page.locator("#id_url_registration")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_url_registration_hidden_when_registration_enabled(page: Page, live_server, organizer):
    _goto_submit(page, live_server, organizer)
    page.locator("#reg_enabled").check()
    expect(page.locator("#id_url_registration").locator("..")).to_have_css("display", "none")


@pytest.mark.django_db(transaction=True)
def test_url_registration_reappears_when_registration_disabled(page: Page, live_server, organizer):
    _goto_submit(page, live_server, organizer)
    page.locator("#id_url_registration").fill("https://example.com/signup")
    page.locator("#reg_enabled").check()
    page.locator("#reg_enabled").uncheck()
    expect(page.locator("#id_url_registration")).to_be_visible()
    expect(page.locator("#id_url_registration")).to_have_value("https://example.com/signup")  # it was wiped


@pytest.mark.django_db(transaction=True)
def test_the_link_stands_right_over_the_box_and_one_mistyped_under_it_comes_back_into_sight(
    page: Page, live_server, organizer
):
    _goto_submit(page, live_server, organizer)
    order = "() => !!document.querySelector('#registration-link + .card #reg_enabled')"
    assert page.evaluate(order), "the link and the box do not stand together"
    page.locator("#id_title_ru").fill("Race")
    page.locator("#id_date_start").fill("2030-05-04")
    page.locator("#id_url_registration").fill("not a link")
    page.locator("#reg_enabled").check()
    save = page.locator("#reg-collapse").locator("xpath=ancestor::form").locator("button[type=submit]")
    save.click()  # the browser would refuse a field nobody sees, and say nothing
    expect(page.locator("#registration-link .text-danger")).to_be_visible()
    expect(page.locator("#id_url_registration")).to_have_value("not a link")


# ---------------------------------------------------------------------------
# allow multiple registrations visibility
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_allow_multiple_hidden_in_self_only_mode(page: Page, live_server, organizer):
    _goto_submit(page, live_server, organizer)
    page.locator("#reg_enabled").check()
    # Default mode is self_only - allow_multi_wrap must be hidden
    expect(page.locator("#allow_multi_wrap")).to_have_css("display", "none")


@pytest.mark.django_db(transaction=True)
def test_allow_multiple_visible_in_free_mode(page: Page, live_server, organizer):
    _goto_submit(page, live_server, organizer)
    page.locator("#reg_enabled").check()
    page.locator("#mode_free").check()
    expect(page.locator("#allow_multi_wrap")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_allow_multiple_hides_again_when_switching_back_to_self_only(page: Page, live_server, organizer):
    _goto_submit(page, live_server, organizer)
    page.locator("#reg_enabled").check()
    page.locator("#mode_free").check()
    page.locator("#mode_self").check()
    expect(page.locator("#allow_multi_wrap")).to_have_css("display", "none")
    # Checkbox should be unchecked
    expect(page.locator("#allow_multi")).not_to_be_checked()


# ---------------------------------------------------------------------------
# display settings gated on require_approval / require_payment
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_display_settings_hidden_without_approval_and_payment(page: Page, live_server, organizer):
    _goto_submit(page, live_server, organizer)
    page.locator("#reg_enabled").check()
    # Both checkboxes unchecked by default - section invisible
    expect(page.locator("#req_approval")).not_to_be_checked()
    expect(page.locator("#req_payment")).not_to_be_checked()
    expect(page.locator("#display-settings-section")).to_have_css("display", "none")


@pytest.mark.django_db(transaction=True)
def test_display_settings_visible_when_approval_enabled(page: Page, live_server, organizer):
    _goto_submit(page, live_server, organizer)
    page.locator("#reg_enabled").check()
    page.locator("#req_approval").check()
    expect(page.locator("#display-settings-section")).to_be_visible()
    expect(page.locator("#show_unappr_wrap")).to_be_visible()
    expect(page.locator("#show_appr_col_wrap")).to_be_visible()
    expect(page.locator("#show_unpaid_wrap")).to_have_css("display", "none")
    expect(page.locator("#show_paid_col_wrap")).to_have_css("display", "none")


@pytest.mark.django_db(transaction=True)
def test_display_settings_visible_when_payment_enabled(page: Page, live_server, organizer):
    _goto_submit(page, live_server, organizer)
    page.locator("#reg_enabled").check()
    page.locator("#req_payment").check()
    expect(page.locator("#display-settings-section")).to_be_visible()
    expect(page.locator("#show_unpaid_wrap")).to_be_visible()
    expect(page.locator("#show_paid_col_wrap")).to_be_visible()
    expect(page.locator("#show_unappr_wrap")).to_have_css("display", "none")
    expect(page.locator("#show_appr_col_wrap")).to_have_css("display", "none")


@pytest.mark.django_db(transaction=True)
def test_display_checkboxes_unchecked_when_parent_disabled(page: Page, live_server, organizer):
    """Checkboxes that were checked must be cleared when their parent is unchecked."""
    _goto_submit(page, live_server, organizer)
    page.locator("#reg_enabled").check()
    page.locator("#req_approval").check()
    page.locator("#show_unappr").check()
    page.locator("#show_appr_col").check()
    # Now disable require_approval.
    # Scroll to center first: default scrollIntoView puts the element at the top of the
    # viewport, where the sticky navbar intercepts the click on narrow mobile screens.
    page.locator("#req_approval").evaluate("el => el.scrollIntoView({block: 'center', behavior: 'instant'})")
    page.locator("#req_approval").uncheck()
    expect(page.locator("#show_unappr")).not_to_be_checked()
    expect(page.locator("#show_appr_col")).not_to_be_checked()


# ---------------------------------------------------------------------------
# category rows layout (two-line rendering)
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_category_row_has_two_lines(page: Page, live_server, organizer):
    _goto_submit(page, live_server, organizer)
    page.locator("#reg_enabled").check()
    # First row contains name input
    first_row = page.locator("#categories-container .card").first
    expect(first_row.locator(".row").first.locator("input[type=text]").first).to_be_visible()
    # Second row contains Laps input
    expect(first_row.locator(".row").nth(1).locator("input[type=number]").first).to_be_visible()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("lang", "everyone"),
    [
        ("ru", "\u0414\u043b\u044f \u0432\u0441\u0435\u0445"),
        ("kk", "\u0411\u0430\u0440\u043b\u044b\u0493\u044b\u043d\u0430"),
        ("en", "Everyone"),
    ],
)
def test_registration_switched_on_begins_with_a_category_for_everyone(
    page: Page, live_server, organizer, lang, everyone
):
    """An event without a category takes no entries (the maintainer, 2026-12-24): one that takes anybody stands there
    from the start, gone with one press for whoever makes their own; with registration off the event has none."""
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/{lang}/calendar/submit/")
    names, rows = page.locator("#categories-container input[type=text]"), page.locator("#categories_json_input")
    expect(rows).to_have_value("[]")
    page.locator("#reg_enabled").check()
    expect(names).to_have_count(1)
    expect(names).to_have_value(everyone)
    page.locator("#categories-container .btn-outline-danger").click()
    expect(names).to_have_count(0)
    page.locator("#add-category-btn").click()
    names.fill("Elite")
    page.locator("#reg_enabled").uncheck()
    page.locator("#reg_enabled").check()  # with one of their own nothing is added
    expect(names).to_have_count(1)
    expect(names).to_have_value("Elite")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_every_field_of_the_documents_and_the_registration_has_a_name(page: Page, live_server, organizer, lang):
    """A caption over the box, which a screen reader says too: a placeholder goes as the box is filled, and a file's
    button said nothing of which document it takes."""
    words = re.compile(r"[^\s\u00d7]")  # more than the "x" of a button
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/{lang}/calendar/submit/")
    for document in ("announcement", "route", "regulations", "results"):
        link, file = page.locator(f"[name=url_{document}]"), page.locator(f"[name=file_{document}]")
        named = page.locator(f"label[for={link.get_attribute('id')}]").inner_text()
        expect(link).to_have_accessible_name(named)
        expect(file).to_have_accessible_name(re.compile(f"^{re.escape(named)} .+"))
    page.locator("#reg_enabled").check()
    page.locator("[name=relay_enabled]").check()
    for setting in ("registration_deadline", "max_participants", "relay_max_members"):
        expect(page.locator(f"[name={setting}]")).to_have_accessible_name(words)
    for birth in ("bdm_year", "bdm_date"):
        page.locator(f"#{birth}").check()
        fields = page.locator("#categories-container").locator("input, button")
        assert fields.count() == 10  # the name, men, women, two bounds, the "x", laps, two bibs, the limit
        for k in range(fields.count()):
            expect(fields.nth(k)).to_have_accessible_name(words)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("lang", "men", "women"),
    [("ru", "\u041c", "\u0416"), ("kk", "\u0415", "\u04d8"), ("en", "M", "F")],
)
def test_a_categorys_gender_boxes_are_lettered_in_the_pages_language_and_answer_a_tap_on_the_letter(
    page: Page, live_server, organizer, lang, men, women
):
    """The letters a form in that language writes for men and women -- in Kazakh as an identity card does
    -- with the whole word for a screen reader, each tied to its box."""
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/{lang}/calendar/submit/")
    page.locator("#reg_enabled").check()
    row = page.locator("#categories-container .card").first
    letters = row.locator(".form-check-label").evaluate_all("els => els.map(el => el.firstChild.textContent.trim())")
    assert letters == [men, women]
    women_box = row.locator("input[type=checkbox]").nth(1)
    expect(women_box).to_be_checked()
    row.locator(".form-check-label").nth(1).click()
    expect(women_box).not_to_be_checked()
    assert row.locator(".form-check-label .visually-hidden").count() == 2


@pytest.mark.django_db(transaction=True)
def test_a_category_name_is_shown_as_text_in_the_editor(page: Page, live_server, organizer):
    name = '"><img src=x onerror="window.__xss=1">'
    comp = Competition.objects.create(
        title_ru="Category Editor Race",
        date_start=datetime.date.today() + datetime.timedelta(days=30),
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
        registration_enabled=True,
        registration_mode=Competition.RegistrationMode.FREE,
    )
    RegistrationCategory.objects.create(competition=comp, name=name, male=True, female=True)
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/{comp.pk}/edit/")
    name_input = page.locator("#categories-container .card input[type=text]").first
    expect(name_input).to_have_value(name)
    assert page.evaluate("window.__xss") is None
    assert page.locator("#categories-container img").count() == 0
