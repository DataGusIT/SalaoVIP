"""Casos de uso da agenda. Views, admin e comandos passam por aqui."""

from datetime import timedelta

from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.contas.models import User
from apps.notificacoes.servicos import notificar
from apps.salao.models import ConfiguracaoSalao

from .disponibilidade import horarios_livres
from .models import Agendamento


class RegraAgenda(Exception):
    """Operação recusada por uma regra de negócio. A mensagem vai para a tela."""


def _quando(momento):
    return f"{timezone.localtime(momento):%d/%m às %H:%M}"


def _travar(*usuarios):
    """Serializa as reservas que envolvem estas pessoas (evita overbooking).

    A ordem fixa por pk impede deadlock. No SQLite quem serializa é o modo
    IMMEDIATE configurado em settings.
    """
    ids = {u.pk for u in usuarios}
    return list(User.objects.select_for_update().filter(pk__in=ids).order_by("pk"))


def _sobrepostos(inicio, fim, ignorar=None, **filtro):
    return Agendamento.objects.filter(
        status__in=Agendamento.OCUPAM_AGENDA, data_hora_inicio__lt=fim, data_hora_fim__gt=inicio, **filtro
    ).exclude(pk=ignorar)


def _validar_horario(profissional, servico, inicio, por_equipe, ignorar=None):
    fim = inicio + timedelta(minutes=servico.duracao_minutos)
    if por_equipe:
        # Encaixe: a equipe pode sair da grade e do expediente, nunca sobrepor.
        if timezone.localdate(inicio) < timezone.localdate():
            raise RegraAgenda("Escolha hoje ou uma data futura.")
        if _sobrepostos(inicio, fim, ignorar, profissional=profissional).exists():
            raise RegraAgenda("Já existe um atendimento neste horário.")
    else:
        dia = timezone.localdate(inicio)
        if inicio not in horarios_livres(profissional, servico, dia, ignorar=ignorar)[dia]:
            raise RegraAgenda("Este horário acabou de ficar indisponível. Escolha outro, por favor.")
    return fim


@transaction.atomic
def agendar(*, cliente, servico, inicio, observacao="", por=None):
    """Cria a reserva. ``por`` é quem está marcando (padrão: o próprio cliente)."""
    por = por or cliente
    por_equipe = por.pk != cliente.pk
    profissional = servico.profissional
    _travar(cliente, profissional)

    if not servico.ativo or not profissional.is_active:
        raise RegraAgenda("Este serviço não está disponível no momento.")
    if cliente.pk == profissional.pk:
        raise RegraAgenda("Não dá para agendar com você mesmo.")

    fim = _validar_horario(profissional, servico, inicio, por_equipe)
    if not por_equipe:
        ativos = Agendamento.objects.filter(
            cliente=cliente, status=Agendamento.AGENDADO, data_hora_inicio__gte=timezone.now()
        ).count()
        maximo = ConfiguracaoSalao.atual().max_reservas_cliente
        if ativos >= maximo:
            raise RegraAgenda(f"O limite é de {maximo} horários marcados ao mesmo tempo. Você tem {ativos}.")
        if _sobrepostos(inicio, fim, cliente=cliente).exists():
            raise RegraAgenda("Você já tem outro atendimento neste mesmo horário.")

    ag = Agendamento.objects.create(
        cliente=cliente,
        profissional=profissional,
        servico=servico,
        data_hora_inicio=inicio,
        data_hora_fim=fim,
        observacao=observacao.strip(),
    )
    if por.pk != profissional.pk:
        notificar(
            profissional,
            f"{cliente.nome_exibicao} marcou {ag.servico_nome} para {_quando(inicio)}.",
            reverse("agenda:atendimento", args=[ag.pk]),
            email_assunto="Novo agendamento",
        )
    notificar(
        cliente,
        f"{ag.servico_nome} com {profissional.primeiro_nome} confirmado para {_quando(inicio)}.",
        reverse("contas:inicio"),
        email_assunto="Seu horário está confirmado",
    )
    return ag


def _recarregar(ag):
    """Relê com trava: outra pessoa pode ter mudado o status nesse meio tempo."""
    return Agendamento.objects.select_for_update().get(pk=ag.pk)


