import json
import logging
import uuid
from datetime import timedelta
from http import HTTPStatus
from types import SimpleNamespace
from typing import ClassVar

from allauth.account import views as allauth_views
from allauth.account.models import EmailAddress
from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404, HttpResponseBadRequest, HttpResponseForbidden, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext, gettext_lazy, pgettext
from django.views import View
from django.views.generic import FormView, TemplateView

from accounts import cabinet, deletion, managing, roles, service_accounts, transfers, virtual_members
from accounts.access import (
    EMAIL_CONFIRMATION_REQUIRED_MESSAGE,
    ParticipantRequiredMixin,
    needs_email_confirmation,
    redirect_to_profile_for_email_confirmation,
)
from accounts.forms import PrivacyConsentForm
from accounts.models import ManagedMember, User, VirtualMember
from cycling_site.skins import registry
from cycling_site.typed_date import TypedDateField, TypedDateInput

# One minute. Long enough to stop a double click and a button that fires twice, short enough
# that a reader waiting on a confirmation -- which locks them out of the site until it
# arrives -- is not left staring at a disabled button.
_RESEND_COOLDOWN_SECONDS = 60
logger = logging.getLogger(__name__)


def signin_providers() -> list[tuple[str, str]]:
    """``(id, display name)`` for every social provider this site offers, in settings order.

    Read from ``SOCIALACCOUNT_PROVIDERS`` rather than hardcoded, so enabling another provider makes
    it manageable from the profile too instead of silently missing from the card of connected services.
    The display name comes from allauth's own provider class ("GitHub", not "Github").
    """
    from allauth.socialaccount import providers

    result = []
    for provider_id in settings.SOCIALACCOUNT_PROVIDERS:
        provider_class = providers.registry.get_class(provider_id)
        result.append((provider_id, getattr(provider_class, "name", None) or provider_id.capitalize()))
    return result


#: the profile's card of connected services, where connecting and disconnecting one come back to
SERVICES_CARD = cabinet.Section.SERVICES.value


def _ways_in(linked: int, password_ready: bool) -> int:
    # each linked account is a way in of its own, two of one provider too: allauth lets either go while the other stays
    return linked + (1 if password_ready else 0)


def signin_method_count(user) -> int:
    """How many ways into the account there are, as the profile's card counts them, without naming the accounts:
    the setup hint asks it on the site's pages, where naming each costs a lookup of its provider."""
    from allauth.socialaccount.models import SocialAccount

    return _ways_in(SocialAccount.objects.filter(user=user).count(), user.can_sign_in_with_password())


def connected_services(user) -> dict:
    """The profile's card of connected services -- one place to connect every service the site works with (the
    maintainer, 2026-12-05) -- and what its main block needs of signing in by password.

    Each sign-in provider, in settings order, with whose each linked account is (issue #237; the maintainer,
    2026-12-03: a member linked someone else's Strava unseen). Strava's one connection also sends the member's virtual
    rides and races their starred segments (``trainer.strava``): a sign-in from before that, which came without it,
    is told apart (``rides`` False). Then intervals.icu, connected with the member's own key, for a confirmed member
    where the site offers it. Only structural data is returned; the wording lives in the template so it stays
    translatable.
    """
    from allauth.socialaccount.models import SocialAccount
    from allauth.socialaccount.providers.strava.provider import StravaProvider

    from accounts.adapters import linked_account
    from trainer import intervals, strava
    from trainer.models import IntervalsConnection, StravaConnection
    from trainer.services import sending

    linked = list(SocialAccount.objects.filter(user=user).order_by("pk"))
    has_email = user.has_email_address()
    has_password = user.has_usable_password()
    # Both halves are needed for a password to count as a way in. Combined here rather than through
    # can_sign_in_with_password() so the address is looked up once; the model still owns the rule,
    # and the guard against unlinking the last provider applies exactly the same one.
    password_ready = has_email and has_password
    providers = []
    for pid, name in signin_providers():
        providers.append(
            {
                "id": pid,
                "name": name,
                "accounts": [linked_account(account) for account in linked if account.provider == pid],
                "connect_params": settings.SOCIALACCOUNT_CONNECT_AUTH_PARAMS.get(pid, ""),
                # Strava's rides only where the site keeps its grant; else it signs in alone (FR-ACC-007)
                "rides": (
                    StravaConnection.objects.filter(user=user).exists()
                    if pid == StravaProvider.id and strava.available()
                    else None
                ),
            }
        )
    offered = not needs_email_confirmation(user) and intervals.available()
    connection = IntervalsConnection.objects.filter(user=user).first() if offered else None
    method_count = _ways_in(len(linked), password_ready)
    return {
        "has_email": has_email,
        "has_password": has_password,
        "password_ready": password_ready,
        "providers": providers,
        # Strava's own button, the one connection for everything: where the site can keep its tokens
        "strava_connect": strava.available(),
        "intervals": {"offered": offered, "connection": connection},
        # the header's count: a service once, however many of its accounts are linked
        "connected": sum(1 for provider in providers if provider["accounts"]) + (connection is not None),
        # what waits for each service: the rides that go there once connected, on their way, refused, held back
        "sending": sending(user),
        "method_count": method_count,
        # Disconnecting the only remaining method would lock the member out of their own account.
        "can_disconnect": method_count > 1,
        "card": SERVICES_CARD,
        "back": f"{reverse('account_profile')}#{SERVICES_CARD}",
    }


# A message to the owners: generous for a detailed hand-typed one, but it blocks huge payloads.
_MESSAGE_MAX_LENGTH = 5000


