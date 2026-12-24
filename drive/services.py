import hashlib
import logging
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import FileResponse
from django.utils import timezone

from core.exceptions import FolderUnavailable, ResourceUnavailable
from audit.models import Event
from audit.services import record
from content_safety import policy, services as safety

from . import storage
from .models import DriveSpace, FileStatus, Folder, StoredFile
from .upload_handlers import uploaded_name
from .validators import expected_type, file_name, name_key, validate_content


logger = logging.getLogger(__name__)


def ensure_space(owner):
    space = DriveSpace.objects.filter(owner=owner).select_related("root_folder").first()
    if space:
        return space

    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=owner.pk)
        space = DriveSpace.objects.filter(owner=owner).select_related("root_folder").first()
        if space:
            return space
        root = Folder.objects.create(
            owner=owner, name="我的文件", name_key=hashlib.sha256(b"root").hexdigest(),
        )
        return DriveSpace.objects.create(
            owner=owner, root_folder=root, quota_bytes=settings.DRIVE_QUOTA_BYTES,
        )


def _lock_space(owner):
    space = DriveSpace.objects.select_for_update().filter(owner=owner).first()
    if space is None:
        raise ResourceUnavailable("找不到该网盘。")
    return space


@transaction.atomic
def increase_quota(owner, additional_bytes):
    """Grant capacity within the caller's transaction, including for a new account."""
    if type(additional_bytes) is not int or additional_bytes <= 0:
        raise ValueError("additional_bytes must be a positive integer")
    ensure_space(owner)
    space = _lock_space(owner)
    space.quota_bytes += additional_bytes
    space.save(update_fields=["quota_bytes"])
    return space


def owned_folder(owner, folder_id):
    folder = Folder.objects.filter(id=folder_id, owner=owner).first()
    if folder is None:
        raise FolderUnavailable()
    return folder


def owned_file(owner, file_id, *, lock=False, status=FileStatus.READY):
    files = StoredFile.objects.select_for_update() if lock else StoredFile.objects
    stored = files.filter(id=file_id, owner=owner, status=status).first()
    if stored is None:
        raise ResourceUnavailable("找不到该文件。")
    return stored


def _check_name_available(folder_id, key, *, exclude_file=None):
    """Call under the owner's DriveSpace lock, shared by every namespace writer."""
    if Folder.objects.filter(parent_id=folder_id, name_key=key).exists():
        raise ValidationError("此处已有同名文件夹。")
    files = StoredFile.objects.filter(folder_id=folder_id, name_key=key)
    if files.exclude(pk=exclude_file).exists():
        raise ValidationError("此处已有同名文件。")


@transaction.atomic
def create_folder(request, folder_id, value):
    owner = request.user
    name, key = file_name(value)
    _lock_space(owner)
    policy.current().check_name(name)
    parent = owned_folder(owner, folder_id)
    _check_name_available(parent.pk, key)
    folder = Folder.objects.create(owner=owner, parent=parent, name=name, name_key=key)
    record(request, Event.FOLDER_CREATE, object_type="folder", object_id=folder.pk)
    return folder


@transaction.atomic
def delete_folder(request, folder_id):
    owner = request.user
    space = _lock_space(owner)
    folder = owned_folder(owner, folder_id)
    if folder.pk == space.root_folder_id or folder.children.exists() or folder.files.exists():
        raise ValidationError("请选择一个空的子文件夹。")
    parent_id = folder.parent_id
    record(request, Event.FOLDER_DELETE, object_type="folder", object_id=folder.pk)
    folder.delete()
    return parent_id


def upload_file(request, folder_id, upload, *, confirmed=False):
    owner = request.user
    owned_folder(owner, folder_id)
    name, key = file_name(uploaded_name(upload))
    kind = expected_type(name)

    with storage.stage_upload(upload) as (staged_path, size):
        validate_content(staged_path, kind, size)
        scan = safety.prepare(staged_path, kind, size, name, confirmed)
        published = None
        ready_to_commit = False
        try:
            with transaction.atomic(durable=True):
                space = _lock_space(owner)
                folder = owned_folder(owner, folder_id)
                if space.used_bytes + size > space.quota_bytes:
                    raise ValidationError("网盘可用空间不足。")
                _check_name_available(folder.pk, key)
                stored = StoredFile(
                    owner=owner, folder=folder, display_name=name, name_key=key,
                    detected_type=kind, size_bytes=size,
                )
                published = storage.publish(staged_path, stored.storage_key)
                stored.save(force_insert=True)
                scan.file = stored
                scan.save(force_insert=True)
                if scan.state == safety.State.BLOCK:
                    record(request, Event.CONTENT_SCAN, object_type=scan.state, object_id=stored.pk)
                space.used_bytes += size
                space.save(update_fields=["used_bytes"])
                record(request, Event.FILE_UPLOAD, object_type="file", object_id=stored.pk)
                ready_to_commit = True
        finally:
            if published is not None and not ready_to_commit:
                try:
                    published.unlink(missing_ok=True)
                except OSError:
                    logger.warning("Upload rollback left a private object for maintenance.")
    return stored


