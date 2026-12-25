from datetime import date, datetime, time, timedelta

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Max, Q, Sum
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from apps.contas.models import User
from apps.contas.permissoes import com_profissional, equipe_required

from .. import relatorios, servicos
from ..disponibilidade import AgendaPeriodo
from ..forms import ConcluirForm, EncaixeForm, FichaForm, RemarcarEquipeForm
from ..models import Agendamento, Bloqueio

PX_POR_MINUTO = 1.2


def _visiveis(usuario):
    """Atendimentos que a pessoa pode ver: o gestor vê todos, o profissional só os seus."""
    qs = Agendamento.objects.select_related("cliente", "profissional", "servico")
    return qs if usuario.eh_gestor else qs.filter(profissional=usuario)


def _voltar(request, pk):
    """Volta para a tela que abriu a gaveta, se for um endereço deste site."""
    destino = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(destino, {request.get_host()}, require_https=request.is_secure()):
        return redirect(destino)
    return redirect("agenda:atendimento", pk=pk)


def _data(texto):
    try:
        return date.fromisoformat(texto or "")
    except ValueError:
        return timezone.localdate()


@equipe_required
def inicio(request):
    gestor = request.user.eh_gestor
    base = _visiveis(request.user)
    dias = request.GET.get("periodo", "30")
    dias = dias if dias in relatorios.PERIODOS else "30"
    periodo = relatorios.Periodo.ultimos(int(dias))
    equipe = list(User.objects.profissionais().order_by("first_name", "username")) if gestor else [request.user]

    agora = timezone.now()
    hoje = relatorios.Periodo.ultimos(1)
    do_dia = list(hoje.filtrar(base).exclude(status=Agendamento.CANCELADO).order_by("data_hora_inicio"))
    abertos = [a for a in do_dia if a.aberto]
    desempenho = relatorios.desempenho_equipe(equipe, periodo)
    ocupacoes = [l["ocupacao"] for l in desempenho if l["ocupacao"] is not None]
    pontos = relatorios.serie_faturamento(base, periodo)
    return render(
        request,
        "painel/inicio.html",
        {
            "hoje": timezone.localdate(),
            "do_dia": do_dia,
            "seguinte": next((a for a in abertos if a.data_hora_fim and a.data_hora_fim >= agora), None),
            "previsto_hoje": sum((a.preco or 0) for a in do_dia if a.status != Agendamento.NAO_COMPARECEU),
            # Só o que passou de ontem para trás: hoje ainda está em andamento.
            "pendentes": base.filter(status=Agendamento.AGENDADO, data_hora_inicio__lt=hoje.limites()[0]).order_by(
                "-data_hora_inicio"
            ),
            "periodos": relatorios.PERIODOS,
            "periodo_atual": dias,
            "resumo": relatorios.resumo(base, periodo),
            "ocupacao": round(sum(ocupacoes) / len(ocupacoes)) if ocupacoes else None,
            "grafico": relatorios.grafico(pontos),
            "top_servicos": relatorios.servicos_mais_vendidos(base, periodo),
            "desempenho": desempenho if gestor else None,
            "chamar": relatorios.clientes_para_chamar(base),
        },
    )


# --- Agenda -------------------------------------------------------------------


