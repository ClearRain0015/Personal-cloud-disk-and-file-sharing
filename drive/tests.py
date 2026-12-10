from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .models import AuditEvent, ShareLink, StoredFile
from .services import storage_path


class DriveTests(TestCase):
    password = "CourseDrive@group-73w"

    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.owner = users.create_user("owner", password=cls.password)
        cls.recipient = users.create_user("recipient", password=cls.password)
        cls.other = users.create_user("other", password=cls.password)
        cls.operator = users.create_superuser("operator", password=cls.password)

    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(PRIVATE_ROOT=Path(directory)))
        self.owner_client = Client()
        self.owner_client.force_login(self.owner)

    def add_file(self, name="readme.txt", content=b"hello course"):
        reply = self.owner_client.post(reverse("upload"), {"file": SimpleUploadedFile(name, content)})
        self.assertRedirects(reply, reverse("files"))
        return StoredFile.objects.get(owner=self.owner, name=name)

    def add_share(self, file, recipient=None):
        data = {"audience": "public", "hours": 24, "request_id": uuid4()}
        if recipient:
            data.update(audience="account", username=recipient.username)
        response = self.owner_client.post(reverse("share-create", args=[file.id]), data)
        self.assertEqual(response.status_code, 201)
        return response.context["link"], response.context["url"].removeprefix("http://testserver")

    def png_bytes(self):
        image = BytesIO()
        Image.new("RGB", (8, 6), "white").save(image, format="PNG")
        return image.getvalue()

    def test_signup_creates_a_password_hash(self):
        response = self.client.post(reverse("register"), {
            "username": "new-member", "password1": self.password, "password2": self.password,
        })
        self.assertRedirects(response, reverse("login"))
        user = get_user_model().objects.get(username="new-member")
        self.assertTrue(user.check_password(self.password))
        self.assertNotEqual(user.password, self.password)

    def test_signup_rejects_weak_password(self):
        response = self.client.post(reverse("register"), {"username": "new-member", "password1": "1234", "password2": "1234"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(get_user_model().objects.filter(username="new-member").exists())

    def test_login_creates_session_and_audit_event(self):
        response = self.client.post(reverse("login"), {"username": self.owner.username, "password": self.password})
        self.assertRedirects(response, reverse("files"))
        self.assertTrue(AuditEvent.objects.filter(actor=self.owner, action=AuditEvent.Action.SIGN_IN).exists())

    def test_logout_requires_post_and_ends_session(self):
        self.assertEqual(self.owner_client.get(reverse("logout")).status_code, 405)
        self.assertRedirects(self.owner_client.post(reverse("logout")), reverse("login"))
        self.assertRedirects(self.owner_client.get(reverse("files")), "/login/?next=/")

    def test_login_limit_returns_429(self):
        for _ in range(8):
            response = self.client.post(reverse("login"), {"username": "absent", "password": ""})
            self.assertEqual(response.status_code, 200)
        response = self.client.post(reverse("login"), {"username": "absent", "password": ""})
        self.assertContains(response, "登录尝试过多", status_code=429)

    def test_login_rejects_an_external_return_url(self):
        response = self.client.post(reverse("login"), {
            "username": self.owner.username, "password": self.password, "next": "https://example.invalid/",
        })
        self.assertRedirects(response, reverse("files"))

    def test_dashboard_requires_login(self):
        self.assertRedirects(self.client.get(reverse("files")), "/login/?next=/")

    def test_upload_stores_bytes_under_an_opaque_key(self):
        file = self.add_file()
        path = storage_path(file)
        self.assertEqual(path.read_bytes(), b"hello course")
        self.assertEqual(path.name, file.storage_key.hex)
        self.assertEqual(self.client.get(f"/media/{path.name}").status_code, 404)

    def test_upload_requires_nonempty_file(self):
        response = self.owner_client.post(reverse("upload"), {"file": SimpleUploadedFile("empty.txt", b"")}, follow=True)
        self.assertContains(response, "请选择一个非空文件")
        self.assertFalse(StoredFile.objects.exists())

    @override_settings(MAX_FILE_BYTES=16)
    def test_upload_limit_stops_excess_files(self):
        response = self.owner_client.post(reverse("upload"), {
            "file": SimpleUploadedFile("large.txt", b"x" * 100),
        }, follow=True)
        self.assertContains(response, "文件超过单文件大小限制")
        self.assertFalse(StoredFile.objects.exists())

    @override_settings(USER_QUOTA_BYTES=16)
    def test_quota_includes_trashed_files(self):
        file = self.add_file(content=b"x" * 12)
        self.owner_client.post(reverse("file-trash", args=[file.id]))
        response = self.owner_client.post(reverse("upload"), {"file": SimpleUploadedFile("more.txt", b"more!")}, follow=True)
        self.assertContains(response, "空间不足")
        self.assertEqual(StoredFile.objects.count(), 1)

    def test_file_list_shows_only_owners_files(self):
        self.add_file("owned.txt")
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(reverse("files")), "owned.txt")
        self.assertContains(self.owner_client.get(reverse("files")), "owned.txt")

    def test_owner_downloads_as_an_attachment(self):
        file = self.add_file("课程.txt")
        response = self.owner_client.get(reverse("file-download", args=[file.id]))
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response.headers["Content-Disposition"])
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(b"".join(response.streaming_content), b"hello course")
        response.close()

    def test_other_account_cannot_read_or_modify_private_file(self):
        file = self.add_file()
        self.client.force_login(self.other)
        for target in ("file-detail", "file-image", "file-download"):
            with self.subTest(target=target):
                self.assertEqual(self.client.get(reverse(target, args=[file.id])).status_code, 404)
        for target in ("file-rename", "file-trash", "share-create"):
            with self.subTest(target=target):
                self.assertEqual(self.client.post(reverse(target, args=[file.id]), {"name": "changed.txt"}).status_code, 404)
        file.refresh_from_db()
        self.assertEqual(file.name, "readme.txt")
        self.assertIsNone(file.trashed_at)

    def test_csrf_is_required_for_mutation(self):
        file = self.add_file()
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        reply = client.post(reverse("file-trash", args=[file.id]))
        self.assertEqual(reply.status_code, 403)
        file.refresh_from_db()
        self.assertIsNone(file.trashed_at)

    def test_rename_preserves_private_storage(self):
        file = self.add_file()
        path = storage_path(file)
        response = self.owner_client.post(reverse("file-rename", args=[file.id]), {"name": "../笔记.txt"})
        self.assertRedirects(response, reverse("file-detail", args=[file.id]))
        file.refresh_from_db()
        self.assertEqual(file.name, "_笔记.txt")
        self.assertEqual(storage_path(file), path)

    def test_plain_text_preview_escapes_markup(self):
        file = self.add_file(content=b"<b>course</b>")
        response = self.owner_client.get(reverse("file-detail", args=[file.id]))
        self.assertContains(response, "&lt;b&gt;course&lt;/b&gt;")
        self.assertNotContains(response, "<b>course</b>")

    def test_image_preview_decodes_and_serves_png(self):
        file = self.add_file("image.png", self.png_bytes())
        response = self.owner_client.get(reverse("file-image", args=[file.id]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Type"], "image/png")
        self.assertEqual(Image.open(BytesIO(response.content)).size, (8, 6))

    def test_fake_image_has_no_preview(self):
        file = self.add_file("fake.png", b"<b>course</b>")
        self.assertEqual(self.owner_client.get(reverse("file-image", args=[file.id])).status_code, 404)

    def test_public_share_is_available_to_guests(self):
        file = self.add_file()
        link, path = self.add_share(file)
        token = path.strip("/").split("/")[-1]
        self.assertNotIn(token, link.token_digest)
        response = self.client.get(path)
        self.assertContains(response, file.name)
        self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
        download = self.client.get(path + "download/")
        self.assertEqual(b"".join(download.streaming_content), b"hello course")
        download.close()
        self.assertTrue(AuditEvent.objects.filter(share=link, action=AuditEvent.Action.SHARE_DOWNLOAD, allowed=True).exists())

    def test_share_uses_orm_for_username_lookup(self):
        file = self.add_file()
        response = self.owner_client.post(reverse("share-create", args=[file.id]), {
            "audience": "account", "username": "name'with'a'quote", "hours": 24, "request_id": uuid4(),
        })
        self.assertContains(response, "请输入其他有效账号", status_code=400)
        self.assertFalse(ShareLink.objects.exists())

    def test_designated_share_checks_page_image_and_download(self):
        file = self.add_file("image.png", self.png_bytes())
        link, path = self.add_share(file, self.recipient)
        for viewer in (None, self.other, self.recipient):
            self.client.logout()
            if viewer:
                self.client.force_login(viewer)
            expected = 200 if viewer == self.recipient else 404
            for endpoint in (path, path + "image/", path + "download/"):
                with self.subTest(viewer=viewer, endpoint=endpoint):
                    response = self.client.get(endpoint)
                    self.assertEqual(response.status_code, expected)
                    response.close()
        self.assertTrue(AuditEvent.objects.filter(share=link, actor=self.other, allowed=False).exists())

    def test_expired_link_cannot_download(self):
        link, path = self.add_share(self.add_file())
        ShareLink.objects.filter(pk=link.pk).update(expires_at=timezone.now())
        self.assertEqual(self.client.get(path + "download/").status_code, 404)

    def test_revoke_blocks_existing_page_from_downloading_and_previewing(self):
        link, path = self.add_share(self.add_file("image.png", self.png_bytes()))
        self.assertEqual(self.client.get(path).status_code, 200)
        self.assertRedirects(self.owner_client.post(reverse("share-revoke", args=[link.id])), reverse("shares"))
        self.assertEqual(self.client.get(path + "download/").status_code, 404)
        self.assertEqual(self.client.get(path + "image/").status_code, 404)
        self.assertContains(self.owner_client.get(reverse("shares")), "已撤销")

    def test_share_recipient_cannot_revoke(self):
        link, path = self.add_share(self.add_file(), self.recipient)
        self.client.force_login(self.recipient)
        self.assertEqual(self.client.post(reverse("share-revoke", args=[link.id])).status_code, 404)
        self.assertEqual(self.client.get(path).status_code, 200)

    def test_repeated_share_form_creates_only_one_link(self):
        file = self.add_file()
        endpoint = reverse("share-create", args=[file.id])
        data = {"audience": "public", "hours": 24, "request_id": uuid4()}
        self.assertEqual(self.owner_client.post(endpoint, data).status_code, 201)
        self.assertRedirects(self.owner_client.post(endpoint, data), reverse("shares"))
        self.assertEqual(ShareLink.objects.count(), 1)

    def test_restore_preserves_bytes_and_leaves_old_share_revoked(self):
        file = self.add_file()
        _, path = self.add_share(file)
        self.assertRedirects(self.owner_client.post(reverse("file-trash", args=[file.id])), reverse("files"))
        self.assertEqual(self.owner_client.get(reverse("file-detail", args=[file.id])).status_code, 404)
        self.assertContains(self.owner_client.get(reverse("trash")), file.name)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertRedirects(self.owner_client.post(reverse("file-restore", args=[file.id])), reverse("trash"))
        self.assertContains(self.owner_client.get(reverse("file-detail", args=[file.id])), "hello course")
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_purge_is_only_available_in_trash_and_releases_storage(self):
        file = self.add_file()
        endpoint = reverse("file-purge", args=[file.id])
        self.assertEqual(self.owner_client.post(endpoint).status_code, 404)
        self.owner_client.post(reverse("file-trash", args=[file.id]))
        self.assertContains(self.owner_client.get(endpoint), "永久删除文件")
        with self.captureOnCommitCallbacks(execute=True):
            self.assertRedirects(self.owner_client.post(endpoint), reverse("trash"))
        self.assertFalse(StoredFile.objects.filter(pk=file.id).exists())
        self.assertFalse(storage_path(file).exists())

    def test_operation_logs_are_scoped_and_staff_can_review(self):
        self.add_file("private-notes.txt")
        self.assertContains(self.owner_client.get(reverse("events")), "private-notes.txt")
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(reverse("events")), "private-notes.txt")
        self.assertEqual(self.client.get(reverse("operations:index"), follow=True).status_code, 403)
        self.client.force_login(self.operator)
        self.assertContains(self.client.get(reverse("operations:drive_auditevent_changelist")), "private-notes.txt")
