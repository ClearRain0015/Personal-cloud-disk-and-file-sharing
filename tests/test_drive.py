from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from urllib.parse import unquote

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from django.test import RequestFactory, TestCase, TransactionTestCase, override_settings
from django.test.client import BOUNDARY, MULTIPART_CONTENT, encode_multipart
from django.urls import reverse
from PIL import Image

from audit.models import AuditLog, Event, Result
from drive import services, storage
from drive.models import FileStatus, Folder, StoredFile
from drive.validators import TYPES, file_name


User = get_user_model()


class PrivateStorageMixin:
    def setUp(self):
        super().setUp()
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(PRIVATE_STORAGE_ROOT=Path(directory)))


class DriveTests(PrivateStorageMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("owner")
        cls.other = User.objects.create_user("other")

    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)
        self.space = services.ensure_space(self.user)
        self.root = self.space.root_folder

    def upload(self, name="notes.txt", body=b"hello", folder=None, content_type="text/plain"):
        return self.client.post(reverse("drive:upload", args=[(folder or self.root).pk]), {
            "file": SimpleUploadedFile(name, body, content_type=content_type),
        })

    def test_project_files_are_offered_by_picker_and_uploaded_as_utf8_text(self):
        folder = self.client.get(reverse("drive:folder", args=[self.root.pk]))
        self.assertContains(folder, f'accept="{",".join(TYPES)}"')
        examples = {
            "示例.PY": "# 中文注释\nprint('hello')\n",
            "main.c": "int main(void) { return 0; }\n",
            "util.hpp": "#pragma once\n",
            "settings.yml": "debug: false\n",
            "index.html": "<h1>hello</h1>\n",
        }
        for name, text in examples.items():
            with self.subTest(name=name):
                data = text.encode("utf-8")
                self.assertEqual(self.upload(name, data, content_type="application/octet-stream").status_code, 302)
                stored = self.root.files.get(display_name=name)
                self.assertEqual(stored.detected_type, "text/plain")
                response = self.client.get(reverse("drive:download", args=[stored.pk]))
                self.assertEqual(response["Content-Type"], "text/plain")
                self.assertTrue(response["Content-Disposition"].startswith("attachment;"))
                self.assertEqual(b"".join(response.streaming_content), data)
        html = self.root.files.get(display_name="index.html")
        preview = self.client.get(reverse("drive:detail", args=[html.pk]))
        self.assertContains(preview, "&lt;h1&gt;hello&lt;/h1&gt;")
        self.assertNotContains(preview, "<h1>hello</h1>")

    def test_project_upload_rejects_invalid_text_and_unsupported_format(self):
        for name, data in [("binary.py", b"\0not text"), ("legacy.c", b"\xff"),
                           ("legacy.ppt", b"not allowed"), ("plain.pptx", b"not a zip")]:
            with self.subTest(name=name):
                self.assertEqual(self.upload(name, data).status_code, 400)
        self.assertFalse(self.root.files.exists())

    def test_create_folder_in_root_and_reject_duplicate(self):
        url = reverse("drive:create_folder", args=[self.root.pk])
        self.assertEqual(self.client.post(url, {"name": "Project"}).status_code, 302)
        self.assertEqual(self.client.post(url, {"name": "PROJECT"}).status_code, 400)
        self.assertEqual(self.root.children.count(), 1)

    def test_delete_empty_folder_and_protect_root(self):
        child = Folder.objects.create(owner=self.user, parent=self.root, name="Empty", name_key="empty")
        self.client.post(reverse("drive:delete_folder", args=[child.pk]))
        self.client.post(reverse("drive:delete_folder", args=[self.root.pk]))
        self.assertFalse(Folder.objects.filter(pk=child.pk).exists())
        self.assertTrue(Folder.objects.filter(pk=self.root.pk).exists())

    def test_nonempty_folder_is_preserved(self):
        child = Folder.objects.create(owner=self.user, parent=self.root, name="Child", name_key="child")
        self.upload(folder=child)
        self.client.post(reverse("drive:delete_folder", args=[child.pk]))
        self.assertTrue(Folder.objects.filter(pk=child.pk).exists())

    def test_upload_records_size_type_and_quota(self):
        self.assertEqual(self.upload(content_type="application/octet-stream").status_code, 302)
        stored = StoredFile.objects.get()
        self.assertEqual(stored.detected_type, "text/plain")
        self.assertEqual(storage.object_path(stored.storage_key).read_bytes(), b"hello")
        self.assertNotEqual(storage.object_path(stored.storage_key).name, stored.display_name)
        self.space.refresh_from_db()
        self.assertEqual(self.space.used_bytes, 5)

    @override_settings(CLAMD_SOCKET="", CONTENT_OCR=False)
    def test_batch_upload_images_and_video(self):
        def box(tag, data):
            return (len(data) + 8).to_bytes(4, "big") + tag + data

        photo = BytesIO()
        Image.new("RGB", (2, 2)).save(photo, format="PNG")
        handler = box(b"hdlr", bytes(8) + b"vide" + bytes(12))
        video = (box(b"ftyp", b"isom" + bytes(4)) + box(b"mdat", b"sample")
                 + box(b"moov", box(b"trak", box(b"mdia", handler))))
        files = [SimpleUploadedFile("one.png", photo.getvalue()), SimpleUploadedFile("clip.MP4", video),
                 SimpleUploadedFile("two.png", photo.getvalue())]
        response = self.client.post(reverse("drive:upload", args=[self.root.pk]), {"file": files}, follow=True)
        self.assertContains(response, "已上传 3/3")
        self.assertContains(response, "multiple required")
        self.assertEqual(self.root.files.count(), 3)
        self.assertEqual(AuditLog.objects.filter(event=Event.FILE_UPLOAD).count(), 3)
        self.space.refresh_from_db()
        self.assertEqual(self.space.used_bytes, 2 * len(photo.getvalue()) + len(video))
        stored = StoredFile.objects.get(detected_type="video/mp4")
        response = self.client.get(reverse("drive:download", args=[stored.pk]))
        self.assertEqual(b"".join(response.streaming_content), video)
        for content in [b"not video", video[:-1], video.replace(b"vide", b"soun")]:
            with self.subTest(content=content):
                self.assertEqual(self.upload("fake.mp4", content).status_code, 400)

    def test_batch_reports_each_failure_and_continues_on_legacy_route(self):
        exe = b"MZ" + bytes(58) + (64).to_bytes(4, "little") + b"PE" + bytes(30)
        files = [SimpleUploadedFile("one.txt", b"abc"), SimpleUploadedFile("ONE.txt", b"duplicate"),
                 SimpleUploadedFile("bad.png", b"bad"), SimpleUploadedFile("empty.txt", b""),
                 SimpleUploadedFile("tool.EXE", exe), SimpleUploadedFile("two.txt", b"xyz")]
        response = self.client.post("/files/upload/", {"file": files}, follow=True)
        self.assertContains(response, "已上传 2/6")
        for name in ["ONE.txt", "bad.png", "empty.txt", "tool.EXE"]:
            self.assertContains(response, name)
        self.assertSetEqual(set(self.root.files.values_list("display_name", flat=True)), {"one.txt", "two.txt"})
        self.space.refresh_from_db()
        self.assertEqual(self.space.used_bytes, 6)

    @override_settings(UPLOAD_MAX_BYTES=5)
    def test_request_limit_rejects_whole_batch_before_publication(self):
        files = [SimpleUploadedFile("one.txt", b"abc"), SimpleUploadedFile("two.txt", b"def")]
        response = self.client.post("/files/upload/", {"file": files}, follow=True)
        self.assertContains(response, "文件总大小超过")
        self.assertFalse(StoredFile.objects.exists())

    def test_too_many_files_rejected_before_publication(self):
        files = [SimpleUploadedFile(f"{index}.txt", b"x") for index in range(31)]
        response = self.client.post("/files/upload/", {"file": files})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(StoredFile.objects.exists())

    def test_each_batch_item_respects_remaining_quota(self):
        self.space.quota_bytes = 4
        self.space.save()
        files = [SimpleUploadedFile("a.txt", b"abc"), SimpleUploadedFile("b.txt", b"def"),
                 SimpleUploadedFile("c.txt", b"g")]
        response = self.client.post("/files/upload/", {"file": files}, follow=True)
        self.assertContains(response, "空间不足")
        self.assertSetEqual(set(self.root.files.values_list("display_name", flat=True)), {"a.txt", "c.txt"})
        self.space.refresh_from_db()
        self.assertEqual(self.space.used_bytes, 4)

    def test_owner_downloads_as_attachment(self):
        self.upload()
        response = self.client.get(reverse("drive:download", args=[StoredFile.objects.get().pk]))
        self.assertEqual(b"".join(response.streaming_content), b"hello")
        self.assertTrue(response["Content-Disposition"].startswith("attachment;"))
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")

    def test_rename_keeps_private_key(self):
        self.upload()
        stored = StoredFile.objects.get()
        original = stored.storage_key
        self.client.post(reverse("drive:rename", args=[stored.pk]), {"name": "summary.txt"})
        stored.refresh_from_db()
        self.assertEqual(stored.display_name, "summary.txt")
        self.assertEqual(stored.storage_key, original)

    def test_move_to_owned_folder(self):
        self.upload()
        stored = StoredFile.objects.get()
        child = Folder.objects.create(owner=self.user, parent=self.root, name="Target", name_key="target")
        self.client.post(reverse("drive:move", args=[stored.pk]), {"folder": child.pk})
        stored.refresh_from_db()
        self.assertEqual(stored.folder_id, child.pk)

    def test_search_contains_owned_file_metadata(self):
        self.upload()
        response = self.client.get(reverse("drive:index"), {"q": "notes"})
        self.assertContains(response, "notes.txt")
        self.assertContains(response, "text/plain")
        self.assertEqual(self.client.get(reverse("drive:index"), {"q": "missing"}).context["page_obj"].paginator.count, 0)

    def test_quota_rejects_upload(self):
        self.space.quota_bytes = 4
        self.space.save(update_fields=["quota_bytes"])
        self.assertEqual(self.upload().status_code, 400)
        self.assertFalse(StoredFile.objects.exists())

    def test_delete_reclaims_quota_and_preserves_audit(self):
        self.upload()
        file = StoredFile.objects.get()
        self.client.post(reverse("drive:delete", args=[file.pk]))
        file.refresh_from_db()
        self.space.refresh_from_db()
        self.assertEqual(file.status, FileStatus.DELETED)
        self.assertEqual(self.space.used_bytes, 0)
        self.assertFalse(storage.object_path(file.storage_key).exists())
        self.assertTrue(AuditLog.objects.filter(event=Event.FILE_DELETE, object_id=file.pk).exists())

    def test_cleanup_failure_is_retryable_once(self):
        self.upload()
        file = StoredFile.objects.get()
        with patch("drive.storage.object_path", side_effect=PermissionError):
            self.client.post(reverse("drive:delete", args=[file.pk]))
        file.refresh_from_db()
        self.assertEqual(file.status, FileStatus.PENDING_DELETE)
        self.assertTrue(services.finish_delete(self.user.pk, file.pk))
        self.assertFalse(services.finish_delete(self.user.pk, file.pk))
        self.space.refresh_from_db()
        self.assertEqual(self.space.used_bytes, 0)

    def test_other_user_cannot_list_or_read_private_file(self):
        self.upload()
        file = StoredFile.objects.get()
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(reverse("drive:index"), {"q": "notes"}), "notes.txt")
        self.assertEqual(self.client.get(reverse("drive:download", args=[file.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("drive:folder", args=[self.root.pk])).status_code, 404)
        self.assertTrue(AuditLog.objects.filter(event=Event.ACCESS_DENIED, result=Result.DENIED).exists())

    def test_move_rejects_foreign_folder(self):
        self.upload()
        file = StoredFile.objects.get()
        target = services.ensure_space(self.other).root_folder
        response = self.client.post(reverse("drive:move", args=[file.pk]), {"folder": target.pk})
        self.assertContains(response, "errorlist")
        file.refresh_from_db()
        self.assertEqual(file.folder_id, self.root.pk)

    def test_unexpected_file_format_is_rejected(self):
        self.assertEqual(self.upload("photo.png", b"plain text", content_type="image/png").status_code, 400)
        self.assertEqual(self.upload("image.svg", b"vector data", content_type="image/svg+xml").status_code, 400)
        self.assertFalse(StoredFile.objects.exists())

    @override_settings(UPLOAD_MAX_BYTES=4)
    def test_large_body_is_rejected_before_publishing(self):
        self.upload()
        self.assertFalse(StoredFile.objects.exists())

    def test_display_name_must_be_a_single_name(self):
        with self.assertRaises(ValidationError):
            file_name("folder/report.txt")

    def test_display_name_does_not_determine_path(self):
        self.upload("document.txt")
        file = StoredFile.objects.get()
        self.assertEqual(storage.object_path(file.storage_key).parent.parent.name, "objects")
        self.assertEqual(len(storage.object_path(file.storage_key).name), 32)
        self.assertEqual(self.client.get("/static/private_storage/objects/document.txt").status_code, 404)

    def test_fullwidth_punctuation_survives_upload_download_and_rename(self):
        name = "会议纪要：第一期.txt"
        self.assertEqual(self.upload(name).status_code, 302)
        stored = StoredFile.objects.get()
        self.assertEqual(stored.display_name, name)
        key = stored.storage_key
        response = self.client.get(reverse("drive:download", args=[stored.pk]))
        self.assertEqual(response.status_code, 200)
        # The test client closes the response when the stream is exhausted.
        body = b"".join(response.streaming_content)
        self.assertIn("%EF%BC%9A", response["Content-Disposition"])
        self.assertEqual(body, b"hello")
        renamed = "会议纪要：第二期？.txt"
        self.assertEqual(self.client.post(reverse("drive:rename", args=[stored.pk]), {
            "name": renamed,
        }).status_code, 302)
        stored.refresh_from_db()
        self.assertEqual(stored.display_name, renamed)
        self.assertEqual(stored.storage_key, key)

    def test_windows_rules_apply_to_upload_and_folder_creation(self):
        for name in ("会议:纪要.txt", "notes.txt ", "notes.txt.", "控制\x01字符.txt"):
            with self.subTest(name=name):
                self.assertEqual(self.upload(name).status_code, 400)
        self.assertFalse(StoredFile.objects.exists())
        create = reverse("drive:create_folder", args=[self.root.pk])
        for name in ("资料:归档", "NUL", "归档 ", "归档."):
            with self.subTest(name=name):
                self.assertEqual(self.client.post(create, {"name": name}).status_code, 400)
        self.assertEqual(self.client.post(create, {"name": "资料：归档"}).status_code, 302)
        self.assertEqual(self.root.children.get().name, "资料：归档")

    @override_settings(FILE_UPLOAD_MAX_MEMORY_SIZE=1)
    def test_batch_preserves_original_names_in_db_and_attachment(self):
        # Exercise Django's disk-backed upload handler as well as multipart.
        names = [" 字面&amp;、%2F、e\u0301\u200d\ue000\x7f.txt", "%2F.txt", "NUL.txt", "COM1.txt", ".txt",
                 "字" * 251 + ".txt", "😀" * 125 + "字.txt"]
        files = [SimpleUploadedFile(name, b"body") for name in names]
        response = self.client.post("/files/upload/", {"file": files})
        self.assertEqual(response.status_code, 302)
        self.assertCountEqual(self.root.files.values_list("display_name", flat=True), names)
        for stored in self.root.files.all():
            response = self.client.get(reverse("drive:download", args=[stored.pk]))
            self.assertEqual(response.status_code, 200)
            body = b"".join(response.streaming_content)
            head = "attachment; filename*=UTF-8''"
            self.assertTrue(response["Content-Disposition"].startswith(head))
            self.assertEqual(unquote(response["Content-Disposition"][len(head):]), stored.display_name)
            self.assertEqual(body, b"body")

    def test_upload_rejects_overlong_windows_names_without_truncation(self):
        for name in ("字" * 252 + ".txt", "😀" * 126 + ".txt"):
            with self.subTest(name=name):
                # encode_multipart avoids UploadedFile's separate 255-character truncation.
                body = encode_multipart(BOUNDARY, {"file": SimpleUploadedFile("short.txt", b"hello")})
                body = body.replace(b'filename="short.txt"', b'filename="' + name.encode() + b'"')
                response = self.client.generic("POST", reverse("drive:upload", args=[self.root.pk]), body,
                                               content_type=MULTIPART_CONTENT)
                self.assertContains(response, "255 个 UTF-16 单元", status_code=400)
        self.assertFalse(self.root.files.exists())

    def test_distinct_windows_names_can_coexist_but_case_variants_cannot(self):
        names = ["A.txt", "Ａ.txt", "é.txt", "e\u0301.txt", "ß.txt", "ss.txt"]
        for name in names:
            with self.subTest(name=name):
                self.assertEqual(self.upload(name).status_code, 302)
        self.assertContains(self.upload("a.TXT"), "此处已有同名文件", status_code=400)
        self.assertCountEqual(self.root.files.values_list("display_name", flat=True), names)

    def test_long_names_can_be_created_and_renamed(self):
        create = reverse("drive:create_folder", args=[self.root.pk])
        folder_name = "　" + "字" * 254
        self.assertEqual(self.client.post(create, {"name": folder_name}).status_code, 302)
        self.assertEqual(self.root.children.get().name, folder_name)
        self.assertEqual(self.upload().status_code, 302)
        stored = self.root.files.get()
        name = "e\u0301" + "字" * 249 + ".txt"
        self.assertEqual(self.client.post(reverse("drive:rename", args=[stored.pk]), {"name": name}).status_code, 302)
        stored.refresh_from_db()
        self.assertEqual(stored.display_name, name)

    def test_restore_keeps_legacy_device_display_name(self):
        self.assertEqual(self.upload().status_code, 302)
        stored = StoredFile.objects.get()
        StoredFile.objects.filter(pk=stored.pk).update(display_name="NUL.txt")
        self.assertEqual(self.client.post(reverse("drive:send_to_trash", args=[stored.pk])).status_code, 302)
        self.assertEqual(self.client.post(reverse("drive:restore", args=[stored.pk])).status_code, 302)
        stored.refresh_from_db()
        self.assertEqual(stored.status, FileStatus.READY)
        self.assertEqual(stored.display_name, "NUL.txt")


class QuotaConcurrencyTests(PrivateStorageMixin, TransactionTestCase):
    @override_settings(DRIVE_QUOTA_BYTES=8)
    def test_two_concurrent_uploads_cannot_exceed_quota(self):
        owner = User.objects.create_user("parallel")
        space = services.ensure_space(owner)
        start = Barrier(2, timeout=10)

        def upload(number):
            request = RequestFactory().post("/")
            request.user = owner
            start.wait()
            try:
                services.upload_file(request, space.root_folder_id,
                                     SimpleUploadedFile(f"file-{number}.txt", b"abcdef"))
                return True
            except ValidationError:
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(upload, range(2)))
        self.assertCountEqual(outcomes, [True, False])
        space.refresh_from_db()
        self.assertEqual(space.used_bytes, 6)
