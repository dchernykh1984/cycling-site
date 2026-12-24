"""Telling the moderators that something about a published event is wrong (issue #233): who may, and the form for it
on the event's own page and on the pages of its protocols (``calendar_app/_report.html``)."""

from accounts import roles
from accounts.models import User
from calendar_app.forms import ReportCompetitionForm
from calendar_app.models import CompetitionReport


def box(user, competition, about: str = "") -> dict:
    """What ``_report.html`` shows ``user``: a confirmed member flags an event the wider public sees, once until the
    moderators have dealt with it. The form opens on ``about``, what of the event the report is on."""
    can_report = competition.is_public and roles.at_least(user, User.Role.PARTICIPANT)
    return {
        "can_report": can_report,
        "already_reported": (
            user.is_authenticated
            and CompetitionReport.objects.filter(competition=competition, reported_by=user, resolved=False).exists()
        ),
        "report_form": ReportCompetitionForm(initial={"reason": about}) if can_report else None,
    }
