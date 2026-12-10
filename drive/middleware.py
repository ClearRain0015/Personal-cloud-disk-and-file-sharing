import logging

from django.conf import settings
from django.core.files.uploadhandler import FileUploadHandler, StopUpload
from django.utils.cache import add_never_cache_headers


class UploadSizeHandler(FileUploadHandler):
    def receive_data_chunk(self, raw_data, start):
        if start + len(raw_data) > settings.MAX_FILE_BYTES:
            self.request.upload_over_limit = True
            raise StopUpload(connection_reset=True)
        return raw_data

    def file_complete(self, file_size):
        return None


class ResponseHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        add_never_cache_headers(response)
        if request.path.startswith("/s/"):
            response.headers["Referrer-Policy"] = "no-referrer"
        if not request.path.startswith("/ops/"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; "
                "style-src 'self'; script-src 'self'; img-src 'self'; "
                "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
            )
        return response


class HideShareURLs(logging.Filter):
    def filter(self, record):
        request = getattr(record, "request", None)
        path = getattr(request, "path", "")
        return not path.startswith("/s/") and "/s/" not in record.getMessage()