@transaction.atomic
def rename_file(request, file_id, value):
    owner = request.user
    name, key = file_name(value)
    _lock_space(owner)
    policy.current().check_name(name)
    stored = owned_file(owner, file_id, lock=True)
    if expected_type(name) != stored.detected_type:
        raise ValidationError("请保留与文件格式对应的扩展名。")
    _check_name_available(stored.folder_id, key, exclude_file=file_id)
    stored.display_name = name
    stored.name_key = key
    stored.save(update_fields=["display_name", "name_key", "updated_at"])
    record(request, Event.FILE_RENAME, object_type="file", object_id=file_id)
    return stored


@transaction.atomic
def move_file(request, file_id, folder_id):
    owner = request.user
    _lock_space(owner)
    stored = owned_file(owner, file_id, lock=True)
    folder = owned_folder(owner, folder_id)
    _check_name_available(folder.pk, stored.name_key, exclude_file=file_id)
    stored.folder = folder
    stored.save(update_fields=["folder", "updated_at"])
    record(request, Event.FILE_MOVE, object_type="file", object_id=file_id)
    return stored


@transaction.atomic
def trash_file(request, file_id):
    owner = request.user
    _lock_space(owner)
    stored = owned_file(owner, file_id, lock=True)
    previous_folder = stored.folder_id
    stored.status = FileStatus.TRASHED
    stored.trashed_from_id = previous_folder
    stored.trashed_at = timezone.now()
    stored.folder = None
    stored.name_key = None
    stored.share_version += 1
    stored.save(update_fields=[
        "status", "trashed_from", "trashed_at", "folder", "name_key", "share_version", "updated_at",
    ])
    record(request, Event.FILE_TRASH, object_type="file", object_id=file_id)
    return previous_folder


@transaction.atomic
def restore_file(request, file_id):
    owner = request.user
    space = _lock_space(owner)
    stored = owned_file(owner, file_id, lock=True, status=FileStatus.TRASHED)
    folder_id = stored.trashed_from_id or space.root_folder_id
    folder = owned_folder(owner, folder_id)
    policy.current().check_name(stored.display_name)
    if safety.state_for(stored) == safety.State.BLOCK:
        raise ValidationError("文件已被隔离，请先申请复核。")
    # Restore previously accepted display names, even if they are now reserved.
    key = name_key(stored.display_name)
    _check_name_available(folder.pk, key)
    if not storage.object_path(stored.storage_key).is_file():
        raise ValidationError("文件暂不可用。")

    stored.status = FileStatus.READY
    stored.folder = folder
    stored.name_key = key
    stored.trashed_from = None
    stored.trashed_at = None
    stored.save(update_fields=["status", "folder", "name_key", "trashed_from", "trashed_at", "updated_at"])
    record(request, Event.FILE_RESTORE, object_type="file", object_id=file_id)
    return folder_id


def delete_file(request, file_id, *, from_trash=False):
    owner = request.user
    status = FileStatus.TRASHED if from_trash else FileStatus.READY
    event = Event.FILE_PURGE if from_trash else Event.FILE_DELETE
    with transaction.atomic(durable=True):
        _lock_space(owner)
        stored = owned_file(owner, file_id, lock=True, status=status)
        previous_folder = stored.folder_id
        stored.status = FileStatus.PENDING_DELETE
        stored.folder = None
        stored.name_key = None
        stored.trashed_from = None
        stored.trashed_at = None
        stored.save(update_fields=["status", "folder", "name_key", "trashed_from", "trashed_at", "updated_at"])
        record(request, event, object_type="file", object_id=file_id)

    try:
        finish_delete(owner.pk, file_id)
    except OSError:
        logger.warning("Private file cleanup will be retried by maintenance.")
    return previous_folder


@transaction.atomic
def finish_delete(owner_id, file_id):
    space = DriveSpace.objects.select_for_update().get(owner_id=owner_id)
    stored = StoredFile.objects.select_for_update().filter(
        pk=file_id, owner_id=owner_id, status=FileStatus.PENDING_DELETE,
    ).first()
    if stored is None:
        return False

    storage.object_path(stored.storage_key).unlink(missing_ok=True)
    space.used_bytes -= stored.size_bytes
    space.save(update_fields=["used_bytes"])
    stored.status = FileStatus.DELETED
    stored.save(update_fields=["status", "updated_at"])
    return True


def open_file(stored):
    try:
        return storage.object_path(stored.storage_key).open("rb")
    except FileNotFoundError as exc:
        raise ResourceUnavailable("文件暂不可用。") from exc


def attachment(stored, handle):
    response = FileResponse(handle, content_type=stored.detected_type)
    # Use the UTF-8 parameter even for ASCII. A plain filename= parameter
    # can make browsers reinterpret literal percent escapes in the name.
    response.headers["Content-Disposition"] = "attachment; filename*=UTF-8''" + quote(stored.display_name, safe="")
    response.headers["Cache-Control"] = "private, no-store"
    return response


def download_file(request, file_id):
    handle = None
    try:
        with transaction.atomic(durable=True):
            stored = owned_file(request.user, file_id, lock=True)
            try:
                state = safety.require_access(stored)
            except ValidationError as exc:
                raise ResourceUnavailable(exc.messages[0]) from exc
            safety.verify_download(request, stored, state)
            handle = open_file(stored)
            record(request, Event.FILE_DOWNLOAD, object_type="file", object_id=file_id)
        return attachment(stored, handle)
    except Exception:
        if handle is not None:
            handle.close()
        raise
