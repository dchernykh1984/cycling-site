"""Timing by tracks: the event's settings page, for those who may edit the event (issue #447, FR-002)."""

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext

from calendar_app.models import Competition
from calendar_app.visibility import can_manage_or_own

from .forms import TrackingSettingsForm
from .models import EventTracking


def settings_page(request, pk: int):
    competition = get_object_or_404(Competition, pk=pk, is_deleted=False)
    if not can_manage_or_own(request.user, competition):
        raise PermissionDenied
    tracking = EventTracking.objects.filter(competition=competition).first() or EventTracking(competition=competition)
    if request.method == "POST":
        form = TrackingSettingsForm(request.POST, instance=tracking)
        if form.is_valid():
            with transaction.atomic():
                form.save()
            return redirect("tracking_settings", competition.pk)
    else:
        form = TrackingSettingsForm(instance=tracking)
    return render(
        request,
        "tracking/settings.html",
        {"competition": competition, "form": form, "meta_title": gettext("Timing by tracks")},
    )
