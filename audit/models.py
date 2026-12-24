from django.conf import settings
from django.db import models


class Event(models.TextChoices):
    REGISTER = "register", "注册"
    LOGIN = "login", "登录"
    LOGOUT = "logout", "退出"
    PASSWORD_CHANGE = "password_change", "修改密码"
    PROFILE_UPDATE = "profile_update", "更新资料"
    FOLDER_CREATE = "folder_create", "创建文件夹"
    FOLDER_DELETE = "folder_delete", "删除文件夹"
    CONTENT_RULE = "content_rule", "修改检测规则"
    CONTENT_REVIEW = "content_review", "复核文件"
    CONTENT_SCAN = "content_scan", "文件检测"
    CHECK_IN = "check_in", "每日签到"
    REDEEM = "redeem", "积分兑换容量"
    FILE_UPLOAD = "file_upload", "上传文件"
    FILE_DOWNLOAD = "file_download", "下载文件"
    FILE_DELETE = "file_delete", "删除文件"
    FILE_TRASH = "file_trash", "移入回收站"
    FILE_RESTORE = "file_restore", "恢复文件"
    FILE_PURGE = "file_purge", "永久删除"
    ADMIN_USER_CREATE = "admin_user_create", "管理员创建账号"
    ADMIN_USER_UPDATE = "admin_user_update", "管理员更新账号"
    FILE_RENAME = "file_rename", "重命名文件"
    FILE_MOVE = "file_move", "移动文件"
    SHARE_CREATE = "share_create", "创建分享"
    SHARE_RECEIVE = "share_receive", "签收文件"
    SHARE_REVOKE = "share_revoke", "撤销分享"
    SHARE_ACCESS = "share_access", "访问分享"
    ACCESS_DENIED = "access_denied", "权限拒绝"


class Result(models.TextChoices):
    SUCCESS = "success", "成功"
    DENIED = "denied", "拒绝"
    LIMITED = "limited", "限流"


class AuditLog(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    event = models.CharField(max_length=24, choices=Event.choices)
    result = models.CharField(max_length=8, choices=Result.choices)
    ip = models.GenericIPAddressField(null=True, unpack_ipv4=True)
    object_type = models.CharField(max_length=24, blank=True)
    object_id = models.CharField(max_length=36, blank=True)
    reason = models.CharField("原因", max_length=160, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [
            models.Index(fields=["event", "created_at"], name="audit_event_created_idx"),
            models.Index(fields=["actor", "created_at"], name="audit_actor_created_idx"),
        ]
        default_permissions = ("view",)
