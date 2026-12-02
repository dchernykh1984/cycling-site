"""The media disk's warning (the maintainer, 2026-12-02): below MEDIA_DISK_WARN_MB free, the address the site sends
its mail from gets a letter a day, in every language of the site, while there is less room. Uploads stop at
MEDIA_DISK_RESERVE_MB (cycling_site.storage): the letter comes while there is still time to make the disk larger.
"""

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from cycling_site import system
from stats.models import DiskWarning

logger = logging.getLogger(__name__)

MB = 1024 * 1024


def _letter(disk) -> tuple[str, str]:
    """The letter's subject and body, every language of the site one after another."""
    numbers = {
        "free": disk.free // MB,
        "total": disk.total // MB,
        "reserve": settings.MEDIA_DISK_RESERVE_MB,
        "warn": settings.MEDIA_DISK_WARN_MB,
    }
    subjects, bodies = [], []
    for code, _name in settings.LANGUAGES:
        with translation.override(code):
            subjects.append(_("The site's disk is running out of room"))
            bodies.append(
                "\n\n".join(
                    (
                        _(
                            "%(free)s MB of the site's %(total)s MB disk are free. Uploads stop once a file would "
                            "leave less than %(reserve)s MB."
                        )
                        % numbers,
                        _(
                            "Make the disk larger in Render (the web service, Disks, Edit) or delete what is no "
                            "longer needed."
                        ),
                        _("This letter comes once a day while less than %(warn)s MB are free.") % numbers,
                    )
                )
            )
    return " / ".join(subjects), "\n\n----------\n\n".join(bodies)


def warn_if_low() -> bool:
    """Below the warning mark, the day's letter to the site's own address; True when one went just now."""
    disk = system.media_disk()
    address = settings.DEFAULT_FROM_EMAIL
    if disk.free >= settings.MEDIA_DISK_WARN_MB * MB or not address:
        return False
    today, first = DiskWarning.objects.get_or_create(day=timezone.localdate())
    if not first:
        return False
    subject, body = _letter(disk)
    try:
        send_mail(subject, body, address, [address])
    except Exception:  # whatever the mail server says: the day's letter is tried again, the request goes on
        logger.exception("Could not send the letter about the media disk's room")
        today.delete()
        return False
    return True
