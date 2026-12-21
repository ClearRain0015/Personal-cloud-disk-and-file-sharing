import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q


class Folder(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    parent = models.ForeignKey("self", null=True, on_delete=models.PROTECT, related_name="children")
    name = models.CharField(max_length=255)
    name_key = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["parent", "name_key"], name="unique_folder_name_in_parent"),
        ]
        indexes = [models.Index(fields=["owner", "parent"], name="drive_folder_owner_idx")]

    def __str__(self):
        return self.name


class DriveSpace(models.Model):
    owner = models.OneToOneField(settings.AUTH_USER_MODEL, primary_key=True, on_delete=models.PROTECT)
    root_folder = models.OneToOneField(Folder, on_delete=models.PROTECT)
    quota_bytes = models.PositiveBigIntegerField()
    used_bytes = models.PositiveBigIntegerField(default=0)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(used_bytes__lte=F("quota_bytes")),
                                   name="drive_usage_within_quota"),
        ]


class FileStatus(models.TextChoices):
    READY = "ready", "可用"
    TRASHED = "trashed", "回收站"
    PENDING_DELETE = "pending", "待清理"
    DELETED = "deleted", "已删除"


class StoredFile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    folder = models.ForeignKey(Folder, null=True, on_delete=models.PROTECT, related_name="files")
    trashed_from = models.ForeignKey(Folder, null=True, on_delete=models.SET_NULL, related_name="+")
    trashed_at = models.DateTimeField(null=True)
    share_version = models.PositiveBigIntegerField(default=0)
    display_name = models.CharField(max_length=255)
    name_key = models.CharField(max_length=64, null=True)
    storage_key = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    detected_type = models.CharField(max_length=100)
    size_bytes = models.PositiveBigIntegerField()
    status = models.CharField(max_length=8, choices=FileStatus.choices, default=FileStatus.READY)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["folder", "name_key"], name="unique_file_name_in_folder"),
            models.CheckConstraint(
                condition=(
                    Q(status=FileStatus.READY, folder__isnull=False, name_key__isnull=False,
                      trashed_at__isnull=True, trashed_from__isnull=True)
                    | Q(status=FileStatus.TRASHED, folder__isnull=True, name_key__isnull=True,
                        trashed_at__isnull=False)
                    | Q(status__in=[FileStatus.PENDING_DELETE, FileStatus.DELETED],
                        folder__isnull=True, name_key__isnull=True, trashed_at__isnull=True,
                        trashed_from__isnull=True)
                ),
                name="drive_file_fields_match_status",
            ),
        ]
        indexes = [
            models.Index(fields=["owner", "status", "created_at"], name="drive_file_owner_status_idx"),
            models.Index(fields=["owner", "status", "trashed_at"], name="drive_file_trashed_idx"),
        ]
