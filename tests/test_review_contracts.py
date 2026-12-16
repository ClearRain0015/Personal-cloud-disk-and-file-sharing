"""Component contracts and page regressions for the December review."""
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from audit.services import client_ip
from content_safety import antivirus, extract
from drive.services import ensure_space
from sharing import services

from .test_drive import PrivateStorageMixin
from .test_sharing import upload


class ComponentTests(SimpleTestCase):
    def test_text_budget_counts_only_actual_separators(self):
        with patch.object(extract, "MAX_TEXT", 5):
            for parts in [["abcde"], ["ab", "cd"], ["a", "", "bc"]]:
                with self.subTest(parts=parts), patch.object(extract, "pieces", return_value=parts):
                    self.assertEqual(extract.extract(None, "text/plain"), "\n".join(parts))

    def test_over_budget_text_stops_extraction(self):
        with patch.object(extract, "MAX_TEXT", 5), patch.object(extract, "pieces", return_value=["ab", "cde"]):
            with self.assertRaises(extract.Incomplete):
                extract.extract(None, "text/plain")

    def test_scanner_reassembles_split_replies(self):
        client = Mock()
        client.recv.side_effect = [b"stream:", b" OK", b"\0"]
        self.assertEqual(antivirus.reply(client), "stream: OK")

    def test_scanner_incomplete_reply_is_an_error(self):
        client = Mock()
        client.recv.side_effect = [b"stream: OK", b""]
        with self.assertRaises(OSError):
            antivirus.reply(client)

    def test_audit_address_respects_proxy_configuration(self):
        request = RequestFactory().get("/", REMOTE_ADDR="192.0.2.10", HTTP_X_REAL_IP="2001:db8::1")
        with self.settings(AUDIT_USE_PROXY_IP=False):
            self.assertEqual(client_ip(request), "192.0.2.10")
        with self.settings(AUDIT_USE_PROXY_IP=True):
            self.assertEqual(client_ip(request), "2001:db8::1")
            request.META.pop("HTTP_X_REAL_IP")
            self.assertIsNone(client_ip(request))

    def test_session_retains_only_twenty_live_shares(self):
        now = timezone.now()
        request = SimpleNamespace(session={services.SESSION_KEY: {"old": {"expires": now.timestamp() - 1}}})
        keys = [uuid4() for _ in range(21)]
        with patch.object(services.timezone, "now", return_value=now):
            for key in keys:
                link = SimpleNamespace(pk=key, expires_at=now + timedelta(hours=2))
                services._remember(request, link, granted=True)
                self.assertNotIn("old", request.session[services.SESSION_KEY])
        entries = request.session[services.SESSION_KEY]
        self.assertEqual(list(entries), [str(key) for key in keys[1:]])
        self.assertEqual(entries[str(keys[-1])]["expires"], (now + timedelta(minutes=30)).timestamp())

    def test_share_expiry_caps_session_grant(self):
        request = SimpleNamespace(session={})
        link = SimpleNamespace(pk=uuid4(), expires_at=timezone.now() + timedelta(minutes=1))
        services._remember(request, link, granted=True)
        entry = request.session[services.SESSION_KEY][str(link.pk)]
        self.assertEqual(entry["expires"], link.expires_at.timestamp())


@override_settings(CLAMD_SOCKET="", CONTENT_OCR=False)
class PageContractTests(PrivateStorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.owner = get_user_model().objects.create_user("review-owner")
        self.client.force_login(self.owner)
        self.root = ensure_space(self.owner).root_folder

    def test_personal_pages_forbid_storage(self):
        for route in ("drive:index", "drive:trash", "accounts:profile", "audit:mine",
                      "points:index", "sharing:history", "api:space"):
            with self.subTest(route=route):
                response = self.client.get(reverse(route))
                self.assertEqual(response.status_code, 200)
                directives = response.get("Cache-Control", "").split(", ")
                self.assertIn("no-store", directives)
                self.assertIn("private", directives)

    def test_directory_query_count_is_independent_of_file_count(self):
        def measure():
            with CaptureQueriesContext(connection) as queries:
                response = self.client.get(reverse("drive:index"))
            self.assertEqual(response.status_code, 200)
            return len(queries)

        upload(self.client, self.root, "first.txt")
        measure()  # Warm up any lazy template and permission lookups.
        single = measure()
        for name in ("second.txt", "third.txt", "fourth.txt"):
            upload(self.client, self.root, name)
        self.assertEqual(measure(), single)

    def test_private_filename_is_rendered_as_text(self):
        upload(self.client, self.root, "A&B.txt")
        response = self.client.get(reverse("drive:index"))
        self.assertContains(response, "A&amp;B.txt")
        self.assertNotContains(response, "A&B.txt")
