from datetime import timedelta
from hashlib import sha256
from io import BytesIO
from ipaddress import ip_address
import logging
import re
from secrets import token_urlsafe
import unicodedata

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Sum
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.crypto import salted_hmac
from PIL import Image

from .models import AuditEvent, ShareLink, StoredFile, ThrottleBucket


logger = logging.getLogger(__name__)
TOKEN_FORMAT = re.compile(r"[A-Za-z0-9_-]{43}")


def audit(action, *, actor=None, owner=None, file=None, share=None, allowed=True):
    if share is not None:
        file = share.file
    if file is not None:
        owner = file.owner
    AuditEvent.objects.create(
        action=action, actor=actor, owner=owner, share=share,
        target=file.name if file else "", allowed=allowed,
    )


def client_address(request):
    address = request.META.get("REMOTE_ADDR", "")
    if settings.TRUST_PROXY and address in {"127.0.0.1", "::1"}:
        try:
            return str(ip_address(request.META.get("HTTP_X_REAL_IP", "")))
        except ValueError:
            pass
    return address


def allow_auth_attempt(request, *, signup=False):
    address = client_address(request)
    username = request.POST.get("username", "")[:150].casefold().strip()
    limits = [(f"register:{address}", 10)] if signup else [
        (f"login:{address}", 40), (f"login:{address}:{username}", 8),
    ]
    return allow_requests(limits)


def allow_requests(limits):
    now = timezone.now()
    with transaction.atomic():
        ThrottleBucket.objects.filter(expires_at__lte=now).delete()
        buckets = []
        for scope, limit in limits:
            key = salted_hmac("drive.auth.throttle", scope, algorithm="sha256").hexdigest()
            bucket, _ = ThrottleBucket.objects.get_or_create(
                key=key, defaults={"expires_at": now + timedelta(minutes=10)},
            )
            if bucket.attempts >= limit:
                return False
            buckets.append(bucket)
        for bucket in buckets:
            bucket.attempts += 1
            bucket.save(update_fields=["attempts"])
    return True


def display_name(value):
    value = value.replace("/", "_").replace("\\", "_")
    value = "".join(character for character in value if not unicodedata.category(character).startswith("C"))
    value = value.strip(" .")
    if len(value) > 180:
        stem, dot, suffix = value.rpartition(".")
        if dot and len(suffix) <= 15:
            value = f"{stem[:179 - len(suffix)]}.{suffix}"
        else:
            value = value[:180]
    return value or "未命名文件"


def owned_files(user, *, trashed=False):
    return StoredFile.objects.filter(owner=user, trashed_at__isnull=not trashed)


def bytes_used(user):
    return StoredFile.objects.filter(owner=user).aggregate(total=Sum("size", default=0))["total"]


def storage_path(file):
    return settings.PRIVATE_ROOT / file.storage_key.hex


def save_upload(upload, owner):
    if upload.size > settings.MAX_FILE_BYTES:
        raise ValueError("文件超过单文件大小限制。")
    file = StoredFile(owner=owner, name=display_name(upload.name), size=upload.size)
    settings.PRIVATE_ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = storage_path(file)
    created = False
    try:
        with transaction.atomic():
            get_user_model().objects.select_for_update().get(pk=owner.pk)
            if bytes_used(owner) + upload.size > settings.USER_QUOTA_BYTES:
                raise ValueError("空间不足。可在回收站永久删除文件释放空间。")
            with path.open("xb") as output:
                created = True
                for chunk in upload.chunks():
                    output.write(chunk)
            file.save(force_insert=True)
            audit(AuditEvent.Action.UPLOAD, actor=owner, file=file)
    except Exception:
        if created:
            remove_blob(path)
        raise
    return file


def remove_blob(path):
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.exception("清理私有存储对象失败，存储键 %s", path.name)


