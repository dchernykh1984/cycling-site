import datetime
import uuid
from typing import ClassVar

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _


def default_skin() -> str:
    return settings.DEFAULT_SKIN


#: The earliest year of birth taken anywhere: the registration form's year field begins there too.
FIRST_BIRTH_YEAR = 1900


def validate_birth_date(value: datetime.date | None) -> None:
    """A date of birth from 1900 to today: one in the future was taken, and age categories read it."""
    if value is not None and not (value.year >= FIRST_BIRTH_YEAR and value <= timezone.localdate()):
        raise ValidationError(_("Enter a date of birth between 1900 and today."), code="birth_date")


def validate_birth_year(value: int | None) -> None:
    """The year field's upper end, today's year when the form is sent -- not the year the server started."""
    if value is not None and value > timezone.localdate().year:
        raise ValidationError(_("Enter a year of birth between 1900 and this year."), code="birth_year")


class User(AbstractUser):  # type: ignore[django-manager-missing]
    class Role(models.TextChoices):
        # Translated because the profile now names every role to the reader; the owner
        # notifications force English back when they build their body.
        GUEST = "guest", _("Guest")
        PARTICIPANT = "participant", _("Participant")
        # Named for what they are on this site: "Owner" alone was read as the owner of a child's account
        ORGANIZER = "organizer", _("Event organizer")
        ADMIN = "admin", _("Site administrator")
        OWNER = "owner", _("Site owner")

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.GUEST,
        db_index=True,
    )

    class Gender(models.TextChoices):
        MALE = "M", _("Male")
        FEMALE = "F", _("Female")

    # The key of a skin under skins/ (cycling_site/skins.py); the folders are the choices.
    theme = models.CharField(max_length=32, default=default_skin)
    preferred_language = models.CharField(
        max_length=10,
        blank=True,
        default="",
        choices=[("", "Auto"), *settings.LANGUAGES],
    )

    gender = models.CharField(max_length=1, choices=Gender.choices, blank=True, default="")
    api_token = models.UUIDField(null=True, blank=True, unique=True, db_index=True)
    birth_date = models.DateField(null=True, blank=True, validators=[validate_birth_date])
    # Default team/city for race registrations, so the registrant doesn't retype them each time.
    team = models.CharField(max_length=100, blank=True, default="")
    city = models.CharField(max_length=100, blank=True, default="")
    # Strava profile link, prefilled into the registration "additional info" field when a
    # competition collects Strava links (used later to match riders to their segment efforts).
    # Capped at the additional_info field's length so the prefilled value always fits.
    strava_link = models.URLField(max_length=100, blank=True, default="")
    # A sports rank or category, or the like, in the member's own words; no registration form takes it
    sports_achievements = models.CharField(max_length=200, blank=True, default="")
    # The account the site's own agents post through (issue #436), marked by an owner: what it posts is
    # nobody's work to judge -- its events carry no organizer's rating
    is_service_account = models.BooleanField(default=False)
    # Saved calendar-filter preferences: exactly the same three filter dimensions the calendar uses,
    # so an opened calendar/list/map defaults to what this user cares about (issue #229). Left empty
    # for everyone by default -- the user opts in from their profile; the free-text ``city`` above is
    # unrelated and untouched. Directions are DisciplineCategory, disciplines their children.
    preferred_directions = models.ManyToManyField(
        "calendar_app.DisciplineCategory", blank=True, related_name="preferring_users"
    )
    preferred_disciplines = models.ManyToManyField(
        "calendar_app.Discipline", blank=True, related_name="preferring_users"
    )
    preferred_locations = models.ManyToManyField("locations.Location", blank=True, related_name="preferring_users")
    # The calendar filter's event type, kept like the rest of it (issue #322).
    preferred_event_types: models.ManyToManyField = models.ManyToManyField(
        "calendar_app.EventType", blank=True, related_name="preferring_users"
    )
    # Save the calendar filter into the preferences whenever it changes, instead of on request.
    autosave_filters = models.BooleanField(default=False)
    # Setup hints (issue #319) this member asked never to see again. A list of hint keys rather than a
    # flag, so turning one reminder off does not silence the next one.
    dismissed_hints = models.JSONField(default=list, blank=True)
    # Repeating (issue #613, calendar_app.repeat): others repeat none of the member's events while it is on -- read
    # where an event's own box is, never written onto the events -- and a mail when someone else's copy of one of
    # their events is published. Off by default, the database's too (specs/site/operations.md).
    forbid_repeats = models.BooleanField(default=False, db_default=False)
    repeat_mail = models.BooleanField(default=False, db_default=False)
    # Skins this member has been drawn in since one was first offered (cycling_site/skins.py): a skin
    # on offer is asked only of those who have not been in it.
    tried_skins = models.JSONField(default=list, blank=True)
    # How the member left the cabinet's sections (accounts.cabinet): a section's key -> open, kept only where it
    # differs from the section's own default. Its default is the database's too: the release before, still serving
    # while the migration runs, makes members without naming the column (specs/site/operations.md).
    cabinet_sections = models.JSONField(default=dict, db_default={}, blank=True)
    # How the member likes Training shown (training.display): what they chose there, the rest being its defaults
    training_display = models.JSONField(default=dict, db_default={}, blank=True)
    # Timestamp of the last rate-limited outgoing mail action (confirmation email at
    # signup/resend and the contact-owners message). Shared cooldown across all of them.
    last_mail_action_at = models.DateTimeField(null=True, blank=True)
    # When the member agreed to the privacy policy: on the sign-up form, or -- an account a provider
    # made (Google, GitHub, Strava) has no form -- on the page its first sign-in is sent to while
    # ``privacy_consent_pending`` (issue #438). Members from before the question were never asked.
    privacy_accepted_at = models.DateTimeField(null=True, blank=True)
    privacy_consent_pending = models.BooleanField(default=False)
    # When the member confirmed they may handle the personal data of the people without accounts they
    # add (issue #438): once, never taken back; until then they add nobody.
    virtual_members_consent_at = models.DateTimeField(null=True, blank=True)

    ROLE_HIERARCHY: ClassVar[list[str]] = [
        Role.GUEST,
        Role.PARTICIPANT,
        Role.ORGANIZER,
        Role.ADMIN,
        Role.OWNER,
    ]

    class Meta:
        verbose_name = "user"
        verbose_name_plural = "users"

    def get_role_rank(self) -> int:
        try:
            return self.ROLE_HIERARCHY.index(self.role)
        except ValueError:
            return 0

    def has_email_address(self) -> bool:
        """Whether any address is on file, on the user row or as an allauth email record."""
        from allauth.account.models import EmailAddress

        return bool(self.email) or EmailAddress.objects.filter(user=self).exists()

    def accept_privacy(self) -> None:
        """The member's yes to the privacy policy (issue #438): on the sign-up form, or at the first
        sign-in of an account a provider made."""
        self.privacy_accepted_at = timezone.now()
        self.privacy_consent_pending = False
        self.save(update_fields=["privacy_accepted_at", "privacy_consent_pending"])

    def can_sign_in_with_password(self) -> bool:
        """Whether this account can actually be signed in to with a password.

        Both halves are required: sign-in here is by email address, so a usable password on an
        account that has no address (as a Strava-only signup can be) is not a way in. The profile's
        card of connected services and the guard against disconnecting the last provider both depend on
        this, so the rule lives in one place.
        """
        return self.has_email_address() and self.has_usable_password()

    @property
    def public_display_name(self) -> str:
        """A name safe to show on public pages: the full name, or a neutral label.

        Falls back to a generic label (never the email, which is usually the login and PII) so
        leaving a comment on a public page can't expose the author's address.
        """
        return self.get_full_name() or gettext("Participant")

    def save(self, *args, **kwargs) -> None:
        if self.role == self.Role.OWNER:
            self.is_staff = True
            self.is_superuser = True
        elif self.is_staff or self.is_superuser:
            if User.objects.filter(pk=self.pk, role=self.Role.OWNER).exists():
                self.is_staff = self.is_superuser = False  # an owner no more: the marks go with the role
        written = kwargs.get("update_fields")
        if self.role == self.Role.GUEST and self.api_token and (written is None or "role" in written):
            if User.objects.filter(pk=self.pk).exclude(role=self.Role.GUEST).exists():
                self.api_token = None  # lowered to a guest: a guest makes no token, and the one they had goes
                if written is not None:
                    kwargs["update_fields"] = {*written, "api_token"}
        super().save(*args, **kwargs)


