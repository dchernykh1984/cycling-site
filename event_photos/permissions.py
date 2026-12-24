"""Who sees and does what with event photos; the pages and the API both ask here."""

from django.db.models import Q
from django.utils.translation import gettext_noop

from accounts import managing, virtual_members
from accounts.models import VirtualMember
from calendar_app.models import Competition
from calendar_app.visibility import can_manage_or_own, can_see
from event_photos import actions


def can_see_event(user, competition: Competition) -> bool:
    """A published event's photos are for whoever sees it; one still under review shows them to its albums' managers,
    who add them meanwhile."""
    if competition.is_deleted:
        return False
    if competition.status != Competition.Status.APPROVED:
        return can_manage_albums(user, competition)
    return can_see(user, competition)


def can_manage_albums(user, competition: Competition) -> bool:
    """The event's creator, whatever their role, or an admin adds and refreshes its albums; a deleted event's nobody."""
    return not competition.is_deleted and can_manage_or_own(user, competition)


def can_represent(user, registration) -> bool:
    """Whether ``user`` manages the registrations and photos of the person the registration is: an
    account's, by a consent the member gave and the manager accepted (issue #315), or a person's
    without one, whom ``user`` added (issue #438) -- never a name or a team."""
    if registration.virtual_member_id:
        return virtual_members.added_by(user, registration.virtual_member_id)
    return bool(registration.user_id) and managing.acts_for(user, registration.user_id)


def looked_after(user) -> Q:
    """The registrations -- and the named bibs -- the member looks after, by their albums and on the map: their
    own, those of the members whose registrations and photos they manage, and those of the people
    without accounts they added."""
    return Q(user=user) | Q(user_id__in=managing.member_ids(user)) | Q(virtual_member__owner=user)


def can_see_registration(user, registration) -> bool:
    """A registration's album: the account it belongs to, its representative, and the event's managers."""
    if not user.is_authenticated:
        return False
    return (
        registration.user_id == user.pk
        or can_represent(user, registration)
        or can_manage_albums(user, registration.competition)
    )


def can_mark(user, registration) -> bool:
    """Only the athlete (the registration's own account) or their representative marks photos."""
    return user.is_authenticated and (registration.user_id == user.pk or can_represent(user, registration))


def can_see_declared(user, declared) -> bool:
    """A bib a member named themselves: they and whoever manages their photos see its album, and no one
    marks it -- naming a bib finds photos, it gives no rights over them. A bib named for a person
    without an account is seen by whoever added them."""
    if not user.is_authenticated:
        return False
    if declared.virtual_member_id:
        return virtual_members.added_by(user, declared.virtual_member_id)
    return declared.user_id == user.pk or managing.acts_for(user, declared.user_id)


def declared_bib_refusal(person, competition) -> str:
    """Why a bib may not be named for ``person`` -- the member themselves, or a person without an
    account they added -- at the event, in English for gettext; empty when it may: at an event with an
    indexed album, while the start lists bound no bib to the person's registration there. Searching the
    photos by a bib stays open to everybody either way."""
    if not actions.has_indexed_album(competition):
        return gettext_noop("This event has no indexed photo album yet.")
    if actions.has_bound_bib(person, competition):
        if isinstance(person, VirtualMember):
            return gettext_noop("The start list already gives this person a bib at this event.")
        return gettext_noop("The start list already gives you a bib at this event.")
    return ""
