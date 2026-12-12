"""The participants' rating's data in the site's admin (issue #436): its groups of disciplines and its age groups,
which the admins keep -- nothing about which sports rate together is written in the code."""

from typing import ClassVar

from django import forms
from django.utils.translation import gettext_lazy as _
from wagtail.admin.forms import WagtailAdminModelForm
from wagtail.admin.panels import FieldPanel, ObjectList
from wagtail.permission_policies import ModelPermissionPolicy
from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import SnippetViewSet

from accounts import roles
from ratings.models import AgeGroup, RatingGroup


class _KeptByTheAdmins(ModelPermissionPolicy):
    """The admins keep the rating's data here, as they replace it through the API."""

    def user_has_permission(self, user, action):
        return roles.at_least(user, roles.MANAGE_RATINGS)


class RatingGroupForm(WagtailAdminModelForm):
    """A discipline, or a kind of event, rates in one group only."""

    def clean(self):
        cleaned = super().clean()
        others = RatingGroup.objects.exclude(pk=self.instance.pk)
        for field in ("disciplines", "event_types"):
            chosen = cleaned.get(field)
            if not chosen:
                continue
            taken = others.filter(**{f"{field}__in": chosen}).distinct()
            if taken:
                names = ", ".join(str(group) for group in taken)
                self.add_error(field, _("Already in another group: %(groups)s.") % {"groups": names})
        return cleaned


class AgeGroupForm(WagtailAdminModelForm):
    def clean(self):
        cleaned = super().clean()
        low, high = cleaned.get("age_from"), cleaned.get("age_to")
        if low is not None and high is not None and low > high:
            raise forms.ValidationError(_("The age from cannot be over the age to."))
        return cleaned


class RatingGroupViewSet(SnippetViewSet):
    model = RatingGroup
    permission_policy = _KeptByTheAdmins(RatingGroup)
    icon = "list-ol"
    menu_label = "Rating groups"
    menu_order = 330
    list_display: ClassVar[list] = ["name", "order"]
    edit_handler = ObjectList(
        [
            FieldPanel("name_ru"),
            FieldPanel("name_kk"),
            FieldPanel("name_en"),
            FieldPanel("order"),
            FieldPanel("disciplines"),
            FieldPanel("event_types"),
        ],
        base_form_class=RatingGroupForm,
    )


class AgeGroupViewSet(SnippetViewSet):
    model = AgeGroup
    permission_policy = _KeptByTheAdmins(AgeGroup)
    icon = "group"
    menu_label = "Rating age groups"
    menu_order = 335
    list_display: ClassVar[list] = ["name", "age_from", "age_to", "half_life_months", "order"]
    edit_handler = ObjectList(
        [
            FieldPanel("name_ru"),
            FieldPanel("name_kk"),
            FieldPanel("name_en"),
            FieldPanel("age_from"),
            FieldPanel("age_to"),
            FieldPanel("half_life_months"),
            FieldPanel("order"),
        ],
        base_form_class=AgeGroupForm,
    )


register_snippet(RatingGroupViewSet)
register_snippet(AgeGroupViewSet)
