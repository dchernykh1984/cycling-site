"""Who may do what on the site by role: the one place that compares roles.

Roles are cumulative (specs/site/accounts.md, FR-ACC-001): each holds everything the roles below it
may do, so a rule names the least role it needs. A superuser holds every role -- the owner always is
one (``User.save``) -- wherever ``at_least`` asks; ``role_at_least`` asks about the role alone, as a
few places always have. Whose an object is -- an event's author, a conversation's -- is decided where
the object lives (``calendar_app.visibility``, ``assistant.conversations``), on top of these.
``tests/test_role_matrix.py`` pins what every kind of visitor may do.

In a template: ``{% load roles %}`` and ``user|at_least:ROLES.MODERATE_EVENTS`` or
``user|role_at_least:ROLES.Role.PARTICIPANT``; every page has ``ROLES``.
"""

from __future__ import annotations

import copy

from django.db.models import Q
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

from accounts.models import User

Role = User.Role

#: What each role is for, in a line beside its name on the profile and on the role request: a name alone
#: leaves a reader guessing, and a parent asked for the site owner's role to look after a child. Each line
#: says what the rules below give the role, in short.
DESCRIPTIONS: dict[str, Promise] = {
    Role.GUEST: _("E-mail not confirmed yet: can only look around the site."),
    Role.PARTICIPANT: _(
        "Enters races -- themselves, children, athletes -- and adds events, published after moderation."
    ),
    Role.ORGANIZER: _("Publishes their events at once, runs their registration and checks other people's events."),
    Role.ADMIN: _("Looks after all content: events, news, articles, places and the gallery."),
    Role.OWNER: _("Runs the site: all an administrator does, plus the home page, the partners and statistics."),
}

# The least role for each rule the site checks in more than one place, so that one line moves it.

# Events (specs/site/events.md, FR-EVT-002).
PUBLISH_EVENTS = Role.ORGANIZER  # publish at once, switch registration on, manage one's own events
MODERATE_EVENTS = Role.ORGANIZER  # approve or reject anybody's event
MANAGE_ALL_EVENTS = Role.ADMIN  # every event: hidden, invite-only, reported, deleted
# delete an event that is over: its riders' protocols, results and photos stay (specs/716-invite-only-virtual-rides)
DELETE_PAST_EVENTS = Role.ADMIN
# repeat someone else's public event that others may repeat (calendar_app.repeat; the maintainer, 2026-12-07)
REPEAT_EVENTS = Role.PARTICIPANT
# make copies of other members' events past settings.REPEATS_PARTICIPANT_DAILY in a day (calendar_app.repeat)
REPEATS_UNCAPPED = Role.ORGANIZER
MARK_TOP_EVENTS = Role.ADMIN
OPEN_DISCORD_ROOMS = Role.ORGANIZER  # a virtual race's room takes one of the server's 500 channels (trainer.discord)
WATCH_ANY_RIDER = Role.ADMIN  # any rider seen on the virtual ride's road, through their eyes (live.watchable_by)
EVENT_FILES_UNCAPPED = Role.ORGANIZER  # an event's files past EVENT_FILES_PARTICIPANT_MAX_MB (calendar_app.files)
EVENT_ASSISTANT = Role.ORGANIZER  # it spends the site's key (specs/353-event-assistant, decision 27)
TIMING_CONFIG = Role.ORGANIZER  # an event's FinishProtocolGenerator config, to those who hold its token too
SEE_ANY_CONVERSATION = Role.ADMIN  # an assistant conversation somebody else started

# What the site writes for everybody (specs/site/news-and-knowledge.md).
MANAGE_NEWS = Role.ADMIN  # write, edit, hide and delete news, take submitted news, delete comments
MANAGE_KNOWLEDGE = Role.ADMIN  # the same for knowledge articles
SUBMIT_KNOWLEDGE = Role.PARTICIPANT  # a draft article that waits for review
COMMENT = Role.PARTICIPANT

# Places (specs/site/locations.md). Approving geography is a rung above moderating events, so that
# approving an event never quietly approves the region and the city proposed with it.
APPROVE_PLACES = Role.ADMIN  # approve or reject a proposed place, see hidden ones, use a pending one
ADD_PLACES = Role.ORGANIZER  # a venue published at once; a region or a city proposed
PROPOSE_PLACES = Role.PARTICIPANT

# The gallery is curated: the people who run the site fill it, everybody else looks.
MANAGE_GALLERY = Role.ADMIN
MANAGE_RATINGS = Role.ADMIN  # the participants' rating: its groups of disciplines and its age groups
# Training (issue #712): the site's ready workouts -- the owner adds, edits and hides them; a member's own training is
# theirs and their mentor's alone, by no role (training.access)
EDIT_READY_WORKOUTS = Role.OWNER
# a workout's steps filled in from their words (training.assistant): it spends the site's key, so a participant has
# settings.WORKOUT_ASSISTANT_PARTICIPANT_DAILY requests a day (the maintainer, 2026-12-26)
WORKOUT_ASSISTANT = Role.PARTICIPANT
WORKOUT_ASSISTANT_UNCAPPED = Role.ORGANIZER
EDIT_HOME_PAGE = Role.OWNER
MANAGE_PARTNERS = Role.OWNER  # the partners' logos at the foot of every page