class ProfileEditForm(forms.ModelForm):
    class Meta:
        model = User
        field_classes: ClassVar[dict] = {"birth_date": TypedDateField}
        fields: ClassVar[list[str]] = [
            "last_name",
            "first_name",
            "gender",
            "birth_date",
            "city",
            "team",
            "strava_link",
            "sports_achievements",
            # Saved calendar-filter preferences (issue #229). The cascade pickers in the template
            # post the chosen ids as hidden inputs of these names; the widgets are not rendered by
            # Django (MultipleHiddenInput just declares them optional so an empty pick clears them).
            "preferred_directions",
            "preferred_disciplines",
            "preferred_locations",
            "preferred_event_types",
            "autosave_filters",
            # Repeating (issue #613, calendar_app.repeat): others repeat none of the member's events, and a mail when
            # someone else's copy of one is published.
            "forbid_repeats",
            "repeat_mail",
        ]
        widgets: ClassVar[dict] = {
            "birth_date": TypedDateInput(attrs={"autocomplete": "bday"}),  # the member's own: autofill may offer it
            "gender": forms.RadioSelect,
            "preferred_directions": forms.MultipleHiddenInput,
            "preferred_disciplines": forms.MultipleHiddenInput,
            "preferred_locations": forms.MultipleHiddenInput,
            "preferred_event_types": forms.MultipleHiddenInput,
            "autosave_filters": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "forbid_repeats": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "repeat_mail": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def clean_preferred_locations(self):
        """The places as the calendar's filter sends them: a level whole under the one above it says no more and is
        left out (calendar_app.place_filter), so the profile lists them shortly and the calendar opens on a short
        address -- a few hundred places kept whole stretched the profile and broke the calendar (2026-12-04)."""
        from calendar_app.place_filter import filter_to_save, too_many_text
        from locations.models import Location

        places = filter_to_save(
            [place.pk for place in self.cleaned_data.get("preferred_locations") or []], self.instance
        )
        if places is None:
            raise forms.ValidationError(too_many_text())
        return Location.objects.filter(pk__in=places.sent)


def role_ladder(user) -> list[dict]:
    """Every role the site has, weakest first, with the reader's own marked.

    A person cannot see what they are missing -- or what they could give up -- from a single line
    saying "Role: Participant", so the profile shows the whole ladder and where they stand on it.
    """
    return [
        {
            "value": role,
            "label": User.Role(role).label,
            "description": roles.DESCRIPTIONS[role],
            "is_current": role == user.role,
        }
        for role in User.ROLE_HIERARCHY
    ]


def _managing_context(request, user):
    """The profile's two sections on managing registrations and photos (issue #315)."""
    invite = managing.invite_of(user)
    live = invite is not None and invite.is_valid()
    return {
        "invite": invite,
        "no_link": managing.why_no_link(user),
        "invite_url": request.build_absolute_uri(reverse("account_managing_join", kwargs={"key": invite.key}))
        if live
        else "",
        "managers": list(managing.managers(user)),
        # the one-time line that a mentor handles training too (Training, FR-712-004)
        "training_untold": ManagedMember.objects.filter(
            member=user, accepted_at__isnull=False, training_told=False
        ).exists(),
        "waiting": list(managing.waiting(user)),
        "members": list(managing.members(user)),
    }


class VirtualMemberForm(forms.ModelForm):
    """A person without an account, as the member who adds them types them in (issue #438)."""

    class Meta:
        model = VirtualMember
        fields = (
            "last_name",
            "first_name",
            "gender",
            "birth_date",
            "city",
            "team",
            "strava_link",
            "sports_achievements",
        )
        labels: ClassVar[dict] = {
            "last_name": gettext_lazy("Last name"),
            "first_name": gettext_lazy("First name"),
            "gender": gettext_lazy("Gender"),
            "birth_date": gettext_lazy("Date of birth"),
            "team": gettext_lazy("Team"),
            "city": gettext_lazy("City"),
            "strava_link": gettext_lazy("Strava link"),
            "sports_achievements": gettext_lazy("Sports achievements"),
        }
        help_texts: ClassVar[dict] = {"sports_achievements": gettext_lazy("A sports rank or category, or the like")}
        field_classes: ClassVar[dict] = {"birth_date": TypedDateField}

    def __init__(self, *args, owner, **kwargs):
        super().__init__(*args, **kwargs)
        self.owner = owner
        for name, field in self.fields.items():
            field.widget.attrs["class"] = "form-select" if name == "gender" else "form-control"

    def clean(self):
        cleaned = super().clean()
        last, first, born = cleaned.get("last_name"), cleaned.get("first_name"), cleaned.get("birth_date")
        if last and first and born and virtual_members.copy_of(self.owner, last, first, born, but=self.instance.pk):
            raise forms.ValidationError(gettext("You have already added this person."))
        return cleaned

    def save(self, commit=True):
        self.instance.owner = self.owner
        return super().save(commit)


class VirtualFilterForm(forms.Form):
    """The card's span of dates of birth, typed as every date of the profile is; the page filters by it, the
    server never takes it."""

    born_from = TypedDateField(
        required=False, label=gettext_lazy("Born from"), widget=TypedDateInput(attrs={"id": "vm-born-from"})
    )
    born_to = TypedDateField(
        required=False, label=gettext_lazy("Born to"), widget=TypedDateInput(attrs={"id": "vm-born-to"})
    )


def _virtual_context(request, form=None):
    """The profile's card of the people without accounts the reader added (issue #438): only the
    reader's word that they may handle these people's data until they give it, then the people --
    each with ``transfer_link``, the link handing them over -- to a mentor or to the owner -- or the request
    that came through it, and ``transfer_url``, the address to send while the link is live."""
    user = request.user
    consented = virtual_members.consented(user)
    people = list(virtual_members.of(user)) if consented else []
    links = {link.person_id: link for link in transfers.links_of(user)} if people else {}
    for person in people:
        link = links.get(person.pk)
        person.transfer_link = link
        person.transfer_url = (
            request.build_absolute_uri(reverse("account_virtual_claim", kwargs={"key": link.key}))
            if link is not None and link.is_live()
            else ""
        )
    return {
        "consented": consented,
        "people": people,
        "limit": roles.virtual_members_limit(user),
        "room": virtual_members.room(user),
        "form": form or VirtualMemberForm(owner=user),
        "filters": VirtualFilterForm(),
        # The two ways to hand a person over, one button each, the person staying without an account first
        "transfer_kinds": [
            (transfers.To.MENTOR, gettext("Hand over to a mentor")),
            (transfers.To.OWNER, gettext("Hand over to the owner")),
        ],
    }


def _my_submissions(user) -> list:
    """What the member sent the site, in one list (the maintainer, 2026-12-06): their events and their articles and
    news, those still to be seen to first -- waiting, or an event turned down, which may be sent again or deleted; an
    article or a news item turned down has nothing left to do, and goes by its date with the rest (review,
    2026-12-06) --, the newest first within. An event's date is the day it takes place, an article's or a news item's
    the day it was sent, as each list had it."""
    from calendar_app import schedule
    from calendar_app.models import Competition
    from calendar_app.visibility import can_delete, can_open
    from knowledge.models import DraftSubmission

    # the type in the reader's language: the model names its choices in English words, untranslated (review, 2026-12-06)
    draft_types: dict[str, str] = {
        DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE: pgettext("a submission's type", "Knowledge article"),
        DraftSubmission.SubmissionType.NEWS: pgettext("a submission's type", "News item"),
    }
    rows = [
        SimpleNamespace(
            event=event,
            draft=None,
            type_label=gettext("Event"),
            date=event.date_start,
            settled=event.status == Competition.Status.APPROVED and not hasattr(event, "change"),
            # once it is over, only an admin deletes it (specs/716-invite-only-virtual-rides)
            deletable=can_delete(user, event),
            opens=can_open(user, event),  # an invite-only one is shut to its author once they are no organizer
        )
        for event in schedule.attached(
            Competition.objects.filter(submitted_by=user, is_deleted=False).select_related("change")
        )
    ]
    rows += [
        SimpleNamespace(
            event=None,
            draft=draft,
            type_label=draft_types.get(draft.submission_type, draft.get_submission_type_display()),
            date=timezone.localdate(draft.submitted_at),
            settled=draft.status != DraftSubmission.Status.PENDING,
        )
        for draft in DraftSubmission.objects.filter(author=user).select_related("reviewed_by")
    ]
    return sorted(rows, key=lambda row: (row.settled, -row.date.toordinal()))


# The two kinds of people in the profile's one list of those whose registrations and photos the reader handles
WITH_ACCOUNT, WITHOUT_ACCOUNT = "account", "virtual"
# The query that opens the form to add a person on the profile, as the reader's word on their data leads there
ADD_OPEN = "add"


def _people(managing_context, virtual_context) -> dict:
    """The one list of the people whose registrations and photos the reader handles (the maintainer, 2026-12-06):
    the requests waiting for the reader's answer first, as they came, then the members they manage and the people
    without an account they added, by name, each with its kind; and the teams among them, for the list's filter."""
    kinds = {WITH_ACCOUNT: gettext("With an account"), WITHOUT_ACCOUNT: gettext("Without an account")}

    def row(person, kind, waiting=False):
        return SimpleNamespace(
            person=person, kind=kind, kind_label=kinds[kind], virtual=kind == WITHOUT_ACCOUNT, waiting=waiting
        )

    waiting = [row(managed.member, WITH_ACCOUNT, waiting=True) for managed in managing_context["waiting"]]
    rest = [row(managed.member, WITH_ACCOUNT) for managed in managing_context["members"]]
    rest += [row(person, WITHOUT_ACCOUNT) for person in virtual_context["people"]]
    rest.sort(key=lambda r: (r.person.last_name.casefold(), r.person.first_name.casefold(), r.kind, r.person.pk))
    rows = waiting + rest
    return {
        "rows": rows,
        "kinds": list(kinds.items()),
        "teams": sorted({r.person.team for r in rows if r.person.team}, key=str.casefold),
    }


# The profile names this many of a member's preferred places or sports, and counts the rest: a few hundred places,
# one after another, stretched it far down the page (the maintainer, 2026-12-04)
PREFERENCES_NAMED = 5


def _named(names) -> dict:
    """The first PREFERENCES_NAMED of ``names`` and how many more there are."""
    return {"names": names[:PREFERENCES_NAMED], "more": max(0, len(names) - PREFERENCES_NAMED)}


def _preferences_shown(user) -> dict:
    """What the profile says of the member's saved filter: the directions and disciplines, and the places the
    calendar shows events for -- the deepest level of what the filter sends (calendar_app.place_filter), not every level
    ticked."""
    from calendar_app.place_filter import shown_places

    places = shown_places(user.preferred_locations.values_list("pk", flat=True), user)
    sports = [d.name for d in user.preferred_directions.all()] + [d.name for d in user.preferred_disciplines.all()]
    # each name once: the filter keeps a discipline of one name under every direction it is in ("Relay" in 11)
    sports = list(dict.fromkeys(sports))
    return {"preferred_places": _named([place.name for place in places]), "preferred_sports": _named(sports)}


def _my_ratings(user) -> list[tuple]:
    """The member's places in the participants' rating, and those of the people they answer for (issue #436)."""
    from ratings import participants

    snap = participants.snapshot()
    people = participants.of_member(snap, user)
    found = participants.standings_of(snap, [person.key for person in people])
    return [(person, found[person.key]) for person in people if found[person.key]]


class ProfileView(TemplateView):
    template_name = "accounts/profile.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["user"] = self.request.user
        user = self.request.user
        context["SECTIONS"] = cabinet.Section  # each section's key, for {% section_open %} and the page's script
        context["has_verified_email"] = (
            roles.role_at_least(user, User.Role.ORGANIZER)
            or EmailAddress.objects.filter(user=user, verified=True).exists()
        )
        context["email_confirmation_required_message"] = EMAIL_CONFIRMATION_REQUIRED_MESSAGE
        context["services"] = connected_services(user)
        context.update(_preferences_shown(user))
        # allauth drops an unconfirmed address -- a guest's -- as soon as another is asked for, and
        # user.email goes empty until that one is confirmed: the one asked for is shown meanwhile
        waiting = EmailAddress.objects.filter(user=user, verified=False).order_by("pk")
        context["pending_email"] = "" if user.email else (waiting.values_list("email", flat=True).last() or "")
        cooldown_remaining = 0
        sent_at = self.request.user.last_mail_action_at
        if sent_at:
            elapsed = (timezone.now() - sent_at).total_seconds()
            remaining = _RESEND_COOLDOWN_SECONDS - elapsed
            if remaining > 0:
                cooldown_remaining = int(remaining)
        context["resend_cooldown_seconds"] = cooldown_remaining
        # The contact-owners button shares the same timestamp/cooldown (issue #122).
        context["contact_cooldown_seconds"] = cooldown_remaining
        context["roles"] = role_ladder(user)
        if user.is_authenticated and not needs_email_confirmation(user):
            from trainer.records import profile_context

            context["virtual_ride"] = profile_context(user)
            context["managing"] = _managing_context(self.request, user)
            context["virtual"] = _virtual_context(self.request)
            context["people"] = _people(context["managing"], context["virtual"])
            # the form to add a person opens where the reader's word on their data led (VirtualMembersConsentView)
            context["add_open"] = ADD_OPEN in self.request.GET
            if roles.at_least(user, roles.MARK_SERVICE_ACCOUNTS):
                context["service_accounts"] = list(service_accounts.candidates())
            context["my_ratings"] = _my_ratings(user)
        if self.request.user.is_authenticated:
            # Hide registrations whose competition was soft-deleted (issue #161).
            rows = self._registrations_with_actions(self.request.user)
            context["registrations"] = [reg for reg in rows if reg.user_id == user.pk]
            # The entries still worth acting on, nearest race first: everything else is history
            # and belongs in the table below, where it is read rather than edited.
            context["active_registrations"] = sorted(
                (reg for reg in rows if reg.can_edit and reg.competition.is_registration_open(ignore_limit=True)),
                key=lambda reg: reg.competition.date_start,
            )
            context["my_submissions"] = _my_submissions(self.request.user)
        return context

    @staticmethod
    def _registrations_with_actions(user):
        """The reader's own entries, their members' (issue #315) and the people's without accounts they
        added (issue #438), each carrying whether the reader may still edit or cancel it.

        The profile offers the same two buttons as the participant list, so it asks the same two
        questions the edit and delete views ask before they act -- rather than a second rule that
        can drift away from them and offer a button the server then refuses.
        """
        from calendar_app.visibility import listed_events, manages
        from registrations.models import CompetitionRegistration
        from registrations.views import can_self_edit

        member_ids = managing.member_ids(user)
        added_ids = virtual_members.ids(user)
        rows = list(
            CompetitionRegistration.objects.filter(
                Q(user=user) | Q(user_id__in=member_ids) | Q(virtual_member_id__in=added_ids)
            )
            .filter(competition__is_deleted=False)
            # An organizer's rights are decided by the event's submitter, so that row travels with
            # the event -- otherwise the permission check fetches it once per registration.
            .select_related("competition", "competition__submitted_by", "competition__location", "category")
            # By the race, newest first: the reader is looking up how a start went, not when they
            # happened to fill the form in.
            .order_by("-competition__date_start", "-registered_at")
        )
        opening = set(
            listed_events(user).filter(pk__in={reg.competition_id for reg in rows}).values_list("pk", flat=True)
        )
        for reg in rows:
            event = reg.competition
            manager = manages(user, event)
            reg.can_edit = manager or can_self_edit(user, event, reg, member_ids, added_ids)
            reg.opens = manager or event.pk in opening
        return rows


VIRTUAL_RIDES_PER_PAGE = 20


def virtual_rides(request):
    """Every ride the member saved on the virtual ride, newest first, a page at a time: the cabinet's card lists the
    latest few and leads here (the maintainer, 2026-12-08). Found by its route's name, ``q``; demo rides -- power set
    by hand -- only when ``demo`` asks for them."""
    from trainer.models import VirtualRide
    from trainer.records import QUERY_MAX, history, labelled, named

    if needs_email_confirmation(request.user):
        # an unconfirmed account rides as a guest and none of its rides is saved: the cabinet shows it no card of them
        return redirect_to_profile_for_email_confirmation(request)
    query, demo = request.GET.get("q", "")[:QUERY_MAX], request.GET.get("demo") == "1"
    everything = history(request.user)
    shown = everything if demo else everything.exclude(power_source=VirtualRide.PowerSource.DEMO)
    rides = Paginator(named(shown, query), VIRTUAL_RIDES_PER_PAGE).get_page(request.GET.get("page"))
    labelled(rides)
    context = {
        "rides": rides,
        "query": query,
        "demo": demo,
        # an empty page says why: the member has no rides yet, or the filters let none through -- the box's alone when
        # demo rides it leaves out would show
        "any_ride": bool(rides.object_list) or everything.exists(),
        "demo_hidden": not rides.object_list
        and not demo
        and named(everything.filter(power_source=VirtualRide.PowerSource.DEMO), query).exists(),
        "query_max": QUERY_MAX,
        "meta_title": gettext("Virtual rides"),
    }
    return render(request, "accounts/virtual_rides.html", context)


class ProfileEditView(LoginRequiredMixin, View):
    template_name = "accounts/profile_edit.html"

    def _picker_context(self, form) -> dict:
        """Data the cascade preference pickers need: the same option sets the calendar filter uses,
        plus the pre-checked ids taken from the FORM (issue #229). Reading from the bound form (not
        the DB) keeps the user's in-progress selection when an unrelated field fails validation and
        the page is re-rendered, exactly as the plain text fields do."""
        from calendar_app.views import (
            _categories_for_locale,
            _disciplines_for_locale,
            _event_types_for_locale,
        )

        def ids(field_name):
            out = []
            for value in form[field_name].value() or []:
                try:
                    out.append(int(getattr(value, "pk", value)))
                except (TypeError, ValueError):
                    continue
            return out

        return {
            "categories_json": _categories_for_locale(),
            "disciplines_json": _disciplines_for_locale(),
            "pref_direction_ids": ids("preferred_directions"),
            "pref_discipline_ids": ids("preferred_disciplines"),
            "pref_location_ids": ids("preferred_locations"),
            "event_types_json": _event_types_for_locale(),
            "pref_event_type_ids": ids("preferred_event_types"),
        }

    def get(self, request):
        form = ProfileEditForm(instance=request.user)
        return render(request, self.template_name, {"form": form, **self._picker_context(form)})

    def post(self, request):
        form = ProfileEditForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            return redirect("account_profile")
        return render(request, self.template_name, {"form": form, **self._picker_context(form)})


class AccountDeleteView(LoginRequiredMixin, FormView):
    """A member deletes their own account (the maintainer, 2026-12-29), its address confirmed or not: a page that says
    what goes with it and what stays, and asks once more (accounts.deletion)."""

    template_name = "accounts/account_delete.html"
    form_class = deletion.DeleteAccountForm

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "user": self.request.user}

    def get_context_data(self, **kwargs):
        return super().get_context_data(refusal=deletion.refusal(self.request.user), **kwargs)

    def post(self, request, *args, **kwargs):
        if deletion.refusal(request.user):
            return self.get(request, *args, **kwargs)  # the page says why
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        self.request.user.delete()
        logout(self.request)
        messages.success(self.request, gettext("Your account is deleted."))
        return redirect("wagtail_serve", "")  # the home page, in the language the page was read in


