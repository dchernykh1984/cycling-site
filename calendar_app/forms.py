import datetime
import json
from typing import ClassVar

from django import forms
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db.models import Field
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext, pgettext_lazy

from accounts import roles
from cycling_site.forms import LocalizedMaxLengthMixin, comment_widget
from cycling_site.richtext import is_too_large
from cycling_site.storage import NO_ROOM, has_room
from locations.models import (
    MAX_LATITUDE,
    MAX_LONGITUDE,
    Level,
    Location,
    LocationProposal,
    competition_location_block_reason,
)
from registrations.models import RegistrationCategory

from . import repeat, tracks, uploads
from .files import sent_with
from .models import (
    SCHEDULE_MAX_DAYS,
    SCHEDULE_MAX_ROWS,
    Competition,
    CompetitionComment,
    CompetitionMaterial,
    CompetitionReport,
    CompetitionScheduleItem,
    Discipline,
    EventType,
)
from .preview_image import PreviewImageError
from .preview_image import normalise as normalise_preview

# Registration categories arrive as a JSON blob, so their names never met a form field. The limit
# is read off the column (``max_length`` is typed as optional, hence the narrowing) rather than
# written out, so the form cannot come to disagree with what the database will store.
_category_name_field = RegistrationCategory._meta.get_field("name")
_CATEGORY_NAME_MAX_LENGTH = _category_name_field.max_length if isinstance(_category_name_field, Field) else None

# Taken from the column rather than written out, so the form cannot drift from what the database
# will actually accept. A URLField declared without max_length is varchar(200), and a link past
# that used to reach the INSERT and come back as a 500 instead of a field error -- which is what a
# Google form link with a Facebook click-id (fbclid) does at 294 characters.
_URL_MAX_LENGTH = Competition._meta.get_field("url_route").max_length
_TITLE_MAX_LENGTH = Competition._meta.get_field("title").max_length
_PLACE_NAME_MAX_LENGTH = Location._meta.get_field("name").max_length
_MAX_INTEGER = 2147483647  # the largest a PositiveIntegerField's column holds


def _url_field() -> forms.URLField:
    """A link field bounded by the column behind it; Django renders the maxlength attribute itself."""
    return forms.URLField(
        required=False,
        max_length=_URL_MAX_LENGTH,
        widget=forms.URLInput(attrs={"class": "form-control"}),
    )


def _preview_text_field() -> forms.CharField:
    """One locale of the link preview line, bounded by the column behind it."""
    return forms.CharField(
        required=False,
        max_length=Competition._meta.get_field("preview_text").max_length,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )


#: What every file field of the event form takes; the route's takes the track formats too (tracks.EXTENSIONS),
#: and the event assistant takes the same as the form it fills.
DOCUMENT_EXTENSIONS = frozenset(
    {"pdf", "doc", "docx", "xls", "xlsx", "gpx", "kml", "zip", "jpg", "jpeg", "png", "gif", "webp"}
    # presentations: PowerPoint's, its slide shows, LibreOffice Impress's and Keynote's
    | {"ppt", "pptx", "pps", "ppsx", "odp", "key"}
    # plain text and Markdown: a readme, notes
    | {"txt", "md"}
)


def event_file_max_mb() -> int:
    """How large a file an event keeps may be, and all the files of one save together (EVENT_FILE_MAX_MB)."""
    return settings.EVENT_FILE_MAX_MB


def too_large() -> str:
    return _("File size must not exceed %(size)s MB.") % {"size": event_file_max_mb()}


class RemovableFileInput(forms.ClearableFileInput):
    """A file field whose kept file the page takes away (the "Remove" under it, _kept_file.html; the maintainer,
    2026-12-03): ``<name>-clear`` sent on, with no new file, reads as "none", Django's own way. Drawn as the plain
    file input: the page says the kept file itself, as it says a file uploaded as it was picked."""

    template_name = "django/forms/widgets/file.html"


def validate_document(f, also: frozenset[str] = frozenset()):
    """A file the event keeps for its readers: at most EVENT_FILE_MAX_MB, of a kind a reader's phone opens."""
    if not f:
        return f
    if f.size > event_file_max_mb() * 1024 * 1024:
        raise forms.ValidationError(too_large())
    ext = f.name.rsplit(".", 1)[-1].lower() if "." in f.name else ""
    if ext not in DOCUMENT_EXTENSIONS | also:
        allowed = ", ".join(sorted(DOCUMENT_EXTENSIONS | also))
        raise forms.ValidationError(_("Unsupported file type. Allowed: %(allowed)s.") % {"allowed": allowed})
    return f


