from django import forms
from django.contrib import admin
from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from audit.models import Event
from audit.services import record
from drive.models import FileStatus, StoredFile

from .models import Rule, Scan, State, normalize


class RuleForm(forms.ModelForm):
    extra_keywords = forms.CharField(
        label="批量添加关键词", required=False, widget=forms.Textarea,
        help_text="每行一个，沿用本条关键词的处理方式。已存在的关键词保留原设置。",
    )

    class Meta:
        model = Rule
        fields = "__all__"

    def clean_extra_keywords(self):
        words = {normalize(line).strip() for line in self.cleaned_data["extra_keywords"].splitlines()}
        words.discard("")
        if words and self.cleaned_data.get("kind") != Rule.Kind.KEYWORD:
            raise forms.ValidationError("批量添加只适用于关键词。")
        if len(words) > 500 or any(len(word) > 180 for word in words):
            raise forms.ValidationError("每次最多 500 条，每条最多 180 字符。")
        return words


class RuleAdmin(admin.ModelAdmin):
    list_display = ("id", "kind", "value", "action", "enabled")
    list_filter = ("enabled", "kind", "action")
    form = RuleForm

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        record(request, Event.CONTENT_RULE, object_type="rule", object_id=obj.pk)
        for word in sorted(form.cleaned_data["extra_keywords"]):
            rule, created = Rule.objects.get_or_create(kind=Rule.Kind.KEYWORD, value=word,
                                                       defaults={"action": obj.action, "enabled": obj.enabled})
            if created:
                record(request, Event.CONTENT_RULE, object_type="rule", object_id=rule.pk)


class ScanAdmin(admin.ModelAdmin):
    list_display = ("file_id", "state", "attempts", "checked_at", "retry_at")
    list_filter = ("state", "checked_at")
    search_fields = ("=sha256",)
    actions = ("rescan",)
    readonly_fields = [field.name for field in Scan._meta.fields]
    change_list_template = "safety/scans.html"

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        stats = Scan.objects.filter(checked_at__date=timezone.localdate()).values("state").annotate(
            total=Count("pk")
        )
        totals = [(State(row["state"]).label, row["total"]) for row in stats] if self.has_view_permission(request) else []
        return super().changelist_view(request, {"totals": totals})

    @admin.action(description="复核并重新检测所选文件", permissions=["change"])
    def rescan(self, request, queryset):
        for file_id in queryset.values_list("pk", flat=True):
            with transaction.atomic():
                file = StoredFile.objects.select_for_update().get(pk=file_id)
                if file.status not in (FileStatus.READY, FileStatus.TRASHED):
                    continue
                Scan.objects.filter(pk=file_id).update(
                    state=State.PENDING, retry_at=None, attempts=0, checked_at=timezone.now(),
                )
                record(request, Event.CONTENT_REVIEW, object_type="file", object_id=file_id)
        self.message_user(request, "已安排重新检测，检测通过后恢复访问。")
