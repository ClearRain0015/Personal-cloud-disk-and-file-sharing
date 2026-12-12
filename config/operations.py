from django.contrib.admin import AdminSite, ModelAdmin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.urls import reverse

from accounts.views import AccountLogoutView
from audit.models import AuditLog, Event
from audit.services import record
from content_safety.models import Rule, Scan
from content_safety.operations import RuleAdmin, ScanAdmin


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
    list_display = ("created_at", "event", "actor", "object_type", "object_id", "result")
    list_filter = ("event", "result")
    list_select_related = ("actor",)
    readonly_fields = ("created_at", "event", "actor", "object_type", "object_id", "result", "ip")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


operations = OperationsSite(name="operations")
operations.register(get_user_model(), OperationsUserAdmin)
operations.register(AuditLog, OperationsAuditAdmin)
operations.register(Rule, RuleAdmin)
operations.register(Scan, ScanAdmin)
