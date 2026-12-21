import codecs
from pathlib import PurePath

from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError

from content_safety.policy import ARCHIVE, DOCX, EXECUTABLE, OFFICE_MAIN_PARTS, PPTX, XLSX

from .windows_case import ntfs_case_key_v1 as name_key


TEXT_EXTENSIONS = (
    ".txt", ".md", ".csv", ".log",
    ".py", ".c", ".h", ".cc", ".cpp", ".cxx", ".hh", ".hpp", ".hxx",
    ".cs", ".java", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".sql",
    ".html", ".css", ".xml", ".json", ".yaml", ".yml", ".toml", ".ini",
)
TYPES = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".mp4": "video/mp4",
    **dict.fromkeys(TEXT_EXTENSIONS, "text/plain"),
    ".pdf": "application/pdf", ".docx": DOCX, ".xlsx": XLSX, ".pptx": PPTX,
    ".zip": ARCHIVE, ".exe": EXECUTABLE,
}
PREVIEW_TYPES = {"image/jpeg", "image/png", "text/plain"}
IMAGE_FORMATS = {"image/jpeg": "JPEG", "image/png": "PNG"}
MAX_PIXELS = 20_000_000


WINDOWS_NAME_LIMIT = 255
WINDOWS_FORBIDDEN = frozenset(r'/\<>:"|?*')


def file_name(name):
    # Validate the display name as received. It is never used as a storage path.
    if not name or name.endswith((" ", ".")):
        raise ValidationError("名称不能为空，也不能以半角空格或英文句点结尾。")
    if any(ch in WINDOWS_FORBIDDEN for ch in name):
        raise ValidationError(r'名称不能包含半角字符 \ / : * ? " < > |。')
    if any(ord(ch) < 32 for ch in name):
        raise ValidationError("名称不能包含 U+0000 至 U+001F 的控制字符。")
    try:
        units = len(name.encode("utf-16-le")) // 2
    except UnicodeEncodeError as exc:
        raise ValidationError("名称包含无法传输的 Unicode 字符。") from exc
    if units > WINDOWS_NAME_LIMIT:
        raise ValidationError("名称不能超过 255 个 UTF-16 单元（含扩展名）。")
    # On the reference Windows build, NUL alone is still special, but
    # NUL.txt, COM1.txt, etc. can be ordinary files. Do not block those.
    if name.upper() == "NUL":
        raise ValidationError("名称不能为 NUL。")
    return name, name_key(name)


def expected_type(name):
    # A supported extension can be the whole name (e.g. .txt).
    kind = TYPES.get((PurePath(name).suffix or name).lower())
    if not kind:
        raise ValidationError("文件格式暂不支持。")
    return kind


def validate_mp4(source, size):
    """Check container bounds and a video track without decoding media data."""
    invalid = ValidationError("文件内容与 MP4 视频格式不匹配。")
    remaining = 4096

    def boxes(start, end):
        nonlocal remaining
        while start < end:
            remaining -= 1
            if remaining < 0 or end - start < 8:
                raise invalid
            source.seek(start)
            length = int.from_bytes(source.read(4), "big")
            tag = source.read(4)
            if length == 1:
                length = int.from_bytes(source.read(8), "big")
            elif length == 0:
                length = end - start
            start += length
            if not source.tell() <= start <= end:
                raise invalid
            yield tag, source.tell(), start

    def has_video_track(start, end, path):
        for tag, payload, limit in boxes(start, end):
            if tag != path[0]:
                continue
            if len(path) > 1:
                if has_video_track(payload, limit, path[1:]):
                    return True
            elif limit - payload >= 24:
                source.seek(payload + 8)
                if source.read(4) == b"vide":
                    return True
        return False

    top = boxes(0, size)
    tag, start, end = next(top)
    if tag != b"ftyp" or end - start < 8 or (end - start) % 4:
        raise invalid
    media = video = False
    for tag, start, end in top:
        if tag == b"mdat" and end > start:
            media = True
        if tag == b"moov":
            video |= has_video_track(start, end, (b"trak", b"mdia", b"hdlr"))
    if not media or not video:
        raise invalid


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
        elif kind == "video/mp4":
            with path.open("rb") as source:
                validate_mp4(source, size)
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
        elif kind == ARCHIVE or kind in OFFICE_MAIN_PARTS:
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
