"""A participant's caps checked on the page before a file is sent (calendar_app/_files_together.html, the room
from calendar_app/_files_room.html; the maintainer, 2026-12-02): a file goes the moment it is picked
(_upload_on_pick.html), so the caps are asked then, and it would only come back refused otherwise."""

import datetime

import pytest
from django.core.files.base import ContentFile
from django.utils import timezone
from playwright.sync_api import FilePayload, Page, expect

from accounts.models import User
from calendar_app.models import Competition, CompetitionMaterial, EventUpload
from tests.e2e.conftest import inject_session
from tests.e2e.test_upload_on_pick import upload_line, uploads_sent

PART = 600_000


def _pdf(name: str) -> FilePayload:
    return {"name": name, "mimeType": "application/pdf", "buffer": b"%PDF-1.4 " + b"0" * (PART - 9)}


@pytest.fixture
def event(settings, tmp_path, db):
    settings.MEDIA_ROOT = str(tmp_path)
    settings.EVENT_FILES_PARTICIPANT_MAX_MB = 1
    settings.EVENT_FILES_PARTICIPANT_DAILY_MB = 1
    author = User.objects.create_user(
        username="room-author", email="room-author@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )
    comp = Competition.objects.create(
        title_ru="Race with files", date_start=datetime.date(2026, 12, 20), submitted_by=author
    )
    comp.file_announcement.save("announcement.pdf", ContentFile(b"%PDF-1.4 " + b"0" * (PART - 9)))
    return comp


def _open(page: Page, live_server, comp) -> None:
    inject_session(page, live_server, comp.submitted_by)
    page.goto(f"{live_server.url}/en/calendar/{comp.pk}/edit/")
    # the browser's own check of the required fields would come first; this is about the files
    page.eval_on_selector("form:has(#id_file_announcement)", "form => { form.noValidate = true; }")


def _save(page: Page) -> None:
    page.locator("form:has(#id_file_announcement) button[type=submit]").click()


@pytest.mark.django_db(transaction=True)
def test_a_file_past_the_event_s_cap_is_stopped_before_it_is_sent(page: Page, live_server, event):
    _open(page, live_server, event)
    expect(page.locator("#files-room")).to_contain_text("You can add 0 MB more to this event (of 1 MB)")
    sent = uploads_sent(page)
    page.set_input_files("#id_file_regulations", _pdf("rules.pdf"))
    expect(upload_line(page, "file_regulations")).to_have_text(
        "You can keep at most 1 MB of files in an event; after this save it would hold 2 MB. Remove or replace a "
        "file, or ask an organizer to add it."
    )
    assert not sent


@pytest.mark.django_db(transaction=True)
def test_a_file_that_replaces_one_makes_its_room_on_the_page_too(page: Page, live_server, event):
    _open(page, live_server, event)
    page.set_input_files("#id_file_announcement", _pdf("new.pdf"))
    expect(upload_line(page, "file_announcement")).to_contain_text("Uploaded: new.pdf")
    _save(page)
    page.wait_for_url(f"{live_server.url}/en/calendar/{event.pk}/")
    event.refresh_from_db()
    assert "new" in event.file_announcement.name


@pytest.mark.django_db(transaction=True)
def test_a_material_removed_makes_room_on_the_page_too(page: Page, live_server, event):
    event.file_announcement.delete()
    material = CompetitionMaterial.objects.create(competition=event, title="Old")
    material.file.save("old.pdf", ContentFile(b"%PDF-1.4 " + b"0" * (PART - 9)))
    _open(page, live_server, event)
    # the saved material goes by its "x", as a row added on the page does
    page.locator(".material-row").first.get_by_role("button", name="Remove", exact=True).click()
    page.set_input_files("#id_file_regulations", _pdf("rules.pdf"))
    expect(upload_line(page, "file_regulations")).to_contain_text("Uploaded: rules.pdf")
    _save(page)
    page.wait_for_url(f"{live_server.url}/en/calendar/{event.pk}/")
    event.refresh_from_db()
    assert event.file_regulations
    assert not event.materials.exists()


@pytest.mark.django_db(transaction=True)
def test_the_day_s_cap_says_when_the_files_would_fit(page: Page, live_server, event):
    EventUpload.objects.create(user=event.submitted_by, bytes=PART, at=timezone.now() - datetime.timedelta(hours=23))
    _open(page, live_server, event)
    sent = uploads_sent(page)
    page.set_input_files("#id_file_announcement", _pdf("new.pdf"))
    expect(upload_line(page, "file_announcement")).to_have_text(
        "You can upload at most 1 MB of files in a day; with these it would be 2 MB in the last 24 hours. You can "
        "upload them in 1 h 0 min, or ask an organizer to add them."
    )
    assert not sent


@pytest.mark.django_db(transaction=True)
def test_the_room_line_keeps_true_as_files_are_uploaded_and_removed(page: Page, live_server, event, settings):
    settings.EVENT_FILES_PARTICIPANT_MAX_MB = 3
    settings.EVENT_FILES_PARTICIPANT_DAILY_MB = 3
    _open(page, live_server, event)
    room = page.locator("#files-room")
    expect(room).to_have_text("You can add 2 MB more to this event (of 3 MB) and upload 3 MB more now (3 MB a day).")
    page.set_input_files(
        "#id_file_regulations",
        {"name": "rules.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4 " + b"0" * (2 * PART - 9)},
    )
    expect(upload_line(page, "file_regulations")).to_contain_text("Uploaded: rules.pdf")
    expect(room).to_have_text("You can add 1 MB more to this event (of 3 MB) and upload 1 MB more now (3 MB a day).")
    upload_line(page, "file_regulations").get_by_role("button", name="Remove").click()
    # the event has its room back; the day counted the upload, as the server did
    expect(room).to_have_text("You can add 2 MB more to this event (of 3 MB) and upload 1 MB more now (3 MB a day).")
    # a material's row not saved yet, taken out by its "x" with the file it had
    page.locator("#add-material-btn").click()
    row = page.locator(".material-row").last
    row.locator("input[type=file]").set_input_files(_pdf("photos.pdf"))
    expect(row.locator(".upload-line")).to_contain_text("Uploaded: photos.pdf")
    expect(room).to_have_text("You can add 1 MB more to this event (of 3 MB) and upload 1 MB more now (3 MB a day).")
    row.get_by_role("button", name="Remove", exact=True).last.click()
    expect(room).to_have_text("You can add 2 MB more to this event (of 3 MB) and upload 1 MB more now (3 MB a day).")


@pytest.mark.django_db(transaction=True)
def test_the_room_line_counts_the_files_a_form_sent_back_shows_again(page: Page, live_server, event, settings):
    """(#770 review) It left them out until another file was picked."""
    settings.EVENT_FILES_PARTICIPANT_MAX_MB = 3
    settings.EVENT_FILES_PARTICIPANT_DAILY_MB = 3
    _open(page, live_server, event)
    page.set_input_files(
        "#id_file_regulations",
        {"name": "rules.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4 " + b"0" * (2 * PART - 9)},
    )
    expect(upload_line(page, "file_regulations")).to_contain_text("Uploaded: rules.pdf")
    page.get_by_role("tab", name="RU", exact=True).click()
    page.fill("#id_title_ru", "")
    page.evaluate("window.sentFrom = true")
    _save(page)
    page.wait_for_function("!window.sentFrom && document.readyState === 'complete'")  # the form came back
    expect(upload_line(page, "file_regulations")).to_contain_text("Uploaded: rules.pdf")
    expect(page.locator("#files-room")).to_have_text(
        "You can add 1 MB more to this event (of 3 MB) and upload 1 MB more now (3 MB a day)."
    )


@pytest.mark.django_db(transaction=True)
def test_a_material_taken_out_takes_its_new_file_off_the_room_line(page: Page, live_server, event, settings):
    """(#771 review) The line kept counting the file picked for it, which the save drops with it."""
    settings.EVENT_FILES_PARTICIPANT_MAX_MB = 3
    settings.EVENT_FILES_PARTICIPANT_DAILY_MB = 3
    CompetitionMaterial.objects.create(competition=event, title="Results", url="https://example.com/results")
    _open(page, live_server, event)
    page.set_input_files("#id_materials-0-file", _pdf("results.pdf"))
    expect(upload_line(page, "materials-0-file")).to_contain_text("Uploaded: results.pdf")
    room = page.locator("#files-room")
    expect(room).to_have_text("You can add 1 MB more to this event (of 3 MB) and upload 2 MB more now (3 MB a day).")
    page.locator(".clear-material-btn").first.click()
    expect(room).to_have_text("You can add 2 MB more to this event (of 3 MB) and upload 2 MB more now (3 MB a day).")
