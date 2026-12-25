from django.urls import path

from . import views

app_name = "salao"

urlpatterns = [
    path("", views.home, name="home"),
    path("equipe/<int:pk>/", views.profissional, name="profissional"),
    path("painel/configuracoes/", views.configuracoes, name="configuracoes"),
    path("healthz", views.healthz, name="healthz"),
]
