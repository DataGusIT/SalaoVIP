from django.urls import path

from .views import cadastros, cliente, painel

app_name = "agenda"

urlpatterns = [
    # Cliente
    path("agendar/", cliente.agendar, name="agendar"),
    path("agendar/horarios/", cliente.horarios, name="horarios"),
    path("conta/horarios/<int:pk>/remarcar/", cliente.remarcar, name="remarcar"),
    path("conta/horarios/<int:pk>/cancelar/", cliente.cancelar, name="cancelar"),
    path("conta/horarios/<int:pk>/avaliar/", cliente.avaliar, name="avaliar"),
    # Equipe
    path("painel/", painel.inicio, name="painel"),
    path("painel/agenda/", painel.agenda, name="agenda"),
    path("painel/atendimentos/novo/", painel.encaixe, name="encaixe"),
    path("painel/atendimentos/<int:pk>/", painel.atendimento, name="atendimento"),
    path("painel/atendimentos/<int:pk>/<str:acao>/", painel.acao, name="acao"),
    path("painel/clientes/", painel.clientes, name="clientes"),
    path("painel/clientes/buscar/", painel.buscar_clientes, name="buscar_clientes"),
    path("painel/clientes/<int:pk>/", painel.cliente, name="cliente"),
    path("painel/servicos/", cadastros.servicos, name="servicos"),
    path("painel/servicos/<int:pk>/", cadastros.editar_servico, name="editar_servico"),
    path("painel/servicos/<int:pk>/excluir/", cadastros.excluir_servico, name="excluir_servico"),
    path("painel/expediente/", cadastros.expediente, name="expediente"),
    path("painel/bloqueios/<int:pk>/excluir/", cadastros.excluir_bloqueio, name="excluir_bloqueio"),
    path("painel/portfolio/", cadastros.portfolio, name="portfolio"),
    path("painel/portfolio/<int:pk>/excluir/", cadastros.excluir_foto, name="excluir_foto"),
]
