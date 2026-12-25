"""Desenvolvimento na sua máquina."""

from decouple import config

from .base import *  # noqa: F403

DEBUG = True
SECRET_KEY = config("SECRET_KEY", default="somente-para-desenvolvimento-local")
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "[::1]"]

if not EMAIL_ATIVO:  # noqa: F405
    # Os e-mails aparecem no terminal do runserver.
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
