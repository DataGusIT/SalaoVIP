from django import forms

from .models import ConfiguracaoSalao


class ConfiguracaoForm(forms.ModelForm):
    class Meta:
        model = ConfiguracaoSalao
        fields = [
            "nome",
            "descricao",
            "telefone",
            "email",
            "endereco",
            "instagram",
            "antecedencia_minutos",
            "janela_dias",
            "cancelamento_horas",
            "intervalo_minutos",
            "max_reservas_cliente",
        ]

    def clean_instagram(self):
        return self.cleaned_data["instagram"].strip().lstrip("@")
