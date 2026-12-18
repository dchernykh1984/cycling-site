"""Logging configuration shared by the settings modules.

Kept as a plain function returning a ``dictConfig`` dict so it can be imported and
asserted in tests without importing a settings module (which needs prod env vars).
"""

import logging
from http import HTTPStatus
from pathlib import Path


class SkipUnavailableResponses(logging.Filter):
    """Log expected service unavailability without sending an email for every retry."""

    def filter(self, record: logging.LogRecord) -> bool:
        return getattr(record, "status_code", None) != HTTPStatus.SERVICE_UNAVAILABLE or bool(record.exc_info)


class SkipLostConnections(logging.Filter):
    """Log a visitor's connection lost on the way without mailing it: Gunicorn already keeps quiet about one reset
    or broken, and one whose write timed out (a page sent to a peer that stopped answering, 2026-12-18) is the same
    visitor gone, not the site's fault."""

    def filter(self, record: logging.LogRecord) -> bool:
        error = record.exc_info[1] if record.exc_info else None
        return record.name != "gunicorn.error" or not isinstance(error, ConnectionError | TimeoutError)


def build_logging_config(log_dir: Path) -> dict:
    """Build the production logging config writing to ``log_dir/django.log``.

    Besides the rotating file + console handlers, request errors (HTTP 500s) are
    emailed to ``settings.ADMINS`` via Django's ``AdminEmailHandler`` (only when
    ``DEBUG`` is false), so failures surface even when the log file is hard to fetch.
    """
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {
            "require_debug_false": {
                "()": "django.utils.log.RequireDebugFalse",
            },
            "skip_unavailable_responses": {"()": "cycling_site.logconfig.SkipUnavailableResponses"},
            "skip_lost_connections": {"()": "cycling_site.logconfig.SkipLostConnections"},
        },
        "formatters": {
            "verbose": {
                "format": "{asctime} {levelname} {name} {message}",
                "style": "{",
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "verbose",
            },
            "file": {
                "class": "logging.handlers.TimedRotatingFileHandler",
                "filename": str(log_dir / "django.log"),
                "when": "midnight",
                "backupCount": 14,
                "encoding": "utf-8",
                "formatter": "verbose",
            },
            "mail_admins": {
                "class": "django.utils.log.AdminEmailHandler",
                "level": "ERROR",
                "filters": ["require_debug_false", "skip_unavailable_responses", "skip_lost_connections"],
                "include_html": True,
            },
        },
        "root": {"handlers": ["console", "file"], "level": "WARNING"},
        "loggers": {
            "django": {"handlers": ["console", "file"], "level": "WARNING", "propagate": False},
            "django.request": {
                "handlers": ["console", "file", "mail_admins"],
                "level": "WARNING",
                "propagate": False,
            },
            "django.security": {
                "handlers": ["console", "file", "mail_admins"],
                "level": "WARNING",
                "propagate": False,
            },
            # Once a process: where sign-in limits read a visitor's address from (accounts.adapters)
            "accounts.adapters": {"handlers": ["console", "file"], "level": "INFO", "propagate": False},
            # The rides' background sending and their track files (trainer.sending, trainer.tracks): a round that
            # fails, a track that cannot be written or read happen where no request shows them, so they mail too
            **{
                name: {"handlers": ["console", "file", "mail_admins"], "level": "WARNING", "propagate": False}
                for name in ("trainer.sending", "trainer.tracks")
            },
            # A killed or timed-out worker never reaches Django's request error handler.
            # With --preload this configuration also reaches Gunicorn's master process.
            "gunicorn.error": {
                "handlers": ["console", "file", "mail_admins"],
                "level": "WARNING",
                "propagate": False,
            },
        },
    }
