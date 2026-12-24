import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connections
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from audit.models import AuditLog, Event, Result
from content_safety.models import Scan, State
from drive import services as drive, storage
from drive.models import StoredFile
from sharing.models import Delivery, ShareAction, ShareLink

from .test_drive import PrivateStorageMixin
from .test_sharing import PASSWORD, accept, make_link, upload


User = get_user_model()


class DeliverySetup(PrivateStorageMixin):
    def setUp(self):
        super().setUp()
        self.owner = User.objects.create_user("publisher")
        self.recipient = User.objects.create_user("assistant")
        self.client.force_login(self.owner)
        self.root = drive.ensure_space(self.owner).root_folder
        self.file = upload(self.client, self.root)
        self.reader = Client()
        self.reader.force_login(self.recipient)

    def issue(self, **fields):
        self.link, self.token = make_link(
            self.client, self.file, recipient=self.recipient.username, require_receipt=True, **fields,
        )
        self.assertEqual(accept(self.reader, self.token).status_code, 302)

    def url(self, name):
        return reverse("sharing:" + name, args=[self.link.pk])

    def download(self, **fields):
        response = self.reader.post(self.url("download"), fields)
        self.assertTrue(response.streaming)
        return b"".join(response.streaming_content)

    def delivery(self):
        return Delivery.objects.get(pk=self.link.pk)


