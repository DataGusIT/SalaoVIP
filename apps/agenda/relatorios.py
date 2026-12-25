"""Indicadores do painel. Tudo calculado no banco, sem carregar a agenda inteira."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from django.db.models import Avg, Count, Exists, F, Max, Min, OuterRef, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from .disponibilidade import AgendaPeriodo
from .models import Agendamento, Avaliacao

CONCLUIDO = Q(status=Agendamento.CONCLUIDO)
FALTA = Q(status=Agendamento.NAO_COMPARECEU)
PERIODOS = {"7": "7 dias", "30": "30 dias", "90": "90 dias"}


@dataclass(frozen=True)
class Periodo:
    de: date
    ate: date

    @classmethod
    def ultimos(cls, dias):
        hoje = timezone.localdate()
        return cls(hoje - timedelta(days=dias - 1), hoje)

    @property
    def dias(self):
        return (self.ate - self.de).days + 1

    def anterior(self):
        return Periodo(self.de - timedelta(days=self.dias), self.de - timedelta(days=1))

    def limites(self):
        meia_noite = datetime.min.time()
        return (
            timezone.make_aware(datetime.combine(self.de, meia_noite)),
            timezone.make_aware(datetime.combine(self.ate + timedelta(days=1), meia_noite)),
        )

    def filtrar(self, qs):
        inicio, fim = self.limites()
        return qs.filter(data_hora_inicio__gte=inicio, data_hora_inicio__lt=fim)


def _variacao(atual, antes):
    return round((float(atual) - float(antes)) / float(antes) * 100) if antes else None


def _totais(qs):
    t = qs.aggregate(
        faturamento=Sum("preco", filter=CONCLUIDO),
        concluidos=Count("pk", filter=CONCLUIDO),
        faltas=Count("pk", filter=FALTA),
        clientes=Count("cliente", filter=CONCLUIDO, distinct=True),
    )
    t["faturamento"] = t["faturamento"] or 0
    t["ticket"] = t["faturamento"] / t["concluidos"] if t["concluidos"] else 0
    encerrados = t["concluidos"] + t["faltas"]
    t["taxa_falta"] = round(t["faltas"] / encerrados * 100) if encerrados else 0
    return t


def resumo(qs, periodo):
    """Totais do período com a variação sobre o período anterior de mesmo tamanho."""
    atual, antes = _totais(periodo.filtrar(qs)), _totais(periodo.anterior().filtrar(qs))
    atual["variacao"] = {c: _variacao(atual[c], antes[c]) for c in ("faturamento", "concluidos", "ticket")}
    return atual


def serie_faturamento(qs, periodo):
    """Faturamento por dia, ou por semana quando o período é longo."""
    por_dia = {
        l["dia"]: l
        for l in periodo.filtrar(qs)
        .filter(CONCLUIDO)
        .annotate(dia=TruncDate("data_hora_inicio"))
        .values("dia")
        .annotate(total=Sum("preco"), n=Count("pk"))
        .order_by("dia")
    }
    passo = 7 if periodo.dias > 45 else 1
    pontos, dia = [], periodo.de
    while dia <= periodo.ate:
        fim = min(dia + timedelta(days=passo - 1), periodo.ate)
        faixa = [por_dia.get(dia + timedelta(days=n)) for n in range((fim - dia).days + 1)]
        pontos.append(
            {
                "de": dia,
                "ate": fim,
                "total": sum((f["total"] or 0) for f in faixa if f),
                "n": sum(f["n"] for f in faixa if f),
            }
        )
        dia = fim + timedelta(days=1)
    return pontos


def _teto_redondo(valor):
    """Topo do eixo: o próximo número 'bonito' acima do máximo."""
    if valor <= 0:
        return 100
    base = 10 ** (len(str(int(valor))) - 1)
    for m in (1, 1.5, 2, 3, 4, 5, 6, 8, 10):
        if valor <= base * m:
            return int(base * m) or 1
    return int(valor)


def grafico(pontos, largura=720, altura=200):
    """Geometria das barras para o SVG do painel."""
    topo = _teto_redondo(max((float(p["total"]) for p in pontos), default=0))
    margem_esq, util = 52, largura - 52
    passo = util / max(len(pontos), 1)
    barra = min(24, max(4, passo - 2))
    a_cada = max(1, -(-len(pontos) // 8))
    barras = []
    for i, p in enumerate(pontos):
        h = float(p["total"]) / topo * altura
        x = margem_esq + i * passo
        cx, w, r = x + (passo - barra) / 2, barra, min(4, h, barra / 2)
        base = altura
        # Topo arredondado, base reta sobre o eixo.
        caminho = (
            f"M{cx:.1f},{base}V{base - h + r:.1f}Q{cx:.1f},{base - h:.1f} {cx + r:.1f},{base - h:.1f}"
            f"H{cx + w - r:.1f}Q{cx + w:.1f},{base - h:.1f} {cx + w:.1f},{base - h + r:.1f}V{base}Z"
            if h > 0
            else ""
        )
        barras.append(
            {
                **p,
                "x": f"{x:.1f}",
                "w": f"{passo:.1f}",
                "meio": f"{x + passo / 2:.1f}",
                "d": caminho,
                "rotulo": i % a_cada == 0,
            }
        )
    linhas = [{"y": altura - altura * f, "valor": topo * f} for f in (0, 0.5, 1)]
    return {"barras": barras, "linhas": linhas, "largura": largura, "altura": altura, "x0": margem_esq}


def ocupacao(prof_ids, periodo):
    """{profissional: % do tempo de trabalho preenchido}; None se não houve expediente."""
    prof_ids = list(prof_ids)
    agenda = AgendaPeriodo.carregar(prof_ids, periodo.de, periodo.ate)
    inicio, fim = periodo.limites()
    usados = defaultdict(float)
    for pk, i, f in Agendamento.objects.filter(
        profissional__in=prof_ids,
        status__in=Agendamento.OCUPAM_AGENDA,
        data_hora_inicio__gte=inicio,
        data_hora_inicio__lt=fim,
    ).values_list("profissional_id", "data_hora_inicio", "data_hora_fim"):
        usados[pk] += (f - i).total_seconds()
    resultado = {}
    for pk in prof_ids:
        total = sum(
            (f - i).total_seconds()
            for n in range(periodo.dias)
            for i, f in agenda.turnos(pk, periodo.de + timedelta(days=n))
        )
        resultado[pk] = min(100, round(usados[pk] / total * 100)) if total else None
    return resultado


def servicos_mais_vendidos(qs, periodo, limite=5):
    linhas = list(
        periodo.filtrar(qs)
        .filter(CONCLUIDO)
        .values("servico_nome")
        .annotate(n=Count("pk"), total=Sum("preco"))
        .order_by("-total", "servico_nome")[:limite]
    )
    maior = max((l["total"] or 0 for l in linhas), default=0)
    for l in linhas:
        l["parte"] = round(float(l["total"] or 0) / float(maior) * 100) if maior else 0
    return linhas


def desempenho_equipe(equipe, periodo):
    ids = [p.pk for p in equipe]
    qs = periodo.filtrar(Agendamento.objects.filter(profissional__in=ids))
    totais = {
        l["profissional"]: l
        for l in qs.values("profissional")
        .annotate(
            n=Count("pk", filter=CONCLUIDO), total=Sum("preco", filter=CONCLUIDO), faltas=Count("pk", filter=FALTA)
        )
        .order_by()
    }
    notas = dict(
        Avaliacao.objects.filter(agendamento__profissional__in=ids)
        .values_list("agendamento__profissional")
        .annotate(m=Avg("nota"))
        .order_by()
    )
    ocup = ocupacao(ids, periodo)
    linhas = [
        {
            "prof": p,
            "n": totais.get(p.pk, {}).get("n", 0),
            "total": totais.get(p.pk, {}).get("total") or 0,
            "ocupacao": ocup[p.pk],
            "nota": notas.get(p.pk),
        }
        for p in equipe
    ]
    return sorted(linhas, key=lambda l: -l["total"])


# --- Ritmo de retorno ---------------------------------------------------------

RETORNO_PADRAO = 30  # dias, para quem veio só uma vez


def _intervalo(primeira, ultima, visitas):
    if visitas < 2:
        return RETORNO_PADRAO
    return max(7, round((ultima - primeira).total_seconds() / 86400 / (visitas - 1)))


def clientes_para_chamar(qs, limite=5):
    """Clientes que passaram do próprio ritmo de retorno e não têm horário marcado.

    Cada cliente é comparado com o próprio histórico: quem vem toda semana
    aparece cedo; quem vem a cada dois meses não incomoda antes da hora.
    """
    agora = timezone.now()
    futuro = Agendamento.objects.filter(
        cliente=OuterRef("cliente"), status=Agendamento.AGENDADO, data_hora_inicio__gte=agora
    )
    linhas = (
        qs.filter(CONCLUIDO, cliente__is_active=True)
        .exclude(Exists(futuro))
        .values(
            "cliente", nome=F("cliente__first_name"), usuario=F("cliente__username"), telefone=F("cliente__telefone")
        )
        .annotate(
            primeira=Min("data_hora_inicio"), ultima=Max("data_hora_inicio"), visitas=Count("pk"), gasto=Sum("preco")
        )
        # Depois de seis meses o cliente provavelmente já trocou de salão.
        .filter(ultima__lt=agora - timedelta(days=10), ultima__gte=agora - timedelta(days=180))
        .order_by("-gasto")
    )
    achados = []
    for l in linhas:
        ritmo, ausente = _intervalo(l["primeira"], l["ultima"], l["visitas"]), (agora - l["ultima"]).days
        if ausente > ritmo * 1.3:
            achados.append({**l, "nome": l["nome"] or l["usuario"], "ritmo": ritmo, "ausente": ausente})
            if len(achados) == limite:
                break
    return achados


def ritmo_do_cliente(cliente):
    """Sugestão de retorno para o próprio cliente, baseada na última visita."""
    visitas = Agendamento.objects.filter(CONCLUIDO, cliente=cliente)
    d = visitas.aggregate(primeira=Min("data_hora_inicio"), ultima=Max("data_hora_inicio"), n=Count("pk"))
    if d["n"] < 2:
        return None
    ultimo = visitas.select_related("servico", "profissional").first()
    if not (ultimo.servico and ultimo.servico.ativo and ultimo.profissional.is_active):
        return None
    ritmo = _intervalo(d["primeira"], d["ultima"], d["n"])
    return {"dias": ritmo, "ausente": (timezone.now() - d["ultima"]).days, "ultimo": ultimo}
