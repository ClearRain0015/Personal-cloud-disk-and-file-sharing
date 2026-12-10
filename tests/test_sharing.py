from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import BytesIO
from threading import Barrier

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from audit.models import AuditLog, Event, Result
from drive import services as drive
from drive.models import StoredFile
from sharing.models import ShareAccessLog, ShareAction, ShareLink, SharePermission
from sharing.services import SESSION_KEY, token_digest

from .test_drive import PrivateStorageMixin


User = get_user_model()
PASSWORD = "summer-map-15"


def upload(client, folder, name="summary.txt", content=b"Meeting notes"):
    response = client.post(reverse("drive:upload", args=[folder.pk]), {
        "file": SimpleUploadedFile(name, content),
    })
    assert response.status_code == 302
    return StoredFile.objects.get(folder=folder, display_name=name)


def make_link(client, stored, **options):
    fields = {"expires_hours": 24, "permission": SharePermission.DOWNLOAD}
    fields.update(options)
    response = client.post(reverse("sharing:create", args=[stored.pk]), fields)
    address = response.context["address"]
    return response.context["share"], address.split("#", 1)[1]


def accept(client, token):
    return client.post(reverse("sharing:enter"), {"token": token})


class SharingTests(PrivateStorageMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("publisher")
        cls.other = User.objects.create_user("visitor-account")

    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)
        self.root = drive.ensure_space(self.user).root_folder
        self.file = upload(self.client, self.root)
        self.visitor = Client()

    def test_create_stores_only_digest_and_password_hash(self):
        link, token = make_link(self.client, self.file, password=PASSWORD, max_downloads=2)
        link.refresh_from_db()
        self.assertEqual(len(token), 43)
        self.assertEqual(link.token_hash, token_digest(token))
        self.assertNotEqual(link.password_hash, PASSWORD)
        self.assertFalse(AuditLog.objects.filter(object_id=token).exists())
        self.assertEqual(link.max_downloads, 2)
        listing = self.client.get(reverse("sharing:history"))
        self.assertNotContains(listing, token)

    def test_anonymous_guest_can_open_link(self):
        link, token = make_link(self.client, self.file)
        response = accept(self.visitor, token)
        self.assertRedirects(response, reverse("sharing:detail", args=[link.pk]))
        self.assertNotIn(token, response["Location"])
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(response["Referrer-Policy"], "same-origin")

    def test_expired_link_refuses_entry(self):
        link, token = make_link(self.client, self.file)
        ShareLink.objects.filter(pk=link.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(accept(self.visitor, token).status_code, 404)

    def test_expired_session_proof_refuses_read(self):
        link, token = make_link(self.client, self.file)
        accept(self.visitor, token)
        session = self.visitor.session
        session[SESSION_KEY][str(link.pk)]["expires"] = 0
        session.save()
        self.assertEqual(self.visitor.get(reverse("sharing:detail", args=[link.pk])).status_code, 404)

    def test_password_unlock_and_wrong_password(self):
        link, token = make_link(self.client, self.file, password=PASSWORD)
        accept(self.visitor, token)
        preview = reverse("sharing:preview", args=[link.pk])
        self.assertEqual(self.visitor.get(preview).status_code, 403)
        url = reverse("sharing:unlock", args=[link.pk])
        self.assertEqual(self.visitor.post(url, {"password": "different"}).status_code, 403)
        self.assertEqual(self.visitor.post(url, {"password": PASSWORD}).status_code, 302)
        self.assertContains(self.visitor.get(preview), "Meeting notes")

    def test_unlock_attempts_are_limited(self):
        link, token = make_link(self.client, self.file, password=PASSWORD)
        accept(self.visitor, token)
        url = reverse("sharing:unlock", args=[link.pk])
        for _ in range(8):
            self.visitor.post(url, {})
        self.assertEqual(self.visitor.post(url, {"password": PASSWORD}).status_code, 429)

    def test_download_limit_charges_once(self):
        link, token = make_link(self.client, self.file, max_downloads=1)
        accept(self.visitor, token)
        url = reverse("sharing:download", args=[link.pk])
        self.assertEqual(self.visitor.get(url).status_code, 405)
        response = self.visitor.post(url)
        self.assertEqual(b"".join(response.streaming_content), b"Meeting notes")
        self.assertEqual(self.visitor.post(url).status_code, 403)
        link.refresh_from_db()
        self.assertEqual(link.download_count, 1)

    def test_preview_only_link_cannot_download_original(self):
        link, token = make_link(self.client, self.file, permission=SharePermission.VIEW)
        accept(self.visitor, token)
        self.assertEqual(self.visitor.post(reverse("sharing:download", args=[link.pk])).status_code, 403)
        self.assertContains(self.visitor.get(reverse("sharing:preview", args=[link.pk])), "Meeting notes")
        link.refresh_from_db()
        self.assertEqual(link.download_count, 0)

    def test_preview_reencodes_image_without_metadata(self):
        image = BytesIO()
        Image.new("RGB", (80, 40), "navy").save(image, "JPEG", comment=b"Internal file metadata")
        file = upload(self.client, self.root, "image.jpg", image.getvalue())
        link, token = make_link(self.client, file, permission=SharePermission.VIEW)
        accept(self.visitor, token)
        response = self.visitor.get(reverse("sharing:preview", args=[link.pk]))
        self.assertEqual(response["Content-Type"], "image/png")
        with Image.open(BytesIO(response.content)) as preview:
            self.assertEqual(preview.size, (80, 40))
        self.assertNotIn(b"Internal file metadata", response.content)

    def test_preview_escapes_markup(self):
        file = upload(self.client, self.root, "markup.txt", b"<strong>Meeting</strong>")
        link, token = make_link(self.client, file, permission=SharePermission.VIEW)
        accept(self.visitor, token)
        response = self.visitor.get(reverse("sharing:preview", args=[link.pk]))
        self.assertContains(response, "&lt;strong&gt;Meeting&lt;/strong&gt;")
        self.assertNotContains(response, "<strong>Meeting</strong>")

    def test_revoked_link_invalidates_existing_session(self):
        link, token = make_link(self.client, self.file)
        accept(self.visitor, token)
        self.client.post(reverse("sharing:revoke", args=[link.pk]))
        self.assertEqual(self.visitor.get(reverse("sharing:preview", args=[link.pk])).status_code, 404)
        self.assertEqual(Client().post(reverse("sharing:enter"), {"token": token}).status_code, 404)

    def test_file_delete_invalidates_link(self):
        link, token = make_link(self.client, self.file)
        accept(self.visitor, token)
        self.client.post(reverse("drive:delete", args=[self.file.pk]))
        self.assertEqual(self.visitor.post(reverse("sharing:download", args=[link.pk])).status_code, 404)

    def test_grant_is_not_shared_between_sessions(self):
        link, token = make_link(self.client, self.file)
        accept(self.visitor, token)
        self.assertEqual(Client().get(reverse("sharing:preview", args=[link.pk])).status_code, 404)

    def test_owner_access_history_and_unauthorized_revoke(self):
        link, token = make_link(self.client, self.file)
        accept(self.visitor, token)
        self.assertTrue(ShareAccessLog.objects.filter(
            share=link, action=ShareAction.OPEN, result=Result.SUCCESS,
        ).exists())
        history_url = reverse("sharing:access_log", args=[link.pk])
        self.assertEqual(self.client.get(history_url).status_code, 200)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(history_url).status_code, 404)
        self.assertEqual(self.client.post(reverse("sharing:revoke", args=[link.pk])).status_code, 404)
        self.assertTrue(AuditLog.objects.filter(event=Event.ACCESS_DENIED).exists())

    def test_share_exchange_is_csrf_protected(self):
        _, token = make_link(self.client, self.file)
        browser = Client(enforce_csrf_checks=True)
        self.assertEqual(accept(browser, token).status_code, 403)

    def test_text_search_treats_punctuation_as_data(self):
        upload(self.client, self.root, "editor's notes.txt")
        response = self.client.get(reverse("drive:index"), {"q": "editor's"})
        self.assertEqual(response.context["page_obj"].paginator.count, 1)


class DownloadConcurrencyTests(PrivateStorageMixin, TransactionTestCase):
    def test_only_one_request_gets_last_available_download(self):
        owner = User.objects.create_user("parallel-owner")
        self.client.force_login(owner)
        folder = drive.ensure_space(owner).root_folder
        file = upload(self.client, folder)
        link, token = make_link(self.client, file, max_downloads=1)
        guests = [Client(), Client()]
        for guest in guests:
            self.assertEqual(accept(guest, token).status_code, 302)

        started = Barrier(2, timeout=10)
        url = reverse("sharing:download", args=[link.pk])

        def download(guest):
            try:
                started.wait()
                response = guest.post(url)
                if response.streaming:
                    self.assertEqual(b"".join(response.streaming_content), b"Meeting notes")
                return response.status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(download, guests))
        self.assertCountEqual(outcomes, [200, 403])
        link.refresh_from_db()
        self.assertEqual(link.download_count, 1)
