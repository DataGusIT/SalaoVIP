from django.contrib.auth import views as auth
from django.urls import path, reverse_lazy

from . import views
from .forms import RedefinirSenhaForm

app_name = "contas"

urlpatterns = [
    path("entrar/", views.Entrar.as_view(), name="entrar"),
    path("sair/", auth.LogoutView.as_view(), name="sair"),
    path("criar-conta/", views.criar_conta, name="criar_conta"),
    path("conta/", views.inicio, name="inicio"),
    path("conta/perfil/", views.perfil, name="perfil"),
    path("conta/perfil/remover-foto/", views.remover_foto, name="remover_foto"),
    path("conta/senha/", views.TrocarSenha.as_view(), name="trocar_senha"),
    path("senha/recuperar/", views.RecuperarSenha.as_view(form_class=RedefinirSenhaForm), name="recuperar_senha"),
    path(
        "senha/definir/<uidb64>/<token>/",
        auth.PasswordResetConfirmView.as_view(
            template_name="contas/definir_senha.html",
            success_url=reverse_lazy("contas:inicio"),
            post_reset_login=True,
            post_reset_login_backend="apps.contas.backends.EmailOuUsuarioBackend",
        ),
        name="definir_senha",
    ),
    path("painel/equipe/", views.equipe, name="equipe"),
    path("painel/equipe/<int:pk>/alternar/", views.alternar_profissional, name="alternar_profissional"),
    path("painel/equipe/<int:pk>/convite/", views.reenviar_convite, name="reenviar_convite"),
]
