import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, ValidationError


def storage_root():
    root = Path(settings.PRIVATE_STORAGE_ROOT).resolve()
    for directory in [settings.STATIC_ROOT, *settings.STATICFILES_DIRS]:
        public = Path(directory).resolve()
        if root.is_relative_to(public) or public.is_relative_to(root):
            raise ImproperlyConfigured("Private storage and static files must use separate directories.")
    return root


def private_path(*parts):
    path = storage_root().joinpath(*parts)
    if path.resolve() != path:
        raise ImproperlyConfigured("Private storage must not contain symbolic links.")
    return path


def object_path(key):
    name = UUID(str(key)).hex
    return private_path("objects", name[:2], name)


@contextmanager
def stage_upload(upload):
    directory = private_path("staging")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as target:
        path = Path(target.name)
        try:
            size = 0
            for chunk in upload.chunks():
                size += len(chunk)
                if size > settings.UPLOAD_MAX_BYTES:
                    raise ValidationError("文件超过单次上传大小限制。")
                target.write(chunk)
            target.close()
            yield path, size
        finally:
            target.close()
            path.unlink(missing_ok=True)


def publish(staged, key):
    final = object_path(key)
    final.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Both directories are under the same private storage root.
    os.replace(staged, final)
    return final


def open_revision(handle):
    """Identity and change markers for a write-once private object."""
    info = os.fstat(handle.fileno())
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def same_revision(key, handle, expected):
    try:
        current = object_path(key).stat()
    except FileNotFoundError:
        return False
    return (os.path.samestat(current, os.fstat(handle.fileno()))
            and open_revision(handle) == expected)
