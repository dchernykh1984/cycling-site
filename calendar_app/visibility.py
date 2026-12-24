"""Who may see an event. The one place the site's own pages ask.

Three things keep a published event out of sight, each with its own audience:

* deleted -- nobody;
* hidden -- taken down by a manager: admins and up in the listings, and whoever manages the event or
  is its author on its own page;
* invite-only (issue #313) -- the people who may edit it (its author while an organizer, admins,
  owners) and everybody who opened its invitation link while signed in.

Channels read by machines and cached for everyone -- the sitemap, the feeds, IndexNow, the landing
pages, the gallery's choices -- never carry an invite-only event, whoever is asking: they ask
``public_events`` here, which leaves out all three.
"""

from django.core.exceptions import PermissionDenied
from django.db.models import Q, QuerySet
from django.http import Http404

from accounts import roles


def public_events_q(through: str = "") -> Q:
    """What makes an event public: approved, and neither deleted, hidden nor invite-only. ``through``
    reaches the event over a relation, as ``"competition__"`` does from a registration."""
    from calendar_app.models import Competition

    return Q(
        **{
            f"{through}status": Competition.Status.APPROVED,
            f"{through}is_deleted": False,
            f"{through}is_hidden": False,
            f"{through}invite_only": False,
        }
    )


def public_events() -> QuerySet:
    """The events every channel may carry for anybody, unordered."""
    from calendar_app.models import Competition

    return Competition.objects.filter(public_events_q())


def is_public(competition) -> bool:
    """``public_events_q`` for one event in hand."""
    return (
        competition.status == competition.Status.APPROVED
        and not competition.is_deleted
        and not competition.is_hidden
        and not competition.invite_only
    )


def manages(user, competition) -> bool:
    """Whether ``user`` may manage this event: admins and up, or its author while an organizer."""
    if roles.at_least(user, roles.MANAGE_ALL_EVENTS):
        return True
    return roles.at_least(user, roles.PUBLISH_EVENTS) and user.pk == competition.submitted_by_id


def can_manage_or_own(user, competition) -> bool:
    """A manager of the event, or its author whatever their role and its status (FR-EVT-002): who
    edits, deletes and resubmits it -- even a participant their own rejected event (#200) -- holds
    its upload token and keeps its photo albums."""
    if manages(user, competition):
        return True
    return user.is_authenticated and user.pk == competition.submitted_by_id


def can_delete(user, competition) -> bool:
    """Who may delete the event: who may edit it (``can_manage_or_own``) while it is ahead or on; once it is over,
    admins and up alone -- its riders' protocols, results and photos stay theirs (the maintainer, 2026-12-22)."""
    if not can_manage_or_own(user, competition):
        return False
    return roles.at_least(user, roles.DELETE_PAST_EVENTS) or not competition.is_over


def moves_over_event_ahead(user, was_over: bool, competition) -> bool:
    """Whether an edit by ``user`` below an admin made an event that was over one ahead again -- its days or its place
    moved --: refused, or its author could delete it after all (``can_delete``, FR-015)."""
    return was_over and not competition.is_over and not roles.at_least(user, roles.DELETE_PAST_EVENTS)


class OverEventMovedAheadError(Exception):
    """An edit ``moves_over_event_ahead`` refuses, raised to undo what its save had begun."""


def _let_in(user) -> Q:
    """Events this signed-in user was let into: by opening the link, or by being registered -- they, or
    somebody they look after, without an account or with one (the maintainer, 2026-12-24).

    A registration counts because an event can turn invite-only after people signed up for it while
    it was public, and its own riders must not lose the page of the race they are entered in. Nor must
    the mentor of a person without an account, who may have taken them over from the one who entered them.
    """
    from calendar_app.models import CompetitionInvite
    from registrations.models import CompetitionRegistration

    invited = CompetitionInvite.objects.filter(user=user).values("competition_id")
    managed = Q(user__managers__manager=user, user__managers__accepted_at__isnull=False)
    registered = CompetitionRegistration.objects.filter(
        Q(user=user) | Q(virtual_member__owner=user) | managed, is_rejected=False
    ).values("competition_id")
    return Q(pk__in=invited) | Q(pk__in=registered)


