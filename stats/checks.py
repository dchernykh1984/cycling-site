"""Startup checks for the media disk's two marks (stats.disk, cycling_site.storage)."""

from django.conf import settings
from django.core import checks


@checks.register()
def the_disk_warning_comes_before_uploads_stop(app_configs, **kwargs):
    """A warning mark at or below the reserve would tell the owner only once uploads are already refused."""
    warn, reserve = settings.MEDIA_DISK_WARN_MB, settings.MEDIA_DISK_RESERVE_MB
    if 0 < warn <= reserve:
        return [
            checks.Warning(
                f"MEDIA_DISK_WARN_MB ({warn}) is not above MEDIA_DISK_RESERVE_MB ({reserve}): uploads would be "
                "refused before the letter about the disk comes.",
                id="stats.W001",
            )
        ]
    return []
