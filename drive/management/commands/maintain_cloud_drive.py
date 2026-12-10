from datetime import timedelta
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from accounts.models import AttemptBucket
from drive import services, storage
from drive.models import FileStatus, StoredFile


class Command(BaseCommand):
    help = "Retry pending deletions and purge old throttle windows."

    def add_arguments(self, parser):
        parser.add_argument(
            "--prune-orphans-offline", action="store_true",
            help="Remove untracked objects and staging files older than 24 hours with the app stopped.",
        )

    def handle(self, *args, **options):
        pending = StoredFile.objects.filter(
            status=FileStatus.PENDING_DELETE
        ).values_list("pk", "owner_id").iterator(chunk_size=200)
        completed = failures = 0
        for file_id, owner_id in pending:
            try:
                completed += services.finish_delete(owner_id, file_id)
            except OSError:
                failures += 1

        cutoff = timezone.now() - timedelta(days=1)
        expired, _ = AttemptBucket.objects.filter(window_start__lt=cutoff).delete()
        self.stdout.write(f"Retried deletions: {completed}; expired throttle windows: {expired}.")
        if options["prune_orphans_offline"]:
            pruned = self.prune(cutoff.timestamp())
            self.stdout.write(f"Pruned untracked private files: {pruned}.")
        if failures:
            raise CommandError(f"Private cleanup is still pending for {failures} file(s).")

    def prune(self, cutoff):
        removed = 0
        for path in storage.private_path("staging").glob("*"):
            if not path.is_symlink() and path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink()
                removed += 1
        for path in storage.private_path("objects").glob("*/*"):
            if path.is_symlink() or not path.is_file() or path.stat().st_mtime >= cutoff:
                continue
            try:
                key = UUID(hex=path.name)
            except ValueError:
                continue
            if storage.object_path(key) != path or StoredFile.objects.filter(storage_key=key).exists():
                continue
            path.unlink()
            removed += 1
        return removed
