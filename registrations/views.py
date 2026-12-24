import codecs
import csv
import datetime
import html
from collections import defaultdict
from http import HTTPStatus

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape, format_html
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext
from django.views import View
from django.views.generic import TemplateView

from accounts import managing, virtual_members
from accounts.access import ParticipantRequiredMixin
from calendar_app.models import Competition
from calendar_app.visibility import can_see, manages, public_events_q, refusal
from cycling_site import jsonld
from cycling_site.sanitize import without_control_characters
from tracking import keys as tracker_keys

from . import registering
from .forms import EditRegistrationForm, RegistrationForm, RejectRegistrationForm, refuse_long
from .models import (
    RELAY_SEPARATOR,
    UNKNOWN_BIRTH_DATE,
    CompetitionRegistration,
    RegistrationCategory,
    Team,
    check_duplicate,
    counted_q,
    counts,
    team_birth_date,
)


def can_self_edit(user, competition, reg, member_ids=None, added_ids=None) -> bool:
    """Whether ``user`` may edit/cancel ``reg`` as its owner, or for its owner (not as a manager).

    Managers are handled separately and take precedence; this covers a plain participant
    acting on their own entry while registration is open (by deadline -- the participant limit
    is ignored since they already hold a slot) and the entry is not rejected -- and, on the same
    terms, whoever manages the participant's registrations (issue #315) and whoever added the person
    without an account it is for (issue #438). Authorization is keyed on the stored ``reg.user`` and
    ``reg.virtual_member`` only, never on request data. ``member_ids`` and ``added_ids``, when given,
    are the members ``user`` manages and the people they added, asked once for a page of many rows.
    """
    if not (
        user.is_authenticated
        and (reg.user_id is not None or reg.virtual_member_id is not None)
        and not reg.is_rejected
        and competition.is_registration_open(ignore_limit=True)
    ):
        return False
    if reg.virtual_member_id is not None:
        if added_ids is not None:
            return reg.virtual_member_id in added_ids
        return virtual_members.of(user).filter(pk=reg.virtual_member_id).exists()
    if reg.user_id == user.id:
        return True
    return reg.user_id in member_ids if member_ids is not None else managing.acts_for(user, reg.user_id)


def _say_entered(request, competition) -> None:
    """The entry is sent; and what a rider timed by their phone's track does next -- one whose own entry the app will
    show: not whoever entered a person without an account or another rider alone."""
    said = gettext("Registration submitted")
    if tracker_keys.sending_entries(request.user, competition):
        said = format_html(
            '{}. {} <a href="{}#tracker" class="alert-link">{}</a>',
            said,
            gettext(
                "Your time is taken by your phone's track: put the tracker app on an Android phone and sign in to it "
                "once, this event appears there by itself."
            ),
            reverse("competition_detail", args=[competition.pk]),
            gettext("About the tracker app"),
        )
    messages.success(request, said)


