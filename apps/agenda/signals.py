from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.contas.models import User

from .models import HorarioTrabalho


@receiver(post_save, sender=User)
def criar_expediente_padrao(sender, instance, raw=False, **kwargs):
    if not raw and instance.eh_profissional and not instance.horarios_trabalho.exists():
        HorarioTrabalho.garantir(instance)
