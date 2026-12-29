"""Wagtail's admin and the members' accounts: the site's own list and form (accounts.wagtail_hooks) hold the rules of
accounts.roles, Wagtail's own Users section, which knows none of them, is an owner's, and an owner given a lower role
is an owner no more (the audit of 2026-12-24)."""

from urllib.parse import urlencode

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from registrations.models import Team

SITE_LIST = "wagtailsnippets_accounts_user"
#: Where an owner deletes accounts: the two admins, each one account at a time and many at once
MANY_AT_ONCE = ("the site's list, many", "Django's admin, many")
DOORS = ("the site's list", "Django's admin", *MANY_AT_ONCE)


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

    def test_the_last_owner_is_not_switched_off_in_either_admin(self):
        """An owner who cannot sign in gives nobody a role."""
        for name, send in {"the site's list": self._edit, "Django's admin": self._edit_in_django}.items():
            with self.subTest(name):
                page = send(self.owner, self.owner, is_active=None)
                self.assertContains(page, "make somebody else an owner first")
                self.assertTrue(self._row(self.owner)[1])
                second = self._person("second", User.Role.OWNER)
                self.assertEqual(send(self.owner, self.owner, is_active=None).status_code, 302)
                self.assertFalse(self._row(self.owner)[1])
                second.delete()
                User.objects.filter(pk=self.owner.pk).update(is_active=True)

    def test_a_superuser_with_no_owner_beside_them_is_not_switched_off(self):
        self.owner.delete()
        root = User.objects.create_superuser("root", "root@example.com", "Pass123!")
        self.assertContains(self._edit(root, root, is_active=None), "make somebody else an owner first")
        self.assertTrue(self._row(root)[1])

    def test_neither_admin_deletes_the_last_owner(self):
        """Nobody could give an owner's role back. One switched off counts for nobody: they cannot sign in."""
        away = self._person("away", User.Role.OWNER)
        User.objects.filter(pk=away.pk).update(is_active=False)
        self.client.force_login(self.owner)
        for door in DOORS:
            with self.subTest(door):
                self.assertContains(self._delete(door, self.owner), "make somebody else an owner first")
                self.assertTrue(User.objects.filter(pk=self.owner.pk).exists())

    def test_all_the_owners_picked_together_stay_and_so_does_who_was_picked_with_them(self):
        people = [self.rider, self.owner, self._person("second", User.Role.OWNER)]
        self.client.force_login(self.owner)
        for door in MANY_AT_ONCE:
            with self.subTest(door):
                self.assertContains(self._delete(door, *people), "make somebody else an owner first")
                self.assertEqual(User.objects.filter(pk__in=[person.pk for person in people]).count(), 3)

    def test_an_owner_deletes_themselves_while_another_stays(self):
        for door in DOORS:
            with self.subTest(door):
                me = self._person("me", User.Role.OWNER)
                self.client.force_login(me)
                self._delete(door, me)
                self.assertFalse(User.objects.filter(pk=me.pk).exists())

    def _delete(self, door, *people):
        """What the one signed in sees after deleting ``people``, or the first of them where a page is for one."""
        ids = [person.pk for person in people]
        picked = urlencode({"id": ids}, doseq=True)
        address, sent = {
            "the site's list": (reverse(f"{SITE_LIST}:delete", args=ids[:1]), {}),
            "the site's list, many": (
                f"{reverse('wagtail_bulk_action', args=['accounts', 'user', 'delete'])}?{picked}",
                {},
            ),
            "Django's admin": (reverse("admin:accounts_user_delete", args=ids[:1]), {"post": "yes"}),
            "Django's admin, many": (
                reverse("admin:accounts_user_changelist"),
                {"action": "delete_selected", "_selected_action": ids, "post": "yes"},
            ),
        }[door]
        return self.client.post(address, sent, follow=True)

    def _edit_in_django(self, editor, target, **change):
        joined = {"date_joined_0": "2026-01-01", "date_joined_1": "00:00:00"}
        data = {"username": target.username, "email": target.email, "role": target.role, "is_active": "on"}
        sent = {k: v for k, v in (data | joined | change).items() if v is not None}
        self.client.force_login(editor)
        return self.client.post(reverse("admin:accounts_user_change", args=[target.pk]), sent)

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
