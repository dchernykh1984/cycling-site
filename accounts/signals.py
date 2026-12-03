from allauth.account.signals import email_confirmed
from allauth.socialaccount.models import SocialAccount
from django.conf import settings
from django.contrib.auth.models import Group
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from accounts.models import User

ROLE_GROUP_MAP: dict[str, str] = {
    User.Role.PARTICIPANT: "Participants",
    User.Role.ORGANIZER: "Organizers",
    User.Role.ADMIN: "Admins",
    User.Role.OWNER: "Owners",
}


@receiver(email_confirmed)
def assign_participant_on_email_confirmed(sender, request, email_address, **kwargs):
    user = email_address.user
    if user.role == User.Role.GUEST:
        user.role = User.Role.PARTICIPANT
        user.save(update_fields=["role"])  # post_save triggers _sync_user_group


@receiver(post_save, sender=User)
def sync_role_to_group(sender, instance, **kwargs):
    _sync_user_group(instance)


def _sync_user_group(user: User) -> None:
    target_group_name = ROLE_GROUP_MAP.get(user.role)
    managed_group_names = set(ROLE_GROUP_MAP.values())
    current_managed = set(user.groups.filter(name__in=managed_group_names).values_list("name", flat=True))

    stale = current_managed - ({target_group_name} if target_group_name else set())
    if stale:
        user.groups.remove(*Group.objects.filter(name__in=stale))

    if target_group_name and target_group_name not in current_managed:
        group, _ = Group.objects.get_or_create(name=target_group_name)
        user.groups.add(group)


@receiver(pre_save, sender=SocialAccount)
def keep_only_what_the_privacy_page_names(sender, instance, **kwargs):
    """A linked account keeps only the fields ``SOCIALACCOUNT_KEPT_DATA`` names of what its provider sent: allauth
    writes the provider's whole answer on linking and again at every sign-in, and each of those is a save."""
    kept = settings.SOCIALACCOUNT_KEPT_DATA.get(instance.provider)
    if kept is not None:
        instance.extra_data = {key: value for key, value in (instance.extra_data or {}).items() if key in kept}
