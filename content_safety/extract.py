import io
import re
import subprocess
import time
from pathlib import PurePosixPath
from zipfile import ZipFile

from defusedxml.ElementTree import fromstring
from django.conf import settings
from PIL import Image
from pypdf import PdfReader

from .policy import ARCHIVE, DOCX, EXECUTABLE, XLSX


MAX_TEXT = 2_000_000
MAX_EXPANDED = 32 * 1024**2
PDF_OCR_SECONDS = 120


class Incomplete(Exception):
    """The worker could not examine all of the submitted content."""


def ocr(data, *, timeout=30, pdf_page=False):
    with Image.open(io.BytesIO(data), formats=["JPEG", "PNG"]) as image:
        if image.width * image.height > 20_000_000:
            raise Incomplete
        image.load()
    # The executable and arguments are fixed by the service, never by file metadata.
    args = ["/usr/bin/tesseract", "stdin", "stdout", "-l", settings.OCR_LANG]
    if pdf_page:
        # Auto-layout can discard short Chinese lines on scanned pages.
        args.extend(["--psm", "6"])
    result = subprocess.run(
        args,
        input=data, capture_output=True, timeout=timeout, check=True,
    )
    # Tesseract inserts spaces at some Chinese character boundaries.
    return re.sub(r"(?<=[\u4e00-\u9fff])[ \t]+(?=[\u4e00-\u9fff])", "", result.stdout.decode("utf-8"))


def _remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise Incomplete
    return min(30, seconds)


def _page_ocr(path, number, deadline):
    # Render the visible page, including inline images and nested forms.
    image = subprocess.run(
        ["/usr/bin/pdftoppm", "-f", str(number), "-l", str(number), "-singlefile",
         "-scale-to", "2400", "-gray", "-png", str(path.resolve())],
        capture_output=True, timeout=_remaining(deadline), check=True,
    )
    if not image.stdout:
        raise Incomplete
    return ocr(image.stdout, timeout=_remaining(deadline), pdf_page=True)


def pdf_text(path):
    deadline = time.monotonic() + PDF_OCR_SECONDS
    with path.open("rb") as source:
        pdf = PdfReader(source, strict=True)
        if pdf.is_encrypted or not 1 <= len(pdf.pages) <= 150:
            raise Incomplete
        for number, page in enumerate(pdf.pages, 1):
            text = page.extract_text().strip()
            if text:
                yield text
            if settings.CONTENT_OCR and (not text or page.images):
                recognized = _page_ocr(path, number, deadline).strip()
                if not text and not recognized:
                    raise Incomplete
                # Keep native text and only add new OCR lines on mixed pages.
                native = {"".join(line.split()) for line in text.splitlines()}
                for line in recognized.splitlines():
                    if line.strip() and "".join(line.split()) not in native:
                        yield line
            elif not text:
                raise Incomplete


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
        yield from pdf_text(path)
    elif kind.startswith("image/"):
        if settings.CONTENT_OCR:
            yield ocr(path.read_bytes())
    elif kind not in {EXECUTABLE, "video/mp4"}:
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
