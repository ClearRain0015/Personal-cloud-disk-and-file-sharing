from django.contrib.auth.mixins import PermissionRequiredMixin
from django.views.generic import ListView

from .models import AuditLog


class AuditListView(PermissionRequiredMixin, ListView):
    permission_required = "audit.view_auditlog"
    queryset = AuditLog.objects.select_related("actor")
    template_name = "audit/history.html"
    paginate_by = 30
