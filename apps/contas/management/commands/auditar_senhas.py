from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

SENHAS_PADRAO = ("admin123", "senha123")


class Command(BaseCommand):
    help = "Lista contas da equipe que ainda usam as senhas padrão da v1. Com --bloquear, invalida essas senhas."

    def add_arguments(self, parser):
        parser.add_argument("--bloquear", action="store_true", help="Invalida as senhas encontradas.")

    def handle(self, *args, bloquear, **options):
        User = get_user_model()
        equipe = User.objects.filter(is_active=True).exclude(tipo=User.CLIENTE, is_staff=False)
        # Só leitura: evita o rehash automático de check_password.
        from django.contrib.auth.hashers import check_password

        fracas = [u for u in equipe if any(check_password(s, u.password) for s in SENHAS_PADRAO)]
        for u in fracas:
            self.stdout.write(self.style.WARNING(f"Senha padrão em uso: {u.username}"))
            if bloquear:
                u.set_unusable_password()
                u.save(update_fields=["password"])
        if not fracas:
            self.stdout.write(self.style.SUCCESS("Nenhuma senha padrão encontrada."))
        elif bloquear:
            self.stdout.write("Senhas invalidadas. Gere novos convites em Painel > Equipe.")
        else:
            self.stdout.write("Rode de novo com --bloquear para invalidar essas senhas.")
