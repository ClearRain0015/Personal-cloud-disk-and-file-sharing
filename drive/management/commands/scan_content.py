from django.core.management.base import BaseCommand, CommandError

from content_safety import policy
from drive import scanning


class Command(BaseCommand):
    help = "Scan pending, stale and previously unexamined private files."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=50)

    def handle(self, *args, **options):
        if options["limit"] < 1:
            raise CommandError("Use a positive batch size.")
        rules = policy.current()
        count = 0
        for file in scanning.candidates(rules)[:options["limit"]]:
            scanning.scan_one(file, rules)
            count += 1
        self.stdout.write(f"Examined {count} file(s).")
