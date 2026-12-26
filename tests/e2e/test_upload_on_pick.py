"""A file goes the moment it is picked on an event's form (calendar_app/_upload_on_pick.html; the maintainer,
2026-12-02): its progress shows under its field, the save names the upload, a save waits for a file on its way, and a
form sent back with a mistake keeps what was uploaded."""

import contextlib
import datetime

import pytest
from playwright.sync_api import Error, FilePayload, Page, expect

from accounts.models import User
from calendar_app.models import Competition, PendingUpload
from tests.e2e.conftest import inject_session

UPLOADS = "**/api/v1/uploads/"
#: the name of the file a field holds: still in it, or uploaded as it was picked -- whichever, without a race
HELD = """input => input.files.length ? input.files[0].name
  : (document.querySelector(`input[name="${input.name}__upload"]`) || { dataset: {} }).dataset.name || ''"""


def _pdf(name: str = "rules.pdf", size: int = 200_000) -> FilePayload:
    return {"name": name, "mimeType": "application/pdf", "buffer": b"%PDF-1.4 " + b"0" * size}


@pytest.fixture
def event(settings, tmp_path, db):
    settings.MEDIA_ROOT = str(tmp_path)
    author = User.objects.create_user(
        username="picker", email="picker@test.local", password="testpass123!", role=User.Role.ORGANIZER
    )
    return Competition.objects.create(title_ru="Race", date_start=datetime.date(2026, 12, 20), submitted_by=author)


def _open(page: Page, live_server, comp) -> None:
    inject_session(page, live_server, comp.submitted_by)
    page.goto(f"{live_server.url}/en/calendar/{comp.pk}/edit/")
    page.eval_on_selector("form:has(#id_file_announcement)", "form => { form.noValidate = true; }")


def _save(page: Page) -> None:
    page.locator("form:has(#id_file_announcement) button[type=submit]").click()


def upload_line(page: Page, field: str):
    """What the page says under a field of the file picked for it: its progress, its upload, or why it went not."""
    return page.locator(f"input[name='{field}__upload'] + .upload-line")


def uploads_sent(page: Page) -> list:
    """The uploads the page sends from now on."""
    sent: list = []
    page.on("request", lambda request: sent.append(request) if "/api/v1/uploads/" in request.url else None)
    return sent


@pytest.mark.django_db(transaction=True)
def test_a_picked_file_uploads_at_once_and_the_save_takes_it(page: Page, live_server, event):
    _open(page, live_server, event)
    page.set_input_files("#id_file_regulations", _pdf())
    expect(upload_line(page, "file_regulations")).to_contain_text("Uploaded: rules.pdf")
    assert page.eval_on_selector("#id_file_regulations", "input => input.files.length") == 0  # not sent again
    _save(page)
    page.wait_for_url(f"{live_server.url}/en/calendar/{event.pk}/")
    event.refresh_from_db()
    assert event.file_regulations.name.startswith("competitions/regulations/")
    assert not PendingUpload.objects.exists()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk"])  # Chrome wrote the Kazakh one with a point
def test_the_size_of_an_upload_is_written_as_the_page_s_language_writes_it(page: Page, live_server, event, lang: str):
    inject_session(page, live_server, event.submitted_by)
    page.goto(f"{live_server.url}/{lang}/calendar/{event.pk}/edit/")
    page.set_input_files("#id_file_regulations", _pdf())
    expect(upload_line(page, "file_regulations")).to_contain_text("rules.pdf, 0,2")
    # a small one is not "0,0 MB" (audit, 2026-12-24); 11 271 bytes
    page.set_input_files("#id_file_announcement", _pdf("small.pdf", 11_262))
    expect(upload_line(page, "file_announcement")).to_contain_text("small.pdf, 11,0")


