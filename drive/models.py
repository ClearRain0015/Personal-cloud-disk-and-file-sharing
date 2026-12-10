from uuid import uuid4

from django.conf import settings
from django.db import models
from django.utils import timezone


class StoredFile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    storage_key = models.UUIDField(default=uuid4, unique=True, editable=False)
    name = models.CharField(max_length=180)
    size = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    trashed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["owner", "trashed_at", "-created_at"])]

    @property
    def extension(self):
        return self.name.rpartition(".")[2].lower() if "." in self.name else ""

    @property
    def preview_kind(self):
        if self.extension in {"txt", "md", "csv", "log"} and self.size <= 256 * 1024:
            return "text"
        if self.extension in {"png", "jpg", "jpeg"} and self.size <= 5 * 1024 * 1024:
            return "image"
        return ""


class ShareLink(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    file = models.ForeignKey(StoredFile, on_delete=models.CASCADE, related_name="shares")
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    token_digest = models.CharField(max_length=64, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)

    @property
    def status(self):
        if self.revoked_at or self.file.trashed_at:
            return "revoked"
        if self.expires_at <= timezone.now():
            return "expired"
        return "active"


class AuditEvent(models.Model):
    class Action(models.TextChoices):
        SIGN_IN = "sign_in", "登录"
        SIGN_OUT = "sign_out", "登出"
        UPLOAD = "upload", "上传文件"
        RENAME = "rename", "重命名"
        DOWNLOAD = "download", "下载文件"
        TRASH = "trash", "移入回收站"
        RESTORE = "restore", "恢复文件"
        PURGE = "purge", "永久删除"
        SHARE_CREATE = "share_create", "创建分享"
        SHARE_REVOKE = "share_revoke", "撤销分享"
        SHARE_DOWNLOAD = "share_download", "分享下载"

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="drive_actions")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="drive_events")
    share = models.ForeignKey(ShareLink, null=True, on_delete=models.SET_NULL, related_name="events")
    target = models.CharField(max_length=180, blank=True)
    action = models.CharField(max_length=24, choices=Action.choices)
    allowed = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["owner", "-created_at"])]


class ThrottleBucket(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    attempts = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)
