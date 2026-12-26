from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import connections
from django.db.models import ProtectedError
from django.test import Client, RequestFactory, TestCase, TransactionTestCase
from django.urls import reverse

from core.exceptions import ResourceUnavailable
from audit.models import AuditLog, Event
from drive import services, storage
from drive.models import FileStatus, Folder

from .test_drive import PrivateStorageMixin
from .test_sharing import accept, make_link, upload


User = get_user_model()
RECIPIENT_PASSWORD = "Garden-route-Amber-41"


class TrashTests(PrivateStorageMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user("trash-owner")
        cls.other = User.objects.create_user("other-user")

    def setUp(self):
        super().setUp()
        self.client.force_login(self.owner)
        self.space = services.ensure_space(self.owner)
        self.root = self.space.root_folder

    def send_to_trash(self, file):
        response = self.client.post(reverse("drive:send_to_trash", args=[file.pk]))
        self.assertEqual(response.status_code, 302)
        file.refresh_from_db()

    def test_trash_keeps_quota_and_restores_original_folder(self):
        folder = Folder.objects.create(owner=self.owner, parent=self.root, name="Notes", name_key="notes")
        file = upload(self.client, folder)
        self.send_to_trash(file)
        self.assertEqual(file.status, FileStatus.TRASHED)
        self.assertEqual(file.trashed_from_id, folder.pk)
        self.assertIsNone(file.folder_id)
        self.assertEqual(self.client.get(reverse("drive:download", args=[file.pk])).status_code, 404)
        self.assertContains(self.client.get(reverse("drive:trash")), file.display_name)
        self.space.refresh_from_db()
        self.assertEqual(self.space.used_bytes, file.size_bytes)
        self.assertRedirects(
            self.client.post(reverse("drive:restore", args=[file.pk])),
            reverse("drive:folder", args=[folder.pk]),
        )
        file.refresh_from_db()
        self.assertEqual(file.status, FileStatus.READY)
        self.assertEqual(file.folder_id, folder.pk)
        self.assertIsNone(file.trashed_at)
        self.assertTrue(AuditLog.objects.filter(actor=self.owner, event=Event.FILE_RESTORE).exists())

    def test_restore_uses_root_when_original_folder_is_deleted(self):
        folder = Folder.objects.create(owner=self.owner, parent=self.root, name="Old", name_key="old")
        file = upload(self.client, folder)
        self.send_to_trash(file)
        self.assertEqual(self.client.post(reverse("drive:delete_folder", args=[folder.pk])).status_code, 302)
        self.assertFalse(Folder.objects.filter(pk=folder.pk).exists())
        self.assertRedirects(
            self.client.post(reverse("drive:restore", args=[file.pk])),
            reverse("drive:folder", args=[self.root.pk]),
        )
        file.refresh_from_db()
        self.assertEqual(file.folder_id, self.root.pk)

    def test_restore_name_collision_preserves_both_files(self):
        file = upload(self.client, self.root)
        self.send_to_trash(file)
        replacement = upload(self.client, self.root, content=b"new file")
        self.assertRedirects(
            self.client.post(reverse("drive:restore", args=[file.pk])), reverse("drive:trash")
        )
        file.refresh_from_db()
        replacement.refresh_from_db()
        self.space.refresh_from_db()
        self.assertEqual(file.status, FileStatus.TRASHED)
        self.assertEqual(replacement.status, FileStatus.READY)
        self.assertEqual(self.space.used_bytes, file.size_bytes + replacement.size_bytes)

    def test_purge_releases_quota_once(self):
        file = upload(self.client, self.root)
        self.send_to_trash(file)
        url = reverse("drive:purge", args=[file.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertRedirects(self.client.post(url), reverse("drive:trash"))
        self.assertEqual(self.client.post(url).status_code, 404)
        file.refresh_from_db()
        self.space.refresh_from_db()
        self.assertEqual(file.status, FileStatus.DELETED)
        self.assertEqual(self.space.used_bytes, 0)
        self.assertFalse(storage.object_path(file.storage_key).exists())
        self.assertTrue(AuditLog.objects.filter(actor=self.owner, event=Event.FILE_PURGE).exists())

    def test_purge_io_failure_keeps_quota_until_retry(self):
        file = upload(self.client, self.root)
        self.send_to_trash(file)
        with patch("drive.storage.object_path", side_effect=PermissionError):
            self.client.post(reverse("drive:purge", args=[file.pk]))
        file.refresh_from_db()
        self.space.refresh_from_db()
        self.assertEqual(file.status, FileStatus.PENDING_DELETE)
        self.assertEqual(self.space.used_bytes, file.size_bytes)
        self.assertTrue(services.finish_delete(self.owner.pk, file.pk))
        self.assertFalse(services.finish_delete(self.owner.pk, file.pk))

    def test_other_user_cannot_list_restore_or_purge_items(self):
        file = upload(self.client, self.root)
        self.send_to_trash(file)
        services.ensure_space(self.other)
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(reverse("drive:trash")), file.display_name)
        for action in ("restore", "purge"):
            self.assertEqual(self.client.post(reverse(f"drive:{action}", args=[file.pk])).status_code, 404)
        file.refresh_from_db()
        self.assertEqual(file.status, FileStatus.TRASHED)


class TrashConcurrencyTests(PrivateStorageMixin, TransactionTestCase):
    def test_restore_and_purge_choose_one_transition(self):
        owner = User.objects.create_user("trash-parallel")
        self.client.force_login(owner)
        space = services.ensure_space(owner)
        file = upload(self.client, space.root_folder)
        self.client.post(reverse("drive:send_to_trash", args=[file.pk]))
        start = Barrier(2, timeout=10)

        def run(action):
            request = RequestFactory().post("/")
            request.user = owner
            try:
                start.wait()
                if action == "restore":
                    services.restore_file(request, file.pk)
                else:
                    services.delete_file(request, file.pk, from_trash=True)
                return action
            except ResourceUnavailable:
                return "denied"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(run, ["restore", "purge"]))
        self.assertEqual(outcomes.count("denied"), 1)
        file.refresh_from_db()
        space.refresh_from_db()
        if "restore" in outcomes:
            self.assertEqual(file.status, FileStatus.READY)
            self.assertEqual(space.used_bytes, file.size_bytes)
        else:
            self.assertEqual(file.status, FileStatus.DELETED)
            self.assertEqual(space.used_bytes, 0)


class RecipientSharingTests(PrivateStorageMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user("share-owner")
        cls.target = User.objects.create_user("share-recipient", password=RECIPIENT_PASSWORD)
        cls.other = User.objects.create_user("share-other")

    def setUp(self):
        super().setUp()
        self.client.force_login(self.owner)
        self.file = upload(self.client, services.ensure_space(self.owner).root_folder)
        self.visitor = Client()

    def test_recipient_can_sign_in_after_opening_link(self):
        link, token = make_link(self.client, self.file, recipient=self.target.username)
        url = reverse("sharing:detail", args=[link.pk])
        self.assertEqual(accept(self.visitor, token).status_code, 302)
        self.assertRedirects(
            self.visitor.get(url), f"{reverse('accounts:login')}?next={url}",
            fetch_redirect_response=False,
        )
        response = self.visitor.post(reverse("accounts:login"), {
            "username": self.target.username, "password": RECIPIENT_PASSWORD, "next": url,
        })
        self.assertRedirects(response, url)
        self.assertContains(self.visitor.get(url), self.file.display_name)

    def test_wrong_account_has_no_metadata_or_download(self):
        link, token = make_link(self.client, self.file, recipient=self.target.username, max_downloads=1)
        accept(self.visitor, token)
        self.visitor.force_login(self.other)
        response = self.visitor.get(reverse("sharing:detail", args=[link.pk]))
        self.assertNotContains(response, self.file.display_name, status_code=403)
        self.assertEqual(self.visitor.get(reverse("sharing:preview", args=[link.pk])).status_code, 403)
        self.assertEqual(self.visitor.post(reverse("sharing:download", args=[link.pk])).status_code, 403)
        link.refresh_from_db()
        self.assertEqual(link.download_count, 0)
        with self.assertRaises(ProtectedError):
            self.target.delete()

    def test_recipient_and_password_are_both_checked(self):
        link, token = make_link(self.client, self.file, recipient=self.target.username,
                                password=RECIPIENT_PASSWORD, max_downloads=1)
        self.visitor.force_login(self.target)
        self.assertEqual(accept(self.visitor, token).status_code, 302)
        url = reverse("sharing:download", args=[link.pk])
        self.assertEqual(self.visitor.post(url).status_code, 403)
        self.assertEqual(self.visitor.post(
            reverse("sharing:unlock", args=[link.pk]), {"password": RECIPIENT_PASSWORD}
        ).status_code, 302)
        self.assertEqual(b"".join(self.visitor.post(url).streaming_content), b"Meeting notes")
        self.assertEqual(self.visitor.post(url).status_code, 403)

    def test_old_unlocked_link_stays_invalid_after_restore(self):
        link, token = make_link(self.client, self.file, password=RECIPIENT_PASSWORD)
        accept(self.visitor, token)
        self.visitor.post(reverse("sharing:unlock", args=[link.pk]), {"password": RECIPIENT_PASSWORD})
        preview = reverse("sharing:preview", args=[link.pk])
        self.assertEqual(self.visitor.get(preview).status_code, 200)
        self.client.post(reverse("drive:send_to_trash", args=[self.file.pk]))
        self.assertEqual(self.visitor.get(preview).status_code, 404)
        self.client.post(reverse("drive:restore", args=[self.file.pk]))
        self.assertEqual(self.visitor.get(preview).status_code, 404)
        self.assertEqual(accept(Client(), token).status_code, 404)
        replacement, new_token = make_link(self.client, self.file)
        self.assertGreater(replacement.file_share_version, link.file_share_version)
        self.assertEqual(accept(self.visitor, new_token).status_code, 302)
        self.assertEqual(self.visitor.get(reverse("sharing:preview", args=[replacement.pk])).status_code, 200)


class OperationsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.member = User.objects.create_user("regular-member")
        cls.staff = User.objects.create_user("audit-staff", is_staff=True)
        cls.staff.user_permissions.add(Permission.objects.get(codename="view_auditlog"))
        cls.admin = User.objects.create_superuser("operations-admin")

    def test_personal_activity_filters_actor_before_rendering(self):
        AuditLog.objects.create(actor=self.member, event=Event.FILE_UPLOAD, object_id="my-event")
        AuditLog.objects.create(actor=self.staff, event=Event.FILE_UPLOAD, object_id="staff-event")
        AuditLog.objects.create(event=Event.SHARE_ACCESS, object_id="guest-event")
        self.client.force_login(self.member)
        response = self.client.get(reverse("audit:mine"))
        self.assertContains(response, "my-event")
        self.assertNotContains(response, "staff-event")
        self.assertNotContains(response, "guest-event")

    def test_operations_reuses_login_and_denies_regular_accounts(self):
        response = self.client.get(reverse("operations:index"), follow=True)
        self.assertEqual(response.request["PATH_INFO"], reverse("operations:login"))
        self.assertContains(response, "登录运维后台")
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse("operations:index"), follow=True).status_code, 403)

    def test_audit_operator_can_read_but_cannot_edit_or_manage_users(self):
        event = AuditLog.objects.create(actor=self.member, event=Event.LOGIN)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("operations:audit_auditlog_changelist")).status_code, 200)
        change = reverse("operations:audit_auditlog_change", args=[event.pk])
        self.assertEqual(self.client.get(change).status_code, 200)
        self.assertEqual(self.client.post(change, {"object_id": "edit"}).status_code, 403)
        self.assertEqual(self.client.get(reverse("operations:auth_user_changelist")).status_code, 403)

    def test_superuser_creates_user_and_audit_event(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("operations:auth_user_add"), {
            "username": "managed-account", "usable_password": "true",
            "password1": RECIPIENT_PASSWORD, "password2": RECIPIENT_PASSWORD,
        })
        self.assertEqual(response.status_code, 302)
        member = User.objects.get(username="managed-account")
        self.assertTrue(member.check_password(RECIPIENT_PASSWORD))
        self.assertTrue(AuditLog.objects.filter(
            actor=self.admin, event=Event.ADMIN_USER_CREATE, object_id=str(member.pk),
        ).exists())
