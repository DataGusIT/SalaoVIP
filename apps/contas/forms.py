import re

from django import forms
from django.contrib.auth.forms import AuthenticationForm, BaseUserCreationForm, PasswordResetForm
from django.utils.crypto import get_random_string
from django.utils.text import slugify

from apps.salao.imagens import ImagemSeguraField

from .models import User


def gerar_username(nome):
    base = slugify(nome).replace("-", "")[:30] or "usuario"
    while True:
        candidato = f"{base}_{get_random_string(6, 'abcdefghijkmnpqrstuvwxyz23456789')}"
        if not User.objects.filter(username=candidato).exists():
            return candidato


def validar_telefone(valor):
    digitos = re.sub(r"\D", "", valor or "")
    if len(digitos) in (12, 13) and digitos.startswith("55"):
        digitos = digitos[2:]
    if len(digitos) not in (10, 11):
        raise forms.ValidationError("Informe o telefone com DDD, como (11) 98765-4321.")
    meio = len(digitos) - 4
    return f"({digitos[:2]}) {digitos[2:meio]}-{digitos[meio:]}"


def _telefone(**kwargs):
    attrs = {"autocomplete": "tel", "inputmode": "tel", "placeholder": "(11) 98765-4321", "data-telefone": ""}
    return forms.CharField(label="Celular com DDD", max_length=20, widget=forms.TextInput(attrs=attrs), **kwargs)


class EntrarForm(AuthenticationForm):
    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "E-mail ou senha não conferem. Confira os dados e tente de novo.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "E-mail ou usuário"
        self.fields["password"].label = "Senha"


class CriarContaForm(BaseUserCreationForm):
    first_name = forms.CharField(
        label="Nome", max_length=60, widget=forms.TextInput(attrs={"autocomplete": "given-name", "autofocus": True})
    )
    last_name = forms.CharField(
        label="Sobrenome", max_length=80, widget=forms.TextInput(attrs={"autocomplete": "family-name"})
    )
    email = forms.EmailField(label="E-mail", widget=forms.EmailInput(attrs={"autocomplete": "email"}))
    telefone = _telefone()

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "telefone"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].label = "Senha"
        self.fields["password1"].help_text = "Pelo menos 8 caracteres. Evite nome, e-mail e sequências óbvias."
        # O botão de mostrar a senha dispensa a confirmação digitada duas vezes.
        self.fields.pop("password2")

    def clean_email(self):
        email = User.objects.normalize_email(self.cleaned_data["email"]).lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Já existe uma conta com este e-mail. Entre ou recupere a senha.")
        return email

    def clean_telefone(self):
        return validar_telefone(self.cleaned_data["telefone"])

    def clean(self):
        # A comparação entre as duas senhas não se aplica aqui.
        self.instance.tipo = User.CLIENTE
        return forms.ModelForm.clean(self)

    def _post_clean(self):
        forms.ModelForm._post_clean(self)
        self.validate_password_for_user(self.instance, password_field_name="password1")  # noqa: S106

    def save(self, commit=True):
        usuario = forms.ModelForm.save(self, commit=False)
        usuario.username = gerar_username(usuario.get_full_name())
        usuario.set_password(self.cleaned_data["password1"])
        if commit:
            usuario.save()
        return usuario


class PerfilForm(forms.ModelForm):
    telefone = _telefone(required=False)
    foto = ImagemSeguraField(label="Foto", required=False, lado_maximo=600)

    class Meta:
        model = User
        fields = ["first_name", "last_name", "telefone", "foto", "especialidade", "bio"]
        labels = {"first_name": "Nome", "last_name": "Sobrenome"}
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 4}),
            "especialidade": forms.TextInput(attrs={"placeholder": "Ex.: Barba e degradê"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        if not self.instance.eh_profissional:
            del self.fields["especialidade"], self.fields["bio"]

    def clean_telefone(self):
        valor = self.cleaned_data.get("telefone")
        return validar_telefone(valor) if valor else ""

    def clean_foto(self):
        # Sem arquivo novo, preserva a foto atual.
        return self.cleaned_data.get("foto") or self.instance.foto


class ProfissionalForm(forms.ModelForm):
    """Convite de um novo integrante da equipe."""

    email = forms.EmailField(label="E-mail")
    telefone = _telefone(required=False)

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "telefone", "especialidade"]
        labels = {"first_name": "Nome", "last_name": "Sobrenome"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True

    clean_email = CriarContaForm.clean_email
    clean_telefone = PerfilForm.clean_telefone

    def save(self, commit=True):
        usuario = super().save(commit=False)
        usuario.tipo = User.CABELEIREIRO
        usuario.username = gerar_username(usuario.get_full_name())
        usuario.set_unusable_password()
        if commit:
            usuario.save()
        return usuario


class RedefinirSenhaForm(PasswordResetForm):
    email = forms.EmailField(label="E-mail", widget=forms.EmailInput(attrs={"autocomplete": "email"}))
