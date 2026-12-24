from typing import ClassVar

from django import forms
from django.utils.text import format_lazy
from django.utils.translation import gettext_lazy as _

from cycling_site.forms import LocalizedMaxLengthMixin, comment_widget
from cycling_site.richtext import validate_rich_text_length
from knowledge.models import DraftSubmission
from news.models import Comment, NewsArticle, NewsArticleComment


class SubmitNewsForm(LocalizedMaxLengthMixin, forms.ModelForm):
    locale = forms.ChoiceField(
        choices=DraftSubmission.LOCALE_CHOICES, label=_("Locale"), widget=forms.Select(attrs={"class": "form-select"})
    )
    # Body is rich HTML written by the shared Quill editor into a hidden field; it is sanitized
    # centrally when the submission is approved into a NewsArticle (NewsArticle.save()).
    body = forms.CharField(widget=forms.HiddenInput(), label=_("Body"))

    class Meta:
        model = DraftSubmission
        fields: ClassVar[list] = ["locale", "title", "body"]
        widgets: ClassVar[dict] = {
            "title": forms.TextInput(attrs={"class": "form-control"}),
        }

    def clean_body(self):
        return validate_rich_text_length(self.cleaned_data.get("body") or "")


_TITLE_ATTRS = {"class": "form-control"}
_INTRO_ATTRS = {"rows": 3, "class": "form-control"}
_TITLE_MAX_LENGTH = NewsArticle._meta.get_field("title").max_length
_INTRO_MAX_LENGTH = NewsArticle._meta.get_field("intro").max_length


class CoverField(forms.ImageField):
    """A picture every browser draws: Pillow opens more, and readers would see a TIFF's cover as a broken picture."""

    def to_python(self, data):
        picture = super().to_python(data)
        # MPO: a camera's JPEG with a second picture, its preview, after the first
        if picture is not None and picture.image.format not in ("JPEG", "MPO", "PNG", "WEBP", "GIF"):
            raise forms.ValidationError(_("Choose a JPG, PNG, WebP or GIF picture."))
        return picture


class NewsArticleForm(LocalizedMaxLengthMixin, forms.ModelForm):
    title_ru = forms.CharField(
        max_length=_TITLE_MAX_LENGTH,
        label=format_lazy("{} (RU)", _("Title")),
        widget=forms.TextInput(attrs=_TITLE_ATTRS),
    )
    title_kk = forms.CharField(
        max_length=_TITLE_MAX_LENGTH,
        required=False,
        label=format_lazy("{} (KK)", _("Title")),
        widget=forms.TextInput(attrs=_TITLE_ATTRS),
    )
    title_en = forms.CharField(
        max_length=_TITLE_MAX_LENGTH,
        required=False,
        label=format_lazy("{} (EN)", _("Title")),
        widget=forms.TextInput(attrs=_TITLE_ATTRS),
    )
    intro_ru = forms.CharField(
        max_length=_INTRO_MAX_LENGTH,
        required=False,
        label=format_lazy("{} (RU)", _("Short description")),
        widget=forms.Textarea(attrs=_INTRO_ATTRS),
    )
    intro_kk = forms.CharField(
        max_length=_INTRO_MAX_LENGTH,
        required=False,
        label=format_lazy("{} (KK)", _("Short description")),
        widget=forms.Textarea(attrs=_INTRO_ATTRS),
    )
    intro_en = forms.CharField(
        max_length=_INTRO_MAX_LENGTH,
        required=False,
        label=format_lazy("{} (EN)", _("Short description")),
        widget=forms.Textarea(attrs=_INTRO_ATTRS),
    )
    body_ru = forms.CharField(required=False, label=format_lazy("{} (RU)", _("Body")), widget=forms.HiddenInput())
    body_kk = forms.CharField(required=False, label=format_lazy("{} (KK)", _("Body")), widget=forms.HiddenInput())
    body_en = forms.CharField(required=False, label=format_lazy("{} (EN)", _("Body")), widget=forms.HiddenInput())

    class Meta:
        model = NewsArticle
        fields: ClassVar[list] = [
            "title_ru",
            "title_kk",
            "title_en",
            "intro_ru",
            "intro_kk",
            "intro_en",
            "body_ru",
            "body_kk",
            "body_en",
            "hero_image",
            "published_at",
        ]
        widgets: ClassVar[dict] = {
            "published_at": forms.DateTimeInput(
                attrs={"type": "datetime-local", "class": "form-control"}, format="%Y-%m-%dT%H:%M"
            ),
            "hero_image": forms.ClearableFileInput(attrs={"class": "form-control", "accept": "image/*"}),
        }
        field_classes: ClassVar[dict] = {"hero_image": CoverField}

    def clean_body_ru(self):
        return validate_rich_text_length(self.cleaned_data.get("body_ru") or "")

    def clean_body_kk(self):
        return validate_rich_text_length(self.cleaned_data.get("body_kk") or "")

    def clean_body_en(self):
        return validate_rich_text_length(self.cleaned_data.get("body_en") or "")


class AddCommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields: ClassVar[list] = ["body"]
        widgets: ClassVar[dict] = {"body": comment_widget()}


class AddNewsArticleCommentForm(forms.ModelForm):
    """Reader comment on a NewsArticle (mirrors calendar_app.AddCompetitionCommentForm)."""

    class Meta:
        model = NewsArticleComment
        fields: ClassVar[list] = ["body"]
        widgets: ClassVar[dict] = {"body": comment_widget()}
