from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q, Sum

from drive.models import DriveSpace, FileStatus


class Command(BaseCommand):
    help = "Compare recorded usage with billable file sizes for each initialized drive."

    def handle(self, *args, **options):
        billable = [FileStatus.READY, FileStatus.TRASHED, FileStatus.PENDING_DELETE]
        # One SELECT compares both values at the same database snapshot.
        rows = DriveSpace.objects.values("owner_id", "used_bytes").annotate(
            file_bytes=Sum("owner__storedfile__size_bytes",
                           filter=Q(owner__storedfile__status__in=billable), default=0)
        ).order_by("owner_id")

        checked = differences = 0
        for row in rows.iterator(chunk_size=500):
            checked += 1
            if row["used_bytes"] != row["file_bytes"]:
                differences += 1
                self.stdout.write(
                    f"owner_id={row['owner_id']} used_bytes={row['used_bytes']} "
                    f"file_bytes={row['file_bytes']}"
                )
        self.stdout.write(f"checked={checked} differences={differences}")
        if differences:
            raise CommandError("Drive usage differs from file totals.")
