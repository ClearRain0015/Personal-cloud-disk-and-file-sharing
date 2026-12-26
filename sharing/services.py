import hashlib
import re
import secrets
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from core.exceptions import ResourceUnavailable
from audit.models import Event, Result
from audit.services import client_ip, record
from content_safety import services as safety
from content_safety.inspection import stream_fingerprint
from drive import services as drive, storage
from drive.models import StoredFile
from drive.validators import PREVIEW_TYPES

from .models import Delivery, ShareAccessLog, ShareAction, ShareLink, SharePermission


SESSION_KEY = "share_access"
SESSION_LIFETIME = timedelta(minutes=30)
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")


class ShareDenied(Exception):
    def __init__(self, message="链接已失效，请向分享者索取新链接。", *, link=None, status=404):
        super().__init__(message)
        self.link = link
        self.status = status


class ShareLoginRequired(Exception):
    def __init__(self, share_id):
        self.share_id = share_id


def token_digest(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()


@transaction.atomic
def create_link(request, file_id, *, permission, expires_hours, password, max_downloads,
                recipient=None, require_receipt=False, request_id=None):
    stored = drive.owned_file(request.user, file_id, lock=True)
    if request_id is not None:
        existing = ShareLink.objects.filter(file=stored, request_id=request_id).first()
        if existing:
            return existing, None
    if recipient is not None and (recipient.pk == request.user.pk or not recipient.is_active):
        raise ValidationError("请填写可用的其他账号。")
    if permission == SharePermission.VIEW and stored.detected_type not in PREVIEW_TYPES:
        raise ValidationError("此文件格式暂不支持仅查看。")
    safety.require_access(stored, sharing=True, recipient_id=recipient.pk if recipient else None)
    if require_receipt:
        if recipient is None or permission != SharePermission.DOWNLOAD:
            raise ValidationError("交付单需要指定接收账号并允许下载。")
        if not stored.safety.sha256:
            raise ValidationError("文件缺少摘要，请先复检。")
    token = secrets.token_urlsafe(32)
    share = ShareLink.objects.create(
        file=stored, request_id=request_id, permission=permission,
        expires_at=timezone.now() + timedelta(hours=expires_hours),
        password_hash=make_password(password) if password else "", max_downloads=max_downloads,
        token_hash=token_digest(token), recipient=recipient, file_share_version=stored.share_version,
    )
    if require_receipt:
        Delivery.objects.create(share=share, sent_name=stored.display_name, sha256=stored.safety.sha256)
    record(request, Event.SHARE_CREATE, object_type="share", object_id=share.pk)
    return share, token


def locked_link(share_id):
    file_id = ShareLink.objects.filter(pk=share_id).values_list("file_id", flat=True).first()
    if file_id is None:
        return None
    stored = StoredFile.objects.select_for_update().get(pk=file_id)
    share = ShareLink.objects.select_for_update().get(pk=share_id)
    # All delivery changes take the file and share locks first.
    share.delivery = Delivery.objects.select_for_update().filter(share_id=share_id).first()
    share.file = stored
    return share


@transaction.atomic
def revoke_link(request, share_id, *, operator=False):
    if operator and not (request.user.is_staff and request.user.has_perm("sharing.change_sharelink")):
        raise ResourceUnavailable("无权执行此操作。")
    share = locked_link(share_id)
    if share is None or (not operator and share.file.owner_id != request.user.pk):
        raise ResourceUnavailable("找不到该分享。")
    if share.revoked_at is None:
        share.revoked_at = timezone.now()
        share.save(update_fields=["revoked_at"])
        record(request, Event.SHARE_REVOKE, object_type="share", object_id=share.pk,
               reason="运维撤销" if operator else "")
        return True
    return False


def _remember(request, share, *, granted):
    now = timezone.now()
    entries = {
        key: value for key, value in request.session.get(SESSION_KEY, {}).items()
        if value["expires"] > now.timestamp()
    }
    key = str(share.pk)
    entries.pop(key, None)
    entries[key] = {
        "expires": min(share.expires_at, now + SESSION_LIFETIME).timestamp(),
        "granted": granted,
    }
    request.session[SESSION_KEY] = dict(list(entries.items())[-20:])


def _validate_link(link):
    if link is None or not link.active_at(timezone.now()):
        raise ShareDenied(link=link)
    try:
        state = safety.require_access(link.file, sharing=True, recipient_id=link.recipient_id)
    except ValidationError as exc:
        raise ShareDenied(link=link) from exc
    delivery = getattr(link, "delivery", None)
    if delivery and delivery.sha256 != link.file.safety.sha256:
        raise ShareDenied(link=link)
    return state


def enter(request, token):
    if not TOKEN_PATTERN.fullmatch(token):
        raise ShareDenied()
    link = ShareLink.objects.select_related("file__safety", "delivery").filter(
        token_hash=token_digest(token),
    ).first()
    _validate_link(link)
    if request.user.is_authenticated:
        _require_recipient(request, link)
    _remember(request, link, granted=not link.password_hash)
    log_access(request, link, ShareAction.OPEN)
    return link


def _require_recipient(request, link):
    if link.recipient_id is None:
        return
    if not request.user.is_authenticated:
        raise ShareLoginRequired(link.pk)
    if request.user.pk != link.recipient_id:
        raise ShareDenied("该链接仅对指定账号开放。", link=link, status=403)


def session_link(request, share_id, *, require_grant, lock=False):
    entry = request.session.get(SESSION_KEY, {}).get(str(share_id))
    if entry is None:
        raise ShareDenied()
    link = (locked_link(share_id) if lock else
            ShareLink.objects.filter(pk=share_id).select_related("file__safety", "delivery").first())
    state = _validate_link(link)
    if entry["expires"] <= timezone.now().timestamp():
        raise ShareDenied("请重新打开分享链接。", link=link)
    _require_recipient(request, link)
    if require_grant and not entry["granted"]:
        raise ShareDenied("请输入提取密码。", link=link, status=403)
    return link, entry["granted"], state


def unlock(request, link, password):
    if not check_password(password, link.password_hash):
        return False
    _validate_link(link)
    _remember(request, link, granted=True)
    log_access(request, link, ShareAction.UNLOCK)
    return True


@transaction.atomic
def log_access(request, link, action, result=Result.SUCCESS):
    user = request.user if request.user.is_authenticated else None
    entry = ShareAccessLog.objects.create(
        share=link, user=user, action=action, result=result, ip=client_ip(request),
    )
    event = Event.SHARE_RECEIVE if action == ShareAction.RECEIVE else Event.SHARE_ACCESS
    record(request, event, result, object_type="share", object_id=link.pk)
    return entry


@transaction.atomic
def receive(request, share_id):
    link, _, _ = session_link(request, share_id, require_grant=True, lock=True)
    delivery = getattr(link, "delivery", None)
    if not delivery or not link.recipient_id or link.permission != SharePermission.DOWNLOAD:
        raise ShareDenied(link=link)
    if not delivery.released_at:
        raise ShareDenied("请先下载原件，核对文件后再签收。", link=link, status=409)
    if delivery.received_at is None:
        entry = log_access(request, link, ShareAction.RECEIVE)
        delivery.received_at = entry.created_at
        delivery.save(update_fields=["received_at"])


def _authorize_read(request, share_id, action, *, lock):
    link, _, state = session_link(request, share_id, require_grant=True, lock=lock)
    if action == ShareAction.DOWNLOAD:
        if link.permission != SharePermission.DOWNLOAD:
            raise ShareDenied("此链接仅允许预览。", link=link, status=403)
        if link.max_downloads is not None and link.download_count >= link.max_downloads:
            raise ShareDenied("此链接的下载次数已用完。", link=link, status=403)
        safety.verify_download(request, link.file, state, link.pk)
    elif action != ShareAction.PREVIEW or link.file.detected_type not in PREVIEW_TYPES:
        raise ShareDenied("此文件格式暂不支持预览。", link=link, status=403)
    return link


def _open_original(link):
    try:
        return drive.open_file(link.file)
    except ResourceUnavailable as exc:
        raise ShareDenied("文件暂不可用。", link=link) from exc


def _record_release(request, link, action):
    if action == ShareAction.DOWNLOAD:
        link.download_count += 1
        link.save(update_fields=["download_count"])
    entry = log_access(request, link, action)
    delivery = getattr(link, "delivery", None)
    if action == ShareAction.DOWNLOAD and delivery and not delivery.released_at:
        delivery.released_at = entry.created_at
        delivery.save(update_fields=["released_at"])


def open_shared_file(request, share_id, action):
    if str(share_id) not in request.session.get(SESSION_KEY, {}):
        raise ShareDenied()
    handle = None
    try:
        # Only deliveries need a full read. Pin the same open object through release.
        if Delivery.objects.filter(share_id=share_id).exists():
            before = _authorize_read(request, share_id, action, lock=False)
            if not getattr(before, "delivery", None):
                raise ShareDenied(link=before)
            handle = _open_original(before)
            revision = storage.open_revision(handle)
            digest = stream_fingerprint(handle)
            handle.seek(0)
            if digest != before.delivery.sha256:
                raise ShareDenied("原件与交付单不符，请联系发送者。", link=before)

        with transaction.atomic(durable=True):
            link = _authorize_read(request, share_id, action, lock=True)
            delivery = getattr(link, "delivery", None)
            if handle is not None:
                if (not delivery or delivery.sha256 != digest or link.file_id != before.file_id
                        or link.file.storage_key != before.file.storage_key
                        or not storage.same_revision(link.file.storage_key, handle, revision)):
                    raise ShareDenied("原件已变更，请联系发送者。", link=link)
            elif delivery:
                raise ShareDenied(link=link)
            else:
                handle = _open_original(link)
            _record_release(request, link, action)
        return link.file, handle
    except Exception:
        if handle is not None:
            handle.close()
        raise
