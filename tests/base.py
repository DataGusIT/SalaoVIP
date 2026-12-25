from datetime import datetime, time, timedelta

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from apps.agenda.models import Agendamento, Servico
from apps.contas.models import User


class CasoBase(TestCase):
    """Um salão mínimo: dois profissionais, dois clientes e um gestor."""

    @classmethod
    def setUpTestData(cls):
        criar = User.objects.create_user
        cls.prof = criar("tony", "tony@x.com", "Segredo-123", first_name="Tony", tipo=User.CABELEIREIRO)
        cls.outro_prof = criar("ana", "ana@x.com", "Segredo-123", first_name="Ana", tipo=User.CABELEIREIRO)
        cls.cliente = criar("bia", "bia@x.com", "Segredo-123", first_name="Bia", telefone="(11) 98765-4321")
        cls.outro_cliente = criar("leo", "leo@x.com", "Segredo-123", first_name="Leo")
        cls.gestor = criar("gi", "gi@x.com", "Segredo-123", first_name="Gi", tipo=User.ADMIN)
        cls.corte = Servico.objects.create(profissional=cls.prof, nome="Corte", preco=50, duracao_minutos=45)
        cls.tinta = Servico.objects.create(profissional=cls.outro_prof, nome="Tinta", preco=100, duracao_minutos=60)

    def setUp(self):
        cache.clear()
        # Próxima quarta: nunca é folga e está sempre no futuro.
        hoje = timezone.localdate()
        self.dia = hoje + timedelta(days=(2 - hoje.weekday()) % 7 or 7)

    def em(self, hora, minuto=0, dia=None):
        return timezone.make_aware(datetime.combine(dia or self.dia, time(hora, minuto)))

    def criar(self, inicio, **kw):
        dados = {"cliente": self.cliente, "profissional": self.prof, "servico": self.corte, **kw}
        return Agendamento.objects.create(data_hora_inicio=inicio, **dados)
