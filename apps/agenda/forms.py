from datetime import datetime, time, timedelta

from django import forms
from django.forms import modelformset_factory
from django.utils import timezone

from apps.contas.forms import _telefone, gerar_username, validar_telefone
from apps.contas.models import User
from apps.salao.imagens import ImagemSeguraField

from .models import Agendamento, Avaliacao, Bloqueio, HorarioTrabalho, Portfolio, Servico


def _data(**attrs):
    return forms.DateInput(format="%Y-%m-%d", attrs={"type": "date", **attrs})


def _hora(**attrs):
    return forms.TimeInput(format="%H:%M", attrs={"type": "time", **attrs})


class ReservaForm(forms.Form):
    """Dados que o assistente de agendamento envia."""

    servico = forms.ModelChoiceField(
        Servico.objects.filter(
            ativo=True, profissional__is_active=True, profissional__tipo=User.CABELEIREIRO
        ).select_related("profissional")
    )
    inicio = forms.DateTimeField(input_formats=["%Y-%m-%dT%H:%M"])
    observacao = forms.CharField(max_length=300, required=False)


class InicioForm(forms.Form):
    inicio = forms.DateTimeField(input_formats=["%Y-%m-%dT%H:%M"])


class EncaixeForm(forms.Form):
    """Atendimento marcado pela equipe: cliente já cadastrado ou novo."""

    cliente = forms.ModelChoiceField(User.objects.none(), required=False, widget=forms.HiddenInput)
    nome = forms.CharField(label="Nome do cliente", max_length=120, required=False)
    telefone = _telefone(required=False)
    servico = forms.ModelChoiceField(Servico.objects.none(), label="Serviço", empty_label="Escolha o serviço")
    data = forms.DateField(label="Data", widget=_data())
    hora = forms.TimeField(label="Hora", widget=_hora(step="300"))
    observacao = forms.CharField(label="Observação", max_length=300, required=False)

    def __init__(self, *args, profissional, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["cliente"].queryset = User.objects.clientes().filter(is_active=True)
        self.fields["servico"].queryset = profissional.servicos.filter(ativo=True)
        # Obrigatório só quando nenhum cadastrado foi escolhido: não é "opcional".
        self.fields["nome"].condicional = True
        self.fields["servico"].label_from_instance = lambda s: f"{s.nome} · {s.duracao_minutos} min"

    def clean(self):
        dados = super().clean()
        if not dados.get("cliente"):
            if not dados.get("nome"):
                self.add_error("nome", "Busque um cliente ou informe o nome de um novo.")
            if dados.get("telefone"):
                try:
                    dados["telefone"] = validar_telefone(dados["telefone"])
                except forms.ValidationError as erro:
                    self.add_error("telefone", erro)
        if dados.get("data") and dados.get("hora"):
            dados["inicio"] = timezone.make_aware(datetime.combine(dados["data"], dados["hora"]))
        return dados

    def obter_cliente(self):
        d = self.cleaned_data
        if d["cliente"]:
            return d["cliente"]
        nome, _, sobrenome = d["nome"].strip().partition(" ")
        cliente = User(
            username=gerar_username(d["nome"]), first_name=nome, last_name=sobrenome, telefone=d["telefone"] or ""
        )
        cliente.set_unusable_password()
        cliente.save()
        return cliente


class RemarcarEquipeForm(forms.Form):
    data = forms.DateField(label="Nova data", widget=_data())
    hora = forms.TimeField(label="Nova hora", widget=_hora(step="300"))

    @property
    def inicio(self):
        return timezone.make_aware(datetime.combine(self.cleaned_data["data"], self.cleaned_data["hora"]))


class ConcluirForm(forms.Form):
    preco = forms.DecimalField(label="Valor cobrado (R$)", min_value=0, max_digits=10, decimal_places=2)


class FichaForm(forms.ModelForm):
    class Meta:
        model = Agendamento
        fields = ["anotacoes"]
        widgets = {
            "anotacoes": forms.Textarea(
                attrs={"rows": 4, "maxlength": 2000, "placeholder": "Máquina 2 nas laterais, tesoura em cima..."}
            )
        }


class ServicoForm(forms.ModelForm):
    class Meta:
        model = Servico
        fields = ["nome", "preco", "duracao_minutos", "descricao", "ativo"]
        labels = {"preco": "Preço (R$)", "ativo": "Disponível para agendamento"}
        widgets = {"descricao": forms.Textarea(attrs={"rows": 2})}


class HorarioForm(forms.ModelForm):
    class Meta:
        model = HorarioTrabalho
        fields = ["folga", "hora_inicio", "hora_fim", "almoco_inicio", "almoco_fim"]
        widgets = {c: _hora() for c in ("hora_inicio", "hora_fim", "almoco_inicio", "almoco_fim")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for nome in ("hora_inicio", "hora_fim", "almoco_inicio", "almoco_fim"):
            rotulo = f"{self.instance.get_dia_semana_display()}: {self.fields[nome].label}"
            self.fields[nome].widget.attrs["aria-label"] = rotulo


HorarioFormSet = modelformset_factory(HorarioTrabalho, form=HorarioForm, extra=0)


class BloqueioForm(forms.ModelForm):
    de = forms.DateField(label="De", widget=_data())
    ate = forms.DateField(label="Até", widget=_data())
    hora_de = forms.TimeField(label="Das", required=False, widget=_hora())
    hora_ate = forms.TimeField(label="Às", required=False, widget=_hora())
    salao_todo = forms.BooleanField(label="Fechar o salão inteiro", required=False)

    class Meta:
        model = Bloqueio
        fields = ["motivo"]
        widgets = {"motivo": forms.TextInput(attrs={"placeholder": "Férias, curso, feriado..."})}

    def __init__(self, *args, gestor=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not gestor:
            del self.fields["salao_todo"]

    def clean(self):
        d = super().clean()
        if d.get("de") and d.get("ate"):
            inicio = datetime.combine(d["de"], d.get("hora_de") or time.min)
            # Sem hora final, vale o último dia inteiro.
            fim = (
                datetime.combine(d["ate"], d["hora_ate"])
                if d.get("hora_ate")
                else datetime.combine(d["ate"] + timedelta(days=1), time.min)
            )
            if fim <= inicio:
                raise forms.ValidationError("O fim do bloqueio precisa ser depois do início.")
            self.instance.inicio, self.instance.fim = timezone.make_aware(inicio), timezone.make_aware(fim)
        return d


class PortfolioForm(forms.ModelForm):
    imagem = ImagemSeguraField(label="Foto")

    class Meta:
        model = Portfolio
        fields = ["imagem", "descricao"]
        widgets = {"descricao": forms.TextInput(attrs={"placeholder": "Ex.: Degradê com textura"})}


class AvaliacaoForm(forms.ModelForm):
    class Meta:
        model = Avaliacao
        fields = ["nota", "comentario"]
