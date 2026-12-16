"""Schedule and persist scan results for privately stored drive objects."""
import logging
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from audit.models import AuditLog, Event
from content_safety.extract import Incomplete
from content_safety.models import Scan, State
from content_safety.services import checked_content

from . import storage
from .models import FileStatus, StoredFile


logger = logging.getLogger(__name__)


def scan_one(file, rules):
    # A concurrent review or a newer scanner wins over this snapshot.
    previous = getattr(file, "safety", None)
    scan = Scan(file_id=file.pk, policy=rules.version, sha256=previous.sha256 if previous else "")
    try:
        path = storage.object_path(file.storage_key)
        scan.state, scan.findings = checked_content(path, file.detected_type, file.owner_id, scan, rules)
    except Incomplete:
        scan.state, scan.findings = State.BLOCK, {"unreadable": 1}
    except Exception as exc:
        logger.warning("Scan %s failed (%s)", file.pk, type(exc).__name__)
        scan.state = State.FAILED
        scan.attempts = (previous.attempts if previous else 0) + 1
        scan.retry_at = timezone.now() + timedelta(minutes=min(360, 2 ** min(scan.attempts, 9)))
    scan.checked_at = timezone.now()
    with transaction.atomic():
        locked = StoredFile.objects.select_for_update().get(pk=file.pk)
        if locked.status not in (FileStatus.READY, FileStatus.TRASHED):
            return
        latest = Scan.objects.select_for_update().filter(pk=file.pk).first()
        if latest and (not previous or latest.checked_at != previous.checked_at):
            return
        scan.save()
        if scan.state == State.BLOCK:
            locked.share_version += 1
            locked.save(update_fields=["share_version"])
        AuditLog.objects.create(event=Event.CONTENT_SCAN, object_type=scan.state, object_id=str(file.pk))


def candidates(rules):
    return StoredFile.objects.filter(status__in=[FileStatus.READY, FileStatus.TRASHED]).filter(
        Q(safety__isnull=True) | ~Q(safety__policy=rules.version) | Q(safety__state=State.PENDING)
        | Q(safety__state=State.FAILED, safety__retry_at__lte=timezone.now())
        | Q(safety__checked_at__lt=timezone.now() - timedelta(hours=24),
            safety__state__in=[State.CLEAN, State.WARN, State.PRIVATE])
    ).select_related("safety").order_by("safety__checked_at", "pk")
