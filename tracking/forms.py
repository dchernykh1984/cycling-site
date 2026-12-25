"""The settings of timing by tracks, checked in one place for the event's page and the API (FR-002)."""

from typing import cast

from django import forms
from django.forms.models import model_to_dict
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from registrations.models import RegistrationCategory

from . import crossings, shown, streams
from .models import (
    RADIUS_MAX_M,
    RADIUS_MIN_M,
    STAY_LEAST_S,
    EventTracking,
    Gate,
    GateKind,
    MarkField,
)

SETTINGS_FIELDS = [
    "enabled",
    "priority",
    "audience",
    "mark_fields",
    "delay_s",
    "delay_moving_only",
    "silent_after_s",
    "margin_h",
    "stages_by_day",
]

#: The settings that change what counts: the tracks are counted again when one changes (R14)
RECOUNT_FIELDS = {"margin_h", "stages_by_day"}


#: The settings that change what readers are given: the marks are built again when one changes, after the days too.
SHOWN_FIELDS = {"enabled", "audience", "mark_fields", "delay_s", "delay_moving_only", "stages_by_day"}


class TrackingSettingsForm(forms.ModelForm):
    mark_fields = forms.MultipleChoiceField(
        label=EventTracking._meta.get_field("mark_fields").verbose_name,
        choices=MarkField.choices,
        required=False,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
    )

    class Meta:
        model = EventTracking
        fields = SETTINGS_FIELDS
        widgets = {  # noqa: RUF012 -- Django reads it as the class's
            "enabled": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "stages_by_day": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "delay_moving_only": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "audience": forms.RadioSelect(attrs={"class": "form-check-input"}),
            "priority": forms.NumberInput(attrs={"class": "form-control", "inputmode": "numeric"}),
            "delay_s": forms.NumberInput(attrs={"class": "form-control", "inputmode": "numeric"}),
            "silent_after_s": forms.NumberInput(attrs={"class": "form-control", "inputmode": "numeric"}),
            "margin_h": forms.NumberInput(attrs={"class": "form-control", "inputmode": "numeric"}),
        }
        help_texts = {  # noqa: RUF012 -- Django reads it as the class's
            "enabled": _(
                "The riders' phones send their tracks, and the site counts the crossings of the event's gates as one "
                "more timing device for the protocol generator."
            ),
            "priority": _("1 to 99, the smaller the more trusted; a chronometer that names none is 50."),
            "audience": _("Those who may edit the event always see the riders, with no delay."),
            "delay_s": _("Readers see the riders this much later; 0 for none. Those who may edit the event see now."),
            "delay_moving_only": _("Readers see a rider who stopped only once the delay has passed his stop."),
            "silent_after_s": _("A rider whose phone sends nothing this long is marked silent for you."),
            "margin_h": _("Tracks are taken in the event's days and this many hours round them."),
            "stages_by_day": _(
                "Each day its own start, finish, window for readers and protocol: the protocol generator gets the "
                "marks of the day being raced alone. Off: the event is one race, through midnight too."
            ),
        }

    def clean_mark_fields(self) -> list[str]:
        # in the choices' order, each once: what the mark shows does not depend on the order ticked
        chosen = set(self.cleaned_data["mark_fields"])
        return [value for value in MarkField.values if value in chosen]

    def save(self, commit=True):
        """The settings saved, with what a change of them sets going: a new priority rewrites every stream of the
        online judge with a raised revision (R6); a new margin counts the tracks again, positions now in or out of
        the days (R14); what readers are shown -- who, how late, the mark's words -- is built again, after the
        event's days too. Only the settings are written: the secret link's key and the thread's queues, changed by
        others meanwhile, are left as they are."""
        tracking = super().save(commit=False)
        if commit:
            tracking.save(update_fields=SETTINGS_FIELDS if tracking.pk else None)
        if commit and "priority" in self.changed_data:
            crossings.mark_changed(tracking, streams.all_points(tracking))
        if commit and set(self.changed_data) & RECOUNT_FIELDS:
            # on the instance too: the answer the API gives from it says the recount is waiting
            tracking.recount_asked_at = timezone.now()
            EventTracking.objects.filter(pk=tracking.pk).update(recount_asked_at=tracking.recount_asked_at)
        if commit and "stages_by_day" in self.changed_data:
            # the groups' starts worked out anew, a day's or the race's one, and with them the marks each point gives
            # (streams.lines): the switch moves no crossing, so the recount marks none, and the streams stayed the
            # other way's (review)
            crossings.mark_changed(tracking, streams.all_points(tracking))
        if commit and set(self.changed_data) & SHOWN_FIELDS:
            shown.ask(tracking.competition_id)
        return tracking

    def clean(self):
        data = super().clean()
        if data.get("delay_moving_only") and (data.get("delay_s") or 0) < STAY_LEAST_S:
            self.add_error(
                "delay_moving_only",
                _("A delay by movement needs a delay of at least %(minutes)d minutes.")
                % {"minutes": STAY_LEAST_S // 60},
            )
        return data


def settings_of(tracking: EventTracking) -> dict:
    """The settings as the API gives them."""
    return model_to_dict(tracking, fields=SETTINGS_FIELDS)


GATE_FIELDS = [
    "kind",
    "a_lat",
    "a_lon",
    "b_lat",
    "b_lon",
    "lat",
    "lon",
    "radius_m",
    "name_ru",
    "name_kk",
    "name_en",
    "point",
    "point_back",
    "categories",
    "pause_s",
    "is_start",
    "starts_groups",
    "burst_s",
    "burst_percent",
    "order",
]
#: What a gate's change may touch without counting the tracks again: its words and its place on the page.
GATE_WORDS = {"name_ru", "name_kk", "name_en", "order"}


def _overlap(first: set, second: set) -> bool:
    """Whether two gates serve a group in common: none named is every group."""
    return not first or not second or bool(first & second)


class GateForm(forms.ModelForm):
    """A gate's checks (data-model.md): a line has both ends, a circle a radius; a line passed either way alone has a
    second point; no timing point shared by two gates for one group; no category given starts by two gates."""

    class Meta:
        model = Gate
        fields = GATE_FIELDS

    def __init__(self, *args, tracking: EventTracking, **kwargs):
        super().__init__(*args, **kwargs)
        self.tracking = tracking
        categories = cast(forms.ModelMultipleChoiceField, self.fields["categories"])
        categories.queryset = RegistrationCategory.objects.filter(competition_id=tracking.competition_id)

    def clean(self):
        data = super().clean()
        kind = data.get("kind")
        line = kind in (GateKind.LINE_EITHER, GateKind.LINE_ONE_WAY)
        if line and None in (data.get("a_lat"), data.get("a_lon"), data.get("b_lat"), data.get("b_lon")):
            self.add_error("kind", _("A line needs both its ends."))
        if kind == GateKind.CIRCLE and (None in (data.get("lat"), data.get("lon")) or not data.get("radius_m")):
            self.add_error("kind", _("A circle needs its centre and its radius."))
        latitudes = [data.get(name) for name in ("a_lat", "b_lat", "lat")]
        longitudes = [data.get(name) for name in ("a_lon", "b_lon", "lon")]
        if any(v is not None and not -90 <= v <= 90 for v in latitudes) or any(
            v is not None and not -180 <= v <= 180 for v in longitudes
        ):
            self.add_error("kind", _("A place is a latitude from -90 to 90 and a longitude from -180 to 180."))
        radius = data.get("radius_m")
        if kind == GateKind.CIRCLE and radius and not RADIUS_MIN_M <= radius <= RADIUS_MAX_M:
            self.add_error("radius_m", _("A circle's radius is 5 to 5000 metres."))
        if data.get("point_back") is not None and kind != GateKind.LINE_EITHER:
            self.add_error("point_back", _("Only a line passed either way times its way back."))
        if data.get("starts_groups") and not data.get("is_start"):
            self.add_error("starts_groups", _("Only a start gate gives its groups their starts."))
        if data.get("point") is None and not data.get("starts_groups"):
            self.add_error(
                "point",
                _("Type 0 for the finish line, 1, 2 and on for control points: only a gate giving starts has none."),
            )
        self._against_other_gates(data)
        return data

    def _against_other_gates(self, data) -> None:
        mine = {c.pk for c in data.get("categories") or []}
        points = {p for p in (data.get("point"), data.get("point_back")) if p is not None}
        others = Gate.objects.filter(tracking=self.tracking).exclude(pk=self.instance.pk).prefetch_related("categories")
        for other in others:
            theirs = {c.pk for c in other.categories.all()}
            if not _overlap(mine, theirs):
                continue
            if points & other.points():
                self.add_error("point", _("Another gate times this point for the same group."))
            if data.get("starts_groups") and other.starts_groups:
                self.add_error("starts_groups", _("Another gate gives the same group its start."))


def _pair(lat, lon) -> list[float] | None:
    return None if lat is None or lon is None else [lat, lon]


def gate_dict(gate: Gate) -> dict:
    """A gate as the API and the gates' map give it (contracts/event-tracking-api.md)."""
    names = model_to_dict(gate, fields=["name_ru", "name_kk", "name_en"])
    return {
        "id": gate.pk,
        "kind": gate.kind,
        "a": _pair(gate.a_lat, gate.a_lon),
        "b": _pair(gate.b_lat, gate.b_lon),
        "centre": _pair(gate.lat, gate.lon),
        "radius_m": gate.radius_m,
        "name": {code: names[f"name_{code}"] or "" for code in ("ru", "kk", "en")},
        "point": gate.point,
        "point_back": gate.point_back,
        "categories": sorted(c.pk for c in gate.categories.all()),
        "pause_s": gate.pause_s,
        "is_start": gate.is_start,
        "starts_groups": gate.starts_groups,
        "burst_s": gate.burst_s,
        "burst_percent": gate.burst_percent,
        "order": gate.order,
    }
