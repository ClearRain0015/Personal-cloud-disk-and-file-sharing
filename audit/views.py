from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.views.generic import ListView

from .models import AuditLog


class AuditListView(PermissionRequiredMixin, ListView):
    permission_required = "audit.view_auditlog"
    queryset = AuditLog.objects.select_related("actor")
    template_name = "audit/history.html"
    paginate_by = 30
    extra_context = {"heading": "审计日志"}


class PersonalActivityView(LoginRequiredMixin, ListView):
    template_name = "audit/history.html"
    paginate_by = 30
    extra_context = {"heading": "我的操作记录"}

    def get_queryset(self):
        return AuditLog.objects.filter(actor=self.request.user).select_related("actor")
