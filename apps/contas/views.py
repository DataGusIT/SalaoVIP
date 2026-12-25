from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth
from django.contrib.auth.decorators import login_required
from django.contrib.auth.tokens import default_token_generator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.encoding import force_bytes
from django.utils.http import url_has_allowed_host_and_scheme, urlsafe_base64_encode
from django.views.decorators.http import require_POST

from apps.agenda import relatorios
from apps.agenda.models import Agendamento
from apps.notificacoes.servicos import enviar_email
from apps.salao import limites

from .forms import CriarContaForm, EntrarForm, PerfilForm, ProfissionalForm
from .models import User
from .permissoes import gestor_required

QUINZE_MIN = 15 * 60


def _proximo(request, padrao="contas:inicio"):
    """Destino após o login, sem permitir redirecionar para fora do site."""
    destino = request.POST.get("next") or request.GET.get("next") or ""
    if url_has_allowed_host_and_scheme(destino, {request.get_host()}, require_https=request.is_secure()):
        return destino
    return reverse(padrao)


class Entrar(auth.LoginView):
    template_name = "contas/entrar.html"
    authentication_form = EntrarForm
    redirect_authenticated_user = True

    def post(self, request, *args, **kwargs):
        conta = request.POST.get("username", "").strip()
        ip = limites.ip_do_visitante(request)
        # Três travas: a dupla conta+IP (erro comum), a conta (ataque
        # distribuído) e o IP (várias contas testadas do mesmo lugar).
        travas = [("login-par", f"{conta}|{ip}", 5), ("login-conta", conta, 30), ("login-ip", ip, 100)]
        if any(limites.excedeu(*t) for t in travas):
            contexto = self.get_context_data(form=EntrarForm(request), bloqueado=True)
            return self.render_to_response(contexto, status=429)
        form = self.get_form()
        if form.is_valid():
            limites.limpar("login-par", f"{conta}|{ip}")
            return self.form_valid(form)
        for escopo, chave, _ in travas:
            limites.registrar(escopo, chave, QUINZE_MIN)
        return self.form_invalid(form)


@limites.limitar("criar-conta", 20, 60 * 60)
def criar_conta(request):
    if request.user.is_authenticated:
        return redirect("contas:inicio")
    form = CriarContaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        usuario = form.save()
        login(request, usuario, backend=settings.AUTHENTICATION_BACKENDS[0])
        messages.success(request, f"Conta criada. Boas-vindas, {usuario.primeiro_nome}!")
        return redirect(_proximo(request))
    return render(request, "contas/criar_conta.html", {"form": form, "next": request.GET.get("next", "")})


@login_required
def inicio(request):
    """Porta de entrada: a equipe vai ao painel; o cliente vê seus horários."""
    if request.user.eh_equipe:
        return redirect("agenda:painel")
    meus = Agendamento.objects.filter(cliente=request.user).select_related("profissional", "servico", "avaliacao")
    agora = timezone.now()
    futuros = list(meus.filter(status=Agendamento.AGENDADO, data_hora_fim__gte=agora).order_by("data_hora_inicio"))
    historico = meus.exclude(pk__in=[a.pk for a in futuros])[:30]
    return render(
        request,
        "contas/inicio.html",
        {
            "proximo": futuros[0] if futuros else None,
            "futuros": futuros[1:],
            "historico": historico,
            "ritmo": relatorios.ritmo_do_cliente(request.user),
        },
    )


@login_required
def perfil(request):
    form = PerfilForm(request.POST or None, request.FILES or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Perfil atualizado.")
        return redirect("contas:perfil")
    # O form altera request.user em memória mesmo inválido; recarrega para o menu.
    if form.errors:
        request.user.refresh_from_db()
    return render(request, "contas/perfil.html", {"form": form})


@require_POST
@login_required
def remover_foto(request):
    request.user.foto = None
    request.user.save(update_fields=["foto"])
    messages.success(request, "Foto removida.")
    return redirect("contas:perfil")


class TrocarSenha(auth.PasswordChangeView):
    template_name = "contas/trocar_senha.html"
    success_url = reverse_lazy("contas:perfil")

    def form_valid(self, form):
        messages.success(self.request, "Senha alterada. Os outros aparelhos foram desconectados.")
        return super().form_valid(form)


@method_decorator(limites.limitar("recuperar-senha", 10, 60 * 60), name="dispatch")
class RecuperarSenha(auth.PasswordResetView):
    template_name = "contas/recuperar_senha.html"
    email_template_name = "emails/recuperar_senha.txt"
    subject_template_name = "emails/recuperar_senha_assunto.txt"
    success_url = reverse_lazy("contas:entrar")

    def get_context_data(self, **kwargs):
        return super().get_context_data(email_ativo=settings.EMAIL_ATIVO or settings.DEBUG, **kwargs)

    def form_valid(self, form):
        # Mesma resposta exista ou não a conta, para não revelar cadastros.
        messages.success(self.request, "Se houver uma conta com este e-mail, o link chega em instantes.")
        return super().form_valid(form)


# --- Equipe (gestor) ---------------------------------------------------------


def _link_convite(request, usuario):
    uid = urlsafe_base64_encode(force_bytes(usuario.pk))
    token = default_token_generator.make_token(usuario)
    return request.build_absolute_uri(reverse("contas:definir_senha", args=[uid, token]))


def _convidar(request, usuario):
    """Envia o convite e guarda o link para o gestor repassar se preferir."""
    link = _link_convite(request, usuario)
    enviar_email(
        usuario,
        "Seu acesso ao painel do salão",
        f"Olá, {usuario.primeiro_nome}!\n\nCrie sua senha para acessar o painel:\n{link}\n\nO link vale por 24 horas.",
    )
    request.session["convite"] = {"nome": usuario.primeiro_nome, "link": link}


@gestor_required
def equipe(request):
    form = ProfissionalForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        _convidar(request, form.save())
        messages.success(request, "Profissional adicionado à equipe.")
        return redirect("contas:equipe")
    lista = (
        User.objects.filter(tipo=User.CABELEIREIRO)
        .annotate(n_servicos=Count("servicos", filter=Q(servicos__ativo=True)))
        .order_by("-is_active", "first_name", "username")
    )
    return render(
        request, "painel/equipe.html", {"form": form, "lista": lista, "convite": request.session.pop("convite", None)}
    )


@require_POST
@gestor_required
def alternar_profissional(request, pk):
    prof = get_object_or_404(User, pk=pk, tipo=User.CABELEIREIRO)
    if prof.is_active:
        futuros = Agendamento.objects.filter(
            profissional=prof, status=Agendamento.AGENDADO, data_hora_inicio__gte=timezone.now()
        ).count()
        if futuros:
            messages.error(
                request,
                f"{prof.primeiro_nome} ainda tem {futuros} atendimento(s) marcado(s). "
                "Cancele ou remarque antes de desativar.",
            )
            return redirect("contas:equipe")
    prof.is_active = not prof.is_active
    prof.save(update_fields=["is_active"])
    messages.success(request, f"{prof.primeiro_nome} foi {'reativado(a)' if prof.is_active else 'desativado(a)'}.")
    return redirect("contas:equipe")


@require_POST
@gestor_required
def reenviar_convite(request, pk):
    _convidar(request, get_object_or_404(User, pk=pk, tipo=User.CABELEIREIRO, is_active=True))
    return redirect("contas:equipe")
