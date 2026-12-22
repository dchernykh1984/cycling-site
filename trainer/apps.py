from django.apps import AppConfig


class TrainerConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "trainer"
    verbose_name = "Virtual ride"

    def ready(self):
        # a member's Strava grant is revoked at Strava whatever deletes it, an account deletion too; a ride's track
        # file goes with its ride; an event's rides go with the event (pairs)
        from . import (
            checks,  # noqa: F401 -- registers the startup checks
            pairs,  # noqa: F401
            strava,  # noqa: F401
            tracks,  # noqa: F401
        )
