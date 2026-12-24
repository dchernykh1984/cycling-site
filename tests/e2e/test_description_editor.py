"""E2E tests for the rich-text competition description editor (Quill).

These run a real browser, so they catch rendering bugs that string-level Django
template tests cannot -- e.g. a leaking template comment that injected a phantom
``.quill-editor`` box which Quill then initialised over the stylesheet ``<link>``,
leaving every toolbar unstyled (giant SVG icons). The HTML still *contained* the
right strings, so ``assertContains`` stayed green; only a browser reveals it.
"""

import pytest
from django.utils import translation
from django.utils.translation import pgettext
from playwright.sync_api import Page, expect

from calendar_app.models import Competition
from tests.e2e.conftest import UPCOMING, inject_session, switch_locale


def _header_label_text(page: Page) -> str:
    # ::before carries the (localized) heading-picker label; quoted by getComputedStyle.
    return page.locator(".ql-picker.ql-header .ql-picker-label").first.evaluate(
        "el => getComputedStyle(el, '::before').content"
    )


# Reading ``cssRules`` only succeeds for a same-origin stylesheet that actually
# loaded and parsed; if the snow ``<link>`` was removed/never applied this is null.
_SNOW_LOADED = """() => {
  const s = [...document.styleSheets].find(x => x.href && x.href.includes('quill.snow'));
  try { return s ? s.cssRules.length : 0; } catch (e) { return -1; }
}"""


_TOP = "el => el.getBoundingClientRect().top + scrollY"

# Every icon of the toolbars: its words under the pointer and to a screen reader. The headings' list shows its own.
_ICONS = """() => [...document.querySelectorAll('.ql-toolbar')].map(bar => [...bar.querySelectorAll(
    'button, .ql-color .ql-picker-label, .ql-background .ql-picker-label, .ql-align .ql-picker-label, '
    + '.ql-align .ql-picker-item')].map(el => [el.title, el.getAttribute('aria-label')]))"""


def _assert_editor_healthy(page: Page) -> None:
    # Exactly three editors (ru/kk/en) -- a fourth means a phantom box leaked in.
    expect(page.locator(".ql-toolbar")).to_have_count(3)
    expect(page.locator(".ql-container")).to_have_count(3)
    # The snow stylesheet must be loaded and applied.
    assert page.evaluate(_SNOW_LOADED) > 0, "quill.snow.css is not loaded/applied"
    # With the theme applied, the toolbar is a thin bar and icons are small; an
    # unstyled toolbar blows the SVG icons up to hundreds of px.
    box = page.evaluate(
        """() => {
          const tb = document.querySelector('.ql-toolbar');
          const svg = document.querySelector('.ql-toolbar svg');
          return {
            toolbarH: tb ? tb.getBoundingClientRect().height : null,
            svgW: svg ? svg.getBoundingClientRect().width : null,
          };
        }"""
    )
    assert box["toolbarH"] is not None and box["toolbarH"] < 120, box
    assert box["svgW"] is not None and box["svgW"] < 40, box
    # The shared partial must give the editable area a real min-height; regression guard against a
    # `.quill-editor .ql-container` descendant rule that never matched (collapsing the field to 0).
    min_h = page.evaluate(
        "() => parseInt(getComputedStyle(document.querySelector('.quill-editor .ql-editor')).minHeight) || 0"
    )
    assert min_h >= 100, f"editor min-height not applied: {min_h}"


@pytest.mark.django_db(transaction=True)
def test_submit_editor_renders_with_snow_theme(page: Page, live_server, organizer):
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/ru/calendar/submit/")
    _assert_editor_healthy(page)


