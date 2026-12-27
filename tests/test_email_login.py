from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from audit.models import AuditLog, Event, Result


User = get_user_model()
PASSWORD = "Library-Reader-92!"


class EmailLoginTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("reader#1234", "Reader@Example.COM", PASSWORD)

    def login(self, identifier, password=PASSWORD, *, path=None, client=None):
        return (client or self.client).post(path or reverse("accounts:login"), {
            "username": identifier, "password": password,
        })

    def test_email_works_on_both_routes_with_existing_password_and_audit(self):
        for path in (reverse("accounts:login"), "/login/"):
            with self.subTest(path=path):
                client = Client()
                old_session = client.session.session_key
                self.assertRedirects(self.login("  rEAdER@example.com  ", path=path, client=client), "/", fetch_redirect_response=False)
                self.assertEqual(client.session["_auth_user_id"], str(self.user.pk))
                self.assertNotEqual(client.session.session_key, old_session)
        self.assertEqual(AuditLog.objects.filter(event=Event.LOGIN, actor=self.user, result=Result.SUCCESS).count(), 2)

    def test_email_longer_than_the_username_limit(self):
        email = "a" * 60 + "@" + "b" * 50 + "." + "c" * 50 + ".com"
        self.user.email = email
        self.user.save(update_fields=["email"])
        self.assertRedirects(self.login(email.upper()), "/", fetch_redirect_response=False)
        self.assertEqual(self.client.session["_auth_user_id"], str(self.user.pk))

    def test_old_username_without_email_still_works(self):
        self.user.email = ""
        self.user.save(update_fields=["email"])
        self.assertRedirects(self.login(self.user.username), "/", fetch_redirect_response=False)
        self.assertEqual(self.client.session["_auth_user_id"], str(self.user.pk))

    def test_unknown_wrong_password_and_inactive_have_same_error(self):
        inactive = User.objects.create_user("inactive", "inactive@example.com", PASSWORD, is_active=False)
        for identifier, password in (
            ("missing@example.com", PASSWORD), (self.user.email, "wrong password"), (inactive.email, PASSWORD),
        ):
            with self.subTest(identifier=identifier):
                response = self.login(identifier, password)
                self.assertContains(response, "邮箱、用户名或密码不正确。")
                self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(AuditLog.objects.filter(event=Event.LOGIN, result=Result.DENIED).count(), 3)

    def test_legacy_duplicate_email_disables_email_login_not_username_login(self):
        another_password = "Another-Reader-15!"
        other = User.objects.create_user("other#4321", self.user.email.lower(), another_password)
        for password in (PASSWORD, another_password):
            self.assertContains(self.login(self.user.email, password), "邮箱、用户名或密码不正确。")
            self.assertNotIn("_auth_user_id", self.client.session)
        self.assertRedirects(self.login(other.username, another_password), "/", fetch_redirect_response=False)
        self.assertEqual(self.client.session["_auth_user_id"], str(other.pk))

    def test_legacy_email_shaped_username_keeps_priority_without_password_fallback(self):
        legacy_password = "Legacy-Reader-16!"
        legacy = User.objects.create_user(self.user.email, password=legacy_password)
        self.assertContains(self.login(self.user.email), "邮箱、用户名或密码不正确。")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertRedirects(self.login(self.user.email, legacy_password), "/", fetch_redirect_response=False)
        self.assertEqual(self.client.session["_auth_user_id"], str(legacy.pk))

    def test_lookup_does_not_treat_different_accents_as_the_same_email(self):
        self.user.email = "reader@café.example"
        self.user.save(update_fields=["email"])
        self.assertContains(self.login("reader@cafe.example"), "邮箱、用户名或密码不正确。")
        self.assertRedirects(self.login(self.user.email), "/", fetch_redirect_response=False)

    def test_email_and_username_share_throttle_across_routes(self):
        for number in range(10):
            identifier = self.user.email.upper() if number % 2 else self.user.username
            self.assertEqual(self.login(identifier, "incorrect", path="/login/").status_code, 200)
        for identifier in (self.user.email.lower(), self.user.username):
            response = self.login(identifier)
            self.assertEqual(response.status_code, 429)
            self.assertEqual(response["Retry-After"], "900")
        self.assertEqual(AuditLog.objects.filter(event=Event.LOGIN, result=Result.LIMITED).count(), 1)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_operator_login_stays_username_only_and_shares_account_throttle(self):
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        url = reverse("operations:login")
        self.assertEqual(self.login(self.user.email, path=url).status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertRedirects(self.login(self.user.username, path=url), reverse("operations:index"))
        for _ in range(9):
            self.assertEqual(self.login(self.user.email, "incorrect", client=Client()).status_code, 200)
        self.assertEqual(self.login(self.user.username, path=url, client=Client()).status_code, 429)

    @override_settings(PUBLIC_REGISTRATION=True)
    def test_registration_and_profile_reject_reusing_email(self):
        registration = self.client.post(reverse("accounts:register"), {
            "username": "new", "email": self.user.email.lower(), "password1": PASSWORD, "password2": PASSWORD,
        })
        self.assertFormError(registration.context["form"], "email", "该邮箱不能用于此账号，请换一个邮箱。")
        other = User.objects.create_user("other", password=PASSWORD)
        self.client.force_login(other)
        profile = self.client.post(reverse("accounts:profile"), {"email": self.user.email.lower()})
        self.assertFormError(profile.context["form"], "email", "该邮箱不能用于此账号，请换一个邮箱。")
        other.refresh_from_db()
        self.assertEqual(other.email, "")

    def test_profile_email_change_enables_new_identifier(self):
        self.client.force_login(self.user)
        url = reverse("accounts:profile")
        self.assertRedirects(self.client.post(url, {"email": "new-reader@example.com"}), url)
        self.client.logout()
        self.assertContains(self.login(self.user.email), "邮箱、用户名或密码不正确。")
        self.assertRedirects(self.login("NEW-reader@example.com"), "/", fetch_redirect_response=False)
        self.assertEqual(self.client.session["_auth_user_id"], str(self.user.pk))