class SubmitCompetitionForm(LocalizedMaxLengthMixin, forms.Form):
    #: how large the event's files may be, each and one save's together: for the page's hints and its check
    max_file_mb = property(lambda self: event_file_max_mb())

    def __init__(self, *args, user=None, place=None, fixed=None, repeat_box: bool = True, **kwargs):
        # The submitting user is needed to validate location ownership (issue #111).
        self.user = user
        self.place = place  # where the event being edited stands: kept, it is chosen by nobody
        super().__init__(*args, **kwargs)
        # what an event held in virtual rides takes from them (issue #614) -- its days, the line under its link, the
        # picture the site drew for it --: shown here, never changed. Written into a copy of what the form was filled
        # with, which may be the session's own draft.
        self.initial = dict(self.initial)
        for name, value in (fixed or {}).items():
            self.fields[name].disabled = True
            self.initial[name] = value  # over what the form was filled with: a disabled field shows and keeps this
        if "date_start" in (fixed or {}):
            self.fields["date_start"].help_text = _(
                "The days follow the event's virtual rides: another day comes only with another ride gathered on the "
                "virtual ride page."
            )
        # Only an admin or the owner marks a top event: for anybody else the field is not there, so
        # neither shown nor read from a POST, and an edit by the author leaves the mark as it was.
        if not roles.at_least(user, roles.MARK_TOP_EVENTS):
            del self.fields["is_top"]
        # The box against repeats by others (issue #613) is not there where a line stands in its place -- on a copy of
        # someone else's event, and while its author's profile forbids repeats of all their events --, so a save
        # leaves the event's box as it was.
        if not repeat_box:
            del self.fields["repeat_forbidden"]

    title_ru = forms.CharField(max_length=_TITLE_MAX_LENGTH, widget=forms.TextInput(attrs={"class": "form-control"}))
    title_kk = forms.CharField(
        max_length=_TITLE_MAX_LENGTH, required=False, widget=forms.TextInput(attrs={"class": "form-control"})
    )
    title_en = forms.CharField(
        max_length=_TITLE_MAX_LENGTH, required=False, widget=forms.TextInput(attrs={"class": "form-control"})
    )
    # Rich-text descriptions: the shared Quill editor (includes/rich_text_editor.html) writes
    # HTML into these hidden fields per locale; the HTML is sanitized in clean_* below.
    description_ru = forms.CharField(required=False, widget=forms.HiddenInput())
    description_kk = forms.CharField(required=False, widget=forms.HiddenInput())
    description_en = forms.CharField(required=False, widget=forms.HiddenInput())
    # The line a chat shows under the title of a pasted link, per locale like the title (#318).
    preview_text_ru = _preview_text_field()
    preview_text_kk = _preview_text_field()
    preview_text_en = _preview_text_field()
    # A start can be more than one thing at once -- a race with a kids race inside it, an open
    # mass start that also holds a professional field -- so the types are a set, like disciplines.
    event_types: forms.ModelMultipleChoiceField[EventType] = forms.ModelMultipleChoiceField(
        queryset=EventType.objects.all(),
        required=False,
        label=_("Event type"),
        help_text=_("Choose one or more types - an event can be a race and a kids race at once."),
        widget=forms.SelectMultiple(attrs={"class": "form-select", "size": "5"}),
    )
    # A competition can belong to several disciplines (and thus directions) at once (#multi-discipline).
    disciplines: forms.ModelMultipleChoiceField[Discipline] = forms.ModelMultipleChoiceField(
        queryset=Discipline.objects.select_related("category"),
        required=False,
        label=_("Disciplines"),
        widget=forms.CheckboxSelectMultiple,
    )
    location: forms.ModelChoiceField[Location] = forms.ModelChoiceField(
        queryset=Location.objects.filter(is_deleted=False),
        required=False,
        empty_label="--",
        widget=forms.HiddenInput(),
    )
    # Proposing a new venue: any registered user can suggest a venue under the chosen
    # city (issue #111). new_venue_city carries the selected city; if new_venue_name is
    # filled, the view creates the venue (pending unless the submitter is organizer+). The name
    # is asked in each language, as on the places map: Russian, the site's default, required.
    new_venue_city: forms.ModelChoiceField[Location] = forms.ModelChoiceField(
        queryset=Location.objects.filter(is_deleted=False),
        required=False,
        widget=forms.HiddenInput(),
    )
    new_venue_name = forms.CharField(
        max_length=_PLACE_NAME_MAX_LENGTH,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control form-control-sm", "id": "new-venue-name"}),
    )
    new_venue_name_kk = forms.CharField(
        max_length=_PLACE_NAME_MAX_LENGTH,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control form-control-sm", "id": "new-venue-name-kk"}),
    )
    new_venue_name_en = forms.CharField(
        max_length=_PLACE_NAME_MAX_LENGTH,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control form-control-sm", "id": "new-venue-name-en"}),
    )
    new_venue_lat = forms.DecimalField(
        max_digits=9,
        decimal_places=6,
        min_value=-MAX_LATITUDE,
        max_value=MAX_LATITUDE,
        required=False,
        widget=forms.NumberInput(attrs={"class": "form-control form-control-sm", "step": "any", "id": "new-venue-lat"}),
    )
    new_venue_lng = forms.DecimalField(
        max_digits=9,
        decimal_places=6,
        min_value=-MAX_LONGITUDE,
        max_value=MAX_LONGITUDE,
        required=False,
        widget=forms.NumberInput(attrs={"class": "form-control form-control-sm", "step": "any", "id": "new-venue-lng"}),
    )
    date_start = forms.DateField(
        label=_("Start date"),
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}, format="%Y-%m-%d"),
    )
    date_end = forms.DateField(
        required=False,
        label=_("End date"),
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}, format="%Y-%m-%d"),
    )
    url_announcement = _url_field()
    file_announcement = forms.FileField(required=False, widget=RemovableFileInput(attrs={"class": "form-control"}))
    url_registration = _url_field()
    url_route = _url_field()
    file_route = forms.FileField(required=False, widget=RemovableFileInput(attrs={"class": "form-control"}))
    url_regulations = _url_field()
    file_regulations = forms.FileField(required=False, widget=RemovableFileInput(attrs={"class": "form-control"}))
    url_results = _url_field()
    file_results = forms.FileField(required=False, widget=RemovableFileInput(attrs={"class": "form-control"}))
    # The picture a chat shows when somebody pastes a link to this event. Optional; without one the
    # page falls back to the site mark.
    preview_image = forms.ImageField(
        required=False, widget=RemovableFileInput(attrs={"class": "form-control", "accept": "image/*"})
    )
    # Offered to organizers and up; the views ignore it from anyone else (issue #313).
    invite_only = forms.BooleanField(required=False, widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))
    is_top = forms.BooleanField(required=False, widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))
    # Its author's box against repeats by other members (issue #613; calendar_app.repeat), for whoever fills it in.
    repeat_forbidden = forms.BooleanField(
        required=False, widget=forms.CheckboxInput(attrs={"class": "form-check-input"})
    )

    # Descriptions arrive as raw Quill HTML in these hidden fields; sanitization happens
    # centrally in Competition.save() so every write path (form, API, admin, snippet) is
    # covered. The form only bounds their size (inline images are embedded base64).

    def texts(self):
        """(language, title, description, the link's line) for the form's tabs."""
        names = ("title", "description", "preview_text")
        return [(code, *(self[f"{name}_{code}"] for name in names)) for code, _name in settings.LANGUAGES]

    def _clean_description_length(self, field):
        value = self.cleaned_data.get(field) or ""
        if is_too_large(value):
            raise forms.ValidationError(_("Description is too large. Use fewer or smaller inline images."))
        return value

    def clean_description_ru(self):
        return self._clean_description_length("description_ru")

    def clean_description_kk(self):
        return self._clean_description_length("description_kk")

    def clean_description_en(self):
        return self._clean_description_length("description_en")

    def clean_file_announcement(self):
        return validate_document(self.cleaned_data.get("file_announcement"))

    def clean_file_route(self):
        # Whatever a track comes in: the event's map draws every one of these (calendar_app.tracks).
        return validate_document(self.cleaned_data.get("file_route"), also=tracks.EXTENSIONS)

    def clean_file_regulations(self):
        return validate_document(self.cleaned_data.get("file_regulations"))

    def clean_file_results(self):
        return validate_document(self.cleaned_data.get("file_results"))

    def clean_preview_image(self):
        """Bound it, then rewrite it: what is stored is never the bytes that were uploaded.

        Returns a file ready to assign to the model, so the views keep treating this like any
        other upload. See calendar_app.preview_image for why re-encoding is the point.
        """
        uploaded = validate_document(self.cleaned_data.get("preview_image"))
        if not uploaded:
            return uploaded
        try:
            normalised, _width, _height = normalise_preview(uploaded)
        except PreviewImageError as exc:
            raise forms.ValidationError(str(exc)) from exc
        return normalised

    def clean(self):
        cleaned_data = super().clean()
        self._validate_location(cleaned_data)
        # the files of one save never take the media disk's reserve (cycling_site.storage): all of the request's
        # together -- the event's own, its poster, the materials of an edit, each of which asks alone too -- said
        # here, before anything is written, rather than on a page of its own
        uploaded = [f.size or 0 for f in self.files.values()]
        # Cloudflare in front refuses a request over 100 MB: the page sends each file on its own as it is picked
        # (calendar_app.uploads), and only a save that carries its files itself -- a page without its script --
        # meets this
        if sent_with(self.files) > event_file_max_mb() * 1024 * 1024:
            raise forms.ValidationError(
                _("The files of one save may take at most %(size)s MB together. Save the larger ones in a few goes.")
                % {"size": event_file_max_mb()}
            )
        if uploaded and not has_room(sum(uploaded)):
            raise forms.ValidationError(_(NO_ROOM))
        for name in ("date_start", "date_end"):
            if repeat.mistyped(cleaned_data.get(name)):
                self.add_error(name, _("Check the year: from 1900 to five years from today."))
        date_start = cleaned_data.get("date_start")
        date_end = cleaned_data.get("date_end")
        if date_start and date_end and date_end < date_start:
            raise forms.ValidationError(_("End date cannot be before start date."))
        return cleaned_data

    def _validate_location(self, cleaned_data) -> None:
        """Guard against forged POSTs (issue #111): a new venue must hang off a city, and a
        chosen location must be one this user may use (not someone else's pending proposal)."""
        from locations.models import location_visible_to

        city = cleaned_data.get("new_venue_city")
        new_name = (cleaned_data.get("new_venue_name") or "").strip()
        other_names = any((cleaned_data.get(f"new_venue_name_{lang}") or "").strip() for lang in ("kk", "en"))
        # a point without a name, no venue picked beside it, is a venue begun: the event went public with no place, and
        # the point was dropped without a word
        point = any(cleaned_data.get(f"new_venue_{part}") is not None for part in ("lat", "lng"))
        if not new_name and (other_names or (point and cleaned_data.get("location") is None)):
            self.add_error(None, _("The new venue needs its name in Russian."))
        from locations.forms import BOTH_OR_NEITHER
        from locations.models import point_is_whole

        if (
            new_name
            and "new_venue_lat" not in self.errors
            and "new_venue_lng" not in self.errors
            and not point_is_whole(cleaned_data.get("new_venue_lat"), cleaned_data.get("new_venue_lng"))
        ):
            self.add_error(None, BOTH_OR_NEITHER)
        if city is not None and (city.depth != Level.CITY or not location_visible_to(city, self.user)):
            # Same rule as for `location` below: a city that is someone else's pending proposal is
            # not a city this user may build under, however the POST reached us.
            self.add_error("new_venue_city", _("Please choose a city for the new venue."))
        # If a new venue is being proposed it is used instead of `location`, so skip that check.
        if new_name and city is not None:
            return
        location = cleaned_data.get("location")
        user = self.user
        may_stand_there = roles.at_least(user, roles.APPROVE_PLACES) or location == self.place
        if competition_location_block_reason(location, user, is_admin=may_stand_there):
            self.add_error("location", _("This location is not available."))


