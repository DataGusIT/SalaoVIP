from datetime import date, timedelta
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from apps.contas.models import User
from apps.salao.limites import limitar
from apps.salao.models import ConfiguracaoSalao

from .. import servicos
from ..disponibilidade import horarios_livres, proximos_livres
from ..forms import AvaliacaoForm, InicioForm, ReservaForm
from ..models import Agendamento, Servico

DIAS_POR_PAGINA = 14


def agendar(request):
    """Assistente: profissional, serviço, horário e confirmação.

    Aberto a visitantes; só a confirmação exige conta, e a escolha é mantida.
    """
    if request.method == "POST":
        form = ReservaForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Escolha o serviço e o horário para continuar.")
            return redirect("agenda:agendar")
        dados = form.cleaned_data
        volta = f"{reverse('agenda:agendar')}?" + urlencode(
            {
                "servico": dados["servico"].pk,
                "inicio": timezone.localtime(dados["inicio"]).strftime("%Y-%m-%dT%H:%M"),
                "observacao": dados["observacao"],
            }
        )
        if not request.user.is_authenticated:
            return redirect_to_login(volta)
        try:
            ag = servicos.agendar(cliente=request.user, **dados)
        except servicos.RegraAgenda as erro:
            messages.error(request, str(erro))
            return redirect(f"{reverse('agenda:agendar')}?servico={dados['servico'].pk}")
        messages.success(request, f"Reserva confirmada: {timezone.localtime(ag.data_hora_inicio):%d/%m às %H:%M}.")
        return redirect("contas:inicio" if not request.user.eh_equipe else "agenda:painel")

    equipe = list(User.objects.vitrine())
    proximos_livres(equipe)
    servico = Servico.objects.filter(pk=_inteiro(request.GET.get("servico")), ativo=True).first()
    return render(
        request,
        "publico/agendar.html",
        {
            "equipe": equipe,
            "servico_inicial": servico,
            "prof_inicial": servico.profissional_id if servico else _inteiro(request.GET.get("prof")),
        },
    )


def _inteiro(valor):
    return int(valor) if valor and valor.isdecimal() and len(valor) < 10 else None


@require_GET
@limitar("horarios", 240, 60, metodos=("GET",), json=True)
def horarios(request):
    """Duas semanas de horários livres. ``a_partir`` pagina para frente."""
    servico = (
        Servico.objects.select_related("profissional")
        .filter(pk=_inteiro(request.GET.get("servico")), ativo=True, profissional__is_active=True)
        .first()
    )
    if servico is None:
        return JsonResponse({"erro": "Serviço indisponível."}, status=404)
    hoje = timezone.localdate()
    try:
        de = max(date.fromisoformat(request.GET.get("a_partir", "")), hoje)
    except ValueError:
        de = hoje
    limite = hoje + timedelta(days=ConfiguracaoSalao.atual().janela_dias)
    if de > limite:
        return JsonResponse({"dias": [], "proxima": None})

    # Ao remarcar, o horário atual do próprio cliente não conta como ocupado.
    ignorar = None
    if request.user.is_authenticated and (pk := _inteiro(request.GET.get("remarcar"))):
        ignorar = Agendamento.objects.filter(pk=pk, cliente=request.user).values_list("pk", flat=True).first()

    dias = min(DIAS_POR_PAGINA, (limite - de).days + 1)
    livres = horarios_livres(servico.profissional, servico, de, dias, ignorar)
    proxima = de + timedelta(days=dias)
    return JsonResponse(
        {
            "dias": [
                {"data": dia.isoformat(), "horarios": [timezone.localtime(h).strftime("%H:%M") for h in hs]}
                for dia, hs in livres.items()
            ],
            "proxima": proxima.isoformat() if proxima <= limite else None,
        }
    )


def _meu(request, pk):
    return get_object_or_404(
        Agendamento.objects.select_related("servico", "profissional", "cliente"), pk=pk, cliente=request.user
    )


@login_required
def remarcar(request, pk):
    ag = _meu(request, pk)
    if not (ag.pode_cancelar and ag.servico):
        messages.error(request, "Este horário não pode mais ser remarcado pelo site. Fale com o salão.")
        return redirect("contas:inicio")
    if request.method == "POST":
        form = InicioForm(request.POST)
        if form.is_valid():
            try:
                ag = servicos.remarcar(ag, form.cleaned_data["inicio"], por=request.user)
            except servicos.RegraAgenda as erro:
                messages.error(request, str(erro))
            else:
                messages.success(request, f"Remarcado para {timezone.localtime(ag.data_hora_inicio):%d/%m às %H:%M}.")
                return redirect("contas:inicio")
        else:
            messages.error(request, "Escolha um novo horário.")
        return redirect("agenda:remarcar", pk=pk)
    return render(request, "publico/remarcar.html", {"ag": ag})


@require_POST
@login_required
def cancelar(request, pk):
    try:
        servicos.cancelar(_meu(request, pk), por=request.user)
    except servicos.RegraAgenda as erro:
        messages.error(request, str(erro))
    else:
        messages.success(request, "Horário cancelado.")
    return redirect("contas:inicio")


@require_POST
@login_required
def avaliar(request, pk):
    ag = _meu(request, pk)
    form = AvaliacaoForm(request.POST)
    if ag.pode_avaliar and form.is_valid():
        form.instance.agendamento = ag
        form.save()
        messages.success(request, "Obrigado pela avaliação!")
    else:
        messages.error(request, "Escolha uma nota de 1 a 5.")
    return redirect("contas:inicio")
