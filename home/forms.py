from typing import ClassVar

from django import forms
from django.utils.translation import gettext as _now
from django.utils.translation import gettext_lazy as _

from cycling_site.forms import LocalizedMaxLengthMixin
from cycling_site.richtext import validate_rich_text_length
from home.models import LANGUAGES, HomeCard, Partner, SiteContent, blank_rich_text


class SiteContentForm(LocalizedMaxLengthMixin, forms.ModelForm):
    class Meta:
        model = SiteContent
        fields: ClassVar[list] = [
            "navbar_title_ru",
            "navbar_title_kk",
            "navbar_title_en",
            "page_title_ru",
            "page_title_kk",
            "page_title_en",
        ]
        widgets: ClassVar[dict] = {
            "navbar_title_ru": forms.TextInput(attrs={"class": "form-control"}),
            "navbar_title_kk": forms.TextInput(attrs={"class": "form-control"}),
            "navbar_title_en": forms.TextInput(attrs={"class": "form-control"}),
            "page_title_ru": forms.TextInput(attrs={"class": "form-control"}),
            "page_title_kk": forms.TextInput(attrs={"class": "form-control"}),
            "page_title_en": forms.TextInput(attrs={"class": "form-control"}),
        }
        labels: ClassVar[dict] = {
            "navbar_title_ru": _("Navbar title (RU)"),
            "navbar_title_kk": _("Navbar title (KK)"),
            "navbar_title_en": _("Navbar title (EN)"),
            "page_title_ru": _("Tab title (RU)"),
            "page_title_kk": _("Tab title (KK)"),
            "page_title_en": _("Tab title (EN)"),
        }


class HomeCardForm(LocalizedMaxLengthMixin, forms.ModelForm):
    class Meta:
        model = HomeCard
        fields: ClassVar[list] = ["title_ru", "title_kk", "title_en", "body_ru", "body_kk", "body_en"]
        widgets: ClassVar[dict] = {
            "title_ru": forms.TextInput(attrs={"class": "form-control"}),
            "title_kk": forms.TextInput(attrs={"class": "form-control"}),
            "title_en": forms.TextInput(attrs={"class": "form-control"}),
            "body_ru": forms.HiddenInput(attrs={"id": "id_body_ru"}),
            "body_kk": forms.HiddenInput(attrs={"id": "id_body_kk"}),
            "body_en": forms.HiddenInput(attrs={"id": "id_body_en"}),
        }

    # Reject an oversized body per locale (inline images are base64); the HTML itself is sanitized
    # centrally in HomeCard.save().
    def clean_body_ru(self):
        return validate_rich_text_length(self.cleaned_data.get("body_ru") or "")

    def clean_body_kk(self):
        return validate_rich_text_length(self.cleaned_data.get("body_kk") or "")

    def clean_body_en(self):
        return validate_rich_text_length(self.cleaned_data.get("body_en") or "")

    def clean(self):
        cleaned = super().clean()
        titles = [cleaned.get(f"title_{lang}") for lang in LANGUAGES]
        bodies = [cleaned.get(f"body_{lang}") or "" for lang in LANGUAGES]
        if not any(titles) and all(blank_rich_text(body) for body in bodies):
            raise forms.ValidationError(_("A card needs a heading or some text."))
        return cleaned


#: A partner's logo is shown some 40 pixels high: three times that for a sharp screen, and wide ones wider still.
LOGO_MAX_SIDE = 600
LOGO_MIN_SIDE = 80
LOGO_MAX_MB = 5


class PartnerForm(LocalizedMaxLengthMixin, forms.ModelForm):
    class Meta:
        model = Partner
        fields: ClassVar[list] = ["logo", "url", "name_ru", "name_kk", "name_en"]
        widgets: ClassVar[dict] = {
            "logo": forms.FileInput(attrs={"class": "form-control", "accept": ".png,.jpg,.jpeg,.webp"}),
            "url": forms.URLInput(attrs={"class": "form-control", "placeholder": "https://"}),
            "name_ru": forms.TextInput(attrs={"class": "form-control"}),
            "name_kk": forms.TextInput(attrs={"class": "form-control"}),
            "name_en": forms.TextInput(attrs={"class": "form-control"}),
        }

    def names(self):
        """The name's fields with their languages, as the page lays them out."""
        return [(self[f"name_{lang}"], lang.upper()) for lang in LANGUAGES]

    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        return logo_from(logo) if "logo" in self.changed_data and logo else logo

    def clean(self):
        cleaned = super().clean()
        if not any((cleaned.get(f"name_{lang}") or "").strip() for lang in LANGUAGES):
            raise forms.ValidationError(_("A partner needs a name in at least one language."))
        return cleaned


def logo_from(uploaded):
    """The logo as it is kept: read as a picture, written again without what came with it, no larger than a page needs.
    Refuses, in words, what is no picture, too small or too heavy a file."""
    from calendar_app import preview_image

    if uploaded.size > LOGO_MAX_MB * 1024 * 1024:
        raise forms.ValidationError(_now("The logo's file is too large: %(size)d MB at most.") % {"size": LOGO_MAX_MB})
    try:
        picture, _width, _height = preview_image.normalise(uploaded, min_side=LOGO_MIN_SIDE, max_side=LOGO_MAX_SIDE)
    except preview_image.PreviewImageError as error:
        raise forms.ValidationError(str(error)) from error
    picture.name = picture.name.replace("preview", "logo")
    return picture
