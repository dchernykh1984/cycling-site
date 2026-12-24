import importlib
import io
import shutil
import tempfile

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.http import HttpResponse
from django.test import RequestFactory, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import translation
from django.utils.translation import override as translation_override
from PIL import Image as PILImage
from wagtail.images import get_image_model
from wagtail.models import Locale, Page, Site
from wagtail.test.utils import WagtailPageTestCase
from wagtail_localize.fields import SynchronizedField

from accounts.models import User
from home.models import HomeCard, HomePage, SiteContent
from tests.language_urls import in_language


class HomeSetUpTests(WagtailPageTestCase):
    """
    Tests for basic page structure setup and HomePage creation.
    """

    def test_root_create(self):
        root_page = Page.objects.get(pk=1)
        self.assertIsNotNone(root_page)

    def test_homepage_create(self):
        root_page = Page.objects.get(pk=1)
        homepage = HomePage(title="Home")
        root_page.add_child(instance=homepage)
        self.assertTrue(HomePage.objects.filter(title="Home").exists())


class HomeTests(WagtailPageTestCase):
    """
    Tests for homepage functionality and rendering.
    """

    def setUp(self):
        """
        Create a homepage instance for testing.
        """
        root_page = Page.get_first_root_node()
        Site.objects.create(hostname="testsite", root_page=root_page, is_default_site=True)
        self.homepage = HomePage(title="Home")
        root_page.add_child(instance=self.homepage)

    def test_homepage_is_renderable(self):
        self.assertPageIsRenderable(self.homepage)

    def test_homepage_template_used(self):
        response = self.client.get(self.homepage.url)
        self.assertTemplateUsed(response, "home/home_page.html")


class LocalizationTests(WagtailPageTestCase):
    """Tests for Phase 2 localization setup."""

    def test_default_language_is_russian(self):
        self.assertEqual(settings.LANGUAGE_CODE, "ru")

    def test_three_languages_configured(self):
        codes = [code for code, _ in settings.LANGUAGES]
        self.assertIn("ru", codes)
        self.assertIn("kk", codes)
        self.assertIn("en", codes)

    def test_wagtail_i18n_enabled(self):
        self.assertTrue(settings.WAGTAIL_I18N_ENABLED)

    def test_ru_locale_exists_in_db(self):
        self.assertTrue(Locale.objects.filter(language_code="ru").exists())

    def test_kk_locale_exists_in_db(self):
        self.assertTrue(Locale.objects.filter(language_code="kk").exists())

    def test_en_locale_exists_in_db(self):
        self.assertTrue(Locale.objects.filter(language_code="en").exists())

    def test_homepage_slug_is_synchronized(self):
        synchronized_slugs = [
            f.field_name for f in HomePage.override_translatable_fields if isinstance(f, SynchronizedField)
        ]
        self.assertIn("slug", synchronized_slugs)


class LocaleMigrationLegacyTests(TestCase):
    """Verify that 0003_locales handles pre-Phase-2 databases with en-us locale."""

    def test_migration_renames_legacy_en_us_to_ru(self):
        from django.apps import apps as django_apps

        migration_mod = importlib.import_module("home.migrations.0003_locales")

        # Simulate legacy state: rename "ru" -> "en-us" (as it was before Phase 2).
        # TestCase wraps each test in a savepoint, so this is rolled back after.
        ru = Locale.objects.filter(language_code="ru").first()
        if ru:
            ru.language_code = "en-us"
            ru.save()
        # Page.locale uses on_delete=PROTECT; delete locale-specific pages first.
        for locale in Locale.objects.filter(language_code__in=["kk", "en"]):
            Page.objects.filter(locale=locale).delete()
        Locale.objects.filter(language_code__in=["kk", "en"]).delete()

        migration_mod.create_locales(django_apps, None)

        self.assertTrue(Locale.objects.filter(language_code="ru").exists())
        self.assertFalse(Locale.objects.filter(language_code="en-us").exists())
        self.assertTrue(Locale.objects.filter(language_code="kk").exists())
        self.assertTrue(Locale.objects.filter(language_code="en").exists())


class LocaleFallbackMiddlewareTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def _make_middleware(self):
        from cycling_site.middleware import LocaleFallbackMiddleware

        return LocaleFallbackMiddleware(lambda r: HttpResponse(status=200))

    def test_anonymous_user_passes_through(self):
        from django.contrib.auth.models import AnonymousUser

        mw = self._make_middleware()
        request = self.factory.get("/")
        request.user = AnonymousUser()
        response = mw(request)
        self.assertEqual(response.status_code, 200)

    def test_authenticated_user_preferred_language_activated(self):
        user = User.objects.create_user(
            username="mw_test", email="mw@test.com", password="pass", preferred_language="kk"
        )
        mw = self._make_middleware()
        request = self.factory.get("/")
        request.user = user
        mw(request)
        self.assertEqual(request.LANGUAGE_CODE, "kk")

    def test_authenticated_user_no_preferred_language_passes_through(self):
        user = User.objects.create_user(
            username="mw_test2", email="mw2@test.com", password="pass", preferred_language=""
        )
        mw = self._make_middleware()
        request = self.factory.get("/")
        request.user = user
        response = mw(request)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(hasattr(request, "LANGUAGE_CODE"))

    def test_request_without_user_passes_through(self):
        mw = self._make_middleware()
        request = self.factory.get("/")
        response = mw(request)
        self.assertEqual(response.status_code, 200)


class AboutPageTests(WagtailPageTestCase):
    def setUp(self):
        from home.models import AboutPage

        root_page = Page.get_first_root_node()
        Site.objects.create(hostname="testsite2", root_page=root_page, is_default_site=True)
        home = HomePage(title="Home")
        root_page.add_child(instance=home)
        self.about = AboutPage(title="About")
        home.add_child(instance=self.about)

    def test_about_page_is_renderable(self):
        self.assertPageIsRenderable(self.about)

    def test_about_page_template_used(self):
        response = self.client.get(self.about.url)
        self.assertTemplateUsed(response, "home/about_page.html")

    def test_about_page_slug_is_synchronized(self):
        from home.models import AboutPage

        synchronized_slugs = [
            f.field_name for f in AboutPage.override_translatable_fields if isinstance(f, SynchronizedField)
        ]
        self.assertIn("slug", synchronized_slugs)


class SiteContentModelTests(TestCase):
    def test_str(self):
        SiteContent.objects.filter(pk=1).delete()
        obj = SiteContent.objects.create(pk=1, navbar_title_ru="Test")
        self.assertEqual(str(obj), "Site content")

    def test_load_creates_singleton_if_missing(self):
        from django.core.cache import cache

        from home.models import _SITE_CONTENT_CACHE_KEY

        SiteContent.objects.all().delete()
        cache.delete(_SITE_CONTENT_CACHE_KEY)
        obj = SiteContent.load()
        self.assertEqual(obj.pk, 1)
        self.assertEqual(SiteContent.objects.count(), 1)

    def test_load_returns_existing(self):
        sc = SiteContent.objects.get_or_create(pk=1)[0]
        sc.navbar_title_ru = "TestNavbar"
        sc.save()
        loaded = SiteContent.load()
        self.assertEqual(loaded.navbar_title_ru, "TestNavbar")

    def test_save_always_forces_pk1(self):
        SiteContent.objects.all().delete()
        obj = SiteContent(pk=99, navbar_title_ru="X")
        obj.save()
        self.assertTrue(SiteContent.objects.filter(pk=1).exists())
        self.assertFalse(SiteContent.objects.filter(pk=99).exists())


class SiteContentBodyBackfillTests(TransactionTestCase):
    def test_backfill_migration_sanitizes_existing_body(self):
        # Run the migration's own sanitizer against the historical (pre-0009) bare model, whose
        # save() does NOT sanitize -- so this proves the migration cleans data, not the model. The
        # body columns are gone since 0011, so the schema goes back to 0008 for it.
        old_target = [("home", "0008_fix_wagtail_site_hostname")]
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(old_target)
            state = executor.loader.project_state(old_target)
            HistoricalSiteContent = state.apps.get_model("home", "SiteContent")  # noqa: N806 (model class)
            HistoricalSiteContent.objects.all().delete()
            HistoricalSiteContent.objects.create(
                pk=1,
                body="<p>x</p><script>a()</script>",
                body_ru="<p>ru</p><script>b()</script>",
                body_en="<p>en</p><script>c()</script>",
            )

            mig = importlib.import_module("home.migrations.0009_sanitize_sitecontent_body")
            mig.sanitize_existing_body(state.apps, None)

            obj = HistoricalSiteContent.objects.get(pk=1)
            for value in (obj.body, obj.body_ru, obj.body_en):
                self.assertNotIn("<script", value.lower())
            self.assertIn("ru", obj.body_ru)
        finally:
            # every app at its latest again, not home alone: going back to 0008 took with it what depends on home's
            # later migrations (calendar_app's, and the trainer's that depend on those)
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())


class HomeEditViewTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="owner@test.local",
            email="owner@test.local",
            password="pw",
            role=User.Role.OWNER,
        )
        self.regular = User.objects.create_user(
            username="user@test.local",
            email="user@test.local",
            password="pw",
            role=User.Role.ORGANIZER,
        )
        # is_superuser=True but no OWNER role - should still be denied
        self.superuser_no_role = User.objects.create_superuser(
            username="admin@test.local", email="admin@test.local", password="pw"
        )
        SiteContent.objects.get_or_create(pk=1)

    def test_anonymous_redirected(self):
        response = self.client.get(reverse("home_edit"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])

    def test_non_owner_gets_403(self):
        self.client.force_login(self.regular)
        response = self.client.get(reverse("home_edit"))
        self.assertEqual(response.status_code, 403)

    def test_superuser_without_owner_role_gets_403(self):
        self.client.force_login(self.superuser_no_role)
        response = self.client.get(reverse("home_edit"))
        self.assertEqual(response.status_code, 403)

    def test_owner_can_access(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("home_edit"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "home/home_edit.html")

    def test_post_saves_navbar_title(self):
        self.client.force_login(self.owner)
        self.client.post(
            reverse("home_edit"),
            {
                "navbar_title_ru": "TestNavbar",
                "navbar_title_kk": "TestNavbarKK",
                "navbar_title_en": "Cycling",
                "page_title_ru": "TestTitle",
                "page_title_kk": "TestTitleKK",
                "page_title_en": "Home",
            },
        )
        sc = SiteContent.objects.get(pk=1)
        self.assertEqual(sc.navbar_title_ru, "TestNavbar")
        self.assertEqual(sc.navbar_title_en, "Cycling")

    def test_post_redirects_to_home_on_success(self):
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("home_edit"),
            {
                "navbar_title_ru": "X",
                "navbar_title_kk": "",
                "navbar_title_en": "",
                "page_title_ru": "",
                "page_title_kk": "",
                "page_title_en": "",
            },
        )
        self.assertRedirects(response, reverse("wagtail_serve", args=[""]), fetch_redirect_response=False)

    def test_post_renders_kk_and_en_title_errors(self):
        # navbar/page title errors in KK/EN tabs must be rendered too (max_length 100/200).
        self.client.force_login(self.owner)
        response = self.client.post(
            in_language(reverse("home_edit"), "en"),
            {
                "navbar_title_ru": "X",
                "navbar_title_kk": "k" * 101,  # over navbar_title max_length=100
                "navbar_title_en": "",
                "page_title_ru": "",
                "page_title_kk": "",
                "page_title_en": "p" * 201,  # over page_title max_length=200
            },
            HTTP_ACCEPT_LANGUAGE="en",  # deterministic English error strings
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "at most 100")  # KK navbar title error rendered
        self.assertContains(response, "at most 200")  # EN page title error rendered


class HomePageContextTests(WagtailPageTestCase):
    def setUp(self):
        root_page = Page.get_first_root_node()
        self.homepage = HomePage(title="Home", slug="home-ctx")
        root_page.add_child(instance=self.homepage)
        # Route this homepage at "/" via a clean default site so the tests don't depend on
        # the slug a sibling test may have already taken ("home" -> "home-2") on the worker.
        Site.objects.all().delete()
        Site.objects.create(hostname="testserver", root_page=self.homepage, is_default_site=True)
        self.sc = SiteContent.objects.get_or_create(pk=1, defaults={"navbar_title_ru": "TestNavbar"})[0]

    def test_home_page_context_has_site_content(self):
        response = self.client.get(self.homepage.url)
        self.assertIn("site_content", response.context)

    @override_settings(DEFAULT_SKIN="light")
    def test_home_page_shows_its_cards(self):
        HomeCard.objects.create(title_ru="Card heading", body_ru="<p>Site content</p>")
        response = self.client.get(self.homepage.url)
        self.assertContains(response, "Card heading")
        self.assertContains(response, "Site content")


class LangDisplayCodeFilterTest(TestCase):
    def setUp(self):
        from home.templatetags.home_tags import lang_display_code

        self.f = lang_display_code

    def test_kazakh_shows_its_language_code_not_the_countrys(self):
        self.assertEqual(self.f("kk"), "KK")

    def test_ru_maps_to_ru(self):
        self.assertEqual(self.f("ru"), "RU")

    def test_en_maps_to_en(self):
        self.assertEqual(self.f("en"), "EN")

    def test_regional_subtag_stripped(self):
        self.assertEqual(self.f("en-us"), "EN")

    def test_none_returns_empty(self):
        self.assertEqual(self.f(None), "")

    def test_empty_string_returns_empty(self):
        self.assertEqual(self.f(""), "")

    def test_unknown_code_uppercased(self):
        self.assertEqual(self.f("fr"), "FR")