class RegisterForCompetitionView(ParticipantRequiredMixin, View):
    template_name = "registrations/register.html"

    def _get_competition(self, pk):
        return get_object_or_404(Competition, pk=pk, is_deleted=False)

    def _many(self, request, competition, rows, nobody=False):
        """The page for several (issue #315): the reader and the members they manage, ticked."""
        # the people with a box to tick: neither "another person" nor one without a form or entered
        tickable = [row for row in rows if row.profile is not None and row.form is not None and not row.entered]
        return render(
            request,
            "registrations/register_many.html",
            {
                "competition": competition,
                "rows": rows,
                "nobody": nobody,
                # who among them lacks what choosing a category asks: their gender, their date of birth -- unless the
                # event takes anyone's data typed in, where each row's form asks it
                "missing_people": [
                    (row.label, ", ".join(registering.missing_details(row.profile)))
                    for row in rows
                    if row.profile is not None and registering.missing_details(row.profile)
                ]
                if not registering.is_free(competition)
                else [],
                "is_free": registering.is_free(competition),
                "relay_enabled": False,
                "all_categories_json": self._categories_json(competition),
                "filters": self._filters(competition, rows),
                "tick_all": len(tickable) >= 2,  # "All" where there are two people or more to tick
            },
        )

    @staticmethod
    def _filters(competition, rows):
        """What the filters of a long page offer (issue #440): the people's teams and the event's open
        categories; none for a page short enough to read through."""
        if len(rows) < registering.FILTERED_FROM:
            return None
        return {
            "teams": sorted({row.team for row in rows if row.team}, key=str.casefold),
            "categories": [{"pk": c.pk, "name": c.name} for c in registering.open_categories(competition)],
        }

    def _post_many(self, request, competition, rows):
        """Enter whoever was ticked on the page for several, from the top; the page again if anyone
        could not be."""
        if not registering.ticks_allowed(competition, request.user, request.POST):
            raise PermissionDenied
        if not request.POST.getlist("person"):
            return self._many(request, competition, rows, nobody=True)
        if registering.enter_rows(competition, rows, request.user, request.POST):
            _say_entered(request, competition)
            return redirect("registrations:participant_list", pk=competition.pk)
        return self._many(request, competition, rows)

    @staticmethod
    def _categories_json(competition):
        # Printed inside a <script>, so a "</script>" in a category's name must not end it there.
        categories = RegistrationCategory.objects.filter(competition=competition, is_deleted=False)
        return jsonld.dumps(
            [
                {
                    "id": c.pk,
                    "name": c.name,
                    "male": c.male,
                    "female": c.female,
                    "birth_from": c.birth_from.isoformat() if c.birth_from else None,
                    "birth_to": c.birth_to.isoformat() if c.birth_to else None,
                    "is_open": c.is_open(),
                }
                for c in categories
            ]
        )

    def _page(self, request, competition, form, relay_members_post=()):
        """The page as first shown and as shown again after a refusal: one context for both, so a
        refused entry keeps the category filter working and the relay team as it was typed."""
        user = request.user
        # what choosing a category asks that the profile lacks, and why none is open to the reader: only where the
        # profile is what picks it -- an event that takes one's own data alone; a relay's is the team's, and an event
        # open to anyone takes the person as the form gives them
        by_profile = (
            competition.registration_mode == competition.RegistrationMode.SELF_ONLY and not competition.relay_enabled
        )
        lacking, details = registering.lacking(competition, user), registering.missing_details(user)
        return render(
            request,
            self.template_name,
            {
                "competition": competition,
                "form": form,
                # what the profile lacks: an event that takes one's own data alone is not entered without it, one open
                # to anyone only asks for it -- the next entry is then filled in from the profile
                "profile_incomplete": ", ".join(lacking or details),
                # the category's own words where it alone is waited for; without a name the line above names everything
                "missing": ", ".join(details) if by_profile and lacking == details else "",
                "category_refusal": registering.category_refusal(competition, user) if by_profile else "",
                "is_free": competition.registration_mode == competition.RegistrationMode.FREE,
                "relay_enabled": competition.relay_enabled,
                "relay_max_members": competition.relay_max_members,
                "relay_members_post": relay_members_post,
                "all_categories_json": self._categories_json(competition),
            },
        )

    def _closed(self, request, competition, status=HTTPStatus.OK):
        """The page without its form, saying why the event takes no entries."""
        return render(
            request,
            self.template_name,
            {
                "competition": competition,
                "registration_closed": True,
                "closed_reason": registering.closed_reason(competition),
            },
            status=status,
        )

    def get(self, request, pk):
        competition = self._get_competition(pk)
        if not can_see(request.user, competition):
            raise Http404
        if competition.status != Competition.Status.APPROVED and not manages(request.user, competition):
            raise Http404
        if not competition.is_registration_open():
            return self._closed(request, competition)

        rows = registering.rows_for(competition, request.user)
        if rows is not None:
            return self._many(request, competition, rows)
        return self._page(request, competition, registering.blank_form(competition, request.user))

    def post(self, request, pk):
        competition = self._get_competition(pk)
        if not can_see(request.user, competition):
            raise Http404
        if competition.status != Competition.Status.APPROVED and not manages(request.user, competition):
            raise Http404
        if not competition.is_registration_open():  # closed, or its last place taken, while the form was open
            return self._closed(request, competition, status=HTTPStatus.FORBIDDEN)

        user = request.user
        rows = registering.rows_for(competition, user)
        if rows is not None:
            return self._post_many(request, competition, rows)
        if registering.cannot_fill(competition, user):
            raise PermissionDenied

        form = registering.bound_form(competition, user, request.POST)

        relay_enabled = competition.relay_enabled
        relay_names_raw: list[str] = []
        relay_birth_years_raw: list[str] = []
        relay_cities_raw: list[str] = []
        relay_names: list[str] = []
        relay_birth_years: list[str] = []
        relay_cities: list[str] = []
        if relay_enabled:
            relay_names_raw = [n.strip() for n in request.POST.getlist("participant_name") if n.strip()]
            relay_birth_years_raw = [y.strip() for y in request.POST.getlist("participant_birth_year")]
            relay_cities_raw = [c.strip() for c in request.POST.getlist("participant_city")]
            # Pad / trim auxiliary lists to match names length
            relay_birth_years_raw = (relay_birth_years_raw + [""] * len(relay_names_raw))[: len(relay_names_raw)]
            relay_cities_raw = (relay_cities_raw + [""] * len(relay_names_raw))[: len(relay_names_raw)]
            # HTML-escape for DB storage (participant_names rendered with |safe in templates)
            relay_names = [escape(n) for n in relay_names_raw]
            relay_birth_years = [escape(y) for y in relay_birth_years_raw]
            relay_cities = [escape(c) for c in relay_cities_raw]
            if not relay_names:
                form.add_error(None, gettext("At least one participant name is required."))
            elif len(relay_names) > competition.relay_max_members:
                form.add_error(
                    None, gettext("Maximum %(count)s members allowed.") % {"count": competition.relay_max_members}
                )
            refuse_long(form, None, [*relay_names_raw, *relay_cities_raw])

        relay_members_post = [
            {"name": n, "birth_year": y, "city": c}
            for n, y, c in zip(relay_names_raw, relay_birth_years_raw, relay_cities_raw, strict=False)
        ]
        relay = (relay_names, relay_birth_years, relay_cities) if relay_enabled else None
        if (
            form.is_valid()
            and not form.errors
            and registering.register_one(competition, form, user, registered_by=user, relay=relay)
        ):
            _say_entered(request, competition)
            return redirect("registrations:participant_list", pk=competition.pk)
        return self._page(request, competition, form, relay_members_post)