def is_invited(user, competition) -> bool:
    from calendar_app.models import Competition

    return bool(user.is_authenticated and Competition.objects.filter(_let_in(user), pk=competition.pk).exists())


def can_see(user, competition) -> bool:
    """Whether ``user`` may see this published event's own page, and everything hung off it."""
    if competition.is_hidden and not can_manage_or_own(user, competition):
        return False
    if competition.invite_only and not (manages(user, competition) or is_invited(user, competition)):
        return False
    return True


def own_copy(user, competition) -> bool:
    """Whether ``user`` made this copy of someone else's event (calendar_app.repeat): another moderator reviews it.

    Any organizer approves any event, so the maker's own look would be a formality (the maintainer, 2026-12-08)."""
    return bool(competition.repeated_from_id) and getattr(user, "pk", None) == competition.submitted_by_id


def moderates(user, competition) -> bool:
    """Whether ``user`` reviews this event as a moderator.

    Any organizer moderates, but an invite-only event is for the people who may edit it, and one an
    admin hid for the admins and its author -- so what waits in it only admins and up review. Nobody
    reviews their own copy of someone else's event.
    """
    if own_copy(user, competition):
        return False
    if competition.invite_only or competition.is_hidden:
        return roles.at_least(user, roles.MANAGE_ALL_EVENTS)
    return roles.at_least(user, roles.MODERATE_EVENTS)


def awaiting_review(user, events) -> list:
    """The events of ``events`` waiting for review that ``user`` can act on: the moderation queue and
    the count above every page. An organizer meets neither an invite-only or a hidden event, which an
    admin reviews, nor one on geography still under review, which only someone who may approve that
    geography can approve -- an organizer would only meet LocationPendingError. Nobody meets their own
    copy of someone else's event, which another moderator reviews."""
    from locations.models import geography_above_is_approved, pending_place_paths

    if roles.at_least(user, roles.APPROVE_PLACES):
        return [comp for comp in events if not own_copy(user, comp)]
    pending = pending_place_paths()
    return [comp for comp in events if moderates(user, comp) and geography_above_is_approved(comp.location, pending)]


def can_review(user, competition) -> bool:
    """Whether ``user`` may see an event awaiting review: its author, or a moderator."""
    if user.is_authenticated and user.pk == competition.submitted_by_id:
        return True
    return moderates(user, competition)


def can_open(user, competition) -> bool:
    """Whether ``user`` may open this event's own page, and its calendar file (issue #398).

    A not-yet-approved event is its author's and its moderators' -- so they can track a submission and
    read a rejection reason -- a published one whoever can see it, a deleted one nobody's.
    """
    from calendar_app.models import Competition

    if competition.is_deleted:
        return False
    if competition.status != Competition.Status.APPROVED:
        return can_review(user, competition)
    return can_see(user, competition)


def refusal(user, competition) -> Exception:
    """What to raise where ``user`` may not do what they ask under this event: a 403, or -- an event they may neither
    open nor edit -- the 404 a missing one gets, never saying that it exists (constitution X)."""
    return PermissionDenied() if can_open(user, competition) or can_manage_or_own(user, competition) else Http404()


def listed_events(user) -> QuerySet:
    """The published events ``user`` may see in a listing."""
    from calendar_app.models import Competition

    return listed_for(Competition.objects.filter(status=Competition.Status.APPROVED, is_deleted=False), user)


def listed_for(qs: QuerySet, user) -> QuerySet:
    """The published events in ``qs`` that ``user`` may see in a listing."""
    if roles.at_least(user, roles.MANAGE_ALL_EVENTS):
        return qs
    qs = qs.filter(is_hidden=False)
    let_in = Q(invite_only=False)
    if user.is_authenticated:
        let_in |= _let_in(user)
        if roles.at_least(user, roles.PUBLISH_EVENTS):
            let_in |= Q(submitted_by=user)
    return qs.filter(let_in)