class DeliveryTests(DeliverySetup, TestCase):
    def test_requires_download_permission_and_specific_account(self):
        url = reverse("sharing:create", args=[self.file.pk])
        data = {"permission": "download", "expires_hours": 24, "require_receipt": "on"}
        for recipient, permission in [("", "download"), ("publisher", "download"), ("assistant", "view")]:
            response = self.client.post(url, {**data, "recipient": recipient, "permission": permission})
            self.assertTrue(response.context["form"].errors)
        self.assertFalse(ShareLink.objects.exists())

    def test_receipt_keeps_long_original_name_after_rename(self):
        name = "字" * 251 + ".txt"
        self.file = upload(self.client, self.root, name=name)
        self.issue()
        response = self.client.post(reverse("drive:rename", args=[self.file.pk]), {"name": "changed.txt"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.delivery().sent_name, name)

    def test_normal_public_and_targeted_shares_do_not_create_receipts(self):
        for username in ("", "assistant"):
            self.link, token = make_link(self.client, self.file, recipient=username)
            accept(self.reader, token)
            self.download()
            self.assertNotContains(self.reader.get(self.url("detail")), "确认收到")
            self.assertEqual(self.reader.post(self.url("receive")).status_code, 404)
        self.assertFalse(Delivery.objects.exists())

    def test_one_download_and_repeated_receipts_survive_revocation(self):
        self.issue(max_downloads=1)
        self.assertEqual(self.download(), b"Meeting notes")
        self.assertEqual(self.reader.post(self.url("download")).status_code, 403)
        self.assertIsNotNone(self.delivery().released_at)
        self.assertIsNone(self.delivery().received_at)
        for _ in range(2):
            self.assertRedirects(self.reader.post(self.url("receive")), self.url("detail"))
        delivery = self.delivery()
        self.assertGreaterEqual(delivery.received_at, delivery.released_at)
        self.assertEqual(self.link.accesses.filter(action=ShareAction.RECEIVE).count(), 1)
        event = AuditLog.objects.get(event=Event.SHARE_RECEIVE)
        self.assertEqual(event.actor, self.recipient)
        self.assertEqual(event.object_id, str(self.link.pk))
        self.assertNotContains(self.reader.get(self.url("detail")), "确认收到")
        self.client.post(self.url("revoke"))
        self.assertEqual(self.reader.post(self.url("receive")).status_code, 404)
        self.assertEqual(self.reader.post(self.url("download")).status_code, 404)
        history = self.client.get(self.url("access_log"))
        for text in ("已生成链接", "已访问", "已放行下载", "已签收", "已撤销", delivery.sha256):
            self.assertContains(history, text)
        self.assertNotContains(history, self.token)
        self.assertIn("no-store", history["Cache-Control"])
        self.assertEqual(self.reader.get(self.url("access_log")).status_code, 404)
        self.assertEqual(self.delivery().received_at, delivery.received_at)

    def test_preview_and_premature_receipt_cannot_mark_delivery(self):
        self.issue()
        self.assertEqual(self.reader.get(self.url("preview")).status_code, 200)
        self.assertContains(self.reader.post(self.url("receive")), "请先下载", status_code=409)
        self.assertIsNone(self.delivery().released_at)
        self.assertIsNone(self.delivery().received_at)

    def test_session_recipient_password_and_csrf_required(self):
        self.issue(password=PASSWORD)
        url = self.url("receive")
        self.assertEqual(self.reader.get(url).status_code, 405)
        self.assertEqual(self.reader.post(url).status_code, 403)
        self.assertNotContains(self.reader.get(self.url("detail")), self.delivery().sha256)
        self.reader.post(self.url("unlock"), {"password": PASSWORD})
        self.download()
        other = Client()
        self.assertEqual(other.post(url).status_code, 404)
        accept(other, self.token)
        self.assertEqual(other.post(url).status_code, 302)
        other.force_login(User.objects.create_user("wrong"))
        self.assertEqual(other.post(url).status_code, 403)
        self.assertEqual(accept(other, self.token).status_code, 403)
        strict = Client(enforce_csrf_checks=True)
        strict.cookies = self.reader.cookies.copy()
        self.assertEqual(strict.post(url).status_code, 403)
        self.assertIsNone(self.delivery().received_at)

    def test_snapshot_survives_rename_and_multiple_downloads(self):
        self.issue()
        StoredFile.objects.filter(pk=self.file.pk).update(display_name="revised.txt")
        self.download()
        first = self.delivery()
        self.download()
        self.assertEqual(first.released_at, self.delivery().released_at)
        self.assertEqual(first.sha256, hashlib.sha256(b"Meeting notes").hexdigest())
        self.assertContains(self.client.get(self.url("access_log")), "summary.txt")
        self.assertContains(self.reader.get(self.url("detail")), "revised.txt")

    def test_changed_bytes_prevent_release_and_preview(self):
        self.issue()
        storage.object_path(self.file.storage_key).write_bytes(b"Another report")
        self.assertEqual(self.reader.post(self.url("download")).status_code, 404)
        self.assertEqual(self.reader.get(self.url("preview")).status_code, 404)
        self.link.refresh_from_db()
        self.assertEqual(self.link.download_count, 0)
        self.assertIsNone(self.delivery().released_at)

    def test_sensitive_confirmation_is_not_release(self):
        self.file = upload(self.client, self.root, "synthetic.txt", b"13800138000")
        self.issue(max_downloads=1)
        self.assertContains(self.client.get(self.url("access_log")), "仅指定账号")
        prompt = self.reader.post(self.url("download"))
        self.assertIsNone(self.delivery().released_at)
        self.assertEqual(self.reader.post(self.url("receive")).status_code, 409)
        self.assertEqual(self.download(confirmation=prompt.context["confirmation"]), b"13800138000")
        self.assertEqual(self.reader.post(self.url("receive")).status_code, 302)

    def test_recheck_digest_policy_and_expiry_before_receipt(self):
        self.issue()
        self.download()
        scan = Scan.objects.get(pk=self.file.pk)
        Scan.objects.filter(pk=scan.pk).update(sha256="0" * 64)
        self.assertEqual(self.reader.post(self.url("receive")).status_code, 404)
        Scan.objects.filter(pk=scan.pk).update(sha256=scan.sha256, state=State.BLOCK)
        self.assertEqual(self.reader.post(self.url("receive")).status_code, 404)
        Scan.objects.filter(pk=scan.pk).update(state=State.CLEAN)
        ShareLink.objects.filter(pk=self.link.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.reader.post(self.url("receive")).status_code, 404)
        self.assertIsNone(self.delivery().received_at)

    def test_restore_does_not_reactivate_receipt(self):
        self.issue()
        self.download()
        for action in ("send_to_trash", "restore"):
            self.client.post(reverse("drive:" + action, args=[self.file.pk]))
        self.assertEqual(self.reader.post(self.url("receive")).status_code, 404)
        self.assertIsNone(self.delivery().received_at)
        self.assertContains(self.client.get(self.url("access_log")), "已放行下载")

    def test_revocation_blocks_first_receipt_after_download(self):
        self.issue()
        self.download()
        self.client.post(self.url("revoke"))
        self.assertEqual(self.reader.post(self.url("receive")).status_code, 404)
        self.assertIsNone(self.delivery().received_at)
        self.assertFalse(self.link.accesses.filter(action=ShareAction.RECEIVE, result=Result.SUCCESS).exists())

    def test_permanent_deletion_preserves_receipt(self):
        self.issue()
        self.download()
        self.reader.post(self.url("receive"))
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("drive:delete", args=[self.file.pk]))
        self.assertFalse(storage.object_path(self.file.storage_key).exists())
        self.assertEqual(self.reader.get(self.url("detail")).status_code, 404)
        history = self.client.get(self.url("access_log"))
        self.assertContains(history, self.delivery().sha256)
        self.assertContains(history, "已签收")

    def test_failed_audit_rolls_back_receipt(self):
        self.issue()
        self.download()
        with patch("sharing.services.record", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                self.reader.post(self.url("receive"))
        self.assertIsNone(self.delivery().received_at)
        self.assertFalse(self.link.accesses.filter(action=ShareAction.RECEIVE).exists())


class ConcurrentDeliveryTests(DeliverySetup, TransactionTestCase):
    def test_simultaneous_receipts_create_one_event(self):
        self.issue(max_downloads=1)
        self.download()
        barrier = Barrier(2, timeout=10)

        def receive():
            try:
                reader = Client()
                reader.force_login(self.recipient)
                accept(reader, self.token)
                barrier.wait()
                return reader.post(self.url("receive")).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(receive) for _ in range(2)]
            self.assertEqual([item.result() for item in results], [302, 302])
        self.assertEqual(self.link.accesses.filter(action=ShareAction.RECEIVE, result=Result.SUCCESS).count(), 1)
        self.assertEqual(AuditLog.objects.filter(event=Event.SHARE_RECEIVE).count(), 1)
        self.assertIsNotNone(self.delivery().received_at)