def _number_rows(rows, start, counts, taken):
    """Pair each row with its number: from ``start`` upward, skipping numbers already handed out.

    ``taken`` is the set of numbers this event has already given to earlier sections, and it is
    updated as numbers are used. Skipping is what keeps two categories sharing a range -- both
    written as 61-120, which is how an organizer says "the men are the 61 to 120 block" -- from
    handing the same number to two riders: the first category fills the block from its start and
    the next continues after it.
    """
    numbered = []
    candidate = start
    for reg in rows:
        if not counts(reg):
            numbered.append((None, reg))
            continue
        while candidate in taken:
            candidate += 1
        numbered.append((candidate, reg))
        taken.add(candidate)
        candidate += 1
    return numbered


def build_participant_groups(registrations, categories, counts=None):
    """Group registrations into per-category sections with bib-range numbering.

    ``categories`` is the ordered list of category objects to render as sections. A row's number
    starts at the category's ``bib_from`` (default 1) and counts up, but **never repeats a number
    already given out in this event**: a number another section took is skipped. Two categories
    written with the same range therefore share it in order -- the first fills it from the start,
    the next carries on where that one stopped -- while a category whose range sits somewhere else
    entirely still begins exactly at its own ``bib_from``.

    ``counts`` (default: everyone) decides which rows get a number; non-counting rows get ``None``
    and do not consume one. Registrations with no category form a trailing section numbered from 1
    (skipping what is taken, like any other), and categories with no registrations are omitted --
    an empty category reserves nothing, because a number belongs to a rider, not to a section.
    """
    if counts is None:
        counts = lambda reg: True  # noqa: E731
    buckets: dict[int | None, list] = defaultdict(list)
    for reg in registrations:
        buckets[reg.category_id].append(reg)
    taken: set[int] = set()

    def _section(category, rows, start):
        numbered = _number_rows(rows, start, counts, taken)
        given = [number for number, _ in numbered if number is not None]
        last = category.bib_to if category is not None else None
        # a full range is numbered on past its end, and its organizer told (the maintainer, 2026-12-24)
        past = sum(number > last for number in given) if last is not None else 0
        return {"category": category, "count": len(given), "rows": numbered, "first_bib": start, "past_range": past}

    groups = []
    for category in categories:
        rows = buckets.get(category.pk)
        if rows:
            start = category.bib_from if category.bib_from is not None else 1
            groups.append(_section(category, rows, start))
    uncategorized = buckets.get(None)
    if uncategorized:
        groups.append(_section(None, uncategorized, 1))
    return groups


