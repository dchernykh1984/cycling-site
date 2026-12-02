"""A file dragged onto its field instead of picked by its button, on a computer: the event form's documents
and the event assistant's chat. A phone, with nothing to drag, is not told it may."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.conftest import inject_session
from tests.e2e.contrast import drawn, ratio
from tests.e2e.test_event_assistant import _model

# Lets go of a file named ``name`` over the zone -- ``selector``, or its block ``within`` it sits in -- as
# a mouse would; the result is whether the zone was marked while the file was over it, and only then.
DROP = """([selector, within, name, type]) => {
  const field = document.querySelector(selector), zone = within ? field.closest(within) : field;
  const carried = new DataTransfer();
  carried.items.add(new File(['%PDF-1.4'], name, { type }));
  const fire = kind => zone.dispatchEvent(
    new DragEvent(kind, { dataTransfer: carried, bubbles: true, cancelable: true }));
  fire('dragenter');
  const marked = zone.classList.contains('file-drop-over');
  fire('dragover');
  fire('drop');
  return marked && !zone.classList.contains('file-drop-over');
}"""


@pytest.fixture
def chat_on(settings):
    settings.ASSISTANT_LLM_API_KEY = "sk-test"


def _desktop(page: Page) -> bool:
    return page.evaluate("matchMedia('(hover: hover) and (pointer: fine)').matches")


@pytest.mark.django_db(transaction=True)
def test_a_file_dropped_on_a_documents_field_is_its_file(page: Page, live_server, organizer):
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    hint = page.get_by_text("A file can also be dragged onto its field.")
    if not _desktop(page):
        expect(hint).to_be_hidden()
        pytest.skip("a phone has nothing to drag")
    expect(hint).to_be_visible()
    zone = "#id_file_regulations"
    assert page.evaluate(DROP, [zone, ".mb-3", "rules.pdf", "application/pdf"])
    assert page.eval_on_selector(zone, "i => i.files.length ? i.files[0].name : ''") == "rules.pdf"
    assert page.eval_on_selector("#id_file_route", "i => i.files.length") == 0


@pytest.mark.django_db(transaction=True)
def test_a_file_dropped_on_the_assistant_goes_where_the_attach_button_would_put_it(
    page: Page,
    live_server,
    admin_user,
    chat_on,
    monkeypatch,
):
    _model(monkeypatch, {"reply": "Got the regulations.", "set": {}})
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    if not _desktop(page):
        pytest.skip("a phone has nothing to drag")
    page.click("#assistant-toggle")
    expect(page.locator("#assistant-drop-hint")).to_be_visible()
    assert page.evaluate(DROP, ["#assistant-panel", None, "rules.docx", "application/octet-stream"])
    expect(page.locator("#assistant-log")).to_contain_text("Attached to the form as the regulations: rules.docx")
    assert page.eval_on_selector("#id_file_regulations", "i => i.files.length ? i.files[0].name : ''") == "rules.docx"


# Lets go of a file over the page outside every zone, and over a file input outside every zone: the
# result is whether each drop was let through to the browser (not cancelled).
OUTSIDE = """() => {
  const carried = new DataTransfer();
  carried.items.add(new File(['x'], 'stray.pdf', { type: 'application/pdf' }));
  const lone = document.createElement('input');
  lone.type = 'file';
  document.body.append(lone);
  const drop = target => target.dispatchEvent(
    new DragEvent('drop', { dataTransfer: carried, bubbles: true, cancelable: true }));
  return [drop(document.querySelector('h1')), drop(lone)];
}"""


@pytest.mark.django_db(transaction=True)
def test_a_file_let_go_past_the_fields_does_not_replace_the_page_and_a_lone_input_still_takes_one(
    page: Page, live_server, organizer
):
    """Dropped on the page, a file would open in its place and lose what was typed; a file input of its
    own, outside every zone, keeps the browser's own way of taking a dropped file."""
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    if not _desktop(page):
        pytest.skip("a phone has nothing to drag")
    on_page, on_input = page.evaluate(OUTSIDE)
    assert on_page is False  # cancelled: nothing opens in place of the form
    assert on_input is True  # let through: the input's own drop stands


@pytest.mark.django_db(transaction=True)
def test_the_mark_of_a_field_a_file_is_over_can_be_seen_in_this_skin(page: Page, live_server, organizer):
    """The dashed frame is all that says a file let go here is taken: 3:1 against the page, in every skin."""
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    if not _desktop(page):
        pytest.skip("a phone has nothing to drag")
    zone = page.locator("#id_file_regulations").locator("xpath=ancestor::div[contains(@class, 'mb-3')][1]")
    zone.evaluate("el => el.classList.add('file-drop-over')")
    frame = drawn(zone, "colour:" + zone.evaluate("el => getComputedStyle(el).outlineColor"))
    assert ratio(frame, drawn(zone, "fill-beneath")) >= 3