class WallClockDateTimeField(forms.DateTimeField):
    """A date and time as typed, without a zone: it is the zone of the event's place, known only once
    the place is (issue #344). Read as UTC, which has no skipped or repeated hours, so a time that
    does not exist in the reader's own zone is not refused on their account."""

    def to_python(self, value):
        with timezone.override(datetime.UTC):
            result = super().to_python(value)
        return result.replace(tzinfo=None) if result else result


def birth_bound(value, by_date: bool, *, last: bool) -> datetime.date:
    """A category's birth bound as stored: a date as it is, a year as its first or (``last``) its last
    day. ValueError or TypeError when the value is neither."""
    if by_date:
        return datetime.date.fromisoformat(value)
    year = int(value)
    return datetime.date(year, 12, 31) if last else datetime.date(year, 1, 1)


#: a category's numbers, each a whole one from 1
_CATEGORY_NUMBERS = {
    "laps": _("Laps"),
    "bib_from": _("Bib from"),
    "bib_to": _("Bib to"),
    "max_participants": _("Max participants"),
}


def _category_refusal(row: dict) -> str:
    """Why a row of the category editor cannot be saved, "" when it can: no name, though it is a saved category or
    something else of it is filled in -- a row added and left as it came is no category --, a number its column does
    not hold, or nobody it would take."""
    name = row.get("name")
    if not (isinstance(name, str) and name.strip()):
        filled = name or row.get("id") or any(row.get(key) for key in ("birth_from", "birth_to", *_CATEGORY_NUMBERS))
        return str(_("Give every category a name.")) if filled else ""
    for key, label in _CATEGORY_NUMBERS.items():
        value = row.get(key)
        if value not in (None, "") and (type(value) is not int or not 1 <= value <= _MAX_INTEGER):
            return _('Category "%(name)s": "%(field)s" is a whole number from 1 to %(limit_value)d.') % {
                "name": name,
                "field": label,
                "limit_value": _MAX_INTEGER,
            }
    if not (row.get("male", True) or row.get("female", True)):
        return _('Category "%(name)s" takes neither men nor women: tick at least one.') % {"name": name}
    if row.get("bib_from") and row.get("bib_to") and row["bib_from"] > row["bib_to"]:
        return _backwards(name, _("Bib from"), _("Bib to"))
    return ""


