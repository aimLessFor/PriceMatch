import os
from app.core.config import PROJECT_ROOT, settings

SECRET_KEY = settings.SECRET_KEY
DEBUG = False
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"] + os.getenv(
    "ALLOWED_HOSTS", ""
).split(",")
if os.getenv("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])
ROOT_URLCONF = "app.main"
INSTALLED_APPS = ["corsheaders"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "app.web.session",
]
CORS_ALLOWED_ORIGINS = [
    f"http://{host}:{port}"
    for host in ["localhost", "127.0.0.1"]
    for port in [5173, 5174]
]
WHITENOISE_ROOT = PROJECT_ROOT / "frontend" / "dist"
DATA_UPLOAD_MAX_MEMORY_SIZE = 32 * 1024 * 1024
APPEND_SLASH = False
USE_TZ = True