def _list_opens(user, competition) -> bool:
    """Whether ``user`` may open the event's participant list."""
    approved = competition.status == Competition.Status.APPROVED
    return can_see(user, competition) and (approved or manages(user, competition))


def _after_own_change(user, competition):
    """Where a changed or cancelled entry leads: the participant list, or the cabinet for whoever may not open the list
    any more -- the event was hidden, or is invite-only and the entry just cancelled was all that let them in."""
    if _list_opens(user, competition):
        return redirect("registrations:participant_list", pk=competition.pk)
    return redirect("account_profile")


class ParticipantListView(TemplateView):
    template_name = "registrations/participant_list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        competition = get_object_or_404(Competition, pk=self.kwargs["pk"], is_deleted=False)
        user = self.request.user
        is_manager = manages(user, competition)

        if not _list_opens(user, competition):
            raise Http404

        # The reader's own entries, those of the members they manage (issue #315) and of the people
        # without accounts they added (issue #438)
        owned = {user.id} | managing.member_ids(user) if user.is_authenticated else set()
        added = virtual_members.ids(user)
        if is_manager:
            registrations = list(competition.registrations.select_related("category", "team", "user", "registered_by"))
        else:
            registrations = list(self._public_registrations(competition, owned, added))
        own_entries = {reg.pk for reg in registrations if reg.user_id in owned or reg.virtual_member_id in added}

        cats = list(competition.registration_categories.filter(is_deleted=False))
        # Sections cover active categories plus any (soft-deleted) category a shown
        # registration still points to, so nobody's category silently disappears.
        referenced_ids = {reg.category_id for reg in registrations if reg.category_id}
        section_categories = list(
            competition.registration_categories.filter(Q(is_deleted=False) | Q(pk__in=referenced_ids)).order_by(
                "order", "pk"
            )
        )
        context["competition"] = competition
        context["registrations"] = registrations
        context["participant_groups"] = build_participant_groups(
            registrations, section_categories, counts=lambda reg: counts(reg, competition)
        )
        context["is_manager"] = is_manager
        context["reject_form"] = RejectRegistrationForm()
        # A signed-in participant (not a manager) gets Edit/Cancel controls on their own rows and on
        # those of the members they manage while registration is open. Compute once so the template
        # can add an actions column.
        context["own_entries"] = own_entries
        context["show_owner_actions"] = (
            not is_manager
            and user.is_authenticated
            and competition.is_registration_open(ignore_limit=True)
            and bool(own_entries)
        )
        context["categories"] = cats
        context["category_stats"] = [
            {
                "category": cat,
                "count": competition.qualified_count(category=cat),
                "limit_reached": competition.is_limit_reached(category=cat),
                "listed": cat.pk in referenced_ids,  # a category with nobody in it has no heading to go to
            }
            for cat in cats
        ]
        context["qualified_count"] = competition.qualified_count()
        context["max_participants"] = competition.max_participants
        return context

    def _public_registrations(self, competition, owned, added):
        qs = competition.registrations.filter(is_rejected=False)
        visibility = Q()
        if competition.require_approval and not competition.show_unapproved_in_list:
            visibility &= Q(is_approved=True)
        if competition.require_payment and not competition.show_unpaid_in_list:
            visibility &= Q(is_paid=True)
        if visibility:
            # Hidden-until-qualified rules apply, but a signed-in owner must still see (and be
            # able to edit) their own not-yet-qualified entry -- and their members' -- so always
            # include those rows.
            if owned or added:
                qs = qs.filter(visibility | Q(user_id__in=owned) | Q(virtual_member_id__in=added))
            else:
                qs = qs.filter(visibility)
        return qs.select_related("category", "team")