def _backwards(name: str, first, last) -> str:
    """A category's bounds the wrong way round took nobody, and its riders met an empty menu (audit, 2026-12-24)."""
    return _('Category "%(name)s": "%(first)s" is past "%(last)s".') % {"name": name, "first": first, "last": last}


class RegistrationSettingsForm(forms.Form):
    registration_enabled = forms.BooleanField(required=False)
    # timing by tracks (issue #447, R18): the same switch as the event's page has
    timing_by_tracks = forms.BooleanField(required=False)
    registration_mode = forms.ChoiceField(
        choices=Competition.RegistrationMode.choices,
        required=False,
        widget=forms.RadioSelect,
    )
    birth_date_mode = forms.ChoiceField(
        choices=Competition.BirthDateMode.choices,
        required=False,
        widget=forms.RadioSelect,
    )
    require_approval = forms.BooleanField(required=False)
    require_payment = forms.BooleanField(required=False)
    allow_multiple_registrations = forms.BooleanField(required=False)
    registration_deadline = WallClockDateTimeField(
        required=False,
        # <input type="datetime-local"> submits/expects "YYYY-MM-DDTHH:MM" (no seconds).
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S"],
        widget=forms.DateTimeInput(attrs={"type": "datetime-local", "class": "form-control"}, format="%Y-%m-%dT%H:%M"),
    )
    max_participants = forms.IntegerField(
        required=False, min_value=1, max_value=_MAX_INTEGER, widget=forms.NumberInput(attrs={"class": "form-control"})
    )
    show_unapproved_in_list = forms.BooleanField(required=False)
    show_unpaid_in_list = forms.BooleanField(required=False)
    show_approval_status_col = forms.BooleanField(required=False)
    show_payment_status_col = forms.BooleanField(required=False)
    additional_info_mode = forms.ChoiceField(
        choices=Competition.AdditionalInfoMode.choices,
        required=False,
        initial=Competition.AdditionalInfoMode.FREE,
    )
    show_additional_info_in_list = forms.BooleanField(required=False, initial=True)
    additional_info_required = forms.BooleanField(required=False, initial=False)
    additional_info_label = forms.CharField(
        max_length=Competition._meta.get_field("additional_info_label").max_length,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control form-control-sm"}),
    )
    relay_enabled = forms.BooleanField(required=False)
    relay_max_members = forms.IntegerField(
        required=False,
        min_value=2,
        max_value=_MAX_INTEGER,
        widget=forms.NumberInput(attrs={"class": "form-control", "style": "width:80px;"}),
    )
    categories_json = forms.CharField(required=False, widget=forms.HiddenInput)

    def clean_categories_json(self) -> str:
        """Refuse a category name the column cannot hold, before the INSERT does it with a 500.

        The field is a hidden JSON blob the page's JavaScript assembles, so nothing between the
        text box and the database checked how long a name was; one longer than the column turned
        saving the registration settings into a server error.
        """
        raw = self.cleaned_data.get("categories_json", "")
        if not raw:
            return raw
        try:
            categories = json.loads(raw)
        except ValueError:  # json.JSONDecodeError is one
            # Unparseable input keeps its long-standing meaning of "no categories" (get_categories).
            return raw
        if not isinstance(categories, list):
            return raw
        if _CATEGORY_NAME_MAX_LENGTH is None:  # a column without a limit needs no guard here
            return raw
        for category in categories:
            name = category.get("name", "") if isinstance(category, dict) else ""
            if isinstance(name, str) and len(name) > _CATEGORY_NAME_MAX_LENGTH:
                raise forms.ValidationError(
                    _("Category name is too long: at most %(limit_value)d characters."),
                    params={"limit_value": _CATEGORY_NAME_MAX_LENGTH},
                    code="max_length",
                )
        return raw

    def clean(self):
        """Refuse a category without a name, one with a number its column does not hold, and a birth bound the event's
        birth mode cannot read, rather than saving the category without it: a year typed and then the mode switched to
        dates is the usual way in. One that takes nobody is refused too, named."""
        cleaned = super().clean()
        if "categories_json" not in cleaned:
            return cleaned
        by_date = (cleaned.get("birth_date_mode") or Competition.BirthDateMode.YEAR) == Competition.BirthDateMode.DATE
        for row in self.get_categories():
            if row.get("is_deleted"):  # going away: its bounds are not read
                continue
            refusal = _category_refusal(row)
            if refusal:
                self.add_error("categories_json", refusal)
                return cleaned
            bounds = {}
            for key in ("birth_from", "birth_to"):
                value = row.get(key)
                if not value:
                    continue
                try:
                    bounds[key] = birth_bound(value, by_date, last=key == "birth_to")
                except (ValueError, TypeError):
                    message = (
                        _('Category "%(name)s": "%(value)s" is not a date.')
                        if by_date
                        else _('Category "%(name)s": "%(value)s" is not a year.')
                    )
                    self.add_error("categories_json", message % {"name": row.get("name", ""), "value": value})
                    return cleaned
            if len(bounds) == 2 and bounds["birth_from"] > bounds["birth_to"]:
                first, last = (_("From date"), _("To date")) if by_date else (_("From year"), _("To year"))
                self.add_error("categories_json", _backwards(row.get("name", ""), first, last))
                return cleaned
        return cleaned

    def get_categories(self) -> list[dict]:
        raw = self.cleaned_data.get("categories_json", "")
        if not raw:
            return []
        try:
            categories = json.loads(raw)
        except ValueError:  # json.JSONDecodeError is one
            return []
        # The page writes a list of objects; anything else in the field was not written by it.
        return [row for row in categories if isinstance(row, dict)] if isinstance(categories, list) else []


