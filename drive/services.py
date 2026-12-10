import hashlib
import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import FileResponse

from audit.middleware import ResourceUnavailable
from audit.models import Event
from audit.services import record

from . import storage
from .models import DriveSpace, FileStatus, Folder, StoredFile
from .validators import expected_type, file_name, validate_content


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


def owned_folder(owner, folder_id):
    folder = Folder.objects.filter(id=folder_id, owner=owner).first()
    if folder is None:
        raise ResourceUnavailable("找不到该文件夹。")
    return folder


def owned_file(owner, file_id, *, lock=False):
    files = StoredFile.objects.select_for_update() if lock else StoredFile.objects
    stored = files.filter(id=file_id, owner=owner, status=FileStatus.READY).first()
    if stored is None:
        raise ResourceUnavailable("找不到该文件。")
    return stored


@transaction.atomic
def create_folder(request, folder_id, value):
    owner = request.user
    name, key = file_name(value)
    DriveSpace.objects.select_for_update().get(owner=owner)
    parent = owned_folder(owner, folder_id)
    if parent.children.filter(name_key=key).exists():
        raise ValidationError("此处已有同名文件夹。")
    folder = Folder.objects.create(owner=owner, parent=parent, name=name, name_key=key)
    record(request, Event.FOLDER_CREATE, object_type="folder", object_id=folder.pk)
    return folder


@transaction.atomic
def delete_folder(request, folder_id):
    owner = request.user
    space = DriveSpace.objects.select_for_update().get(owner=owner)
    folder = owned_folder(owner, folder_id)
    if folder.pk == space.root_folder_id or folder.children.exists() or folder.files.exists():
        raise ValidationError("请选择一个空的子文件夹。")
    parent_id = folder.parent_id
    record(request, Event.FOLDER_DELETE, object_type="folder", object_id=folder.pk)
    folder.delete()
    return parent_id


def upload_file(request, folder_id, upload):
    owner = request.user
    owned_folder(owner, folder_id)
    name, key = file_name(upload.name)
    kind = expected_type(name)

    with storage.stage_upload(upload) as (staged_path, size):
        validate_content(staged_path, kind, size)
        published = None
        ready_to_commit = False
        try:
            with transaction.atomic(durable=True):
                space = DriveSpace.objects.select_for_update().get(owner=owner)
                folder = owned_folder(owner, folder_id)
                if space.used_bytes + size > space.quota_bytes:
                    raise ValidationError("网盘可用空间不足。")
                if folder.files.filter(name_key=key).exists():
                    raise ValidationError("此处已有同名文件。")
                stored = StoredFile(
                    owner=owner, folder=folder, display_name=name, name_key=key,
                    detected_type=kind, size_bytes=size,
                )
                published = storage.publish(staged_path, stored.storage_key)
                stored.save(force_insert=True)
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
    DriveSpace.objects.select_for_update().get(owner=owner)
    stored = owned_file(owner, file_id, lock=True)
    if expected_type(name) != stored.detected_type:
        raise ValidationError("请保留与文件格式对应的扩展名。")
    if StoredFile.objects.filter(folder_id=stored.folder_id, name_key=key).exclude(pk=file_id).exists():
        raise ValidationError("此处已有同名文件。")
    stored.display_name = name
    stored.name_key = key
    stored.save(update_fields=["display_name", "name_key", "updated_at"])
    record(request, Event.FILE_RENAME, object_type="file", object_id=file_id)
    return stored


@transaction.atomic
def move_file(request, file_id, folder_id):
    owner = request.user
    DriveSpace.objects.select_for_update().get(owner=owner)
    stored = owned_file(owner, file_id, lock=True)
    folder = owned_folder(owner, folder_id)
    if folder.files.filter(name_key=stored.name_key).exclude(pk=file_id).exists():
        raise ValidationError("目标文件夹已有同名文件。")
    stored.folder = folder
    stored.save(update_fields=["folder", "updated_at"])
    record(request, Event.FILE_MOVE, object_type="file", object_id=file_id)
    return stored


def delete_file(request, file_id):
    owner = request.user
    with transaction.atomic(durable=True):
        DriveSpace.objects.select_for_update().get(owner=owner)
        stored = owned_file(owner, file_id, lock=True)
        previous_folder = stored.folder_id
        stored.status = FileStatus.PENDING_DELETE
        stored.folder = None
        stored.name_key = None
        stored.save(update_fields=["status", "folder", "name_key", "updated_at"])
        record(request, Event.FILE_DELETE, object_type="file", object_id=file_id)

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
    response = FileResponse(
        handle, as_attachment=True, filename=stored.display_name, content_type=stored.detected_type,
    )
    response.headers["Cache-Control"] = "private, no-store"
    return response


def download_file(request, file_id):
    handle = None
    try:
        with transaction.atomic(durable=True):
            stored = owned_file(request.user, file_id, lock=True)
            handle = open_file(stored)
            record(request, Event.FILE_DOWNLOAD, object_type="file", object_id=file_id)
        return attachment(stored, handle)
    except Exception:
        if handle is not None:
            handle.close()
        raise
