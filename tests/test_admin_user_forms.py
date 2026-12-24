"""Wagtail's admin and the members' accounts: the site's own list and form (accounts.wagtail_hooks) hold the rules of
accounts.roles, Wagtail's own Users section, which knows none of them, is an owner's, and an owner given a lower role
is an owner no more (the audit of 2026-12-24)."""

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from registrations.models import Team

SITE_LIST = "wagtailsnippets_accounts_user"


class AdminUserFormTests(TestCase):
    def setUp(self):
        self.boss = self._person("boss", User.Role.ADMIN)
        self.owner = self._person("own", User.Role.OWNER)
        self.rider = self._person("rider", User.Role.PARTICIPANT)

    def _person(self, name, role):
        return User.objects.create_user(name, f"{name}@example.com", "Pass123!", role=role)

    def _edit(self, editor, target, **change):
        """The site's own form for ``target``, as ``editor`` sends it; a field given None is left out."""
        self.client.force_login(editor)
        data = {"username": target.username, "email": target.email, "role": target.role, "is_active": "on"} | change
        return self.client.post(
            reverse(f"{SITE_LIST}:edit", args=[target.pk]), {k: v for k, v in data.items() if v is not None}
        )

    def _row(self, person):
        return User.objects.values_list("role", "is_active", "is_superuser", "email").get(pk=person.pk)

    def test_an_admin_does_not_change_an_owner(self):
        before = self._row(self.owner)
        for change in (
            {"role": User.Role.ADMIN, "is_active": None, "email": "x@example.com"},
            {"email": "x@example.com"},
        ):
            with self.subTest(change=change):
                self.assertEqual(self._edit(self.boss, self.owner, **change).status_code, 200)
                self.assertEqual(self._row(self.owner), before)

    def test_a_role_an_admin_may_not_give_is_refused_in_the_form(self):
        page = self._edit(self.boss, self.rider, role=User.Role.OWNER)
        self.assertEqual(page.status_code, 200)
        self.assertTrue(page.context["form"].errors["role"])
        self.assertEqual(self._row(self.rider)[0], User.Role.PARTICIPANT)

    def test_what_an_admin_and_an_owner_may_change_is_saved(self):
        self.assertEqual(self._edit(self.boss, self.rider, role=User.Role.ORGANIZER).status_code, 302)
        self.assertEqual(self._row(self.rider)[0], User.Role.ORGANIZER)
        self.assertEqual(self._edit(self.owner, self.boss, role=User.Role.PARTICIPANT).status_code, 302)
        self.assertEqual(self._row(self.boss)[0], User.Role.PARTICIPANT)

    def test_wagtails_own_user_forms_are_an_owners(self):
        edit = reverse("wagtailusers_users:edit", args=[self.rider.pk])
        self.client.force_login(self.boss)
        self.client.post(edit, {"username": "rider", "email": "rider@example.com", "is_superuser": "on"})
        self.assertEqual(self._row(self.rider)[2], False)
        for name, args in (("index", []), ("add", []), ("edit", [self.rider.pk])):
            url = reverse(f"wagtailusers_users:{name}", args=args)
            with self.subTest(url=url):
                self.client.force_login(self.boss)
                self.assertEqual(self.client.get(url).status_code, 302)
                self.client.force_login(self.owner)
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_an_owner_given_a_lower_role_keeps_none_of_an_owners_rights(self):
        second = self._person("second", User.Role.OWNER)
        self._edit(self.owner, second, role=User.Role.PARTICIPANT)
        second.refresh_from_db()
        self.assertEqual((second.role, second.is_staff, second.is_superuser), (User.Role.PARTICIPANT, False, False))
        self.client.force_login(second)
        self.assertEqual(self.client.get("/admin/").status_code, 302)

    def test_the_last_owner_keeps_the_role_until_there_is_another(self):
        """Nobody on the site could give it back. One switched off counts for nobody: they cannot sign in."""
        away = self._person("away", User.Role.OWNER)
        User.objects.filter(pk=away.pk).update(is_active=False)
        page = self._edit(self.owner, self.owner, role=User.Role.ADMIN)
        self.assertEqual(page.status_code, 200)
        self.assertTrue(page.context["form"].errors["role"])
        self.assertEqual(self._row(self.owner)[0], User.Role.OWNER)
        self.assertEqual(self._edit(self.owner, self.owner, email="new@example.com").status_code, 302)
        self._person("second", User.Role.OWNER)
        self.assertEqual(self._edit(self.owner, self.owner, role=User.Role.ADMIN).status_code, 302)
        self.assertEqual(self._row(self.owner)[0], User.Role.ADMIN)

    def test_a_superuser_whose_role_was_never_set_keeps_the_marks(self):
        root = User.objects.create_superuser("root", "root@example.com", "Pass123!")
        root.first_name = "Root"
        root.save()
        root.refresh_from_db()
        self.assertTrue(root.is_staff and root.is_superuser)

    def test_the_admins_keep_the_teams(self):
        team = Team.objects.create(name="A team")
        self.client.force_login(self.boss)
        for name, args in (("list", []), ("add", []), ("edit", [team.pk]), ("delete", [team.pk])):
            url = reverse(f"wagtailsnippets_registrations_team:{name}", args=args)
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)
