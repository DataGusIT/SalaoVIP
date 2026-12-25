import re
from urllib.parse import quote

from django import template
from django.templatetags.static import static
from django.utils.html import format_html

register = template.Library()


@register.simple_tag
def icone(nome, classe=""):
    """Ícone do sprite local (gerado a partir do Lucide)."""
    return format_html(
        '<svg class="icone {}" aria-hidden="true"><use href="{}#{}"></use></svg>',
        classe,
        static("img/icones.svg"),
        nome,
    )


@register.filter
def reais(valor):
    """1234.5 -> R$ 1.234,50"""
    if valor in (None, ""):
        return "R$ 0,00"
    texto = f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {texto}"


@register.filter
def duracao(minutos):
    """95 -> 1h35"""
    horas, resto = divmod(int(minutos or 0), 60)
    if not horas:
        return f"{resto} min"
    return f"{horas}h{resto:02d}" if resto else f"{horas}h"


@register.filter
def iniciais(usuario):
    partes = usuario.nome_exibicao.split()
    return ("".join(p[0] for p in (partes[:1] + partes[1:][-1:]))).upper()


@register.filter
def whatsapp(telefone, texto=""):
    """Link do WhatsApp ou vazio se o telefone não for válido."""
    digitos = re.sub(r"\D", "", telefone or "")
    if len(digitos) in (10, 11):
        digitos = "55" + digitos
    if len(digitos) not in (12, 13):
        return ""
    return f"https://wa.me/{digitos}" + (f"?text={quote(texto)}" if texto else "")


@register.inclusion_tag("componentes/campo.html")
def campo(field, classe=""):
    """Campo de formulário completo: rótulo, controle, ajuda e erros."""
    tipo = field.field.widget.__class__.__name__
    return {"field": field, "classe": classe, "checkbox": tipo == "CheckboxInput"}


@register.inclusion_tag("componentes/avatar.html")
def avatar(usuario, tamanho=""):
    return {"u": usuario, "tamanho": tamanho}


@register.inclusion_tag("componentes/status.html")
def status(agendamento):
    return {"a": agendamento}


@register.inclusion_tag("componentes/variacao.html")
def variacao(valor, inverso=False):
    """Selo de variação percentual contra o período anterior."""
    bom = valor is not None and (valor <= 0 if inverso else valor >= 0)
    return {"valor": valor, "bom": bom, "modulo": abs(valor) if valor is not None else None}