@pytest.mark.django_db(transaction=True)
def test_a_save_waits_for_a_file_on_its_way(page: Page, live_server, event):
    held = []
    page.route(UPLOADS, lambda route: held.append(route))
    _open(page, live_server, event)
    page.set_input_files("#id_file_regulations", _pdf())
    line = upload_line(page, "file_regulations")
    expect(line).to_contain_text("Uploading: rules.pdf")
    expect(line).to_have_attribute("aria-live", "polite")
    expect(line).to_have_attribute("aria-busy", "true")  # a screen reader is told how it went, not each step
    _save(page)
    expect(page.locator("#uploads-busy")).to_have_text("Wait until the files finish uploading, then save.")
    assert page.url.endswith(f"/en/calendar/{event.pk}/edit/")
    for _ in range(100):  # the held request reaches the route while Playwright waits
        if held:
            break
        page.wait_for_timeout(50)
    assert held, "the upload never reached the route that holds it"
    held[0].continue_()
    expect(line).to_contain_text("Uploaded: rules.pdf")
    expect(line).not_to_have_attribute("aria-busy", "true")
    expect(page.locator("#uploads-busy")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_a_file_picked_while_another_is_on_its_way_takes_its_place(page: Page, live_server, event):
    # the first file is held on its way; the second, picked meanwhile, is the field's whatever ends last
    held = []

    def hold_the_first(route):
        if b'filename="first.pdf"' in (route.request.post_data_buffer or b""):
            held.append(route)
        else:
            route.continue_()

    page.route(UPLOADS, hold_the_first)
    _open(page, live_server, event)
    page.set_input_files("#id_file_regulations", _pdf("first.pdf"))
    expect(upload_line(page, "file_regulations")).to_contain_text("Uploading: first.pdf")
    page.set_input_files("#id_file_regulations", _pdf("second.pdf"))
    expect(upload_line(page, "file_regulations")).to_contain_text("Uploaded: second.pdf")
    for route in held:
        with contextlib.suppress(Error):  # the page gave the request up, as it should
            route.continue_()
    page.wait_for_timeout(500)
    expect(upload_line(page, "file_regulations")).to_contain_text("Uploaded: second.pdf")
    assert page.eval_on_selector("#id_file_regulations", HELD) == "second.pdf"


@pytest.mark.django_db(transaction=True)
def test_an_upload_taken_back_leaves_the_site(page: Page, live_server, event):
    _open(page, live_server, event)
    page.set_input_files("#id_file_regulations", _pdf())
    line = upload_line(page, "file_regulations")
    expect(line).to_contain_text("Uploaded: rules.pdf")
    remove = line.get_by_role("button", name="Remove")
    box = remove.bounding_box()
    assert box and box["width"] >= 44 and box["height"] >= 44  # a finger's tap, the interface skill's rule 9
    field = page.locator("#id_file_regulations").bounding_box()
    assert field and box["y"] >= field["y"] + field["height"]  # clear of the field above
    with page.expect_response(lambda response: response.request.method == "DELETE"):
        remove.click()
    assert page.eval_on_selector("input[name='file_regulations__upload']", "hidden => hidden.value") == ""
    assert not PendingUpload.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_a_file_the_event_cannot_keep_is_refused_under_its_field(page: Page, live_server, event):
    _open(page, live_server, event)
    page.set_input_files(
        "#id_file_regulations", {"name": "tool.exe", "mimeType": "application/octet-stream", "buffer": b"MZ"}
    )
    line = upload_line(page, "file_regulations")
    expect(line).to_contain_text("Unsupported file type.")
    expect(line).to_have_class("upload-line small mt-1 text-danger")


@pytest.mark.django_db(transaction=True)
def test_an_upload_refused_by_anything_but_the_site_s_checks_says_so_in_the_page_s_words(
    page: Page, live_server, event
):
    page.route(UPLOADS, lambda route: route.fulfill(status=401, json={"detail": "Unauthorized"}))
    _open(page, live_server, event)
    page.set_input_files("#id_file_regulations", _pdf())
    expect(upload_line(page, "file_regulations")).to_have_text("The file did not upload. Pick it again.")


@pytest.mark.django_db(transaction=True)
def test_a_form_sent_back_with_a_mistake_keeps_the_upload(page: Page, live_server, event):
    _open(page, live_server, event)
    page.set_input_files("#id_file_regulations", _pdf())
    expect(upload_line(page, "file_regulations")).to_contain_text("Uploaded: rules.pdf")
    page.get_by_role("tab", name="RU", exact=True).click()
    page.fill("#id_title_ru", "")
    _save(page)
    expect(upload_line(page, "file_regulations")).to_contain_text("Uploaded: rules.pdf")  # shown again, not lost
    page.eval_on_selector("form:has(#id_file_announcement)", "form => { form.noValidate = true; }")
    page.fill("#id_title_ru", "Race")
    _save(page)
    page.wait_for_url(f"{live_server.url}/en/calendar/{event.pk}/")
    event.refresh_from_db()
    assert event.file_regulations.name.startswith("competitions/regulations/")


@pytest.mark.django_db(transaction=True)
def test_the_words_on_a_material_s_file_that_is_gone_go_as_it_is_picked_again(page: Page, live_server, event):
    """(#770 review) "Pick it again" stayed in red under the file picked again, until the save."""
    _open(page, live_server, event)
    page.fill("#id_materials-0-title", "Results")
    page.set_input_files("#id_materials-0-file", _pdf("results.pdf"))
    expect(upload_line(page, "materials-0-file")).to_contain_text("Uploaded: results.pdf")
    PendingUpload.objects.all().delete()
    _save(page)
    gone = page.locator(".material-row").get_by_text("is no longer kept on the site: pick it again")
    expect(gone).to_be_visible()
    page.set_input_files("#id_materials-0-file", _pdf("results.pdf"))
    expect(upload_line(page, "materials-0-file")).to_contain_text("Uploaded: results.pdf")
    expect(gone).to_have_count(0)
    page.eval_on_selector("form:has(#id_file_announcement)", "form => { form.noValidate = true; }")
    _save(page)
    page.wait_for_url(f"{live_server.url}/en/calendar/{event.pk}/")
    assert event.materials.get().file


@pytest.mark.django_db(transaction=True)
def test_a_track_s_file_with_no_track_in_it_is_taken_and_said_so_under_its_field(page: Page, live_server, event):
    # a broken export: "Uploaded", and the event's map drew nothing, with no word to the organizer (audit, 2026-12-24)
    said = "No track was found in this file: the map will draw none."
    _open(page, live_server, event)
    page.set_input_files("#id_file_route", {"name": "ride.gpx", "mimeType": "", "buffer": b"<gpx></gpx>"})
    line = upload_line(page, "file_route")
    expect(line).to_contain_text("Uploaded: ride.gpx")
    expect(line).to_contain_text(said)
    page.get_by_role("tab", name="RU", exact=True).click()
    page.fill("#id_title_ru", "")
    _save(page)
    expect(page.locator("#id_title_ru")).to_have_value("")
    expect(line).to_contain_text(said)  # the form sent back for its title
    ride = b'<gpx><trk><trkseg><trkpt lat="43.1" lon="76.9"/><trkpt lat="43.2" lon="76.9"/></trkseg></trk></gpx>'
    page.set_input_files("#id_file_route", {"name": "whole.gpx", "mimeType": "", "buffer": ride})
    expect(line).to_contain_text("Uploaded: whole.gpx")
    expect(line).not_to_contain_text("No track")