# The site's own statistics (stats/, issue #184): the owners read them. The pages the people who run
# the site open are their work, not readers' visits: counted apart, as the team's activity.
SEE_SITE_STATS = Role.OWNER
# Which account the site's own agents post through (issue #436): the owners mark it.
MARK_SERVICE_ACCOUNTS = Role.OWNER
COUNTED_AS_TEAM = Role.ADMIN

# People without accounts a member adds and enters for starts (issue #438), at most this many by the
# member's role; from admins up, any number. A member below the least role here adds nobody, and the
# people beyond a limit sign up and ask to be managed through the member's link.
VIRTUAL_MEMBERS_UNLIMITED = Role.ADMIN
VIRTUAL_MEMBER_LIMITS = ((Role.ORGANIZER, 1000), (Role.PARTICIPANT, 100))


def rank(user) -> int:
    """Where ``user`` stands in ``User.ROLE_HIERARCHY``: -1 for a visitor, or for whatever is not a
    member at all (an event's upload token stands for the event)."""
    if not getattr(user, "is_authenticated", False) or not hasattr(user, "get_role_rank"):
        return -1
    return user.get_role_rank()


def role_at_least(user, role: str) -> bool:
    """Whether ``user``'s role is ``role`` or above, a superuser or not."""
    return rank(user) >= User.ROLE_HIERARCHY.index(role)


def at_least(user, role: str) -> bool:
    """Whether ``user`` holds ``role`` or above; a superuser holds every role."""
    return bool(getattr(user, "is_superuser", False)) or role_at_least(user, role)


def holding(role: str) -> Q:
    """The members ``at_least`` says hold ``role``, as a filter for a query of users."""
    return Q(role__in=User.ROLE_HIERARCHY[User.ROLE_HIERARCHY.index(role) :]) | Q(is_superuser=True)


def virtual_members_limit(user) -> int | None:
    """How many people without accounts ``user`` may add: None for any number, 0 for nobody."""
    if at_least(user, VIRTUAL_MEMBERS_UNLIMITED):
        return None
    return next((limit for role, limit in VIRTUAL_MEMBER_LIMITS if role_at_least(user, role)), 0)


def can_assign_role(editor, role: str) -> bool:
    """Whether ``editor`` may give somebody ``role``: up to their own, from an organizer up. A
    participant comes with a confirmed address, so only an admin or above gives it by hand."""
    if role not in User.ROLE_HIERARCHY:
        return False
    if getattr(editor, "is_superuser", False):
        return True
    if not role_at_least(editor, Role.ORGANIZER):
        return False
    return role_at_least(editor, Role.ADMIN if role == Role.PARTICIPANT else role)


def role_change_refusal(editor, target, role: str, *, active: bool = True) -> str:
    """Why ``editor`` may not give ``target`` (None for a new account) ``role``, or switch them off with it (not
    ``active``); empty when they may."""
    if target is not None and not can_manage_user(editor, target):
        return "You don't have permission to edit this user's role."
    if not can_assign_role(editor, role):
        return "You don't have permission to assign this role."
    if target is not None and role != Role.OWNER and _is_last_owner(target):
        return "The site's last owner keeps the role: make somebody else an owner first."
    return leaving_refusal([target]) if target is not None and not active else ""


def leaving_refusal(leaving) -> str:
    """Why the accounts ``leaving`` may not all go, deleted or switched off; empty when they may. The site without them
    would have nobody to give an owner's role: its last owner, or the superuser the server made before there was one, is
    among them."""
    makers = set(_who_makes_owners().values_list("pk", flat=True))
    if makers and makers <= {user.pk for user in leaving}:
        return "The site's last owner stays: make somebody else an owner first."
    return ""


def _who_makes_owners():
    return User.objects.filter(Q(role=Role.OWNER) | Q(is_superuser=True), is_active=True)


def _is_last_owner(user) -> bool:
    """Whether nobody else who can sign in may give an owner's role back: only the server could, once it is gone."""
    return user.role == Role.OWNER and not _who_makes_owners().exclude(pk=user.pk).exists()


def can_manage_user(editor, target) -> bool:
    """Whether ``editor`` may change ``target``'s account: anybody at or below their own role, from an
    organizer up."""
    if getattr(editor, "is_superuser", False):
        return True
    return role_at_least(editor, Role.ORGANIZER) and rank(editor) >= rank(target)


def member_powers(user):
    """The member as the desktop app's token lets them act (issue #618, FR-DSK-010): with a participant's powers at
    most -- no organizer's, no admin's, no superuser's -- whatever their role, which stays theirs on the site. A copy
    for the request alone: it refuses to be saved, so the role it holds never reaches the database."""
    if not role_at_least(user, Role.ORGANIZER) and not getattr(user, "is_superuser", False):
        return user
    stand_in = copy.copy(user)
    stand_in.role, stand_in.is_superuser, stand_in.is_staff = Role.PARTICIPANT, False, False

    def refuse(*args, **kwargs):
        raise RuntimeError("an app token's stand-in for a member is never saved")

    stand_in.save = refuse
    return stand_in
