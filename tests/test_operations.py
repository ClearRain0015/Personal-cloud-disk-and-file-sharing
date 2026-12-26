from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from audit.models import AuditLog, Event, Result
from game.models import Runner
from points.models import Entry, PointsAccount

from .test_delivery import DeliverySetup


User = get_user_model()
PASSWORD = "Campus-Drive-234"


def staff(name, *permissions):
    user = User.objects.create_user(name, is_staff=True)
    user.user_permissions.add(*Permission.objects.filter(codename__in=permissions))
    return user


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class OperatorLoginTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser("operator", password=PASSWORD)
        cls.member = User.objects.create_user("student", password=PASSWORD)
        cls.disabled = User.objects.create_user("disabled", password=PASSWORD, is_staff=True, is_active=False)
        cls.worker = User.objects.create_user("worker", password=PASSWORD, is_staff=True)

    def login(self, user, **fields):
        return self.client.post("/ops/login/", {"username": user.username, "password": PASSWORD, **fields})

    @override_settings(PUBLIC_REGISTRATION=False)
    def test_admin_link_stays_visible_and_registration_is_separate(self):
        for path in ("/login/", "/account/login/"):
            self.assertContains(self.client.get(path), 'href="/ops/login/"')
        page = self.client.get("/ops/login/")
        self.assertContains(page, 'href="/account/login/"')
        self.assertNotContains(page, "/account/register/")
        self.assertIn("no-store", page["Cache-Control"])

    def test_staff_only_and_no_session_on_failure(self):
        for user in (self.disabled, self.member):
            self.assertEqual(self.login(user, is_staff="true").status_code, 200)
            self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(AuditLog.objects.filter(
            event=Event.LOGIN, object_type="operations", result=Result.DENIED,
        ).count(), 2)
        self.assertRedirects(self.login(self.worker), "/ops/")
        self.assertEqual(self.client.get("/ops/auth/user/").status_code, 403)

    def test_success_logout_and_return_to_requested_admin_page(self):
        path = "/ops/sharing/sharelink/?q=writer"
        response = self.client.get(path, follow=True)
        self.assertEqual(response.context["next"], path)
        self.assertRedirects(self.login(self.admin, next=path), path)
        self.assertTrue(AuditLog.objects.filter(actor=self.admin, object_type="operations",
                                                event=Event.LOGIN, result=Result.SUCCESS).exists())
        self.assertEqual(self.client.post("/ops/logout/").status_code, 302)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_only_internal_operations_targets(self):
        for target in ("https://example.org/", "/drive/", "/ops/../drive/", "/ops/login/"):
            self.assertRedirects(self.login(self.admin, next=target), "/ops/")
            self.client.logout()

    def test_csrf_and_shared_throttle(self):
        self.assertEqual(Client(enforce_csrf_checks=True).post("/ops/login/").status_code, 403)
        for _ in range(10):
            self.client.post("/account/login/", {"username": self.admin.username})
        self.assertEqual(self.login(self.admin).status_code, 429)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_suffixed_user_can_be_disabled_without_renaming(self):
        self.member.username = "学生#1234"
        self.member.save()
        self.login(self.admin)
        url = reverse("operations:auth_user_change", args=[self.member.pk])
        self.assertContains(self.client.get(url), self.member.username)
        response = self.client.post(url, {
            "username": "renamed", "first_name": "课程", "_save": "保存",
            "date_joined_0": self.member.date_joined.date().isoformat(), "date_joined_1": "12:00:00",
        })
        self.assertEqual(response.status_code, 302)
        self.member.refresh_from_db()
        self.assertEqual(self.member.username, "学生#1234")
        self.assertFalse(self.member.is_active)


