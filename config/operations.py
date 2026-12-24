from django.contrib.admin import AdminSite, ModelAdmin, action
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count
from django.urls import reverse
from django.utils import timezone

from accounts.views import AccountLogoutView
from audit.models import AuditLog, Event
from audit.services import record
from content_safety.models import Rule, Scan, State
from content_safety.operations import RuleAdmin
from drive.models import FileStatus, StoredFile
from game.models import Runner


class OperationsSite(AdminSite):
    site_header = "网盘运维"
    site_title = "网盘运维"
    index_title = "账号与审计"

    def login(self, request, extra_context=None):
        if request.user.is_authenticated and not self.has_permission(request):
            raise PermissionDenied
        return redirect_to_login(request.GET.get("next") or reverse("operations:index"))

    def logout(self, request, extra_context=None):
        return AccountLogoutView.as_view()(request)


class OperationsUserAdmin(UserAdmin):
    def get_readonly_fields(self, request, obj=None):
        # Django's editable username field rejects the system-assigned '#'.
        if obj and "#" in obj.username:
            return ("username",)
        return super().get_readonly_fields(request, obj)

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False

    def log_addition(self, request, obj, message):
        entry = super().log_addition(request, obj, message)
        record(request, Event.ADMIN_USER_CREATE, object_type="user", object_id=obj.pk)
        return entry

    def log_change(self, request, obj, message):
        entry = super().log_change(request, obj, message)
        record(request, Event.ADMIN_USER_UPDATE, object_type="user", object_id=obj.pk)
        return entry


class OperationsAuditAdmin(ModelAdmin):
    list_display = ("created_at", "event", "actor", "object_type", "object_id", "result", "reason")
    list_filter = ("event", "result")
    list_select_related = ("actor",)
    readonly_fields = ("created_at", "event", "actor", "object_type", "object_id", "result", "reason", "ip")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ScanAdmin(ModelAdmin):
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

    @action(description="复核并重新检测所选文件", permissions=["change"])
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


operations = OperationsSite(name="operations")
operations.register(get_user_model(), OperationsUserAdmin)
operations.register(AuditLog, OperationsAuditAdmin)
operations.register(Rule, RuleAdmin)
operations.register(Scan, ScanAdmin)


class RunnerAdmin(ModelAdmin):
    list_display = ("display_alias", "owner", "best_score", "best_at", "coins")
    ordering = ("-best_score", "best_at", "pk")
    list_select_related = ("owner",)
    search_fields = ("alias", "owner__username")
    fields = readonly_fields = ("owner", "alias", "best_score", "best_at", "coins", "shields", "magnets")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


operations.register(Runner, RunnerAdmin)