class PasswordResetView(allauth_views.PasswordResetView):
    """allauth's, which answers with an error page when the letter cannot be sent. An address without an account gets a
    letter too, so what is said here tells nothing of accounts."""

    def get_success_url(self) -> str:
        # the letter is on its way: the page to come back to is its link's (AccountAdapter)
        return str(self.success_url)

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except Exception:
            logger.exception("Failed to send the password reset email")
            form.add_error(None, gettext("Sorry, we could not send the email right now. Please try again later."))
            return self.form_invalid(form)


class ResendEmailConfirmationView(LoginRequiredMixin, View):
    def post(self, request):
        user = request.user
        if EmailAddress.objects.filter(user=user, verified=True).exists():
            return redirect("account_profile")
        if not user.has_email_address():
            return redirect("account_email")

        now = timezone.now()
        cutoff = now - timedelta(seconds=_RESEND_COOLDOWN_SECONDS)
        previous_sent_at = user.last_mail_action_at
        # Reserve the send slot atomically *before* sending, exactly like ContactOwnersView.
        # A check-then-send-then-save order lets concurrent resends from one guest all pass the
        # stale cooldown check and each fire a confirmation email (TOCTOU). last_mail_action_at
        # is the single controller for all outgoing mail, so reserving it here serializes them.
        reserved = (
            User.objects.filter(pk=user.pk)
            .filter(Q(last_mail_action_at__isnull=True) | Q(last_mail_action_at__lt=cutoff))
            .update(last_mail_action_at=now)
        )
        if not reserved:
            return redirect("account_profile")
        user.last_mail_action_at = now

        # a sign-up through a service may leave several waiting: the letter goes to the one the profile shows
        addresses = EmailAddress.objects
        email_address = (
            addresses.get_primary(user)
            or addresses.get_new(user)
            or addresses.create(user=user, email=user.email, primary=True)
        )
        email_address.send_confirmation(request, signup=False)
        if getattr(request, "letter_failed", False):  # accounts.adapters
            # Release the reserved slot so a transient mail failure does not lock the guest
            # out of resending for the whole cooldown window.
            User.objects.filter(pk=user.pk, last_mail_action_at=now).update(last_mail_action_at=previous_sent_at)
            user.last_mail_action_at = previous_sent_at
        return redirect("account_profile")


