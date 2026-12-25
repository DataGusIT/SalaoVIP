from django.core.cache import cache
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

CHAVE_CACHE = "configuracao-salao"


class ConfiguracaoSalao(models.Model):
    """Registro único com a identidade do salão e as regras de agendamento."""

    INTERVALOS = [(10, "10 minutos"), (15, "15 minutos"), (20, "20 minutos"), (30, "30 minutos"), (60, "1 hora")]

    nome = models.CharField("nome do salão", max_length=80, default="Salão VIP")
    descricao = models.CharField(
        "frase de apresentação",
        max_length=200,
        blank=True,
        default="Escolha quem vai te atender, veja os horários livres e reserve em menos de um minuto.",
    )
    telefone = models.CharField(max_length=20, blank=True, default="(11) 99999-9999")
    email = models.EmailField("e-mail de contato", blank=True, default="contato@salaovip.com")
    endereco = models.CharField("endereço", max_length=200, blank=True, default="Av. Paulista, 1000, São Paulo - SP")
    instagram = models.CharField(max_length=60, blank=True, help_text="Só o usuário, sem @.")

    antecedencia_minutos = models.PositiveIntegerField(
        "antecedência mínima (minutos)",
        default=30,
        validators=[MaxValueValidator(10080)],
        help_text="Tempo mínimo entre a reserva e o atendimento.",
    )
    janela_dias = models.PositiveIntegerField(
        "agenda aberta por (dias)",
        default=60,
        validators=[MinValueValidator(1), MaxValueValidator(365)],
        help_text="Até quantos dias à frente o cliente pode reservar.",
    )
    cancelamento_horas = models.PositiveIntegerField(
        "limite para cancelar ou remarcar (horas)",
        default=2,
        validators=[MaxValueValidator(168)],
    )
    intervalo_minutos = models.PositiveIntegerField(
        "intervalo entre horários",
        choices=INTERVALOS,
        default=30,
        help_text="De quanto em quanto tempo os horários são oferecidos.",
    )
    max_reservas_cliente = models.PositiveIntegerField(
        "reservas futuras por cliente",
        default=5,
        validators=[MinValueValidator(1), MaxValueValidator(50)],
    )

    class Meta:
        verbose_name = verbose_name_plural = "configuração do salão"

    def __str__(self):
        return self.nome

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        cache.delete(CHAVE_CACHE)

    @classmethod
    def atual(cls):
        obj = cache.get(CHAVE_CACHE)
        if obj is None:
            obj, _ = cls.objects.get_or_create(pk=1)
            cache.set(CHAVE_CACHE, obj, 60)
        return obj
