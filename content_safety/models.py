import re
import unicodedata

from django.core.exceptions import ValidationError
from django.db import models


def normalize(text):
    value = unicodedata.normalize("NFKC", text).casefold()
    return "".join(ch for ch in value if unicodedata.category(ch) != "Cf")


class State(models.TextChoices):
    PENDING = "pending", "等待扫描"
    CLEAN = "clean", "通过"
    WARN = "warn", "下载需确认"
    PRIVATE = "private", "仅指定账号"
    BLOCK = "block", "已隔离"
    FAILED = "failed", "检测未完成"


class Rule(models.Model):
    class Kind(models.TextChoices):
        KEYWORD = "keyword", "关键词"
        EXCEPTION = "exception", "关键词例外短语"
        HASH = "hash", "禁用 SHA-256"
        TYPE = "type", "扩展名"

    kind = models.CharField("类型", max_length=12, choices=Kind.choices)
    value = models.CharField("规则内容", max_length=180)
    action = models.CharField("处理", max_length=12, default=State.PRIVATE,
                              choices=[(s.value, s.label) for s in (State.WARN, State.PRIVATE, State.BLOCK)])
    enabled = models.BooleanField("启用", default=True)

    class Meta:
        verbose_name = verbose_name_plural = "内容检测规则"
        constraints = [models.UniqueConstraint(fields=["kind", "value"], name="safety_unique_rule")]

    def clean(self):
        self.value = normalize(self.value).strip()
        if not self.value:
            raise ValidationError("请输入规则内容。")
        if self.kind == self.Kind.HASH:
            if not re.fullmatch("[a-f0-9]{64}", self.value):
                raise ValidationError("请填写 64 位 SHA-256。")
            self.action = State.BLOCK
        if self.kind == self.Kind.TYPE and not re.fullmatch(r"\.[a-z0-9]{1,12}", self.value):
            raise ValidationError("请使用 .pdf 这样的扩展名。")

    def __str__(self):
        return f"{self.get_kind_display()} #{self.pk}"


class Scan(models.Model):
    file = models.OneToOneField("drive.StoredFile", on_delete=models.CASCADE, primary_key=True,
                                related_name="safety")
    sha256 = models.CharField(max_length=64, db_index=True, blank=True)
    state = models.CharField(max_length=12, default=State.PENDING, choices=State.choices, db_index=True)
    findings = models.JSONField(default=dict)
    policy = models.CharField(max_length=64, blank=True)
    engine = models.CharField(max_length=180, blank=True)
    checked_at = models.DateTimeField(null=True)
    retry_at = models.DateTimeField(null=True, db_index=True)
    attempts = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = verbose_name_plural = "文件风险与隔离区"

    def __str__(self):
        return str(self.file_id)