def _avisar_outra_parte(ag, por, texto, assunto):
    if por.pk != ag.cliente_id:
        notificar(ag.cliente, texto, reverse("contas:inicio"), email_assunto=assunto)
    if por.pk != ag.profissional_id:
        notificar(ag.profissional, texto, reverse("agenda:atendimento", args=[ag.pk]), email_assunto=assunto)


@transaction.atomic
def remarcar(ag, inicio, *, por):
    _travar(ag.cliente, ag.profissional)
    ag = _recarregar(ag)
    por_equipe = por.pk != ag.cliente_id
    if not ag.aberto:
        raise RegraAgenda("Só dá para remarcar um atendimento em aberto.")
    if not por_equipe and not ag.pode_cancelar:
        raise RegraAgenda("O prazo para remarcar já passou. Fale com o salão.")
    if ag.servico is None:
        raise RegraAgenda("Este serviço não existe mais. Cancele e faça uma nova reserva.")
    if not ag.profissional.is_active:
        raise RegraAgenda("Este profissional não está mais atendendo. Cancele e escolha outro.")
    antes = _quando(ag.data_hora_inicio)
    fim = _validar_horario(ag.profissional, ag.servico, inicio, por_equipe, ignorar=ag.pk)
    if not por_equipe and _sobrepostos(inicio, fim, ag.pk, cliente=ag.cliente).exists():
        raise RegraAgenda("Você já tem outro atendimento neste mesmo horário.")
    ag.data_hora_inicio, ag.data_hora_fim, ag.lembrete_em = inicio, fim, None
    ag.save()
    texto = f"{ag.servico_nome} de {antes} foi remarcado para {_quando(inicio)}."
    _avisar_outra_parte(ag, por, texto, "Horário remarcado")
    return ag


@transaction.atomic
def cancelar(ag, *, por):
    ag = _recarregar(ag)
    if not ag.aberto:
        raise RegraAgenda("Este atendimento já foi encerrado.")
    if por.pk == ag.cliente_id and not ag.pode_cancelar:
        raise RegraAgenda("O prazo para cancelar pelo site já passou. Fale com o salão.")
    ag.status, ag.cancelado_por = Agendamento.CANCELADO, por
    ag.save()
    texto = f"{ag.servico_nome} de {_quando(ag.data_hora_inicio)} foi cancelado por {por.primeiro_nome}."
    _avisar_outra_parte(ag, por, texto, "Horário cancelado")
    return ag


@transaction.atomic
def concluir(ag, *, preco=None):
    ag = _recarregar(ag)
    if not ag.pode_finalizar:
        raise RegraAgenda("Só dá para concluir um atendimento em aberto, a partir do dia marcado.")
    ag.status = Agendamento.CONCLUIDO
    if preco is not None:
        ag.preco = preco
    ag.save()
    notificar(
        ag.cliente,
        f"Como foi {ag.servico_nome} com {ag.profissional.primeiro_nome}? Conte em uma nota.",
        reverse("contas:inicio"),
    )
    return ag


@transaction.atomic
def marcar_falta(ag):
    ag = _recarregar(ag)
    if not ag.pode_marcar_falta:
        raise RegraAgenda("Só dá para registrar falta depois do horário marcado.")
    ag.status = Agendamento.NAO_COMPARECEU
    ag.save()
    return ag


def enviar_lembretes(horas=24):
    """Avisa quem tem horário nas próximas ``horas``. Pode rodar várias vezes."""
    agora = timezone.now()
    pendentes = Agendamento.objects.filter(
        status=Agendamento.AGENDADO,
        lembrete_em=None,
        data_hora_inicio__gt=agora,
        data_hora_inicio__lte=agora + timedelta(hours=horas),
    ).values_list("pk", flat=True)
    enviados = 0
    for pk in list(pendentes):
        with transaction.atomic():
            # O update condicional garante um único aviso mesmo com execuções paralelas.
            if not Agendamento.objects.filter(pk=pk, lembrete_em=None).update(lembrete_em=agora):
                continue
            ag = Agendamento.objects.select_related("cliente", "profissional").get(pk=pk)
            notificar(
                ag.cliente,
                f"Lembrete: {ag.servico_nome} com {ag.profissional.primeiro_nome}, {_quando(ag.data_hora_inicio)}.",
                reverse("contas:inicio"),
                email_assunto="Lembrete do seu horário",
            )
            enviados += 1
    return enviados
