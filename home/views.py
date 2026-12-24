from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.forms import ModelForm
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View
from django.views.generic import TemplateView

from accounts import roles
from home.forms import HomeCardForm, PartnerForm, SiteContentForm
from home.models import HomeCard, Ordered, Partner, SiteContent


class PrivacyPolicyView(TemplateView):
    """Public privacy policy at a stable URL.

    A plain template view rather than a CMS page so the URL always exists and cannot be renamed or
    unpublished by an editor: external parties link to it (the Strava API Agreement, for instance,
    expects a reachable privacy policy) and our own footer points at it on every page.
    """

    template_name = "home/privacy_page.html"


class TermsOfUseView(TemplateView):
    """Public terms of use, served at a stable URL for the same reasons as the privacy policy."""

    template_name = "home/terms_page.html"


class OwnerRequiredMixin(LoginRequiredMixin):
    """What only the owner sets, the home page and the partners: a guest is sent to sign in, anyone else gets a 403."""

    rule = roles.EDIT_HOME_PAGE

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not roles.role_at_least(request.user, self.rule):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


class HomeEditView(OwnerRequiredMixin, View):
    def get(self, request):
        content = SiteContent.load()
        form = SiteContentForm(instance=content)
        return self._render(request, form, content)

    def post(self, request):
        content = SiteContent.load()
        form = SiteContentForm(request.POST, instance=content)
        if form.is_valid():
            form.save()
            return redirect("wagtail_serve", "")  # the home page in the language of this one
        return self._render(request, form, content)

    @staticmethod
    def _render(request, form, content):
        context = {
            "form": form,
            "content": content,
            "cards": HomeCard.objects.all(),
            "partners": Partner.objects.all(),
        }
        return render(request, "home/home_edit.html", context)


class _OfTheOrder(OwnerRequiredMixin, View):
    """One of what the owner keeps in order on the edit page: a home card or a partner."""

    model: type[Ordered]
    section: str  # its list's place on the edit page

    def to_the_list(self):
        return redirect(f"{reverse('home_edit')}#{self.section}")


class _EditView(_OfTheOrder):
    """A new one (no pk) or one to change; a new one goes after the others."""

    form_class: type[ModelForm]
    template_name: str
    name: str  # what the template calls it

    def get(self, request, pk=None):
        thing = get_object_or_404(self.model, pk=pk) if pk else None
        return render(request, self.template_name, {"form": self.form_class(instance=thing), self.name: thing})

    def post(self, request, pk=None):
        thing = get_object_or_404(self.model, pk=pk) if pk else self.model(position=self.model.next_position())
        form = self.form_class(request.POST, request.FILES, instance=thing)
        if form.is_valid():
            form.save()
            return self.to_the_list()
        return render(request, self.template_name, {"form": form, self.name: thing if pk else None})


class _MoveView(_OfTheOrder):
    """Put one at the given position in the order, counted from 0 as the API counts it."""

    def post(self, request, pk):
        thing = get_object_or_404(self.model, pk=pk)
        try:
            position = int(request.POST.get("position", ""))
        except ValueError:
            return HttpResponseBadRequest()
        thing.place(position)
        return self.to_the_list()


class _DeleteView(_OfTheOrder):
    def post(self, request, pk):
        get_object_or_404(self.model, pk=pk).delete()
        return self.to_the_list()


class _Card(_OfTheOrder):
    model = HomeCard
    section = "cards"


class HomeCardEditView(_Card, _EditView):
    form_class = HomeCardForm
    template_name = "home/home_card_edit.html"
    name = "card"


class HomeCardMoveView(_Card, _MoveView):
    pass


class HomeCardDeleteView(_Card, _DeleteView):
    pass


class _Partner(_OfTheOrder):
    model = Partner
    section = "partners"
    rule = roles.MANAGE_PARTNERS


class PartnerEditView(_Partner, _EditView):
    form_class = PartnerForm
    template_name = "home/partner_edit.html"
    name = "partner"


class PartnerMoveView(_Partner, _MoveView):
    pass


class PartnerDeleteView(_Partner, _DeleteView):
    pass
