"""Timing by tracks: an event's settings as they start (issue #447, data-model.md)."""

from datetime import date

import pytest

from calendar_app.models import Competition
from tracking.models import Audience, EventTracking, MarkField


@pytest.mark.django_db
def test_an_events_tracking_starts_off_with_the_specs_defaults():
    comp = Competition.objects.create(title_ru="Race", date_start=date(2027, 7, 1))
    tracking = EventTracking.objects.create(competition=comp)
    tracking.refresh_from_db()
    assert not tracking.enabled  # FR-001
    assert tracking.priority == 90  # FR-029: below the chronometers' 50
    assert tracking.audience == Audience.EDITORS  # FR-033
    assert tracking.mark_fields == [MarkField.BIB]  # FR-035
    assert (tracking.delay_s, tracking.delay_moving_only) == (0, False)  # FR-043
    assert (tracking.silent_after_s, tracking.margin_h) == (1800, 24)  # FR-037, FR-003
    assert tracking.key_version == 1 and tracking.key is not None


@pytest.mark.django_db
def test_each_event_has_its_own_secret_key():
    first = EventTracking.objects.create(
        competition=Competition.objects.create(title_ru="A", date_start=date(2027, 7, 1))
    )
    second = EventTracking.objects.create(
        competition=Competition.objects.create(title_ru="B", date_start=date(2027, 7, 2))
    )
    assert first.key != second.key
