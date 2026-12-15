import hashlib
import logging
from datetime import timedelta
from uuid import uuid4

from django.conf import settings
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from audit.models import AuditLog, Event
from drive import storage
from drive.models import FileStatus, StoredFile

from . import antivirus, policy
from .extract import Incomplete, MAX_TEXT, extract
from .models import Scan, State
from .policy import ARCHIVE, DOCX, EXECUTABLE, ORDER, XLSX


logger = logging.getLogger(__name__)
REQUIRE_ENGINE = {EXECUTABLE, ARCHIVE, DOCX, XLSX}


def stream_fingerprint(source):
    result = hashlib.sha256()
    for chunk in iter(lambda: source.read(65536), b""):
        result.update(chunk)
    return result.hexdigest()


def fingerprint(path):
    with path.open("rb") as source:
        return stream_fingerprint(source)


def prepare(path, kind, size, name, confirmed):
    rules = policy.current()
    rules.check_name(name)
    if kind == EXECUTABLE and not confirmed:
        raise ValidationError("EXE 可运行程序。请确认来源可信后勾选上传提示。")
    digest = fingerprint(path)
    if digest in rules.hashes:
        raise ValidationError("文件指纹已被禁用。")
    scan = Scan(sha256=digest, policy=rules.version)
    # Small local reads finish before the upload transaction takes any database locks.
    if not settings.CLAMD_SOCKET and kind not in REQUIRE_ENGINE and not settings.CONTENT_OCR:
        if kind.startswith("image/") or (kind == "text/plain" and size <= MAX_TEXT):
            scan.state, scan.findings = rules.inspect(extract(path, kind))
            scan.checked_at = timezone.now()
    return scan


def state_for(stored, rules=None):
    rules = rules or policy.current()
    scan = getattr(stored, "safety", None)
    if scan is None:
        return State.PENDING
    if scan.sha256 in rules.hashes or scan.state == State.BLOCK:
        return State.BLOCK
    if scan.policy != rules.version:
        return State.PENDING
    if scan.state in (State.PENDING, State.FAILED):
        return scan.state
    name_state, _ = rules.inspect(stored.display_name, name=True)
    states = [scan.state, name_state]
    if stored.detected_type == EXECUTABLE:
        states.append(State.WARN)
    return max(states, key=ORDER.index)


def require_access(stored, *, sharing=False, recipient_id=None):
    state = state_for(stored)
    if state in (State.PENDING, State.BLOCK, State.FAILED):
        raise ValidationError("文件正在检测或已被隔离，暂不可访问。")
    if sharing and state == State.PRIVATE and recipient_id is None:
        raise ValidationError("检测到敏感内容，请指定接收账号。")
    return state


class ConfirmationRequired(Exception):
    def __init__(self, stored, token):
        self.stored = stored
        self.token = token


def verify_download(request, stored, state, share_id=None):
    if state not in (State.WARN, State.PRIVATE):
        return
    scan = stored.safety
    key = request.session.get("risk_session")
    if not key:
        key = uuid4().hex
        request.session["risk_session"] = key
    context = [key, str(stored.pk), str(share_id), str(request.user.pk), stored.display_name,
               scan.sha256, scan.policy, str(scan.checked_at), stored.share_version]
    signer = signing.TimestampSigner(salt="content_safety.download")
    digest = hashlib.sha256(repr(context).encode()).hexdigest()
    if request.method == "POST":
        try:
            if signer.unsign(request.POST.get("confirmation", ""), max_age=300) == digest:
                return
        except signing.BadSignature:
            pass
    raise ConfirmationRequired(stored, signer.sign(digest))


def checked_content(file, scan, rules, path):
    digest = fingerprint(path)
    if scan.sha256 and scan.sha256 != digest:
        return State.BLOCK, {"integrity": 1}
    scan.sha256 = digest
    if digest in rules.hashes:
        return State.BLOCK, {"fingerprint": 1}
    if settings.CLAMD_SOCKET or file.detected_type in REQUIRE_ENGINE:
        scan.engine = antivirus.version()
        cached = Scan.objects.filter(
            file__owner_id=file.owner_id, file__detected_type=file.detected_type, sha256=digest,
            policy=rules.version, engine=scan.engine, checked_at__gt=timezone.now() - timedelta(hours=24),
            state__in=[State.CLEAN, State.WARN, State.PRIVATE],
        ).exclude(pk=file.pk).first()
        if cached:
            return cached.state, cached.findings
        if antivirus.infected(path):
            return State.BLOCK, {"malware": 1}
    return rules.inspect(extract(path, file.detected_type))


def scan_one(file, rules):
    # A concurrent review or a newer scanner wins over this snapshot.
    previous = getattr(file, "safety", None)
    scan = Scan(file_id=file.pk, policy=rules.version, sha256=previous.sha256 if previous else "")
    try:
        path = storage.object_path(file.storage_key)
        scan.state, scan.findings = checked_content(file, scan, rules, path)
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