def _to_entry(competition, reg):
    """The participant list at the entry just answered: opened at its top, it left the organizer looking for the place
    again after every one."""
    return redirect(f"{reverse('registrations:participant_list', args=[competition.pk])}#entry-{reg.pk}")


class ApproveRegistrationView(LoginRequiredMixin, View):
    def post(self, request, pk, reg_pk):
        competition = get_object_or_404(Competition, pk=pk, is_deleted=False)
        if not manages(request.user, competition):
            raise refusal(request.user, competition)
        reg = get_object_or_404(CompetitionRegistration, pk=reg_pk, competition=competition)
        reg.is_approved = True
        reg.is_rejected = False
        reg.save(update_fields=["is_approved", "is_rejected"])
        return _to_entry(competition, reg)


class RejectRegistrationView(LoginRequiredMixin, View):
    def post(self, request, pk, reg_pk):
        competition = get_object_or_404(Competition, pk=pk, is_deleted=False)
        if not manages(request.user, competition):
            raise refusal(request.user, competition)
        reg = get_object_or_404(CompetitionRegistration, pk=reg_pk, competition=competition)
        form = RejectRegistrationForm(request.POST)
        if not form.is_valid():  # a note longer than the column holds
            messages.error(request, form.errors["rejection_note"][0])
            return redirect("registrations:participant_list", pk=pk)
        reg.is_rejected = True
        reg.is_approved = False
        reg.rejection_note = form.cleaned_data["rejection_note"]
        reg.rejection_unread = True
        reg.save(update_fields=["is_rejected", "is_approved", "rejection_note", "rejection_unread"])
        return _to_entry(competition, reg)


class RejectionReadView(LoginRequiredMixin, View):
    """ "Got it" on the line that tells of a refused entry: it is not shown again."""

    def post(self, request, pk, reg_pk):
        registering.unread_rejections(request.user).filter(competition_id=pk, pk=reg_pk).update(rejection_unread=False)
        page = request.POST.get("next", "")
        if not url_has_allowed_host_and_scheme(
            page, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        ):
            page = "/"
        return redirect(page)


class MarkPaidView(LoginRequiredMixin, View):
    def post(self, request, pk, reg_pk):
        competition = get_object_or_404(Competition, pk=pk, is_deleted=False)
        if not manages(request.user, competition):
            raise refusal(request.user, competition)
        reg = get_object_or_404(CompetitionRegistration, pk=reg_pk, competition=competition)
        reg.is_paid = True
        reg.save(update_fields=["is_paid"])
        return _to_entry(competition, reg)