class ManagerInvite(models.Model):
    """A member's link for the people whose registrations and photos they will manage (issue #315).

    One per member: a new link replaces the key, so a leaked one stops working, and a link lasts
    a month, so a forgotten one stops letting people ask. Whoever opens it is asked, never added:
    their consent makes a waiting request the member then accepts or rejects.
    """

    LIFETIME = datetime.timedelta(days=30)

    manager = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="manager_invite")
    key = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self) -> str:
        return f"invite of {self.manager_id}"

    @property
    def expires_at(self) -> datetime.datetime:
        return self.created_at + self.LIFETIME

    def is_valid(self) -> bool:
        return timezone.now() < self.expires_at


class ManagedMember(models.Model):
    """One member's consent to another managing their registrations and event photos (issue #315).

    ``accepted_at`` is empty while the request waits for the manager. Rejecting or ending it, from
    either side, deletes the row: nothing of the right is left behind.
    """

    manager = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="managed_members")
    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="managers")
    created_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    # whether the member was told the manager handles their training too (issue #712, FR-712-004): every link the
    # release found starts untold, requests still waiting included -- their consent never named training -- and a later
    # one's consent page names it
    training_told = models.BooleanField(default=True)

    class Meta:
        constraints: ClassVar[list] = [
            models.UniqueConstraint(fields=["manager", "member"], name="managed_member_once"),
            models.CheckConstraint(condition=~models.Q(manager=models.F("member")), name="managed_member_not_self"),
        ]

    def __str__(self) -> str:
        return f"{self.manager_id} manages {self.member_id}" + ("" if self.accepted_at else " (waiting)")


