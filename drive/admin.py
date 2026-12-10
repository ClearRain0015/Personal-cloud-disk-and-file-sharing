from urllib.parse import urlencode

from django.contrib.admin import AdminSite, ModelAdmin, register
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseRedirect
from django.urls import reverse

from .models import AuditEvent


class Operations(AdminSite):
    site_header = "网盘运维后台"
    site_title = "运维后台"
    index_title = "账户与审计"

    def login(self, request, extra_context=None):
        if request.user.is_authenticated and not self.has_permission(request):
            raise PermissionDenied
        return HttpResponseRedirect(f'{reverse("login")}?{urlencode({"next": reverse("operations:index")})}')


operations = Operations(name="operations")


@register(User, site=operations)
class AccountAdmin(UserAdmin):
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


@register(AuditEvent, site=operations)
class AuditAdmin(ModelAdmin):
    list_display = ("created_at", "action", "actor", "owner", "target", "allowed")
    list_filter = ("action", "allowed")
    search_fields = ("actor__username", "owner__username", "target")
    ordering = ("-created_at",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