class ApiTokenRegenerateView(LoginRequiredMixin, View):
    def post(self, request):
        user = request.user
        if needs_email_confirmation(user):
            return redirect_to_profile_for_email_confirmation(request)
        user.api_token = uuid.uuid4()
        user.save(update_fields=["api_token"])
        return redirect("account_profile")


def _mail_the_owners(request, subject: str, body: str, *, what: str) -> bool:
    """Send one message to the site owners, throttled per user. True when it went out.

    The slot is reserved with a conditional UPDATE *before* the send rather than checked and then
    written: concurrent POSTs from one person would all read the same stale timestamp and each fire
    a mail. Losing that race means being throttled, which is the point.

    On a mail-server failure the reservation is rolled back, so a transient outage does not lock
    somebody out for the whole cooldown, and the caller is told to re-render its form.
    """
    user = request.user
    now = timezone.now()
    cutoff = now - timedelta(seconds=_RESEND_COOLDOWN_SECONDS)
    previous_sent_at = user.last_mail_action_at
    reserved = (
        User.objects.filter(pk=user.pk)
        .filter(Q(last_mail_action_at__isnull=True) | Q(last_mail_action_at__lt=cutoff))
        .update(last_mail_action_at=now)
    )
    if not reserved:
        messages.error(request, gettext("Please wait a few minutes before sending another message."))
        return False
    user.last_mail_action_at = now
    try:
        send_mail(
            # Collapse any whitespace so a value carried into the subject cannot inject headers.
            subject=" ".join(subject.split()),
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[settings.DEFAULT_FROM_EMAIL],
            fail_silently=False,
        )
    except Exception:
        logger.exception("Failed to send %s email for user %s", what, user.pk)
        User.objects.filter(pk=user.pk, last_mail_action_at=now).update(last_mail_action_at=previous_sent_at)
        user.last_mail_action_at = previous_sent_at
        messages.error(request, gettext("Sorry, we could not send your message right now. Please try again later."))
        return False
    return True


