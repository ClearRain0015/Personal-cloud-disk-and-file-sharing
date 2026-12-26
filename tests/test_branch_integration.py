from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Barrier
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from PIL import Image

from audit.models import Result
from content_safety.models import State
from drive.models import FileStatus, StoredFile
from drive.services import ensure_space
from sharing.models import ShareAction, ShareLink

from .test_drive import PrivateStorageMixin
from .test_sharing import accept, make_link, upload


User = get_user_model()


@override_settings(CLAMD_SOCKET="", CONTENT_OCR=False)
class BranchIntegrationTests(PrivateStorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.owner = User.objects.create_user("writer")
        self.reader = User.objects.create_user("reader")
        self.client.force_login(self.owner)
        self.root = ensure_space(self.owner).root_folder

    def test_root_upload_and_escaped_text(self):
        for ext in ("md", "csv", "log"):
            name = "report." + ext
            response = self.client.post("/files/upload/", {
                "file": SimpleUploadedFile(name, b"<b>hello</b>"),
            })
            self.assertEqual(response.status_code, 302)
            stored = StoredFile.objects.get(folder=self.root, display_name=name)
            for path in (f"/files/{stored.pk}/", f"/drive/file/{stored.pk}/"):
                page = self.client.get(path)
                self.assertContains(page, "&lt;b&gt;hello&lt;/b&gt;")
                self.assertIn("no-store", page["Cache-Control"])
        bad = self.client.post("/files/upload/", {"file": SimpleUploadedFile("bad.log", bytes([255]))})
        self.assertEqual(bad.status_code, 400)

    def test_preview_rechecks_owner_and_state(self):
        stored = upload(self.client, self.root)
        path = reverse("file-detail", args=[stored.pk])
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.client.force_login(self.owner)
        for state in (State.BLOCK, State.PENDING, State.FAILED):
            stored.safety.state = state
            stored.safety.save()
            self.assertNotContains(self.client.get(path), "Meeting notes")

    def test_image_preview_access_and_format(self):
        buffer = BytesIO()
        Image.new("RGB", (24, 24)).save(buffer, format="JPEG")
        stored = upload(self.client, self.root, "photo.jpg", buffer.getvalue())
        url = reverse("file-image", args=[stored.pk])
        preview = self.client.get(url)
        self.assertEqual(preview["Content-Type"], "image/png")
        self.assertEqual(Image.open(BytesIO(preview.content)).format, "PNG")
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.owner)
        stored.safety.state = State.BLOCK
        stored.safety.save()
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_owner_activity_is_scoped_to_owned_links(self):
        for user in (self.owner, self.reader):
            self.client.force_login(user)
            folder = ensure_space(user).root_folder
            stored = upload(self.client, folder, f"{user.username}.md")
            _, token = make_link(self.client, stored)
            self.assertEqual(accept(Client(), token).status_code, 302)
        self.assertContains(self.client.get("/events/"), "/share/activity/")
        page = self.client.get("/share/activity/")
        self.assertContains(page, "reader.md")
        self.assertNotContains(page, "writer.md")
        self.assertEqual(page.context["page_obj"].paginator.count, 1)

    def test_purge_confirmation_does_not_delete(self):
        stored = upload(self.client, self.root)
        url = reverse("file-purge", args=[stored.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.post(reverse("file-trash", args=[stored.pk]))
        self.assertContains(self.client.get(url), "永久删除")
        stored.refresh_from_db()
        self.assertEqual(stored.status, FileStatus.TRASHED)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.owner)
        self.assertEqual(strict.post(url).status_code, 403)
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_classic_share_request_replayed_through_new_form(self):
        stored = upload(self.client, self.root)
        new = reverse("sharing:create", args=[stored.pk])
        key = self.client.get(new).context["form"]["request_id"].value()
        old = reverse("share-create", args=[stored.pk])
        data = {"request_id": key, "audience": "account", "username": "reader", "hours": 168}
        first = self.client.post(old, data)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.context["share"].recipient, self.reader)
        self.assertIn("/share/open/#", first.context["url"])
        self.assertRedirects(self.client.post(old, data), "/share/")
        current = {"request_id": key, "permission": "download", "expires_hours": 24}
        self.assertRedirects(self.client.post(new, current), "/share/")
        self.assertEqual(ShareLink.objects.get().recipient, self.reader)

    def test_unknown_recipient_and_mixed_fields_never_create_public_links(self):
        stored = upload(self.client, self.root)
        old = reverse("share-create", args=[stored.pk])
        fields = {"request_id": uuid4(), "hours": 24, "audience": "account"}
        for more in ({}, {"username": "missing"}, {"audience": "public", "recipient": "reader"}):
            self.assertEqual(self.client.post(old, fields | more).status_code, 400)
        self.client.post(reverse("sharing:create", args=[stored.pk]), {
            **fields, "permission": "download", "expires_hours": 24, "username": "reader",
        })
        self.assertFalse(ShareLink.objects.exists())

    def test_legacy_get_is_only_an_entry_and_last_download_ignores_denials(self):
        stored = upload(self.client, self.root)
        link, token = make_link(self.client, stored, max_downloads=1)
        visitor = Client()
        for suffix in ("", "image/", "download/"):
            entry = visitor.get(f"/s/{token}/{suffix}")
            self.assertContains(entry, "share-entry")
            self.assertNotContains(entry, token)
            self.assertEqual(entry["Referrer-Policy"], "strict-origin")
        self.assertFalse(link.accesses.exists())
        self.assertEqual(accept(visitor, token).status_code, 302)
        url = reverse("sharing:download", args=[link.pk])
        self.assertEqual(b"".join(visitor.post(url).streaming_content), b"Meeting notes")
        self.assertEqual(visitor.post(url).status_code, 403)
        success = link.accesses.get(action=ShareAction.DOWNLOAD, result=Result.SUCCESS)
        page = self.client.get("/shares/").context["page_obj"]
        self.assertEqual(page[0].last_download, success.created_at)
        self.client.post(reverse("share-revoke", args=[link.pk]))
        self.assertEqual(accept(visitor, token).status_code, 404)

    @override_settings(PUBLIC_REGISTRATION=False)
    def test_registration_switch_applies_to_both_paths(self):
        visitor = Client()
        for path in ("/register/", "/account/register/"):
            self.assertEqual(visitor.get(path).status_code, 404)
            self.assertEqual(visitor.post(path).status_code, 404)
        for path in ("/login/", "/account/login/"):
            response = visitor.get(path)
            self.assertContains(response, "本站未开放自助注册")
            self.assertNotContains(response, "/account/register/")

    @override_settings(PUBLIC_REGISTRATION=True)
    def test_login_links_to_open_registration(self):
        visitor = Client()
        for path in ("/login/", "/account/login/"):
            response = visitor.get(path)
            self.assertContains(response, 'href="/account/register/">创建账号</a>')
            self.assertNotContains(response, "本站未开放自助注册")
        self.assertContains(visitor.get("/account/register/"), "创建账号")

    @override_settings(PUBLIC_REGISTRATION=True)
    def test_registration_and_upload_limits_shared_by_aliases(self):
        visitor = Client()
        for _ in range(10):
            self.assertEqual(visitor.post("/register/").status_code, 200)
        self.assertEqual(visitor.post("/account/register/").status_code, 429)
        for _ in range(30):
            self.assertEqual(self.client.post("/files/upload/").status_code, 400)
        self.assertEqual(self.client.post(reverse("drive:upload", args=[self.root.pk])).status_code, 429)


class ShareRetryTests(PrivateStorageMixin, TransactionTestCase):
    def test_concurrent_creation_through_both_routes(self):
        owner = User.objects.create_user("writer")
        self.client.force_login(owner)
        stored = upload(self.client, ensure_space(owner).root_folder)
        key = uuid4()
        other = Client()
        other.force_login(owner)
        barrier = Barrier(2)

        def create(client, route, data):
            try:
                barrier.wait(timeout=10)
                return client.post(reverse(route, args=[stored.pk]), data | {"request_id": key}).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            old = pool.submit(create, other, "share-create", {"audience": "public", "hours": 24})
            new = pool.submit(create, self.client, "sharing:create", {"permission": "download", "expires_hours": 24})
            self.assertIn((old.result(), new.result()), ((201, 302), (302, 200)))
        self.assertEqual(ShareLink.objects.get().request_id, key)
