from django.conf import settings
from django.core.files.uploadhandler import FileUploadHandler, StopUpload
from django.http.multipartparser import MultiPartParser


def uploaded_name(upload):
    return getattr(upload, "original_name", upload.name)


class DriveMultipartParser(MultiPartParser):
    def sanitize_file_name(self, file_name):
        # Django's default parser expands HTML entities and removes ZWJ, etc.
        # Keep the submitted name as untrusted metadata, not a temporary path.
        self.original_name = file_name
        return "upload"

    def handle_file_complete(self, old_field_name, counters):
        # Django completes the previous file before parsing the next name.
        count = len(self._files.getlist(old_field_name))
        super().handle_file_complete(old_field_name, counters)
        completed = self._files.getlist(old_field_name)
        if len(completed) > count:
            completed[-1].original_name = self.original_name


class PreserveUploadNames(FileUploadHandler):
    def handle_raw_input(self, input_data, META, content_length, boundary, encoding=None):
        match = self.request.resolver_match
        if match is None or match.view_name not in {"drive:upload", "upload"}:
            return None
        handlers = [handler for handler in self.request.upload_handlers if handler is not self]
        return DriveMultipartParser(META, input_data, handlers, encoding).parse()

    def receive_data_chunk(self, raw_data, start):
        return raw_data

    def file_complete(self, file_size):
        return None


class UploadSizeLimit(FileUploadHandler):
    received = 0

    def receive_data_chunk(self, raw_data, start):
        # Django resets start for each file. Limit the whole multipart request.
        self.received += len(raw_data)
        if self.received > settings.UPLOAD_MAX_BYTES:
            self.request.file_too_large = True
            raise StopUpload(connection_reset=True)
        return raw_data

    def file_complete(self, file_size):
        return None
