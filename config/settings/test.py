"""Suíte de testes: rápida e isolada."""

import tempfile

from .base import *  # noqa: F403

DEBUG = False
SECRET_KEY = "testes"
ALLOWED_HOSTS = ["testserver"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_ATIVO = True
LIMITES_ATIVOS = False
MEDIA_ROOT = tempfile.mkdtemp(prefix="salaovip-testes-")
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
LOGGING = {"version": 1, "disable_existing_loggers": True}
