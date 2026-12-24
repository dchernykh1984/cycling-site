"""Who opens a model in Wagtail's admin, by role rather than by the group's model permissions."""

from wagtail.permission_policies import ModelPermissionPolicy

from accounts import roles


class RolePolicy(ModelPermissionPolicy):
    """Whoever holds ``role`` or above does everything with the model; ``delete`` names a higher one for deleting."""

    def __init__(self, model, role, delete=None):
        super().__init__(model)
        self.role, self.delete = role, delete or role

    def user_has_permission(self, user, action):
        return roles.at_least(user, self.delete if action == "delete" else self.role)
