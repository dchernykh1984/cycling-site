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
        choices=MarkField.choices, required=False, widget=forms.CheckboxSelectMultiple
    )

    class Meta:
        model = EventTracking
        fields = SETTINGS_FIELDS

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