class LangOwnNameFilterTest(TestCase):
    """Each language is named in itself on every page, so a reader finds theirs in a page they cannot read."""

    # Spelled in escapes because the sources are ASCII-only: "Russkiy" and "Qazaq tili".
    RUSSIAN = "\u0420\u0443\u0441\u0441\u043a\u0438\u0439"
    KAZAKH = "\u049a\u0430\u0437\u0430\u049b \u0442\u0456\u043b\u0456"

    def test_every_language_is_named_in_itself_whatever_the_page_speaks(self):
        from django.utils import translation

        from home.templatetags.home_tags import lang_own_name

        for page_language in ("ru", "kk", "en"):
            with self.subTest(page=page_language), translation.override(page_language):
                names = {code: lang_own_name(code) for code in ("ru", "kk", "en")}
                self.assertEqual(names, {"ru": self.RUSSIAN, "kk": self.KAZAKH, "en": "English"})

    def test_a_language_the_site_does_not_offer_has_no_name(self):
        from home.templatetags.home_tags import lang_own_name

        self.assertEqual(lang_own_name("fr"), "")
        self.assertEqual(lang_own_name(None), "")

    def test_the_buttons_carry_the_name_and_the_language_to_read_it_in(self):
        """A screen reader hears "KK Qazaq tili" in a Kazakh voice; a pointer gets the name as a hint."""
        body = self.client.get("/en/news/").content.decode()
        self.assertIn(f'lang="kk" title="{self.KAZAKH}">KK<span class="visually-hidden"> {self.KAZAKH}</span>', body)
        self.assertIn('lang="en" aria-current="true">EN<span class="visually-hidden"> English</span>', body)


class AdminUploadAndEditScenarioTests(TestCase):
    """Regression for the production 500s reported on 2026-06-17: adding an image via the
    Wagtail admin (multiple-image upload) and opening a page for editing. Both flows must
    work end to end (they pass locally; the prod failure is environment-specific)."""

    def setUp(self):
        self._media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self._media, ignore_errors=True)
        self.admin = User.objects.create_user(
            username="wagtail_admin",
            email="wagtail_admin@example.com",
            password="Pass1234!",
            role=User.Role.OWNER,
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_login(self.admin)

    @staticmethod
    def _png(name="logo.png", mode="RGB", color=(255, 128, 0)):
        buf = io.BytesIO()
        PILImage.new(mode, (40, 40), color).save(buf, format="PNG")
        return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")

    def test_multiple_image_upload_creates_image_and_rendition(self):
        image_model = get_image_model()
        with override_settings(MEDIA_ROOT=self._media):
            resp = self.client.post("/admin/images/multiple/add/", {"files[]": self._png()})
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertTrue(data["success"])
            image = image_model.objects.get(pk=data["image_id"])
            # Generating a rendition exercises the media write/read path the admin relies on.
            self.assertTrue(image.get_rendition("max-100x100").url)

    def test_rgba_png_upload_succeeds(self):
        with override_settings(MEDIA_ROOT=self._media):
            resp = self.client.post(
                "/admin/images/multiple/add/",
                {"files[]": self._png(name="rgba.png", mode="RGBA", color=(0, 128, 255, 128))},
            )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["success"])

    def test_homepage_edit_view_renders(self):
        home = HomePage.objects.first()
        if home is None:
            root = Page.objects.get(depth=1)
            home = HomePage(title="Home", slug="home-edit-test")
            root.add_child(instance=home)
        resp = self.client.get(reverse("wagtailadmin_pages:edit", args=[home.id]))
        self.assertEqual(resp.status_code, 200)


