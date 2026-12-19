from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.management import call_command, CommandError
from django.db import connections, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse

from audit.models import AuditLog, Event
from drive import services
from drive.models import DriveSpace, Folder

from .test_drive import PrivateStorageMixin
from .test_sharing import upload


User = get_user_model()


class DriveApiTests(PrivateStorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.owner = User.objects.create_user("api-owner")
        self.other = User.objects.create_user("api-other")

    def test_session_and_protected_reads(self):
        url = reverse("api:session")
        self.assertEqual(self.client.get(url).json(), {"authenticated": False, "user": None})
        for name in ["api:space", "api:folders"]:
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.json()["error"]["code"], "login_required")
            self.assertIn("no-store", response["Cache-Control"])
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(url).json(), {
            "authenticated": True, "user": {"id": self.owner.pk, "username": self.owner.username},
        })
        self.assertFalse(DriveSpace.objects.exists())
        response = self.client.head(url)
        self.assertEqual(response.status_code, 405)
        self.assertEqual(response["Allow"], "GET")

    @override_settings(DRIVE_QUOTA_BYTES=123)
    def test_new_account_space_and_existing_quota(self):
        self.client.force_login(self.owner)
        url = reverse("api:space")
        data = self.client.get(url).json()
        root = Folder.objects.get(owner=self.owner)
        self.assertEqual(data, {"root_folder_id": str(root.pk), "quota_bytes": 123,
                                "used_bytes": 0, "available_bytes": 123})
        DriveSpace.objects.filter(owner=self.owner).update(quota_bytes=211)
        upload(self.client, root, content=b"notes")
        with override_settings(DRIVE_QUOTA_BYTES=333):
            data = self.client.get(url).json()
        self.assertEqual((data["quota_bytes"], data["used_bytes"], data["available_bytes"]), (211, 5, 206))

    def test_directory_and_search(self):
        self.client.force_login(self.other)
        upload(self.client, services.ensure_space(self.other).root_folder, "notes-foreign.txt")
        self.client.force_login(self.owner)
        root = services.ensure_space(self.owner).root_folder
        child = Folder.objects.create(owner=self.owner, parent=root, name="Lab", name_key="lab")
        visible = upload(self.client, child, "notes.txt")
        trashed = upload(self.client, child, "notes-old.txt")
        self.client.post(reverse("drive:send_to_trash", args=[trashed.pk]))
        url = reverse("api:folders")
        top = self.client.get(url).json()
        self.assertEqual([item["id"] for item in top["folders"]["items"]], [str(child.pk)])
        self.assertEqual(top["files"]["total"], 0)
        nested = self.client.get(url, {"folder_id": child.pk}).json()
        self.assertEqual([item["id"] for item in nested["trail"]], [str(root.pk), str(child.pk)])
        result = self.client.get(url, {"q": " notes "}).json()
        self.assertEqual(result["query"], "notes")
        self.assertEqual(result["folders"]["total"], 0)
        self.assertEqual([item["id"] for item in result["files"]["items"]], [str(visible.pk)])
        self.assertEqual(result["files"], nested["files"])
        self.assertEqual(set(nested["files"]["items"][0]),
                         {"id", "name", "folder_id", "size_bytes", "content_type", "created_at"})

    def test_independent_pagination(self):
        self.client.force_login(self.owner)
        root = services.ensure_space(self.owner).root_folder
        for i in range(26):
            Folder.objects.create(owner=self.owner, parent=root, name=f"dir-{i:02}", name_key=str(i))
            upload(self.client, root, f"doc-{i}.txt")
        url = reverse("api:folders")
        result = self.client.get(url, {"directories": 2, "page": "invalid"}).json()
        self.assertEqual(result["folders"]["page"], 2)
        self.assertEqual([item["name"] for item in result["folders"]["items"]], ["dir-25"])
        self.assertEqual(result["files"]["page"], 1)
        self.assertEqual(len(result["files"]["items"]), 25)
        last = self.client.get(url, {"page": 99}).json()["files"]
        self.assertEqual((last["page"], last["pages"], last["total"], len(last["items"])), (2, 2, 26, 1))

        reversed_page = self.client.get(url, {"directories": 2, "sort": "reverse"}).json()
        self.assertEqual([item["name"] for item in reversed_page["folders"]["items"]], ["dir-00"])

    def test_sorting_files_and_search(self):
        self.client.force_login(self.owner)
        root = services.ensure_space(self.owner).root_folder
        upload(self.client, root, "b.txt", content=b"x")
        upload(self.client, root, "a.txt", content=b"aaa")
        upload(self.client, root, "c.txt", content=b"cc")
        for sort, names in [
            ("name", "abc"), ("reverse", "cba"), ("largest", "acb"), ("smallest", "bca"),
            ("oldest", "bac"), ("recent", "cab"), ("invalid", "cab"),
        ]:
            with self.subTest(sort=sort):
                params = {"sort": sort, "q": ".txt"}
                expected = [f"{name}.txt" for name in names]
                data = self.client.get(reverse("api:folders"), params).json()
                self.assertEqual([item["name"] for item in data["files"]["items"]], expected)
                html = self.client.get(reverse("drive:index"), params)
                self.assertEqual([item.display_name for item in html.context["page_obj"]], expected)

    def test_foreign_missing_and_invalid_folder(self):
        self.client.force_login(self.owner)
        url = reverse("api:folders")
        for folder_id in [services.ensure_space(self.other).root_folder_id, uuid4()]:
            response = self.client.get(url, {"folder_id": folder_id})
            self.assertEqual(response.status_code, 404)
            self.assertEqual(response.json()["error"]["code"], "folder_not_found")
        self.assertEqual(AuditLog.objects.filter(actor=self.owner, event=Event.ACCESS_DENIED).count(), 2)
        response = self.client.get(url, {"folder_id": "bad"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "invalid_folder_id")

    @override_settings(DRIVE_QUOTA_BYTES=4)
    def test_grant_initializes_and_upload_uses_new_quota(self):
        space = services.increase_quota(self.owner, 2)
        self.client.force_login(self.owner)
        upload(self.client, space.root_folder, content=b"123456")
        space.refresh_from_db()
        self.assertEqual((space.quota_bytes, space.used_bytes), (6, 6))

    def test_invalid_grant_and_outer_rollback(self):
        for size in [0, -1, 1.5, True]:
            with self.assertRaises(ValueError):
                services.increase_quota(self.owner, size)
        self.assertFalse(DriveSpace.objects.exists())
        with transaction.atomic():
            services.increase_quota(self.owner, 1024)
            transaction.set_rollback(True)
        self.assertFalse(DriveSpace.objects.exists())
        self.assertFalse(Folder.objects.exists())

    def test_readonly_usage_check(self):
        self.client.force_login(self.owner)
        space = services.ensure_space(self.owner)
        root = space.root_folder
        upload(self.client, root, content=b"1234")
        trash = upload(self.client, root, "trash.txt", b"123")
        self.client.post(reverse("drive:send_to_trash", args=[trash.pk]))
        pending = upload(self.client, root, "pending.txt", b"12")
        with patch("drive.storage.object_path", side_effect=PermissionError):
            self.client.post(reverse("drive:delete", args=[pending.pk]))
        deleted = upload(self.client, root, "deleted.txt", b"1")
        self.client.post(reverse("drive:delete", args=[deleted.pk]))
        services.ensure_space(self.other)
        untouched = User.objects.create_user("no-drive")
        output = StringIO()
        call_command("check_drive_usage", stdout=output)
        self.assertIn("checked=2 differences=0", output.getvalue())
        DriveSpace.objects.filter(owner=self.owner).update(used_bytes=8)
        output = StringIO()
        with self.assertRaises(CommandError):
            call_command("check_drive_usage", stdout=output)
        self.assertIn(f"owner_id={self.owner.pk} used_bytes=8 file_bytes=9", output.getvalue())
        self.assertIn("checked=2 differences=1", output.getvalue())
        space.refresh_from_db()
        self.assertEqual(space.used_bytes, 8)
        self.assertFalse(DriveSpace.objects.filter(owner=untouched).exists())


class QuotaConcurrencyTests(TransactionTestCase):
    @override_settings(DRIVE_QUOTA_BYTES=10)
    def test_two_first_grants_accumulate(self):
        owner = User.objects.create_user("new-owner")
        start = Barrier(2, timeout=10)

        def grant(size):
            try:
                start.wait()
                services.increase_quota(owner, size)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(grant, [3, 7]))
        self.assertEqual(DriveSpace.objects.get(owner=owner).quota_bytes, 20)
        self.assertEqual(Folder.objects.filter(owner=owner).count(), 1)