class RequestRoleForm(forms.Form):
    """Which role somebody is asking for, and why.

    The choices leave out the role they already hold and include the ones below it: stepping down
    is a real request -- an organizer who has stopped running races would rather not keep the
    buttons that go with it.
    """

    role = forms.ChoiceField(
        choices=(),
        label=gettext_lazy("Role"),
        widget=forms.RadioSelect,
    )
    reason = forms.CharField(
        max_length=_MESSAGE_MAX_LENGTH,
        label=gettext_lazy("Why you need it"),
        help_text=gettext_lazy(
            "Tell us what you plan to do with this role, and how to reach you if we have questions."
        ),
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 6}),
    )

    def __init__(self, *args, current_role: str = "", **kwargs):
        super().__init__(*args, **kwargs)
        # `self.fields` is typed as the base Field, which knows nothing of choices; the local
        # binding is what tells mypy which field this is.
        role_field: forms.ChoiceField = self.fields["role"]  # type: ignore[assignment]
        role_field.choices = [(role, User.Role(role).label) for role in User.ROLE_HIERARCHY if role != current_role]


class RequestRoleView(ParticipantRequiredMixin, View):
    """Ask the owners for a different role.

    Nothing is granted here: the request is an email to the same mailbox the contact form writes
    to, and a human decides. It shares that form's cooldown as well as its mailbox -- one person
    firing off a burst of mail is the thing being throttled, whichever form they use.
    """

    template_name = "accounts/request_role.html"

    def _page(self, request, form):
        # Each choice with the line saying what the role is for, as the profile's ladder shows it
        choices = [(choice, roles.DESCRIPTIONS[choice.data["value"]]) for choice in form["role"]]
        return render(request, self.template_name, {"form": form, "choices": choices})

    def get(self, request):
        return self._page(request, RequestRoleForm(current_role=request.user.role))

    def post(self, request):
        user = request.user
        form = RequestRoleForm(request.POST, current_role=user.role)
        if not form.is_valid():
            return self._page(request, form)
        cd = form.cleaned_data
        # Internal notification, always English -- the owners read it, not the sender, and the role
        # names follow the active language now that the profile shows them.
        with translation.override("en"):
            wanted = User.Role(cd["role"]).label
            body = (
                f"A registered site user asks for a different role.\n\n"
                f"User: {user.get_username()}\n"
                f"Registered email: {user.email}\n"
                f"Current role: {user.get_role_display()}\n"
                f"Requested role: {wanted}\n"
                f"Sent: {timezone.now():%Y-%m-%d %H:%M %Z}\n\n"
                f"Reason:\n{cd['reason']}\n"
            )
        sent = _mail_the_owners(request, f"Role request: {user.get_username()} -> {wanted}", body, what="role-request")
        if not sent:
            return self._page(request, form)
        messages.success(request, gettext("Your request has been sent. We will get back to you."))
        return redirect("account_profile")


