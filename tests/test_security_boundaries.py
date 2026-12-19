"""Regression checks for the security requirements in docs/srs.md."""
import io
import subprocess
import time
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from content_safety import policy
from content_safety.extract import Incomplete, archive_text
from content_safety.models import Rule, Scan, State
from drive import scanning
from drive.models import StoredFile
from drive.services import ensure_space
from drive.storage import storage_root

from .test_drive import PrivateStorageMixin
from .test_sharing import accept, make_link, upload


def small_png():
    data = io.BytesIO()
    Image.new("RGB", (2, 2)).save(data, format="PNG")
    return data.getvalue()


@override_settings(CLAMD_SOCKET="", CONTENT_OCR=False)
class SecurityBoundaryTests(PrivateStorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.user = get_user_model().objects.create_user("owner")
        self.client.force_login(self.user)
        self.space = ensure_space(self.user)
        self.root = self.space.root_folder

    def test_private_storage_rejects_both_overlap_directions(self):
        private = Path(settings.PRIVATE_STORAGE_ROOT)
        for static in (private, private / "public", private.parent):
            with self.subTest(static=static), self.settings(STATIC_ROOT=static):
                with self.assertRaises(ImproperlyConfigured):
                    storage_root()

    @patch("drive.validators.MAX_PIXELS", 3)
    def test_pixel_limit_prevents_publication(self):
        url = reverse("drive:upload", args=[self.root.pk])
        response = self.client.post(url, {"file": SimpleUploadedFile("tiny.png", small_png())})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(StoredFile.objects.exists())
        self.space.refresh_from_db()
        self.assertEqual(self.space.used_bytes, 0)

    def test_share_exchange_keeps_token_out_of_navigation(self):
        link, token = make_link(self.client, upload(self.client, self.root))
        guest = Client()
        response = accept(guest, token)
        self.assertRedirects(response, reverse("sharing:detail", args=[link.pk]))
        self.assertNotIn(token, response["Location"])
        page = guest.get(response["Location"])
        self.assertNotContains(page, token)
        self.assertIn("no-store", page["Cache-Control"])

    def test_archive_member_and_size_limits(self):
        data = io.BytesIO()
        with ZipFile(data, "w") as archive:
            for i in range(201):
                archive.writestr(f"{i}.txt", b"x")
        with self.assertRaises(Incomplete):
            list(archive_text(data, policy.ARCHIVE))
        data = io.BytesIO()
        with ZipFile(data, "w") as archive:
            archive.writestr("a.txt", b"abcd")
        with patch("content_safety.extract.MAX_EXPANDED", 3), self.assertRaises(Incomplete):
            list(archive_text(data, policy.ARCHIVE))

    @override_settings(CONTENT_OCR=True)
    def test_ocr_timeout_keeps_download_closed(self):
        stored = upload(self.client, self.root, "sample.png", small_png())
        with patch("content_safety.extract.subprocess.run",
                   side_effect=subprocess.TimeoutExpired("tesseract", 30)) as run:
            scanning.scan_one(stored, policy.current())
        self.assertEqual(run.call_args.kwargs["timeout"], 30)
        scan = Scan.objects.get(file=stored)
        self.assertEqual(scan.state, State.FAILED)
        self.assertIsNotNone(scan.retry_at)
        self.assertEqual(self.client.get(reverse("drive:download", args=[stored.pk])).status_code, 404)

    def test_confirmation_expires(self):
        Rule.objects.create(kind="type", value=".txt", action=State.WARN)
        stored = upload(self.client, self.root)
        url = reverse("drive:download", args=[stored.pk])
        now = time.time()
        with patch("django.core.signing.time.time", return_value=now):
            token = self.client.get(url).context["confirmation"]
        with patch("django.core.signing.time.time", return_value=now + 301):
            response = self.client.post(url, {"confirmation": token})
        self.assertFalse(response.streaming)
        self.assertNotEqual(response.context["confirmation"], token)

    def test_staff_without_policy_permissions_cannot_review(self):
        stored = upload(self.client, self.root)
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        url = reverse("operations:content_safety_scan_changelist")
        self.assertEqual(self.client.post(url, {
            "action": "rescan", "_selected_action": str(stored.pk),
        }).status_code, 403)
        self.assertEqual(self.client.get(reverse("operations:content_safety_rule_add")).status_code, 403)
        self.assertEqual(Scan.objects.get(file=stored).state, State.CLEAN)

    def test_review_wins_over_stale_scan(self):
        stored = upload(self.client, self.root)
        snapshot = StoredFile.objects.select_related("safety").get(pk=stored.pk)
        self.assertEqual(snapshot.safety.state, State.CLEAN)
        Scan.objects.filter(file=stored).update(state=State.PENDING, checked_at=None)
        scanning.scan_one(snapshot, policy.current())
        self.assertEqual(Scan.objects.get(file=stored).state, State.PENDING)