@transaction.atomic
def change_file(user, file_id, action, *, name=""):
    in_trash = action in {AuditEvent.Action.RESTORE, AuditEvent.Action.PURGE}
    file = get_object_or_404(owned_files(user, trashed=in_trash).select_for_update(), pk=file_id)
    if action == AuditEvent.Action.RENAME:
        file.name = display_name(name)
        file.save(update_fields=["name"])
    elif action == AuditEvent.Action.TRASH:
        file.trashed_at = timezone.now()
        file.save(update_fields=["trashed_at"])
        file.shares.filter(revoked_at__isnull=True).update(revoked_at=file.trashed_at)
    elif action == AuditEvent.Action.RESTORE:
        if not storage_path(file).is_file():
            raise ValueError("文件内容缺失，无法恢复。")
        file.trashed_at = None
        file.save(update_fields=["trashed_at"])
    audit(action, actor=user, file=file)
    if action == AuditEvent.Action.PURGE:
        path = storage_path(file)
        file.delete()
        transaction.on_commit(lambda: remove_blob(path))
    return file


def digest(token):
    return sha256(token.encode("ascii")).hexdigest()


@transaction.atomic
def create_share(user, file_id, *, request_id, hours, recipient=None):
    file = get_object_or_404(owned_files(user).select_for_update(), pk=file_id)
    if ShareLink.objects.filter(pk=request_id).exists():
        return None, None
    token = token_urlsafe(32)
    share = ShareLink.objects.create(
        id=request_id, file=file, recipient=recipient, token_digest=digest(token),
        expires_at=timezone.now() + timedelta(hours=hours),
    )
    audit(AuditEvent.Action.SHARE_CREATE, actor=user, share=share)
    return share, token


@transaction.atomic
def revoke_share(user, share_id):
    share = get_object_or_404(
        ShareLink.objects.select_related("file").select_for_update(), pk=share_id, file__owner=user,
    )
    if share.revoked_at is None:
        share.revoked_at = timezone.now()
        share.save(update_fields=["revoked_at"])
        audit(AuditEvent.Action.SHARE_REVOKE, actor=user, share=share)


def share_access(token, user):
    if not TOKEN_FORMAT.fullmatch(token):
        return None, False
    share = ShareLink.objects.select_related("file__owner", "recipient").filter(token_digest=digest(token)).first()
    if share is None or share.status != "active":
        return share, False
    allowed = share.recipient_id is None or (user.is_authenticated and user.pk == share.recipient_id)
    return share, allowed


def download(file, user, *, share=None):
    try:
        source = storage_path(file).open("rb")
    except FileNotFoundError as error:
        raise Http404 from error
    try:
        action = AuditEvent.Action.SHARE_DOWNLOAD if share else AuditEvent.Action.DOWNLOAD
        audit(action, actor=user if user.is_authenticated else None, file=file, share=share)
        return FileResponse(source, as_attachment=True, filename=file.name, content_type="application/octet-stream")
    except Exception:
        source.close()
        raise


def text_preview(file):
    try:
        with storage_path(file).open("rb") as source:
            raw = source.read(256 * 1024 + 1)
        if len(raw) <= 256 * 1024 and b"\0" not in raw:
            return raw.decode("utf-8-sig")
    except (OSError, UnicodeDecodeError):
        pass
    return None


def image_preview(file):
    if file.preview_kind != "image":
        raise Http404
    buffer = BytesIO()
    try:
        with storage_path(file).open("rb") as binary, Image.open(binary, formats=("PNG", "JPEG")) as source:
            if max(source.size) > 8000 or source.width * source.height > 12_000_000:
                raise Http404
            source.thumbnail((1200, 1200))
            preview = source.convert("RGBA" if "A" in source.getbands() or "transparency" in source.info else "RGB")
            preview.info.clear()
            preview.save(buffer, format="PNG")
    except (OSError, Image.DecompressionBombError, ValueError) as error:
        raise Http404 from error
    return HttpResponse(buffer.getvalue(), content_type="image/png")
