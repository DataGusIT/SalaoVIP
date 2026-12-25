"""Produção. Sem valores padrão para segredos: se faltar, a aplicação não sobe."""

from decouple import Csv, config

from .base import *  # noqa: F403

DEBUG = False
SECRET_KEY = config("SECRET_KEY")
config("DATABASE_URL")  # impede cair no SQLite por engano

ALLOWED_HOSTS = config("ALLOWED_HOSTS", default="", cast=Csv())
_render_host = config("RENDER_EXTERNAL_HOSTNAME", default="")
if _render_host and _render_host not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(_render_host)
CSRF_TRUSTED_ORIGINS = [f"https://{h.lstrip('.')}" for h in ALLOWED_HOSTS if h != "*"]
SITE_URL = config("SITE_URL", default=f"https://{_render_host}" if _render_host else "").rstrip("/")

# --- HTTPS ------------------------------------------------------------------
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SECURE_REDIRECT_EXEMPT = [r"^healthz$"]
SECURE_HSTS_SECONDS = config("SECURE_HSTS_SECONDS", default=60 * 60 * 24 * 30, cast=int)
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
PROXIES_CONFIAVEIS = config("PROXIES_CONFIAVEIS", default=1, cast=int)

# Cache no banco: compartilhado entre os workers, sem exigir Redis.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "cache_salaovip",
    }
}

if not EMAIL_ATIVO:  # noqa: F405
    # Nunca imprimir links de redefinição de senha nos logs.
    EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"

# --- Mídia no Supabase Storage (API compatível com S3) ----------------------
AWS_ACCESS_KEY_ID = config("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = config("AWS_SECRET_ACCESS_KEY")
AWS_STORAGE_BUCKET_NAME = config("AWS_STORAGE_BUCKET_NAME")
AWS_S3_ENDPOINT_URL = config("AWS_S3_ENDPOINT_URL")
AWS_S3_OBJECT_PARAMETERS = {"CacheControl": "max-age=86400"}
AWS_DEFAULT_ACL = "public-read"
AWS_QUERYSTRING_AUTH = False

# https://<projeto>/storage/v1/s3 -> <projeto>/storage/v1/object/public/<bucket>
_base_storage = AWS_S3_ENDPOINT_URL.split("://", 1)[-1].rstrip("/").removesuffix("/s3")
AWS_S3_CUSTOM_DOMAIN = f"{_base_storage}/object/public/{AWS_STORAGE_BUCKET_NAME}"
CSP_IMG_EXTRA = [f"https://{_base_storage.split('/', 1)[0]}"]

STORAGES = {
    "default": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {"custom_domain": AWS_S3_CUSTOM_DOMAIN},
    },
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