@pytest.mark.django_db(transaction=True)
def test_on_a_phone_the_documents_heading_stands_above_its_first_field_as_the_fields_stand_apart(
    page: Page, live_server, organizer
):
    """The hint is for a computer: hidden on a phone, it leaves the heading where it stood before it came."""
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    if _desktop(page):
        pytest.skip("a computer shows the hint under the heading")
    gap, spacing = page.evaluate(
        """() => {
      const heading = [...document.querySelectorAll('h2')].find(h => h.textContent.trim() === 'Documents');
      const first = document.getElementById('id_url_announcement').closest('.mb-3');
      return [first.getBoundingClientRect().top - heading.getBoundingClientRect().bottom,
              parseFloat(getComputedStyle(first).marginBottom)];
    }"""
    )
    assert gap == pytest.approx(spacing, abs=0.5)


@pytest.mark.django_db(transaction=True)
def test_a_file_dropped_while_the_assistant_answers_is_left_out_and_the_chat_asks_to_wait(
    page: Page, live_server, admin_user, chat_on, monkeypatch
):
    """The attach button waits for the reply; a file let go on the chat meanwhile is not lost without a word."""
    _model(monkeypatch, {"reply": "Noted.", "set": {}})
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    if not _desktop(page):
        pytest.skip("a phone has nothing to drag")
    held: list = []
    page.route("**/messages", lambda route: held.append(route))  # the reply is kept from coming till the end
    page.click("#assistant-toggle")
    page.fill("#assistant-text", "A race on Saturday")
    page.click("#assistant-send")
    expect(page.locator("#assistant-attach")).to_be_disabled()
    assert page.evaluate(DROP, ["#assistant-panel", None, "rules.pdf", "application/pdf"])
    expect(page.locator("#assistant-log")).to_contain_text("Wait for the assistant's reply, then attach the file.")
    assert page.eval_on_selector("#id_file_regulations", "i => i.files.length") == 0


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_the_chats_hint_to_drag_takes_one_line_and_leaves_every_button_whole(
    page: Page, live_server, admin_user, chat_on, lang
):
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/{lang}/calendar/submit/")
    if not _desktop(page):
        pytest.skip("a phone has nothing to drag")
    page.click("#assistant-toggle")
    lines, whole = page.evaluate(
        """() => {
      const hint = document.getElementById('assistant-drop-hint'), panel = document.getElementById('assistant-panel');
      const edge = panel.getBoundingClientRect();
      const inside = b => {
        const box = b.getBoundingClientRect();
        return box.left >= edge.left - 0.5 && box.right <= edge.right + 0.5;
      };
      return [Math.round(hint.getBoundingClientRect().height / parseFloat(getComputedStyle(hint).lineHeight)),
              [...panel.querySelectorAll('button')].every(inside)];
    }"""
    )
    assert lines == 1
    assert whole


@pytest.mark.django_db(transaction=True)
def test_a_file_dropped_on_a_material_s_row_is_its_file_in_a_row_added_in_the_page_too(
    page: Page, live_server, organizer, kz_competition
):
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/{kz_competition.pk}/edit/")
    if not _desktop(page):
        pytest.skip("a phone has nothing to drag")
    page.locator("#add-material-btn").click()
    for index, name in ((0, "photos.pdf"), (1, "results.pdf")):
        zone = f"#id_materials-{index}-file"
        assert page.evaluate(DROP, [zone, ".material-row", name, "application/pdf"])
        assert page.eval_on_selector(zone, "i => i.files.length ? i.files[0].name : ''") == name


@pytest.mark.django_db(transaction=True)
def test_a_save_whose_files_are_too_large_together_is_stopped_before_it_is_sent(
    page: Page, live_server, organizer, settings
):
    # Cloudflare in front of the site refuses a request over 100 MB with a bare page that loses the form; the
    # form says why before sending (EVENT_FILE_MAX_MB, the maintainer, 2026-12-02)
    from calendar_app.models import Competition

    settings.EVENT_FILE_MAX_MB = 1
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    part = b"%PDF-1.4 " + b"0" * 600_000
    page.set_input_files("#id_file_announcement", {"name": "a.pdf", "mimeType": "application/pdf", "buffer": part})
    page.set_input_files("#id_file_regulations", {"name": "b.pdf", "mimeType": "application/pdf", "buffer": part})
    note = page.locator("#files-together")
    expect(note).to_be_hidden()
    # the browser's own check of the required fields comes first and would stop the save before it; off here
    page.eval_on_selector("form:has(#id_file_announcement)", "form => { form.noValidate = true; }")
    page.locator("form:has(#id_file_announcement) button[type=submit]").click()
    expect(note).to_be_visible()
    expect(note).to_contain_text("The files of one save may take at most 1 MB together.")
    assert page.url.endswith("/en/calendar/submit/")
    assert not Competition.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_one_file_too_large_is_said_to_be_too_large_not_to_be_saved_in_a_few_goes(
    page: Page, live_server, organizer, settings
):
    settings.EVENT_FILE_MAX_MB = 1
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    big = b"%PDF-1.4 " + b"0" * (1024 * 1024)
    page.set_input_files("#id_file_regulations", {"name": "rules.pdf", "mimeType": "application/pdf", "buffer": big})
    page.eval_on_selector("form:has(#id_file_announcement)", "form => { form.noValidate = true; }")
    page.locator("form:has(#id_file_announcement) button[type=submit]").click()
    expect(page.locator("#files-together")).to_have_text("File size must not exceed 1 MB.")
