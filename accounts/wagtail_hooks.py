from typing import ClassVar

from django.shortcuts import redirect
from django.templatetags.static import static
from django.utils.html import format_html
from wagtail import hooks
from wagtail.admin import messages
from wagtail.admin.panels import FieldPanel, MultiFieldPanel
from wagtail.admin.userbar import AccessibilityItem
from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import CreateView, EditView, SnippetViewSet

from accounts import roles
from accounts.admin_policy import RolePolicy
from accounts.models import User


@hooks.register("insert_global_admin_css")
def admin_dark_mode_css():
    return format_html('<link rel="stylesheet" href="{}">', static("css/admin_dark.css"))


@hooks.register("construct_wagtail_userbar")
def disable_button_name_axe_rule(_request, items, page=None):
    for item in items:
        if isinstance(item, AccessibilityItem):
            item.axe_run_only = [r for r in item.axe_run_only if r != "button-name"]


@hooks.register("before_delete_snippet")
def keep_an_owner(request, leaving):
    """The list's delete, of one account or of many at once, never leaves the site without an owner."""
    refusal = roles.leaving_refusal([thing for thing in leaving if isinstance(thing, User)])
    if refusal:
        messages.error(request, refusal)
        return redirect("wagtailsnippets_accounts_user:list")


class _RoleEnforcedMixin:
    """Reject role changes the current editor is not permitted to make."""

    def form_valid(self, form):
        editor = self.request.user
        target = getattr(self, "object", None)
        if target is not None and target.pk:
            target = User.objects.get(pk=target.pk)  # the form has written the role it asks for into self.object by now
        new_role = form.cleaned_data.get("role")
        active = form.cleaned_data.get("is_active", True)
        refusal = roles.role_change_refusal(editor, target, new_role, active=active) if new_role else ""
        if refusal:
            form.add_error("role", refusal)
            self.produced_error_message = refusal  # form_invalid reads it, and only a form failed by itself sets it
            return self.form_invalid(form)
        return super().form_valid(form)


class UserCreateView(_RoleEnforcedMixin, CreateView):
    pass


class UserEditView(_RoleEnforcedMixin, EditView):
    pass


class UserViewSet(SnippetViewSet):
    model = User
    permission_policy = RolePolicy(User, roles.Role.ADMIN, delete=roles.Role.OWNER)
    menu_label = "Users"
    icon = "user"
    menu_order = 300
    copy_view_enabled = False
    add_view_class = UserCreateView
    edit_view_class = UserEditView
    list_display: ClassVar[list[str]] = ["username", "email", "role", "is_active", "date_joined"]
    list_filter: ClassVar[list[str]] = ["role", "is_active"]
    search_fields: ClassVar[list[str]] = ["username", "email"]
    panels: ClassVar[list] = [
        MultiFieldPanel(
            [
                FieldPanel("username"),
                FieldPanel("email"),
                FieldPanel("first_name"),
                FieldPanel("last_name"),
            ],
            heading="Personal info",
        ),
        MultiFieldPanel(
            [
                FieldPanel("role"),
                FieldPanel("is_active"),
            ],
            heading="Role & status",
        ),
    ]


register_snippet(UserViewSet)
