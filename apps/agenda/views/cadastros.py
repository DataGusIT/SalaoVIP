from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.contas.models import User
from apps.contas.permissoes import com_profissional, equipe_required

from ..forms import BloqueioForm, HorarioFormSet, PortfolioForm, ServicoForm
from ..models import Agendamento, Bloqueio, HorarioTrabalho, Portfolio, Servico

MAXIMO_FOTOS = 24


def _contexto(request, prof, **extra):
    if request.user.eh_gestor:
        extra["equipe"] = User.objects.profissionais().order_by("first_name", "username")
    return {"prof": prof, **extra}


def _voltar(request, nome, prof_id):
    sufixo = f"?profissional={prof_id}" if request.user.eh_gestor else ""
    return redirect(reverse(nome) + sufixo)


def _meus(request, modelo, pk):
    """Objeto do próprio profissional; o gestor alcança os de qualquer um."""
    qs = modelo.objects.all() if request.user.eh_gestor else modelo.objects.filter(profissional=request.user)
    return get_object_or_404(qs, pk=pk)


@com_profissional
def servicos(request, prof):
    form = ServicoForm(request.POST or None, instance=Servico(profissional=prof))
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Serviço adicionado.")
        return _voltar(request, "agenda:servicos", prof.pk)
    lista = prof.servicos.order_by("-ativo", "nome")
    return render(request, "painel/servicos.html", _contexto(request, prof, form=form, lista=lista))


@equipe_required
def editar_servico(request, pk):
    servico = _meus(request, Servico, pk)
    form = ServicoForm(request.POST or None, instance=servico)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Serviço atualizado.")
        return _voltar(request, "agenda:servicos", servico.profissional_id)
    return render(request, "painel/servico_editar.html", {"form": form, "servico": servico})


@require_POST
@equipe_required
def excluir_servico(request, pk):
    servico = _meus(request, Servico, pk)
    prof_id = servico.profissional_id
    if Agendamento.objects.filter(servico=servico).exists():
        servico.ativo = False
        servico.save(update_fields=["ativo"])
        messages.info(request, "Este serviço já tem atendimentos, então foi desativado em vez de excluído.")
    else:
        servico.delete()
        messages.success(request, "Serviço excluído.")
    return _voltar(request, "agenda:servicos", prof_id)


@com_profissional
def expediente(request, prof):
    semana = HorarioTrabalho.garantir(prof)
    acao = request.POST.get("acao") if request.method == "POST" else None
    formset = HorarioFormSet(request.POST if acao == "expediente" else None, queryset=semana, prefix="dias")
    bloqueio = BloqueioForm(
        request.POST if acao == "bloqueio" else None, gestor=request.user.eh_gestor, instance=Bloqueio()
    )
    if acao == "expediente" and formset.is_valid():
        formset.save()
        messages.success(request, "Expediente salvo.")
        return _voltar(request, "agenda:expediente", prof.pk)
    if acao == "bloqueio" and bloqueio.is_valid():
        novo = bloqueio.save(commit=False)
        novo.profissional = None if bloqueio.cleaned_data.get("salao_todo") else prof
        novo.save()
        afetados = Agendamento.objects.filter(
            status=Agendamento.AGENDADO, data_hora_inicio__lt=novo.fim, data_hora_fim__gt=novo.inicio
        )
        if novo.profissional:
            afetados = afetados.filter(profissional=prof)
        if n := afetados.count():
            messages.warning(
                request,
                f"Bloqueio criado, mas há {n} atendimento(s) já marcado(s) nesse período. Remarque pela agenda.",
            )
        else:
            messages.success(request, "Bloqueio criado.")
        return _voltar(request, "agenda:expediente", prof.pk)
    bloqueios = Bloqueio.objects.filter(Q(profissional=prof) | Q(profissional=None), fim__gte=timezone.now())
    return render(
        request,
        "painel/expediente.html",
        _contexto(request, prof, formset=formset, form=bloqueio, bloqueios=bloqueios),
    )


@require_POST
@equipe_required
def excluir_bloqueio(request, pk):
    # Bloqueios do salão inteiro (sem profissional) só o gestor remove.
    bloqueio = _meus(request, Bloqueio, pk)
    prof_id = bloqueio.profissional_id
    bloqueio.delete()
    messages.success(request, "Bloqueio removido.")
    return _voltar(request, "agenda:expediente", prof_id) if prof_id else redirect("agenda:expediente")


@com_profissional
def portfolio(request, prof):
    form = PortfolioForm(request.POST or None, request.FILES or None, instance=Portfolio(profissional=prof))
    if request.method == "POST":
        if prof.portfolio.count() >= MAXIMO_FOTOS:
            messages.error(request, f"O portfólio comporta {MAXIMO_FOTOS} fotos. Remova uma para adicionar outra.")
            return _voltar(request, "agenda:portfolio", prof.pk)
        if form.is_valid():
            form.save()
            messages.success(request, "Foto publicada.")
            return _voltar(request, "agenda:portfolio", prof.pk)
    return render(request, "painel/portfolio.html", _contexto(request, prof, form=form, fotos=prof.portfolio.all()))


@require_POST
@equipe_required
def excluir_foto(request, pk):
    foto = _meus(request, Portfolio, pk)
    prof_id = foto.profissional_id
    foto.imagem.delete(save=False)
    foto.delete()
    messages.success(request, "Foto removida.")
    return _voltar(request, "agenda:portfolio", prof_id)