@com_profissional
def agenda(request, prof):
    dia = _data(request.GET.get("data"))
    gestor = request.user.eh_gestor
    # Grade: na visão do dia o gestor compara a equipe; na semana, uma pessoa por vez.
    semana = request.GET.get("modo") == "semana"
    equipe = list(User.objects.profissionais().order_by("first_name", "username")) if gestor else [prof]
    if semana:
        de = dia - timedelta(days=dia.weekday())
        colunas = [{"prof": prof, "dia": de + timedelta(days=n)} for n in range(7)]
    else:
        de = dia
        colunas = [{"prof": p, "dia": dia} for p in equipe]
    ate = colunas[-1]["dia"]

    ids = {c["prof"].pk for c in colunas}
    expediente = AgendaPeriodo.carregar(ids, de, ate)
    periodo = relatorios.Periodo(de, ate)
    inicio, fim = periodo.limites()
    ags = list(
        periodo.filtrar(_visiveis(request.user).filter(profissional__in=ids))
        .exclude(status=Agendamento.CANCELADO)
        .order_by("data_hora_inicio")
    )
    bloqueios = list(
        Bloqueio.objects.filter(Q(profissional__in=ids) | Q(profissional=None), inicio__lt=fim, fim__gt=inicio)
    )
    for c in colunas:
        c["turnos"] = expediente.turnos(c["prof"].pk, c["dia"])
        c["ags"] = [
            a for a in ags if a.profissional_id == c["prof"].pk and timezone.localdate(a.data_hora_inicio) == c["dia"]
        ]

    # Faixa de horas: a menor que contém todos os expedientes e atendimentos.
    marcos = [m for c in colunas for t in c["turnos"] for m in t]
    marcos += [m for a in ags for m in (a.data_hora_inicio, a.data_hora_fim) if m]
    locais = [timezone.localtime(m) for m in marcos]
    h_ini = min((m.hour for m in locais), default=9)
    h_fim = max((m.hour + (1 if m.minute else 0) for m in locais), default=18)
    h_fim = min(24, max(h_fim, h_ini + 1))

    for c in colunas:
        zero = timezone.make_aware(datetime.combine(c["dia"], time(h_ini)))
        total = (h_fim - h_ini) * 60

        def caixa(i, f, zero=zero, total=total):
            a = max(0, min(total, (i - zero).total_seconds() / 60))
            b = max(0, min(total, (f - zero).total_seconds() / 60))
            return {"topo": round(a * PX_POR_MINUTO), "altura": round((b - a) * PX_POR_MINUTO)}

        final = zero + timedelta(minutes=total)
        fora, cursor = [], zero
        for i, f in c["turnos"]:
            if i > cursor:
                fora.append(caixa(cursor, i))
            cursor = f
        if cursor < final:
            fora.append(caixa(cursor, final))
        c["fora"] = fora
        c["bloqueios"] = [
            {**caixa(b.inicio, b.fim), "b": b}
            for b in bloqueios
            if b.profissional_id in (None, c["prof"].pk) and b.inicio < final and b.fim > zero
        ]
        c["blocos"] = [{**caixa(a.data_hora_inicio, a.data_hora_fim), "a": a} for a in c["ags"] if a.data_hora_fim]
        c["hoje"] = c["dia"] == timezone.localdate()
        agora = timezone.now()
        c["agora"] = caixa(agora, agora)["topo"] if c["hoje"] and zero <= agora <= final else None

    passo = timedelta(days=7 if semana else 1)
    return render(
        request,
        "painel/agenda.html",
        {
            "prof": prof,
            "equipe": equipe,
            "semana": semana,
            "dia": dia,
            "de": de,
            "ate": ate,
            "anterior": dia - passo,
            "seguinte": dia + passo,
            "colunas": colunas,
            "horas": range(h_ini, h_fim),
            "h_ini": h_ini,
            "px_hora": round(60 * PX_POR_MINUTO),
            "altura": round((h_fim - h_ini) * 60 * PX_POR_MINUTO),
            "px_minuto": str(PX_POR_MINUTO),
        },
    )


# --- Atendimento --------------------------------------------------------------


@equipe_required
def atendimento(request, pk):
    ag = get_object_or_404(_visiveis(request.user), pk=pk)
    dono = request.user.pk == ag.profissional_id
    form_ficha = None
    if dono:
        form_ficha = FichaForm(request.POST or None, instance=ag)
        if request.method == "POST" and form_ficha.is_valid():
            form_ficha.save()
            messages.success(request, "Ficha técnica salva.")
            return _voltar(request, pk)
    anteriores = Agendamento.objects.filter(
        cliente=ag.cliente,
        profissional=ag.profissional,
        status=Agendamento.CONCLUIDO,
        data_hora_inicio__lt=ag.data_hora_inicio,
    )[:5]
    local = timezone.localtime(ag.data_hora_inicio)
    return render(
        request,
        "painel/atendimento.html",
        {
            "ag": ag,
            "dono": dono,
            "form_ficha": form_ficha,
            "form_remarcar": RemarcarEquipeForm(initial={"data": local.date(), "hora": local.time()}),
            "anteriores": anteriores,
            "faltas": Agendamento.objects.filter(cliente=ag.cliente, status=Agendamento.NAO_COMPARECEU).count(),
            "lembrete": (
                f"Olá, {ag.cliente.primeiro_nome}! Passando para lembrar do seu horário: {ag.servico_nome} com "
                f"{ag.profissional.primeiro_nome}, {local:%d/%m às %H:%M}. Posso confirmar?"
            ),
        },
    )


