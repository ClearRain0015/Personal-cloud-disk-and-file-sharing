from ipaddress import ip_address

from django.conf import settings

from .models import AuditLog, Result


def client_ip(request):
    key = "HTTP_X_REAL_IP" if settings.AUDIT_USE_PROXY_IP else "REMOTE_ADDR"
    value = request.META.get(key, "")
    try:
        address = ip_address(value)
    except ValueError:
        return None
    return str(address) if not getattr(address, "scope_id", None) else None


def record(request, event, result=Result.SUCCESS, *, actor=None, object_type="", object_id="", reason=""):
    if actor is None and request.user.is_authenticated:
        actor = request.user
    return AuditLog.objects.create(
        actor=actor, event=event, result=result, ip=client_ip(request),
        object_type=object_type, object_id=str(object_id), reason=reason[:160],
    )
