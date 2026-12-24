"""Template context shared across every page.

``moderation_tasks`` powers the site-wide banner that tells a user what is waiting for them
to moderate (events, locations, article/news submissions, competition registrations), with a
count and a link to where each is handled. Each item is gated to whoever can actually act on
it under the existing permission rules, and the whole thing is a no-op (zero queries) for
anonymous users and plain participants, so it stays cheap on the hot path of every request.
"""

from django.db.models import Count, Q
from django.urls import reverse

from cycling_site import skins as skin_registry


def role_rules(request):
    """``ROLES``, the rules and roles of ``accounts.roles``, so that a template names a constant:
    ``request.user|at_least:ROLES.MODERATE_EVENTS``, ``user|role_at_least:ROLES.Role.PARTICIPANT``."""
    from accounts import roles

    return {"ROLES": roles}


def moderation_tasks(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}

    from accounts import roles
    from calendar_app import changes
    from calendar_app.models import Competition
    from calendar_app.visibility import awaiting_review

    tasks: list[dict] = []

    # Events: a moderator approves or rejects pending competitions on the moderation page.
    if roles.at_least(user, roles.MODERATE_EVENTS):
        # An invite-only event waits for admins, not for every organizer (issue #313).
        # The events the queue shows this reader, so the count above the page matches the page it opens.
        # The few columns it asks are read, no more: a description can carry a megabyte of pictures. Whose a copy is,
        # and whether it is one, are asked too: nobody reviews their own copy of someone else's event (issue #613).
        pending = Competition.objects.filter(status=Competition.Status.PENDING_APPROVAL, is_deleted=False)
        columns = ("invite_only", "location__path", "submitted_by", "repeated_from")
        events = len(awaiting_review(user, pending.select_related("location").only(*columns)))
        events += len(changes.awaiting_review(user))  # what participants changed in their published ones
        if events:
            tasks.append({"kind": "events", "count": events, "url": reverse("calendar_moderate")})

    tasks += _waiting_submissions(user)

    # Registrations are competition-scoped: only the competition's creator-organizer moderates
    # them, so list one entry per own competition that has registrations awaiting approval/payment.
    if roles.at_least(user, roles.PUBLISH_EVENTS):
        pending = Q(registrations__is_rejected=False) & (
            Q(require_approval=True, registrations__is_approved=False)
            | Q(require_payment=True, registrations__is_paid=False)
        )
        own = (
            Competition.objects.filter(submitted_by=user, is_deleted=False)
            .annotate(pending_regs=Count("registrations", filter=pending))
            .filter(pending_regs__gt=0)
            .order_by("date_start")
        )
        for comp in own:
            tasks.append(
                {
                    "kind": "registrations",
                    "count": comp.pending_regs,
                    "competition": comp,
                    "url": reverse("registrations:participant_list", args=[comp.pk]),
                }
            )

    return {"moderation_tasks": tasks}


def _waiting_submissions(user) -> list[dict]:
    """Places proposed, articles and news submitted: each for whoever approves or manages it."""
    from accounts import roles
    from knowledge.models import DraftSubmission
    from locations.models import Location, LocationProposal

    tasks: list[dict] = []
    if roles.at_least(user, roles.APPROVE_PLACES):
        locations = Location.objects.filter(
            proposal__status=LocationProposal.Status.PENDING_APPROVAL, is_deleted=False
        ).count()
        if locations:
            tasks.append({"kind": "locations", "count": locations, "url": reverse("calendar_moderate")})

    if roles.at_least(user, roles.MANAGE_KNOWLEDGE):
        articles = DraftSubmission.pending(DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE).count()
        if articles:
            tasks.append({"kind": "articles", "count": articles, "url": _knowledge_index_url()})

    if roles.at_least(user, roles.MANAGE_NEWS):
        news = DraftSubmission.pending(DraftSubmission.SubmissionType.NEWS).count()
        if news:
            tasks.append({"kind": "news", "count": news, "url": reverse("news_index")})

    return tasks


