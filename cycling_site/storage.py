"""The site's storages: the media disk, which keeps a reserve free whatever is uploaded, and the static
files of production, WhiteNoise's, which names every file after a hash of its content."""

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.translation import gettext as _
from django.utils.translation import gettext_noop
from whitenoise.storage import CompressedManifestStaticFilesStorage

from cycling_site import system

#: Wagtail's renditions: the smaller copies of a picture already kept that a page makes as it is shown.
#: Refusing one would fail a reader's page, so they alone may go below the reserve.
RENDITIONS_DIR = "images/"


#: What a refused upload is told: in the page's language on the site, in English by the API.
NO_ROOM = gettext_noop("The site's disk is nearly full: the file cannot be kept now.")


class NoRoomOnDiskError(OSError):
    """A file the media disk would keep only by cutting into its reserve, MEDIA_DISK_RESERVE_MB."""

    def __init__(self):
        super().__init__(_(NO_ROOM))


def has_room(size: int) -> bool:
    """Whether ``size`` more bytes still leave the media disk its reserve: every upload asks this, the
    events' files and materials, the gallery, protocols, Wagtail's images and documents, the thumbnails
    of event photos -- posters, pictures and protocols all share the one disk."""
    return system.media_disk().free - size >= settings.MEDIA_DISK_RESERVE_MB * 1024 * 1024


class MediaStorage(FileSystemStorage):
    """The media disk: a file that would leave it less than its reserve is not written (NoRoomOnDiskError).

    The forms and the API ask has_room first and say so in their own words; this is what holds for
    every write, Wagtail's admin and whatever comes next included.
    """

    def _save(self, name, content):
        if not name.startswith(RENDITIONS_DIR) and not has_room(getattr(content, "size", 0) or 0):
            raise NoRoomOnDiskError
        return super()._save(name, content)


class StaticFilesStorage(CompressedManifestStaticFilesStorage):
    """WhiteNoise's storage, plus the links of the trainer's static page to its own files.

    Django rewrites a stylesheet's ``url()`` to the hashed name of what it points at, so changing an
    image renames the stylesheet too. The trainer page (trainer/virtual-ride.html) loads its stylesheet and
    scripts by relative links, and needs the same: served under a hashed name it is cached for a year,
    so it must name the very versions of its files it was built with, cached as long. Addresses with a
    scheme or starting with // (a CDN, the fonts) are left as they are, as Django leaves them in CSS.
    Only trainer/*.html: the skins' templates are collected as static files too, and their
    ``{% static %}`` links are not files to hash. Only ``src`` and ``href`` themselves: a
    ``data-src`` or ``data-href`` is the page's own data, not a file.
    """

    patterns = (
        *CompressedManifestStaticFilesStorage.patterns,
        (
            "trainer/*.html",
            ((r"""(?P<matched>(?<![\w-])(?P<attr>src|href)="(?P<url>[^"]+)")""", """%(attr)s="%(url)s\""""),),
        ),
    )
