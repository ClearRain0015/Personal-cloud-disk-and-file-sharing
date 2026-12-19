"""Chinese content checks, PDF page selection and sharing policy."""
import io
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from PIL import Image
from pypdf import PdfReader, PdfWriter

from content_safety import extract, policy
from content_safety.models import Rule, State
from drive.services import ensure_space
from sharing.models import ShareLink

from .test_content_safety import pdf_sample
from .test_drive import PrivateStorageMixin
from .test_sharing import make_link, upload


def scanned_pdf(*, mixed=False):
    stream = io.BytesIO()
    Image.new("RGB", (100, 100), "white").save(stream, "PDF")
    if not mixed:
        return stream.getvalue()
    writer = PdfWriter()
    page = writer.add_page(PdfReader(io.BytesIO(pdf_sample())).pages[0])
    page.merge_page(PdfReader(stream).pages[0])
    result = io.BytesIO()
    writer.write(result)
    return result.getvalue()


class ChinesePolicyTests(SimpleTestCase):
    def setUp(self):
        self.rules = policy.Policy((), "", False, "")

    def test_bundled_categories_and_normalization(self):
        self.assertEqual(len(dict(policy.LEXICON)), len(policy.LEXICON))
        for word, key in [
            ("代写\u200b论文", "cheating"), ("代开发票", "fraud"),
            ("成人网站", "adult"), ("出售雷管", "weapons"),
        ]:
            with self.subTest(key=key):
                self.assertEqual(self.rules.inspect(word), (State.PRIVATE, {"lexicon_" + key: 1}))
        self.assertEqual(self.rules.inspect("网络招聘与校园贷风险研究.pdf", name=True), (State.CLEAN, {}))

    def test_rule_override_and_local_exception(self):
        rules = policy.Policy((
            (51, Rule.Kind.KEYWORD, "代写论文", State.BLOCK),
            (52, Rule.Kind.EXCEPTION, "抵制代写论文", State.PRIVATE),
        ), "", False, "")
        self.assertEqual(rules.inspect("抵制代写论文"), (State.CLEAN, {}))
        self.assertEqual(rules.inspect("抵制代写论文\n代写论文"), (State.BLOCK, {"rule_51": 1}))

    def test_passport_formats_and_boundaries(self):
        self.assertEqual(self.rules.inspect("护照Ｇ１２３４５６７８ e12345678 EA7654321"),
                         (State.PRIVATE, {"passport": 3}))
        self.assertEqual(self.rules.inspect("EI1234567 EO1234567 EA12345678 idG12345678 EA1234567xyz"),
                         (State.CLEAN, {}))

    def test_addresses_and_landlines(self):
        text = "上海市示例区测试路１２３号\n收货地址：样例小区3栋\n（021）55551234 010-55551234"
        self.assertEqual(self.rules.inspect(text), (State.PRIVATE, {"address": 2, "landline": 2}))
        self.assertEqual(self.rules.inspect("上海市示例区 住址待确认 IP地址:127.0.0.1 2026-12345678"),
                         (State.CLEAN, {}))

    def test_dictionary_revision_changes_policy_key(self):
        with patch.object(policy, "LEXICON_VERSION", "next"):
            self.assertNotEqual(self.rules.version, policy.Policy((), "", False, "").version)


@override_settings(CONTENT_OCR=True)
class PdfPageTests(SimpleTestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "report.pdf"

    def read(self, data):
        self.path.write_bytes(data)
        return extract.extract(self.path, "application/pdf")

    def test_text_only_page_skips_ocr(self):
        with patch.object(extract, "_page_ocr") as render:
            self.assertEqual(self.read(pdf_sample()), "private@example.org")
        render.assert_not_called()

    def test_mixed_page_keeps_native_text_and_filters_duplicate_lines(self):
        with patch.object(extract, "_page_ocr", return_value="private@example.org\nEA1234567"):
            self.assertEqual(self.read(scanned_pdf(mixed=True)), "private@example.org\nEA1234567")

    def test_render_targets_only_requested_page_and_normalizes_chinese_spacing(self):
        image = io.BytesIO()
        Image.new("RGB", (100, 100)).save(image, "PNG")
        rendered = subprocess.CompletedProcess([], 0, image.getvalue())
        recognized = subprocess.CompletedProcess([], 0, "代 写 论 文".encode())
        with patch.object(extract.subprocess, "run", side_effect=[rendered, recognized]) as run:
            self.assertEqual(self.read(scanned_pdf()), "代写论文")
        self.assertEqual(run.call_args_list[0].args[0][1:5], ["-f", "1", "-l", "1"])
        self.assertEqual(run.call_args_list[1].args[0][-2:], ["--psm", "6"])
        self.assertEqual(run.call_args_list[1].kwargs["input"], image.getvalue())

    def test_empty_result_or_disabled_ocr_cannot_clear_a_scan(self):
        with patch.object(extract, "_page_ocr", return_value="  "), self.assertRaises(extract.Incomplete):
            self.read(scanned_pdf())
        with self.settings(CONTENT_OCR=False), self.assertRaises(extract.Incomplete):
            self.read(scanned_pdf())

    def test_deadline_prevents_starting_another_process(self):
        with patch.object(extract, "PDF_OCR_SECONDS", 0), patch.object(extract.subprocess, "run") as run:
            with self.assertRaises(extract.Incomplete):
                self.read(scanned_pdf())
            run.assert_not_called()


@override_settings(CLAMD_SOCKET="", CONTENT_OCR=True)
class ContentSharingTests(PrivateStorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        owner = get_user_model().objects.create_user("sender")
        self.client.force_login(owner)
        self.root = ensure_space(owner).root_folder

    def test_recipient_required_and_no_original_text_in_findings(self):
        file = upload(self.client, self.root, "代写论文.pdf", scanned_pdf())
        with patch.object(extract, "_page_ocr", return_value="家庭住址：测试路12号\nEA1234567"):
            call_command("scan_content", stdout=io.StringIO())
        data = self.client.get(reverse("api:file_safety", args=[file.pk])).json()
        self.assertEqual(data["state"], State.PRIVATE)
        self.assertEqual(data["findings"], {"passport": 1, "address": 1})
        self.assertEqual(data["name_findings"], {"lexicon_cheating": 1})
        self.assertTrue(data["requires_confirmation"])
        self.client.post(reverse("sharing:create", args=[file.pk]),
                         {"permission": "download", "expires_hours": 24})
        self.assertFalse(ShareLink.objects.exists())
        recipient = get_user_model().objects.create_user("recipient")
        link, _ = make_link(self.client, file, recipient=recipient.username)
        self.assertEqual(link.recipient_id, recipient.pk)

    def test_renderer_timeout_is_retried_and_access_stays_closed(self):
        file = upload(self.client, self.root, "paper.pdf", scanned_pdf())
        with patch.object(extract.subprocess, "run", side_effect=subprocess.TimeoutExpired("pdftoppm", 30)):
            call_command("scan_content", stdout=io.StringIO())
        file.refresh_from_db()
        self.assertEqual(file.safety.state, State.FAILED)
        self.assertIsNotNone(file.safety.retry_at)
        self.assertEqual(self.client.get(reverse("drive:download", args=[file.pk])).status_code, 404)
