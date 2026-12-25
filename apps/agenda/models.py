from datetime import time, timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from apps.salao.models import ConfiguracaoSalao


class Servico(models.Model):
    profissional = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="servicos")
    nome = models.CharField(max_length=100)
    descricao = models.TextField("descrição", max_length=300, blank=True, null=True)
    preco = models.DecimalField("preço", max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    duracao_minutos = models.PositiveIntegerField(
        "duração (minutos)", validators=[MinValueValidator(5), MaxValueValidator(600)]
    )
    ativo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "serviço"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class Portfolio(models.Model):
    profissional = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="portfolio")
    imagem = models.ImageField(upload_to="portfolio/")
    descricao = models.CharField("descrição", max_length=200, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "foto do portfólio"
        verbose_name_plural = "fotos do portfólio"
        ordering = ["-criado_em"]

    def __str__(self):
        return self.descricao or f"Foto de {self.profissional}"


class HorarioTrabalho(models.Model):
    DIAS_SEMANA = (
        (0, "Segunda-feira"),
        (1, "Terça-feira"),
        (2, "Quarta-feira"),
        (3, "Quinta-feira"),
        (4, "Sexta-feira"),
        (5, "Sábado"),
        (6, "Domingo"),
    )

    profissional = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="horarios_trabalho"
    )
    dia_semana = models.IntegerField(choices=DIAS_SEMANA)
    hora_inicio = models.TimeField("início", default=time(9))
    hora_fim = models.TimeField("fim", default=time(18))
    almoco_inicio = models.TimeField("início da pausa", default=time(12), blank=True, null=True)
    almoco_fim = models.TimeField("fim da pausa", default=time(13), blank=True, null=True)
    folga = models.BooleanField(default=False)

    class Meta:
        verbose_name = "horário de trabalho"
        verbose_name_plural = "horários de trabalho"
        unique_together = ("profissional", "dia_semana")
        ordering = ["dia_semana"]

    def __str__(self):
        return f"{self.get_dia_semana_display()} - {self.profissional}"

    def clean(self):
        if self.folga or not (self.hora_inicio and self.hora_fim):
            return
        if self.hora_inicio >= self.hora_fim:
            raise ValidationError("O fim do expediente precisa ser depois do início.")
        if bool(self.almoco_inicio) != bool(self.almoco_fim):
            raise ValidationError("Preencha o início e o fim da pausa, ou deixe os dois vazios.")
        if self.almoco_inicio and not (self.hora_inicio <= self.almoco_inicio < self.almoco_fim <= self.hora_fim):
            raise ValidationError("A pausa precisa caber dentro do expediente.")

    def turnos(self):
        """Períodos trabalhados no dia, já sem a pausa."""
        if self.folga:
            return []
        if self.almoco_inicio and self.almoco_fim:
            turnos = [(self.hora_inicio, self.almoco_inicio), (self.almoco_fim, self.hora_fim)]
            return [(i, f) for i, f in turnos if i < f]
        return [(self.hora_inicio, self.hora_fim)]

    @classmethod
    def garantir(cls, profissional):
        """Cria os dias que faltam (domingo de folga) e devolve a semana."""
        existentes = set(cls.objects.filter(profissional=profissional).values_list("dia_semana", flat=True))
        cls.objects.bulk_create(
            [cls(profissional=profissional, dia_semana=d, folga=d == 6) for d in range(7) if d not in existentes],
            ignore_conflicts=True,
        )
        return cls.objects.filter(profissional=profissional)


class Bloqueio(models.Model):
    """Período sem atendimento: férias, curso, feriado. Sem profissional, fecha o salão."""

    profissional = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bloqueios", null=True, blank=True
    )
    inicio = models.DateTimeField("início")
    fim = models.DateTimeField()
    motivo = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ["inicio"]
        constraints = [
            models.CheckConstraint(condition=models.Q(fim__gt=models.F("inicio")), name="bloqueio_fim_apos_inicio")
        ]

    def __str__(self):
        return self.motivo or "Bloqueio"


