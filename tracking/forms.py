"""The settings of timing by tracks, checked in one place for the event's page and the API (FR-002)."""

from django import forms
from django.forms.models import model_to_dict
from django.utils.translation import gettext_lazy as _

from .models import STAY_LEAST_S, EventTracking, MarkField

SETTINGS_FIELDS = [
    "enabled",
    "priority",
    "audience",
    "mark_fields",
    "delay_s",
    "delay_moving_only",
    "silent_after_s",
    "margin_h",
]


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
            "delay_s": _("Readers see the riders this much later; 0 for none. Those who may edit the event see now."),
            "delay_moving_only": _("Readers see a rider who stopped only once the delay has passed his stop."),
            "silent_after_s": _("A rider whose phone sends nothing this long is marked silent for you."),
            "margin_h": _("Tracks are taken in the event's days and this many hours round them."),
        }

    def clean_mark_fields(self) -> list[str]:
        # in the choices' order, each once: what the mark shows does not depend on the order ticked
        chosen = set(self.cleaned_data["mark_fields"])
        return [value for value in MarkField.values if value in chosen]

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
