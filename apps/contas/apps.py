from django.apps import AppConfig


class ContasConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.contas"
    # Rótulo da v1: mantém as tabelas e migrações já aplicadas em produção.
    label = "users"
    verbose_name = "Contas"