_MATERIAL_NAME = pgettext_lazy("photo or video material", "Name")


class CompetitionMaterialForm(forms.ModelForm):
    """One row of the coverage list: what it is called, and the link or the file it opens.

    A name and one of the two are required; a half-filled row is the one mistake this form can make. A file
    uploaded takes the place of the row's link, and a link given without a new file that of its kept file; a kept
    file taken away ("Remove" under it) leaves the row wanting a link or another file. ``dropped`` names the file
    the row lets go, deleted once the row is saved.
    """

    dropped = ""

    class Meta:
        model = CompetitionMaterial
        fields: ClassVar[list] = ["title", "url", "file"]
        # A material's name is the caption on a button, not a person's -- the plain "Name" already in
        # the catalog is the one on a registration form and translates to a personal name. The
        # context keeps the two apart while leaving the English label short.
        labels: ClassVar[dict] = {"title": _MATERIAL_NAME, "url": _("Link"), "file": _("File")}
        error_messages: ClassVar[dict] = {"title": {"required": _("Give this material a name.")}}
        # The rows are a grid with no visible label above each field, so the placeholder is what a
        # sighted editor reads and aria-label is what everyone else gets.
        widgets: ClassVar[dict] = {
            "title": forms.TextInput(
                attrs={"class": "form-control", "placeholder": _MATERIAL_NAME, "aria-label": _MATERIAL_NAME}
            ),
            "url": forms.URLInput(attrs={"class": "form-control", "placeholder": _("Link"), "aria-label": _("Link")}),
            "file": RemovableFileInput(attrs={"class": "form-control mt-1", "aria-label": _("File")}),
        }

    def clean_file(self):
        upload = self.files.get(self.add_prefix("file"))
        if not upload:
            if self.data.get(self.add_prefix("file") + uploads.SUFFIX):  # picked, and gone before the save (uploads)
                raise forms.ValidationError(_(uploads.GONE))
            return self.cleaned_data.get("file")
        validate_document(upload, also=tracks.EXTENSIONS)
        # an event takes any number of materials, and the disk is the one every upload shares: they never
        # take its reserve (cycling_site.storage)
        if not has_room(upload.size):
            raise forms.ValidationError(_(NO_ROOM))
        return upload

    def clean(self):
        cleaned = super().clean()
        kept = self.instance.file.name if self.instance.pk else ""
        if self.files.get(self.add_prefix("file")):
            cleaned["url"] = ""
        elif cleaned.get("url"):
            cleaned["file"] = False  # a FileField's way to say "none": None would keep the old file
        elif (not kept or cleaned.get("file") is False) and "url" not in self.errors and "file" not in self.errors:
            self.add_error("url", _("Add a link or a file to this material."))
        if kept and getattr(cleaned.get("file"), "name", "") != kept:
            self.dropped = kept
        return cleaned


