"""The Training page (FR-712-001..004, FR-712-070..082, decision 18): Plan, Progress and Records, each its own
address; the member's own, or -- ``?member=<id>`` -- a member their reader mentors. The page draws what
``/api/v1/training/`` answers (``static/training/training.js``); the words it shows come with it, translated here.
"""

from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from accounts.access import needs_email_confirmation, redirect_to_profile_for_email_confirmation
from accounts.managing import invite_of
from accounts.models import ManagedMember
from accounts.roles import EDIT_READY_WORKOUTS, at_least
from calendar_app.views import calendar_date_words
from trainer.models import IntervalsConnection

from . import access, assistant, display, ftp, own_plan
from .models import FtpTestRule, OwnPlanMoved, ReadyWorkout
from .words import words

PARTS = ("plan", "progress", "records")


def _member_asked(request) -> int | None:
    try:
        return int(request.GET["member"])
    except (KeyError, ValueError):
        return None


@login_required
@ensure_csrf_cookie  # the page's script changes the member's training through the API with this session
def training(request, part: str = "plan"):
    if needs_email_confirmation(request.user):
        return redirect_to_profile_for_email_confirmation(request)
    member = access.member_for(request.user, _member_asked(request))
    own_plan.convert(member)  # the member's Training met: the ride's own plan moves once (FR-712-033)
    ftp.estimate(member, timezone.localdate())  # and today's estimate, as old efforts leave the 90 days (FR-712-040)
    mine = member == request.user
    query = "" if mine else f"?member={member.pk}"
    mentees = access.mentees(request.user)
    connection = IntervalsConnection.objects.filter(user=member).first()
    context = {
        "part": part,
        "member": member,
        "mine": mine,
        "mentees": mentees,
        # how the people they coach come here: to one who added people or made a link and has nobody here yet, and to
        # nobody else (the maintainer, 2026-12-26)
        "offer_people": part == "plan"
        and mine
        and not mentees
        and (request.user.virtual_members.exists() or invite_of(request.user) is not None),
        "parts": [(key, reverse(f"training_{key}") + query) for key in PARTS],
        # the one-time line that a mentor now handles training too (FR-712-004): the member's own page alone
        "notice": mine
        and ManagedMember.objects.filter(member=member, accepted_at__isnull=False, training_told=False).exists(),
        "unreadable": OwnPlanMoved.objects.filter(user=member, unreadable=True).exists(),
        # the button that reads the whole history: over the parts until it is here -- at the foot of Progress nobody
        # found it (the maintainer, issue #834) --, then back there, for rides put in intervals.icu later
        "history_due": connection is not None and connection.history_read_at is None,
        "history_again": connection is not None and connection.history_read_at is not None and part == "progress",
        "config": {
            "part": part,
            "api": "/api/v1/training",
            "member": None if mine else member.pk,
            "mine": mine,
            "me": request.user.pk,
            "date_words": calendar_date_words(),
            "edits_ready": at_least(request.user, EDIT_READY_WORKOUTS),
            # the field that fills a workout's steps in from words (FR-712-018): the longest text it takes, or nothing
            "words_max": assistant.MAX_TEXT if assistant.offered(request.user) else None,
            "intervals": connection and connection.pk,
            # where the member themselves connects it: another's is not theirs to connect
            "connect": f"{reverse('account_profile')}#service-intervals" if mine else None,
            "ftp": ftp.reference(member),  # the shares of FTP of a workout looked at are told in watts with it
            "ride": reverse("virtual_ride"),
            # how the reader likes it shown, whoever's Training is open (FR-712-074)
            "display": display.kept(request.user),
            "periods": [[value, str(label)] for value, label in display.Period.choices],
            "mentees": [{"id": m.pk, "name": m.public_display_name} for m in mentees],
            "groups": [[value, str(label)] for value, label in ReadyWorkout.Group.choices],
            "test_rules": [[value, str(label)] for value, label in FtpTestRule.choices if value],
        },
        "words": words(),
        "meta_title": _("Training"),
    }
    return render(request, "training/training.html", context)


@login_required
@require_POST
def notice_seen(request):
    """The profile's "Got it" beside the mentors: the one-time line closed there, as on Training (FR-712-004) -- for
    the accepted mentors; a request still waiting shows it once accepted."""
    ManagedMember.objects.filter(member=request.user, accepted_at__isnull=False).update(training_told=True)
    return redirect(reverse("account_profile") + "#my-managers")
