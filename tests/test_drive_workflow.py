from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from django.test import Client, RequestFactory, TestCase, TransactionTestCase, override_settings
from django.urls import reverse

from audit.models import AuditLog, Event, Result
from content_safety.models import Rule, Scan, State
from drive import services
from drive.models import FileStatus, StoredFile
from sharing.models import ShareLink

from .test_drive import PrivateStorageMixin
from .test_sharing import accept, make_link, upload


@override_settings(CLAMD_SOCKET="", CONTENT_OCR=False)
class DriveWorkflowTests(PrivateStorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.owner = get_user_model().objects.create_user("owner")
        self.other = get_user_model().objects.create_user("other")
        self.client.force_login(self.owner)
        self.root = services.ensure_space(self.owner).root_folder
        self.file = upload(self.client, self.root, "qa-second.txt")

    def folder(self, name, parent=None):
        parent = parent or self.root
        response = self.client.post(reverse("drive:create_folder", args=[parent.pk]), {"name": name})
        self.assertEqual(response.status_code, 302)
        return parent.children.get(name=name)

    def test_scan_controls_use_effective_state_and_only_owned_files(self):
        url = reverse("api:scan_statuses")
        for state, label, available in [
            (State.PENDING, "扫描中", False), (State.BLOCK, "隔离", False),
            (State.FAILED, "等待重试", False), (State.WARN, "下载需确认", True),
            (State.PRIVATE, "仅指定账号", True), (State.CLEAN, "通过", True),
        ]:
            with self.subTest(state=state):
                Scan.objects.filter(pk=self.file.pk).update(state=state)
                response = self.client.get(reverse("drive:index"))
                self.assertContains(response, label)
                self.assertContains(response, 'aria-disabled="true"', count=0 if available else 2)
                status = self.client.get(url, {"file": self.file.pk}).json()[str(self.file.pk)]
                self.assertEqual((status["label"], status["available"]), (label, available))
        Rule.objects.create(kind="keyword", value="new-rule")
        self.assertContains(self.client.get(reverse("drive:index"), {"q": "qa"}), "扫描中")
        self.assertEqual(self.client.get(url, {"file": self.file.pk}).json()[str(self.file.pk)]["state"], "pending")
        self.assertEqual(self.client.get(url, {"file": [self.file.pk] * 26}).status_code, 400)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url, {"file": self.file.pk}).json(), {})

    def test_upload_results_and_rejected_operations_are_audited(self):
        files = [SimpleUploadedFile("bad.png", b"fake"), SimpleUploadedFile("good.txt", b"hello")]
        response = self.client.post("/files/upload/", {"file": files}, HTTP_ACCEPT="application/json")
        results = response.json()["results"]
        self.assertEqual([(r["name"], r["ok"]) for r in results], [("bad.png", False), ("good.txt", True)])
        self.assertEqual(results[1]["status"], "通过")
        self.client.post(reverse("drive:rename", args=[self.file.pk]), {"name": "GOOD.txt"})
        Scan.objects.filter(pk=self.file.pk).update(state=State.PENDING)
        url = reverse("sharing:create", args=[self.file.pk])
        self.assertContains(self.client.get(url), "data-scan-submit disabled")
        self.client.post(url, {"permission": "download", "expires_hours": 24, "password": "dont-log-this"})
        self.assertFalse(ShareLink.objects.exists())
        denied = AuditLog.objects.filter(actor=self.owner, result=Result.DENIED)
        page = self.client.get(reverse("audit:mine"))
        for event, reason in [(Event.FILE_UPLOAD, "格式不匹配"), (Event.FILE_RENAME, "同名文件"),
                              (Event.SHARE_CREATE, "扫描中")]:
            self.assertIn(reason, denied.get(event=event).reason)
            self.assertContains(page, reason)
        self.assertNotContains(page, "dont-log-this")
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(reverse("audit:mine")), "格式不匹配")

    def test_folder_file_collisions_in_both_directions_and_restore(self):
        url = reverse("drive:create_folder", args=[self.root.pk])
        self.assertContains(self.client.post(url, {"name": "QA-second.TXT"}), "同名文件", status_code=400)
        self.folder("reserved.txt")
        response = self.client.post("/files/upload/", {"file": SimpleUploadedFile("RESERVED.txt", b"x")})
        self.assertContains(response, "同名文件夹", status_code=400)
        rename = reverse("drive:rename", args=[self.file.pk])
        self.assertContains(self.client.post(rename, {"name": "reserved.txt"}), "同名文件夹")
        self.assertEqual(self.client.post(rename, {"name": "QA-SECOND.txt"}).status_code, 302)
        target = self.folder("target")
        self.folder("qa-second.txt", target)
        move = reverse("drive:move", args=[self.file.pk])
        self.assertContains(self.client.post(move, {"folder": target.pk}), "同名文件夹")
        self.client.post(reverse("drive:send_to_trash", args=[self.file.pk]))
        self.folder("qa-second.txt")
        self.client.post(reverse("drive:restore", args=[self.file.pk]))
        self.file.refresh_from_db()
        self.assertEqual(self.file.status, FileStatus.TRASHED)
        self.assertTrue(AuditLog.objects.filter(event=Event.FILE_RESTORE, result=Result.DENIED).exists())

    def test_batch_move_is_atomic_and_trash_invalidates_links(self):
        second = upload(self.client, self.root, "more.txt")
        link, _ = make_link(self.client, self.file)
        ids = [self.file.pk, second.pk]
        batch = reverse("drive:batch")
        url = self.client.post(batch, {"action": "move", "file": ids}).url
        target = self.folder("target")
        last = self.root.files.order_by("pk").last()
        conflict = self.folder(last.display_name, target)
        response = self.client.post(url, {"folder": target.pk})
        self.assertContains(response, "本次未移动任何文件")
        self.assertEqual(self.root.files.count(), 2)
        self.assertFalse(AuditLog.objects.filter(event=Event.FILE_MOVE, result=Result.SUCCESS).exists())
        conflict.delete()
        self.assertEqual(self.client.post(url, {"folder": target.pk}).status_code, 302)
        self.assertEqual(target.files.count(), 2)
        self.assertEqual(self.client.post(batch, {"action": "trash", "file": ids}).status_code, 302)
        self.assertEqual(StoredFile.objects.filter(status=FileStatus.TRASHED).count(), 2)
        self.assertEqual(AuditLog.objects.filter(event=Event.FILE_TRASH).count(), 2)
        link.refresh_from_db()
        self.assertFalse(link.file_is_shareable)

    def test_invalid_batch_cannot_remove_any_file(self):
        self.client.force_login(self.other)
        foreign = upload(self.client, services.ensure_space(self.other).root_folder)
        self.client.force_login(self.owner)
        url = reverse("drive:batch")
        for ids in [[], [self.file.pk, foreign.pk], [self.file.pk] * 2, ["invalid"], [self.file.pk] * 26]:
            self.assertEqual(self.client.post(url, {"file": ids, "action": "trash"}).status_code, 404)
        self.assertEqual(StoredFile.objects.filter(status=FileStatus.READY).count(), 2)

    def test_delivery_visit_requires_success_and_history_distinguishes_view_only(self):
        link, token = make_link(self.client, self.file, recipient=self.other.username, require_receipt=True)
        history = reverse("sharing:history")
        log = reverse("sharing:access_log", args=[link.pk])
        self.assertEqual(accept(self.client, token).status_code, 403)
        self.assertContains(self.client.get(history), "已生成链接")
        self.assertNotContains(self.client.get(log), "已访问")
        reader = Client()
        reader.force_login(self.other)
        accept(reader, token)
        self.assertContains(self.client.get(log), "已访问")
        self.assertNotContains(self.client.get(log), "已放行下载")
        make_link(self.client, self.file, permission="view")
        self.client.post(reverse("drive:rename", args=[self.file.pk]), {"name": "changed.txt"})
        page = self.client.get(history)
        for text in ["交付时名称", "qa-second.txt", "changed.txt", "已访问", "禁止下载"]:
            self.assertContains(page, text)


class DirectoryRaceTests(PrivateStorageMixin, TransactionTestCase):
    def test_folder_and_file_cannot_claim_same_name_concurrently(self):
        owner = get_user_model().objects.create_user("racer")
        root = services.ensure_space(owner).root_folder
        start = Barrier(2, timeout=10)

        def claim(folder):
            request = RequestFactory().post("/")
            request.user = owner
            try:
                start.wait()
                if folder:
                    services.create_folder(request, root.pk, "A.TXT")
                else:
                    services.upload_file(request, root.pk, SimpleUploadedFile("a.txt", b"sample"))
                return True
            except ValidationError:
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(list(pool.map(claim, [True, False])), [True, False])
        self.assertEqual(root.files.count() + root.children.count(), 1)