class BaseCompetitionMaterialFormSet(forms.BaseInlineFormSet):
    """Adds the one thing the factory cannot: a saved row's ``DELETE`` as a hidden field, which the row's "x" sets
    -- the same button a row added on the page has (the maintainer, 2026-12-03: no box ticked to delete).

    ``DELETE`` is added by the formset itself, after the form class has had its say, so its widget
    is the plain checkbox unless it is reached here.
    """

    def add_fields(self, form, index):
        super().add_fields(form, index)
        delete_field = form.fields.get("DELETE")
        if delete_field is not None:
            delete_field.widget = forms.HiddenInput()


# ``extra=1`` leaves one blank row waiting on the edit page, so adding the first link needs no
# button press; a row left untouched is dropped rather than validated (Django's empty_permitted).
# Only saved rows offer a delete box -- a row that was just added is removed by emptying it, which
# is what the "x" button in the template does.
CompetitionMaterialFormSet = forms.inlineformset_factory(
    Competition,
    CompetitionMaterial,
    form=CompetitionMaterialForm,
    formset=BaseCompetitionMaterialFormSet,
    extra=1,
    can_delete=True,
    can_delete_extra=False,
)


def _row_venues():
    """The venues a schedule row may name: a hidden stand-in is no place to name, nor a venue still awaiting review --
    a row's place is shown to every reader, and no moderator reviews it with the event."""
    return Location.objects.filter(is_deleted=False, depth=Level.VENUE, is_hidden=False).exclude(
        proposal__status=LocationProposal.Status.PENDING_APPROVAL
    )