class Agendamento(models.Model):
    AGENDADO, CONCLUIDO, CANCELADO, NAO_COMPARECEU = "AGENDADO", "CONCLUIDO", "CANCELADO", "NAO_COMPARECEU"
    STATUS_CHOICES = (
        (AGENDADO, "Agendado"),
        (CONCLUIDO, "Concluído"),
        (CANCELADO, "Cancelado"),
        (NAO_COMPARECEU, "Faltou"),
    )
    OCUPAM_AGENDA = (AGENDADO, CONCLUIDO)

    cliente = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="agendamentos_cliente")
    profissional = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="agendamentos_profissional"
    )
    servico = models.ForeignKey(Servico, on_delete=models.SET_NULL, null=True, verbose_name="serviço")
    # Cópias do momento da reserva: mudar o serviço depois não altera o histórico.
    servico_nome = models.CharField("serviço contratado", max_length=100, blank=True, editable=False)
    preco = models.DecimalField("preço", max_digits=10, decimal_places=2, null=True, blank=True)

    data_hora_inicio = models.DateTimeField("início")
    data_hora_fim = models.DateTimeField("fim", editable=False, blank=True, null=True)
    observacao = models.CharField("recado do cliente", max_length=300, blank=True)
    anotacoes = models.TextField(
        "ficha técnica", blank=True, null=True, help_text="Visível só para o profissional que atendeu."
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=AGENDADO)
    cancelado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    lembrete_em = models.DateTimeField(null=True, blank=True, editable=False)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-data_hora_inicio"]
        indexes = [
            models.Index(fields=["profissional", "data_hora_inicio"], name="agend_prof_inicio_idx"),
            models.Index(fields=["cliente", "data_hora_inicio"], name="agend_cli_inicio_idx"),
            models.Index(fields=["status", "data_hora_inicio"], name="agend_status_inicio_idx"),
        ]

    def __str__(self):
        return f"{self.cliente} - {self.servico_nome} - {timezone.localtime(self.data_hora_inicio):%d/%m/%Y %H:%M}"

    def save(self, *args, **kwargs):
        if self.servico:
            self.servico_nome = self.servico_nome or self.servico.nome
            if self.preco is None:
                self.preco = self.servico.preco
            if not self.data_hora_fim:
                self.data_hora_fim = self.data_hora_inicio + timedelta(minutes=self.servico.duracao_minutos)
        super().save(*args, **kwargs)

    def clean(self):
        """Proteção para edições pelo admin; o site usa apps.agenda.servicos."""
        if not (self.servico_id and self.profissional_id and self.data_hora_inicio):
            return
        if self.servico.profissional_id != self.profissional_id:
            raise ValidationError({"servico": "Este serviço não é oferecido pelo profissional escolhido."})
        fim = self.data_hora_fim or self.data_hora_inicio + timedelta(minutes=self.servico.duracao_minutos)
        if (
            self.status in self.OCUPAM_AGENDA
            and Agendamento.objects.filter(
                profissional_id=self.profissional_id,
                status__in=self.OCUPAM_AGENDA,
                data_hora_inicio__lt=fim,
                data_hora_fim__gt=self.data_hora_inicio,
            )
            .exclude(pk=self.pk)
            .exists()
        ):
            raise ValidationError("O profissional já tem um atendimento neste horário.")

    @property
    def duracao_minutos(self):
        return int((self.data_hora_fim - self.data_hora_inicio).total_seconds() // 60) if self.data_hora_fim else 0

    @property
    def aberto(self):
        return self.status == self.AGENDADO

    @property
    def pode_cancelar(self):
        """O próprio cliente ainda pode cancelar ou remarcar."""
        limite = timedelta(hours=ConfiguracaoSalao.atual().cancelamento_horas)
        return self.aberto and self.data_hora_inicio - timezone.now() > limite

    @property
    def pode_finalizar(self):
        """Dar baixa só a partir do dia do atendimento."""
        return self.aberto and timezone.localdate(self.data_hora_inicio) <= timezone.localdate()

    @property
    def pode_marcar_falta(self):
        return self.aberto and self.data_hora_inicio <= timezone.now()

    @property
    def pode_avaliar(self):
        return self.status == self.CONCLUIDO and not hasattr(self, "avaliacao")


class Avaliacao(models.Model):
    agendamento = models.OneToOneField(Agendamento, on_delete=models.CASCADE, related_name="avaliacao")
    nota = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comentario = models.CharField("comentário", max_length=300, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "avaliação"
        verbose_name_plural = "avaliações"
        ordering = ["-criado_em"]

    def __str__(self):
        return f"{self.nota}/5 - {self.agendamento.profissional}"
