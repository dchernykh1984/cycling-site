"""What the background work meets where no request shows it -- the rides' sending and their track files
(``trainer.sending``, ``trainer.tracks``), the rounds of timing by tracks (``tracking.recount``): logged as an error --
which mails the admins (``cycling_site.logconfig``) -- once an hour for its kind, a kind of each one's own, the rest as
warnings in the log only. A disk gone for an hour must not send a letter a track a round, nor spend
the mail account's daily allowance the site's own letters need (review, 2026-12-06).
"""

import logging

from django.core.cache import cache

_EVERY_S = 3600


def report(logger: logging.Logger, kind: str, message: str, *args) -> None:
    """``message`` with the exception being handled, if any: an error once an hour for ``kind``, else a warning."""
    loud = cache.add(f"trainer-alarm:{kind}", 1, _EVERY_S)
    logger.log(logging.ERROR if loud else logging.WARNING, message, *args, exc_info=True)