class CompetitionScheduleItemForm(LocalizedMaxLengthMixin, forms.ModelForm):
    """One row of the event's own schedule (issue #614): its day, its time, what happens then in three languages, and
    where -- a venue of the site's places, one the member may choose for the event as its own place, or a point.

    A row is there when it says something -- a time, a text or a place: the ready row left empty is no row, and a row
    given a text and no time comes back with its error. The mark of the start is not a field of the row but the
    schedule's one choice across its rows (``BaseScheduleFormSet.start_prefix``). ``days`` is how many days the event
    lasts, for the day's list; ``ready`` marks the row a new schedule comes with, whose text reads "Start" until
    written.
    """

    # the page's search names the venue and writes its id here
    location: forms.ModelChoiceField[Location] = forms.ModelChoiceField(
        queryset=Location.objects.none(), required=False, widget=forms.HiddenInput(attrs={"class": "schedule-place-id"})
    )

    class Meta:
        model = CompetitionScheduleItem
        fields: ClassVar[list] = ["day", "time", "text_ru", "text_kk", "text_en", "location", "lat", "lng"]
        error_messages: ClassVar[dict] = {
            "time": {"required": _("Give this row its time."), "invalid": _("Enter a time of day, such as 07:30.")}
        }

    def __init__(self, *args, days: int = 1, ready: bool = False, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        venues = _row_venues()
        self.fields["location"].queryset = venues  # type: ignore[attr-defined]
        kept = self.instance.location_id
        if kept is not None and not venues.filter(pk=kept).exists():
            # a saved row's venue since deleted or hidden: the row shows and saves without a place, not as an error no
            # save gets past
            self.initial["location"] = None
        for name, bound, label in (("lat", MAX_LATITUDE, _("Latitude")), ("lng", MAX_LONGITUDE, _("Longitude"))):
            field = self.fields[name]
            field.label = label
            field.validators += [MinValueValidator(-bound), MaxValueValidator(bound)]
            field.widget = forms.NumberInput(
                attrs={"class": f"form-control schedule-{name}", "step": "any", "min": -bound, "max": bound}
            )
        day = self.fields["day"]
        day.label = pgettext_lazy("a day of an event", "Day")
        day.validators += [MinValueValidator(1), MaxValueValidator(SCHEDULE_MAX_DAYS)]
        # the list is built before anything posted is checked: bounded, so that no day or dates posted make it endless
        last = min(max(days, self._day_given()), SCHEDULE_MAX_DAYS)
        day.widget = forms.Select(
            choices=[(n, pgettext("a day of an event", "Day %(day)s") % {"day": n}) for n in range(1, last + 1)],
            attrs={"class": "form-select"},
        )
        time = self.fields["time"]
        time.label = _("Time")
        time.widget = forms.TimeInput(attrs={"type": "time", "class": "form-control"}, format="%H:%M")
        for name, label in (("text_ru", _("What happens")), ("text_kk", _("In Kazakh")), ("text_en", _("In English"))):
            field = self.fields[name]
            field.label = label
            field.widget.attrs["class"] = "form-control"
        if ready:
            self.fields["text_ru"].widget.attrs["placeholder"] = pgettext_lazy("a schedule's start", "Start")

    def clean_time(self):
        """A time of day to the minute, as the API takes it: seconds other than :00 are refused, not dropped (the
        maintainer, 2026-12-09)."""
        value = self.cleaned_data.get("time")
        if value is not None and (value.second or value.microsecond):
            raise forms.ValidationError(self.fields["time"].error_messages["invalid"], code="invalid")
        return value

    def _day_given(self) -> int:
        """The day the row names now -- posted, or kept -- so that the list still holds it on days since shortened."""
        value = self.data.get(self.add_prefix("day")) if self.is_bound else self.initial.get("day")
        try:
            return int(value or 1)
        except (TypeError, ValueError):
            return 1

    def has_changed(self):
        """A row is there when it says something: a time, a text or a place. The ready row left as it came, its mark
        of the start included, is no row."""
        if not self.is_bound:
            return super().has_changed()
        said = ("time", "text_ru", "text_kk", "text_en", "location", "lat", "lng")
        return any((self.data.get(self.add_prefix(name)) or "").strip() for name in said)

    def clean(self):
        cleaned = super().clean()
        from locations.forms import BOTH_OR_NEITHER
        from locations.models import point_is_whole

        venue, lat, lng = cleaned.get("location"), cleaned.get("lat"), cleaned.get("lng")
        if not point_is_whole(lat, lng) and "lat" not in self.errors and "lng" not in self.errors:
            self.add_error(None, BOTH_OR_NEITHER)
        if venue is not None and (lat is not None or lng is not None):
            self.add_error(None, _("A row's place is a venue or a point on the map, not both."))
        is_admin = roles.at_least(self.user, roles.APPROVE_PLACES)
        if venue is not None and competition_location_block_reason(venue, self.user, is_admin=is_admin):
            self.add_error("location", _("This location is not available."))
        return cleaned

    def validate_constraints(self):
        # the words clean() gives a half point, or a venue with a point, stand alone: the constraints behind them would
        # add a technical line of their own beside them
        if not self.non_field_errors():
            super().validate_constraints()

    @property
    def place_name(self) -> str:
        """The name of the venue the row names, for its search box to show it -- only of one a row may name: a posted id
        of anything else, a member's pending proposal or a deleted place, says no name it was refused for."""
        venue = self["location"].value()
        if isinstance(venue, Location):
            venue = venue.pk
        found = _row_venues().filter(pk=venue).first() if str(venue or "").isdecimal() else None
        return found.name if found is not None else ""


class BaseScheduleFormSet(forms.BaseInlineFormSet):
    """The event's own schedule rows (issue #614): at most SCHEDULE_MAX_ROWS, a saved one taken out with its "x" as a
    material is -- its hidden DELETE, and an "Undo" until the save --, and one mark of the start across them: the
    radio ``<prefix>-start``, whose value is its row's prefix."""

    default_error_messages: ClassVar[dict] = {"too_many_forms": _("A schedule has at most %(num)d rows.")}
    #: the most days the page's list of days offers, as the server's (SCHEDULE_MAX_DAYS)
    max_days = SCHEDULE_MAX_DAYS
    #: the starts of the virtual rides the event is held in, shown fixed beside its own rows; set by the view
    rides: ClassVar[list] = []
    held = False
    #: for an event held in a virtual ride still to be ridden, how many days its own rows are offered -- to the day
    #: after its rides' last (calendar_app.schedule.own_days_offered); None for any other, offered its dates; set by
    #: the view
    offered_days: int | None = None

    @property
    def awaiting_venue_ids(self) -> list[int]:
        """The member's own venues still awaiting review: the page's search for a row's place offers none of them, as
        the server takes none (_row_venues), so that both offer the same venues (the maintainer, 2026-12-09)."""
        if not getattr(self.user, "is_authenticated", False):
            return []
        awaiting = Location.objects.filter(
            depth=Level.VENUE,
            is_deleted=False,
            proposal__status=LocationProposal.Status.PENDING_APPROVAL,
            proposal__submitted_by=self.user,
        )
        return list(awaiting.values_list("pk", flat=True))

    @property
    def map_view(self) -> dict:
        """Where a row's map opens when the event has no venue yet: the site's own default view, a setting."""
        return settings.MAP_DEFAULT_VIEW

    def __init__(self, *args, days: int = 1, user=None, **kwargs):
        self.days = days
        self.user = user
        super().__init__(*args, **kwargs)

    def get_form_kwargs(self, index):
        kwargs = super().get_form_kwargs(index)
        kwargs["days"] = self.days
        kwargs["user"] = self.user
        kwargs["ready"] = index == 0 and not self.initial_form_count() and not self.initial_extra
        return kwargs

    def add_fields(self, form, index):
        super().add_fields(form, index)
        # a row's id says only that it was saved when the form was opened -- its "x" waits for the save --: the save
        # writes every row anew (schedule.write_rows), so one written anew meanwhile, under another id, refuses nothing
        name = self._pk_field.name
        kept = form.fields[name]
        form.fields[name] = forms.IntegerField(initial=kept.initial, required=False, widget=kept.widget)
        delete_field = form.fields.get("DELETE")
        if delete_field is not None:
            delete_field.widget = forms.HiddenInput()

    def clean(self):
        """At most SCHEDULE_MAX_ROWS rows, counted as the save keeps them. The page's count of rows only rises -- a row
        added and taken out again on the page, or replaced by the assistant's, leaves its number behind with nothing
        posted for it --, so Django's own count of the posted forms would refuse a schedule of a few rows."""
        super().clean()
        kept = [
            form
            for index, form in enumerate(self.forms)
            if (index < self.initial_form_count() or form.has_changed()) and not self._should_delete_form(form)
        ]
        if len(kept) > SCHEDULE_MAX_ROWS:
            raise forms.ValidationError(
                self.error_messages["too_many_forms"] % {"num": SCHEDULE_MAX_ROWS}, code="too_many_forms"
            )

    @property
    def day_word(self) -> str:
        """How the day's list names a day, for the page to name the days the dates add as they are typed."""
        return pgettext("a day of an event", "Day %(day)s")

    @property
    def start_prefix(self) -> str:
        """The prefix of the row marked as the start: as posted; else the saved or copied row marked so; else the
        ready row, which comes marked."""
        if self.is_bound:
            return self.data.get(f"{self.prefix}-start", "")
        for form in self.forms:
            if (form.instance.pk and form.instance.is_start) or form.initial.get("is_start"):
                return form.prefix
        if self.forms and not self.initial_form_count() and not self.initial_extra:
            return self.forms[0].prefix
        return ""


CompetitionScheduleFormSet = forms.inlineformset_factory(
    Competition,
    CompetitionScheduleItem,
    form=CompetitionScheduleItemForm,
    formset=BaseScheduleFormSet,
    extra=0,
    max_num=SCHEDULE_MAX_ROWS,
    can_delete=True,
    can_delete_extra=False,
)


class AddCompetitionCommentForm(forms.ModelForm):
    class Meta:
        model = CompetitionComment
        fields: ClassVar[list] = ["body"]
        widgets: ClassVar[dict] = {"body": comment_widget()}


class RepeatDayForm(forms.Form):
    """The repeat card's questions (issue #613): the day the copy is on and its start time on the clock at its place
    (#614), both filled in -- the time left empty, the original's start stays."""

    date_start = forms.DateField(
        label=_("Start date"),
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}, format="%Y-%m-%d"),
    )
    start_time = forms.TimeField(
        label=_("Start time"),
        required=False,
        widget=forms.TimeInput(attrs={"type": "time", "class": "form-control"}, format="%H:%M"),
    )

    def clean_date_start(self):
        day = self.cleaned_data["date_start"]
        if repeat.too_far(day):
            raise forms.ValidationError(repeat.too_far_text())
        return day


class RejectCompetitionForm(forms.Form):
    # Required: the reason is shown to the author on their submission's page, so a rejection must
    # always carry an explanation.
    rejection_reason = forms.CharField(
        required=True,
        widget=forms.Textarea(attrs={"rows": 3, "class": "form-control w-100"}),
    )


class ReportCompetitionForm(forms.Form):
    # The reason is optional (issue #233): a confirmed user can flag an event with just a click, but
    # a short note helps the admin see what to check. Capped at the model's reason length.
    reason = forms.CharField(
        required=False,
        max_length=CompetitionReport._meta.get_field("reason").max_length,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "class": "form-control w-100",
                "placeholder": _("Optional: what looks wrong?"),
            }
        ),
    )


class CompetitionFilterForm(forms.Form):
    # event_type / direction / discipline are multi-select dropdowns (issue #108)
    # handled directly in the view via request.GET.getlist(); only the date range
    # is parsed through this form.
    date_from = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control form-control-sm"}),
    )
    date_to = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control form-control-sm"}),
    )
