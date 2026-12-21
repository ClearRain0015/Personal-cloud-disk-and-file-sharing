import hashlib
import unicodedata
from importlib import import_module
from types import SimpleNamespace
from uuid import UUID

from django.contrib.auth import get_user_model
from django.db import connection
from django.db.migrations.loader import MigrationLoader
from django.test import TestCase

from drive.models import FileStatus, Folder, StoredFile
from drive.services import ensure_space
from drive.validators import name_key


def legacy_key(name):
    return hashlib.sha256(unicodedata.normalize("NFKC", name).casefold().encode()).hexdigest()


class WindowsNameMigrationTests(TestCase):
    def test_existing_records_are_rekeyed_without_changing_names_or_objects(self):
        user = get_user_model().objects.create_user("migration-user")
        root = ensure_space(user).root_folder
        old_root_key = root.name_key
        history = MigrationLoader(connection).project_state([("drive", "0004_windows_name_lengths")]).apps
        migration = import_module("drive.migrations.0005_ntfs_name_keys")
        folder = Folder.objects.create(owner=user, parent=root, name="Folder", name_key=legacy_key("Folder"))
        fields = {"owner": user, "detected_type": "text/plain", "size_bytes": 1}
        # Simulate a target key already occupied by a different entry to
        # ensure the migration is independent of the update order.
        first = StoredFile.objects.create(
            pk=UUID(int=1), folder=folder, display_name="ς.txt", name_key=legacy_key("ς.txt"), **fields,
        )
        second = StoredFile.objects.create(
            pk=UUID(int=2), folder=folder, display_name="letter.txt", name_key=name_key(first.display_name), **fields,
        )
        removed = StoredFile.objects.create(display_name="old.txt", status=FileStatus.DELETED, **fields)
        preexisting = StoredFile.objects.create(
            folder=folder, display_name="Already here.txt", name_key=legacy_key("Already here.txt"), **fields,
        )
        original = [(obj.display_name, obj.storage_key, obj.updated_at) for obj in (first, second, removed, preexisting)]

        migration.migrate_name_keys(history, SimpleNamespace(connection=connection))

        for obj in (root, folder, first, second, removed, preexisting):
            obj.refresh_from_db()
        self.assertEqual(root.name_key, old_root_key)
        self.assertEqual(folder.name_key, name_key(folder.name))
        self.assertEqual(first.name_key, name_key(first.display_name))
        self.assertEqual(second.name_key, name_key(second.display_name))
        self.assertEqual(preexisting.name_key, name_key("ALREADY HERE.TXT"))
        self.assertIsNone(removed.name_key)
        self.assertEqual(original, [(obj.display_name, obj.storage_key, obj.updated_at)
                                    for obj in (first, second, removed, preexisting)])
