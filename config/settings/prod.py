from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403


if not ALLOWED_HOSTS or any(host.startswith((".", "*")) for host in ALLOWED_HOSTS):  # noqa: F405
    raise ImproperlyConfigured("Set ALLOWED_HOSTS to the production hostnames.")
PRIVATE_STORAGE_ROOT = Path(required_env("PRIVATE_STORAGE_ROOT"))  # noqa: F405
if not PRIVATE_STORAGE_ROOT.is_absolute():
    raise ImproperlyConfigured("PRIVATE_STORAGE_ROOT must be an absolute path.")
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
AUDIT_USE_PROXY_IP = True
GAME_COIN_EXCHANGE = os.environ.get("GAME_COIN_EXCHANGE", "0") == "1"  # noqa: F405
CLAMD_SOCKET = CLAMD_SOCKET or "/run/clamav/clamd.ctl"  # noqa: F405
CONTENT_OCR = os.environ.get("CONTENT_OCR", "1") == "1"  # noqa: F405
