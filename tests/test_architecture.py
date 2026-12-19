"""Regression coverage for module boundaries, folder navigation and delivery locks."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Event as Signal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connection, connections
from django.http import Http404
from django.test import Client, SimpleTestCase, TestCase, TransactionTestCase, override_settings
from django.urls import reverse

from audit.models import AuditLog, Event, Result
from content_safety.inspection import inspect_path, stream_fingerprint
from content_safety.models import State
from content_safety.policy import Policy
from core.exceptions import FolderUnavailable
from drive import services, storage
from drive.listing import folder_trail
from drive.models import Folder
from sharing.models import ShareAction

from .test_delivery import DeliverySetup
from .test_drive import PrivateStorageMixin
from .test_sharing import accept, upload


class InspectionTests(SimpleTestCase):
    def test_inspection_does_not_require_storage_or_database(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.txt"
            path.write_text("user@example.org", encoding="utf8")
            rules = Policy((), "", False, "")
            state, findings = inspect_path(path, "text/plain", rules, check_virus=False)
        self.assertEqual((state, findings), (State.PRIVATE, {"email": 1}))

    def test_engine_block_precedes_extraction(self):
        with patch("content_safety.antivirus.infected", return_value=True):
            state, findings = inspect_path(None, "text/plain", None, check_virus=True)
        self.assertEqual((state, findings), (State.BLOCK, {"malware": 1}))


class NavigationTests(PrivateStorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.user = get_user_model().objects.create_user("directory-owner")
        self.client.force_login(self.user)
        self.root = services.ensure_space(self.user).root_folder
        self.other = services.ensure_space(get_user_model().objects.create_user("other")).root_folder

    def child(self, parent, name):
        return Folder.objects.create(owner=self.user, parent=parent, name=name, name_key=name)

    def test_ancestor_queries_are_batched(self):
        path = [self.root]
        for i in range(132):
            path.append(self.child(path[-1], f"level-{i}"))
        for depth, count in [(0, 0), (1, 0), (32, 1), (132, 2)]:
            with self.subTest(depth=depth), self.assertNumQueries(count):
                result = folder_trail(path[depth], self.root)
                self.assertEqual([f.name for f in result], [f.name for f in path[:depth + 1]])

    def test_inconsistent_parent_is_not_disclosed(self):
        leaf = self.child(self.other, "misplaced")
        with self.assertRaises(FolderUnavailable):
            folder_trail(leaf, self.root)
        response = self.client.get(reverse("api:folders"), {"folder_id": leaf.pk})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "folder_not_found")

    def test_move_only_lists_selected_page_and_preserves_post(self):
        parent = self.child(self.root, "parent")
        children = [self.child(parent, f"child-{i:02}") for i in range(26)]
        self.child(children[-1], "grandchild")
        stored = upload(self.client, self.root)
        url = reverse("drive:move", args=[stored.pk])
        response = self.client.get(url, {"target": parent.pk, "page": 2})
        self.assertContains(response, "child-25")
        self.assertNotContains(response, "child-00")
        self.assertNotContains(response, "grandchild")
        self.assertEqual(response.context["page_obj"].paginator.count, 26)
        self.assertEqual(self.client.post(url, {"folder": children[-1].pk}).status_code, 302)
        stored.refresh_from_db()
        self.assertEqual(stored.folder_id, children[-1].pk)

    def test_move_rejects_foreign_or_invalid_target(self):
        stored = upload(self.client, self.root)
        url = reverse("drive:move", args=[stored.pk])
        for target in [self.other.pk, "invalid"]:
            with self.subTest(target=target):
                self.assertEqual(self.client.get(url, {"target": target}).status_code, 404)

    def test_missing_resource_is_a_domain_exception(self):
        with self.assertRaises(FolderUnavailable) as raised:
            services.owned_folder(self.user, self.other.pk)
        self.assertNotIsInstance(raised.exception, Http404)

    def test_each_denial_has_exactly_one_audit_record(self):
        denied = AuditLog.objects.filter(actor=self.user, event=Event.ACCESS_DENIED, result=Result.DENIED)
        self.assertEqual(self.client.get(reverse("drive:folder", args=[self.other.pk])).status_code, 404)
        self.assertEqual(denied.count(), 1)
        result = self.client.get(reverse("api:folders"), {"folder_id": self.other.pk})
        self.assertEqual(result.status_code, 404)
        self.assertEqual(result.json()["error"]["code"], "folder_not_found")
        self.assertEqual(denied.count(), 2)


@override_settings(CLAMD_SOCKET="", CONTENT_OCR=False)
class DeliveryLockTests(DeliverySetup, TransactionTestCase):
    def request_download(self):
        try:
            reader = Client()
            reader.force_login(self.recipient)
            accept(reader, self.token)
            response = reader.post(self.url("download"))
            response.close()
            return response.status_code
        finally:
            connections.close_all()

    def assert_unreleased(self):
        self.link.refresh_from_db()
        self.assertEqual(self.link.download_count, 0)
        self.assertIsNone(self.delivery().released_at)
        self.assertFalse(self.link.accesses.filter(action=ShareAction.DOWNLOAD, result=Result.SUCCESS).exists())

    def test_revocation_can_finish_during_fingerprint(self):
        self.issue()
        started, resume = Signal(), Signal()

        def pause(handle):
            self.assertFalse(connection.in_atomic_block)
            started.set()
            self.assertTrue(resume.wait(10))
            return stream_fingerprint(handle)

        with patch("sharing.services.stream_fingerprint", side_effect=pause), ThreadPoolExecutor(1) as pool:
            future = pool.submit(self.request_download)
            try:
                self.assertTrue(started.wait(10))
                self.assertEqual(self.client.post(self.url("revoke")).status_code, 302)
            finally:
                resume.set()
            self.assertEqual(future.result(timeout=12), 404)
        self.assert_unreleased()

    def test_concurrent_delivery_downloads_share_one_allowance(self):
        self.issue(max_downloads=1)
        both = Barrier(2, timeout=10)

        def synchronize(handle):
            digest = stream_fingerprint(handle)
            both.wait()
            return digest

        with patch("sharing.services.stream_fingerprint", side_effect=synchronize), ThreadPoolExecutor(2) as pool:
            futures = [pool.submit(self.request_download) for _ in range(2)]
            self.assertEqual(sorted(job.result(timeout=20) for job in futures), [200, 403])
        self.link.refresh_from_db()
        self.assertEqual(self.link.download_count, 1)
        self.assertIsNotNone(self.delivery().released_at)

    def test_change_between_digest_and_release_is_rejected(self):
        self.issue()
        handles = []

        def change(handle):
            handles.append(handle)
            digest = stream_fingerprint(handle)
            storage.object_path(self.file.storage_key).write_bytes(b"replacement contents")
            return digest

        with patch("sharing.services.stream_fingerprint", side_effect=change):
            self.assertEqual(self.reader.post(self.url("download")).status_code, 404)
        self.assertTrue(handles[0].closed)
        self.assert_unreleased()

    def test_failed_audit_rolls_back_download_and_closes_handle(self):
        self.issue()
        handles = []

        def track(handle):
            handles.append(handle)
            return stream_fingerprint(handle)

        with patch("sharing.services.stream_fingerprint", side_effect=track), \
                patch("sharing.services.record", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                self.reader.post(self.url("download"))
        self.assertTrue(handles[0].closed)
        self.assert_unreleased()