@pytest.mark.django_db(transaction=True)
def test_a_screen_reader_is_told_what_the_editor_takes(page: Page, live_server, organizer):
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    expect(page.get_by_role("textbox", name="Description")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_submit_editor_is_typeable_and_fills_hidden_field(page: Page, live_server, organizer):
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/ru/calendar/submit/")
    editor = page.locator("#quill-desc-ru .ql-editor")
    # `fill` drives the real input-event pipeline (focus + a single insertText) so it still proves
    # the editor accepts user input, but without the per-key `type()` races that flake on mobile
    # webkit (dropped keys / slow runs).
    editor.fill("Hello editor")
    expect(editor).to_contain_text("Hello editor")
    # The submit handler copies the editor HTML into the hidden field; simulate it on
    # the competition form (the page also has navbar language-switcher forms).
    page.evaluate("() => document.getElementById('id_description_ru').form.dispatchEvent(new Event('submit'))")
    value = page.input_value("#id_description_ru")
    assert "Hello editor" in value


@pytest.mark.django_db(transaction=True)
def test_submit_round_trips_all_three_locales(page: Page, live_server, organizer):
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/ru/calendar/submit/")
    page.fill("#id_title_ru", "Trilingual Race")
    page.fill("#id_date_start", f"{UPCOMING:%Y-%m-%d}")
    # Wait until all three editors are initialised before scripting them (on slow mobile webkit the
    # hidden-tab editors finish a beat later, and scripting a not-yet-existent .ql-editor silently
    # skipped the submit).
    expect(page.locator(".ql-editor")).to_have_count(3)
    # Set all three locale editors via the DOM and submit in one synchronous step: deterministic
    # across engines (per-key typing flakes on mobile webkit, and a separate submit call races the
    # Quill MutationObserver). All three editors are eagerly initialised, so no tab switching is
    # needed; the required title field stays in the visible RU tab.
    page.evaluate(
        """() => {
          document.querySelector('#quill-desc-ru .ql-editor').innerHTML = '<p>Russian body</p>';
          document.querySelector('#quill-desc-kk .ql-editor').innerHTML = '<p>Kazakh body</p>';
          document.querySelector('#quill-desc-en .ql-editor').innerHTML = '<p>English body</p>';
          document.getElementById('id_title_ru').form.requestSubmit();
        }"""
    )
    # Wait for the post-save redirect (networkidle can settle before the POST round-trips on CI).
    page.wait_for_url(lambda url: "/ru/calendar/submit/" not in url)

    comp = Competition.objects.get(title_ru="Trilingual Race")
    assert "Russian body" in comp.description_ru
    assert "Kazakh body" in comp.description_kk
    assert "English body" in comp.description_en


@pytest.mark.django_db(transaction=True)
def test_submit_strips_script_from_editor_html(page: Page, live_server, organizer):
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/ru/calendar/submit/")
    page.fill("#id_title_ru", "XSS Race")
    page.fill("#id_date_start", f"{UPCOMING:%Y-%m-%d}")
    expect(page.locator(".ql-editor")).to_have_count(3)
    # Put markup containing a script into the editor's live DOM (as a malicious paste could) and
    # submit in one synchronous step: the submit handler copies quill.root.innerHTML into the
    # hidden field before Quill's async MutationObserver can revert it (a separate click races it
    # and flakes on mobile webkit), and the server must strip the script on save.
    page.evaluate(
        """() => {
          document.querySelector('#quill-desc-ru .ql-editor').innerHTML =
            '<p>safe text</p><script>window.__x=1<\\/script>';
          document.getElementById('id_title_ru').form.requestSubmit();
        }"""
    )
    # Wait for the post-save redirect (networkidle can settle before the POST round-trips on CI).
    page.wait_for_url(lambda url: "/ru/calendar/submit/" not in url)

    comp = Competition.objects.get(title_ru="XSS Race")
    assert "safe text" in comp.description_ru
    assert "<script" not in comp.description_ru.lower()


@pytest.mark.django_db(transaction=True)
def test_heading_picker_labels_are_localized(page: Page, live_server, organizer):
    # Asserted structurally (no Cyrillic literals in .py): en keeps Quill's upstream
    # "Normal"; ru and kk are each localized to a distinct non-English label.
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/ru/calendar/submit/")
    ru = _header_label_text(page)  # default UI locale is ru (autouse cookie fixture)
    switch_locale(page, "en")
    en = _header_label_text(page)
    switch_locale(page, "kk")
    kk = _header_label_text(page)
    assert "Normal" in en
    assert "Normal" not in ru and "Normal" not in kk
    assert ru != kk


@pytest.mark.django_db(transaction=True)
def test_every_icon_of_the_toolbar_says_what_it_does(page: Page, live_server, organizer):
    inject_session(page, live_server, organizer)
    for locale in ("ru", "kk", "en"):
        page.goto(f"{live_server.url}/{locale}/calendar/submit/")
        with translation.override(locale):
            bold = pgettext("text editor", "Bold")
        for icons in page.evaluate(_ICONS):
            assert all(title and title == spoken for title, spoken in icons), icons
            names = [title for title, _spoken in icons]
            assert bold in names and len(set(names)) == len(names) == 22, names


@pytest.mark.django_db(transaction=True)
def test_every_heading_picker_item_has_a_label_of_its_own(page: Page, live_server, organizer):
    inject_session(page, live_server, organizer)
    for locale in ("ru", "kk", "en"):
        page.goto(f"{live_server.url}/{locale}/calendar/submit/")
        labels = (
            page.locator(".ql-picker.ql-header")
            .first.locator(".ql-picker-item")
            .evaluate_all("items => items.map(el => getComputedStyle(el, '::before').content)")
        )
        assert len(labels) == 4, (locale, labels)
        assert len(set(labels)) == 4, (locale, labels)


@pytest.mark.django_db(transaction=True)
def test_edit_editor_prefills_existing_description(page: Page, live_server, organizer):
    comp = Competition.objects.create(
        title_ru="Editor Prefill Race",
        date_start=UPCOMING,
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
        description_ru="<p>Existing <strong>rich</strong> description</p>",
    )
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/ru/calendar/{comp.pk}/edit/")
    _assert_editor_healthy(page)
    expect(page.locator("#quill-desc-ru .ql-editor")).to_contain_text("Existing rich description")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [360, 1280])
def test_the_form_stays_where_it_is_as_the_editors_come(page: Page, live_server, organizer, width):
    # the editor's script is a file of its own: until it came, its box was a line high, and the whole form under it went
    # down 300 px as it opened (audit, 2026-12-24)
    page.set_viewport_size({"width": width, "height": 800})
    held = []
    page.route("**/quill.min*.js", lambda route: held.append(route))
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/ru/calendar/submit/?new=1", wait_until="commit")
    below = page.locator("#id_preview_text_ru")
    below.wait_for(state="visible")
    # the page drawn in its styles, its editor's script not come yet
    page.wait_for_function("getComputedStyle(document.querySelector('form .nav-tabs')).display === 'flex'", polling=50)
    expect(page.locator(".ql-editor")).to_have_count(0)
    before = below.evaluate(_TOP)
    assert held
    held[0].continue_()
    page.locator("#tab-ru .ql-editor").wait_for(state="visible")
    assert abs(below.evaluate(_TOP) - before) <= 8