class OperationsRecordsTests(DeliverySetup, TestCase):
    def setUp(self):
        super().setUp()
        self.issue()
        self.admin = User.objects.create_superuser("admin")
        self.operator = Client()
        self.operator.force_login(self.admin)
        self.links = "/ops/sharing/sharelink/"
        self.players = "/ops/game/runner/"
        self.player = Runner.objects.create(owner=self.owner, alias="旧昵称", best_score=810, coins=201,
                                            shields=2, magnets=1, progress={"steps": 64})

    def test_dashboard_and_read_only_details(self):
        self.client.post("/points/check-in/")
        account = PointsAccount.objects.get(owner=self.owner)
        entry = Entry.objects.get(account=account)
        page = self.operator.get("/ops/")
        for label in ("存储用量", "积分流水", "跑酷成绩与道具", "交付记录", "分享管理"):
            self.assertContains(page, label)
        for url, pk in [(self.links, self.link.pk), ("/ops/sharing/delivery/", self.link.pk),
                        ("/ops/points/entry/", entry.pk), ("/ops/points/pointsaccount/", account.pk),
                        ("/ops/drive/drivespace/", self.owner.pk), (self.players, self.player.pk)]:
            with self.subTest(url=url):
                self.assertEqual(self.operator.get(url).status_code, 200)
                detail = f"{url}{pk}/change/"
                response = self.operator.get(detail)
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, self.link.token_hash)
                self.assertNotContains(response, self.token)
                self.assertNotContains(response, self.file.storage_key)
                self.assertEqual(self.operator.post(detail, {"balance": 999, "coins": 999}).status_code, 403)
        self.assertContains(self.operator.get("/ops/points/entry/"), "每日签到")
        account.refresh_from_db()
        self.assertEqual(account.balance, 10)

    def test_view_only_users_cannot_run_moderation_actions(self):
        self.operator.force_login(staff("viewer", "view_sharelink", "view_runner"))
        for url, pk, action in [(self.links, self.link.pk, "revoke"), (self.players, self.player.pk, "reset_alias")]:
            self.assertNotContains(self.operator.get(url), f'value="{action}"')
            self.operator.post(url, {"action": action, "_selected_action": pk, "confirm": "yes"})
        self.player.refresh_from_db()
        self.link.refresh_from_db()
        self.assertIsNone(self.link.revoked_at)
        self.assertEqual(self.player.alias, "旧昵称")
        self.assertEqual(self.operator.get("/ops/points/entry/").status_code, 403)

    def test_confirmed_revocation_keeps_receipt_and_is_idempotent(self):
        self.download()
        self.reader.post(self.url("receive"))
        receipt = self.delivery().received_at
        self.assertIsNotNone(receipt)
        moderator = staff("moderator", "change_sharelink")
        self.operator.force_login(moderator)
        self.assertEqual(self.operator.post(reverse("sharing:revoke", args=[self.link.pk])).status_code, 404)
        post = {"action": "revoke", "_selected_action": self.link.pk}
        self.assertContains(self.operator.post(self.links, post), "确认撤销所选分享")
        self.link.refresh_from_db()
        self.assertIsNone(self.link.revoked_at)
        for _ in range(2):
            self.assertRedirects(self.operator.post(self.links, {**post, "confirm": "yes"}), self.links)
        self.assertEqual(self.reader.post(self.url("download")).status_code, 404)
        self.assertEqual(self.delivery().received_at, receipt)
        self.assertEqual(AuditLog.objects.filter(event=Event.SHARE_REVOKE, actor=moderator).count(), 1)

    def test_reset_alias_keeps_running_game_and_wallet(self):
        operator = staff("games", "change_runner")
        self.operator.force_login(operator)
        post = {"action": "reset_alias", "_selected_action": self.player.pk}
        self.assertContains(self.operator.post(self.players, post), "确认重置排行榜昵称")
        self.assertRedirects(self.operator.post(self.players, {**post, "confirm": "yes"}), self.players)
        self.player.refresh_from_db()
        self.assertEqual(self.player.alias, "")
        self.assertEqual((self.player.best_score, self.player.coins, self.player.shields, self.player.magnets),
                         (810, 201, 2, 1))
        self.assertEqual(self.player.progress, {"steps": 64})
        self.assertTrue(AuditLog.objects.filter(actor=operator, reason="重置排行榜昵称").exists())
