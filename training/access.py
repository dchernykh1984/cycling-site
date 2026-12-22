"""Whose training a reader sees and changes (FR-712-002): the member themself, and their mentor -- a member who
manages them with their consent, an accepted link (``accounts.managing``). Nobody else, whatever their role: admins
and owners read no member's training. A member's training the reader may not see answers as missing (constitution X).
"""

from __future__ import annotations

from django.http import Http404

from accounts.managing import acts_for, member_ids
from accounts.models import User


def can_see(reader, member_id: int | None) -> bool:
    """Whether ``reader`` may read and change the training of the member with this id."""
    if member_id is None or not reader.is_authenticated:
        return False
    return reader.pk == member_id or acts_for(reader, member_id)


def member_for(reader, member_id: int | None) -> User:
    """The member whose training the reader means: themself when no id is given, else a member they mentor; a member
    they may not see raises 404, never saying the member exists."""
    if not reader.is_authenticated:
        raise Http404
    if member_id is None or member_id == reader.pk:
        return reader
    if not acts_for(reader, member_id):
        raise Http404
    return User.objects.get(pk=member_id)


def mentees(reader) -> list[User]:
    """The members whose training the reader may handle besides their own, by name."""
    ids = member_ids(reader)
    return list(User.objects.filter(pk__in=ids).order_by("last_name", "first_name", "pk")) if ids else []