class EditRegistrationView(LoginRequiredMixin, View):
    template_name = "registrations/edit_registration.html"

    def _get_objects(self, pk, reg_pk, user):
        competition = get_object_or_404(Competition, pk=pk, is_deleted=False)
        reg = get_object_or_404(CompetitionRegistration, pk=reg_pk, competition=competition)
        # Manager rights take precedence: a manager (incl. the event owner) editing their own
        # registration still gets the admin controls, not the restricted participant form.
        if manages(user, competition):
            as_participant = False
        elif can_self_edit(user, competition, reg):
            as_participant = True
        else:
            raise refusal(user, competition)
        return competition, reg, as_participant

    def _build_form(self, competition, reg, as_participant, data=None):
        if as_participant:
            return EditRegistrationForm(data, instance=reg, competition=competition, participant_fields_only=True)
        service_only = competition.registration_mode == competition.RegistrationMode.SELF_ONLY
        return EditRegistrationForm(data, instance=reg, competition=competition, service_fields_only=service_only)

    def get(self, request, pk, reg_pk):
        competition, reg, as_participant = self._get_objects(pk, reg_pk, request.user)
        form = self._build_form(competition, reg, as_participant)
        if "team_name" in form.fields:
            form.initial["team_name"] = reg.team.name if reg.team else ""
        return self._page(request, competition, reg, form)

    def post(self, request, pk, reg_pk):
        competition, reg, as_participant = self._get_objects(pk, reg_pk, request.user)
        was_approved = reg.is_approved
        form = self._build_form(competition, reg, as_participant, data=request.POST)
        if form.is_valid():
            if as_participant:
                registering.save_participant_change(form, competition, was_approved)
            else:
                obj = form.save(commit=False)
                if "team_name" in form.fields:
                    team_name = form.cleaned_data.get("team_name", "").strip()
                    obj.team = Team.get_or_restore(team_name) if team_name else None
                if obj.is_approved:  # as the list's own Approve does: approved is rejected no more
                    obj.is_rejected = False
                obj.save()
            messages.success(request, gettext("Saved."))
            return _after_own_change(request.user, competition)
        return self._page(request, competition, reg, form)

    def _page(self, request, competition, reg, form):
        shown = {"competition": competition, "registration": reg, "form": form}
        return render(request, self.template_name, shown | {"list_opens": _list_opens(request.user, competition)})


class DeleteRegistrationView(LoginRequiredMixin, View):
    def post(self, request, pk, reg_pk):
        competition = get_object_or_404(Competition, pk=pk, is_deleted=False)
        reg = get_object_or_404(CompetitionRegistration, pk=reg_pk, competition=competition)
        # Managers may delete any entry; a participant may cancel only their own, and only
        # while registration is still open (:func:`can_self_edit`).
        if not (manages(request.user, competition) or can_self_edit(request.user, competition, reg)):
            raise refusal(request.user, competition)
        reg.delete()
        messages.success(request, gettext("Registration cancelled."))
        return _after_own_change(request.user, competition)


