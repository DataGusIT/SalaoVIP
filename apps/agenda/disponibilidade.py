"""Cálculo de horários livres.

É a única fonte de verdade: a tela que oferece horários e a reserva que os
confirma usam a mesma função, então nunca discordam entre si.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from django.db.models import Q
from django.utils import timezone

from apps.salao.models import ConfiguracaoSalao

from .models import Agendamento, Bloqueio, HorarioTrabalho

CINCO_MIN = timedelta(minutes=5)


def _aware(dia, hora):
    return timezone.make_aware(datetime.combine(dia, hora))


def _arredondar(momento):
    """Sobe para o próximo múltiplo de 5 minutos, para não oferecer 10h07."""
    momento = momento.replace(second=0, microsecond=0) + (
        timedelta(minutes=1) if momento.second or momento.microsecond else timedelta()
    )
    resto = momento.minute % 5
    return momento + timedelta(minutes=5 - resto) if resto else momento


@dataclass
class AgendaPeriodo:
    """Expediente e ocupações de vários profissionais num intervalo de dias."""

    expediente: dict
    ocupados: dict

    @classmethod
    def carregar(cls, prof_ids, de: date, ate: date, ignorar=None):
        prof_ids = list(prof_ids)
        inicio, fim = _aware(de, datetime.min.time()), _aware(ate + timedelta(days=1), datetime.min.time())
        expediente = {
            (h.profissional_id, h.dia_semana): h for h in HorarioTrabalho.objects.filter(profissional__in=prof_ids)
        }
        ocupados = {pk: [] for pk in prof_ids}
        agendamentos = Agendamento.objects.filter(
            profissional__in=prof_ids,
            status__in=Agendamento.OCUPAM_AGENDA,
            data_hora_inicio__lt=fim,
            data_hora_fim__gt=inicio,
        ).exclude(pk=ignorar)
        for pk, i, f in agendamentos.values_list("profissional_id", "data_hora_inicio", "data_hora_fim"):
            ocupados[pk].append((i, f))
        bloqueios = Bloqueio.objects.filter(
            Q(profissional__in=prof_ids) | Q(profissional=None), inicio__lt=fim, fim__gt=inicio
        )
        for b in bloqueios:
            for pk in [b.profissional_id] if b.profissional_id else prof_ids:
                ocupados[pk].append((b.inicio, b.fim))
        return cls(expediente, ocupados)

    def turnos(self, prof_id, dia):
        horario = self.expediente.get((prof_id, dia.weekday()))
        return [(_aware(dia, i), _aware(dia, f)) for i, f in horario.turnos()] if horario else []

    def livres(self, prof_id, dia, minutos, passo, minimo):
        """Inícios possíveis no dia.

        Além da grade fixa, oferece o instante em que cada compromisso termina:
        isso cola os atendimentos e evita buracos que ninguém consegue usar.
        """
        duracao, passo = timedelta(minutes=minutos), timedelta(minutes=passo)
        ocupados = self.ocupados.get(prof_id, [])
        encontrados = set()
        for inicio, fim in self.turnos(prof_id, dia):
            candidatos = {_arredondar(timezone.localtime(f)) for _, f in ocupados if inicio < f < fim}
            momento = inicio
            while momento < fim:
                candidatos.add(momento)
                momento += passo
            for c in candidatos:
                termino = c + duracao
                if c >= minimo and termino <= fim and not any(c < f and termino > i for i, f in ocupados):
                    encontrados.add(c)
        return sorted(encontrados)


def horarios_livres(profissional, servico, de, dias=1, ignorar=None):
    """{dia: [inícios]} respeitando antecedência mínima e janela da agenda."""
    regras = ConfiguracaoSalao.atual()
    hoje = timezone.localdate()
    limite = hoje + timedelta(days=regras.janela_dias)
    minimo = timezone.now() + timedelta(minutes=regras.antecedencia_minutos)
    lista = [de + timedelta(days=n) for n in range(dias)]
    agenda = AgendaPeriodo.carregar([profissional.pk], lista[0], lista[-1], ignorar)
    return {
        dia: agenda.livres(profissional.pk, dia, servico.duracao_minutos, regras.intervalo_minutos, minimo)
        if hoje <= dia <= limite
        else []
        for dia in lista
    }


def proximos_livres(equipe, dias=7):
    """Primeiro horário livre de cada profissional, do mais próximo ao mais distante.

    Espera usuários vindos de ``User.objects.vitrine()``. Usa o serviço mais
    curto de cada um, que é o que cabe primeiro.
    """
    regras = ConfiguracaoSalao.atual()
    hoje = timezone.localdate()
    minimo = timezone.now() + timedelta(minutes=regras.antecedencia_minutos)
    dias = min(dias, regras.janela_dias + 1)
    agenda = AgendaPeriodo.carregar([p.pk for p in equipe], hoje, hoje + timedelta(days=dias - 1))
    achados = []
    for prof in equipe:
        servico = min(prof.servicos_ativos, key=lambda s: s.duracao_minutos)
        for n in range(dias):
            dia = hoje + timedelta(days=n)
            livres = agenda.livres(prof.pk, dia, servico.duracao_minutos, regras.intervalo_minutos, minimo)
            if livres:
                prof.proximo_livre = livres[0]
                achados.append({"prof": prof, "servico": servico, "inicio": livres[0]})
                break
    return sorted(achados, key=lambda a: a["inicio"])
