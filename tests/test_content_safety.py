import hashlib
import io
import json
from unittest.mock import patch
from zipfile import ZipFile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from audit.models import AuditLog, Event
from content_safety import policy
from content_safety.models import Rule, Scan, State
from drive.models import StoredFile
from drive.services import ensure_space
from drive.storage import object_path
from sharing.models import ShareLink

from .test_drive import PrivateStorageMixin
from .test_sharing import accept, make_link, upload


User = get_user_model()


def archive(name, content):
    data = io.BytesIO()
    with ZipFile(data, "w") as writer:
        writer.writestr(name, content)
    return data.getvalue()


def pdf_sample():
    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=200)
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 20 Td (private@example.org) Tj ET")
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    page[NameObject("/Contents")] = stream
    data = io.BytesIO()
    writer.write(data)
    return data.getvalue()


@override_settings(CLAMD_SOCKET="", CONTENT_OCR=False)
class ContentTests(PrivateStorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.owner = User.objects.create_user("owner")
        self.client.force_login(self.owner)
        self.root = ensure_space(self.owner).root_folder
        self.guest = Client()

    def scan(self):
        call_command("scan_content", stdout=io.StringIO())

    def state(self, file):
        return self.client.get(reverse("api:file_safety", args=[file.pk])).json()["state"]

    def test_unicode_rules_and_exception(self):
        Rule.objects.create(kind="keyword", value="forbid", action=State.BLOCK)
        Rule.objects.create(kind="exception", value="forbidden example")
        rules = policy.current()
        self.assertEqual(rules.inspect("ＦＯＲ\u200bＢＩＤ")[0], State.BLOCK)
        self.assertEqual(rules.inspect("forbidden example")[0], State.CLEAN)
        self.assertEqual(rules.inspect("forbidden example forbid")[0], State.BLOCK)
        url = reverse("drive:create_folder", args=[self.root.pk])
        self.assertEqual(self.client.post(url, {"name": "forbid"}).status_code, 400)
        file = upload(self.client, self.root)
        self.client.post(reverse("drive:rename", args=[file.pk]), {"name": "forbid.txt"})
        file.refresh_from_db()
        self.assertEqual(file.display_name, "summary.txt")

    def test_extension_only_name_still_gets_extension_policy(self):
        Rule.objects.create(kind=Rule.Kind.TYPE, value=".txt", action=State.BLOCK)
        file = SimpleUploadedFile(".txt", b"Notes")
        response = self.client.post(reverse("drive:upload", args=[self.root.pk]), {"file": file})
        self.assertContains(response, "名称触发禁用规则", status_code=400)
        self.assertFalse(StoredFile.objects.exists())

    def test_windows_filename_check_is_separate_from_upload_moderation(self):
        url = reverse("drive:upload", args=[self.root.pk])
        name = "会议纪要：审核示例.txt"
        invalid = self.client.post(url, {"file": SimpleUploadedFile(name.replace("：", ":"), b"Notes")})
        self.assertContains(invalid, "名称不能包含半角字符", status_code=400)

        Rule.objects.create(kind="keyword", value="审核示例", action=State.BLOCK)
        blocked = self.client.post(url, {"file": SimpleUploadedFile(name, b"Notes")})
        self.assertContains(blocked, "名称触发禁用规则", status_code=400)
        self.assertFalse(StoredFile.objects.exists())

        allowed = self.client.post(url, {"file": SimpleUploadedFile("会议纪要：第一期.txt", b"Notes")})
        self.assertEqual(allowed.status_code, 302)
        self.assertEqual(StoredFile.objects.get().display_name, "会议纪要：第一期.txt")

    def test_dlp_without_matched_values(self):
        text = "13800138000 a@b.org 11010519491231002X 4111111111111111 password=sample-secret"
        file = upload(self.client, self.root, content=text.encode())
        self.assertEqual(self.state(file), State.PRIVATE)
        self.assertEqual(file.safety.findings, {
            "phone": 1, "email": 1, "identity": 1, "bank_card": 1, "credential": 1})
        self.assertNotIn("sample-secret", json.dumps(file.safety.findings))
        self.client.post(reverse("sharing:create", args=[file.pk]),
                         {"permission": "download", "expires_hours": 24})
        self.assertFalse(ShareLink.objects.exists())
        user = User.objects.create_user("recipient")
        share, _ = make_link(self.client, file, recipient=user.username)
        self.assertEqual(share.recipient_id, user.pk)

    def test_digest_block_and_owner_scope(self):
        file = upload(self.client, self.root)
        second = upload(self.client, self.root, "duplicate.txt")
        url = reverse("api:file_safety", args=[second.pk])
        self.assertTrue(self.client.get(url).json()["duplicate"])
        self.guest.force_login(User.objects.create_user("other"))
        self.assertEqual(self.guest.get(url).status_code, 404)
        rule = Rule.objects.create(kind="hash", value=hashlib.sha256(b"Meeting notes").hexdigest())
        self.assertEqual(self.state(file), State.BLOCK)
        self.assertEqual(self.client.get(reverse("drive:download", args=[file.pk])).status_code, 404)
        response = self.client.post(reverse("drive:upload", args=[self.root.pk]),
                                    {"file": SimpleUploadedFile("again.txt", b"Meeting notes")})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(StoredFile.objects.count(), 2)
        self.assertEqual(file.safety.sha256, rule.value)

    def test_old_share_is_stopped_by_policy_change_and_quarantine(self):
        file = upload(self.client, self.root)
        share, token = make_link(self.client, file)
        accept(self.guest, token)
        rule = Rule.objects.create(kind="keyword", value="meeting", action=State.BLOCK)
        self.assertEqual(self.state(file), State.PENDING)
        self.assertEqual(self.guest.get(reverse("sharing:preview", args=[share.pk])).status_code, 404)
        self.scan()
        self.assertEqual(self.state(file), State.BLOCK)
        rule.enabled = False
        rule.save()
        self.scan()
        self.assertEqual(self.state(file), State.CLEAN)
        self.assertEqual(self.guest.post(reverse("sharing:download", args=[share.pk])).status_code, 404)

    def test_download_confirmation_is_bound_to_file_and_session(self):
        Rule.objects.create(kind="type", value=".txt", action=State.WARN)
        first = upload(self.client, self.root)
        second = upload(self.client, self.root, "other.txt")
        url = reverse("drive:download", args=[first.pk])
        token = self.client.get(url).context["confirmation"]
        data = {"confirmation": token}
        self.guest.force_login(self.owner)
        self.assertFalse(self.guest.post(url, data).streaming)
        self.assertFalse(self.client.post(reverse("drive:download", args=[second.pk]), data).streaming)
        response = self.client.post(url, data)
        self.assertEqual(b"".join(response.streaming_content), b"Meeting notes")

    def test_executable_confirmation_before_counting(self):
        data = b"MZ" + bytes(58) + (64).to_bytes(4, "little") + b"PE" + bytes(30)
        url = reverse("drive:upload", args=[self.root.pk])
        response = self.client.post(url, {"file": SimpleUploadedFile("tool.exe", data)})
        self.assertEqual(response.status_code, 400)
        self.client.post(url, {"file": SimpleUploadedFile("tool.exe", data), "confirm_executable": "on"})
        file = StoredFile.objects.get()
        self.assertEqual(self.state(file), State.PENDING)
        with patch("content_safety.antivirus.version", return_value="test/1"), \
             patch("content_safety.antivirus.infected", return_value=False):
            self.scan()
        self.assertEqual(self.state(file), State.WARN)
        share, token = make_link(self.client, file, max_downloads=1)
        accept(self.guest, token)
        url = reverse("sharing:download", args=[share.pk])
        prompt = self.guest.post(url)
        share.refresh_from_db()
        self.assertEqual(share.download_count, 0)
        response = self.guest.post(url, {"confirmation": prompt.context["confirmation"]})
        self.assertEqual(b"".join(response.streaming_content), data)
        share.refresh_from_db()
        self.assertEqual(share.download_count, 1)

    @override_settings(CLAMD_SOCKET="/test/clamd")
    def test_failure_retry_and_malware(self):
        file = upload(self.client, self.root)
        with patch("content_safety.antivirus.version", side_effect=OSError):
            self.scan()
        self.assertEqual(self.state(file), State.FAILED)
        self.assertEqual(self.client.get(reverse("drive:download", args=[file.pk])).status_code, 404)
        Scan.objects.update(state=State.PENDING)
        with patch("content_safety.antivirus.version", return_value="test/1"), \
             patch("content_safety.antivirus.infected", return_value=True):
            self.scan()
        self.assertEqual(self.state(file), State.BLOCK)

    def test_legacy_backfill_and_integrity(self):
        file = upload(self.client, self.root)
        Scan.objects.all().delete()
        self.assertEqual(self.state(file), State.PENDING)
        self.scan()
        self.assertEqual(self.state(file), State.CLEAN)
        object_path(file.storage_key).write_bytes(b"changed")
        Scan.objects.update(state=State.PENDING)
        self.scan()
        self.assertEqual(self.state(file), State.BLOCK)

    @override_settings(CLAMD_SOCKET="/test/clamd")
    def test_pending_quota_and_retry(self):
        file = upload(self.client, self.root)
        self.assertEqual(self.state(file), State.PENDING)
        self.assertEqual(self.client.get(reverse("api:space")).json()["used_bytes"], file.size_bytes)
        with patch("content_safety.antivirus.version", side_effect=OSError):
            self.scan()
        with patch("content_safety.antivirus.version", return_value="test/1"), \
             patch("content_safety.antivirus.infected", return_value=False) as scanner:
            self.scan()
            scanner.assert_not_called()
            Scan.objects.update(retry_at=file.created_at)
            self.scan()
            scanner.assert_called_once()
        self.assertEqual(self.state(file), State.CLEAN)

    @override_settings(CLAMD_SOCKET="/test/clamd")
    def test_reuse_requires_matching_engine_and_owner(self):
        with patch("content_safety.antivirus.version", side_effect=["test/1", "test/1", "test/2"]), \
             patch("content_safety.antivirus.infected", return_value=False) as scanner:
            for name in ["first.txt", "second.txt", "third.txt"]:
                upload(self.client, self.root, name)
                self.scan()
            self.assertEqual(scanner.call_count, 2)

    def test_pdf_text(self):
        file = upload(self.client, self.root, "paper.pdf", pdf_sample())
        self.scan()
        self.assertEqual(self.state(file), State.PRIVATE)

    def test_archive_and_office_text(self):
        with patch("content_safety.antivirus.version", return_value="test/1"), \
             patch("content_safety.antivirus.infected", return_value=False):
            for suffix, member in [("docx", "word/document.xml"), ("xlsx", "xl/workbook.xml"), ("zip", "a.txt")]:
                file = upload(self.client, self.root, "test." + suffix,
                              archive(member, "<text>private@example.org</text>"))
                self.scan()
                self.assertEqual(self.state(file), State.PRIVATE)
            file = upload(self.client, self.root, "nested.zip", archive("nested.zip", b"data"))
            self.scan()
            self.assertEqual(self.state(file), State.BLOCK)

    def test_pptx_uses_scan_and_checks_slide_text(self):
        data = io.BytesIO()
        with ZipFile(data, "w") as writer:
            writer.writestr("ppt/presentation.xml", "<presentation/>")
            writer.writestr("ppt/slides/slide1.xml", "<slide><text>private@example.org</text></slide>")
        file = upload(self.client, self.root, "briefing.PPTX", data.getvalue())
        self.assertEqual(file.detected_type, policy.PPTX)
        self.assertEqual(self.state(file), State.PENDING)
        self.assertEqual(self.client.get(reverse("drive:download", args=[file.pk])).status_code, 404)
        with patch("content_safety.antivirus.version", return_value="test/1"), \
             patch("content_safety.antivirus.infected", return_value=False) as scanner:
            self.scan()
        scanner.assert_called_once()
        self.assertEqual(self.state(file), State.PRIVATE)

    def test_clean_pptx_can_be_downloaded_as_an_attachment(self):
        data = archive("ppt/presentation.xml", "<presentation/>")
        file = upload(self.client, self.root, "slides.pptx", data)
        with patch("content_safety.antivirus.version", return_value="test/1"), \
             patch("content_safety.antivirus.infected", return_value=False):
            self.scan()
        self.assertEqual(self.state(file), State.CLEAN)
        response = self.client.get(reverse("drive:download", args=[file.pk]))
        self.assertEqual(response["Content-Type"], policy.PPTX)
        self.assertTrue(response["Content-Disposition"].startswith("attachment;"))
        self.assertEqual(b"".join(response.streaming_content), data)

    def test_pptx_rejects_archive_without_presentation_part(self):
        file = upload(self.client, self.root, "fake.pptx", archive("a.txt", "not a presentation"))
        with patch("content_safety.antivirus.version", return_value="test/1"), \
             patch("content_safety.antivirus.infected", return_value=False):
            self.scan()
        self.assertEqual(self.state(file), State.BLOCK)

    @override_settings(CONTENT_OCR=True)
    def test_image_ocr(self):
        data = io.BytesIO()
        Image.new("RGB", (10, 10)).save(data, "PNG")
        file = upload(self.client, self.root, "photo.png", data.getvalue())
        with patch("content_safety.extract.ocr", return_value="a@example.org"):
            self.scan()
        self.assertEqual(self.state(file), State.PRIVATE)

    def test_admin_import_and_review(self):
        file = upload(self.client, self.root)
        url = reverse("operations:content_safety_rule_add")
        self.assertEqual(self.client.get(url, follow=True).status_code, 403)
        self.client.force_login(User.objects.create_superuser("ops"))
        response = self.client.post(url, {"kind": "keyword", "value": "one", "action": "warn",
                                          "enabled": "on", "extra_keywords": "two\nthree"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Rule.objects.count(), 3)
        url = reverse("operations:content_safety_scan_changelist")
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.post(url, {"action": "rescan", "_selected_action": str(file.pk)})
        self.assertEqual(Scan.objects.get().state, State.PENDING)
        self.assertTrue(AuditLog.objects.filter(event=Event.CONTENT_REVIEW).exists())
