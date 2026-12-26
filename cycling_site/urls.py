from allauth.socialaccount.providers.strava.views import oauth2_callback as strava_callback
from allauth.urls import build_provider_urlpatterns
from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.contrib import admin
from django.contrib.sitemaps import views as sitemap_views
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import redirect, resolve_url
from django.urls import URLPattern, URLResolver, include, path, re_path, reverse
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.views.decorators.debug import sensitive_variables
from wagtail import urls as wagtail_urls
from wagtail.admin import urls as wagtailadmin_urls
from wagtail.documents import urls as wagtaildocs_urls

from accounts.views import set_language as accounts_set_language
from api.router import api as ninja_api
from calendar_app.feeds import site_base_url
from cycling_site import indexnow
from cycling_site.sitemaps import (
    CalendarFilterSitemap,
    CompetitionSitemap,
    GalleryAlbumSitemap,
    KnowledgeArticleSitemap,
    NewsArticleSitemap,
    SectionPagesSitemap,
    WagtailPagesSitemap,
)
from search import views as search_views
from tracking import views as tracking_views


def favicon_redirect(request):
    """Browsers probe the site root for /favicon.ico; point them at the static file.
    Resolved lazily so it also works with hashed names under ManifestStaticFilesStorage."""
    from django.templatetags.static import static

    return redirect(static("favicon.ico"))


def touch_icon_redirect(request):
    """iOS asks the site root for /apple-touch-icon.png before it reads the page's own <link>.

    Both spellings are probed, the precomposed one first, and both were answering 404 -- a dozen a
    day in the log, and a phone saving the site to its home screen got the page's screenshot rather
    than the team's mark. Resolved lazily, like the favicon, for the hashed static names.
    """
    from django.templatetags.static import static

    return redirect(static("apple-touch-icon.png"))


def indexnow_key_file(request, key):
    """`/<key>.txt`, which is how Bing, Yandex and Seznam verify that whoever submits URLs for
    this host controls it. Any other name is a 404, so the file exists only for the real key."""
    from django.http import Http404

    configured = indexnow.key_file_body()
    if not configured or key != configured:
        raise Http404
    return HttpResponse(configured, content_type="text/plain")


