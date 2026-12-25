from django.core.management.base import BaseCommand

from apps.agenda.servicos import enviar_lembretes


class Command(BaseCommand):
    help = "Avisa clientes com horário nas próximas horas. Agende para rodar de hora em hora."

    def add_arguments(self, parser):
        parser.add_argument("--horas", type=int, default=24)

    def handle(self, *args, horas, **options):
        self.stdout.write(f"{enviar_lembretes(horas)} lembrete(s) enviado(s).")
