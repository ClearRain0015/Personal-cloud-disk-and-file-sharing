"""Bounded previews for owner and share views, after their respective access checks."""
from io import BytesIO, TextIOWrapper

from django.http import HttpResponse
from PIL import Image

from core.exceptions import ResourceUnavailable

from .validators import IMAGE_FORMATS


def read_text(handle, limit=16_384):
    with TextIOWrapper(handle, encoding="utf-8-sig") as source:
        text = source.read(limit + 1)
    return {"text": text[:limit], "truncated": len(text) > limit}


def image_response(handle, kind):
    try:
        with handle, Image.open(handle, formats=[IMAGE_FORMATS[kind]]) as image:
            output = BytesIO()
            image.thumbnail((1400, 1400))
            preview = image.convert("RGBA")
            preview.info.clear()
            preview.save(output, "PNG")
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ResourceUnavailable("图片暂不可用。") from exc
    return HttpResponse(output.getvalue(), content_type="image/png")
