from django.core.exceptions import PermissionDenied
from django.http import Http404

from core.exceptions import ResourceUnavailable

from .models import Event, Result
from .services import record


class AccessAuditMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if isinstance(exception, (ResourceUnavailable, PermissionDenied)):
            reason = str(exception) if isinstance(exception, ResourceUnavailable) else "权限不足。"
            record(request, Event.ACCESS_DENIED, Result.DENIED, reason=reason)
        if isinstance(exception, ResourceUnavailable):
            raise Http404(str(exception)) from exception
        return None
