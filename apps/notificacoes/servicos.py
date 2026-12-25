import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction

from .models import Notificacao

logger = logging.getLogger(__name__)


def enviar_email(usuario, assunto, corpo):
    """Envia sem derrubar a operação principal. Retorna True se saiu."""
    if not usuario.email or not (settings.EMAIL_ATIVO or settings.DEBUG):
        return False
    try:
        return bool(send_mail(assunto, corpo, None, [usuario.email]))
    except Exception:
        logger.exception("Falha ao enviar e-mail para o usuário %s", usuario.pk)
        return False


def notificar(usuario, mensagem, link="", email_assunto=None):
    """Registra o aviso no sistema e, se houver assunto, manda também por e-mail."""
    Notificacao.objects.create(destinatario=usuario, mensagem=mensagem[:255], link=link)
    if email_assunto:
        corpo = f"Olá, {usuario.primeiro_nome}!\n\n{mensagem}\n\n{settings.SITE_URL}{link}"
        # Só depois do commit: ninguém recebe aviso de algo que foi desfeito.
        transaction.on_commit(lambda: enviar_email(usuario, email_assunto, corpo))
