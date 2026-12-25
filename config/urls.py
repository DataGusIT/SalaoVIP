from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView


def _redir(nome):
    return RedirectView.as_view(pattern_name=nome, query_string=True)


urlpatterns = [
    path("", include("apps.salao.urls")),
    path("", include("apps.contas.urls")),
    path("", include("apps.agenda.urls")),
    path("notificacoes/", include("apps.notificacoes.urls")),
    path(settings.ADMIN_URL, admin.site.urls),
    # Endereços da versão 1: favoritos e links salvos em notificações antigas.
    path("login/", _redir("contas:entrar")),
    path("registro/", _redir("contas:criar_conta")),
    path("perfil/", _redir("contas:perfil")),
    path("agendamento/novo/", _redir("agenda:agendar")),
    path("agendamento/meus-agendamentos/", _redir("contas:inicio")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

handler403 = "apps.salao.views.erro_403"
handler404 = "apps.salao.views.erro_404"
handler500 = "apps.salao.views.erro_500"
