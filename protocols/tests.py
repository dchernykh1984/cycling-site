import hashlib
import shutil
import tempfile
import time

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import Client, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils.translation import override

from calendar_app.models import Competition
from protocols.models import (
    PRIORITY_DEFAULT,
    FinishTimesUpload,
    GroupTimesUpload,
    Protocol,
    ProtocolVersion,
    RemotePointUpload,
)

HTML = b"<html><body><p>Test protocol</p></body></html>"


def _html_file(content: bytes = HTML, name: str = "protocol.html") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, content, content_type="text/html")


def _make_competition(status: str = Competition.Status.APPROVED) -> Competition:
    return Competition.objects.create(
        title_ru="Test Race",
        date_start="2026-01-01",
        status=status,
    )


class UploadProtocolTest(TestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp()
        self._settings = override_settings(
            MAX_PROTOCOL_SIZE_MB=5,
            MEDIA_ROOT=self.media_root,
        )
        self._settings.enable()
        self.client = Client()
        self.competition = _make_competition()
        self.url = "/api/v1/protocols/upload/"

    def tearDown(self):
        self._settings.disable()
        shutil.rmtree(self.media_root, ignore_errors=True)

    def _post(self, **kwargs):
        data = {
            "competition_token": str(self.competition.upload_token),
            "protocol_type": "absolute",
            "is_live": "true",
            "html_file": _html_file(),
        }
        data.update(kwargs)
        return self.client.post(self.url, data)

    def test_upload_creates_protocol(self):
        response = self._post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Protocol.objects.count(), 1)

    def test_upload_creates_version(self):
        self._post()
        self.assertEqual(ProtocolVersion.objects.count(), 1)

    def test_upload_returns_id_and_hash(self):
        response = self._post()
        data = response.json()
        self.assertIn("id", data)
        self.assertIn("file_hash", data)
        self.assertEqual(data["file_hash"], hashlib.sha256(HTML).hexdigest())

    def test_missing_competition_token_returns_422(self):
        data = {
            "protocol_type": "absolute",
            "is_live": "true",
            "html_file": _html_file(),
        }
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 422)

    def test_invalid_competition_token_returns_401(self):
        response = self._post(competition_token="00000000-0000-0000-0000-000000000000")
        self.assertEqual(response.status_code, 401)

    def test_malformed_competition_token_returns_401(self):
        response = self._post(competition_token="not-a-uuid")
        self.assertEqual(response.status_code, 401)

    def test_non_approved_competition_returns_401(self):
        pending = _make_competition(status=Competition.Status.PENDING_APPROVAL)
        response = self._post(competition_token=str(pending.upload_token))
        self.assertEqual(response.status_code, 401)

    def test_invalid_protocol_type_returns_400(self):
        response = self._post(protocol_type="invalid")
        self.assertEqual(response.status_code, 400)

    def test_upload_without_html_or_document_returns_400(self):
        response = self.client.post(
            self.url,
            {
                "competition_token": str(self.competition.upload_token),
                "protocol_type": "absolute",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("html_file, document or both", response.json()["detail"])

    def test_file_too_large_returns_400(self):
        large = SimpleUploadedFile("big.html", b"x" * (6 * 1024 * 1024), content_type="text/html")
        with override_settings(MAX_PROTOCOL_SIZE_MB=5, MEDIA_ROOT=self.media_root):
            response = self._post(html_file=large)
        self.assertEqual(response.status_code, 400)

    def test_wrong_content_type_returns_400(self):
        f = SimpleUploadedFile("p.html", HTML, content_type="application/pdf")
        response = self._post(html_file=f)
        self.assertEqual(response.status_code, 400)

    def test_empty_content_type_returns_400(self):
        f = SimpleUploadedFile("p.html", HTML, content_type="")
        response = self._post(html_file=f)
        self.assertEqual(response.status_code, 400)

    def test_html_with_charset_accepted(self):
        f = SimpleUploadedFile("p.html", HTML, content_type="text/html; charset=utf-8")
        response = self._post(html_file=f)
        self.assertEqual(response.status_code, 200)

    def test_invalid_is_live_returns_422(self):
        response = self._post(is_live="ture")
        self.assertEqual(response.status_code, 422)

    def test_second_upload_updates_protocol(self):
        self._post()
        second = b"<html><body>Updated</body></html>"
        self._post(html_file=_html_file(second))
        self.assertEqual(Protocol.objects.count(), 1)
        protocol = Protocol.objects.get()
        self.assertEqual(protocol.file_hash, hashlib.sha256(second).hexdigest())

    def test_a_second_upload_adds_a_version_and_the_same_one_sent_again_only_its_time(self):
        self._post()
        first = ProtocolVersion.objects.get()
        self._post()
        again = ProtocolVersion.objects.get()
        self.assertEqual((again.pk, again.html_file.name), (first.pk, first.html_file.name))
        self.assertGreater(again.saved_at, first.saved_at)
        self.assertTrue(again.html_file.storage.exists(again.html_file.name))
        self._post(html_file=_html_file(b"<html><body>Updated</body></html>"))
        self.assertEqual(ProtocolVersion.objects.count(), 2)
        self._post()  # back to what the first was, after another: one more
        self.assertEqual(ProtocolVersion.objects.count(), 3)

    def test_purge_keeps_max_10_versions(self):
        for run in range(12):
            self._post(html_file=_html_file(b"<html><body>%d</body></html>" % run))
        self.assertEqual(ProtocolVersion.objects.count(), 10)

    def test_the_protocol_page_reads_only_the_moments_of_its_versions(self):
        """Each version holds its whole protocol, and the page prints when it was saved (the maintainer, 2026-12-24)."""
        self._post()
        with CaptureQueriesContext(connection) as asked:
            page = self.client.get(f"/ru/protocols/{Protocol.objects.get().pk}/")
        self.assertEqual(page.status_code, 200)
        [read] = [query["sql"] for query in asked if 'FROM "protocols_protocolversion"' in query["sql"]]
        self.assertIn('"saved_at"', read)
        self.assertNotIn('"document"', read)

    def test_is_live_false(self):
        self._post(is_live="false")
        self.assertFalse(Protocol.objects.get().is_live)

    def test_is_live_0(self):
        self._post(is_live="0")
        self.assertFalse(Protocol.objects.get().is_live)

    def test_is_live_true(self):
        self._post(is_live="true")
        self.assertTrue(Protocol.objects.get().is_live)

    def test_stage_label_saved(self):
        self._post(stage_label="Lap 3")
        self.assertEqual(Protocol.objects.get().stage_label, "Lap 3")

    def test_a_stage_label_longer_than_its_200_characters_is_a_422_naming_the_limit(self):
        response = Client(raise_request_exception=False).post(
            self.url,
            {
                "competition_token": str(self.competition.upload_token),
                "html_file": _html_file(),
                "stage_label": "S" * 201,
            },
        )
        self.assertEqual(response.status_code, 422)
        self.assertIn("stage_label", response.content.decode())
        self.assertIn("200 characters", response.content.decode())
        self.assertFalse(Protocol.objects.exists())
        self.assertEqual(self._post(stage_label="S" * 200).status_code, 200)

    def test_group_protocol_type(self):
        self._post(protocol_type="group")
        self.assertEqual(Protocol.objects.get().protocol_type, "group")

    def test_absolute_and_group_are_separate_protocols(self):
        self._post(protocol_type="absolute")
        self._post(protocol_type="group")
        self.assertEqual(Protocol.objects.count(), 2)

    def test_get_method_returns_405(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 405)


class DeleteProtocolTest(TestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp()
        self._settings = override_settings(MAX_PROTOCOL_SIZE_MB=5, MEDIA_ROOT=self.media_root)
        self._settings.enable()
        self.client = Client()
        self.competition = _make_competition()
        self.upload_url = "/api/v1/protocols/upload/"
        self.delete_url = "/api/v1/protocols/delete/"

    def tearDown(self):
        self._settings.disable()
        shutil.rmtree(self.media_root, ignore_errors=True)

    def _upload(self, protocol_type="absolute"):
        return self.client.post(
            self.upload_url,
            {
                "competition_token": str(self.competition.upload_token),
                "protocol_type": protocol_type,
                "is_live": "true",
                "html_file": _html_file(),
            },
        )

    def _delete(self, **kwargs):
        data = {"competition_token": str(self.competition.upload_token), "protocol_type": "absolute"}
        data.update(kwargs)
        return self.client.post(self.delete_url, data)

    def test_delete_removes_protocol_and_versions(self):
        self._upload("absolute")
        self.assertEqual(Protocol.objects.count(), 1)
        resp = self._delete(protocol_type="absolute")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["deleted"])
        self.assertEqual(Protocol.objects.count(), 0)
        self.assertEqual(ProtocolVersion.objects.count(), 0)

    def test_a_protocol_sent_again_has_the_address_it_had(self):
        for kind in ("absolute", "group"):
            self._upload(kind)
        before = dict(Protocol.objects.values_list("protocol_type", "pk"))
        for _ in range(2):  # taken back twice in a race day
            self._delete(protocol_type="absolute")
            self.assertEqual(self.client.get(f"/ru/protocols/{before['absolute']}/").status_code, 404)
            self._upload("absolute")
            self.assertEqual(dict(Protocol.objects.values_list("protocol_type", "pk")), before)
            self.assertEqual(self.client.get(f"/ru/protocols/{before['absolute']}/").status_code, 200)
        self.assertEqual(Protocol.objects.get(pk=before["absolute"]).versions.count(), 1)

    def test_delete_missing_protocol_returns_false(self):
        resp = self._delete(protocol_type="group")
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.json()["deleted"])

    def test_delete_only_removes_matching_type(self):
        self._upload("absolute")
        self._upload("group")
        self._delete(protocol_type="group")
        self.assertEqual(Protocol.objects.filter(protocol_type="absolute").count(), 1)
        self.assertEqual(Protocol.objects.filter(protocol_type="group").count(), 0)

    def test_delete_invalid_type_returns_400(self):
        resp = self._delete(protocol_type="nonsense")
        self.assertEqual(resp.status_code, 400)

    def test_delete_invalid_token_returns_401(self):
        resp = self._delete(competition_token="00000000-0000-0000-0000-000000000000")
        self.assertEqual(resp.status_code, 401)

    def test_deleted_protocol_link_gone_from_detail_page(self):
        self._upload("absolute")
        proto = Protocol.objects.get()
        detail_url = f"/ru/calendar/{self.competition.pk}/"
        link = f"/ru/protocols/{proto.pk}/"
        self.assertContains(self.client.get(detail_url), link)
        self._delete(protocol_type="absolute")
        self.assertNotContains(self.client.get(detail_url), link)


class ProtocolLastUpdatedTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.competition = _make_competition()

    def _create_protocol(self, is_live: bool = True) -> Protocol:
        return Protocol.objects.create(
            competition=self.competition,
            protocol_type="absolute",
            is_live=is_live,
            file_hash="abc123def456",
        )

    def test_returns_last_updated_and_hash(self):
        protocol = self._create_protocol()
        response = self.client.get(f"/ru/api/protocols/{protocol.pk}/last_updated/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("last_updated", data)
        self.assertEqual(data["file_hash"], "abc123def456")
        self.assertTrue(data["is_live"])

    def test_is_live_false(self):
        protocol = self._create_protocol(is_live=False)
        response = self.client.get(f"/ru/api/protocols/{protocol.pk}/last_updated/")
        self.assertFalse(response.json()["is_live"])

    def test_names_the_form_the_protocol_is_shown_in(self):
        protocol = self._create_protocol()
        response = self.client.get(f"/ru/api/protocols/{protocol.pk}/last_updated/")
        self.assertEqual(response.json()["shown"], "html")

    def test_nonexistent_protocol_returns_404(self):
        response = self.client.get("/ru/api/protocols/99999/last_updated/")
        self.assertEqual(response.status_code, 404)

    def test_non_approved_competition_returns_404(self):
        pending = _make_competition(status=Competition.Status.PENDING_APPROVAL)
        protocol = Protocol.objects.create(
            competition=pending,
            protocol_type="absolute",
            is_live=True,
            file_hash="abc",
        )
        response = self.client.get(f"/ru/api/protocols/{protocol.pk}/last_updated/")
        self.assertEqual(response.status_code, 404)

    def _protocol_for_flagged_competition(self, **flags):
        comp = _make_competition()
        for field, value in flags.items():
            setattr(comp, field, value)
        comp.save(update_fields=list(flags))
        return Protocol.objects.create(competition=comp, protocol_type="absolute", is_live=True, file_hash="abc")

    def test_hidden_competition_returns_404(self):
        protocol = self._protocol_for_flagged_competition(is_hidden=True)
        self.assertEqual(self.client.get(f"/ru/api/protocols/{protocol.pk}/last_updated/").status_code, 404)

    def test_deleted_competition_returns_404(self):
        protocol = self._protocol_for_flagged_competition(is_deleted=True)
        self.assertEqual(self.client.get(f"/ru/api/protocols/{protocol.pk}/last_updated/").status_code, 404)


class ProtocolHtmlTest(TestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp()
        self._settings = override_settings(MEDIA_ROOT=self.media_root)
        self._settings.enable()
        self.client = Client()
        self.competition = _make_competition()

    def tearDown(self):
        self._settings.disable()
        shutil.rmtree(self.media_root, ignore_errors=True)

    def _create_protocol(self, content: bytes = HTML) -> Protocol:
        protocol = Protocol(
            competition=self.competition,
            protocol_type="absolute",
            is_live=True,
            file_hash=hashlib.sha256(content).hexdigest(),
        )
        protocol.html_file.save("protocol.html", ContentFile(content), save=False)
        protocol.save()
        return protocol

    def test_serves_html_content(self):
        protocol = self._create_protocol()
        response = self.client.get(f"/ru/protocols/{protocol.pk}/html/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Test protocol", response.content)

    def test_content_type_is_html(self):
        protocol = self._create_protocol()
        response = self.client.get(f"/ru/protocols/{protocol.pk}/html/")
        self.assertIn("text/html", response["Content-Type"])

    def test_sets_nosniff_header(self):
        protocol = self._create_protocol()
        response = self.client.get(f"/ru/protocols/{protocol.pk}/html/")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")

    def test_sets_csp_header(self):
        protocol = self._create_protocol()
        response = self.client.get(f"/ru/protocols/{protocol.pk}/html/")
        self.assertIn("Content-Security-Policy", response)
        self.assertIn("default-src 'none'", response["Content-Security-Policy"])

    def test_sets_cache_control_no_store(self):
        protocol = self._create_protocol()
        response = self.client.get(f"/ru/protocols/{protocol.pk}/html/")
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_sets_xframe_sameorigin(self):
        protocol = self._create_protocol()
        response = self.client.get(f"/ru/protocols/{protocol.pk}/html/")
        self.assertEqual(response.get("X-Frame-Options"), "SAMEORIGIN")

    def test_frame_reports_the_upload_it_was_read_from(self):
        protocol = self._create_protocol()
        protocol.is_live = False
        protocol.save(update_fields=["is_live"])
        body = self.client.get(f"/ru/protocols/{protocol.pk}/html/").content.decode()
        self.assertIn('type:"protocol-loaded"', body)
        self.assertIn(f'"hash": "{protocol.file_hash}"', body)
        self.assertIn('"is_live": false', body)
        self.assertIn('"shown": "html"', body)

    def test_frame_report_cannot_close_its_script(self):
        from protocols.views import _inject_resize_script

        body = _inject_resize_script(b"<body></body>", {"hash": "</script><b>", "is_live": True, "shown": "html"})
        self.assertNotIn(b"</script><b>", body)
        self.assertIn(b"\\u003c/script>", body)

    def test_a_script_from_elsewhere_a_base_and_a_refresh_are_left_out_and_the_rest_kept(self):
        protocol = self._create_protocol(
            b'<html><head><base href="https://elsewhere.example/"><meta http-equiv="refresh" content="0;url=x">'
            b'<meta charset="utf-8"><SCRIPT SRC="https://elsewhere.example/x.js"></script ></head>'
            b"<body><script>var own = 1;</script><table><tr><td>8,4</td></tr></table>"
            b"<script src=y.js>var left = 1;</script></body></html>"
        )
        body = self.client.get(f"/ru/protocols/{protocol.pk}/html/").content
        for gone in (b"elsewhere.example", b"refresh", b"y.js", b"var left"):
            self.assertNotIn(gone, body)
        for kept in (b'<meta charset="utf-8">', b"<script>var own = 1;</script>", b"<td>8,4</td>"):
            self.assertIn(kept, body)

    def test_a_malformed_file_loses_no_markup_of_its_own(self):
        # A script tag inside one being left out, or a <base> no ">" closes, must not take the protocol's own markup
        # with it: what the patterns before the one reading kept, the strip keeps.
        for content, served in (
            (b"<script src=a>x<script src=b</script>KEEP<script>own</script>", b"KEEP<script>own</script>"),
            (b"x<base", b"x<base"),
        ):
            with self.subTest(content=content[:14]):
                Protocol.objects.all().delete()
                protocol = self._create_protocol(content)
                body = self.client.get(f"/ru/protocols/{protocol.pk}/html/").content
                self.assertEqual(body.partition(b"<script>(function(){")[0], served)  # then the view's own script

    def test_a_file_of_unclosed_tags_is_served_in_well_under_a_second(self):
        # Each of these took 17 to 50 seconds a view while the patterns read ahead, failed and started again a
        # byte later. The bound is generous, so a slow runner passes it and a quadratic pattern still fails it.
        for content in (b"<script src=x>" * 20000, b"<script " * 30000, b"<base" * 50000, b"<meta " * 40000):
            with self.subTest(tags=content[:9]):
                Protocol.objects.all().delete()
                protocol = self._create_protocol(content)
                started = time.perf_counter()
                response = self.client.get(f"/ru/protocols/{protocol.pk}/html/")
                self.assertLess(time.perf_counter() - started, 1.0)
                self.assertEqual(response.status_code, 200)

    def test_protocol_without_file_returns_404(self):
        protocol = Protocol.objects.create(
            competition=self.competition,
            protocol_type="absolute",
            is_live=True,
            file_hash="",
        )
        response = self.client.get(f"/ru/protocols/{protocol.pk}/html/")
        self.assertEqual(response.status_code, 404)

    def test_nonexistent_returns_404(self):
        response = self.client.get("/ru/protocols/99999/html/")
        self.assertEqual(response.status_code, 404)

    def test_non_approved_competition_returns_404(self):
        pending = _make_competition(status=Competition.Status.PENDING_APPROVAL)
        protocol = Protocol(
            competition=pending,
            protocol_type="absolute",
            is_live=True,
            file_hash="abc",
        )
        protocol.html_file.save("protocol.html", ContentFile(HTML), save=False)
        protocol.save()
        response = self.client.get(f"/ru/protocols/{protocol.pk}/html/")
        self.assertEqual(response.status_code, 404)

    def _html_protocol_for_flagged_competition(self, **flags):
        comp = _make_competition()
        for field, value in flags.items():
            setattr(comp, field, value)
        comp.save(update_fields=list(flags))
        protocol = Protocol(competition=comp, protocol_type="absolute", is_live=True, file_hash="abc")
        protocol.html_file.save("protocol.html", ContentFile(HTML), save=False)
        protocol.save()
        return protocol

    def test_hidden_competition_returns_404(self):
        protocol = self._html_protocol_for_flagged_competition(is_hidden=True)
        self.assertEqual(self.client.get(f"/ru/protocols/{protocol.pk}/html/").status_code, 404)

    def test_deleted_competition_returns_404(self):
        protocol = self._html_protocol_for_flagged_competition(is_deleted=True)
        self.assertEqual(self.client.get(f"/ru/protocols/{protocol.pk}/html/").status_code, 404)


class ProtocolDetailTest(TestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp()
        self._settings = override_settings(MEDIA_ROOT=self.media_root)
        self._settings.enable()
        self.client = Client()
        self.competition = _make_competition()

    def tearDown(self):
        self._settings.disable()
        shutil.rmtree(self.media_root, ignore_errors=True)

    def _create_protocol(self, is_live: bool = True) -> Protocol:
        protocol = Protocol(
            competition=self.competition,
            protocol_type="absolute",
            is_live=is_live,
            file_hash="abc",
        )
        protocol.html_file.save("p.html", ContentFile(HTML), save=False)
        protocol.save()
        return protocol

    def test_detail_page_renders(self):
        protocol = self._create_protocol()
        response = self.client.get(f"/ru/protocols/{protocol.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Race")

    def test_live_protocol_shows_polling_script(self):
        protocol = self._create_protocol(is_live=True)
        response = self.client.get(f"/ru/protocols/{protocol.pk}/")
        self.assertContains(response, "poll")

    def test_link_preview_names_the_event_and_the_protocol(self):
        protocol = self._create_protocol()
        with override("en"):
            response = self.client.get(f"/en/protocols/{protocol.pk}/")
        self.assertContains(response, '<meta property="og:title" content="Test Race \u2014 Absolute results"')

    def test_offers_the_protocol_on_its_own_page_and_names_the_fullscreen_button(self):
        protocol = self._create_protocol()
        with override("en"):
            response = self.client.get(f"/en/protocols/{protocol.pk}/")
        self.assertContains(response, f'href="/en/protocols/{protocol.pk}/html/?v={protocol.file_hash}"')
        self.assertContains(response, "Open the protocol separately")
        self.assertContains(response, 'aria-label="Fullscreen"')

    def test_live_page_starts_from_the_shown_upload(self):
        protocol = self._create_protocol(is_live=True)
        response = self.client.get(f"/ru/protocols/{protocol.pk}/")
        self.assertContains(response, f'data-hash="{protocol.file_hash}"')
        self.assertContains(response, 'data-live="true"')
        self.assertContains(response, 'data-format="html"')

    def test_non_live_shows_final_results(self):
        protocol = self._create_protocol(is_live=False)
        response = self.client.get(f"/ru/protocols/{protocol.pk}/")
        self.assertNotContains(response, "live-banner")

    def test_nonexistent_returns_404(self):
        response = self.client.get("/ru/protocols/99999/")
        self.assertEqual(response.status_code, 404)

    def test_non_approved_competition_returns_404(self):
        pending = _make_competition(status=Competition.Status.PENDING_APPROVAL)
        protocol = Protocol(
            competition=pending,
            protocol_type="absolute",
            is_live=True,
            file_hash="abc",
        )
        protocol.html_file.save("p.html", ContentFile(HTML), save=False)
        protocol.save()
        response = self.client.get(f"/ru/protocols/{protocol.pk}/")
        self.assertEqual(response.status_code, 404)

    def _detail_protocol_for_flagged_competition(self, **flags):
        comp = _make_competition()
        for field, value in flags.items():
            setattr(comp, field, value)
        comp.save(update_fields=list(flags))
        protocol = Protocol(competition=comp, protocol_type="absolute", is_live=True, file_hash="abc")
        protocol.html_file.save("p.html", ContentFile(HTML), save=False)
        protocol.save()
        return protocol

    def test_hidden_competition_returns_404(self):
        protocol = self._detail_protocol_for_flagged_competition(is_hidden=True)
        self.assertEqual(self.client.get(f"/ru/protocols/{protocol.pk}/").status_code, 404)

    def test_deleted_competition_returns_404(self):
        protocol = self._detail_protocol_for_flagged_competition(is_deleted=True)
        self.assertEqual(self.client.get(f"/ru/protocols/{protocol.pk}/").status_code, 404)

    @override_settings(LANGUAGE_CODE="en")
    def test_version_history_shown(self):
        protocol = self._create_protocol()
        version = ProtocolVersion(protocol=protocol, file_hash="ver1hash")
        version.html_file.save("v_p.html", ContentFile(HTML), save=True)
        response = self.client.get(f"/en/protocols/{protocol.pk}/")
        self.assertContains(response, "Update history")


class ProtocolModelTest(TestCase):
    def setUp(self):
        self.competition = _make_competition()

    def test_protocol_str(self):
        protocol = Protocol(
            competition=self.competition,
            protocol_type="absolute",
        )
        self.assertIn("Test Race", str(protocol))
        self.assertIn("absolute", str(protocol))


class TimingStreamPriorityTest(TestCase):
    """A stream stored before priorities, or by a program naming none, has the default (#447, FR-030)."""

    def test_a_stream_without_a_priority_has_the_default(self):
        comp = Competition.objects.create(title_ru="Race", date_start="2026-07-01")
        streams = [
            GroupTimesUpload.objects.create(competition=comp, device_id="a"),
            FinishTimesUpload.objects.create(competition=comp, device_id="a"),
            RemotePointUpload.objects.create(competition=comp, device_id="a", point_number=1),
        ]
        for stream in streams:
            stream.refresh_from_db()
            self.assertEqual(stream.priority, PRIORITY_DEFAULT)
