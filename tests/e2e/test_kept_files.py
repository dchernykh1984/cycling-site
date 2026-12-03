"""An event's files kept from before, on its edit page (calendar_app/_kept_file.html; the maintainer, 2026-12-03): said
as a file uploaded on the page is, "Uploaded: its name, its size", with the same "Remove" -- which the save carries out,
"Undo" bringing it back until then -- and a saved material goes by its "x", as a row added on the page does."""

import datetime

import pytest
from django.core.files.base import ContentFile
from playwright.sync_api import FilePayload, Page, expect

from accounts.models import User
from calendar_app.models import Competition, CompetitionMaterial
from tests.e2e.conftest import inject_session
from tests.e2e.test_upload_on_pick import upload_line

PART = 600_000  # 0.6 MB as the page writes it


def _pdf(name: str) -> FilePayload:
    return {"name": name, "mimeType": "application/pdf", "buffer": b"%PDF-1.4 " + b"0" * (PART - 9)}


@pytest.fixture
def event(settings, tmp_path, db):
    settings.MEDIA_ROOT = str(tmp_path)
    author = User.objects.create_user(
        username="kept-author", email="kept-author@test.local", password="testpass123!", role=User.Role.ORGANIZER
    )
    comp = Competition.objects.create(title_ru="Race", date_start=datetime.date(2026, 12, 20), submitted_by=author)
    comp.file_announcement.save("announcement.pdf", ContentFile(b"%PDF-1.4 " + b"0" * (PART - 9)))
    material = CompetitionMaterial.objects.create(competition=comp, title="Results", order=0)
    material.file.save("results.pdf", ContentFile(b"%PDF-1.4 " + b"0" * (PART - 9)))
    return comp


def _open(page: Page, live_server, comp) -> None:
    inject_session(page, live_server, comp.submitted_by)
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(f"{live_server.url}/en/calendar/{comp.pk}/edit/")


def _save(page: Page, comp) -> None:
    page.locator("form:has(#id_file_announcement) button[type=submit]").click()
    page.wait_for_url(f"**/en/calendar/{comp.pk}/")


def _kept(page: Page, field: str):
    return page.locator(f".kept-file[data-field='{field}']")


@pytest.mark.django_db(transaction=True)
def test_a_kept_file_is_said_as_an_upload_and_its_remove_waits_for_the_save(page: Page, live_server, event):
    _open(page, live_server, event)
    kept = _kept(page, "file_announcement")
    expect(kept.locator(".kept-said")).to_have_text("Uploaded: announcement.pdf, 0.6 MB")
    expect(kept.get_by_role("link", name="announcement.pdf")).to_have_attribute("href", event.file_announcement.url)
    remove = kept.get_by_role("button", name="Remove announcement.pdf")
    box = remove.bounding_box()
    assert box and box["width"] >= 44 and box["height"] >= 44  # a finger's tap, the interface skill's rule 9
    remove.click()
    expect(kept.locator(".kept-goes")).to_have_text('"announcement.pdf" will be removed when you save.')
    expect(kept.locator(".kept-said")).to_be_hidden()
    undo = kept.get_by_role("button", name="Undo announcement.pdf")
    expect(undo).to_be_focused()
    undo.click()
    expect(kept.locator(".kept-said")).to_be_visible()
    expect(kept.locator(".kept-goes")).to_be_hidden()
    kept.get_by_role("button", name="Remove announcement.pdf").click()
    _save(page, event)
    event.refresh_from_db()
    assert not event.file_announcement


@pytest.mark.django_db(transaction=True)
def test_a_file_picked_takes_the_kept_one_s_place_until_it_is_removed(page: Page, live_server, event):
    _open(page, live_server, event)
    kept = _kept(page, "file_announcement")
    kept.get_by_role("button", name="Remove announcement.pdf").click()  # then a new one picked after all
    page.set_input_files("#id_file_announcement", _pdf("new.pdf"))
    line = upload_line(page, "file_announcement")
    expect(line).to_contain_text("Uploaded: new.pdf")
    expect(kept).to_be_hidden()
    assert page.input_value("input[name='file_announcement-clear']") == ""  # the new file replaces it, no more
    line.get_by_role("button", name="Remove").click()
    expect(kept.locator(".kept-said")).to_be_visible()
    expect(kept.locator(".kept-said")).to_have_text("Uploaded: announcement.pdf, 0.6 MB")
    _save(page, event)
    event.refresh_from_db()
    assert event.file_announcement.name.endswith("announcement.pdf")


@pytest.mark.django_db(transaction=True)
def test_a_saved_material_goes_by_its_x_with_an_undo_and_no_box_to_tick(page: Page, live_server, event):
    _open(page, live_server, event)
    row = page.locator(".material-row").first
    expect(row.locator("input[type=checkbox]")).to_have_count(0)
    expect(_kept(page, "materials-0-file")).to_contain_text("Uploaded: results.pdf, 0.6 MB")
    row.get_by_role("button", name="Remove", exact=True).click()
    goes = row.locator(".material-goes")
    expect(goes).to_be_visible()
    expect(goes).to_contain_text('"Results" will be removed when you save.')
    expect(row.locator("input[name='materials-0-title']")).to_be_hidden()
    goes.get_by_role("button", name="Undo Results").click()
    expect(row.locator("input[name='materials-0-title']")).to_be_visible()
    row.get_by_role("button", name="Remove", exact=True).click()
    _save(page, event)
    assert not CompetitionMaterial.objects.filter(competition=event).exists()
