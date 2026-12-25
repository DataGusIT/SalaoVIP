from django.urls import path

from . import views

app_name = "notificacoes"

urlpatterns = [
    path("", views.listar, name="listar"),
    path("marcar-lidas/", views.marcar_lidas, name="marcar_lidas"),
]
