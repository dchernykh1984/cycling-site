import datetime
import html
import re
from itertools import zip_longest
from typing import ClassVar

from django import forms
from django.core.validators import MaxLengthValidator
from django.utils.html import escape
from django.utils.translation import gettext_lazy as _

from accounts.models import FIRST_BIRTH_YEAR, User, validate_birth_date, validate_birth_year
from cycling_site.typed_date import FORMAT_ERROR, TypedDateField, TypedDateInput

from .models import (
    LONGEST_FIELD,
    RELAY_SEPARATOR,
    CompetitionRegistration,
    RegistrationCategory,
    check_duplicate,
    team_birth_date,
)

# The organizer's add and edit pages print the fields' labels and choices as they are, so each is
# translated here; the gender choices are the member's own.
GENDER_CHOICES = User.Gender.choices


def _date_widget() -> TypedDateInput:
    """The date typed as DD.MM.YYYY with a calendar button beside it (cycling_site/typed_date.py) for the additional
    field that collects a date of birth: the organizer's add page and the edit page draw the form's own widget."""
    return TypedDateInput()


_member_length = MaxLengthValidator(LONGEST_FIELD)  # a relay member's name and city: as long as a single person's


def refuse_long(form, field: str | None, words: list[str]) -> None:
    """A relay member's name or city longer than a single person's may be, refused in the same words: the whole start
    list of the event was refused for one such line."""
    try:
        for word in words:
            _member_length(word)
    except forms.ValidationError as refused:
        form.add_error(field, refused)


def _birth_date_info(form) -> str:
    """The additional field of an event that collects the date of birth in full: a date from 1900 to today, typed as
    DD.MM.YYYY (or ISO) and kept as ISO; any other field as typed."""
    value = form.cleaned_data.get("additional_info", "")
    competition = form.competition
    if not (value and competition and competition.additional_info_is_birth_date):
        return value
    if form.fields["additional_info"].disabled:
        # the entry's own value, which the participant cannot change: what an entry made before the
        # field asked for a date holds stays, and the rest of the entry still takes their changes
        return value
    try:
        born = TypedDateField().clean(value)
    except forms.ValidationError:
        raise forms.ValidationError(FORMAT_ERROR) from None
    validate_birth_date(born)
    return born.isoformat()


class CategoryChoiceField(forms.ModelChoiceField):
    """An event's categories by their names alone: with the event's in front, a phone's menu showed nothing else."""

    def label_from_instance(self, obj) -> str:
        return obj.name