class LegalPagesTests(TestCase):
    """The privacy policy and terms live at fixed URLs (issue: Strava API Agreement expects a
    reachable privacy policy, and the footer links to both from every page)."""

    def test_privacy_page_is_public(self):
        resp = self.client.get(reverse("privacy_policy"))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, "home/privacy_page.html")

    def test_terms_page_is_public(self):
        resp = self.client.get(reverse("terms_of_use"))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, "home/terms_page.html")

    def test_urls_are_the_stable_paths_external_parties_link_to(self):
        # Under the active language, since every reader-facing address carries its prefix now.
        with translation.override("ru"):
            self.assertEqual(reverse("privacy_policy"), "/ru/privacy/")
            self.assertEqual(reverse("terms_of_use"), "/ru/terms/")

    def test_privacy_page_states_what_strava_data_is_used(self):
        # Strava's review of the site's application reads this page: what the site keeps of Strava and what the one
        # connection -- signing in, the rides sent there, the live segments (the maintainer, 2026-12-05) -- does.
        # Pin the locale: the source strings are English, and the site defaults to Russian.
        resp = self.client.get(in_language(reverse("privacy_policy"), "en"))
        body = resp.content.decode()
        self.assertIn("athlete identifier and name", body)
        self.assertIn("signing in with Strava is also its connection for your virtual rides", body)
        self.assertIn("upload each ride you finish as a virtual ride", body)
        self.assertIn("read nothing else of your Strava activities", body)

    def test_privacy_page_says_what_a_member_who_manages_your_registrations_sees(self):
        # Issue #315: a member may let another manage their registrations and race photos; the
        # policy says what that member sees and may do, and names them among those data go to.
        body = self.client.get(in_language(reverse("privacy_policy"), "en")).content.decode()
        self.assertIn("People who manage your registrations, photos and training.", body)
        self.assertIn("may log your weight and delete its entries", body)
        self.assertIn("but never your email address", body)
        self.assertIn("see your weight, FTP, heart rate, progress and records", body)  # Training's (FR-712-004)
        self.assertIn("the members you allowed to manage your registrations, photos and training", body)
        for lang in ("ru", "kk"):
            with self.subTest(lang):
                page = self.client.get(in_language(reverse("privacy_policy"), lang))
                self.assertNotContains(page, "People who manage your registrations")
                self.assertNotContains(page, "the members you allowed to manage")

    def test_privacy_page_says_what_others_see_and_what_training_and_the_tracker_keep(self):
        # none of the four was on the page: a rider's power and height given to strangers on the road, positions kept as
        # long as the account, the weight log, the year of birth on every start list (audit, 2026-12-24)
        said = {
            "On the virtual road.": "Beside your name and team, the signed-in members on your route see your power",
            "Timing by tracks.": "We keep the tracks until your account is deleted.",
            "Training.": "only you and the members you allowed to manage your training see this",
        }
        body = self.client.get(in_language(reverse("privacy_policy"), "en")).content.decode()
        for name, words in said.items():
            self.assertIn(f"<strong>{name}</strong>", body)
            self.assertIn(words, body)
        self.assertIn("show participants' names, their year of birth and the details", body)
        for lang in ("ru", "kk"):
            with self.subTest(lang):
                page = self.client.get(in_language(reverse("privacy_policy"), lang)).content.decode()
                self.assertEqual([name for name in said if f"<strong>{name}</strong>" in page], [])

    def test_privacy_page_says_what_is_read_from_intervals_icu(self):
        # Training reads the member's rides there and keeps their sums (FR-712-060, FR-712-061): the page went on
        # saying that no activity is read
        body = self.client.get(in_language(reverse("privacy_policy"), "en")).content.decode()
        self.assertNotIn("We do not read your intervals.icu activities", body)
        self.assertIn("we read your cycling activities and keep their sums", body)

    def test_privacy_page_says_what_a_notice_of_a_change_carries(self):
        # A notice of a change to how a member signs in carries the visitor's address and browser, and
        # the site's mailbox keeps a copy of it, as of every mail the site sends.
        body = self.client.get(in_language(reverse("privacy_policy"), "en")).content.decode()
        self.assertIn("with the IP address and the browser the change came from", body)
        self.assertIn("keeps a copy of every mail it sends", body)
        for lang in ("ru", "kk"):
            with self.subTest(lang):
                page = self.client.get(in_language(reverse("privacy_policy"), lang))
                self.assertNotContains(page, "Notices of changes to your account.")

    def test_privacy_page_links_to_the_contact_form(self):
        resp = self.client.get(reverse("privacy_policy"))
        self.assertContains(resp, reverse("account_contact_owners"))

    def test_terms_page_links_to_the_privacy_policy(self):
        resp = self.client.get(reverse("terms_of_use"))
        self.assertContains(resp, reverse("privacy_policy"))

    def test_footer_links_to_both_pages_from_an_unrelated_page(self):
        # Asserted from a page that is neither of the two, so this really shows the footer carries
        # the links site-wide rather than a page linking to itself.
        resp = self.client.get(reverse("calendar_list"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, reverse("privacy_policy"))
        self.assertContains(resp, reverse("terms_of_use"))

    def test_pages_are_translated(self):
        # Both pages are fully localized; the Russian rendering must not fall back to English.
        for name, english in (("privacy_policy", "Privacy Policy"), ("terms_of_use", "Terms of Use")):
            with translation_override("ru"):
                resp = self.client.get(reverse(name), headers={"accept-language": "ru"})
            body = resp.content.decode()
            self.assertEqual(resp.status_code, 200)
            self.assertNotIn(f'<h1 class="mb-2">{english}</h1>', body)