def admin_sign_in(request, home, may_enter):
    """The admins, and Wagtail's pages kept to members, sign in through the site's own sign-in, which holds
    every attempt to allauth's limits, per visitor and per address, and offers the providers too; their
    own forms took a password without any limit, for any member. Checks no password itself: a POST is
    sent on like a GET.

    A member already signed in goes where they asked if they may enter, and is refused if not: sent to
    the site's sign-in, which returns a signed-in member to where they came from, they would go round in
    circles.
    """
    asked = request.GET.get("next", "")
    if not url_has_allowed_host_and_scheme(
        asked, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        asked = resolve_url(home)
    if not request.user.is_authenticated:
        return redirect(f"{reverse('account_login')}?{urlencode({'next': asked})}")
    if not may_enter(request):
        raise PermissionDenied
    return redirect(asked)


def _may_enter_wagtail(request):
    return request.user.has_perm("wagtailadmin.access_admin")


def _anybody_signed_in(request):
    return True


def robots_txt(request):
    sitemap_url = f"{site_base_url(request)}/sitemap.xml"
    lines = [
        "User-agent: *",
        "Allow: /",
        f"Sitemap: {sitemap_url}",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain")


def serve_media(request, path):
    """Serve user-uploaded media through the WSGI app.

    On CodeRed Cloud /media/ requests reach the app instead of being served from disk,
    and Django only auto-serves media under DEBUG, so production media 404s (the Wagtail
    catch-all below turns it into a page-not-found) without this route. MEDIA_ROOT is read
    per request so tests can override it. This routes every media hit through a worker --
    acceptable for this low-traffic site; a web server/CDN would be preferable at scale.
    """
    import posixpath

    from django.http import Http404
    from django.views.static import serve as django_serve

    from protocols.models import SANDBOXED_ONLY

    # Two kinds of files are served by their own views only, and a direct /media/ address must not
    # bypass them: those whose visibility depends on who asks (event photo thumbnails, under the private
    # prefix) and protocols, HTML somebody else wrote, which their views frame in a sandbox. The path is
    # normalized first, so `a/../private/x` cannot slip past, and lowered for a disk that ignores case.
    normalized = posixpath.normpath(path).lstrip("/").lower() + "/"
    if normalized.startswith((settings.PRIVATE_MEDIA_PREFIX, *SANDBOXED_ONLY)):
        raise Http404
    return _sandboxed(django_serve(request, path, document_root=settings.MEDIA_ROOT))


# What a browser opens as a page when it comes inline: HTML and XML documents, every "+xml" type too
# except SVG, which pages show as an image
_PAGE_TYPES = ("text/html", "application/xhtml+xml", "text/xml", "application/xml")
# text a member uploads -- a readme, notes -- which the server names without its encoding: read as UTF-8, today's
# usual one, else a browser may show Cyrillic as mojibake
_TEXT_TYPES = ("text/plain", "text/markdown")


def _sandboxed(response):
    """A member's upload goes out unable to act as a page of the site, whatever it is.

    Every file but a PDF carries `sandbox`: opened directly it gets an origin of its own, no script
    and no form, while a page showing it as an image, a video or a download is not affected. A PDF
    is left out because a browser's own PDF viewer may refuse a sandboxed document; it runs no
    script of the site's in any case. HTML and XML are downloaded rather than opened.
    """
    content_type = response.get("Content-Type", "").split(";")[0].strip().lower()
    if not content_type:  # 304 Not Modified: no body to protect
        return response
    if content_type != "application/pdf":
        response["Content-Security-Policy"] = "sandbox"
    if content_type in _TEXT_TYPES and "charset" not in response["Content-Type"]:
        response["Content-Type"] = f"{content_type}; charset=utf-8"
    if content_type in _PAGE_TYPES or (content_type.endswith("+xml") and content_type != "image/svg+xml"):
        disposition = response.get("Content-Disposition", "")
        rest = disposition[len("inline") :] if disposition.startswith("inline") else ""
        response["Content-Disposition"] = "attachment" + rest
    return response


sitemaps = {
    "wagtail": WagtailPagesSitemap,
    "sections": SectionPagesSitemap,
    "knowledge": KnowledgeArticleSitemap,
    "news": NewsArticleSitemap,
    "competitions": CompetitionSitemap,
    "calendar-filters": CalendarFilterSitemap,
    "gallery": GalleryAlbumSitemap,
}

# Machine-facing addresses, and the ones a language prefix would only get in the way of: the API,
# both admins, the media and the files a crawler asks for by exact name.
urlpatterns: list[URLPattern | URLResolver] = [
    path("django-admin/login/", admin_sign_in, {"home": "admin:index", "may_enter": admin.site.has_permission}),
    path("django-admin/", admin.site.urls),
    path("api/v1/", ninja_api.urls),
    path("admin/login/", admin_sign_in, {"home": "wagtailadmin_home", "may_enter": _may_enter_wagtail}),
    path("admin/", include(wagtailadmin_urls)),
    path("documents/", include(wagtaildocs_urls)),
    path("i18n/set_language/", accounts_set_language, name="set_language"),
    path("favicon.ico", favicon_redirect, name="favicon"),
    path("apple-touch-icon.png", touch_icon_redirect, name="apple_touch_icon"),
    path("apple-touch-icon-precomposed.png", touch_icon_redirect, name="apple_touch_icon_precomposed"),
    path("robots.txt", robots_txt, name="robots_txt"),
    path(".well-known/assetlinks.json", tracking_views.assetlinks, name="assetlinks"),
    re_path(
        r"^(?P<key>[A-Za-z0-9\-]{8,128})\.txt$",
        indexnow_key_file,
        name="indexnow_key_file",
    ),
    # An index over per-section files rather than one flat list: the competitions section alone
    # is 500+ URLs and grows with every approved event, and a section can be re-fetched on its own.
    path(
        "sitemap.xml",
        sitemap_views.index,
        {"sitemaps": sitemaps, "sitemap_url_name": "sitemap_section"},
        name="sitemap",
    ),
    path(
        "sitemap-<section>.xml",
        sitemap_views.sitemap,
        {"sitemaps": sitemaps},
        name="sitemap_section",
    ),
    # Serve user-uploaded media in every environment (must precede the Wagtail catch-all).
    re_path(r"^media/(?P<path>.*)$", serve_media, name="media"),
]

# Everything a reader sees lives under a language prefix: /ru/..., /kk/..., /en/....
#
# Each locale is then an address of its own -- indexable, linkable, and unambiguous about which
# language it is in. Before this the three languages shared one path and were told apart by a
# cookie, so a crawler only ever saw one of them and two thirds of the site did not exist as far
# as search was concerned.
#
# The unprefixed URL keeps working: LocaleMiddleware answers it with a 302 to the prefix matching
# the reader's own cookie or Accept-Language, so a link pasted into a chat still opens in each
# reader's language, and every link ever shared still resolves.
urlpatterns += i18n_patterns(
    path("accounts/", include("accounts.urls")),
    path("accounts/", include("allauth.urls")),
    path("knowledge/", include("knowledge.urls")),
    path("locations/", include("locations.urls")),
    path("news/", include("news.urls")),
    path("calendar/", include("event_photos.urls")),
    path("calendar/", include("tracking.urls")),
    path("tracker/", include("tracking.tracker_urls")),
    path("calendar/", include("calendar_app.urls")),
    path("gallery/", include("gallery.urls")),
    path("virtual-ride/", include("trainer.urls")),
    path("training/", include("training.urls")),
    path("stats/", include("stats.urls")),
    path("ratings/", include("ratings.urls")),
    path("", include("protocols.urls")),
    path("", include("registrations.urls")),
    path("search/", search_views.search, name="search"),
    path("", include("home.urls")),
    # Wagtail's sign-in for pages kept to members, a password form of its own like the admins'
    path("_util/login/", admin_sign_in, {"home": "/", "may_enter": _anybody_signed_in}),
    path("", include(wagtail_urls)),  # must be last
    prefix_default_language=True,
)


# The address an OAuth provider sends the reader back to, without a language prefix.
#
# It has to be one fixed address. Google and GitHub compare the redirect_uri against a list typed
# into their console by hand and refuse anything else -- so with the provider routes living only
# under i18n_patterns, allauth reversed /ru/..., /kk/... or /en/... depending on the reader's
# language, and each of the three was a URL nobody had registered. Sign-in failed for everybody
# with "Error 400: redirect_uri_mismatch". (Strava kept working, which hid it: Strava validates
# the callback *domain*, not the path.)
#
# Registered after i18n_patterns on purpose. Django builds its reverse map by walking urlpatterns
# backwards, so the last route registered under a name is the one reverse() returns -- which is
# what makes allauth build the language-free callback here. The prefixed routes above still
# resolve, so confirmation links already sitting in people's inboxes keep working; this only
# changes which of them is generated.
urlpatterns += [
    # Strava's way back trades the code for the grant the site keeps (trainer.strava.keep), its tokens in plain text in
    # allauth's frames, which a server error's report mails to the admins with every frame's variables: hidden there
    # (the review of #592, 2026-12-05). Resolved before allauth's own route, which reverse() still returns -- the same
    # address.
    path("accounts/strava/login/callback/", sensitive_variables()(strava_callback), name="strava_callback"),
    path("accounts/", include(build_provider_urlpatterns())),
]

handler404 = "cycling_site.errors.page_not_found"


if settings.DEBUG:  # pragma: no cover - dev-only static serving; tests force DEBUG=False
    from django.contrib.staticfiles.urls import staticfiles_urlpatterns

    urlpatterns += staticfiles_urlpatterns()