class RegistrationForm(forms.Form):
    first_name = forms.CharField(max_length=LONGEST_FIELD, label=_("First name"))
    last_name = forms.CharField(max_length=LONGEST_FIELD, label=_("Last name"))
    gender = forms.ChoiceField(choices=GENDER_CHOICES, widget=forms.RadioSelect, label=_("Gender"))
    # typed as DD.MM.YYYY, the calendar on a button beside it (cycling_site/typed_date.py)
    birth_date = TypedDateField(label=_("Date of birth"), validators=[validate_birth_date])
    birth_year = forms.IntegerField(
        min_value=FIRST_BIRTH_YEAR, required=False, label=_("Year of birth"), validators=[validate_birth_year]
    )
    category = CategoryChoiceField(queryset=RegistrationCategory.objects.none(), required=False, label=_("Category"))
    city = forms.CharField(max_length=LONGEST_FIELD, required=False, label=_("City"))
    team_name = forms.CharField(max_length=LONGEST_FIELD, required=False, label=_("Team"))
    additional_info = forms.CharField(
        max_length=LONGEST_FIELD,
        required=False,
        widget=forms.TextInput(attrs={"maxlength": str(LONGEST_FIELD)}),
        label=_("Additional info"),
    )

    def __init__(self, *args, competition=None, readonly_fields=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.competition = competition
        self._readonly_fields = readonly_fields or []

        if competition:
            if competition.birth_date_mode == competition.BirthDateMode.YEAR:
                self.fields["birth_year"].required = True
                del self.fields["birth_date"]
            else:
                del self.fields["birth_year"]

            self._set_additional_info(competition)

            if competition.relay_enabled:
                self.fields["first_name"].required = False
                self.fields["last_name"].required = False
                for fname in ("birth_year", "birth_date"):
                    if fname in self.fields:
                        self.fields[fname].required = False

        for field_name in self._readonly_fields:
            if field_name in self.fields:
                self.fields[field_name].widget.attrs["readonly"] = True
                self.fields[field_name].widget.attrs["class"] = "form-control-plaintext"

    def _set_additional_info(self, competition):
        """The event's additional field: named and required as the organizer chose, or gone."""
        if not competition.show_additional_info_field:
            del self.fields["additional_info"]
            return
        field = self.fields["additional_info"]
        field.label = competition.additional_info_field_label
        field.required = competition.additional_info_required
        if competition.additional_info_is_birth_date:
            field.widget = _date_widget()
            # The date of birth comes from the account where the event takes only one's own data
            if "birth_date" in self._readonly_fields:
                field.widget.attrs["readonly"] = True

    def clean_additional_info(self):
        return _birth_date_info(self)

    def clean(self):
        cleaned = super().clean()
        if self.competition and self.competition.birth_date_mode == self.competition.BirthDateMode.YEAR:
            year = cleaned.get("birth_year")
            if year:
                cleaned["birth_date"] = datetime.date(year, 1, 1)
        return cleaned


class RejectRegistrationForm(forms.Form):
    # Not stripped: the note is saved as the manager typed it.
    rejection_note = forms.CharField(
        max_length=CompetitionRegistration._meta.get_field("rejection_note").max_length,
        required=False,
        strip=False,
        widget=forms.Textarea(attrs={"rows": 2}),
    )


#: a relay team's own fields, each its members' values in one order
RELAY_FIELDS = ("participant_names", "participant_birth_years", "participant_cities")


class BirthYearField(TypedDateField):
    """The birth date of an event that asks the year alone: shown and typed as a year, kept as its first day, as the
    registration page keeps it. A date, as the API sends one, is taken as it is; the year of the date the entry
    already holds leaves that date alone."""

    default_error_messages: ClassVar[dict] = {"invalid": _("Enter a year of birth between 1900 and this year.")}

    def __init__(self, *, held: datetime.date | None, **kwargs):
        super().__init__(widget=forms.NumberInput, **kwargs)
        self.held = held

    def prepare_value(self, value):
        return value.year if isinstance(value, datetime.date) else value

    def to_python(self, value):
        text = str(value or "").strip()
        if not (len(text) == 4 and text.isdecimal()):
            return super().to_python(value)
        year = int(text)
        if self.held and self.held.year == year:
            return self.held
        if year < FIRST_BIRTH_YEAR:
            raise forms.ValidationError(self.error_messages["invalid"], code="birth_year")
        validate_birth_year(year)
        return datetime.date(year, 1, 1)


class EditRegistrationForm(forms.ModelForm):
    team_name = forms.CharField(max_length=LONGEST_FIELD, required=False, label=_("Team"))
    # Declared rather than taken from the model, whose choices are untranslated and add a blank radio.
    gender = forms.ChoiceField(choices=GENDER_CHOICES, widget=forms.RadioSelect, label=_("Gender"))

    class Meta:
        model = CompetitionRegistration
        fields: ClassVar[list[str]] = [
            "first_name",
            "last_name",
            "participant_names",
            "participant_birth_years",
            "participant_cities",
            "birth_date",
            "gender",
            "category",
            "city",
            "additional_info",
            "is_approved",
            "is_paid",
        ]
        field_classes: ClassVar[dict] = {"birth_date": TypedDateField, "category": CategoryChoiceField}
        widgets: ClassVar[dict] = {
            "birth_date": TypedDateInput(),
            "participant_names": forms.Textarea(attrs={"rows": 4, "placeholder": _("Name1<BR>Name2<BR>Name3")}),
            "participant_birth_years": forms.TextInput(attrs={"placeholder": "1990<BR>1995<BR>2000"}),
            "participant_cities": forms.TextInput(attrs={"placeholder": _("City1<BR>City2<BR>City3")}),
        }
        labels: ClassVar[dict] = {
            "first_name": _("First name"),
            "last_name": _("Last name"),
            "participant_names": _("Team members"),
            "participant_birth_years": _("Year of birth"),
            "participant_cities": _("City"),
            "birth_date": _("Date of birth"),
            "category": _("Category"),
            "city": _("City"),
            "additional_info": _("Additional info"),
            "is_approved": _("Approved"),
            "is_paid": _("Paid"),
        }

    def clean_additional_info(self):
        return _birth_date_info(self)

    def clean(self):
        """A relay team's members as they are stored: escaped, a member without a name dropped with their year and city,
        the others' left where they stand, empty ones too."""
        cleaned = super().clean()
        if "participant_names" in self.fields:
            separator = re.compile(re.escape(RELAY_SEPARATOR), re.IGNORECASE)
            names, years, cities = (
                [part.strip() for part in separator.split(cleaned.get(field) or "")] for field in RELAY_FIELDS
            )
            size = len(names)
            members = [row for row in zip_longest(names, years[:size], cities[:size], fillvalue="") if row[0]]
            for index, field in enumerate(RELAY_FIELDS):
                cleaned[field] = RELAY_SEPARATOR.join(escape(row[index]) for row in members)
            years = cleaned["participant_birth_years"]
            if self.instance.is_relay and years != self.instance.participant_birth_years:  # not asked by the page
                self.instance.birth_date = team_birth_date(years.split(RELAY_SEPARATOR))
            refuse_long(self, "participant_names", names)
            refuse_long(self, "participant_cities", cities)
            if names != [""] and not members:  # separators alone: a team with nobody in it
                self.add_error("participant_names", self.fields["participant_names"].error_messages["required"])
        if self.by_participant:
            self._refuse_what_does_not_fit(cleaned)
        return cleaned

    def _refuse_what_does_not_fit(self, cleaned):
        """A rider's change the event would not take as an entry: the category is not theirs to change, and they stayed
        in one not for them, or became one person entered twice, unseen (the maintainer, 2026-12-24)."""
        entry, changed = self.instance, set(self.changed_data)
        gender, born = cleaned.get("gender") or entry.gender, cleaned.get("birth_date") or entry.birth_date
        category = entry.category
        if category and changed & {"gender", "birth_date"}:
            right_gender = category.matches_gender(gender)
            if not (right_gender if entry.is_relay else category.matches(gender, born)):
                said = _('Category "%(name)s" does not take this gender and year of birth. Ask the organizer.')
                self.add_error("birth_date" if right_gender else "gender", said % {"name": category.name})
        if not self.errors and changed & {"first_name", "last_name", "birth_date"}:
            names = cleaned["first_name"], cleaned["last_name"]
            if check_duplicate(self.competition, None, *names, born, besides=entry.pk):
                self.add_error(None, _("A participant with this name and birth year is already registered."))

    def __init__(self, *args, competition=None, service_fields_only=False, participant_fields_only=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.competition = competition
        self.by_participant = participant_fields_only
        if self.instance.is_relay:
            self._ask_the_team()
        else:
            self._ask_the_rider(competition)
        # A registration owner editing their own entry may touch only their participant data --
        # never the moderation flags (is_approved / is_paid), the organiser-controlled category,
        # or relay composition. Dropping those fields here means a crafted POST cannot set them.
        if service_fields_only:
            self._keep_only({"is_approved", "is_paid"})
            return
        if participant_fields_only:
            self._keep_only({"first_name", "last_name", "birth_date", "gender", "city", "team_name", "additional_info"})
        if competition:
            if "category" in self.fields:
                self.fields["category"].queryset = RegistrationCategory.objects.filter(
                    competition=competition, is_deleted=False
                )
            if competition.additional_info_is_birth_date and "additional_info" in self.fields:
                self.fields["additional_info"].widget = _date_widget()
            if "additional_info" in self.fields:
                self.fields["additional_info"].label = competition.additional_info_field_label
            if participant_fields_only:
                self._restrict_participant_fields(competition)

    def _ask_the_team(self):
        """A relay team: no name, birth date or city of its own; its members' are stored escaped for the page."""
        for name in ("first_name", "last_name", "birth_date", "city"):
            del self.fields[name]
        for name in RELAY_FIELDS:
            self.initial[name] = html.unescape(self.initial.get(name) or "")
        self.fields["participant_names"].required = True

    def _ask_the_rider(self, competition):
        """One rider: named, their birth asked as the event asks it, no team members where it takes no relays."""
        for name in ("first_name", "last_name"):
            self.fields[name].required = True
        if competition and competition.birth_date_mode == competition.BirthDateMode.YEAR:
            self.fields["birth_date"] = BirthYearField(
                held=self.instance.birth_date, label=_("Year of birth"), validators=[validate_birth_date]
            )
        if not (competition and competition.relay_enabled):
            for name in RELAY_FIELDS:
                del self.fields[name]

    def _keep_only(self, keep):
        for name in list(self.fields.keys()):
            if name not in keep:
                del self.fields[name]

    def _restrict_participant_fields(self, competition):
        # Mirror the registration form: when the field is not collected (mode = none), a
        # participant editing their own entry should not see or be able to set it either.
        if not competition.show_additional_info_field and "additional_info" in self.fields:
            del self.fields["additional_info"]
        if "additional_info" in self.fields:
            self.fields["additional_info"].required = competition.additional_info_required
        # In self-only mode a participant registers their own profile identity, so the same fields
        # that are read-only at registration stay locked when they self-edit. Django's `disabled`
        # is enforced server-side: a crafted POST cannot change these.
        if competition.registration_mode == competition.RegistrationMode.SELF_ONLY:
            locked = ["first_name", "last_name", "birth_date", "gender"]
            if competition.additional_info_is_birth_date:
                locked.append("additional_info")  # the account's date of birth, as the entry took it
            for name in locked:
                if name in self.fields:
                    self.fields[name].disabled = True
