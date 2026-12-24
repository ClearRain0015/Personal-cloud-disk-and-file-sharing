import hashlib
from datetime import timedelta
from uuid import uuid4

from django.conf import settings
from django.core import signing
from django.core.exceptions import ValidationError
from django.utils import timezone

from . import antivirus, policy
from .extract import MAX_TEXT
from .inspection import fingerprint, inspect_path
from .models import Scan, State
from .policy import ARCHIVE, EXECUTABLE, OFFICE_MAIN_PARTS, ORDER


REQUIRE_ENGINE = {EXECUTABLE, ARCHIVE, *OFFICE_MAIN_PARTS}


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
        if kind.startswith("image/") or kind == "video/mp4" or (kind == "text/plain" and size <= MAX_TEXT):
            scan.state, scan.findings = inspect_path(path, kind, rules, check_virus=False)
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


UNAVAILABLE = {
    State.PENDING: "文件扫描中，请稍后再试。",
    State.FAILED: "扫描未完成，等待重试。",
    State.BLOCK: "文件已隔离，暂不可访问。",
}


def scan_status(stored, rules=None):
    state = State(state_for(stored, rules))
    label = {State.PENDING: "扫描中", State.BLOCK: "隔离", State.FAILED: "等待重试"}.get(state, state.label)
    return {"state": state, "label": label, "available": state not in UNAVAILABLE,
            "reason": UNAVAILABLE.get(state, "")}


def require_access(stored, *, sharing=False, recipient_id=None):
    state = state_for(stored)
    if state in UNAVAILABLE:
        raise ValidationError(UNAVAILABLE[state])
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


def checked_content(path, kind, owner_id, scan, rules):
    digest = fingerprint(path)
    if scan.sha256 and scan.sha256 != digest:
        return State.BLOCK, {"integrity": 1}
    scan.sha256 = digest
    if digest in rules.hashes:
        return State.BLOCK, {"fingerprint": 1}
    check_virus = bool(settings.CLAMD_SOCKET) or kind in REQUIRE_ENGINE
    if check_virus:
        scan.engine = antivirus.version()
        cached = Scan.objects.filter(
            file__owner_id=owner_id, file__detected_type=kind, sha256=digest,
            policy=rules.version, engine=scan.engine, checked_at__gt=timezone.now() - timedelta(hours=24),
            state__in=[State.CLEAN, State.WARN, State.PRIVATE],
        ).exclude(pk=scan.file_id).first()
        if cached:
            return cached.state, cached.findings
    return inspect_path(path, kind, rules, check_virus=check_virus)
