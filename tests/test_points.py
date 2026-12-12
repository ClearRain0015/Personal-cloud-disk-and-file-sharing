from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse

from audit.models import AuditLog, Event
from drive.models import DriveSpace
from drive.services import ensure_space
from points.models import Entry, PointsAccount
from points.services import PACK_BYTES

from .test_drive import PrivateStorageMixin


User = get_user_model()


def redeem(client, key):
    return client.post(reverse("api:redeem"), {"request_id": str(key)}, content_type="application/json")


class PointsTests(PrivateStorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.owner = User.objects.create_user("member")
        self.client.force_login(self.owner)

    def test_daily_reward_and_replay_across_form_and_api(self):
        self.assertFalse(self.client.get(reverse("api:points")).json()["checked_in"])
        first = self.client.post(reverse("api:check_in")).json()
        self.assertTrue(first["created"])
        duplicate = self.client.post(reverse("api:check_in")).json()
        self.assertEqual(duplicate, {"created": False, "entry": first["entry"]})
        self.assertRedirects(self.client.post(reverse("points:check_in")), reverse("points:index"))
        self.assertEqual(PointsAccount.objects.get().balance, 10)
        self.assertEqual(Entry.objects.count(), 1)
        self.assertEqual(AuditLog.objects.filter(event=Event.CHECK_IN).count(), 1)

    def test_shanghai_midnight(self):
        before = datetime(2026, 12, 11, 15, 59, 59, tzinfo=timezone.utc)
        after = datetime(2026, 12, 11, 16, tzinfo=timezone.utc)
        for instant, day in [(before, "2026-12-11"), (after, "2026-12-12")]:
            with patch("django.utils.timezone.now", return_value=instant):
                result = self.client.post(reverse("api:check_in")).json()
                self.assertEqual(result["entry"]["checkin_date"], day)
        self.assertEqual(PointsAccount.objects.get().balance, 20)

    def test_replay_returns_original_after_later_transactions(self):
        PointsAccount.objects.create(owner=self.owner, balance=100)
        key = uuid4()
        first = redeem(self.client, key).json()
        self.assertTrue(first["created"])
        self.assertEqual(first["entry"]["points"], -50)
        self.assertEqual(first["entry"]["granted_bytes"], 104857600)
        self.assertEqual(first["entry"]["balance_after"], 50)
        self.assertTrue(redeem(self.client, uuid4()).json()["created"])
        self.assertEqual(redeem(self.client, key).json(), {"created": False, "entry": first["entry"]})
        self.assertEqual(PointsAccount.objects.get().balance, 0)
        self.assertEqual(Entry.objects.count(), 2)

    def test_form_key_remains_valid_for_api_retry(self):
        PointsAccount.objects.create(owner=self.owner, balance=100)
        response = self.client.get(reverse("points:index"))
        key = response.context["request_id"]
        self.assertContains(response, str(key))
        for _ in range(2):
            self.assertRedirects(self.client.post(reverse("points:redeem"), {"request_id": key}),
                                 reverse("points:index"))
        self.assertFalse(redeem(self.client, key).json()["created"])
        self.assertEqual(PointsAccount.objects.get().balance, 50)
        self.assertEqual(Entry.objects.count(), 1)

    @override_settings(DRIVE_QUOTA_BYTES=4)
    def test_five_checkins_allow_previously_rejected_upload(self):
        space = ensure_space(self.owner)
        url = reverse("drive:upload", args=[space.root_folder_id])

        def upload():
            return self.client.post(url, {"file": SimpleUploadedFile("file.txt", b"hello")})

        self.assertEqual(upload().status_code, 400)
        for day in range(1, 6):
            instant = datetime(2026, 12, day, 5, tzinfo=timezone.utc)
            with patch("django.utils.timezone.now", return_value=instant):
                self.client.post(reverse("api:check_in"))
        self.assertTrue(redeem(self.client, uuid4()).json()["created"])
        self.assertEqual(upload().status_code, 302)
        space.refresh_from_db()
        self.assertEqual((space.used_bytes, space.quota_bytes), (5, 4 + PACK_BYTES))

    def test_cap_and_retry_of_last_pack(self):
        PointsAccount.objects.create(owner=self.owner, balance=550)
        for _ in range(10):
            key = uuid4()
            self.assertTrue(redeem(self.client, key).json()["created"])
        self.assertFalse(redeem(self.client, key).json()["created"])
        rejected = redeem(self.client, uuid4())
        self.assertEqual(rejected.status_code, 409)
        self.assertEqual(rejected.json()["error"]["code"], "limit_reached")
        summary = self.client.get(reverse("api:points")).json()
        self.assertEqual((summary["balance"], summary["packs_left"], summary["redeemed_bytes"]),
                         (50, 0, 1000 * 1024**2))

    def test_insufficient_and_invalid_requests(self):
        for data in ["{", "null", "{}", '{"request_id":"bad"}']:
            response = self.client.post(reverse("api:redeem"), data, content_type="application/json")
            self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.post(reverse("api:redeem")).status_code, 415)
        self.assertEqual(redeem(self.client, uuid4()).json()["error"]["code"], "insufficient_points")
        self.assertFalse(DriveSpace.objects.exists())
        self.assertFalse(Entry.objects.exists())

    def test_account_isolation(self):
        key = uuid4()
        for user in [self.owner, User.objects.create_user("other")]:
            self.client.force_login(user)
            PointsAccount.objects.create(owner=user, balance=50)
            result = redeem(self.client, key).json()
            self.assertTrue(result["created"])
            page = self.client.get(reverse("api:points_history")).json()
            self.assertEqual(page["items"], [result["entry"]])

    def test_csrf_and_authentication(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.get(reverse("api:points")).status_code, 401)
        self.assertEqual(client.get(reverse("api:points_history")).status_code, 401)
        client.force_login(self.owner)
        token = client.get(reverse("api:points")).json()["csrf_token"]
        for name in ["api:redeem", "api:check_in"]:
            self.assertEqual(client.get(reverse(name)).status_code, 405)
            self.assertEqual(client.post(reverse(name)).status_code, 403)
        self.assertTrue(client.post(reverse("api:check_in"), HTTP_X_CSRFTOKEN=token).json()["created"])

    def test_failure_after_credit_rolls_back_and_allows_retry(self):
        account = PointsAccount.objects.create(owner=self.owner, balance=50)
        space = ensure_space(self.owner)
        old = space.quota_bytes
        key = uuid4()
        with patch("points.services.record", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            redeem(self.client, key)
        account.refresh_from_db()
        space.refresh_from_db()
        self.assertEqual((account.balance, account.redeemed_bytes, space.quota_bytes), (50, 0, old))
        self.assertFalse(Entry.objects.exists())
        self.assertTrue(redeem(self.client, key).json()["created"])


@override_settings(DRIVE_QUOTA_BYTES=128)
class ConcurrentPointsTests(TransactionTestCase):
    def setUp(self):
        self.owner = User.objects.create_user("parallel")

    def parallel(self, action):
        start = Barrier(4, timeout=15)

        def send(number):
            try:
                client = Client()
                client.force_login(self.owner)
                start.wait()
                response = action(client, number)
                return response.status_code, response.json()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=4) as pool:
            return list(pool.map(send, range(4)))

    def test_concurrent_first_checkin(self):
        results = self.parallel(lambda client, _: client.post(reverse("api:check_in")))
        self.assertEqual(sum(data["created"] for _, data in results), 1)
        self.assertEqual(Entry.objects.count(), 1)
        self.assertEqual(PointsAccount.objects.get().balance, 10)
        self.assertEqual(AuditLog.objects.filter(event=Event.CHECK_IN).count(), 1)

    def test_concurrent_same_key_with_enough_for_four(self):
        PointsAccount.objects.create(owner=self.owner, balance=200)
        key = uuid4()
        results = self.parallel(lambda client, _: redeem(client, key))
        self.assertEqual(sum(data["created"] for _, data in results), 1)
        self.assertEqual(len({data["entry"]["id"] for _, data in results}), 1)
        self.assertEqual(PointsAccount.objects.get().balance, 150)
        self.assertEqual(DriveSpace.objects.get().quota_bytes, 128 + PACK_BYTES)
        self.assertEqual(Entry.objects.count(), 1)
        self.assertEqual(AuditLog.objects.filter(event=Event.REDEEM).count(), 1)

    def test_distinct_keys_compete_for_last_points(self):
        PointsAccount.objects.create(owner=self.owner, balance=50)
        results = self.parallel(lambda client, _: redeem(client, uuid4()))
        self.assertCountEqual([code for code, _ in results], [200, 409, 409, 409])
        self.assertEqual(PointsAccount.objects.get().balance, 0)
        self.assertEqual(DriveSpace.objects.get().quota_bytes, 128 + PACK_BYTES)