#: A person's name as a registration stores it: a person without an account is entered under it.
VIRTUAL_NAME_LENGTH = 100


class VirtualMember(models.Model):
    """A person a member enters for starts and looks after the event photos of, without an account of
    their own (issue #438): a coach's section, a parent's children.

    They exist in their manager's profile alone, nobody else sees them, and they go with the manager's
    account. They carry what a registration form takes from a profile, under the profile's own names,
    so that the form fills itself in from either.
    """

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="virtual_members")
    last_name = models.CharField(max_length=VIRTUAL_NAME_LENGTH)
    first_name = models.CharField(max_length=VIRTUAL_NAME_LENGTH)
    gender = models.CharField(max_length=1, choices=User.Gender.choices)
    birth_date = models.DateField(validators=[validate_birth_date])
    team = models.CharField(max_length=100, blank=True, default="")
    city = models.CharField(max_length=100, blank=True, default="")

    # What a form asking for a Strava link fills itself in from, as a member's profile has it
    strava_link = models.URLField(max_length=100, blank=True, default="")
    # A sports rank or category, or the like, as a member's profile has it; no registration form takes it
    sports_achievements = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        ordering: ClassVar[list[str]] = ["last_name", "first_name", "pk"]

    def __str__(self) -> str:
        return f"{self.last_name} {self.first_name}".strip()


class VirtualMemberTransfer(models.Model):
    """A person without an account handed over (issue #438): the link their manager sends, then the
    request of the account that opened it, waiting for the manager to confirm. Handed to the owner, the
    person goes into an account of their own; handed to a mentor -- another coach, a parent -- they stay
    a person without an account, in that member's list instead.

    One per person: a new link replaces the key and drops a request waiting, so a leaked one stops
    working; a link lasts a week and takes one request. Opening it changes nothing: the account asks
    by a button, and nothing moves until the manager confirms that the account is the one they meant.
    """

    class To(models.TextChoices):
        OWNER = "owner", _("The owner, into their own account")
        MENTOR = "mentor", _("Another mentor, as a person without an account")

    LIFETIME = datetime.timedelta(days=7)

    person = models.OneToOneField(VirtualMember, on_delete=models.CASCADE, related_name="transfer")
    key = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(default=timezone.now)
    # The account that asked through the link, and whether it lets the manager go on managing it
    claimed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    claimed_at = models.DateTimeField(null=True, blank=True)
    keep_manager = models.BooleanField(default=False)
    to = models.CharField(max_length=6, choices=To.choices, default=To.OWNER)

    def __str__(self) -> str:
        return f"transfer of v{self.person_id}" + (f" to {self.claimed_by_id}" if self.claimed_by_id else "")

    @property
    def to_mentor(self) -> bool:
        return self.to == self.To.MENTOR

    @property
    def expires_at(self) -> datetime.datetime:
        return self.created_at + self.LIFETIME

    def is_live(self) -> bool:
        """Whether the link still takes a request: within its week, and nobody has asked through it."""
        return self.claimed_by_id is None and timezone.now() < self.expires_at
