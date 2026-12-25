from django.contrib import messages
from django.db import connection
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from apps.agenda import disponibilidade
from apps.agenda.models import Avaliacao
from apps.contas.models import User
from apps.contas.permissoes import gestor_required

from .forms import ConfiguracaoForm
from .models import ConfiguracaoSalao


def home(request):
    equipe = list(User.objects.vitrine())
    return render(
        request,
        "publico/home.html",
        {"equipe": equipe, "proximos": disponibilidade.proximos_livres(equipe)[:4]},
    )


def profissional(request, pk):
    prof = get_object_or_404(User.objects.vitrine(), pk=pk)
    avaliacoes = (
        Avaliacao.objects.filter(agendamento__profissional=prof)
        .exclude(comentario="")
        .select_related("agendamento__cliente")[:6]
    )
    return render(request, "publico/profissional.html", {"prof": prof, "avaliacoes": avaliacoes})


@gestor_required
def configuracoes(request):
    form = ConfiguracaoForm(request.POST or None, instance=ConfiguracaoSalao.atual())
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Configurações salvas.")
        return redirect("salao:configuracoes")
    return render(request, "painel/configuracoes.html", {"form": form})


def healthz(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return HttpResponse("ok", content_type="text/plain")


def _erro(request, codigo, titulo, mensagem):
    contexto = {"codigo": codigo, "titulo": titulo, "mensagem": mensagem}
    return render(request, "erro.html", contexto, status=codigo)


def erro_403(request, exception=None):
    return _erro(request, 403, "Acesso restrito", "Sua conta não tem permissão para abrir esta página.")


def erro_404(request, exception=None):
    return _erro(request, 404, "Página não encontrada", "O endereço mudou ou nunca existiu.")


def erro_500(request):
    # Sem banco nem context processors: este é o último recurso.
    from django.template.loader import render_to_string

    return HttpResponse(render_to_string("500.html"), status=500)


def erro_csrf(request, reason=""):
    return _erro(request, 403, "Sua sessão expirou", "Volte, recarregue a página e envie o formulário de novo.")
