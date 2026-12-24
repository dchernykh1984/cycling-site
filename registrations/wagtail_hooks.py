from typing import ClassVar

from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import DeleteView as SnippetDeleteView
from wagtail.snippets.views.snippets import SnippetViewSet

from accounts import roles
from accounts.admin_policy import RolePolicy

from .models import Team


class TeamSoftDeleteView(SnippetDeleteView):
    def delete_action(self) -> None:
        self.object.is_deleted = True
        self.object.save(update_fields=["is_deleted"])


class TeamViewSet(SnippetViewSet):
    model = Team
    permission_policy = RolePolicy(Team, roles.Role.ADMIN)
    menu_label = "Teams"
    icon = "group"
    menu_order = 400
    delete_view_class = TeamSoftDeleteView
    list_display: ClassVar[list[str]] = ["name", "is_deleted", "created_at"]
    list_filter: ClassVar[list[str]] = ["is_deleted"]
    search_fields: ClassVar[list[str]] = ["name"]


register_snippet(TeamViewSet)