class ContactOwnersForm(forms.Form):
    subject = forms.CharField(
        max_length=200,
        label=gettext_lazy("Subject"),
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    message = forms.CharField(
        max_length=_MESSAGE_MAX_LENGTH,
        label=gettext_lazy("Message"),
        help_text=gettext_lazy(
            "Please tell us how to reach you (e.g. email or messenger) and describe your question or problem in detail."
        ),
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 6}),
    )


class ContactOwnersView(ParticipantRequiredMixin, View):
    """Registered users (participant+) can email the site owners (issue #122).

    The message goes to the same mailbox that sends the registration confirmation
    (DEFAULT_FROM_EMAIL) and includes who wrote it, when, and how they registered.
    """

    template_name = "accounts/contact_owners.html"

    def get(self, request):
        return render(request, self.template_name, {"form": ContactOwnersForm()})

    def post(self, request):
        form = ContactOwnersForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form})
        user = request.user
        cd = form.cleaned_data
        # Collapse any whitespace/newlines in the subject so it can't inject email headers.
        subject_line = " ".join(cd["subject"].split())
        # The owner notification is internal and always English (not the sender's UI language).
        with translation.override("en"):
            body = (
                f"New message from a registered site user.\n\n"
                f"User: {user.get_username()}\n"
                f"Registered email: {user.email}\n"
                f"Role: {user.get_role_display()}\n"
                f"Sent: {timezone.now():%Y-%m-%d %H:%M %Z}\n\n"
                f"Subject: {subject_line}\n\n"
                f"Message:\n{cd['message']}\n"
            )
        if not _mail_the_owners(request, f"Site contact: {subject_line}", body, what="contact-owners"):
            return render(request, self.template_name, {"form": form})
        messages.success(request, gettext("Your message has been sent to the site owners."))
        return redirect("account_profile")


class ThemeUpdateView(LoginRequiredMixin, View):
    def post(self, request):
        try:
            data = json.loads(request.body)
        except (json.JSONDecodeError, ValueError):
            return JsonResponse({"error": "invalid JSON"}, status=HTTPStatus.BAD_REQUEST)
        theme = data.get("theme") if isinstance(data, dict) else None
        if not isinstance(theme, str) or theme not in registry():
            return JsonResponse({"error": "invalid theme"}, status=HTTPStatus.BAD_REQUEST)
        request.user.theme = theme
        request.user.save(update_fields=["theme"])
        return JsonResponse({"theme": theme})


