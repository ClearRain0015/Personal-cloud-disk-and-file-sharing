import codecs
import hashlib
import unicodedata
from pathlib import PurePath

from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError

from content_safety.policy import ARCHIVE, DOCX, EXECUTABLE, XLSX


TYPES = {
    ".exe": EXECUTABLE, ".zip": ARCHIVE, ".docx": DOCX, ".xlsx": XLSX,
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".txt": "text/plain", ".md": "text/plain", ".csv": "text/plain", ".log": "text/plain",
    ".pdf": "application/pdf",
}
PREVIEW_TYPES = {"image/jpeg", "image/png", "text/plain"}
IMAGE_FORMATS = {"image/jpeg": "JPEG", "image/png": "PNG"}
MAX_PIXELS = 20_000_000


def file_name(value):
    name = unicodedata.normalize("NFC", value).strip()
    normalized = unicodedata.normalize("NFKC", name).casefold()
    if (
        not name or len(name) > 180 or name.endswith(".")
        or any(ch in normalized for ch in '/\\<>:"|?*')
        or any(unicodedata.category(ch).startswith("C") for ch in name)
    ):
        raise ValidationError("请输入有效名称，最多 180 个字符。")
    return name, hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def expected_type(name):
    kind = TYPES.get(PurePath(name).suffix.lower())
    if not kind:
        raise ValidationError("文件格式暂不支持。")
    return kind


def validate_content(path, kind, size):
    if size == 0:
        raise ValidationError("请选择非空文件。")

    try:
        if kind in IMAGE_FORMATS:
            with Image.open(path, formats=[IMAGE_FORMATS[kind]]) as image:
                if image.width * image.height > MAX_PIXELS:
                    raise ValidationError("图片像素数不能超过 2,000 万。")
                image.verify()
            with Image.open(path, formats=[IMAGE_FORMATS[kind]]) as image:
                image.load()
        elif kind == EXECUTABLE:
            with path.open("rb") as source:
                header = source.read(64)
                if len(header) != 64 or header[:2] != b"MZ":
                    raise ValidationError("可执行文件格式不匹配。")
                offset = int.from_bytes(header[60:64], "little")
                if offset < 64 or offset + 24 > size:
                    raise ValidationError("可执行文件头无效。")
                source.seek(offset)
                if source.read(4) != b"PE\0\0":
                    raise ValidationError("可执行文件头无效。")
        elif kind in {ARCHIVE, DOCX, XLSX}:
            from zipfile import is_zipfile
            if not is_zipfile(path):
                raise ValidationError("压缩包或 Office 文件格式不匹配。")
        elif kind == "text/plain":
            decoder = codecs.getincrementaldecoder("utf-8")()
            with path.open("rb") as source:
                for chunk in iter(lambda: source.read(65_536), b""):
                    if b"\0" in chunk:
                        raise ValidationError("请选择有效的 UTF-8 文本。")
                    decoder.decode(chunk)
                decoder.decode(b"", final=True)
        else:
            with path.open("rb") as source:
                valid_header = source.read(5) == b"%PDF-"
                source.seek(max(0, size - 1024))
                if not valid_header or not source.read().rstrip().endswith(b"%%EOF"):
                    raise ValidationError("文件内容与 PDF 格式不匹配。")
    except (UnidentifiedImageError, Image.DecompressionBombError, UnicodeError,
            OSError, SyntaxError, ValueError) as exc:
        raise ValidationError("文件内容与所选格式不匹配。") from exc
