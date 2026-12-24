from urllib.parse import urlparse

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import translation
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext_lazy as _
from django.views.generic import View

from accounts import roles
from accounts.access import ParticipantRequiredMixin
from locations.models import own_parents


def _get_map_url() -> str:
    from locations.templatetags.locations_tags import get_locations_map_url

    # The map in the reader's language, as the header links it.
    return get_locations_map_url() or "/"


def _safe_return_url(request, default: str) -> str:
    """A same-origin return target (path + query) from ``next`` or the referer, so an action
    taken on ``?page=N&location=...`` returns to that page/filter instead of the first page.

    The candidate is validated with Django's host/scheme check (which also rejects scheme-relative
    ``//evil`` and ``\\evil`` open-redirect forms), then reduced to path + query so we never emit a
    foreign host."""
    candidate = request.POST.get("next") or request.GET.get("next") or request.META.get("HTTP_REFERER", "")
    if not candidate or not url_has_allowed_host_and_scheme(
        candidate, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return default
    parsed = urlparse(candidate)
    if not parsed.path:
        return default
    return parsed.path + (f"?{parsed.query}" if parsed.query else "")


class LocationDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        from locations.models import Location, LocationConflictError, soft_delete_location

        if not roles.at_least(request.user, roles.APPROVE_PLACES):
            raise PermissionDenied
        location = get_object_or_404(Location, pk=pk, is_deleted=False)
        # Soft-deleting a node with a live subtree/competitions would orphan them under a vanished
        # ancestor. soft_delete_location re-checks this under a row lock, so a concurrent create
        # can't slip a child in between the check and the delete.
        try:
            soft_delete_location(location)
        except LocationConflictError:
            messages.error(request, _("Cannot delete a location that still has nested locations or events."))
        return redirect(_safe_return_url(request, "/"))


class LocationHideView(LoginRequiredMixin, View):
    def post(self, request, pk):
        from locations.models import Location

        if not roles.at_least(request.user, roles.APPROVE_PLACES):
            raise PermissionDenied
        location = get_object_or_404(Location, pk=pk, is_deleted=False)
        if location.is_system_fallback:
            messages.error(request, _("System fallback locations must remain hidden."))
        else:
            location.is_hidden = not location.is_hidden
            location.save(update_fields=["is_hidden"])
        return redirect(_safe_return_url(request, "/"))


class LocationCreateView(ParticipantRequiredMixin, View):
    # Confirmed users (PARTICIPANT+) may propose a location; organizer+ add it approved
    # directly. Guests (unconfirmed email) must verify first, like submitting a competition.
    def get(self, request):
        from locations.forms import LocationForm

        form = LocationForm(
            user=request.user,
            can_manage=roles.at_least(request.user, roles.APPROVE_PLACES),
            can_propose_place=roles.at_least(request.user, roles.ADD_PLACES),
        )
        return render(
            request,
            "locations/location_form.html",
            {
                "form": form,
                "is_edit": False,
                "can_manage": roles.at_least(request.user, roles.APPROVE_PLACES),
                "map_url": _get_map_url(),
                "own_places": own_parents(request.user),
            },
        )

    def post(self, request):
        from locations.forms import LocationForm
        from locations.models import (
            Level,
            LocationConflictError,
            LocationProposal,
            add_location_child,
            chain_is_approved,
        )

        may_approve = roles.at_least(request.user, roles.APPROVE_PLACES)
        may_add = roles.at_least(request.user, roles.ADD_PLACES)
        form = LocationForm(request.POST, user=request.user, can_manage=may_approve, can_propose_place=may_add)
        if form.is_valid():
            cd = form.cleaned_data
            name = cd["name_ru"] or cd.get("name_kk") or cd.get("name_en") or ""
            # The deepest selected cascade node is the parent; None means a new country.
            # The new location's level is always parent.depth + 1 (depth 1 for a country).
            parent = cd.get("parent")
            new_depth = parent.depth + 1 if parent is not None else Level.COUNTRY
            # Same rule as the API: a country is admin-only; a region or a city may be *proposed*
            # by an organizer and then waits for a moderator (an admin's lands approved); a venue keeps
            # the older rule (organizer+ adds it approved, everyone else proposes it).
            if not may_approve:
                if new_depth == Level.COUNTRY:
                    raise PermissionDenied
                if new_depth in (Level.REGION, Level.CITY) and not may_add:
                    raise PermissionDenied
            # Even a manager does not get a public node inside a branch still under review: it
            # would make the branch impossible to reject and leave the queue entry a dead end.
            can_direct = chain_is_approved(parent) and (may_approve or (may_add and new_depth == Level.VENUE))
            try:
                # add_location_child locks the parent and the proposal shares the transaction, so a
                # concurrent delete of the parent can't leave the new node orphaned.
                with transaction.atomic():
                    new_location = add_location_child(
                        parent,
                        name=name,
                        name_ru=cd["name_ru"],
                        name_kk=cd.get("name_kk") or "",
                        name_en=cd.get("name_en") or "",
                        lat=cd.get("lat"),
                        lng=cd.get("lng"),
                        # Only managers may create hidden fallback venues.
                        is_hidden=cd.get("is_hidden", False) if may_approve else False,
                    )
                    # An unapproved location is a proposal: usable by its author, pending review.
                    if not can_direct:
                        LocationProposal.objects.create(location=new_location, submitted_by=request.user)
            except LocationConflictError:
                form.add_error("parent", _("The selected parent location is no longer available."))
            else:
                messages.success(request, _("Location added.") if can_direct else _("Location proposed for review."))
                return redirect(_get_map_url())
        return render(
            request,
            "locations/location_form.html",
            {
                "form": form,
                "is_edit": False,
                "can_manage": may_approve,
                "map_url": _get_map_url(),
                "own_places": own_parents(request.user),
            },
        )


class LocationApproveView(LoginRequiredMixin, View):
    def post(self, request, pk):
        from locations.models import Location, LocationProposal

        if not roles.at_least(request.user, roles.APPROVE_PLACES):
            raise PermissionDenied
        # Only act on a pending proposal; approving a non-pending location is a 404.
        location = get_object_or_404(
            Location, pk=pk, is_deleted=False, proposal__status=LocationProposal.Status.PENDING_APPROVAL
        )
        location.approve_with_competition(request.user)
        safe_path = urlparse(request.META.get("HTTP_REFERER", "")).path or "/"
        return redirect(safe_path)


class LocationRejectView(LoginRequiredMixin, View):
    def post(self, request, pk):
        from locations.models import Location, LocationConflictError, LocationInUseError, LocationProposal

        if not roles.at_least(request.user, roles.APPROVE_PLACES):
            raise PermissionDenied
        # Only reject a pending proposal; rejecting a non-pending location (which would
        # destructively reset its competitions) is a 404.
        location = get_object_or_404(
            Location, pk=pk, is_deleted=False, proposal__status=LocationProposal.Status.PENDING_APPROVAL
        )
        try:
            location.reject_and_reset_competitions()
        except LocationInUseError:
            messages.error(
                request,
                _("This location cannot be rejected: approved locations or a published event are inside it."),
            )
        except LocationConflictError:
            messages.error(request, _("This location proposal is no longer pending."))
        safe_path = urlparse(request.META.get("HTTP_REFERER", "")).path or "/"
        return redirect(safe_path)


class LocationEditView(LoginRequiredMixin, View):
    def get(self, request, pk):
        from locations.forms import LocationForm
        from locations.models import Location

        if not roles.at_least(request.user, roles.APPROVE_PLACES):
            raise PermissionDenied
        location = get_object_or_404(Location, pk=pk, is_deleted=False)

        form = LocationForm(
            initial={
                "name_ru": location.name_ru,
                "name_kk": location.name_kk,
                "name_en": location.name_en,
                # Pre-fill the cascade with the current parent chain; its depth determines
                # which selects are filled (a country's parent is None -> all "--").
                "parent": location.get_parent(),
                "lat": location.lat,
                "lng": location.lng,
                "is_hidden": location.is_hidden,
            },
            exclude_pk=pk,
            user=request.user,
            can_manage=roles.at_least(request.user, roles.APPROVE_PLACES),
        )
        return render(
            request,
            "locations/location_form.html",
            {
                "form": form,
                "is_edit": True,
                "can_manage": roles.at_least(request.user, roles.APPROVE_PLACES),
                "location": location,
                "is_fallback": location.is_system_fallback,
                "map_url": _get_map_url(),
                "next_url": _safe_return_url(request, _get_map_url()),
                "own_places": own_parents(request.user),
            },
        )

    def post(self, request, pk):
        from locations.forms import LocationForm
        from locations.models import Location, LocationConflictError, move_location

        if not roles.at_least(request.user, roles.APPROVE_PLACES):
            raise PermissionDenied
        location = get_object_or_404(Location, pk=pk, is_deleted=False)
        form = LocationForm(
            request.POST,
            exclude_pk=pk,
            instance=location,
            user=request.user,
            can_manage=roles.at_least(request.user, roles.APPROVE_PLACES),
        )
        if form.is_valid():
            cd = form.cleaned_data
            new_parent = cd.get("parent")
            try:
                # The field save and the re-parent move must be one transaction (a failed move must
                # not leave a half-applied edit). move_location locks the row and re-checks the level
                # change under that lock, so a child appearing between validation and the move is caught.
                with transaction.atomic():
                    # Assign + save under the default language so modeltranslation keeps the canonical
                    # ``name`` synced to ``name_ru`` (its descriptor mirrors the *active* language on
                    # save). Editing under a kk/en locale would otherwise store that translation as the
                    # canonical name; the per-language columns are written explicitly and stay correct.
                    with translation.override(settings.MODELTRANSLATION_DEFAULT_LANGUAGE):
                        location.name_ru = cd["name_ru"]
                        location.name_kk = cd.get("name_kk") or ""
                        location.name_en = cd.get("name_en") or ""
                        location.name = location.name_ru or location.name_kk or location.name_en
                        location.lat = cd.get("lat")
                        location.lng = cd.get("lng")
                        location.is_hidden = cd.get("is_hidden", False)
                        location.save(
                            update_fields=["name", "name_ru", "name_kk", "name_en", "lat", "lng", "is_hidden"]
                        )
                    move_location(location, new_parent)
            except LocationConflictError:
                form.add_error(
                    "parent",
                    _("This location has nested locations or events, so its level cannot be changed."),
                )
            else:
                messages.success(request, _("Location saved."))
                return redirect(_safe_return_url(request, _get_map_url()))
        return render(
            request,
            "locations/location_form.html",
            {
                "form": form,
                "is_edit": True,
                "can_manage": roles.at_least(request.user, roles.APPROVE_PLACES),
                "location": location,
                "is_fallback": location.is_system_fallback,
                "map_url": _get_map_url(),
                "next_url": _safe_return_url(request, _get_map_url()),
                "own_places": own_parents(request.user),
            },
        )
