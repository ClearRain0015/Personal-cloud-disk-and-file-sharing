import logging

from django.conf import settings
from django.utils.cache import add_never_cache_headers


class ContentPolicyMiddleware:
    private_namespaces = {"accounts", "audit", "drive", "points", "game", "sharing", "api", "operations"}

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.registration_open = settings.PUBLIC_REGISTRATION
        response = self.get_response(request)
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'self'",
        )
        if request.path.startswith("/s/"):
            response.headers["Referrer-Policy"] = "strict-origin"
        route = request.resolver_match
        if route is not None and (not route.namespace or route.namespace in self.private_namespaces):
            add_never_cache_headers(response)
        return response


class HideShareURLs(logging.Filter):
    def filter(self, record):
        request = getattr(record, "request", None)
        return not getattr(request, "path", "").startswith("/s/") and "/s/" not in record.getMessage()
