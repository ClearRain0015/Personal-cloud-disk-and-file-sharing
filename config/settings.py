import os
from pathlib import Path
from secrets import token_urlsafe

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("DRIVE_DATA_DIR", BASE_DIR / ".local")).resolve()
DEBUG = os.environ.get("DRIVE_MODE", "local") == "local"

SECRET_KEY = os.environ.get("DRIVE_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("配置 DRIVE_SECRET_KEY 后再启动部署环境。")
    DATA_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    key_path = DATA_DIR / "local-key"
    try:
        with key_path.open("x", encoding="ascii") as key_file:
            key_file.write(token_urlsafe(48))
    except FileExistsError:
        pass
    SECRET_KEY = key_path.read_text(encoding="ascii")

ALLOWED_HOSTS = [
    host.strip() for host in os.environ.get("DRIVE_HOSTS", "localhost,127.0.0.1,[::1]" if DEBUG else "").split(",")
    if host.strip()
]
if not DEBUG and (not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS):
    raise ImproperlyConfigured("部署环境需要在 DRIVE_HOSTS 中配置明确的主机名。")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "drive",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "drive.middleware.ResponseHeadersMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"
DATA_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3",
    "NAME": DATA_DIR / "drive.sqlite3",
    "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 15},
}}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / ".local" / "static"
PRIVATE_ROOT = DATA_DIR / "files"
FILE_UPLOAD_MAX_MEMORY_SIZE = 512 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 128 * 1024
DATA_UPLOAD_MAX_NUMBER_FILES = 1
FILE_UPLOAD_HANDLERS = [
    "drive.middleware.UploadSizeHandler",
    "django.core.files.uploadhandler.MemoryFileUploadHandler",
    "django.core.files.uploadhandler.TemporaryFileUploadHandler",
]
MAX_FILE_BYTES = 20 * 1024 * 1024
USER_QUOTA_BYTES = 200 * 1024 * 1024
PUBLIC_REGISTRATION = os.environ.get("DRIVE_PUBLIC_REGISTRATION", "1" if DEBUG else "0") == "1"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "files"
LOGOUT_REDIRECT_URL = "login"
SESSION_COOKIE_AGE = 12 * 60 * 60
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_SSL_REDIRECT = not DEBUG
SECURE_REFERRER_POLICY = "same-origin"
SECURE_HSTS_SECONDS = 31536000 if not DEBUG else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = os.environ.get("DRIVE_HSTS_SUBDOMAINS") == "1"
SECURE_HSTS_PRELOAD = os.environ.get("DRIVE_HSTS_PRELOAD") == "1"
TRUST_PROXY = not DEBUG and os.environ.get("DRIVE_TRUST_PROXY") == "1"
if TRUST_PROXY:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
X_FRAME_OPTIONS = "DENY"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"hide_share_urls": {"()": "drive.middleware.HideShareURLs"}},
    "handlers": {"safe_console": {"class": "logging.StreamHandler", "filters": ["hide_share_urls"]}},
    "loggers": {
        "django.server": {"handlers": ["safe_console"], "level": "INFO", "propagate": False},
        "django.request": {"handlers": ["safe_console"], "level": "WARNING", "propagate": False},
        "django.security": {"handlers": ["safe_console"], "level": "WARNING", "propagate": False},
    },
}

