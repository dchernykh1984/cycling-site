from typing import ClassVar

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.core.exceptions import ValidationError

from accounts import roles
from accounts.models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "role", "is_staff", "is_active")
    list_filter = ("role", "is_staff", "is_active")
    fieldsets = [*(BaseUserAdmin.fieldsets or []), ("Role", {"fields": ("role",)})]  # noqa: RUF012
    add_fieldsets = [*(BaseUserAdmin.add_fieldsets or []), ("Role", {"fields": ("role",)})]  # noqa: RUF012

    PRIVILEGE_FIELDS: ClassVar[tuple[str, ...]] = (
        "is_staff",
        "is_superuser",
        "groups",
        "user_permissions",
    )

    def get_readonly_fields(self, request, obj=None):
        readonly = list(super().get_readonly_fields(request, obj))
        if not roles.at_least(request.user, User.Role.OWNER):
            readonly.extend(f for f in self.PRIVILEGE_FIELDS if f not in readonly)
        return readonly

    def get_form(self, request, obj=None, **kwargs):
        """Restrict role changes to those the editing user is permitted to make."""
        base_form = super().get_form(request, obj, **kwargs)
        editor = request.user

        class RoleRestrictedForm(base_form):  # type: ignore[valid-type]
            def clean_role(self):
                role = self.cleaned_data.get("role")
                active = self.cleaned_data.get("is_active", True)
                refusal = roles.role_change_refusal(editor, obj, role, active=active) if role else ""
                if refusal:
                    raise ValidationError(refusal)
                return role

        return RoleRestrictedForm

    def get_deleted_objects(self, objs, request):
        """The delete page and the list's action, neither of which deletes what is protected, keep the site an owner."""
        deleted, counts, perms_needed, protected = super().get_deleted_objects(objs, request)
        refusal = roles.leaving_refusal(objs)
        return deleted, counts, perms_needed, [refusal, *protected] if refusal else protected