@require_POST
@equipe_required
def acao(request, pk, acao):
    ag = get_object_or_404(_visiveis(request.user), pk=pk)
    try:
        if acao == "concluir":
            form = ConcluirForm(request.POST)
            if not form.is_valid():
                raise servicos.RegraAgenda("Informe um valor válido para concluir.")
            servicos.concluir(ag, preco=form.cleaned_data["preco"])
            aviso = "Atendimento concluído."
        elif acao == "falta":
            servicos.marcar_falta(ag)
            aviso = "Falta registrada."
        elif acao == "cancelar":
            servicos.cancelar(ag, por=request.user)
            aviso = "Atendimento cancelado e cliente avisado."
        elif acao == "remarcar":
            form = RemarcarEquipeForm(request.POST)
            if not form.is_valid():
                raise servicos.RegraAgenda("Informe a nova data e hora.")
            servicos.remarcar(ag, form.inicio, por=request.user)
            aviso = "Atendimento remarcado e cliente avisado."
        else:
            raise Http404
    except servicos.RegraAgenda as erro:
        messages.error(request, str(erro))
    else:
        messages.success(request, aviso)
    return _voltar(request, pk)


@com_profissional
def encaixe(request, prof):
    inicial = {
        "data": _data(request.GET.get("data")),
        "hora": request.GET.get("hora", ""),
        "cliente": request.GET.get("cliente") if request.GET.get("cliente", "").isdecimal() else None,
    }
    form = EncaixeForm(request.POST or None, profissional=prof, initial=inicial)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        novo = not d["cliente"]
        cliente = form.obter_cliente()
        try:
            ag = servicos.agendar(
                cliente=cliente, servico=d["servico"], inicio=d["inicio"], observacao=d["observacao"], por=request.user
            )
        except servicos.RegraAgenda as erro:
            if novo:
                cliente.delete()  # não deixa cadastro órfão de uma reserva recusada
            form.add_error(None, str(erro))
        else:
            messages.success(request, "Atendimento marcado.")
            return redirect(f"{reverse('agenda:agenda')}?data={timezone.localdate(ag.data_hora_inicio)}")
    escolhido = form["cliente"].value()
    try:
        escolhido = form.fields["cliente"].clean(escolhido) if escolhido else None
    except ValidationError:
        escolhido = None
    contexto = {"form": form, "prof": prof, "cliente": escolhido}
    if request.user.eh_gestor:
        contexto["equipe"] = User.objects.profissionais().order_by("first_name", "username")
    return render(request, "painel/encaixe.html", contexto)


# --- Clientes -----------------------------------------------------------------


@require_GET
@equipe_required
def buscar_clientes(request):
    termo = request.GET.get("q", "").strip()
    if len(termo) < 2:
        return JsonResponse({"clientes": []})
    achados = User.objects.clientes().filter(is_active=True).buscar(termo).order_by("first_name")[:8]
    return JsonResponse(
        {"clientes": [{"id": c.pk, "nome": c.nome_exibicao, "telefone": c.telefone or ""} for c in achados]}
    )


@equipe_required
def clientes(request):
    """O gestor vê todos os clientes; o profissional, só quem já marcou com ele."""
    escopo = Q() if request.user.eh_gestor else Q(agendamentos_cliente__profissional=request.user)
    concluidos = escopo & Q(agendamentos_cliente__status=Agendamento.CONCLUIDO)
    qs = User.objects.clientes()
    if not request.user.eh_gestor:
        qs = qs.filter(pk__in=Agendamento.objects.filter(profissional=request.user).values("cliente"))
    termo = request.GET.get("q", "").strip()
    if termo:
        qs = qs.buscar(termo)
    qs = qs.annotate(
        visitas=Count("agendamentos_cliente", filter=concluidos),
        gasto=Sum("agendamentos_cliente__preco", filter=concluidos),
        ultima=Max("agendamentos_cliente__data_hora_inicio", filter=concluidos),
        faltas=Count(
            "agendamentos_cliente", filter=escopo & Q(agendamentos_cliente__status=Agendamento.NAO_COMPARECEU)
        ),
    ).order_by("first_name", "last_name", "username")
    pagina = Paginator(qs, 25).get_page(request.GET.get("pagina"))
    return render(request, "painel/clientes.html", {"pagina": pagina, "termo": termo})


@equipe_required
def cliente(request, pk):
    ags = _visiveis(request.user).filter(cliente=pk)
    pessoa = get_object_or_404(User.objects.clientes(), pk=pk)
    if not request.user.eh_gestor and not ags.exists():
        raise Http404
    totais = ags.aggregate(
        visitas=Count("pk", filter=relatorios.CONCLUIDO),
        gasto=Sum("preco", filter=relatorios.CONCLUIDO),
        faltas=Count("pk", filter=relatorios.FALTA),
    )
    return render(
        request,
        "painel/cliente.html",
        {"pessoa": pessoa, "totais": totais, "ritmo": relatorios.ritmo_do_cliente(pessoa), "ags": ags[:50]},
    )
