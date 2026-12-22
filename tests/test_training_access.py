"""Whose training a reader sees (FR-712-002): the member and their mentor, nobody else -- admins and owners included."""

import pytest
from django.contrib.auth.models import AnonymousUser
from django.http import Http404
from django.utils import timezone

from accounts.models import ManagedMember, User
from training import access


def _user(name, role=User.Role.PARTICIPANT):
    user = User.objects.create_user(username=name, email=f"{name}@example.com", password="x")
    user.role = role
    user.save()
    return user


@pytest.mark.django_db
def test_the_member_and_their_mentor_see_the_training_and_no_one_else():
    member, mentor, admin, owner = _user("m"), _user("c"), _user("a", User.Role.ADMIN), _user("o", User.Role.OWNER)
    waiting = _user("w")
    ManagedMember.objects.create(manager=mentor, member=member, accepted_at=timezone.now())
    ManagedMember.objects.create(manager=waiting, member=member)  # a request not yet accepted
    assert access.can_see(member, member.pk) and access.can_see(mentor, member.pk)
    for stranger in (admin, owner, waiting, AnonymousUser()):
        assert not access.can_see(stranger, member.pk)
        with pytest.raises(Http404):
            access.member_for(stranger, member.pk)
    assert access.member_for(mentor, member.pk) == member and access.member_for(member, None) == member
    assert access.mentees(mentor) == [member] and access.mentees(waiting) == []


@pytest.mark.django_db
def test_an_ended_mentorship_ends_the_access_at_once():
    member, mentor = _user("m"), _user("c")
    link = ManagedMember.objects.create(manager=mentor, member=member, accepted_at=timezone.now())
    assert access.can_see(mentor, member.pk)
    link.delete()
    assert not access.can_see(mentor, member.pk)
