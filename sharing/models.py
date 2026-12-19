import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from audit.models import Result
from drive.models import FileStatus


class SharePermission(models.TextChoices):
    VIEW = "view", "仅查看"
    DOWNLOAD = "download", "允许下载"


class ShareAction(models.TextChoices):
    RECEIVE = "receive", "确认收到"
    OPEN = "open", "打开链接"
    UNLOCK = "unlock", "验证提取密码"
    PREVIEW = "preview", "预览"
    DOWNLOAD = "download", "下载"


class ShareLink(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    file = models.ForeignKey("drive.StoredFile", on_delete=models.PROTECT, related_name="shares")
    file_share_version = models.PositiveBigIntegerField(default=0)
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="received_share_links",
    )
    token_hash = models.CharField(max_length=64, unique=True)
    request_id = models.UUIDField(null=True, editable=False)
    password_hash = models.CharField(max_length=128, blank=True)
    permission = models.CharField(max_length=8, choices=SharePermission.choices)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True)
    max_downloads = models.PositiveIntegerField(null=True)
    download_count = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["file", "created_at"], name="share_file_created_idx")]
        constraints = [
            models.UniqueConstraint(fields=["file", "request_id"], name="share_once_per_file_request"),
            models.CheckConstraint(
                condition=Q(permission=SharePermission.DOWNLOAD)
                | Q(permission=SharePermission.VIEW, max_downloads__isnull=True, download_count=0),
                name="share_counts_match_permission",
            ),
            models.CheckConstraint(
                condition=Q(max_downloads__isnull=True)
                | Q(max_downloads__gt=0, download_count__lte=F("max_downloads")),
                name="share_count_within_limit",
            ),
        ]

    @property
    def file_is_shareable(self):
        return (
            self.file.status == FileStatus.READY
            and self.file.share_version == self.file_share_version
        )

    def active_at(self, now):
        return self.file_is_shareable and self.revoked_at is None and now < self.expires_at


class Delivery(models.Model):
    share = models.OneToOneField(ShareLink, on_delete=models.PROTECT, primary_key=True,
                                 related_name="delivery")
    sent_name = models.CharField(max_length=180)
    sha256 = models.CharField(max_length=64)
    released_at = models.DateTimeField(null=True)
    received_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(received_at__isnull=True) | (
                    Q(released_at__isnull=False) & Q(received_at__gte=F("released_at"))
                ),
                name="delivery_receive_after_release",
            ),
        ]


class ShareAccessLog(models.Model):
    share = models.ForeignKey(ShareLink, on_delete=models.PROTECT, related_name="accesses")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    ip = models.GenericIPAddressField(null=True, unpack_ipv4=True)
    action = models.CharField(max_length=8, choices=ShareAction.choices)
    result = models.CharField(max_length=8, choices=Result.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["share", "created_at"], name="share_access_created_idx")]
