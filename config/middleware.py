from django.utils.cache import add_never_cache_headers


class ContentPolicyMiddleware:
    private_namespaces = {"accounts", "audit", "drive", "points", "sharing", "api", "operations"}

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'self'",
        )
        route = request.resolver_match
        if route is not None and route.namespace in self.private_namespaces:
            add_never_cache_headers(response)
        return response
