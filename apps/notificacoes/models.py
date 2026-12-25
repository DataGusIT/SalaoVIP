from django.conf import settings
from django.db import models


class Notificacao(models.Model):
    destinatario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notificacoes")
    mensagem = models.CharField(max_length=255)
    lida = models.BooleanField(default=False)
    link = models.CharField(max_length=200, blank=True, null=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "notificação"
        verbose_name_plural = "notificações"
        ordering = ["-criado_em"]
        indexes = [models.Index(fields=["destinatario", "lida"], name="notif_dest_lida_idx")]

    def __str__(self):
        return f"Para {self.destinatario}: {self.mensagem}"
