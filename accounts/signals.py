from allauth.account.models import EmailAddress
from allauth.account.signals import email_added, email_confirmed, password_reset
from allauth.socialaccount.models import SocialAccount
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.models import Group
from django.db import transaction
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver
from django.utils.translation import gettext
from wagtail.users.models import UserProfile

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


@receiver(email_added)
def drop_the_other_addresses_waiting(sender, user, email_address, **kwargs):
    """A sign-up through a service may leave several addresses to confirm, and allauth drops one of them for the one
    asked for: the profile, and the letter asked for again, went on with another."""
    others = EmailAddress.objects.filter(user=user, verified=False, pk__lt=email_address.pk)  # not one asked for since
    user.refresh_from_db(fields=["email"])  # allauth, dropping one, has written it through another copy of the member
    if others.filter(email=user.email.lower()).exists():
        user.email = ""
        user.save(update_fields=["email"])
    others.delete()


@receiver(password_reset)
def disconnect_everything(sender, request, user, **kwargs):
    """A forgotten password reset by mail lets go whatever was let in before it, as it ends the browsers' sessions: it
    may be reset because somebody else had it (the maintainer, 2026-12-24). A password changed by one who knows it
    leaves them."""
    from tracking import keys
    from trainer import app_tokens

    had_token = user.api_token is not None
    user.api_token = None
    user.save(update_fields=["api_token"])
    if any([had_token, app_tokens.forget(user), keys.forget(user)]):  # a list: each of them runs
        messages.warning(
            request,
            gettext(
                "The desktop app, the tracker phones and the API token were disconnected with the old password: "
                "connect again those you use."
            ),
        )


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


@receiver(post_delete, sender=UserProfile)
def drop_the_admin_s_picture(sender, instance, **kwargs):
    """The picture one of the team put up in the admin goes from the disk with their account, once the deletion holds:
    Wagtail leaves the file, at an address anybody may open."""
    if picture := instance.avatar:
        transaction.on_commit(lambda: picture.storage.delete(picture.name), robust=True)
