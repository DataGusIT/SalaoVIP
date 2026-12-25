from django.contrib import admin

from .models import ConfiguracaoSalao


@admin.register(ConfiguracaoSalao)
class ConfiguracaoSalaoAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not ConfiguracaoSalao.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
