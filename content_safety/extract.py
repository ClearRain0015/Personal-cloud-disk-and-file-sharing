import io
import subprocess
from pathlib import PurePosixPath
from zipfile import ZipFile

from defusedxml.ElementTree import fromstring
from django.conf import settings
from PIL import Image
from pypdf import PdfReader

from .policy import ARCHIVE, DOCX, EXECUTABLE, XLSX


MAX_TEXT = 2_000_000
MAX_EXPANDED = 32 * 1024**2


class Incomplete(Exception):
    """The worker could not examine all of the submitted content."""


def ocr(data):
    with Image.open(io.BytesIO(data), formats=["JPEG", "PNG"]) as image:
        if image.width * image.height > 20_000_000:
            raise Incomplete
        image.load()
    # The executable and arguments are fixed by the service, never by file metadata.
    result = subprocess.run(
        ["/usr/bin/tesseract", "stdin", "stdout", "-l", settings.OCR_LANG],
        input=data, capture_output=True, timeout=30, check=True,
    )
    return result.stdout.decode("utf-8")


def archive_text(source, kind):
    with ZipFile(source) as archive:
        members = archive.infolist()
        if len(members) > 200 or sum(item.file_size for item in members) > MAX_EXPANDED:
            raise Incomplete
        required = {DOCX: "word/document.xml", XLSX: "xl/workbook.xml"}
        if kind in required and required[kind] not in archive.namelist():
            raise Incomplete
        for member in members:
            if member.is_dir():
                continue
            path = PurePosixPath(member.filename)
            if member.flag_bits & 1 or path.is_absolute() or ".." in path.parts or "\\" in member.filename:
                raise Incomplete
            yield member.filename
            suffix = path.suffix.lower()
            data = archive.read(member)
            if data.startswith((b"MZ", b"PK\x03\x04")):
                raise Incomplete
            if kind != ARCHIVE and suffix in (".xml", ".rels"):
                root = fromstring(data)
                yield "".join(root.itertext())
                yield "\n".join(value for node in root.iter() for value in node.attrib.values())
            elif suffix in (".txt", ".csv", ".md"):
                yield data.decode("utf-8")
            elif suffix in (".png", ".jpg", ".jpeg") and settings.CONTENT_OCR:
                yield ocr(data)
            else:
                raise Incomplete


def pieces(path, kind):
    if kind == "text/plain":
        with path.open(encoding="utf-8") as source:
            yield source.read(MAX_TEXT + 1)
    elif kind == "application/pdf":
        with path.open("rb") as source:
            pdf = PdfReader(source, strict=True)
            if pdf.is_encrypted or len(pdf.pages) > 150 or not pdf.pages:
                raise Incomplete
            for page in pdf.pages:
                text = page.extract_text()
                if not text.strip():
                    raise Incomplete
                yield text
    elif kind.startswith("image/"):
        if settings.CONTENT_OCR:
            yield ocr(path.read_bytes())
    elif kind != EXECUTABLE:
        yield from archive_text(path, kind)


def extract(path, kind):
    parts = []
    size = 0
    for part in pieces(path, kind):
        size += len(part) + (1 if parts else 0)
        if size > MAX_TEXT:
            raise Incomplete
        parts.append(part)
    return "\n".join(parts)
