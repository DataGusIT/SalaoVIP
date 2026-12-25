from django.contrib import admin

from .models import Agendamento, Avaliacao, Bloqueio, HorarioTrabalho, Portfolio, Servico


@admin.register(Servico)
class ServicoAdmin(admin.ModelAdmin):
    list_display = ["nome", "profissional", "preco", "duracao_minutos", "ativo"]
    list_filter = ["ativo", "profissional"]
    search_fields = ["nome"]
    list_select_related = ["profissional"]


@admin.register(Agendamento)
class AgendamentoAdmin(admin.ModelAdmin):
    list_display = ["cliente", "profissional", "servico_nome", "data_hora_inicio", "data_hora_fim", "preco", "status"]
    list_filter = ["status", "profissional", "data_hora_inicio"]
    search_fields = ["cliente__first_name", "cliente__last_name", "cliente__email", "servico_nome"]
    list_select_related = ["cliente", "profissional"]
    raw_id_fields = ["cliente"]
    # A ficha técnica é do profissional; aqui ela não aparece.
    exclude = ["anotacoes", "cancelado_por"]

    def get_readonly_fields(self, request, obj=None):
        fixos = ["data_hora_fim", "servico_nome", "lembrete_em"]
        # Para mudar horário ou serviço de uma reserva existente, use o painel.
        return fixos + (["cliente", "profissional", "servico", "data_hora_inicio"] if obj else [])


@admin.register(Bloqueio)
class BloqueioAdmin(admin.ModelAdmin):
    list_display = ["motivo", "profissional", "inicio", "fim"]


@admin.register(Avaliacao)
class AvaliacaoAdmin(admin.ModelAdmin):
    list_display = ["agendamento", "nota", "comentario", "criado_em"]
    list_filter = ["nota"]
    raw_id_fields = ["agendamento"]


@admin.register(HorarioTrabalho)
class HorarioTrabalhoAdmin(admin.ModelAdmin):
    list_display = ["profissional", "dia_semana", "hora_inicio", "hora_fim", "folga"]
    list_filter = ["profissional"]


admin.site.register(Portfolio)
admin.site.site_header = admin.site.site_title = "Salão VIP · Administração"
