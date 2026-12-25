import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Cria o primeiro gestor a partir de SUPER_USER_NAME, SUPER_USER_EMAIL e SUPER_USER_PASSWORD."

    def handle(self, *args, **options):
        User = get_user_model()
        nome = os.environ.get("SUPER_USER_NAME")
        senha = os.environ.get("SUPER_USER_PASSWORD")
        if not nome or not senha:
            self.stdout.write("SUPER_USER_NAME/SUPER_USER_PASSWORD não definidos: nada a fazer.")
            return
        if User.objects.filter(username=nome).exists():
            self.stdout.write("O gestor já existe: nada a fazer.")
            return
        try:
            validate_password(senha)
        except ValidationError as erro:
            raise CommandError("SUPER_USER_PASSWORD é fraca: " + " ".join(erro.messages)) from erro
        User.objects.create_superuser(nome, os.environ.get("SUPER_USER_EMAIL", ""), senha, tipo=User.ADMIN)
        self.stdout.write(self.style.SUCCESS("Gestor criado."))