def set_language(request):
    """Wrap Django's set_language to also persist preference for authenticated users.

    Django reads the page in `next` in the language the request is in: the reader's stored or
    browser language, since this address has no prefix. A page in another language -- a link from a
    chat -- was not recognised and came back untranslated, so it is read in its own language.
    """
    from urllib.parse import urlsplit

    from django.utils.http import url_has_allowed_host_and_scheme
    from django.utils.translation import check_for_language, get_language_from_path
    from django.views.i18n import set_language as _django_set_language

    # The page Django will translate: `next`, or the referring page when `next` is missing or unsafe.
    page = request.POST.get("next", request.GET.get("next")) or ""
    if not url_has_allowed_host_and_scheme(page, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        page = request.META.get("HTTP_REFERER", "")
    with translation.override(get_language_from_path(urlsplit(page).path) or translation.get_language()):
        response = _django_set_language(request)

    if request.method == "POST" and request.user.is_authenticated:
        lang = request.POST.get("language")
        if lang is not None and (lang == "" or check_for_language(lang)):
            request.user.preferred_language = lang
            request.user.save(update_fields=["preferred_language"])
            if lang == "":
                from django.conf import settings as django_settings

                response.delete_cookie(
                    django_settings.LANGUAGE_COOKIE_NAME,
                    path=django_settings.LANGUAGE_COOKIE_PATH,
                    domain=django_settings.LANGUAGE_COOKIE_DOMAIN,
                    samesite=django_settings.LANGUAGE_COOKIE_SAMESITE,
                )

    return response


class SigninDisconnectView(LoginRequiredMixin, View):
    """The profile's button that unlinks one sign-in account (the maintainer, 2026-12-03): allauth's own form and
    checks -- the account is the member's, and not their last way in -- without its page of radio buttons, where
    "Remove" with none picked did nothing and said nothing. Back to the card either way, saying what happened. A
    Strava account takes its grant for the rides with it: one connection (``trainer.strava``)."""

    def post(self, request):
        from allauth.socialaccount.forms import DisconnectForm

        form = DisconnectForm(request=request, data=request.POST)
        if form.is_valid():
            form.save()  # allauth's message and mail, as from its own page
        else:
            for errors in form.errors.values():
                for error in errors:
                    messages.error(request, error)
        return redirect(f"{reverse('account_profile')}#{SERVICES_CARD}")


class DismissHintView(LoginRequiredMixin, View):
    """Turn one setup reminder off for good (issue #319). Only that one: the next still shows."""

    def post(self, request, key):
        from django.http import Http404
        from django.utils.http import url_has_allowed_host_and_scheme

        from cycling_site.setup_hints import DISMISSIBLE

        if key not in DISMISSIBLE:
            raise Http404
        user = request.user
        if key not in (user.dismissed_hints or []):
            user.dismissed_hints = [*(user.dismissed_hints or []), key]
            user.save(update_fields=["dismissed_hints"])
        nxt = request.POST.get("next", "")
        if not url_has_allowed_host_and_scheme(
            nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        ):
            nxt = "/"
        return redirect(nxt)


class SaveFilterPreferencesView(LoginRequiredMixin, View):
    """Save the calendar filter as it stands into the member's preferences (issue #322).

    Posted by the filter's own "save" button, or on every change when the member asked for that.
    ``scope`` names the filters the page actually has, and only those are written: the map has no
    location filter -- the map is the location -- and saving from it must not wipe the saved places.
    An empty filter inside the scope is saved as empty: that is the state of the search.
    """

    def post(self, request):
        from calendar_app.models import Discipline, DisciplineCategory, EventType
        from calendar_app.place_filter import filter_to_save, too_many_text
        from calendar_app.views import _parse_int_ids

        user = request.user
        scope = set(request.POST.get("scope", "").split(","))

        def chosen(name):
            return _parse_int_ids(request.POST.getlist(name))

        # Places past the limit are not saved, the saved ones kept; the other filters are -- with "always save" on they
        # went with every change, all of them held back by the places of an old link (review, 2026-12-05).
        places = filter_to_save(chosen("location"), user) if "location" in scope else None
        if "event_type" in scope:
            user.preferred_event_types.set(EventType.objects.filter(pk__in=chosen("event_type")))
        if "direction" in scope:
            user.preferred_directions.set(DisciplineCategory.objects.filter(pk__in=chosen("discipline_category")))
            user.preferred_disciplines.set(Discipline.objects.filter(pk__in=chosen("discipline")))
        if places is not None:
            # as the filter sends them, a level whole under the one above left out (calendar_app.place_filter)
            user.preferred_locations.set(places.sent)
        elif "location" in scope:
            # the page's picker takes such a tick back and says so; the page says this
            return JsonResponse({"saved": False, "error": too_many_text()}, status=HTTPStatus.BAD_REQUEST)
        return JsonResponse({"saved": True})


class JoinManagerView(LoginRequiredMixin, View):
    """A member's link for the people they will manage (issue #315): consent by a button, never by opening.

    The page names who asks, what they may do and see, and asks; or says plainly why it cannot --
    a link that is not valid or ran out, one's own, someone who already manages you or whom you
    already asked. A visitor is sent to sign in first and brought back by the mixin. One who has just
    signed up by e-mail stays on the page, told to confirm the address and open the link again: sent
    to the profile, they would lose the link.
    """

    template_name = "accounts/managing_join.html"

    def _page(self, request, invite, outcome):
        context = {"invite": invite, "asked": outcome == managing.ASKED, "refusal": managing.refusal(outcome, invite)}
        response = render(request, self.template_name, context)
        if outcome == managing.INVALID:
            response.status_code = HTTPStatus.NOT_FOUND
        return response

    def get(self, request, key):
        invite = managing.find_invite(key)
        outcome = managing.outcome_for(request.user, invite)
        if outcome == managing.ASKED and needs_email_confirmation(request.user):
            outcome = managing.UNCONFIRMED
        return self._page(request, invite, outcome)

    def post(self, request, key):
        if needs_email_confirmation(request.user):
            return redirect_to_profile_for_email_confirmation(request)
        invite = managing.find_invite(key)
        outcome = managing.ask(request.user, key)
        if outcome != managing.ASKED or invite is None:
            return self._page(request, invite, outcome)
        name = invite.manager.public_display_name
        messages.success(request, gettext("Your request is waiting for %(name)s to accept it.") % {"name": name})
        return redirect(f"{reverse('account_profile')}#{cabinet.Section.MY_MANAGERS.value}")


class ManagingActionView(ParticipantRequiredMixin, View):
    """The buttons of the profile's sections on managing registrations and photos (issue #315).

    Each acts only on the reader's own rows -- their link, the requests waiting for them, the members
    they manage, the people managing them -- so an id in the address can never reach anyone else's.
    """

    action = ""

    def post(self, request, person_id=None):
        user = request.user
        refusal = managing.why_no_link(user) if self.action == "issue" else ""
        if refusal:
            messages.error(request, refusal)
            return redirect(f"{reverse('account_profile')}#{self._section(user)}")
        {
            "issue": lambda: managing.issue_invite(user),
            "delete": lambda: managing.delete_invite(user),
            "accept": lambda: managing.accept(user, person_id),
            "reject": lambda: managing.reject(user, person_id),
            "accept_all": lambda: managing.accept_all(user),
            "reject_all": lambda: managing.reject_all(user),
            "drop": lambda: managing.drop(user, person_id),
            "leave": lambda: managing.leave(user, person_id),
        }[self.action]()
        return redirect(f"{reverse('account_profile')}#{self._section(user)}")

    def _section(self, user) -> str:
        """Where the page comes back (review, 2026-12-06): the link made, above the list it would otherwise scroll
        past; the card's top once it is deleted, where "Create link" is again; the card of the reader's own managers
        while anybody is left in it, else the card above it; the list after an answer or a removal."""
        if self.action == "issue":
            return "managing-link"
        if self.action == "delete":
            return cabinet.Section.MANAGING.value
        if self.action == "leave":
            return (cabinet.Section.MY_MANAGERS if managing.managers(user).exists() else cabinet.Section.MANAGING).value
        return "managed-members"


def _to_virtual_members():
    """The profile's one list of people (the maintainer, 2026-12-06), where an action on a person brings the reader."""
    return f"{reverse('account_profile')}#managed-members"


class PrivacyConsentView(LoginRequiredMixin, FormView):
    """The sign-up form's question, for a member whose account Google, GitHub or Strava made (issue
    #438): at the first sign-in, before any other page (accounts.middleware), and only once."""

    template_name = "accounts/privacy_consent.html"
    form_class = PrivacyConsentForm

    def _next(self) -> str:
        target = self.request.POST.get("next") or self.request.GET.get("next") or ""
        safe = url_has_allowed_host_and_scheme(
            target, allowed_hosts={self.request.get_host()}, require_https=self.request.is_secure()
        )
        return target if safe else reverse("account_profile")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not request.user.privacy_consent_pending:
            return redirect(self._next())
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        return super().get_context_data(next=self._next(), **kwargs)

    def form_valid(self, form):
        self.request.user.accept_privacy()
        return redirect(self._next())


class VirtualMembersConsentView(ParticipantRequiredMixin, View):
    """The member's word that they may handle the personal data of the people without accounts they
    add (issue #438): given once, never taken back, and only then may they add anyone."""

    def post(self, request):
        virtual_members.consent(request.user)
        # given to add someone: the form is there, open
        return redirect(f"{reverse('account_profile')}?{ADD_OPEN}=1#virtual-members")


class VirtualMemberAddView(ParticipantRequiredMixin, ProfileView):
    """Add a person without an account; a refused one comes back on the profile, as it was typed."""

    http_method_names = ["post"]  # noqa: RUF012 -- View's own attribute, a list there too

    def post(self, request):
        user = request.user
        if not virtual_members.consented(user):
            return redirect(_to_virtual_members())
        form = VirtualMemberForm(request.POST, owner=user)
        if virtual_members.room(user) == 0:
            form.add_error(
                None,
                gettext("You have added as many people as you may: %(limit)s.")
                % {"limit": roles.virtual_members_limit(user)},
            )
        elif form.is_valid():
            person = form.save()
            messages.success(request, gettext("%(name)s is added.") % {"name": person})
            return redirect(f"{reverse('account_profile')}#vm-{person.pk}")
        context = self.get_context_data()
        context["virtual"] = _virtual_context(request, form)
        context["people"] = _people(context["managing"], context["virtual"])
        return self.render_to_response(context)


class VirtualMemberEditView(ParticipantRequiredMixin, View):
    """Change a person the reader added; anybody else's is not there for them (404)."""

    template_name = "accounts/virtual_member_edit.html"

    def _person(self, request, pk):
        person = virtual_members.find(request.user, pk)
        if person is None:
            raise Http404
        return person

    def get(self, request, pk):
        person = self._person(request, pk)
        return render(
            request,
            self.template_name,
            {"person": person, "form": VirtualMemberForm(instance=person, owner=request.user)},
        )

    def post(self, request, pk):
        person = self._person(request, pk)
        form = VirtualMemberForm(request.POST, instance=person, owner=request.user)
        if form.is_valid():
            form.save()
            return redirect(_to_virtual_members())
        return render(request, self.template_name, {"person": person, "form": form})


class VirtualMemberDeleteView(ParticipantRequiredMixin, View):
    """Take a person the reader added off the site: their past races stay in the results, and they are
    entered in none to come."""

    def post(self, request, pk):
        person = virtual_members.find(request.user, pk)
        if person is None:
            raise Http404
        name = str(person)
        person.delete()
        messages.success(request, gettext("%(name)s is deleted.") % {"name": name})
        return redirect(_to_virtual_members())


class VirtualMemberTransferView(ParticipantRequiredMixin, View):
    """The buttons that hand a person the reader added over (issue #438) -- to the owner, into an account of
    their own, or to another mentor: a link to send, and the answer to the request that came through it.
    Each reaches only the reader's own people, so an id in the address can never touch anyone else's."""

    action = ""

    def post(self, request, pk):
        person = virtual_members.find(request.user, pk)
        if person is None:
            raise Http404
        if self.action == "issue":
            return self._issue(request, person)
        if self.action == "confirm":
            self._confirm(request, person)
        elif self.action == "reject":
            transfers.reject(request.user, person.pk)
        elif self.action == "cancel":
            transfers.cancel(request.user, person.pk)
            return redirect(f"{reverse('account_profile')}#vm-{person.pk}")
        return redirect(_to_virtual_members())

    @staticmethod
    def _issue(request, person):
        to = request.POST.get("to", transfers.To.OWNER)
        if to not in transfers.To.values:
            return HttpResponseBadRequest()
        refusal = transfers.why_no_link(request.user)
        if refusal:
            messages.error(request, refusal)
        else:
            transfers.issue(person, to)
        return redirect(f"{reverse('account_profile')}#vm-{person.pk}")

    @staticmethod
    def _confirm(request, person) -> None:
        try:
            done = transfers.confirm(request.user, person.pk)
        except transfers.RefusedError as refused:
            messages.error(request, str(refused))
            return
        if done is None or done.claimed_by is None:
            return
        names = {"person": done.person, "name": done.claimed_by.public_display_name}
        if done.to_mentor:
            messages.success(request, gettext("%(person)s is now in the list of %(name)s.") % names)
        else:
            messages.success(request, gettext("%(person)s is now in the account of %(name)s.") % names)


class VirtualMemberClaimView(LoginRequiredMixin, View):
    """A link that hands a person without an account over to the account that opens it (issue #438):
    taken by a button, never by opening, and moved only once the person's manager confirms it.

    The page names who hands whom over and what moves -- to the owner, which empty fields of the profile
    get filled, by name, not value: the manager has not confirmed anything yet; to a mentor, the word about
    the person's data where it is not given yet --, and asks; or says plainly why it cannot. A visitor
    signs in first and comes back here, as with a manager's link.
    """

    template_name = "accounts/virtual_member_claim.html"

    def _page(self, request, link, outcome, error=""):
        asked = outcome == transfers.ASKED and link is not None
        to_owner = asked and not link.to_mentor
        labels = VirtualMemberForm.Meta.labels
        context = {
            "link": link,
            "asked": asked,
            "refusal": transfers.refusal(outcome, link),
            "error": error,
            "needs_word": asked and link.to_mentor and not virtual_members.consented(request.user),
            "filled": [labels[name] for name in transfers.fills(link.person, request.user)] if to_owner else [],
        }
        response = render(request, self.template_name, context)
        if outcome == transfers.INVALID:
            response.status_code = HTTPStatus.NOT_FOUND
        return response

    def get(self, request, key):
        link = transfers.find(key)
        outcome = transfers.outcome_for(request.user, link)
        if outcome == transfers.ASKED and needs_email_confirmation(request.user):
            outcome = transfers.UNCONFIRMED
        return self._page(request, link, outcome)

    def post(self, request, key):
        if needs_email_confirmation(request.user):
            return redirect_to_profile_for_email_confirmation(request)
        link = transfers.find(key)
        if link is not None and link.to_mentor and not virtual_members.consented(request.user):
            if "consent" not in request.POST:
                outcome = transfers.outcome_for(request.user, link)
                return self._page(request, link, outcome, error=transfers.refusal(transfers.NO_WORD, link))
            if transfers.outcome_for(request.user, link) == transfers.ASKED:
                virtual_members.consent(request.user)
        outcome = transfers.ask(request.user, key, keep_manager="keep_manager" in request.POST)
        if outcome != transfers.ASKED or link is None:
            return self._page(request, link, outcome)
        name = link.person.owner.public_display_name
        messages.success(request, gettext("Your request is waiting for %(name)s to accept it.") % {"name": name})
        return redirect("account_profile")


class ServiceAccountsView(LoginRequiredMixin, View):
    """An owner marks the accounts the site's own agents post through (issue #436): exactly the ones
    ticked, among the accounts the card offers."""

    def post(self, request):
        if not roles.at_least(request.user, roles.MARK_SERVICE_ACCOUNTS):
            return HttpResponseForbidden()
        service_accounts.mark([int(value) for value in request.POST.getlist("account") if value.isdecimal()])
        messages.success(request, gettext("Saved."))
        return redirect(f"{reverse('account_profile')}#{cabinet.Section.SERVICE_ACCOUNTS.value}")