def managing_waiting(request):
    """How many members wait for the reader to accept or reject managing them (issue #315).

    On every page, as the moderation banner is, until each request is answered; only for a member
    whose profile lists them, so the banner never points at a list that is not there.
    """
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    from accounts import managing
    from accounts.access import needs_email_confirmation

    count = managing.waiting(user).count()
    if not count or needs_email_confirmation(user):
        return {}
    return {"managing_waiting": count}


def service_account_missing(request):
    """Asks the owners, on every page, to mark the account the site's agents post through while none is
    (issue #436): until then the agents' events would count as somebody's work in the organizers' ratings."""
    user = getattr(request, "user", None)
    if user is None:
        return {}
    from accounts import roles, service_accounts

    if not roles.at_least(user, roles.MARK_SERVICE_ACCOUNTS) or service_accounts.marked().exists():
        return {}
    from accounts.cabinet import Section

    # the banner leads to the cabinet's section of the service accounts
    return {"service_account_missing": f"{reverse('account_profile')}#{Section.SERVICE_ACCOUNTS.value}"}


def review_requests(request):
    """The events the reader took part in and may still rate (issue #436): asked on every page from the
    day after each one's last day, until they rate it or refuse -- a few at a time, the latest first."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    from ratings import rules

    return {"review_requests": rules.reviewable(user, limit=rules.ASKED_AT_ONCE)}


def repeat_notices(request):
    """Repeating (issue #613), in the reminders' place on every page: the copies of the reader's events that someone
    else made and published -- a few at a time, until each is answered -- and, once, the reminder that other members
    may repeat their public events. One query a page for the copies, one more until the reminder is answered."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    from calendar_app import repeat

    return {"repeat_notices": repeat.notices(user), "repeat_rule": repeat.rule_reminder(user)}


def _knowledge_index_url() -> str:
    """URL of the knowledge index page (where pending article submissions surface for review)."""
    from knowledge.models import KnowledgeIndexPage

    index = KnowledgeIndexPage.objects.live().first()
    return index.url if index else "/"


def setup_hint(request):
    """The single setup hint for this page (issue #319); see cycling_site.setup_hints."""
    from cycling_site.setup_hints import current_hint

    if not hasattr(request, "user"):
        return {}
    hint = current_hint(request)
    return {"setup_hint": hint} if hint else {}


def sign_in_link(request):
    """Where the header's "Log in" leads a visitor: back to the page it was pressed on, filters and all.

    It led to the home page, so a reader who signed in to enter a race had to find the race again.
    An account page sends no `next` -- after signing in from the sign-up page there is nothing to go
    back to.
    """
    from cycling_site.setup_hints import on_account_page, sign_in_url

    user = getattr(request, "user", None)
    if user is None or user.is_authenticated:
        return {}
    return {"sign_in_url": reverse("account_login") if on_account_page(request) else sign_in_url(request)}


def skins(request):
    skin = skin_registry.chosen(request)
    return {
        "skin": skin,
        "skins": list(skin_registry.registry().values()),
        "skin_stylesheets": skin_registry.stylesheets(skin),
        "skin_modes": {key: s.mode for key, s in skin_registry.registry().items()},
        "skin_offer": skin_registry.offered(request),
    }


def search_verification(request):
    """The meta tags Search Console and Yandex Webmaster look for (settings, from the environment)."""
    from django.conf import settings

    return {
        "GOOGLE_SITE_VERIFICATION": settings.GOOGLE_SITE_VERIFICATION,
        "YANDEX_VERIFICATION": settings.YANDEX_VERIFICATION,
    }


def calendar_link(request):
    """Where the links to the calendar lead: the view the reader chose last (calendar_app.last_view)."""
    from calendar_app import last_view

    return {"last_calendar_url": last_view.url(request)}