class ManualAddRegistrationView(LoginRequiredMixin, View):
    template_name = "registrations/manual_add.html"

    def _get_competition(self, pk, user):
        competition = get_object_or_404(Competition, pk=pk, is_deleted=False)
        if not manages(user, competition):
            raise refusal(user, competition)
        if competition.registration_mode != competition.RegistrationMode.FREE:
            raise PermissionDenied
        return competition

    def get(self, request, pk):
        competition = self._get_competition(pk, request.user)
        form = RegistrationForm(competition=competition)
        form.fields["category"].queryset = RegistrationCategory.objects.filter(
            competition=competition, is_deleted=False
        )
        return render(
            request,
            self.template_name,
            {
                "competition": competition,
                "form": form,
                "relay_enabled": competition.relay_enabled,
                "relay_max_members": competition.relay_max_members,
            },
        )

    def post(self, request, pk):
        competition = self._get_competition(pk, request.user)
        relay_enabled = competition.relay_enabled
        relay_names_raw: list[str] = []
        relay_birth_years_raw: list[str] = []
        relay_cities_raw: list[str] = []
        relay_names: list[str] = []
        relay_birth_years: list[str] = []
        relay_cities: list[str] = []
        if relay_enabled:
            relay_names_raw = [n.strip() for n in request.POST.getlist("participant_name") if n.strip()]
            relay_birth_years_raw = [y.strip() for y in request.POST.getlist("participant_birth_year")]
            relay_cities_raw = [c.strip() for c in request.POST.getlist("participant_city")]
            relay_birth_years_raw = (relay_birth_years_raw + [""] * len(relay_names_raw))[: len(relay_names_raw)]
            relay_cities_raw = (relay_cities_raw + [""] * len(relay_names_raw))[: len(relay_names_raw)]
            relay_names = [escape(n) for n in relay_names_raw]
            relay_birth_years = [escape(y) for y in relay_birth_years_raw]
            relay_cities = [escape(c) for c in relay_cities_raw]

        form = RegistrationForm(request.POST, competition=competition)
        form.fields["category"].queryset = RegistrationCategory.objects.filter(
            competition=competition, is_deleted=False
        )

        relay_members_post = [
            {"name": n, "birth_year": y, "city": c}
            for n, y, c in zip(relay_names_raw, relay_birth_years_raw, relay_cities_raw, strict=False)
        ]
        ctx = {
            "competition": competition,
            "form": form,
            "relay_enabled": relay_enabled,
            "relay_max_members": competition.relay_max_members,
            "relay_members_post": relay_members_post,
        }

        if relay_enabled:
            if not relay_names:
                form.add_error(None, gettext("At least one participant name is required."))
            elif len(relay_names) > competition.relay_max_members:
                form.add_error(
                    None, gettext("Maximum %(count)s members allowed.") % {"count": competition.relay_max_members}
                )
            refuse_long(form, None, [*relay_names_raw, *relay_cities_raw])

        if form.is_valid() and not form.errors:
            cleaned = form.cleaned_data
            first_name = "" if relay_enabled else cleaned["first_name"]
            last_name = "" if relay_enabled else cleaned["last_name"]
            gender = cleaned["gender"]
            category = cleaned.get("category")

            if relay_enabled and relay_birth_years:
                birth_date = team_birth_date(relay_birth_years)
            else:
                birth_date = cleaned.get("birth_date") or (
                    datetime.date(cleaned["birth_year"], 1, 1) if cleaned.get("birth_year") else UNKNOWN_BIRTH_DATE
                )

            with transaction.atomic():
                competition = Competition.objects.select_for_update().get(pk=competition.pk)
                cat_ok = not category or (
                    category.is_open()
                    and (category.matches_gender(gender) if relay_enabled else category.matches(gender, birth_date))
                )
                if not cat_ok:
                    form.add_error("category", gettext("This category is not available."))
                    return render(request, self.template_name, ctx)

                if not relay_enabled and check_duplicate(competition, None, first_name, last_name, birth_date):
                    form.add_error(None, gettext("A participant with this name and birth year is already registered."))
                    return render(request, self.template_name, ctx)

                team_name = cleaned.get("team_name", "").strip()
                team = Team.get_or_restore(team_name) if team_name else None
                CompetitionRegistration.objects.create(
                    competition=competition,
                    registered_by=request.user,
                    first_name=first_name,
                    last_name=last_name,
                    participant_names=RELAY_SEPARATOR.join(relay_names) if relay_enabled else "",
                    participant_birth_years=RELAY_SEPARATOR.join(relay_birth_years) if relay_enabled else "",
                    participant_cities=RELAY_SEPARATOR.join(relay_cities) if relay_enabled else "",
                    birth_date=birth_date,
                    gender=gender,
                    category=category,
                    city="" if relay_enabled else cleaned.get("city", ""),
                    team=team,
                    additional_info=cleaned.get("additional_info", ""),
                    is_approved=not competition.require_approval,
                    is_paid=not competition.require_payment,
                )
                registering.lock_registration_mode(competition)
            _say_entered(request, competition)
            return redirect("registrations:participant_list", pk=pk)

        return render(request, self.template_name, ctx)


