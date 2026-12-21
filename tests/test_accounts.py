from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import connections
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse

from accounts.forms import RegistrationForm
from accounts.models import UsernameSuffix
from accounts.services import save_registered_user
from audit.models import AuditLog, Event, Result


User = get_user_model()
PASSWORD = "Project-library-2B"


class AccountTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("member", password=PASSWORD)

    def test_registration_stores_a_password_hash(self):
        response = self.client.post(reverse("accounts:register"), {
            "username": "new-member", "email": "new@example.com",
            "password1": PASSWORD, "password2": PASSWORD,
        }, follow=True)
        self.assertRedirects(response, reverse("accounts:login"))
        user = User.objects.get(email="new@example.com")
        self.assertRegex(user.username, r"^new-member#[0-9]{4}$")
        self.assertContains(response, user.username)
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))
        login = self.client.post(reverse("accounts:login"), {"username": user.username, "password": PASSWORD})
        self.assertEqual(login.status_code, 302)
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    @patch("accounts.services.secrets.randbelow", side_effect=[1234, 1234, 7, 7, 9876])
    def test_repeated_base_names_and_suffix_collisions(self, random_number):
        for name in ("member", "member", "other"):
            response = self.client.post("/register/", {
                "username": name, "password1": PASSWORD, "password2": PASSWORD,
            })
            self.assertEqual(response.status_code, 302)
        self.assertSetEqual(set(User.objects.values_list("username", flat=True)),
                            {"member", "member#1234", "member#0007", "other#9876"})
        self.assertEqual(UsernameSuffix.objects.count(), 3)

    def test_password_character_policy(self):
        def registration(password):
            return RegistrationForm({"username": "reader", "password1": password, "password2": password})

        for symbol in "@_-!/":
            with self.subTest(symbol=symbol):
                self.assertTrue(registration("RoadMap932" + symbol).is_valid())
        for invalid in ("roadmap932!", "ROADMAP932!", "RoadMapABC!", "RoadMap932",
                        "RoadMap932!#", "RoadMap932! ", "RoadMap932!字", "RoadMap９３２!", "Aa1!"):
            with self.subTest(invalid=invalid):
                self.assertIn("password2", registration(invalid).errors)

    def test_change_rejects_disallowed_symbol_and_preserves_password(self):
        self.client.force_login(self.user)
        invalid = "Library-map:green-9"
        response = self.client.post(reverse("accounts:password"), {
            "old_password": PASSWORD, "new_password1": invalid, "new_password2": invalid,
        })
        self.assertContains(response, "每类至少一个")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_correct_login_rotates_session_and_records_audit(self):
        session = self.client.session
        prior = session.session_key
        response = self.client.post(reverse("accounts:login"), {
            "username": self.user.username, "password": PASSWORD,
        })
        self.assertEqual(response.status_code, 302)
        self.assertNotEqual(self.client.session.session_key, prior)
        self.assertTrue(AuditLog.objects.filter(event=Event.LOGIN, actor=self.user).exists())

    def test_bad_login_records_denial(self):
        response = self.client.post(reverse("accounts:login"), {
            "username": self.user.username, "password": "wrong-password",
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertTrue(AuditLog.objects.filter(event=Event.LOGIN, result=Result.DENIED).exists())

    def test_logout_requires_post_and_clears_session(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("accounts:logout")), reverse("accounts:login"))
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertTrue(AuditLog.objects.filter(event=Event.LOGOUT, actor=self.user).exists())

    def test_password_update_preserves_current_session(self):
        self.client.force_login(self.user)
        old_key = self.client.session.session_key
        new_password = "Library-map9/green-yellow"
        response = self.client.post(reverse("accounts:password"), {
            "old_password": PASSWORD,
            "new_password1": new_password,
            "new_password2": new_password,
        })
        self.assertRedirects(response, reverse("accounts:profile"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(new_password))
        self.assertNotEqual(self.client.session.session_key, old_key)
        self.assertIn("_auth_user_id", self.client.session)

    def test_profile_updates_current_user(self):
        self.client.force_login(self.user)
        self.assertRedirects(self.client.post(reverse("accounts:profile"), {
            "first_name": "Cheng", "last_name": "Lin", "email": "member@example.com",
        }), reverse("accounts:profile"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "member@example.com")

    def test_login_limit_is_shared_between_clients(self):
        for _ in range(10):
            self.client.post(reverse("accounts:login"), {
                "username": self.user.username,
            })
        response = Client().post(reverse("accounts:login"), {
            "username": self.user.username, "password": PASSWORD,
        })
        self.assertEqual(response.status_code, 429)

    def test_csrf_blocks_profile_changes(self):
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.user)
        self.assertEqual(browser.post(reverse("accounts:profile"), {"first_name": "New"}).status_code, 403)

    @override_settings(SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True)
    def test_secure_session_cookie_attributes(self):
        response = self.client.post(reverse("accounts:login"), {
            "username": self.user.username, "password": PASSWORD,
        }, secure=True)
        cookie = response.cookies["sessionid"]
        self.assertTrue(cookie["secure"])
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")

    def test_audit_history_requires_permission(self):
        self.client.force_login(self.user)
        url = reverse("audit:history")
        self.assertEqual(self.client.get(url).status_code, 403)
        self.user.user_permissions.add(Permission.objects.get(codename="view_auditlog"))
        self.assertEqual(self.client.get(url).status_code, 200)

    @override_settings(AUDIT_USE_PROXY_IP=True)
    def test_proxy_ip_is_used_in_audit(self):
        self.client.post(reverse("accounts:login"), {"username": self.user.username},
                         HTTP_X_REAL_IP="203.0.113.8", HTTP_X_FORWARDED_FOR="203.0.113.77")
        self.assertEqual(AuditLog.objects.get(event=Event.LOGIN).ip, "203.0.113.8")


class RegistrationConcurrencyTests(TransactionTestCase):
    def test_two_users_claiming_the_same_suffix(self):
        start = Barrier(2, timeout=10)
        save = User.save

        def simultaneous_save(user, **kwargs):
            if user.username.endswith("#1234"):
                start.wait()
            save(user, **kwargs)

        def register(name):
            try:
                save_registered_user(User(username=name))
            finally:
                connections.close_all()

        with patch("accounts.services.secrets.randbelow", side_effect=[1234, 1234, 5678]), \
                patch.object(User, "save", simultaneous_save), ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(register, ["alpha", "beta"]))
        self.assertEqual(User.objects.count(), 2)
        self.assertCountEqual(UsernameSuffix.objects.values_list("suffix", flat=True), ["1234", "5678"])
        for entry in UsernameSuffix.objects.select_related("user"):
            self.assertTrue(entry.user.username.endswith("#" + entry.suffix))
