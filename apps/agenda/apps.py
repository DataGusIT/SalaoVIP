from django.apps import AppConfig


class AgendaConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.agenda"
    # Rótulo da v1: mantém as tabelas e migrações já aplicadas em produção.
    label = "agendamento"
    verbose_name = "Agenda"

    def ready(self):
        from . import signals  # noqa: F401