def _csv_row(row: list) -> list:
    """Cells a spreadsheet shows as text: a participant's own entry starting with =, +, - or @ (or a
    tab or a return) is otherwise run as a formula when the organizer opens the file in Excel."""
    return ["'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v for v in row]


def _participant_rows(competition):
    """The participants as a table, its headings first."""
    yield [
        "#",
        "Participant(s)",
        "Last name",
        "First name",
        "Gender",
        "Birth date",
        "Birth year(s)",
        "City/Cities",
        "Category",
        "Team",
        # The organizer's own wording when there is one, and the English default otherwise:
        # every other header in this file is English, and a script that reads the export
        # should not see the column rename itself with the exporter's interface language.
        competition.additional_info_label.strip() or "Additional info",
        "Approved",
        "Paid",
        "Rejected",
        "Registered at",
    ]
    zone = competition.timezone  # the export's times, as the event's own times, at its place
    for i, reg in enumerate(competition.registrations.select_related("category", "team"), start=1):
        yield [
            i,
            # a relay's names and towns are kept escaped, for the participant list's |safe
            html.unescape(reg.participant_names.replace(RELAY_SEPARATOR, "; "))
            if reg.participant_names
            else f"{reg.last_name} {reg.first_name}".strip(),
            reg.last_name,
            reg.first_name,
            reg.gender,
            reg.birth_date.isoformat(),
            reg.participant_birth_years.replace(RELAY_SEPARATOR, "; ")
            if reg.participant_birth_years
            else str(reg.birth_date.year),
            html.unescape(reg.participant_cities.replace(RELAY_SEPARATOR, "; "))
            if reg.participant_cities
            else reg.city,
            reg.category.name if reg.category else "",
            reg.team.name if reg.team else "",
            reg.additional_info,
            reg.is_approved,
            reg.is_paid,
            reg.is_rejected,
            timezone.localtime(reg.registered_at, zone).strftime("%Y-%m-%d %H:%M"),
        ]


class ExportParticipantsCSVView(LoginRequiredMixin, View):
    content_type, suffix = "text/csv", "csv"

    def get(self, request, pk):
        competition = get_object_or_404(Competition, pk=pk, is_deleted=False)
        if not manages(request.user, competition):
            raise refusal(request.user, competition)
        response = HttpResponse(content_type=self.content_type)
        response["Content-Disposition"] = f'attachment; filename="participants_{pk}.{self.suffix}"'
        self.write(response, _participant_rows(competition))
        return response

    def write(self, response, rows):
        response.write(codecs.BOM_UTF8)  # without it Excel on Windows reads the letters as another alphabet's
        csv.writer(response).writerows(_csv_row(row) for row in rows)


class ExportParticipantsExcelView(ExportParticipantsCSVView):
    content_type, suffix = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"

    def write(self, response, rows):
        from openpyxl import Workbook
        from openpyxl.cell import WriteOnlyCell

        book = Workbook(write_only=True)
        sheet = book.create_sheet("Participants")
        for row in rows:
            cells = [WriteOnlyCell(sheet, without_control_characters(v) if isinstance(v, str) else v) for v in row]
            for cell in cells:
                if isinstance(cell.value, str):
                    cell.data_type = "s"  # an entry that starts with "=" is what somebody typed, no formula
            sheet.append(cells)
        book.save(response)


class TeamAutocompleteView(View):
    def get(self, request):
        q = without_control_characters(request.GET.get("q", "")).strip()
        qs = Team.objects.filter(is_deleted=False)
        if q:
            qs = qs.filter(name__icontains=q)
        data = [{"id": t.pk, "name": t.name} for t in qs[:20]]
        return JsonResponse({"results": data})


class CityAutocompleteView(View):
    def get(self, request):
        q = without_control_characters(request.GET.get("q", "")).strip()
        qs = (
            CompetitionRegistration.objects.filter(public_events_q("competition__"), counted_q())
            .exclude(city="")
            .values_list("city", flat=True)
            .distinct()
        )
        if q:
            qs = qs.filter(city__icontains=q)
        cities = sorted(set(qs[:50]))
        return JsonResponse({"results": [{"name": c} for c in cities]})
